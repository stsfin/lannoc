"""Certificates nobody vouches for: every checker must still read their dates (made-up certificates, local TLS server)."""
import _paths  # noqa: F401
import datetime
import json
import ssl
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import cert_domain_tracker as tracker
import z9_cert_info as info
import z9_proxy_routes as proxy
import z9_services as services
import z9_p256_certs
import z9_tls_radar as radar
import z9_certificate_watch as watchtower


class _Hello(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def log_message(self, *a):
        pass


def make_cert(days_from_now: int):
    """A 30-day self-signed certificate that runs out `days_from_now` days from now (negative: it already has)."""
    real = datetime.datetime

    class Shifted(real):
        @classmethod
        def now(cls, tz=None):
            return real.now(tz) + datetime.timedelta(days=days_from_now - 30, hours=1)

    with mock.patch.object(z9_p256_certs.datetime, "datetime", Shifted):
        return z9_p256_certs.generate_self_signed_p256_cert(["localhost", "127.0.0.1"], days=30)


class CertificateDatesTests(unittest.TestCase):
    def serve(self, days_from_now):
        tmp = tempfile.TemporaryDirectory(prefix="z9_cert_")
        self.addCleanup(tmp.cleanup)
        cert, key = make_cert(days_from_now)
        (Path(tmp.name) / "c.pem").write_text(cert, encoding="ascii")
        (Path(tmp.name) / "k.pem").write_text(key, encoding="ascii")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(Path(tmp.name) / "c.pem", Path(tmp.name) / "k.pem")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Hello)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        srv.handle_error = lambda *a: None  # probes hang up right after the handshake
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def test_self_signed_certificate_shows_its_days_everywhere(self):
        port = self.serve(20)
        r = radar.probe_tls_endpoint("127.0.0.1", port)
        self.assertEqual((r["days_left"], r["severity"]), (20, "warning"))
        self.assertEqual(proxy._probe_tls_days("127.0.0.1", port), 20)
        self.assertEqual(watchtower._inspect_tls("127.0.0.1", port)["daysLeft"], 20)
        self.assertEqual(tracker.check_ssl_cert("127.0.0.1", port)["daysLeft"], 20)

    def test_expired_certificate_is_called_expired(self):
        port = self.serve(-3)
        r = radar.probe_tls_endpoint("127.0.0.1", port)
        self.assertEqual((r["days_left"], r["severity"]), (-3, "expired"))
        self.assertEqual(proxy._probe_tls_days("127.0.0.1", port), -3)
        self.assertEqual(watchtower._inspect_tls("127.0.0.1", port)["daysLeft"], -3)

    def test_service_check_reads_the_certificate_and_still_the_answer(self):
        port = self.serve(20)
        _, r = services._probe_single_service("s1", "127.0.0.1", port, "web", "https", 3.0, "")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["certDaysLeft"], 20)

    def test_unreadable_input_gives_nothing(self):
        self.assertEqual(info.decode_certificate(b"not a certificate"), {})
        self.assertEqual(info.decode_certificate(None), {})
        self.assertIsNone(info.days_left({}))
        self.assertIsNone(info.days_left({"notAfter": "soon"}))

    def test_one_failing_target_does_not_stop_the_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "topology.json").write_text(json.dumps({"nodes": []}), encoding="utf-8")
            for i in range(30):
                radar.add_target(d, f"host{i}.example.com", 443, "")

            def fn(host, port):
                if host == "host3.example.com":
                    raise OSError("no route")
                return {"ok": True, "host": host, "port": port, "severity": "ok", "days_left": 90}

            rows = {t["host"]: t for t in radar.scan_all_targets(d, probe_fn=fn)["targets"]}
        self.assertEqual(len(rows), 30)
        text = {h: json.dumps(t) for h, t in rows.items()}
        self.assertIn("no route", text["host3.example.com"])
        self.assertTrue(all(f'"{h}"' in x for h, x in text.items()))  # every answer went to its own target


if __name__ == "__main__":
    unittest.main()
