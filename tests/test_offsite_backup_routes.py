"""The automatic backup to a NAS and Google Drive (/api/v52/cloud-backup/*), against a made-up WebDAV server and Drive."""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import subprocess
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from live_server import LiveServerCase

import lannoc_cloud_backup as cb
import ssh_password


class Nas(BaseHTTPRequestHandler):
    files: dict[str, bytes] = {}
    login = "Basic " + base64.b64encode(b"syn:syn-pass").decode()
    protocol_version = "HTTP/1.1"

    def log_message(self, *_a) -> None:
        pass

    def _go(self) -> None:
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        code = 401 if self.headers.get("Authorization") != self.login else 201
        if code == 201 and self.command == "PUT":
            self.files[self.path] = data
        elif code == 201 and self.command == "DELETE":
            code = 204 if self.files.pop(self.path, None) is not None else 404
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_PUT = do_DELETE = _go


class NasCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_offsite_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "settings.json").write_text('{"syn": 1}', encoding="utf-8")
        Nas.files = {}
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Nas)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/backups"

    def setup_nas(self, now: dt.datetime | None = None, **more) -> None:
        cb.save_cloud_backup_config(self.d, {"truenasEnabled": True, "truenasMode": "webdav", "truenasUrl": self.url, "truenasUser": "syn",
                                             "truenasPass": "syn-pass", **more}, now=now)

    def names(self) -> list[str]:
        """Each run gets its own name: the real one only differs by the second."""
        n = iter(range(1, 100))
        real = cb.build_backup_bundle_zip
        p = mock.patch.object(cb, "build_backup_bundle_zip", lambda d: (f"syn-{next(n):02d}.zip", real(d)[1]))
        p.start()
        self.addCleanup(p.stop)
        return []

    def test_upload_and_retention(self) -> None:
        self.names()
        Nas.files["/backups/not-ours.zip"] = b"x"
        self.setup_nas(retentionCount=2)
        for _ in range(4):
            res = cb.run_truenas_backup(self.d)
            self.assertTrue(res["ok"], res)
        self.assertEqual(sorted(Nas.files), ["/backups/not-ours.zip", "/backups/syn-03.zip", "/backups/syn-04.zip"])
        with zipfile.ZipFile(io.BytesIO(Nas.files["/backups/syn-04.zip"])) as z:
            self.assertEqual(json.loads(z.read("settings.json")), {"syn": 1})
        self.assertEqual(len(cb.get_cloud_backup_config(self.d)["config"]["history"]), 4)

    def test_wrong_password_and_missing_address(self) -> None:
        self.setup_nas(truenasPass="wrong")
        res = cb.run_truenas_backup(self.d)
        self.assertEqual((res["ok"], "401" in res["error"], Nas.files), (False, True, {}))
        cb.save_cloud_backup_config(self.d, {"truenasUrl": ""})
        self.assertEqual(cb.run_truenas_backup(self.d)["error_key"], "cbErrUrl")
        cb.save_cloud_backup_config(self.d, {"truenasMode": "sftp"})
        self.assertEqual(cb.run_truenas_backup(self.d)["error_key"], "cbErrHost")
        self.assertEqual(cb.run_gdrive_backup(self.d)["error_key"], "cbErrGoogle")

    def test_sftp_uses_the_password_and_the_saved_host_key(self) -> None:
        self.names()
        self.setup_nas(truenasMode="sftp", truenasHost="nas.example", truenasPort=2222, truenasPath="/pool/z9", retentionCount=1)
        said: list = []

        def run(args, **k):
            said.append((args, k["input"]))
            return subprocess.CompletedProcess(args, 0, "", "")
        with mock.patch.object(ssh_password.subprocess, "run", run), mock.patch.object(ssh_password.shutil, "which", lambda n: n if n == "sftp" else None):
            self.assertTrue(cb.run_truenas_backup(self.d)["ok"])
            self.assertTrue(cb.run_truenas_backup(self.d)["ok"])
            self.assertEqual([o for _, o in said], ['-mkdir "/pool"\n-mkdir "/pool/z9"\nput 0 "/pool/z9/syn-01.zip"\n',
                                                    '-mkdir "/pool"\n-mkdir "/pool/z9"\nput 0 "/pool/z9/syn-02.zip"\n', 'rm "/pool/z9/syn-01.zip"\n'])
            self.assertTrue(all("BatchMode=no" in a and "StrictHostKeyChecking=accept-new" in a and "syn-pass" not in " ".join(a) for a, _ in said))
            with mock.patch.object(ssh_password.subprocess, "run", lambda a, **k: subprocess.CompletedProcess(a, 255, "", "Host key verification failed.")):
                res = cb.run_truenas_backup(self.d)
        self.assertEqual((res["error_key"], res["error_params"]), ("sshKeyChanged", {"host": "nas.example"}))
        self.assertEqual(cb.get_cloud_backup_config(self.d)["config"]["history"][0]["error_params"], {"host": "nas.example"})

    def test_schedule(self) -> None:
        at = lambda day, h, m=0: dt.datetime(2026, 1, day, h, m)
        alerts = []
        note = lambda *a: alerts.append(a)
        self.setup_nas(at(1, 12), scheduleEnabled=True, scheduleTime="3:00")
        self.assertEqual(cb.get_cloud_backup_config(self.d)["config"]["scheduleTime"], "03:00")
        self.assertEqual(cb.run_scheduled(self.d, at(1, 13), note), [])  # today's time had passed when it was switched on
        self.assertEqual(cb.run_scheduled(self.d, at(2, 2, 59), note), [])
        self.assertEqual(cb.run_scheduled(self.d, at(2, 9), note), ["truenas"])  # the server was off at 03:00
        self.assertEqual(cb.run_scheduled(self.d, at(2, 10), note), [])
        self.assertEqual((len(Nas.files), alerts), (1, []))
        self.setup_nas(truenasPass="wrong")
        self.assertEqual(cb.run_scheduled(self.d, at(3, 3), note), ["truenas"])
        self.assertEqual([a[0] for a in alerts], ["backup_failed"])
        for bad in ("banana", "25:00", "03:60", ""):
            with self.assertRaises(cb.BackupError, msg=bad):
                cb.save_cloud_backup_config(self.d, {"scheduleTime": bad})

    def test_google_drive(self) -> None:
        self.names()
        seen = []

        def http(url, method, headers, data=None):
            seen.append((method, url.split("?")[0].rsplit("/", 1)[-1], headers.get("Authorization")))
            return 200, json.dumps({"access_token": "fresh"} if "oauth2" in url else {"id": f"id{len(seen)}"}).encode()
        cb.save_cloud_backup_config(self.d, {"gdriveClientId": "c", "gdriveClientSecret": "s", "gdriveRefreshToken": "r", "retentionCount": 1})
        with mock.patch.object(cb, "_http", http):
            self.assertTrue(cb.run_gdrive_backup(self.d)["ok"])
            self.assertTrue(cb.run_gdrive_backup(self.d)["ok"])
        self.assertEqual(seen, [("POST", "token", None), ("POST", "files", "Bearer fresh"), ("POST", "token", None),
                                ("POST", "files", "Bearer fresh"), ("DELETE", "id2", "Bearer fresh")])


class RouteTests(LiveServerCase):
    def viewer(self, path: str):
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("businessMode", None))
        with mock.patch.object(self.sm, "bm_get_session_user", lambda saved, tok: {"username": "viewer", "permissions": ["map:read"]} if tok == "viewer" else None):
            return self.raw("GET", path, token=False, headers={"X-LanMap-Token": "viewer"})

    def test_secrets_stay_on_the_server(self) -> None:
        url = "/api/v52/cloud-backup/config"
        st, res = self.call("POST", url, {"truenasUrl": "http://192.0.2.4", "truenasPass": "syn-pass", "gdriveClientSecret": "syn-drive"})
        self.assertEqual((st, sorted(res["config"]["saved"])), (200, ["gdriveClientSecret", "truenasPass"]))
        self.assertNotIn(b"syn-", self.raw("GET", url)[1])
        self.call("POST", url, {"truenasPass": "", "truenasUser": "syn-user"})  # an empty field keeps the saved password
        self.assertEqual(cb._load(self.d)["truenasPass"], "syn-pass")
        self.assertEqual(self.call("POST", url, {"scheduleTime": "banana"})[1]["error_key"], "cbErrTime")

    def test_administrators_only(self) -> None:
        self.assertEqual(self.viewer("/api/v52/cloud-backup/config")[0], 403)
        st, raw, _ = self.viewer("/api/v52/cloud-backup/download.zip")
        self.assertEqual((st, raw[:2]), (403, b"{\""))
        self.assertEqual(self.raw("GET", "/api/v52/cloud-backup/download.zip", token=False)[0], 401)
        (self.d / "auth_sessions.json").write_text("{}", encoding="utf-8")
        st, raw, _ = self.raw("GET", "/api/v52/cloud-backup/download.zip")
        names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
        self.assertEqual((st, "settings.json" in names, "auth_sessions.json" in names), (200, True, False))


if __name__ == "__main__":
    unittest.main()
