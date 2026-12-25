"""Tests for encrypting secret PSA custom fields at rest on disk."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_custom_fields  # noqa: E402
import lannoc_psa_billing  # noqa: E402
import lannoc_secret_fields  # noqa: E402


class SecretCustomFieldsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_whole_value_or_none(self) -> None:
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "SSH Key", "scope": "asset", "field_type": "secret"})
        key = "k" * 3000
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "a", {"SSH Key": key})  # written like the field was
        self.assertNotIn(key[:100], (self.d / "z9_psa_ext.json").read_text(encoding="utf-8"))
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "a", redact_secrets=False)["values"], {"ssh_key": key})
        self.assertEqual(lannoc_custom_fields.set_custom_field_values(self.d, "asset", "a", {"ssh_key": "k" * 9000})["error_key"], "psaErrValueLong")
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "a", {"ssh_key": None})
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "a", redact_secrets=False)["values"], {"ssh_key": ""})

    def test_a_value_is_not_filled_in_again(self) -> None:
        out = lannoc_custom_fields.substitute_script_variables("{{asset.note}} {{customer.pw}} {{asset.gone}} {{x}}", {"x": "{{customer.pw}}"}, {"note": "{{customer.pw}}"}, {"pw": "s"})
        self.assertEqual(out, "{{customer.pw}} s {{asset.gone}} {{customer.pw}}")

    def test_secret_encrypted_on_disk_and_roundtrips(self) -> None:
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "bitlocker_pin", "label": "BitLocker", "scope": "asset", "field_type": "secret"})
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "rack_note", "label": "Note", "scope": "asset", "field_type": "text"})

        secret_val = "s3cr3t-äöå-991234!"
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": secret_val, "rack_note": "Rack B2"})

        raw_file = (self.d / "z9_psa_ext.json").read_text(encoding="utf-8")
        self.assertNotIn(secret_val, raw_file)
        stored = json.loads(raw_file)["custom_field_values"]["asset:ag-1"]
        self.assertTrue(str(stored["bitlocker_pin"]).startswith("enc:v1:"))
        self.assertEqual(stored["rack_note"], "Rack B2")

        redacted = lannoc_custom_fields.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=True)
        self.assertEqual(redacted["values"]["bitlocker_pin"], "••••••••")
        self.assertEqual(redacted["values"]["rack_note"], "Rack B2")

        plain = lannoc_custom_fields.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=False)
        self.assertEqual(plain["values"]["bitlocker_pin"], secret_val)

        # __KEEP__ preserves the encrypted value intact
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": "__KEEP__", "rack_note": "Rack B3"})
        plain2 = lannoc_custom_fields.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=False)
        self.assertEqual(plain2["values"]["bitlocker_pin"], secret_val)
        self.assertEqual(plain2["values"]["rack_note"], "Rack B3")

        # Clearing a secret stores empty string and does not redact
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "ag-1", {"bitlocker_pin": ""})
        cleared = lannoc_custom_fields.get_custom_field_values(self.d, "asset", "ag-1", redact_secrets=True)
        self.assertEqual(cleared["values"]["bitlocker_pin"], "")

    def test_type_change_migrates_existing_values(self) -> None:
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "text"})
        lannoc_custom_fields.set_custom_field_values(self.d, "customer", "cust-1", {"api_tok": "plain-token-42"})

        # Upgrade text -> secret encrypts stored value on disk
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "secret"})
        raw_file = (self.d / "z9_psa_ext.json").read_text(encoding="utf-8")
        self.assertNotIn("plain-token-42", raw_file)
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "customer", "cust-1", redact_secrets=False)["values"]["api_tok"], "plain-token-42")

        # Downgrade secret -> text decrypts stored value cleanly
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "api_tok", "scope": "customer", "field_type": "text"})
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "customer", "cust-1", redact_secrets=True)["values"]["api_tok"], "plain-token-42")

    def test_legacy_plaintext_and_tampered_ciphertext(self) -> None:
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "old_key", "scope": "asset", "field_type": "secret"})
        st = json.loads((self.d / "z9_psa_ext.json").read_text(encoding="utf-8"))
        st["custom_field_values"]["asset:legacy"] = {"old_key": "legacy-plain"}
        (self.d / "z9_psa_ext.json").write_text(json.dumps(st), encoding="utf-8")

        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "legacy", redact_secrets=True)["values"]["old_key"], "••••••••")
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "legacy", redact_secrets=False)["values"]["old_key"], "legacy-plain")

        # Tampered blob returns empty string rather than leaking garbage or crashing
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "tampered", {"old_key": "valid-secret"})
        st2 = json.loads((self.d / "z9_psa_ext.json").read_text(encoding="utf-8"))
        enc_val = st2["custom_field_values"]["asset:tampered"]["old_key"]
        st2["custom_field_values"]["asset:tampered"]["old_key"] = enc_val[:-2] + ("AA" if not enc_val.endswith("AA") else "BB")
        (self.d / "z9_psa_ext.json").write_text(json.dumps(st2), encoding="utf-8")
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "tampered", redact_secrets=False)["values"]["old_key"], "")

    def test_values_of_an_older_version_are_encrypted_at_the_first_read(self) -> None:
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "k", "scope": "asset", "field_type": "secret"})
        f = self.d / "z9_psa_ext.json"
        st = json.loads(f.read_text(encoding="utf-8"))
        st["custom_field_values"] = {"asset:a": {"k": "old-plain", "note": "open"}, "customer:c": {"k": "not-secret-there"}}
        f.write_text(json.dumps(st), encoding="utf-8")
        lannoc_psa_billing.get_psa_summary(self.d)
        text = f.read_text(encoding="utf-8")
        self.assertNotIn("old-plain", text)
        self.assertIn("not-secret-there", text)
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "a", redact_secrets=False)["values"], {"k": "old-plain", "note": "open"})

    def test_a_damaged_key_is_not_replaced_and_no_script_runs_without_its_secret(self) -> None:
        import lannoc_rmm_agent as rmm
        from lannoc_common import KeyedError
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "pw", "scope": "asset", "field_type": "secret"})
        lannoc_custom_fields.set_custom_field_values(self.d, "asset", "a", {"pw": "enc:v1:typed", "note": "n"})
        self.assertEqual(rmm._fill_custom_field_placeholders(self.d, "a", "", "x {{asset.pw}}"), ("x enc:v1:typed", True))
        key = self.d / lannoc_secret_fields._KEY_FILENAME
        good = key.read_text(encoding="ascii")
        for bad in ("damaged", None):
            key.write_text(bad, encoding="ascii") if bad else key.unlink()
            with self.assertRaises(KeyedError) as ctx:
                rmm._fill_custom_field_placeholders(self.d, "a", "", "x {{asset.pw}}")
            self.assertEqual(ctx.exception.key, "psaErrSecretKey")
            self.assertEqual(rmm._fill_custom_field_placeholders(self.d, "a", "", "x {{asset.note}}")[0], "x n")
            with self.assertRaises(KeyedError):  # as text the value would be lost
                lannoc_custom_fields.save_custom_field_def(self.d, {"key": "pw", "scope": "asset", "field_type": "text"})
            if bad:
                with self.assertRaises(KeyedError):
                    lannoc_custom_fields.set_custom_field_values(self.d, "asset", "a", {"pw": "new"})
                self.assertEqual(key.read_text(encoding="ascii"), bad)
        key.write_text(good, encoding="ascii")
        self.assertEqual(lannoc_custom_fields.get_custom_field_values(self.d, "asset", "a", redact_secrets=False)["values"]["pw"], "enc:v1:typed")


if __name__ == "__main__":
    unittest.main()
