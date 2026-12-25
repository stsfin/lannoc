"""Tests for encrypting secret PSA custom fields at rest on disk."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_psa_ext as psa  # noqa: E402


class SecretCustomFieldsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_secret_encrypted_on_disk_and_roundtrips(self) -> None:
        psa.save_custom_field_def(self.d, {"key": "bitlocker_pin", "label": "BitLocker", "scope": "asset", "field_type": "secret"})
        psa.save_custom_field_def(self.d, {"key": "rack_note", "label": "Note", "scope": "asset", "field_type": "text"})

        secret_val = "s3cr3t-äöå-991234!"
        psa.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": secret_val, "rack_note": "Rack B2"})

        raw_file = (self.d / "z9_psa_ext.json").read_text(encoding="utf-8")
        self.assertNotIn(secret_val, raw_file)
        stored = json.loads(raw_file)["custom_field_values"]["asset:ag-1"]
        self.assertTrue(str(stored["bitlocker_pin"]).startswith("enc:v1:"))
        self.assertEqual(stored["rack_note"], "Rack B2")

        redacted = psa.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=True)
        self.assertEqual(redacted["values"]["bitlocker_pin"], "••••••••")
        self.assertEqual(redacted["values"]["rack_note"], "Rack B2")

        plain = psa.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=False)
        self.assertEqual(plain["values"]["bitlocker_pin"], secret_val)

        # __KEEP__ preserves the encrypted value intact
        psa.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": "__KEEP__", "rack_note": "Rack B3"})
        plain2 = psa.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=False)
        self.assertEqual(plain2["values"]["bitlocker_pin"], secret_val)
        self.assertEqual(plain2["values"]["rack_note"], "Rack B3")

        # Clearing a secret stores empty string and does not redact
        psa.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": ""})
        cleared = psa.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=True)
        self.assertEqual(cleared["values"]["bitlocker_pin"], "")

    def test_type_change_migrates_existing_values(self) -> None:
        psa.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "text"})
        psa.set_custom_field_values(self.d, "customer", "cust-1", {"api_tok": "plain-token-42"})

        # Upgrade text -> secret encrypts stored value on disk
        psa.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "secret"})
        raw_file = (self.d / "z9_psa_ext.json").read_text(encoding="utf-8")
        self.assertNotIn("plain-token-42", raw_file)
        self.assertEqual(psa.get_custom_field_values(self.d, "customer", "cust-1", redact_secrets=False)["values"]["api_tok"], "plain-token-42")

        # Downgrade secret -> text decrypts stored value cleanly
        psa.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "text"})
        self.assertEqual(psa.get_custom_field_values(self.d, "customer", "cust-1", redact_secrets=True)["values"]["api_tok"], "plain-token-42")

    def test_legacy_plaintext_and_tampered_ciphertext(self) -> None:
        psa.save_custom_field_def(self.d, {"key": "old_key", "scope": "asset", "field_type": "secret"})
        st = json.loads((self.d / "z9_psa_ext.json").read_text(encoding="utf-8"))
        st["custom_field_values"]["asset:legacy"] = {"old_key": "legacy-plain"}
        (self.d / "z9_psa_ext.json").write_text(json.dumps(st), encoding="utf-8")

        self.assertEqual(psa.get_custom_field_values(self.d, "asset", "legacy", redact_secrets=True)["values"]["old_key"], "••••••••")
        self.assertEqual(psa.get_custom_field_values(self.d, "asset", "legacy", redact_secrets=False)["values"]["old_key"], "legacy-plain")

        # Tampered blob returns empty string rather than leaking garbage or crashing
        psa.set_custom_field_values(self.d, "asset", "tampered", {"old_key": "valid-secret"})
        st2 = json.loads((self.d / "z9_psa_ext.json").read_text(encoding="utf-8"))
        enc_val = st2["custom_field_values"]["asset:tampered"]["old_key"]
        st2["custom_field_values"]["asset:tampered"]["old_key"] = enc_val[:-2] + ("AA" if not enc_val.endswith("AA") else "BB")
        (self.d / "z9_psa_ext.json").write_text(json.dumps(st2), encoding="utf-8")
        self.assertEqual(psa.get_custom_field_values(self.d, "asset", "tampered", redact_secrets=False)["values"]["old_key"], "")


if __name__ == "__main__":
    unittest.main()
