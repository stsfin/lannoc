"""Tests for encrypting BitLocker and FileVault recovery keys at rest on disk."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_rmm_agent as rmm  # noqa: E402
import lannoc_rmm_alerts as rmm_alerts  # noqa: E402
import lannoc_rmm_filevault as fv  # noqa: E402
import lannoc_rmm_inventory as inv  # noqa: E402


class RecoveryKeyEncryptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {
                "ag-win": {"agent_id": "ag-win", "hostname": "WIN-1", "os": "Windows 11"},
                "ag-mac": {"agent_id": "ag-mac", "hostname": "MAC-1", "os": "macOS 15"},
            }
            rmm._save_state(self.d, st)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_filevault_key_encrypted_on_disk_and_revealed(self) -> None:
        prk = "ABCD-1234-EFGH-5678-IJKL-9012"
        res = fv.store_filevault_escrow(self.d, "ag-mac", recovery_key=prk, filevault_enabled=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["posture"]["key_hint"], "****-9012")
        self.assertNotIn("recovery_key", res["posture"])

        raw_file = (self.d / "rmm_filevault_escrow.json").read_text(encoding="utf-8")
        self.assertNotIn(prk, raw_file)
        self.assertIn("enc:v1:", raw_file)

        rev = fv.reveal_filevault_key(self.d, "ag-mac", actor="admin", reason="test")
        self.assertEqual(rev["recovery_key"], prk)

        # Updating posture flags without recovery_key preserves the encrypted key and hint
        res2 = fv.store_filevault_escrow(self.d, "ag-mac", sip_enabled=True)
        self.assertEqual(res2["posture"]["key_hint"], "****-9012")
        self.assertEqual(fv.reveal_filevault_key(self.d, "ag-mac")["recovery_key"], prk)

    def test_bitlocker_key_encrypted_on_disk_and_revealed(self) -> None:
        bl = "123456-234567-345678-456789-567890-678901-789012-890123"
        rmm_alerts.handle_script_callback(
            self.d,
            "ag-win",
            {"action": "report_inventory", "encryption": {"status": "encrypted", "method": "BitLocker", "recovery_key": bl}},
        )
        raw_agents = (self.d / "rmm_agents.json").read_text(encoding="utf-8")
        self.assertNotIn(bl, raw_agents)
        self.assertIn("enc:v1:", raw_agents)

        rev = inv.reveal_escrow_recovery_key(self.d, "ag-win", actor="admin")
        self.assertTrue(rev["ok"])
        self.assertEqual(rev["recovery_key"], bl)

    def test_legacy_plaintext_keys_still_readable(self) -> None:
        (self.d / "rmm_filevault_escrow.json").write_text(
            json.dumps({"ag-mac": {"agent_id": "ag-mac", "recovery_key": "OLD1-OLD2-OLD3-OLD4"}}),
            encoding="utf-8",
        )
        self.assertEqual(fv.reveal_filevault_key(self.d, "ag-mac")["recovery_key"], "OLD1-OLD2-OLD3-OLD4")


if __name__ == "__main__":
    unittest.main()
