"""ComStore: every item has a script for each system it names, and nothing is sent where it does not fit."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_comstore

WINDOWS_ONLY = ("ipconfig", "Stop-Service", "Test-Path", "winget", "HKLM:")


class ComStoreScriptTests(unittest.TestCase):
    def test_every_item_on_every_system_it_names(self):
        for item in lannoc_comstore.COMSTORE_CATALOG:
            for kind in ("windows", "macos", "linux"):
                with self.subTest(item=item["id"], os=kind):
                    if kind not in item["os"]:
                        self.assertRaises(ValueError, lannoc_comstore.build_comstore_install_script, item, kind)
                        continue
                    shell, script = lannoc_comstore.build_comstore_install_script(item, kind)
                    self.assertEqual(shell, "powershell" if kind == "windows" else "bash")
                    if kind != "windows":
                        self.assertFalse([w for w in WINDOWS_ONLY if w in script], script)

    def test_package_managers_work_for_a_service_account(self):
        git = next(c for c in lannoc_comstore.COMSTORE_CATALOG if c["id"] == "app-git")
        self.assertIn("Microsoft.DesktopAppInstaller", lannoc_comstore.build_comstore_install_script(git, "windows")[1])  # LocalSystem has no winget alias
        self.assertIn("sudo -u", lannoc_comstore.build_comstore_install_script(git, "darwin")[1])  # Homebrew refuses root

    def test_nothing_sent_is_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            agents = [{"agent_id": "mac", "os": "darwin"}, {"agent_id": "gone", "os": "windows", "revoked": True}]
            sent = []
            rec = lannoc_comstore.record_comstore_deployment(Path(tmp), "app-notepadpp", ["mac", "gone", "nobody"], agents_lookup_fn=lambda: agents,
                                                 dispatch_fn=lambda *a, **k: sent.append(a) or {"ok": True, "command": {"cmd_id": "c"}})
            self.assertEqual((rec["status"], rec["dispatched_count"], sorted(rec["errors"])), ("failed", 0, ["gone", "mac", "nobody"]))
            self.assertFalse(sent)


if __name__ == "__main__":
    unittest.main()
