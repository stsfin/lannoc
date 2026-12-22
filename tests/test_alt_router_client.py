"""The UniFi, OPNsense, Omada and FRITZ!Box clients of the router card against small synthetic routers over HTTP: the right
sign-in gets the clients, a wrong password is an error and never "0 clients"."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import hashlib
import http.server
import json
import re
import socket
import threading
import unittest
from unittest import mock

import lannoc_alt_router as alt

USER, PW = "syn-user", "syn-right"
MAC = "02:00:00:00:00:05"


class Router(http.server.BaseHTTPRequestHandler):
    def reply(self, body, status=200, headers=()):
        raw = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def digest_ok(self):
        f = dict(re.findall(r'(\w+)="?([^",]+)"?', self.headers.get("Authorization") or ""))
        if not str(self.headers.get("Authorization") or "").startswith("Digest "):
            return False
        md5 = lambda s: hashlib.md5(s.encode()).hexdigest()
        ha1, ha2 = md5(f"{USER}:{f['realm']}:{PW}"), md5(f"{self.command}:{f['uri']}")
        return f["username"] == USER and f["response"] == md5(f"{ha1}:{f['nonce']}:{f['nc']}:{f['cnonce']}:{f['qop']}:{ha2}")

    def do_GET(self):
        self.do_POST()

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8")
        p = self.path.split("?")[0]
        if p == "/upnp/control/hosts":  # FRITZ!Box: digest sign-in only
            if not self.digest_ok():
                return self.reply("", 401, [("WWW-Authenticate", 'Digest realm="F!Box SOAP-Auth", nonce="syn-nonce", algorithm=MD5, qop="auth"')])
            if "GetHostNumberOfEntries" in data:
                return self.reply("<NewHostNumberOfEntries>2</NewHostNumberOfEntries>")
            on = "<NewIndex>0<" in data
            return self.reply(f"<NewActive>{int(on)}</NewActive><NewMACAddress>{MAC if on else '02:00:00:00:00:06'}</NewMACAddress>"
                              "<NewIPAddress>192.0.2.5</NewIPAddress><NewHostName>syn-laptop</NewHostName><NewInterfaceType>802.11</NewInterfaceType>")
        if p.startswith("/api/diagnostics/") or p.startswith("/api/dhcpv4/"):  # OPNsense: API key and secret
            if self.headers.get("Authorization") != "Basic " + base64.b64encode(f"{USER}:{PW}".encode()).decode():
                return self.reply({"status": 401}, 401)
            return self.reply([{"mac": MAC, "ip": "192.0.2.5"}] if "getArp" in p else {"rows": []})
        if p == "/api/auth/login":  # UniFi OS
            good = json.loads(data) == {"username": USER, "password": PW}
            return self.reply({}, 200 if good else 401, [("Set-Cookie", "TOKEN=syn; Path=/")] if good else ())
        if p.startswith("/proxy/network/api/s/default/stat/"):
            if "TOKEN=syn" not in str(self.headers.get("Cookie")):
                return self.reply({}, 401)
            return self.reply({"data": [{"mac": MAC, "ip": "192.0.2.5", "rssi": -50}] if p.endswith("sta") else []})
        if p == "/api/info":  # Omada
            return self.reply({"result": {"omadacId": "syncid"}})
        if p == "/syncid/api/v2/login":
            good = json.loads(data) == {"username": USER, "password": PW}
            return self.reply({"errorCode": 0, "result": {"token": "syn"}} if good else {"errorCode": -30109, "msg": "Invalid username or password."})
        if p == "/syncid/api/v2/sites":
            return self.reply({"result": {"data": [{"id": "s1"}]}})
        if p == "/syncid/api/v2/sites/s1/clients":
            return self.reply({"result": {"data": [{"mac": MAC, "ip": "192.0.2.5", "wireless": True}]}})
        return self.reply({}, 404)

    def log_message(self, *a):
        pass


class AltRouterClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Router)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        real = socket.create_connection

        def connect(addr, *a, **k):  # the FRITZ!Box port is fixed: connect to the synthetic one instead
            return real((addr[0], self.port) if addr[1] == 49000 else addr, *a, **k)
        p = mock.patch.object(socket, "create_connection", connect)
        p.start()
        self.addCleanup(p.stop)

    def read(self, brand, pw=PW):
        return alt.fetch_alt_router_sync(brand, "127.0.0.1", self.port, False, False, USER, pw)

    def test_right_sign_in_gets_the_clients(self):
        for brand in ("unifi", "opnsense", "omada", "fritzbox"):
            with self.subTest(brand):
                res = self.read(brand)
                self.assertEqual((res["ok"], [(c["mac"], c["ip"]) for c in res["clients"]]), (True, [(MAC, "192.0.2.5")]), res)

    def test_wrong_password_is_an_error(self):
        for brand in ("unifi", "opnsense", "omada", "fritzbox"):
            with self.subTest(brand):
                try:
                    res = self.read(brand, "syn-wrong")
                except Exception as exc:
                    res = {"ok": False, "error": str(exc)}
                self.assertFalse(res["ok"], res)
                self.assertTrue(res["error"])
                self.assertNotIn("syn-wrong", res["error"])


if __name__ == "__main__":
    unittest.main()
