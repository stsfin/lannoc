"""The backup routes on a real server, both ways: map backups out (create, list, download) and back in (restore, bundle
import), the encrypted offsite copy to a folder, and Google Drive (sign-in, test, upload) against a synthetic Google."""
from __future__ import annotations

import _paths  # noqa: F401
import gzip
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import z9_backup_offsite  # noqa: E402

REAL_URLOPEN = urllib.request.urlopen


def topo(label: str, version: int = 1) -> dict:
    return {"meta": {"version": version}, "links": [], "nodes": [{"id": "syn-1", "label": label, "ips": ["192.0.2.5"], "mac": "02:00:00:00:00:05"}]}


class FakeResponse(io.BytesIO):
    status = 200


class FakeGoogle:
    """Answers the Google hosts and lets every other request (the test's own server) through."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, bytes]] = []

    def __call__(self, req, *args, **kwargs):
        url = req if isinstance(req, str) else req.full_url
        host = urllib.parse.urlsplit(url).hostname or ""
        if not host.endswith("googleapis.com"):
            return REAL_URLOPEN(req, *args, **kwargs)
        self.requests.append((url, req.data or b""))
        if host == "oauth2.googleapis.com":
            return FakeResponse(b'{"access_token": "syn-access", "refresh_token": "syn-refresh"}')
        if "/about" in url:
            return FakeResponse(b'{"user": {"displayName": "Synthetic User", "emailAddress": "syn@example.com"}}')
        return FakeResponse(b'{"id": "syn-file-id"}')


class BackupRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_backup_", ignore_cleanup_errors=True)
        cls.d = Path(cls._tmp.name)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        cls._old = (serve_map.DATA_DIR, serve_map.SETTINGS_PATH, serve_map.TOPOLOGY_PATH, serve_map._backups.backups_dir)
        serve_map.DATA_DIR = cls.d
        serve_map.SETTINGS_PATH = cls.d / "settings.json"
        serve_map.TOPOLOGY_PATH = type(serve_map.TOPOLOGY_PATH)(cls.d / "topology.json")
        serve_map._backups.backups_dir = cls.d / "backups"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (cls.d / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(cls.base + "/api/auth/setup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"setupToken": setup_tok, "username": "admin", "password": "backup-test-pin-1", "pin": "backup-test-pin-1"}).encode("utf-8"))
        with urllib.request.urlopen(req, timeout=10) as r:
            cls.token = json.loads(r.read().decode("utf-8"))["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.DATA_DIR, cls.sm.SETTINGS_PATH, cls.sm.TOPOLOGY_PATH, cls.sm._backups.backups_dir = cls._old
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def setUp(self) -> None:
        for p in (self.d / "backups").glob("*.json"):
            p.unlink()
        with self.sm._scan_lock:  # as the server saves: the MAC lookup at startup may be saving too
            self.sm.save_topology(topo("Synthetic original"))
        for f in ("backup_offsite.json", "gdrive_auto_backup.json"):
            (self.d / f).unlink(missing_ok=True)
        self.sm._update_settings_under_lock(lambda cur: cur.pop("googleDrive", None))

    def raw(self, method: str, path: str, data: bytes | None = None, token: bool = True, ctype: str = "application/json", headers: dict | None = None):
        headers = {"Content-Type": ctype, **(headers or {})}
        if token:
            headers["X-Z9-Token"] = self.token
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with REAL_URLOPEN(req, timeout=30) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def call(self, method: str, path: str, body: object = None, token: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, json.dumps(body).encode("utf-8") if body is not None else None, token)
        return st, json.loads(raw.decode("utf-8") or "{}")

    def refused(self, method: str, path: str, body: object = None) -> tuple[int, str]:
        st, res = self.call(method, path, body)
        return st, res.get("error_key", "")

    def labels(self) -> list[str]:
        return [n["label"] for n in self.sm.load_topology()["nodes"]]

    # --- map backups ----------------------------------------------------------------------------------------------
    def test_create_download_and_restore(self) -> None:
        st, res = self.call("POST", "/api/backups")
        self.assertEqual((st, res["backup"]["nodeCount"], len(res["backups"])), (200, 1, 1), res)
        name = res["backup"]["name"]
        self.assertEqual(self.call("GET", "/api/backups")[1]["backups"][0]["name"], name)
        # out: the downloaded file is the map as it was
        st, raw, hdr = self.raw("GET", f"/api/backups/download?name={name}")
        self.assertEqual((st, hdr["Content-Disposition"], hdr["Cache-Control"]), (200, f'attachment; filename="{name}"', "no-store"))
        self.assertEqual(json.loads(raw)["nodes"][0]["label"], "Synthetic original")
        self.assertEqual(int(hdr["Content-Length"]), len(raw))
        # in: restoring puts it back, after backing up the map it replaces; a device it knows is no longer "new"
        with self.sm._scan_lock:  # as the server saves: the MAC lookup at startup may be saving too
            self.sm.save_topology(topo("Synthetic changed", 5))
        self.sm._last_new_macs = [{"mac": "02:00:00:00:00:05"}, {"mac": "02:00:00:00:00:99"}]
        st, res = self.call("POST", "/api/backups/restore", {"name": name})
        self.assertEqual((st, res["restoredFrom"], len(res["backups"])), (200, name, 2), res)
        self.assertGreater(res["version"], 5)
        self.assertEqual(self.labels(), ["Synthetic original"])
        self.assertEqual(self.sm._last_new_macs, [{"mac": "02:00:00:00:00:99"}])
        self.sm._last_new_macs = []

    def test_refusals(self) -> None:
        self.assertEqual(self.refused("POST", "/api/backups/restore", {}), (400, "bakErrName"))
        self.assertEqual(self.call("POST", "/api/backups/restore", ["x"])[0], 400)
        self.assertEqual(self.refused("POST", "/api/backups/restore", {"name": "../settings.json"}), (400, "bakErrName"))
        self.assertEqual(self.refused("POST", "/api/backups/restore", {"name": "topology-v1-20260101T000000.json"}), (404, "bakErrGone"))
        self.assertEqual(self.refused("GET", "/api/backups/download?name=..%2Fsettings.json"), (400, "bakErrName"))
        self.assertEqual(self.refused("GET", "/api/backups/download?name=topology-v1-20260101T000000.json"), (404, "bakErrGone"))
        for text in ("half {", '{"nodes": 1}'):
            (self.d / "backups").mkdir(exist_ok=True)
            (self.d / "backups" / "topology-v2-20260101T000000.json").write_text(text, encoding="utf-8")
            self.assertEqual(self.refused("POST", "/api/backups/restore", {"name": "topology-v2-20260101T000000.json"}), (400, "bakErrBroken"))
        for method, path in (("POST", "/api/backups"), ("POST", "/api/backups/restore"), ("GET", "/api/backups/download?name=nope.json"),
                             ("POST", "/api/backups/offsite-config"), ("POST", "/api/backups/offsite-sync"), ("POST", "/api/cloud-backup"),
                             ("POST", "/api/cloud-backup/test")):
            self.assertIn(self.call(method, path, {} if method == "POST" else None, token=False)[0], (401, 403), path)
        self.assertEqual(self.labels(), ["Synthetic original"])

    def test_bundle_import_backs_up_the_map_it_replaces(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("topology.json", json.dumps(topo("Synthetic imported", 3)))
        export = self.call("GET", "/api/v26/bundle/export")[1]
        export["topology"] = topo("Synthetic imported", 3)
        for path, data, ctype in (("/api/import-bundle", buf.getvalue(), "application/zip"),
                                  ("/api/v26/bundle/import", json.dumps(export).encode("utf-8"), "application/json")):
            with self.subTest(path):
                self.setUp()
                step_up = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "backup-test-pin-1"})[1]["step_up_token"]
                st, raw, _ = self.raw("POST", path, data, headers={"X-Z9-StepUp-Token": step_up}, ctype=ctype)
                self.assertEqual(st, 200, raw[:200])
                self.assertEqual(self.labels(), ["Synthetic imported"])
                saved = list((self.d / "backups").glob("*.json"))
                self.assertEqual(len(saved), 1, "the map that the import replaced was not backed up")
                self.assertEqual(json.loads(saved[0].read_text(encoding="utf-8"))["nodes"][0]["label"], "Synthetic original")

    # --- encrypted offsite copy -----------------------------------------------------------------------------------
    def test_offsite_folder_out_and_readable_back(self) -> None:
        dest = self.d / "offsite"
        st, res = self.call("POST", "/api/backups/offsite-config", {"enabled": True, "target_type": "local_folder", "local_path": str(dest),
                                                                    "encrypt": True, "passphrase": "syn-passphrase"})
        self.assertEqual((st, res["config"]["passphrase"], res["config"]["passphrase_set"]), (200, "__KEEP__", True), res)
        self.assertNotIn("syn-passphrase", json.dumps(self.call("GET", "/api/backups/offsite-config")[1]))
        st, res = self.call("POST", "/api/backups/offsite-sync", {})
        self.assertEqual((st, res["encrypted"]), (200, True), res)
        plain = z9_backup_offsite.decrypt_backup_bytes((dest / res["file"]).read_bytes(), "syn-passphrase")
        self.assertEqual(json.loads(gzip.decompress(plain))["topology"]["nodes"][0]["label"], "Synthetic original")
        self.assertEqual(self.call("POST", "/api/backups/offsite-config", {"target_type": "floppy"})[0], 400)

    def test_offsite_without_a_folder_is_refused(self) -> None:
        self.call("POST", "/api/backups/offsite-config", {"target_type": "local_folder", "local_path": "", "encrypt": False})
        here = Path.cwd()
        before = set(here.glob("lannoc-backup-*"))
        st, res = self.call("POST", "/api/backups/offsite-sync", {})
        written = set(here.glob("lannoc-backup-*")) - before
        for p in written:
            p.unlink()
        self.assertEqual((st, res.get("ok"), written), (400, False, set()), res)
        self.assertEqual(res["error_key"], "offsiteErrFolder")

    def test_offsite_never_falls_back_to_plain_text(self) -> None:
        dest = self.d / "offsite-plain"
        cfg = {"enabled": True, "target_type": "local_folder", "local_path": str(dest), "encrypt": True, "passphrase": "__KEEP__"}
        st, res = self.call("POST", "/api/backups/offsite-config", cfg)
        self.assertEqual((st, res["error_key"]), (400, "offsiteErrPassphraseRequired"))
        # an install that saved this before: the sync refuses, writes nothing and says why on the card
        (self.d / "backup_offsite.json").write_text(json.dumps({**cfg, "passphrase": ""}), encoding="utf-8")
        st, res = self.call("POST", "/api/backups/offsite-sync", {})
        self.assertEqual((st, res["error_key"], dest.exists()), (400, "offsiteErrPassphraseRequired", False), res)
        shown = self.call("GET", "/api/backups/offsite-config")[1]["config"]
        self.assertEqual((shown["last_sync_ok"], shown["last_sync_error_key"]), (False, "offsiteErrPassphraseRequired"))
        # turning Encrypt off is a choice, and works
        self.assertEqual(self.call("POST", "/api/backups/offsite-config", {**cfg, "encrypt": False})[0], 200)
        st, res = self.call("POST", "/api/backups/offsite-sync", {})
        self.assertEqual((st, res["encrypted"], (dest / res["file"]).is_file()), (200, False, True), res)

    def test_offsite_settings_saved_during_an_upload_survive_it(self) -> None:
        self.call("POST", "/api/backups/offsite-config", {"enabled": True, "target_type": "webdav", "webdav_url": "https://dav.example.com/old",
                                                          "encrypt": True, "passphrase": "syn-old"})
        for fails in (False, True):
            with self.subTest(upload_fails=fails):
                def upload(req, *a, **k):
                    # someone saves the card while the upload runs
                    z9_backup_offsite.save_offsite_config(self.d, {"webdav_url": "https://dav.example.com/new", "passphrase": "syn-new", "keep_count": 7})
                    if fails:
                        raise OSError("Synthetic upload failure")
                    return FakeResponse(b"")
                with mock.patch.object(z9_backup_offsite, "open_url", upload):
                    res = z9_backup_offsite.sync_backup_offsite(self.d, topo("x"), force=True)
                cur = z9_backup_offsite.load_offsite_config(self.d, redact=False)
                self.assertEqual((res["ok"], cur["last_sync_ok"]), (not fails, not fails))
                self.assertEqual((cur["webdav_url"], cur["passphrase"], cur["keep_count"]), ("https://dav.example.com/new", "syn-new", 7))
                self.assertEqual(cur["last_sync_error"], "Synthetic upload failure" if fails else "")

    # --- Google Drive ---------------------------------------------------------------------------------------------
    def run_scheduled(self) -> None:
        self.sm._maybe_run_cloud_auto_backup()
        self.assertTrue(self.sm._cloud_auto_backup_lock.acquire(timeout=20), "the scheduled upload did not finish")
        self.sm._cloud_auto_backup_lock.release()

    def test_cloud_auto_uploads_on_schedule(self) -> None:
        google = FakeGoogle()
        uploads = lambda: sum("/upload/" in url for url, _ in google.requests)
        state = self.d / "gdrive_auto_backup.json"
        self.sm.update_runtime_settings({"googleDrive": {"accessToken": "syn-access", "clientId": "", "refreshToken": ""}, "cloudAutoBackupHours": 0})
        self.addCleanup(self.sm.update_runtime_settings, {"cloudAutoBackupHours": 0})
        with mock.patch.object(urllib.request, "urlopen", google):
            self.run_scheduled()
            self.assertEqual((uploads(), state.exists()), (0, False))  # Off: nothing goes out
            self.assertEqual(self.call("POST", "/api/settings", {"cloudAutoBackupHours": 24})[0], 200)
            self.run_scheduled()
            self.assertEqual(uploads(), 1)
            last = self.call("GET", "/api/settings")[1]["cloudAutoBackupLast"]
            self.assertEqual((last["ok"], last["error"], last["file"][:13]), (True, "", "Lannoc-cloud-"))
            self.run_scheduled()
            self.assertEqual(uploads(), 1)  # not due again yet
            st = json.loads(state.read_text(encoding="utf-8"))
            state.write_text(json.dumps({**st, "okTs": time.time() - 25 * 3600, "tryTs": time.time() - 25 * 3600}), encoding="utf-8")
            self.run_scheduled()
            self.assertEqual(uploads(), 2)  # a day later
        # a failure is remembered for the card and retried after an hour, not every minute
        st = json.loads(state.read_text(encoding="utf-8"))
        state.write_text(json.dumps({**st, "okTs": time.time() - 25 * 3600, "tryTs": 0}), encoding="utf-8")
        calls = []

        def down(data_dir, cfg):
            calls.append(1)
            return {"ok": False, "error": "Synthetic Drive outage", "error_key": "synKey", "error_params": {"a": 1}}
        import z9_gdrive_backup as gd
        told = []
        with mock.patch.object(gd, "cloud_backup_gdrive", down), mock.patch.object(self.sm._alerts, "notify", lambda *a: told.append(a[:2])):
            self.run_scheduled()
            gd.run_auto_backup(self.d, self.d, {}, lambda m: None, self.sm._alerts.notify)  # an hour later: still down
            self.assertEqual((told, calls.pop()), ([("backup_failed", "gdrive-auto-backup")], 1))
            self.run_scheduled()
            self.assertEqual(len(calls), 1)
            last = self.call("GET", "/api/settings")[1]["cloudAutoBackupLast"]
            self.assertEqual((last["ok"], last["error"], last["errorKey"], last["errorParams"]), (False, "Synthetic Drive outage", "synKey", {"a": 1}))
            saved = self.sm._read_settings_file()
            self.assertFalse(gd.auto_backup_due(self.d, saved, time.time() + 1800))
            self.assertTrue(gd.auto_backup_due(self.d, saved, time.time() + 3700))
            self.assertTrue(gd.auto_backup_due(self.d, saved, 1000.0))  # the clock was ahead when it last ran

    def test_scheduled_upload_respects_the_switch_and_says_so(self) -> None:
        import z9_gdrive_backup as gd
        google = FakeGoogle()
        with mock.patch.object(urllib.request, "urlopen", google):
            res = gd.run_auto_backup(self.d, self.d, {"googleDrive": {"enabled": False, "accessToken": "syn"}}, lambda m: None)
        self.assertEqual((res["ok"], res["error_key"], google.requests), (False, "gdriveErrOff", []))
        self.assertEqual(gd.auto_backup_status(self.d)["errorKey"], "gdriveErrOff")

    def test_google_says_why_it_refused(self) -> None:
        import z9_gdrive_backup as gd
        for body, why in ((b'{"error": {"code": 403, "message": "The user\'s Drive storage quota has been exceeded."}}', "The user's Drive storage quota has been exceeded."),
                          (b'{"error": "invalid_grant", "error_description": "Token has been expired or revoked."}', "Token has been expired or revoked."),
                          (b"<html>", "Forbidden")):
            def refuse(req, timeout=0):
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(body))
            with mock.patch.object(urllib.request, "urlopen", refuse):
                for res in (gd.cloud_backup_gdrive(str(self.d), {"accessToken": "syn"}), gd.test_gdrive_connection({"accessToken": "syn"})):
                    self.assertEqual((res["error_key"], res["error_params"]), ("errServiceAnswer", {"service": "Google", "status": 403, "detail": why}))
        with mock.patch.object(urllib.request, "urlopen", side_effect=urllib.error.URLError("no route")):
            self.assertEqual(gd.test_gdrive_connection({"accessToken": "syn"})["error_key"], "commonWrFailed")

    def test_google_drive_sign_in_test_and_upload(self) -> None:
        import z9_cloud_backup as cloud
        self.addCleanup(self.call, "POST", "/api/v52/cloud-backup/config", {"gdriveClear": True, "gdriveClientId": ""})
        google = FakeGoogle()
        with mock.patch.object(urllib.request, "urlopen", google):
            st, res = self.call("GET", "/api/cloud-backup/oauth-url?origin=https://z9.example.com")
            self.assertEqual((res["ok"], res["redirectUri"]), (False, "https://z9.example.com/api/cloud-backup/oauth-callback"))
            self.assertIs(self.call("POST", "/api/cloud-backup", {})[1]["ok"], False)
            self.sm.update_runtime_settings({"googleDrive": {"clientId": "syn-client", "clientSecret": "syn-secret"}})
            st, res = self.call("GET", "/api/cloud-backup/oauth-url?origin=https://z9.example.com")
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(res["url"]).query)
            self.assertEqual((q["client_id"], q["redirect_uri"]), (["syn-client"], ["https://z9.example.com/api/cloud-backup/oauth-callback"]))
            state = q["state"][0]
            # only a sign-in this server started is accepted, once
            cb = "/api/cloud-backup/oauth-callback?"
            self.assertEqual(self.raw("GET", cb + "code=x&state=gdrive_forged", token=False)[0], 400)
            self.assertEqual(self.raw("GET", cb + "state=" + state, token=False)[1], b"Missing authorization code")
            page = self.raw("GET", cb + "error=%3Cb%3E", token=False)[1]
            self.assertIn(b"&lt;b&gt;", page)
            self.assertNotIn(b"<b>", page)
            self.assertIn(b"gdriveErrCancelled", page)
            st, page, _ = self.raw("GET", cb + "code=syn-code&state=" + state, token=False)
            self.assertIn(b"Google Drive Connected", page)
            self.assertNotIn(b"LanMap", page)
            self.assertIn(b"code=syn-code", google.requests[-1][1])
            self.assertEqual(self.raw("GET", cb + "code=syn-code&state=" + state, token=False)[0], 400)
            saved = cloud.export_gdrive_dict(self.d)
            self.assertEqual((saved["refreshToken"], saved["clientSecret"], saved["enabled"]), ("syn-refresh", "syn-secret", True))
            # test uses what is typed in the form over what is saved
            st, res = self.call("POST", "/api/cloud-backup/test", {"googleDrive": {"clientId": "syn-typed", "clientSecret": ""}})
            self.assertEqual((st, res["email"]), (200, "syn@example.com"), res)
            self.assertIn(b"client_id=syn-typed", google.requests[-2][1])
            self.assertIn(b"client_secret=syn-secret", google.requests[-2][1])
            # out: the uploaded zip holds the map
            st, res = self.call("POST", "/api/cloud-backup", {})
            self.assertEqual((st, res["fileId"]), (200, "syn-file-id"), res)
            sent = next(b for _, b in reversed(google.requests) if b)
            with zipfile.ZipFile(io.BytesIO(sent[sent.index(b"PK\x03\x04"):sent.rindex(b"\r\n--")])) as zf:
                self.assertEqual(json.loads(zf.read("topology.json"))["nodes"][0]["label"], "Synthetic original")

    def test_two_uploads_in_the_same_minute_do_not_share_a_file(self) -> None:
        import z9_gdrive_backup as gd
        outer, folders = FakeGoogle(), []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(*a, **k):
            folders.append(real_mkdtemp(*a, **k))
            return folders[-1]

        def token(cfg):
            if len(folders) == 1:  # the first zip is written: a second upload starts and finishes now
                self.assertTrue(gd.cloud_backup_gdrive(str(self.d), {"accessToken": "syn-second"})["ok"])
            return "syn-access"
        with mock.patch.object(urllib.request, "urlopen", outer), mock.patch.object(gd, "_gdrive_get_access_token", token), \
                mock.patch.object(gd.tempfile, "mkdtemp", mkdtemp):
            res = gd.cloud_backup_gdrive(str(self.d), {"accessToken": "syn-first"})
        self.assertTrue(res["ok"], res)
        self.assertEqual([b"PK\x03\x04" in body for _, body in outer.requests if body], [True, True])
        self.assertEqual([p for p in folders if os.path.exists(p)], [])


if __name__ == "__main__":
    unittest.main()
