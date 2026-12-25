"""Tests for per-module context help registry (window.LanMapHelp) and Private CA help topic."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestModuleHelpRegistry(unittest.TestCase):
    def test_help_registry_api_and_queue_draining(self) -> None:
        infra = (ROOT / "modules" / "map" / "lannoc-infra.js").read_text(encoding="utf-8")
        for sym in ("window.LanMapHelp", "registerTopic:", "registerSettingsTopic:", "window.__LanMapHelpQueue", "MODULE_HELP_DETECTORS"):
            self.assertIn(sym, infra)

    def test_private_ca_topic_registered_with_crl_and_key_backup_guidance(self) -> None:
        ext = (ROOT / "modules" / "rmm" / "lannoc-rmm-extensions.js").read_text(encoding="utf-8")
        self.assertIn('key: "private_ca"', ext)
        self.assertIn("v90HelpTPrivateCa", ext)
        self.assertIn("v90HelpPrivateCa1", ext)
        self.assertIn("v90HelpPrivateCa2", ext)
        self.assertIn("/api/v62/ca/crl.pem", ext)
        self.assertIn("root.key.pem", ext)


if __name__ == "__main__":
    unittest.main()
