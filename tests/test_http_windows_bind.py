"""Verify The web server does not allow port sharing on Windows (allow_reuse_address = False on nt)."""
from __future__ import annotations

import contextlib
import io
import os
import pathlib
import sys
import unittest
from http.server import BaseHTTPRequestHandler

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import serve_map  # noqa: E402


class _NoopHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


class TestMapHttpServerBind(unittest.TestCase):
    def test_allow_reuse_address_matches_platform(self):
        self.assertEqual(serve_map.OwnPortHTTPServer.allow_reuse_address, os.name != "nt")

    def test_a_cut_connection_is_no_error_in_the_log(self):
        srv = serve_map.OwnPortHTTPServer(("127.0.0.1", 0), _NoopHandler)
        self.addCleanup(srv.server_close)
        for error, logged in ((ConnectionResetError("cut"), False), (BrokenPipeError("cut"), False), (ValueError("a real fault"), True)):
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                try:
                    raise error
                except Exception:
                    srv.handle_error(None, ("192.0.2.9", 1))
            self.assertEqual("Traceback" in out.getvalue(), logged, error)

    def test_second_bind_fails_on_windows(self):
        if os.name != "nt":
            self.skipTest("Windows-specific exclusive HTTP port bind check")
        s1 = serve_map.OwnPortHTTPServer(("127.0.0.1", 0), _NoopHandler)
        try:
            port = s1.server_address[1]
            with self.assertRaises(OSError):
                s2 = serve_map.OwnPortHTTPServer(("127.0.0.1", port), _NoopHandler)
                s2.server_close()
        finally:
            s1.server_close()


if __name__ == "__main__":
    unittest.main()
