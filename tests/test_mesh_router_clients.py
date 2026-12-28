"""Clients of Deco, Huawei, VyOS, Inteno and Zyxel gateways: against made-up devices that check the sign-in as the real ones do."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import hashlib
import hmac
import json
import random
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import fiber_ont_client as fiber
import router_fw_client as rfw
import z9_huawei
import z9_mesh_routers as mesh
import z9_network_devices as nd
from z9_alt_router import as_snapshot
from z9_common import KeyedError
from z9_tplink import _aes128_cbc_decrypt, _aes128_cbc_encrypt

PASSWORD = "syn-pass-1"


def _prime(bits: int, rnd: random.Random) -> int:
    while True:
        n = rnd.getrandbits(bits) | 1 | (3 << (bits - 2))
        if n % 65537 != 1 and all(pow(a, n - 1, n) == 1 for a in (2, 3, 5, 7, 11, 13)):
            return n


class _Key:
    def __init__(self, bits: int) -> None:
        rnd = random.Random(bits)
        p, q = _prime(bits // 2, rnd), _prime(bits // 2, rnd)
        self.n, self.d, self.size = p * q, pow(65537, -1, (p - 1) * (q - 1)), bits // 8

    def public(self) -> list[str]:
        return [format(self.n, "x"), "010001"]

    def open(self, text: str) -> str:
        out = b""
        for i in range(0, len(text), self.size * 2):
            block = pow(int(text[i:i + self.size * 2], 16), self.d, self.n).to_bytes(self.size, "big")
            assert block[:2] == b"\x00\x02"
            out += block[block.index(b"\x00", 2) + 1:]
        return out.decode()


class _Device(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def _send(self, text: str, cookie: str = "") -> None:
        self.send_response(200)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(text.encode())))
        self.end_headers()
        self.wfile.write(text.encode())

    def do_GET(self) -> None:
        self.server.answer(self, "")

    def do_POST(self) -> None:
        self.server.answer(self, self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())


class FakeDevices(unittest.TestCase):
    def serve(self, answer) -> str:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Device)
        srv.answer = answer
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv.server_port

    def deco(self) -> tuple[int, list[str]]:
        sign_key, pw_key, state, calls = _Key(512), _Key(1024), {}, []

        def answer(h: _Device, body: str) -> None:
            path = h.path.split("/cgi-bin/luci/;stok=")[1]
            if path == "/login?form=keys&operation=read":
                return h._send(json.dumps({"error_code": 0, "result": {"password": pw_key.public()}}))
            if path == "/login?form=auth&operation=read":
                return h._send(json.dumps({"error_code": 0, "result": {"seq": 1000, "key": sign_key.public()}}))
            form = dict(urllib.parse.parse_qsl(body))
            sign = dict(urllib.parse.parse_qsl(sign_key.open(form["sign"])))
            login = path.startswith("/login?form=login")
            if login:
                state.update(k=sign["k"].encode(), i=sign["i"].encode())
            assert int(sign["s"]) == 1000 + len(form["data"])
            asked = json.loads(_aes128_cbc_decrypt(state["k"], state["i"], base64.b64decode(form["data"])))
            calls.append(path.split("/", 1)[1])
            cookie = ""
            if login:
                ok = pw_key.open(asked["params"]["password"]) == PASSWORD and sign["h"] == hashlib.md5(f"admin{PASSWORD}".encode()).hexdigest()
                out, cookie = ({"error_code": 0, "result": {"stok": "st1"}}, "sysauth=abc;path=/") if ok else ({"error_code": -5002, "result": {}}, "")
            elif not path.startswith("st1/") or "sysauth=abc" not in (h.headers.get("Cookie") or ""):
                out = {"error_code": 9999}
            elif "device_list" in path:
                out = {"error_code": 0, "result": {"device_list": [{"role": "slave", "device_model": "X20"}, {"role": "master", "device_model": "X50", "software_ver": "1.4.1", "inet_status": "online"}]}}
            elif "client_list" in path:
                b64 = base64.b64encode("Küche".encode()).decode()
                out = {"error_code": 0, "result": {"client_list": [
                    {"mac": "02-00-00-00-00-51", "ip": "192.0.2.51", "name": b64, "online": True, "wire_type": "wireless", "connection_type": "band5"},
                    {"mac": "02-00-00-00-00-52", "ip": "192.0.2.52", "name": b64, "online": False, "wire_type": "wired"}]}}
            else:
                out = {"error_code": 0}
            h._send(json.dumps({"data": base64.b64encode(_aes128_cbc_encrypt(state["k"], state["i"], json.dumps(out).encode())).decode()}), cookie)

        return self.serve(answer), calls

    def test_deco(self) -> None:
        port, calls = self.deco()
        res = fiber.probe_fiber_ont({"model": "tplink_deco", "host": "127.0.0.1", "port": port, "password": PASSWORD})
        self.assertEqual((res["model"], res["firmware"], res["linkUp"]), ("TP-Link Deco X50", "1.4.1", True))
        self.assertEqual(res["clients"][0], {"mac": "02:00:00:00:00:51", "ip": "192.0.2.51", "name": "Küche", "online": True, "wired": False, "band": "5G"})
        self.assertFalse(res["clients"][1]["online"])
        self.assertEqual(calls[-1], "admin/system?form=logout")
        with self.assertRaises(KeyedError) as no:
            mesh.probe_deco(f"http://127.0.0.1:{port}", "127.0.0.1", "wrong")
        self.assertEqual(no.exception.key, "vndErrLogin")  # the scan then waits for a new password

    def test_huawei_mesh(self) -> None:
        salt, server = "ab" * 32, "cd" * 32
        state: dict[str, str] = {}

        def answer(h: _Device, body: str) -> None:
            if h.path == "/html/index.html":
                return h._send('<meta name="csrf_param" content="p0"/>\n<meta name="csrf_token" content="t0"/>', "SessionID_R3=s1; path=/")
            asked = json.loads(body) if body else {}
            if "SessionID_R3=s1" not in (h.headers.get("Cookie") or ""):
                return h._send('{"err": 1}')
            if h.path.endswith("user_login_nonce"):
                assert asked["csrf"] == {"csrf_param": "p0", "csrf_token": "t0"} and asked["data"]["username"] == "admin"
                state["first"] = asked["data"]["firstnonce"]
                return h._send(json.dumps({"err": 0, "servernonce": server, "iterations": 100, "salt": salt, "csrf_param": "p1", "csrf_token": "t1"}))
            if h.path.endswith("user_login_proof"):
                assert asked["csrf"]["csrf_token"] == "t1"
                key = hmac.new(b"Client Key", hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), bytes.fromhex(salt), 100, 32), hashlib.sha256).digest()
                stored = hashlib.sha256(key).digest()
                sig = hmac.new(f"{state['first']},{server},{server}".encode(), stored, hashlib.sha256).digest()
                got = bytes(a ^ b for a, b in zip(bytes.fromhex(asked["data"]["clientproof"]), sig))
                state["in"] = "1" if hashlib.sha256(got).digest() == stored else ""
                return h._send(json.dumps({"err": 0 if state["in"] else 1, "errorCategory": "user_pass_err"}))
            if h.path.endswith("deviceinfo"):
                return h._send(json.dumps({"FriendlyName": "HUAWEI BE3", "SoftwareVersion": "5.0", "UpTime": 77}))
            if h.path.endswith("HostInfo") and state.get("in"):
                return h._send('while(1); /*[{"MACAddress": "02:00:00:00:00:53", "IPAddress": "192.0.2.53", "ActualName": "Tablet", "Active": true, "rssi": -52}]*/')
            state["in"] = ""
            h._send("{}")

        port = self.serve(answer)
        res = fiber.probe_fiber_ont({"model": "huawei_k572", "host": "127.0.0.1", "port": port, "password": PASSWORD})
        self.assertEqual((res["model"], res["firmware"], res["uptimeSec"]), ("HUAWEI BE3", "5.0", 77))
        self.assertEqual(res["clients"], [{"mac": "02:00:00:00:00:53", "ip": "192.0.2.53", "name": "Tablet", "online": True, "rssi": -52}])
        self.assertEqual(state["in"], "", "signed out again")
        with self.assertRaises(KeyedError) as no:
            mesh.probe_huawei_mesh(f"http://127.0.0.1:{port}", "127.0.0.1", "admin", "wrong")
        self.assertEqual(no.exception.key, "vndErrLogin")

    def test_another_device_at_the_address(self) -> None:
        port = self.serve(lambda h, body: h._send("<html>a printer</html>"))
        for probe in (lambda b: mesh.probe_deco(b, "x", PASSWORD), lambda b: mesh.probe_huawei_mesh(b, "x", "admin", PASSWORD)):
            with self.assertRaises(KeyedError) as no:
                probe(f"http://127.0.0.1:{port}")
            self.assertEqual(no.exception.key, "vndErrNoData")

    def test_huawei_hilink(self) -> None:
        def answer(h: _Device, body: str) -> None:
            pages = {"/api/webserver/SesTokInfo": "<response><TokInfo>t</TokInfo></response>", "/api/monitoring/status": "<response><ConnectionStatus>901</ConnectionStatus></response>",
                     "/api/wlan/host-list": "<response><Hosts><Host><MacAddress>02:00:00:00:00:54</MacAddress><IpAddress>192.0.2.54;fe80::1</IpAddress><HostName>Phone</HostName></Host></Hosts></response>"}
            h._send(pages.get(h.path, "<error><code>100002</code></error>"))
        port = self.serve(answer)
        res = z9_huawei.probe_huawei_router(f"127.0.0.1:{port}")
        self.assertEqual(res["clients"], [{"mac": "02:00:00:00:00:54", "ip": "192.0.2.54", "name": "Phone", "online": True, "wired": False}])


class ReadTexts(unittest.TestCase):
    def test_vyos(self) -> None:
        said = {("version",): "Version: 1.4.0", ("interfaces",): "",
                ("dhcp", "server", "leases"): "IP Address    MAC address        State    Lease start          Lease expiration     Remaining    Pool    Hostname    Origin\n"
                                              "------------  -----------------  -------  -------------------  -------------------  -----------  ------  ----------  --------\n"
                                              "192.168.7.5   02:00:00:00:00:05  active   2026/12/28 01:00:00  2026/12/29 01:00:00  21:00:00     LAN     desk pc     local\n"
                                              "192.168.7.6   02:00:00:00:00:06  active   2026/12/28 01:00:00  2026/12/29 01:00:00  21:00:00     LAN     -           local\n",
                ("arp",): "Address      Interface    Link layer address    State\n-----------  -----------  --------------------  ---------\n"
                          "192.168.7.5  eth1         02:00:00:00:00:05     REACHABLE\n192.168.7.9  eth1         02:00:00:00:00:09     STALE\n"
                          "8.8.8.8      eth0         02:00:00:00:00:99     REACHABLE\n192.168.7.8  eth1                               FAILED\n"}

        def http(url, method="GET", headers=None, body=None, verify_ssl=False, timeout=8.0):
            path = json.loads(urllib.parse.parse_qs(body.decode())["data"][0])["path"]
            return {"success": True, "data": said[tuple(path)]}
        with mock.patch.object(rfw, "_http_req", side_effect=http):
            res = rfw._poll_vyos("https://192.0.2.1", "syn-key", False)
        self.assertEqual({(c["mac"][-2:], c["ip"], c["name"], c["online"]) for c in res["clients"]},
                         {("05", "192.168.7.5", "desk pc", True), ("06", "192.168.7.6", "", False), ("09", "192.168.7.9", "", False)})
        said.pop(("dhcp", "server", "leases"))
        said.pop(("arp",))
        with mock.patch.object(rfw, "_http_req", side_effect=http):
            self.assertEqual(rfw._poll_vyos("https://192.0.2.1", "syn-key", False)["clients"], [])

    def test_inteno_and_zyxel(self) -> None:
        def ubus(base, sid, obj, method, params=None, req_id=1):
            return {("session", "login"): {"ubus_rpc_session": "s"}, ("router.network", "clients"): {
                "client-1": {"hostname": "TV", "ipaddr": "192.0.2.61", "macaddr": "02:00:00:00:00:61", "connected": True, "wireless": False}}}.get((obj, method), {})
        with mock.patch.object(fiber, "_ubus_call", side_effect=ubus):
            res = fiber.probe_inteno_iopsys("http://192.0.2.1", "user", "p", "inteno_eg400ac")
        self.assertEqual(res["clients"], [{"mac": "02:00:00:00:00:61", "ip": "192.0.2.61", "name": "TV", "online": True, "wired": True}])

        def http(url, **kw):
            one = {"lanhosts": [{"PhysAddress": "02:00:00:00:00:62", "IPAddress": "192.0.2.62", "HostName": "NAS", "Active": True}]} if "lanhosts" in url else {"DeviceInfo": {"ModelName": "EE3110"}}
            return 200, json.dumps({"Object": [one]}), {}
        with mock.patch.object(fiber, "_http_req", side_effect=http):
            res = fiber.probe_zyxel_dal("http://192.0.2.1", "192.0.2.1", "admin", "")
        self.assertEqual(res["clients"], [{"mac": "02:00:00:00:00:62", "ip": "192.0.2.62", "name": "NAS", "online": True}])

    def test_inteno_over_websocket(self) -> None:
        asked = []

        class Socket:
            def ask(self, req_id, method, params):
                asked.append(params[:3])
                return {("session", "login"): {"result": [0, {"ubus_rpc_session": "s"}] if params[3].get("password") == "p" else [6]}, ("hosts", "show"): {"result": [0, {"hosts": [
                    {"macaddr": "02:00:00:00:00:63", "hostname": "syn-laptop", "active": True, "ipaddr": "192.0.2.63", "interface_type": "Wi-Fi"},
                    {"macaddr": "02:00:00:00:00:64", "ipaddr": "192.0.2.64", "active": False, "interface_type": "Ethernet"}, "x"]}]}}.get(
                        (params[1], params[2]), {"error": {"code": -32000, "message": "Object not found"}})

            def close(self):
                asked.append("closed")
        refused = fiber.KeyedError("commonWrFailed", "no WebSocket")
        for answer in (fiber.KeyedError("commonWrFailed", "no answer"), ValueError("a web page, not JSON")):
            asked.clear()
            with mock.patch.object(fiber, "_ubus_call", side_effect=answer), mock.patch("z9_ws.connect_ws", side_effect=[refused, Socket()]) as connect:
                res = fiber.probe_inteno_iopsys("http://192.0.2.1", "user", "p", "inteno_eg400ac")
            self.assertEqual([c.args[1:] for c in connect.call_args_list], [("/ubus", "ubus-json"), ("/", "ubus-json")])
            self.assertEqual(res["clients"], [{"mac": "02:00:00:00:00:63", "ip": "192.0.2.63", "name": "syn-laptop", "online": True, "wired": False},
                                              {"mac": "02:00:00:00:00:64", "ip": "192.0.2.64", "name": "", "online": False, "wired": True}])
            self.assertEqual((asked[0][0], asked[1][0], asked[-1]), ("0" * 32, "s", "closed"))
        with mock.patch.object(fiber, "_ubus_call", side_effect=refused), mock.patch("z9_ws.connect_ws", return_value=Socket()), self.assertRaises(fiber.KeyedError) as e:
            fiber.probe_inteno_iopsys("http://192.0.2.1", "user", "wrong", "inteno_eg400ac")
        self.assertEqual(e.exception.key, "vndErrLogin")
        with mock.patch.object(fiber, "_ubus_call", return_value={}), mock.patch("z9_ws.connect_ws") as connect, self.assertRaises(fiber.KeyedError):
            fiber.probe_inteno_iopsys("http://192.0.2.1", "user", "wrong", "inteno_eg400ac")
        connect.assert_not_called()  # refused over HTTP: not tried a second time

    def test_on_the_map_with_name_and_state(self) -> None:
        snap = as_snapshot("openwrt", {"clients": [{"mac": "02:00:00:00:00:71", "ip": "192.0.2.71", "name": "Gone", "online": False}, {"mac": "02:00:00:00:00:72", "ip": "192.0.2.72"}]}, "now")
        self.assertEqual([(c["name"], c["online"]) for c in snap["clients"].values()], [("Gone", False), ("", True)])
        seen = []
        rt = {"apply": lambda topo, s, now, seen_ids=None, main=False: (seen.append(s) or {"matchedClients": 1, "newMacs": []})}
        for rtype in ("tplink_deco", "huawei_hilink", "huawei_k572", "vyos", "inteno_eg400ac", "zyxel_ee3110"):
            self.assertIn("clients", nd.TYPES[rtype][2])
            self.assertEqual(nd._merge({"type": rtype, "host": "192.0.2.1"}, {"clients": [{"mac": "02:00:00:00:00:71"}]}, {}, "now", rt)["matched"], 1)
        self.assertEqual(nd._merge({"type": "google_wifi", "host": "192.0.2.1"}, {"ok": True}, {}, "now", rt), {})


if __name__ == "__main__":
    unittest.main()
