"""A UniFi console with an API key or a local admin: clients, neighbours (LLDP), nearby Wi-Fi, and that the key goes nowhere else.
The answers have the shape of a real console; every name and address is made up."""
import _paths  # noqa: F401
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import z9_alt_router as alt
import z9_neighbour_links as il
import z9_network_devices as nd
import z9_unifi as unifi
import z9_wifi_radar as wifi
from z9_common import KeyedError

KEY = "syn-api-key"
STAT = {
    "sta": [{"mac": "02:00:00:00:00:05", "ip": "192.0.2.5", "hostname": "syn-phone", "rssi": 29, "signal": -63, "is_wired": False}],
    "device": [{
        "mac": "02:00:00:00:00:0a", "ip": "192.0.2.10", "lan_ip": "198.51.100.1", "name": "Syn console", "type": "udm", "model": "SYN", "displayable_version": "1.2.3", "num_sta": 1,
        "wan1": {"mac": "02:00:00:00:00:0b", "ip": "192.0.2.10"}, "ethernet_table": [{"mac": "02:00:00:00:00:0a"}, {"mac": "02:00:00:00:00:0b"}],
        "lldp_table": [{"chassis_id": "02:00:00:00:00:77", "chassis_id_subtype": "mac", "local_port_idx": 2, "local_port_name": "eth1", "port_id": "local TE7"}],
    }],
    "health": [{"subsystem": "wan", "status": "ok", "rx_bytes-r": 1_000_000, "tx_bytes-r": 250_000}],
    "rogueap": [{"essid": "syn-a", "bssid": "02:00:00:00:01:01", "channel": 6, "band": "ng", "rssi": 28, "signal": -68},
                {"essid": "syn-b", "bssid": "02:00:00:00:01:02", "channel": 5, "band": "6e", "rssi": 40, "signal": -55}],
}


class Console(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append((self.path, self.headers.get("X-API-KEY")))
        to = self.server.redirect
        if to:
            self.send_response(302)
            self.send_header("Location", to + self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        good = self.headers.get("X-API-KEY") == KEY or "TOKEN=syn" in str(self.headers.get("Cookie"))
        self.answer(200 if good else 401, {"data": STAT.get(self.path.rsplit("/", 1)[-1], [])} if good else {"error": {"code": 401}})

    def do_PUT(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        self.server.seen.append((self.path, body))
        self.answer(200 if "TOKEN=syn" in str(self.headers.get("Cookie")) else 401, {"data": []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        self.server.seen.append((self.path, None))
        if self.path != "/api/auth/login":
            return self.answer(404, {})
        if body["username"] == "mfa":
            return self.answer(499, {})
        good = body == {"username": "admin", "password": "syn-pw"}
        self.answer(200 if good else 401, {}, "TOKEN=syn; Path=/" if good else "")

    def answer(self, status, body, cookie=""):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


class UnifiTests(unittest.TestCase):
    def console(self, redirect=""):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Console)
        srv.seen, srv.redirect = [], redirect
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def setUp(self):
        self.srv = self.console()

    def saved(self, password=KEY, user=""):
        row = nd._clean({"type": "unifi", "host": "127.0.0.1", "port": self.srv.server_address[1], "https": False, "user": user, "password": password}, None)
        settings = {}
        nd._place(settings, row)
        return settings

    def read(self, settings):
        return nd._read(nd.devices(settings)[0])

    def test_a_port_is_changed_with_the_password_sign_in(self) -> None:
        from z9_switch_control import apply_switch_port_change
        srv, mac = self.console(), "02:00:00:00:00:0c"
        saved = {"asus": {"routerType": "unifi", "host": "127.0.0.1", "port": srv.server_address[1], "https": False, "user": "admin", "password": "syn-pw"}}
        with mock.patch.dict(STAT, {mac: [{"_id": "syn-dev", "port_overrides": [{"port_idx": 1, "name": "Uplink"}]}], "%3A".join(mac.split(":")): [{"_id": "syn-dev", "port_overrides": [{"port_idx": 1, "name": "Uplink"}]}]}):
            res = apply_switch_port_change(saved, {"mac": mac, "vendor": "UniFi"}, "4", "set_label", label="AP")
        self.assertTrue(res["ok"], res)
        self.assertEqual(srv.seen[-1], ("/proxy/network/api/s/default/rest/device/syn-dev", {"port_overrides": [{"port_idx": 1, "name": "Uplink"}, {"port_idx": 4, "name": "AP"}]}))
        self.assertNotIn("syn-pw", str(srv.seen), "the password is no API key")
        saved["asus"]["password"] = "syn-wrong"
        self.assertEqual(apply_switch_port_change(saved, {"mac": mac, "vendor": "UniFi"}, "4", "set_label", label="AP")["error_key"], "vndErrLogin")

    def test_key_and_password_read_the_same(self):
        for args in ({}, {"user": "admin", "password": "syn-pw"}):
            res = self.read(self.saved(**args))
            self.assertEqual([(c["ip"], c["rssi"]) for c in res["clients"]], [("192.0.2.5", -63)], "in dBm")
            self.assertEqual((res["name"], res["version"], res["wan"]), ("Syn console", "1.2.3", {"rxMbps": 8.0, "txMbps": 2.0, "up": True}))

    def test_a_key_is_never_tried_as_a_password(self):
        self.read(self.saved())
        self.assertFalse([p for p, _ in self.srv.seen if "login" in p])

    def test_refused(self):
        for args, key in (({"password": "x"}, "unifiErrKey"), ({"user": "admin", "password": "x"}, "vndErrLogin")):
            with self.assertRaises(KeyedError) as e:
                self.read(self.saved(**args))
            self.assertEqual(e.exception.key, key)

    def test_account_with_two_factor_sign_in(self):
        with self.assertRaises(KeyedError) as e:
            self.read(self.saved(user="mfa", password="syn-pw"))
        self.assertEqual(e.exception.key, "unifiErrMfa", "not a wrong password")
        self.assertEqual([p for p, _ in self.srv.seen], ["/api/auth/login"], "no second try, which would count as a failed sign-in")

    def test_key_does_not_follow_a_redirect(self):
        other = self.console()
        self.srv.redirect = f"http://127.0.0.1:{other.server_address[1]}"
        with self.assertRaises(Exception):
            self.read(self.saved())
        self.assertEqual(other.seen, [])

    def test_empty_user_name_means_a_key_for_unifi_only(self):
        old = {**nd.devices(self.saved())[0]}
        self.assertEqual(old["user"], unifi.API_KEY_USER)
        self.assertEqual(nd._clean({"enabled": False}, old)["user"], unifi.API_KEY_USER, "pausing keeps it")
        self.assertEqual(nd._clean({"type": "omada", "host": "192.0.2.1", "user": ""}, None)["user"], "")

    def test_neighbours_become_links(self):
        topo = {"nodes": [{"id": "con", "label": "Console", "category": "router", "ips": ["192.0.2.10"]}], "links": []}
        with mock.patch.object(il, "poll_lldp_cdp_neighbors", side_effect=OSError) as snmp:
            r = il.discover_lldp_cdp_links(topo, {}, None, self.saved())
            self.assertEqual((r["links"], r["answered"], r["probedSwitches"]), ([], 1, 1))
            self.assertEqual(r["notOnMap"], [{"name": "", "mac": "02:00:00:00:00:77", "port": "TE7", "seenBy": "Syn console"}])
            topo["nodes"].append({"id": "sw", "label": "Switch", "category": "server", "mac": "02:00:00:00:00:77", "ips": []})
            r = il.discover_lldp_cdp_links(topo, {}, None, self.saved())
            snmp.assert_not_called()
        self.assertEqual([(x["srcId"], x["srcPort"], x["dstId"], x["dstPort"]) for x in r["links"]], [("con", "2", "sw", "TE7")])
        il.apply_discovered_links(topo, r["links"])
        self.assertEqual([(x["srcPort"], x["dstPort"]) for x in topo["links"]], [(2, 7)])

    def test_console_missing_from_the_map_and_console_that_refuses(self):
        r = il.discover_lldp_cdp_links({"nodes": [], "links": []}, {}, None, self.saved())
        self.assertEqual([m["name"] or m["mac"] for m in r["notOnMap"]], ["Syn console", "02:00:00:00:00:77"])
        r = il.discover_lldp_cdp_links({"nodes": [], "links": []}, {}, None, self.saved("x"))
        self.assertEqual((r["probedSwitches"], r["answered"]), (1, 0))

    def test_nearby_wifi(self):
        aps = wifi._scan_unifi_wifi(self.saved())
        self.assertEqual([(a["ssid"], a["band"], a["signalPct"]) for a in aps], [("syn-a", "2.4 GHz", 49), ("syn-b", "6 GHz", 69)])
        with mock.patch.object(wifi, "_scan_windows_wifi", return_value=[]), mock.patch.object(wifi, "_scan_linux_wifi", return_value=[]):
            r = wifi.scan_wifi_radar(self.saved())
        self.assertEqual((r["source"], r["channels24"][5]["score"]), ("unifi", 49.0), "channel 5 of 6 GHz is not channel 5 of 2.4 GHz")

    def test_alt_router_uses_it(self):
        res = alt.fetch_alt_router_sync("unifi", "127.0.0.1", self.srv.server_address[1], False, False, unifi.API_KEY_USER, KEY)
        self.assertEqual((res["routerType"], len(res["aps"])), ("unifi", 1))


if __name__ == "__main__":
    unittest.main()
