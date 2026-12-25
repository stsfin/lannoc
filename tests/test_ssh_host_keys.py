"""A device that shows another SSH key than before gets no password and no command, until the user has it forgotten."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_config_capture as noc
import ssh_host_keys
import ssh_password
from lannoc_common import KeyedError
from live_server import LiveServerCase

CHANGED = "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @\nHost key verification failed.\r\n"


class RefusalTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name, "50% data folder")
        p = mock.patch.object(ssh_host_keys, "data_dir", lambda: self.d)
        p.start()
        self.addCleanup(p.stop)

    def test_every_sign_in_compares_the_key(self) -> None:
        def with_password() -> None:
            ssh_password.run_with_password("192.0.2.7", 22, "u", "pw", "x", 5)
        def with_server_key() -> None:
            noc._with_server_key("192.0.2.7", 22, "u", "x")
        for sign_in in (with_password, with_server_key):
            seen: list[list[str]] = []

            def run(args: list[str], **_k: object) -> object:
                seen.append(args)
                return subprocess.CompletedProcess(args, 255, "", CHANGED)
            with mock.patch.object(subprocess, "run", run), mock.patch("shutil.which", lambda n: n if n == "ssh" else None), self.assertRaises(KeyedError) as c:
                sign_in()
            self.assertEqual((c.exception.key, c.exception.params), ("sshKeyChanged", {"host": "192.0.2.7"}))
            self.assertIn("StrictHostKeyChecking=accept-new", seen[0])
            self.assertIn(f'UserKnownHostsFile="{(self.d / "ssh_known_hosts").absolute().as_posix().replace("%", "%%")}"', seen[0])

    def test_no_place_accepts_any_key(self) -> None:
        for path in Path(noc.__file__).parents[1].rglob("*.py"):
            self.assertNotIn("StrictHostKeyChecking=no", path.read_text(encoding="utf-8"), path.name)


class DevicesTests(LiveServerCase):
    def test_list_and_forget(self) -> None:
        self.assertEqual(self.call("GET", "/api/ssh/known-devices")[1], {"ok": True, "devices": []})
        key = base64.b64encode(b"syn-key").decode()
        path = ssh_host_keys._file()
        path.write_text(f"192.0.2.7 ssh-ed25519 {key}\n[192.0.2.8]:2222 ssh-rsa {key}\n192.0.2.7 ssh-rsa {key}\n", encoding="utf-8")
        devices = self.call("GET", "/api/ssh/known-devices")[1]["devices"]
        self.assertEqual([d["host"] for d in devices], ["192.0.2.7", "[192.0.2.8]:2222"])
        self.assertEqual(devices[0]["fingerprint"].count("SHA256:"), 2)
        self.assertEqual(self.call("POST", "/api/ssh/known-devices/forget", {"host": "192.0.2.7"}, token=False)[0], 401)
        status, res = self.call("POST", "/api/ssh/known-devices/forget", {"host": "192.0.2.7"})
        self.assertEqual((status, [d["host"] for d in res["devices"]]), (200, ["[192.0.2.8]:2222"]))
        self.assertEqual(path.read_text(encoding="utf-8"), f"[192.0.2.8]:2222 ssh-rsa {key}\n")


if __name__ == "__main__":
    unittest.main()