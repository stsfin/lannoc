"""Tests for Private CA signed X.509 CRL and encrypted root key export/import."""
from __future__ import annotations

import sys
import tempfile
import unittest

import live_server
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import z9_private_ca as ca  # noqa: E402


class PrivateCaCrlAndBackupTests(unittest.TestCase):
    def test_crl_includes_revoked_cert_and_encrypted_backup_restores_ca(self) -> None:
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            d1, d2 = Path(td1), Path(td2)
            self.assertIsNone(ca.build_crl(d1))

            init_res = ca.init_private_ca(d1, root_cn="Synthetic Root CA")
            self.assertTrue(init_res["ok"])
            issued = ca.issue_internal_cert(d1, "nas.lan", sans=["192.0.2.50"])
            self.assertTrue(issued["ok"])
            cert_id = issued["cert"]["cert_id"]
            serial_int = int(issued["cert"]["serial"], 16)
            serial_bytes = serial_int.to_bytes((serial_int.bit_length() + 7) // 8, "big")

            # Empty CRL before revocation
            pem0, der0 = ca.build_crl(d1)
            self.assertIn("-----BEGIN X509 CRL-----", pem0)
            self.assertNotIn(serial_bytes, der0)

            # Revoke and verify serial appears in signed CRL
            self.assertTrue(ca.revoke_internal_cert(d1, cert_id)["ok"])
            pem1, der1 = ca.build_crl(d1)
            self.assertIn("-----BEGIN X509 CRL-----", pem1)
            self.assertIn(serial_bytes, der1)

            # Export root key backup: short passphrase refused
            self.assertFalse(ca.export_root_key_backup(d1, "short")["ok"])
            exp = ca.export_root_key_backup(d1, "very-strong-ca-pass")
            self.assertTrue(exp["ok"])

            # Wrong passphrase refused on import
            self.assertFalse(ca.import_root_key_backup(d2, exp["data_b64"], "wrong-pass")["ok"])

            # Correct passphrase restores full CA + root key on fresh server and can issue new certs
            imp = ca.import_root_key_backup(d2, exp["data_b64"], "very-strong-ca-pass")
            self.assertTrue(imp["ok"])
            self.assertEqual(imp["root_cn"], "Synthetic Root CA")
            self.assertEqual(imp["fingerprint_sha256"], init_res["fingerprint_sha256"])
            issued2 = ca.issue_internal_cert(d2, "switch.lan")
            self.assertTrue(issued2["ok"])
            self.assertIn("-----BEGIN CERTIFICATE-----", issued2["cert_pem"])


class CrlAddressTests(live_server.LiveServerCase):
    def test_programs_read_the_list_without_a_sign_in(self) -> None:
        ca.init_private_ca(self.d, root_cn="Synthetic Root CA")
        for path in ("/api/v62/ca/crl.pem", "/api/v62/ca/crl.der"):
            self.assertEqual(self.raw("GET", path, token=False)[0], 200, path)
        self.assertEqual(self.raw("GET", "/api/v62/ca/status", token=False)[0], 401)


class ReplaceTests(unittest.TestCase):
    def test_another_root_is_replaced_only_when_told(self):
        import tempfile
        from pathlib import Path
        import z9_private_ca as pca
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            one, two = Path(a), Path(b)
            pca.init_private_ca(one)
            pca.init_private_ca(two)
            data = pca.export_root_key_backup(one, "syn-passphrase")["data_b64"]
            before = pca._key_file(two).read_text()
            res = pca.import_root_key_backup(two, data, "syn-passphrase")
            self.assertEqual((res["ok"], res["error_key"], pca._key_file(two).read_text() == before), (False, "caErrReplace", True))
            self.assertTrue(pca.import_root_key_backup(two, data, "syn-passphrase", replace=True)["ok"])
            self.assertEqual(pca._key_file(two).read_text(), pca._key_file(one).read_text())


if __name__ == "__main__":
    unittest.main()
