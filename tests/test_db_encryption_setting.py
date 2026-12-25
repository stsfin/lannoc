"""Tests for Business Mode database encryption setting (detect_tls_mode / apply_tls_mode / save_business_config)."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core",):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import business_mode as bm  # noqa: E402


class TestDbEncryptionSetting(unittest.TestCase):
    def test_detect_and_apply_postgres_mysql_mssql_sqlite(self):
        self.assertEqual(bm.detect_tls_mode("sqlite://business.db"), "")
        self.assertEqual(bm.apply_tls_mode("sqlite://business.db", "verify-full"), "sqlite://business.db")

        pg = "postgresql://u:p@word@192.168.50.10:5432/lanmap"
        self.assertEqual(bm.detect_tls_mode(pg), "prefer")
        pg_v = bm.apply_tls_mode(pg, "verify-full")
        self.assertEqual(pg_v, "postgresql://u:p@word@192.168.50.10:5432/lanmap?sslmode=verify-full")
        self.assertEqual(bm.detect_tls_mode(pg_v), "verify-full")

        pg_d = bm.apply_tls_mode(pg_v + "&connect_timeout=5", "disable")
        self.assertIn("connect_timeout=5", pg_d)
        self.assertIn("sslmode=disable", pg_d)
        self.assertNotIn("verify-full", pg_d)

        my = "mysql://u:pass@192.168.50.10:3306/lanmap?sslmode=require"
        self.assertEqual(bm.detect_tls_mode(my), "require")

        ms = "mssql://sa:pass@192.168.50.10:1433/lanmap"
        self.assertEqual(bm.detect_tls_mode(ms), "require")
        ms_v = bm.apply_tls_mode(ms, "verify-full")
        self.assertIn("trustServerCertificate=false", ms_v)
        self.assertEqual(bm.detect_tls_mode(ms_v), "verify-full")

    def test_the_page_says_what_the_client_does(self):
        """The choice shown must be the one the connection uses: a wrong one would look safe and not be."""
        from mssql_client import MSSQLWireClient
        from pg_client import parse_pg_dsn
        for said in ("true", "yes", "1", "false", "no", "off", ""):
            dsn = f"mssql://u:p@192.0.2.1/x?trustServerCertificate={said}"
            self.assertEqual(bm.detect_tls_mode(dsn) == "require", MSSQLWireClient(dsn).trust_cert, said)
        for mode in ("prefer", "require", "verify-full", "disable"):
            self.assertEqual(parse_pg_dsn(bm.apply_tls_mode("postgresql://u:p@192.0.2.1/x?sslmode=require", mode))["sslmode"], mode)

    def test_save_business_config_updates_tls_without_retyping_dsn(self):
        saved: dict = {}
        bm.save_business_config(saved, {"enabled": True, "dsn": "postgresql://u:secret@192.168.50.10:5432/lanmap", "tlsMode": "require"})
        self.assertIn("sslmode=require", saved["businessMode"]["dsn"])
        # Change only tlsMode -> keeps saved password and updates sslmode
        pub = bm.save_business_config(saved, {"tlsMode": "verify-full"})
        self.assertEqual(pub["tlsMode"], "verify-full")
        self.assertIn("u:secret@", saved["businessMode"]["dsn"])
        self.assertIn("sslmode=verify-full", saved["businessMode"]["dsn"])


if __name__ == "__main__":
    unittest.main()
