"""Z9 listens on IPv4 and IPv6 together with HOST=::, and a limit on wrong passwords can't be escaped with another IPv6 address."""
import socket
import sys
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), *(str(p) for p in (ROOT / "modules").iterdir() if p.is_dir())]

from z9_common import one_caller  # noqa: E402
from z9_http_server import OwnPortHTTPServer, listen_url  # noqa: E402


class _WhoAmI(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.client_address[0].encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A002
        pass


def _ipv6_here() -> bool:
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(("::1", 0))
        return True
    except OSError:
        return False


class ListenerTests(unittest.TestCase):
    def serve(self, host):
        srv = OwnPortHTTPServer((host, 0), _WhoAmI)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_address[1]

    def ask(self, url):
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as r:
            return r.read().decode()

    @unittest.skipUnless(_ipv6_here(), "this computer has no IPv6")
    def test_both_kinds_reach_one_listener(self):
        port = self.serve("::")
        self.assertEqual(self.ask(f"http://[::1]:{port}/"), "::1")
        self.assertEqual(self.ask(f"http://127.0.0.1:{port}/"), "127.0.0.1", "never ::ffff:127.0.0.1")

    def test_ipv4_only_stays_as_it_was(self):
        port = self.serve("127.0.0.1")
        self.assertEqual(self.ask(f"http://127.0.0.1:{port}/"), "127.0.0.1")

    def test_shown_address(self):
        self.assertEqual(listen_url("http", "::", 8765), "http://[::]:8765/")
        self.assertEqual(listen_url("https", "0.0.0.0", 443), "https://0.0.0.0:443/")


class OneCallerTests(unittest.TestCase):
    def test_an_ipv6_network_is_one_caller(self):
        self.assertEqual(one_caller("2001:db8:1:2::5"), one_caller("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(one_caller("2001:db8:1:2::5"), one_caller("2001:db8:1:3::5"))
        self.assertEqual(one_caller("fe80::1%eth0"), "fe80::/64")

    def test_ipv4_and_the_own_computer_stay_single(self):
        self.assertEqual([one_caller(a) for a in ("192.0.2.1", "192.0.2.2", "::1", "")], ["192.0.2.1", "192.0.2.2", "::1", ""])


if __name__ == "__main__":
    unittest.main()
