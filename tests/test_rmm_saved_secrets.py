"""Synthetic tests for encrypting legacy plaintext recovery keys and runbook secrets at startup."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_rmm_filevault as fv
import lannoc_rmm_saved_secrets as saved
import lannoc_rmm_store as store
import lannoc_runbook_wiki as wiki
import lannoc_secret_box as sb


class TestSecretBoxMigration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_sec_mig_")
        self.d = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_migrates_legacy_plaintext_secrets_in_place_and_is_idempotent(self) -> None:
        bl_plain = "123456-234567-345678-456789-567890-678901-789012-890123"
        fv_plain = "ABCD-EFGH-IJKL-MNOP-QRST-UVWX"
        rb_plain = "root_password=Sup3rS3cret!\n"

        # Seed legacy plaintext files
        (self.d / "rmm_agents.json").write_text(json.dumps({
            "agents": {
                "agt_1": {"id": "agt_1", "hostname": "win-01", "escrow_recovery_key": bl_plain},
                "agt_2": {"id": "agt_2", "hostname": "win-02", "escrow_recovery_key": ""},
            }
        }), encoding="utf-8")
        (self.d / "rmm_filevault_escrow.json").write_text(json.dumps({
            "agt_mac": {"agent_id": "agt_mac", "recovery_key": fv_plain, "key_hint": "****-UVWX"},
        }), encoding="utf-8")
        (self.d / "runbook_wiki.json").write_text(json.dumps([
            {"id": "kb_1", "title": "Core router", "body_md": "notes", "secret_snippet": rb_plain},
            {"id": "kb_2", "title": "Public doc", "body_md": "no secret", "secret_snippet": ""},
        ]), encoding="utf-8")

        logs: list[str] = []
        counts = saved.encrypt_saved_secrets(self.d, log=logs.append)
        self.assertEqual(counts, {"bitlocker": 1, "filevault": 1, "runbook": 1})
        self.assertEqual(len(logs), 1)

        # Plaintext must no longer appear on disk
        for fname, secret in (
            ("rmm_agents.json", bl_plain),
            ("rmm_filevault_escrow.json", fv_plain),
            ("runbook_wiki.json", rb_plain),
        ):
            raw = (self.d / fname).read_text(encoding="utf-8")
            self.assertNotIn(secret, raw)
            self.assertIn("enc:v1:", raw)

        # Values decrypt cleanly with their real purposes and consumers
        ag_data = json.loads((self.d / "rmm_agents.json").read_text(encoding="utf-8"))
        self.assertEqual(
            sb.decrypt_text(self.d, ag_data["agents"]["agt_1"]["escrow_recovery_key"], purpose="bitlocker-recovery-v1"),
            bl_plain,
        )
        fv_data = json.loads((self.d / "rmm_filevault_escrow.json").read_text(encoding="utf-8"))
        self.assertEqual(
            sb.decrypt_text(self.d, fv_data["agt_mac"]["recovery_key"], purpose="filevault-recovery-v1"),
            fv_plain,
        )
        self.assertEqual(fv.reveal_filevault_key(self.d, "agt_mac")["recovery_key"], fv_plain)
        if os.name != "nt":  # the file also holds tokens and signing keys: nobody else on the server may read it
            self.assertEqual((self.d / "rmm_agents.json").stat().st_mode & 0o077, 0)
        revealed = wiki.reveal_runbook_secret(self.d, "kb_1")
        self.assertTrue(revealed["ok"], revealed)
        self.assertEqual(revealed["secret_snippet"], rb_plain)

        # Second run is completely idempotent (0 migrated, no extra log)
        counts2 = saved.encrypt_saved_secrets(self.d, log=logs.append)
        self.assertEqual(counts2, {"bitlocker": 0, "filevault": 0, "runbook": 0})
        self.assertEqual(len(logs), 1)

    def test_an_endpoint_that_checks_in_meanwhile_is_kept(self) -> None:
        """The file is only changed under the lock of the endpoint list."""
        (self.d / "rmm_agents.json").write_text(json.dumps({"agents": {"agt_1": {"id": "agt_1", "escrow_recovery_key": "111111-222222"}}}), encoding="utf-8")
        held: list[bool] = []
        real = store._save_state

        def save(d, state):
            held.append(store._STATE_LOCK._is_owned())
            real(d, state)

        with mock.patch.object(saved, "_save_state", side_effect=save):
            self.assertEqual(saved.encrypt_saved_secrets(self.d)["bitlocker"], 1)
        self.assertEqual(held, [True])

    def test_empty_data_dir_does_not_create_key_file(self) -> None:
        counts = saved.encrypt_saved_secrets(self.d)
        self.assertEqual(counts, {"bitlocker": 0, "filevault": 0, "runbook": 0})
        self.assertFalse((self.d / sb.KEY_FILENAME).exists())


if __name__ == "__main__":
    unittest.main()
