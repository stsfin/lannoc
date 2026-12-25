"""The shared Docker socket helper, against a fake Docker Engine on a Unix socket (synthetic, both directions)."""
import _paths  # noqa: F401
import json
import os
import socket
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler
try:
    from socketserver import UnixStreamServer
except ImportError:  # Windows
    UnixStreamServer = None

import lannoc_containers
import lannoc_docker_actions

CONTAINERS = [{"Id": "abc123", "Names": ["/nextcloud"], "Image": "nextcloud:31", "State": "running", "Status": "Up 2 hours", "Ports": []}]


class _FakeDocker(BaseHTTPRequestHandler):
    calls: list = []

    def address_string(self):  # Unix sockets have no client address
        return "unix"

    def log_message(self, *args):
        pass

    def do_GET(self):
        _FakeDocker.calls.append(("GET", self.path))
        body = json.dumps(CONTAINERS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        _FakeDocker.calls.append(("POST", self.path))
        self.send_response(204)
        self.end_headers()


@unittest.skipUnless(UnixStreamServer is not None and hasattr(socket, "AF_UNIX") and os.name != "nt", "needs Unix domain sockets")
class DockerSocketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_docker_")
        self.addCleanup(tmp.cleanup)
        self.sock = os.path.join(tmp.name, "docker.sock")
        self.srv = UnixStreamServer(self.sock, _FakeDocker)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        _FakeDocker.calls = []

    def test_list_containers_over_the_socket(self):
        raw, err = lannoc_containers._fetch_single_docker(self.sock)
        self.assertEqual(err, "")
        self.assertEqual(raw[0]["Names"], ["/nextcloud"])
        self.assertEqual(_FakeDocker.calls, [("GET", "/containers/json?all=1")])

    def test_container_action_over_the_socket(self):
        res = lannoc_docker_actions.run_docker_quick_action("nextcloud", "restart", sock_path=self.sock)
        self.assertEqual((res["ok"], res["status"]), (True, 204))
        self.assertEqual(_FakeDocker.calls, [("POST", "/containers/nextcloud/restart")])

    def test_both_use_the_shared_helper(self):
        import lannoc_common
        self.assertIs(lannoc_containers._UnixHTTPConnection, lannoc_common.UnixHTTPConnection)
        self.assertIs(lannoc_docker_actions._UnixHTTPConnection, lannoc_common.UnixHTTPConnection)


if __name__ == "__main__":
    unittest.main()
