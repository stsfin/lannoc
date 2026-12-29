"""Small protections that no page shows: who can read a saved configuration, headers, TLS versions, and what counts as Google."""
from __future__ import annotations

import _paths  # noqa: F401
import io
import os
import ssl
import tempfile
import unittest
from pathlib import Path

import serve_map
import z9_common
import z9_config_backup
import z9_sso


class HardeningTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Windows has no such rights")
    def test_only_the_owner_reads_a_saved_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            res = z9_config_backup.save_snapshot(Path(d), "syn-switch", "enable secret synthetic\n", ts="2026-01-02T03:04:05Z")
            file, = Path(d).rglob("*.cfg")
            self.assertTrue(res["ok"])
            self.assertEqual((file.stat().st_mode & 0o777, file.parent.stat().st_mode & 0o777), (0o600, 0o700))

    def test_a_line_break_starts_no_header(self) -> None:
        h = serve_map.Z9Handler.__new__(serve_map.Z9Handler)
        h.request_version, h.wfile = "HTTP/1.1", io.BytesIO()
        h.send_header("Content-Disposition", 'attachment; filename="a\r\nX-Syn: 1"')
        self.assertEqual(len(h._headers_buffer), 1)
        self.assertEqual(h._headers_buffer[0].count(b"\n"), 1)

    def test_old_tls_is_refused(self) -> None:
        for insecure in (True, False):
            self.assertEqual(z9_common.make_ssl_ctx(insecure).minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_what_is_google(self) -> None:
        for issuer, yes in (("https://accounts.google.com", True), ("accounts.google.com", True), ("https://accounts.google.com/", True),
                            ("https://accounts.google.com.example.net", False), ("https://idp.example.net/accounts.google.com", False),
                            ("https://syn-accounts.google.com", False), ("", False)):
            self.assertEqual(z9_sso._is_google(issuer), yes, issuer)


if __name__ == "__main__":
    unittest.main()
