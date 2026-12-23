"""Checkmk against a made-up site, and the shared rules for requests that carry a password."""
import _paths  # noqa: F401
import json
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import checkmk_client as cmk
from lannoc_common import KeyedError, open_url, secret_for


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        srv = self.server
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n)) if n else None
        srv.seen.append((self.command, self.path, body))
        if self.path.startswith("/moved"):
            return self.answer(302, {}, Location=f"http://127.0.0.1:{srv.server_port}/elsewhere?token=x")
        if not self.path.startswith(f"/syn/check_mk/api/{srv.api}/"):
            return self.answer(404, {"title": "Not Found"})
        if self.headers["Authorization"] != "Bearer auto SYN":
            return self.answer(401, {"title": "Unauthorized"})
        path = self.path.split(f"/{srv.api}", 1)[1]
        if path == "/version":
            return self.answer(200, {"edition": "cre", "versions": {"checkmk": "2.4.0p1"}})
        if self.command == "POST" and "/collections/all" in path and not srv.post_query:
            return self.answer(405, {"title": "Method not allowed"})
        if path.startswith("/domain-types/host/"):
            return self.rows([{"name": "web", "state": 0}, {"name": "db", "state": 1}])
        if path.startswith("/domain-types/service/"):
            return self.rows([{"host_name": "web", "description": "CPU", "state": 1}, {"host_name": "web", "description": "Disk", "state": 2, "acknowledged": 1},
                              {"host_name": "web", "description": "Ping", "state": 0}])
        return self.answer(204, None)

    do_POST = do_GET

    def rows(self, rows):
        self.answer(200, {"value": [{"id": str(i), "extensions": r} for i, r in enumerate(rows)]})

    def answer(self, status, obj, **headers):
        raw = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_a):
        pass


class CheckmkTests(unittest.TestCase):
    def setUp(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        self.srv.seen, self.srv.api, self.srv.post_query = [], "1.0", True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        self.cfg = {"enabled": True, "url": self.url, "site": "syn", "username": "auto", "secret": "SYN"}

    def fails(self, call, *args):
        with self.assertRaises(KeyedError) as e:
            call(*args)
        return e.exception.key

    def test_live_states_in_old_and_new_versions(self):
        for post_query, api in ((True, "1.0"), (False, "1.0"), (True, "v1")):
            self.srv.post_query, self.srv.api = post_query, api
            cmk._api_version.clear()
            res = cmk.fetch_checkmk_summary(self.cfg)
            self.assertEqual([res["counts"][k] for k in ("hosts", "down", "ok", "warn", "crit")], [2, 1, 1, 1, 1])
            self.assertEqual([(p["state_label"], p["host_name"], p["service"]) for p in res["problems"]],
                             [("DOWN", "db", ""), ("WARN", "web", "CPU"), ("CRIT", "web", "Disk")], "acknowledged ones last")

    def test_connection_says_what_is_wrong(self):
        self.assertEqual(cmk.test_checkmk_connection(self.cfg)["host_count"], 2)
        self.assertEqual(self.fails(cmk.test_checkmk_connection, {**self.cfg, "secret": "wrong"}), "cmkErrLogin")
        self.assertEqual(self.fails(cmk.test_checkmk_connection, {**self.cfg, "secret": ""}), "cmkErrSetup")

    def test_acknowledge_host_and_service(self):
        cmk.acknowledge_checkmk_problem(self.cfg, "db")
        cmk.acknowledge_checkmk_problem(self.cfg, "web", "CPU")
        sent = [(p.rsplit("/", 1)[1], b["acknowledge_type"], b.get("service_description")) for _, p, b in self.srv.seen]
        self.assertEqual(sent, [("host", "host", None), ("service", "service", "CPU")])

    def test_redirect_never_gets_the_password(self):
        req = urllib.request.Request(self.url + "/moved", headers={"Authorization": "Bearer SYN"})
        with self.assertRaises(KeyedError) as e:
            open_url(req, 5)
        self.assertEqual(e.exception.key, "errRedirected")
        self.assertNotIn("token=x", str(e.exception))
        self.assertEqual([p for _, p, _ in self.srv.seen], ["/moved"], "the other address was not asked")

    def test_saved_secret_stays_with_its_server(self):
        self.assertEqual(secret_for("", "SYN", "https://a.example/x", "https://A.example:443/y"), "SYN")
        self.assertEqual(secret_for("new", "SYN", "https://b.example", "https://a.example"), "new")
        self.assertEqual(self.fails(secret_for, "", "SYN", "https://b.example", "https://a.example"), "errSecretNewAddress")


if __name__ == "__main__":
    unittest.main()
