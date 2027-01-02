"""The encrypted offsite backup, out and back in: a folder, a made-up WebDAV server and a made-up S3 server that checks
the signature, how many copies stay, when it runs, and restoring a server from the file."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import gzip
import hashlib
import hmac
import http.server
import json
import re
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import z9_backup_offsite as offsite
from live_server import LiveServerCase

SECRET = "syn-s3-secret"


def topo(label: str, version: int = 1) -> dict:
    return {"meta": {"version": version}, "links": [],
            "nodes": [{"id": "syn-1", "label": label, "ips": ["192.0.2.5"], "mac": "02:00:00:00:00:05"}]}


class MadeUpStore(http.server.BaseHTTPRequestHandler):
    """WebDAV under /dav/ (a folder has to exist first) and S3 under every other path."""

    def log_message(self, *a) -> None:
        pass

    def _answer(self, code: int, body: bytes = b"", location: str = "") -> None:
        self.send_response(code)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _signed(self, body: bytes) -> bool:
        """Works the signature out again from what arrived, as S3 does."""
        m = re.fullmatch(r"AWS4-HMAC-SHA256 Credential=([^/]+)/(\d+)/([^/]+)/s3/aws4_request, SignedHeaders=([^,]+), Signature=(\w+)",
                         self.headers.get("Authorization") or "")
        if not m:
            return False
        day, region, names, sig = m[2], m[3], m[4], m[5]
        heads = "".join(f"{n}:{self.headers.get(n)}\n" for n in names.split(";"))
        digest = hashlib.sha256(body).hexdigest()
        path, _, query = self.path.partition("?")
        canon = f"{self.command}\n{path}\n{query}\n{heads}\n{names}\n{digest}"
        to_sign = f"AWS4-HMAC-SHA256\n{self.headers['x-amz-date']}\n{day}/{region}/s3/aws4_request\n{hashlib.sha256(canon.encode()).hexdigest()}"
        key = ("AWS4" + SECRET).encode()
        for part in (day, region, "s3", "aws4_request"):
            key = hmac.new(key, part.encode(), hashlib.sha256).digest()
        return hmac.compare_digest(sig, hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest())

    def _handle(self) -> None:
        srv = self.server
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = urllib.parse.unquote(self.path)
        srv.seen.append((self.command, path, self.headers.get("Authorization") or ""))
        if srv.fail:
            return self._answer(srv.fail, b"<Error><Code>SyntheticDown</Code><Message>Made-up outage</Message></Error>")
        if path.startswith("/moved/"):
            return self._answer(302, location=f"http://127.0.0.1:{srv.server_address[1]}/dav/elsewhere/")
        if path.startswith("/dav/"):
            if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"syn:pw").decode():
                return self._answer(401)
            if self.command == "MKCOL":
                srv.folders.add(path.rstrip("/"))
                return self._answer(201)
            if path.rsplit("/", 1)[0] not in srv.folders:
                return self._answer(409)
        elif not self._signed(body):
            return self._answer(403, b"<Error><Code>SignatureDoesNotMatch</Code><Message>The signature is wrong.</Message></Error>")
        if self.command == "PUT":
            srv.files[path] = body
            return self._answer(201)
        if self.command == "DELETE":
            return self._answer(204 if srv.files.pop(path, None) is not None else 404)
        return self._answer(405)

    do_PUT = do_DELETE = do_MKCOL = _handle


class StoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MadeUpStore)
        self.srv.seen, self.srv.files, self.srv.folders, self.srv.fail = [], {}, set(), 0
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        tmp = tempfile.TemporaryDirectory(prefix="z9_offsite_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def names(self) -> None:
        """Copies made in the same second get their own names here."""
        n = iter(range(1000, 9999))
        real = offsite.build_snapshot_archive

        def build(*a, **k):
            name, blob = real(*a, **k)
            return re.sub(r"-\d{6}\.", f"-00{next(n)}.", name, count=1), blob
        p = mock.patch.object(offsite, "build_snapshot_archive", build)
        p.start()
        self.addCleanup(p.stop)

    def save(self, **cfg) -> dict:
        return offsite.save_offsite_config(self.d, {"enabled": True, "encrypt": False, **cfg})

    def sync(self) -> dict:
        return offsite.sync_backup_offsite(self.d, topo("Synthetic original"), force=True)


class TargetTests(StoreCase):
    def dav(self, **more) -> None:
        self.save(target_type="webdav", webdav_url=self.base + "/dav/z9/", webdav_user="syn", webdav_password="pw", **more)

    def s3(self, **more) -> None:
        self.save(target_type="s3", s3_endpoint=self.base, s3_bucket="syn-bucket", s3_access_key="AK", s3_secret_key=SECRET, **more)

    def test_webdav_makes_its_folder_and_keeps_n(self) -> None:
        self.names()
        self.dav(keep_count=2)
        self.srv.files["/dav/z9/lannoc-backup-of-another-server.lannoc-backup.enc"] = b"not ours"
        for _ in range(4):
            res = self.sync()
            self.assertTrue(res["ok"], res)
        ours = [f for f in self.srv.files if "another" not in f]
        self.assertEqual(len(ours), 2, "Keep Last N did nothing on WebDAV")
        self.assertIn(f"/dav/z9/{res['file']}", ours)
        self.assertEqual(len(self.srv.files), 3, "a file this server did not upload was deleted")

    def test_s3_signature_with_a_prefix_that_needs_encoding_and_keep_n(self) -> None:
        self.names()
        for prefix in ("lannoc-backups/", "Varmuuskopiot koti/ä+b/"):
            with self.subTest(prefix):
                self.srv.files.clear()
                self.s3(keep_count=2, s3_prefix=prefix)
                for _ in range(3):
                    res = self.sync()
                    self.assertTrue(res["ok"], res)
                self.assertEqual(len(self.srv.files), 2)
                self.assertIn(f"/syn-bucket/{prefix}{res['file']}", self.srv.files)

    def test_folder_keeps_n_of_its_own(self) -> None:
        self.names()
        dest = self.d / "nas"
        dest.mkdir()
        for i in range(3):  # what this server wrote before it kept a list
            (dest / f"lannoc-backup-2026010{i}-000000.lannoc-backup.gz").write_bytes(b"old")
        self.save(target_type="local_folder", local_path=str(dest), keep_count=2)
        self.assertTrue(self.sync()["ok"])
        self.assertEqual(len(list(dest.iterdir())), 2)
        (dest / "lannoc-backup-20260101-000000.lannoc-backup.enc").write_bytes(b"of another server on the same share")
        for _ in range(3):
            res = self.sync()
        left = {p.name for p in dest.iterdir()}
        self.assertEqual(len(left), 3)
        self.assertIn("lannoc-backup-20260101-000000.lannoc-backup.enc", left)
        self.assertIn(res["file"], left)

    def test_refusals_have_a_key(self) -> None:
        self.dav()
        self.srv.fail = 507
        res = self.sync()
        self.assertEqual((res["ok"], res["error_key"], res["error_params"]["status"]), (False, "errServiceAnswer", 507), res)
        self.s3()
        res = self.sync()
        self.assertIn("Made-up outage", res["error_params"]["detail"])
        self.srv.fail = 0
        self.save(target_type="webdav", webdav_url="file:///c:/temp/x", webdav_password="pw")
        self.assertEqual(self.sync()["error_key"], "cbErrUrl")
        self.save(target_type="webdav", webdav_url=self.base + "/moved/", webdav_password="pw")
        self.assertEqual(self.sync()["error_key"], "errRedirected")
        self.assertNotIn("/dav/elsewhere/", [p for _, p, _ in self.srv.seen])
        with mock.patch.object(offsite, "_TIMEOUT", 2, create=True):
            self.save(target_type="webdav", webdav_url="http://127.0.0.1:9/dav", webdav_password="pw")
            self.assertEqual(self.sync()["error_key"], "commonWrFailed")
        shown = offsite.load_offsite_config(self.d)
        self.assertEqual((shown["last_sync_error_key"], shown["last_sync_error_params"]["vendor"]), ("commonWrFailed", "127.0.0.1:9"))

    def test_saved_password_stays_with_its_server(self) -> None:
        self.dav()
        self.s3()
        for body in ({"webdav_url": "http://other.example.com/dav", "webdav_password": "__KEEP__"},
                     {"s3_endpoint": "https://other.example.com", "s3_secret_key": "__KEEP__"}):
            with self.assertRaises(ValueError) as c:
                self.save(**body)
            self.assertEqual(c.exception.key, "errSecretNewAddress")
        self.save(webdav_url=self.base + "/dav/other/", webdav_password="__KEEP__")  # the same server
        self.assertEqual(offsite.load_offsite_config(self.d, redact=False)["webdav_password"], "pw")

    def test_a_file_that_cannot_be_read_is_not_left_out(self) -> None:
        self.save(target_type="local_folder", local_path=str(self.d / "nas"))
        (self.d / "settings.json").write_text('{"half": ', encoding="utf-8")
        res = self.sync()
        self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "offsiteErrFile", {"file": "settings.json"}), res)
        self.assertFalse((self.d / "nas").exists())


class ScheduleTests(StoreCase):
    def test_runs_by_itself_and_tells_once_when_it_fails(self) -> None:
        now = time.time()
        self.assertFalse(offsite.offsite_due(self.d, 24, now))  # switched off
        self.save(target_type="local_folder", local_path=str(self.d / "nas"))
        self.assertTrue(offsite.offsite_due(self.d, 0, now), "it only ran when Local Auto was on")
        told, logged = [], []
        go = lambda: offsite.run_scheduled_offsite(self.d, topo("x"), lambda *a: told.append(a), logged.append)
        self.assertTrue(go()["ok"])
        self.assertFalse(offsite.offsite_due(self.d, 0, time.time() + 23 * 3600))
        self.assertTrue(offsite.offsite_due(self.d, 0, time.time() + 24 * 3600))
        self.assertFalse(offsite.offsite_due(self.d, 168, time.time() + 6 * 86400))
        self.assertTrue(offsite.offsite_due(self.d, 24, now - 86400))  # the clock was ahead when it last ran
        self.assertEqual(told, [])
        self.save(target_type="webdav", webdav_url=self.base + "/dav/z9")
        self.srv.fail = 503
        go()
        go()
        self.assertEqual([a[0] for a in told], ["backup_failed"])
        self.assertFalse(offsite.offsite_due(self.d, 24, time.time() + 86400 - 3600 * 23.5))
        self.assertTrue(offsite.offsite_due(self.d, 24, time.time() + 86400 + 60))
        # after a failure it does not wait a day
        cfg = json.loads((self.d / "backup_offsite.json").read_text(encoding="utf-8"))
        cfg["last_ok_ts"] = time.time() - 86400
        (self.d / "backup_offsite.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.assertFalse(offsite.offsite_due(self.d, 24, time.time() + 1800))
        self.assertTrue(offsite.offsite_due(self.d, 24, time.time() + 3700))


class RestoreTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map(topo("Synthetic original", 3))
        self.sm._update_settings_under_lock(lambda cur: cur.update({"vaultNote": "from the backup"}))
        (self.d / "rmm_agents.json").write_text(json.dumps({"agents": {"syn-ep": {"agent_id": "syn-ep", "hostname": "SYN-PC"}}}), encoding="utf-8")
        self.name, self.blob = offsite.build_snapshot_archive(self.d, self.sm.load_topology(), "syn-passphrase")

    def confirmed(self) -> dict[str, str]:
        st, res = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        self.assertEqual(st, 200, res)
        return {"X-Z9-StepUp-Token": res["step_up_token"]}

    def restore(self, step: bool = True, blob: bytes | None = None, **body) -> tuple[int, dict]:
        data = {"data": base64.b64encode(self.blob if blob is None else blob).decode(), "passphrase": "syn-passphrase", **body}
        st, raw, _ = self.raw("POST", "/api/backups/offsite-restore", data, headers=self.confirmed() if step else None)
        return st, json.loads(raw)

    def test_look_first_then_restore_everything(self) -> None:
        self.old_pin()
        self.save_map(topo("Synthetic changed", 9))
        self.sm._update_settings_under_lock(lambda cur: cur.update({"vaultNote": "newer"}))
        (self.d / "rmm_agents.json").write_text('{"agents": {}}', encoding="utf-8")
        st, res = self.restore(step=False, check=True)
        self.assertEqual((st, res["devices"], res["endpoints"], res["settings"]), (200, 1, 1, True), res)
        self.assertNotIn("from the backup", json.dumps(res))
        self.assertEqual(self.sm.load_topology()["nodes"][0]["label"], "Synthetic changed")
        self.assertEqual(self.restore(step=False)[0], 403)
        # only the map
        st, res = self.restore()
        self.assertEqual((st, res["restored"]), (200, ["map", "device-history"]), res)
        now = self.sm.load_topology()
        self.assertEqual(now["nodes"][0]["label"], "Synthetic original")
        self.assertGreater(now["meta"]["version"], 9)
        self.assertEqual(self.sm._read_settings_file()["vaultNote"], "newer")
        kept = [json.loads(p.read_text(encoding="utf-8"))["nodes"][0]["label"] for p in (self.d / "backups").glob("*.json")]
        self.assertIn("Synthetic changed", kept, "the replaced map was not backed up")
        # and the rest; an old Admin PIN stays the one of this server
        pin = self.sm._read_settings_file()["security"]["pinHash"]
        self.sm._update_settings_under_lock(lambda cur: cur["security"].update({"pinHash": pin}))
        bundle = json.loads(gzip.decompress(offsite.decrypt_backup_bytes(self.blob, "syn-passphrase")))
        bundle["files"]["settings.json"]["security"] = {"pinHash": "someone-elses-hash", "requireLogin": True}
        other = offsite.encrypt_backup_bytes(gzip.compress(json.dumps(bundle).encode()), "syn-passphrase")
        st, res = self.restore(blob=other, settings=True, endpoints=True)
        self.assertEqual((st, res["restored"]), (200, ["map", "settings", "endpoints", "accounts", "device-history"]), res)
        saved = self.sm._read_settings_file()
        self.assertEqual((saved["vaultNote"], saved["security"]["pinHash"]), ("from the backup", pin))
        self.assertIn("syn-ep", json.loads((self.d / "rmm_agents.json").read_text(encoding="utf-8"))["agents"])

    def test_escrowed_admin_passwords_come_back(self) -> None:
        import z9_laps as laps
        escrow = self.d / "laps_escrow_v30.json"
        pc = {"agent_id": "syn-ep", "hostname": "SYN-PC", "os": "windows"}
        sent: list[str] = []
        laps.rotate_laps_password(self.d, "syn-ep", agents=[pc], dispatch_fn=lambda *a, **kw: (sent.append(kw["secret_values"][0]), {"ok": True, "command": {"cmd_id": "c1"}})[1])
        _, blob = offsite.build_snapshot_archive(self.d, self.sm.load_topology(), "syn-passphrase")
        escrow.unlink()
        (self.d / "laps_master.key").unlink()
        self.addCleanup(escrow.unlink, missing_ok=True)
        self.assertNotIn("laps_escrow_v30", self.restore(blob=blob)[1]["restored"])
        self.assertIn("laps_escrow_v30", self.restore(blob=blob, endpoints=True)[1]["restored"])
        self.assertEqual([o["password"] for o in laps.reveal_laps_password(self.d, "syn-ep")["older"]], sent)

    def test_refusals(self) -> None:
        self.assertEqual(self.raw("POST", "/api/backups/offsite-restore", {"data": ""}, token=False)[0], 401)
        for body, key in (({"passphrase": "wrong"}, "offsiteErrOpen"), ({"passphrase": ""}, "offsiteErrPassMissing"),
                          ({"blob": b"PK\x03\x04 a zip"}, "standbyErrHaFile"), ({"blob": gzip.compress(b'{"a": 1}')}, "standbyErrHaFile"),
                          ({"blob": self.blob[:80]}, "offsiteErrOpen"), ({"data": "%%%"}, "standbyErrHaFile")):
            with self.subTest(key, body=list(body)):
                st, res = self.restore(**body)
                self.assertEqual((st, res.get("error_key")), (400, key), res)
        self.assertEqual(self.sm.load_topology()["nodes"][0]["label"], "Synthetic original")

    def test_saved_passphrase_is_used_when_none_is_typed(self) -> None:
        offsite.save_offsite_config(self.d, {"passphrase": "syn-passphrase"})
        self.addCleanup((self.d / "backup_offsite.json").unlink)
        self.assertEqual(self.restore(step=False, check=True, passphrase="")[0], 200)

    def test_only_an_administrator_sees_where_the_copies_go(self) -> None:
        self.assertEqual(self.call("GET", "/api/backups/offsite-config")[0], 200)
        with mock.patch.object(self.server.RequestHandlerClass, "_report_admin_ok", lambda s: False):
            st, res = self.call("GET", "/api/backups/offsite-config")
            self.assertEqual((st, res.get("error_key")), (403, "baselineAuthReq"), res)
            name = self.call("POST", "/api/backups")[1]["backup"]["name"]
            self.assertEqual(self.call("GET", f"/api/backups/download?name={name}")[0], 403)


if __name__ == "__main__":
    unittest.main()
