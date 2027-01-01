"""Update Now of Z9 as a Windows service: the agent on the same computer runs the installer (modules/core/z9_service_update.py)."""
import hashlib
import io
import json
import pathlib
import tempfile
import time
import unittest
import urllib.request
from unittest import mock

import _paths  # noqa: F401
import z9_rmm_agent as rmm
import z9_self_update as su
import z9_service_update as svc

PROGRAM = b"MZ" + b"synthetic " * 12_000
BASE = "https://github.com/stsfin/lannoc/releases/download/v99.0.0/"


class ServiceUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        for target, name, value in ((su, "detect_runtime_mode", lambda d: "windows_service"), (su, "_RELEASE_CACHE", {"ts": 0.0, "data": None}),
                                    (svc.platform, "node", lambda: "SYN-SERVER-WITH-A-LONG-NAME"), (urllib.request, "urlopen", self.github)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.digest = hashlib.sha256(PROGRAM).hexdigest()
        self.agent()

    def github(self, req, *a, **k):
        url = str(getattr(req, "full_url", req))
        if url.endswith(".exe"):
            return io.BytesIO(PROGRAM)
        if url.endswith(".txt"):
            return io.BytesIO(f"{self.digest}  Z9-Setup-99.0.0.exe\n".encode())
        return io.BytesIO(json.dumps({"tag_name": "v99.0.0", "assets": [
            {"name": n, "browser_download_url": BASE + n} for n in ("Z9-Setup-99.0.0.exe", "Z9-Setup-SHA256SUMS.txt")]}).encode())

    def agent(self, **changes) -> None:
        ag = {"agent_id": "syn-1", "hostname": "syn-server-with.example.test", "os": "windows", "last_seen_ts": time.time(), "capabilities": {"remote_exec": True}, **changes}
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.dir)
            st["agents"], st["commands"] = {"syn-1": ag}, {}
            rmm._save_state(self.dir, st)

    def offered(self) -> bool:
        return su.check_latest_release("6.0.0", pathlib.Path("."), {}, data_dir=self.dir)["canOneClick"]

    def update(self) -> dict:
        return su._run_self_update({}, pathlib.Path("."), "6.0.0", data_dir=self.dir, actor="syn-admin")

    def commands(self) -> list[dict]:
        with rmm._STATE_LOCK:
            return list(rmm._load_state(self.dir)["commands"].values())

    def test_the_agent_gets_the_checked_installer(self) -> None:
        self.assertTrue(self.offered())
        with mock.patch.object(su.subprocess, "Popen", side_effect=AssertionError("the service started it")):
            res = self.update()
        self.assertEqual((res["ok"], res["mode"], res["restarting"]), (True, "windows_service", True))
        (cmd,) = self.commands()
        (file,) = (self.dir / svc.FOLDER).iterdir()
        self.assertEqual(file.read_bytes(), PROGRAM)
        self.assertIn(svc.ps_literal(str(file)), cmd["script"])
        self.assertIn(self.digest.upper(), cmd["script"])
        self.assertLess(cmd["script"].index("Get-FileHash"), cmd["script"].index("Start-Process"))
        self.assertEqual((cmd["agent_id"], cmd["shell"], cmd["actor"], cmd["wait_sec"]), ("syn-1", "powershell", "syn-admin", svc.WAIT_SEC))
        self.update()  # pressed again before the agent asked: still one command and one file
        self.assertEqual((len(self.commands()), len(list((self.dir / svc.FOLDER).iterdir()))), (1, 1))

    def test_only_an_agent_on_this_computer_that_may_run_commands(self) -> None:
        for why, changes in (("another computer", {"hostname": "syn-other"}), ("offline", {"last_seen_ts": time.time() - 3600}), ("revoked", {"revoked": True}),
                             ("only reports", {"capabilities": {"remote_exec": False}}), ("refused on the computer", {"local_remote_exec": False}),
                             ("not Windows", {"os": "linux"}), ("demo", {"demo": True}), ("no name", {"hostname": ""})):
            with self.subTest(why):
                self.agent(**changes)
                self.assertFalse(self.offered())
                with self.assertRaises(su.KeyedError) as refused:
                    self.update()
                self.assertEqual(refused.exception.refusal()["error_key"], "updModeService")
                self.assertEqual(self.commands(), [])

    def test_a_wrong_checksum_reaches_no_agent(self) -> None:
        self.digest = "0" * 64
        with self.assertRaises(RuntimeError):
            self.update()
        self.assertEqual(self.commands(), [])
        self.assertFalse((self.dir / svc.FOLDER).exists())

    def test_the_other_installations_do_not_look_for_an_agent(self) -> None:
        with mock.patch.object(su, "detect_runtime_mode", lambda d: "manual"):
            self.assertFalse(self.offered())
        self.assertEqual(svc.local_agent(None), "")


if __name__ == "__main__":
    unittest.main()
