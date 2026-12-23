"""Made-up routers of each brand over real HTTP: what the home / office router does with their clients, their access points,
their internet line and their refusals. Every name and address is made up."""
from __future__ import annotations

import copy
import urllib.parse
from unittest import mock

import _paths  # noqa: F401
import asus_client
import lannoc_alt_router as alt
import lannoc_unifi
from asus_client import AsusClient, AsusConfig
from http_recorder import Recorder
from lannoc_common import KeyedError
from live_server import LiveServerCase

NOW = "2026-12-23T12:00:00+02:00"
AP1, AP2, PC, PHONE, NEW = ("02:00:00:00:00:" + x for x in ("a1", "a2", "05", "06", "99"))


def upper(*macs: str) -> list[str]:
    return [m.upper() for m in macs]


class HomeRouterTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "nodes": [
            {"id": "gw", "label": "Router", "category": "router", "ips": ["192.0.2.1"], "macs": []},
            {"id": "ap1", "label": "Hall AP", "category": "ap", "ips": ["192.0.2.2"], "mac": AP1, "macs": [AP1]},
            {"id": "ap2", "label": "Attic AP", "category": "ap", "ips": ["192.0.2.3"], "mac": AP2, "macs": [AP2]},
            {"id": "pc", "label": "Laptop", "category": "pc", "ips": ["192.0.2.5"], "mac": PC, "macs": [PC], "online": False},
            {"id": "phone", "label": "Phone", "category": "phone", "ips": ["192.0.2.6"], "mac": PHONE, "macs": [PHONE], "online": False},
            {"id": "wan", "label": "Internet", "category": "wan", "ips": [], "online": True}],
            "links": [{"id": "l1", "from": "ap1", "to": "phone", "type": "wifi"}]})
        self.sm._update_settings_under_lock(lambda cur: (cur.pop("asus", None), cur.pop("networkDevices", None)))
        self.addCleanup(setattr, self.sm._asus, "cfg", copy.copy(self.sm._asus.cfg))
        self.sm._last_new_macs = []
        getattr(asus_client, "_refused", {}).clear()
        for name, fn in (("_lookup_new_mac_info", lambda mac, vendor="": ("Made up", {})), ("resolve_hostname", lambda ip: "")):
            p = mock.patch.object(self.sm, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def device(self, answer) -> Recorder:
        rec = Recorder(answer)
        self.addCleanup(rec.close)
        return rec

    def use(self, brand: str, rec: Recorder, **kw) -> None:
        st, res = self.call("POST", "/api/settings", {"asus": {"routerType": brand, "host": "127.0.0.1", "port": rec.port, "https": False, "user": "syn",
                                                               "password": "syn-pw", "autoRoam": True, **kw}})
        self.assertEqual(st, 200, res)

    def node(self, nid: str) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == nid)

    # --- made-up devices ------------------------------------------------------------------------------------------
    def asus(self, code: str = "", extra: dict | None = None, hooks: dict | None = None) -> Recorder:
        say = {"get_clientlist": {PHONE: {"mac": PHONE, "ip": "192.0.2.6", "isOnline": "1", "isWL": "2", "rssi": "-50", "name": "syn-phone"}},
               "productid": "SYN-AX", "wan0_state_t": "2", "sw_mode": "1", "dhcp_staticlist": "", "vts_rulelist": "", "vts_enable_x": "1", **(hooks or {})}

        def answer(method, path, body):
            if path == "/login.cgi":
                return 200, {"error_status": code, **(extra or {})} if code else {"asus_token": "syn"}
            hook = urllib.parse.parse_qs(str(body)).get("hook", [""])[0]
            return 200, {k: v for k, v in say.items() if k in hook}
        return self.device(answer)

    def unifi(self, wan: str = "ok") -> Recorder:
        rows = {"sta": [{"mac": PHONE, "ip": "192.0.2.6", "hostname": "syn-phone", "signal": -61, "rssi": 34, "radio": "na", "tx_rate": 866000, "rx_rate": 433000,
                         "ap_mac": AP2, "is_wired": False},
                        {"mac": NEW, "ip": "192.0.2.99", "hostname": "syn-new", "is_wired": True}],
                "device": [{"mac": AP1, "type": "uap", "state": 1, "model": "SYN", "version": "1.0"}, {"mac": AP2, "type": "uap", "state": 1, "model": "SYN", "version": "1.0"}],
                "health": [{"subsystem": "wan", "status": wan, "rx_bytes-r": 1_000_000, "tx_bytes-r": 250_000}]}

        def answer(method, path, body):
            if path == "/api/auth/login":
                return (200, {}, {"Set-Cookie": "TOKEN=syn"}) if body["password"] == "syn-pw" else (401, {})
            return 200, {"data": rows.get(path.rsplit("/", 1)[-1], [])}
        return self.device(answer)

    # --- what every brand gives the map ---------------------------------------------------------------------------
    def test_wifi_clients_of_another_brand_are_shown_like_those_of_an_asus(self) -> None:
        told = []
        self.use("unifi", self.unifi())
        with mock.patch.object(self.sm._alerts, "notify", lambda *a: told.append(a[0])):
            st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual(st, 200, res)
        phone = self.node("phone")
        self.assertEqual({k: phone["wifi"][k] for k in ("rssi", "band", "apId", "apLabel", "txMbps", "rxMbps")},
                         {"rssi": -61, "band": "5 GHz", "apId": "ap2", "apLabel": "Attic AP", "txMbps": 866.0, "rxMbps": 433.0})
        self.assertEqual((phone["online"], phone["dhcpName"]), (True, "syn-phone"))
        self.assertEqual(self.sm.load_topology()["links"][0]["from"], "ap2", "it moved to the other access point")
        self.assertEqual((self.node("ap2")["aimesh"]["clientCount"], self.node("ap2")["online"]), (1, True))
        self.assertEqual([(m["mac"], m["source"]) for m in res["newMacs"]], [(NEW.upper(), "unifi-router")])
        self.assertEqual(set(told), {"new_mac", "roam"})
        self.assertIn(("online", "phone"), [(e["kind"], e["nodeId"]) for e in self.sm._history.get_payload()["events"]])
        self.assertEqual((res["router"]["wanConnected"], res["router"]["wanRxMbps"], res["topology"]["meta"]["router"]["brand"]), (True, 8.0, "unifi"))

    def test_figures_of_the_old_router_go_when_the_brand_changes(self) -> None:
        self.use("asus", self.asus(hooks={"wan0_state_t": "4", "dhcp_staticlist": f"<{PC}>192.0.2.5>>pc"}))
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 200)
        self.assertEqual((self.sm.load_topology()["meta"]["router"]["wanConnected"], self.node("pc")["dhcpStatic"]), (False, True))
        rec = self.device(lambda m, p, b: (200, [{"mac": PC, "ip": "192.0.2.5"}]) if "getArp" in p else (404, {}))
        self.use("opnsense", rec)
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 200)
        router = self.sm.load_topology()["meta"]["router"]
        self.assertEqual((router["brand"], router.get("wanConnected"), router.get("staticMacs")), ("opnsense", None, None))
        self.assertNotIn("dhcpStatic", self.node("pc"))
        self.assertNotIn("online", self.node("wan"), "nobody says any more that the line is down")

    def test_a_question_left_open_keeps_the_last_answer(self) -> None:
        hooks = {"wan0_state_t": "4", "dhcp_staticlist": f"<{PC}>192.0.2.5>>pc"}
        self.use("asus", self.asus(hooks=hooks))
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 200)
        silent = self.device(lambda m, p, b: (200, {"asus_token": "syn"}) if p == "/login.cgi" else (200, {"get_clientlist": {}}) if "get_clientlist" in str(b) else (500, {}))
        self.use("asus", silent)
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 200)
        self.assertEqual((self.sm.load_topology()["meta"]["router"]["wanConnected"], self.node("pc")["dhcpStatic"], self.node("wan")["online"]), (False, True, False))

    def test_a_known_address_with_another_mac_is_another_device(self) -> None:
        rec = self.device(lambda m, p, b: (200, [{"mac": NEW, "ip": "192.0.2.5"}]) if "getArp" in p else (404, {}))
        self.use("opnsense", rec)
        st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual((st, res["matchedClients"], self.node("pc")["online"], len(res["newMacs"])), (200, 0, False, 1), res)

    def test_a_further_router_does_not_speak_for_the_internet_line(self) -> None:
        self.use("asus", self.asus(hooks={"dhcp_staticlist": f"<{PC}>192.0.2.5>>pc"}))
        second = self.asus(hooks={"wan0_state_t": "0"})
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 200)
        st, res = self.call("POST", "/api/network-devices/save", {"type": "asus", "host": "127.0.0.1", "port": second.port, "https": False, "user": "syn", "password": "syn-pw"})
        self.assertEqual(st, 200, res)
        st, res = self.call("POST", "/api/network-devices/sync", {"id": res["id"]})
        self.assertEqual((st, res["summary"]["matched"], res["summary"]["model"]), (200, 1, "SYN-AX"), res)
        self.assertEqual((self.node("wan")["online"], self.node("pc")["dhcpStatic"], self.sm.load_topology()["meta"]["router"]["wanConnected"]), (True, True, True))

    # --- ASUS -----------------------------------------------------------------------------------------------------
    def client(self, rec: Recorder, pw: str = "syn-pw") -> AsusClient:
        return AsusClient(AsusConfig(host="127.0.0.1", port=rec.port, https=False, user="syn", password=pw, timeout_sec=3))

    def test_lists_with_encoded_brackets(self) -> None:
        r = self.client(self.asus(hooks={"dhcp_staticlist": f"&#60{PC}&#62192.0.2.5&#62192.0.2.53&#62syn-pc",
                                         "vts_rulelist": "&#60;web&#62;8080&#62;192.0.2.5&#62;80&#62;TCP&#62;"})).fetch_snapshot()["router"]
        self.assertEqual(r["staticMacs"], {PC.upper(): {"ip": "192.0.2.5", "name": "syn-pc"}})
        self.assertEqual([(p["name"], p["extPort"], p["intIp"], p["intPort"]) for p in r["portForwards"]], [("web", "8080", "192.0.2.5", "80")])

    def test_an_access_point_or_silent_router_says_nothing_about_the_line(self) -> None:
        self.assertIsNone(self.client(self.asus(hooks={"sw_mode": "3", "wan0_state_t": "0"})).fetch_snapshot()["router"]["wanConnected"])

        def answer(method, path, body):
            if path == "/login.cgi":
                return 200, {"asus_token": "syn"}
            return (200, {"get_clientlist": {}}) if "get_clientlist" in str(body) else (500, {})
        r = self.client(self.device(answer)).fetch_snapshot()["router"]
        self.assertEqual((r["wanConnected"], r["staticMacs"], r["portForwards"]), (None, None, None))

    def test_a_refused_password_is_not_tried_again(self) -> None:
        for code, key in (("3", "vndErrLogin"), ("7", "routerErrLocked"), ("10", "routerErrCaptcha"), ("11", "routerErrReset")):
            with self.subTest(code):
                rec = self.asus(code)
                self.use("asus", rec)
                for _ in range(4):
                    self.sm._lannoc_asus_sync_mod.forget_live()
                    self.assertEqual(self.call("GET", "/api/asus-live")[1]["error_key"], key)
                self.assertEqual(len(rec.calls), 1, "every further try brings the router closer to its lock")
                self.assertEqual(self.call("GET", "/api/network-devices")[1]["devices"][0]["status"]["errorKey"], key)
                self.assertEqual(self.call("POST", "/api/asus-sync", {})[1]["error_key"], key)
                self.assertEqual(len(rec.calls), 2, "the user's own try asks")

    def test_someone_else_signed_in_is_no_wrong_password(self) -> None:
        with self.assertRaises(KeyedError) as e:
            self.client(self.asus("9")).fetch_snapshot()
        self.assertEqual(e.exception.key, "routerErrBusy")

    def test_the_password_goes_only_where_it_belongs(self) -> None:
        good, other = self.asus(), self.asus()
        self.use("asus", good)
        st, res = self.call("POST", "/api/asus-test", {"asus": {"host": "127.0.0.1", "port": other.port, "https": False, "password": ""}})
        self.assertEqual((st, res.get("error_key"), other.calls), (400, "errSecretNewAddress", []))
        moved = self.device(lambda m, p, b: (302, "", {"Location": other.url + p}))
        with self.assertRaises(KeyedError) as e:
            self.client(moved).fetch_snapshot()
        self.assertEqual((e.exception.key, other.calls), ("errRedirected", []))

    def test_something_else_answers(self) -> None:
        page = self.device(lambda m, p, b: (200, "<html>hello</html>"))
        for brand in ("asus", "unifi", "opnsense", "omada", "fritzbox"):
            with self.subTest(brand):
                self.use(brand, page)
                st, res = self.call("POST", "/api/asus-sync", {})
                self.assertEqual((st, res.get("error_key")), (400, "errNotThisService"), res)
                self.assertEqual(self.call("POST", "/api/network-devices/sync", {"id": "asus:main"})[1].get("error_key"), "errNotThisService")

    def test_the_map_is_free_while_a_router_is_slow(self) -> None:
        free = []

        def answer(method, path, body):
            got = self.sm._scan_lock.acquire(timeout=0.2)
            free.append(got)
            if got:
                self.sm._scan_lock.release()
            return 200, []
        self.use("opnsense", self.device(answer))
        self.call("POST", "/api/asus-sync", {})
        self.assertTrue(free and all(free))

    # --- the other brands -----------------------------------------------------------------------------------------
    def read(self, brand: str, rec: Recorder, pw: str = "syn-pw") -> dict:
        return alt.fetch_alt_router_sync(brand, "127.0.0.1", rec.port, False, False, "syn", pw)

    def test_opnsense_leases_of_each_dhcp_server(self) -> None:
        arp = [{"mac": PC, "ip": "192.0.2.5"}, {"mac": PHONE, "ip": "192.0.2.6", "expired": True}, {"mac": AP1, "ip": "192.0.2.1", "permanent": True}]
        for path, row in (("/api/kea/leases4/search", {"hwaddr": PC, "address": "192.0.2.5", "is_reserved": "1"}),
                          ("/api/dnsmasq/leases/search", {"hwaddr": PC, "address": "192.0.2.5", "is_reserved": "1"}),
                          ("/api/dhcpv4/leases/searchLease", {"mac": PC, "address": "192.0.2.5", "type": "static"})):
            with self.subTest(path):
                res = self.read("opnsense", self.device(lambda m, p, b: (200, arp) if "getArp" in p else (200, {"rows": [row]}) if p.startswith(path) else (404, {})))
                self.assertEqual([c["mac"] for c in res["clients"]], upper(PC), "gone and its own addresses are no clients")
                self.assertEqual([(x["mac"], x["static"]) for x in res["leases"]], [(PC.upper(), True)])

    def omada(self, new: bool = False) -> Recorder:
        def clients(page, size):
            rows = [{"mac": f"02:00:00:00:01:{i:02x}", "ip": f"192.0.2.{i}", "wireless": True, "rssi": -60, "radioId": 1, "txRate": 100000, "apMac": AP1} for i in range(230)]
            return {"errorCode": 0, "result": {"totalRows": 230, "data": rows[(page - 1) * size:page * size]}}

        def answer(method, path, body):
            url = urllib.parse.urlsplit(path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            if url.path == "/api/info":
                return 200, {"result": {"omadacId": "cid"}}
            if url.path.endswith("/login"):
                return 200, {"errorCode": 0, "result": {"token": "syn"}} if body["password"] == "syn-pw" else {"errorCode": -30109, "msg": "no"}
            if url.path == "/cid/api/v2/sites":
                return 200, {"errorCode": 0, "result": {"totalRows": 5, "data": [{"id": f"s{i}"} for i in range(5)]}}
            if url.path.endswith("/devices"):
                return 200, {"errorCode": 0, "result": [{"type": "ap", "mac": AP1, "name": "Hall", "statusCategory": 1}] if "/s4/" in path else []}
            if new and url.path.startswith("/openapi/v2/cid/sites/") and method == "POST":
                return 200, clients(body["page"], body["pageSize"]) if "/s4/" in path else {"errorCode": 0, "result": {"totalRows": 0, "data": []}}
            if not new and url.path == "/cid/api/v2/sites/s4/clients":
                return 200, clients(int(q["currentPage"]), int(q["currentPageSize"]))
            return (404, {}) if new else (200, {"errorCode": 0, "result": {"totalRows": 0, "data": []}})
        return self.device(answer)

    def test_omada_reads_every_page_site_and_access_point(self) -> None:
        for new in (False, True):
            with self.subTest(new=new):
                res = self.read("omada", self.omada(new))
                c = res["clients"][0]
                self.assertEqual((len(res["clients"]), [a["mac"] for a in res["aps"]]), (230, upper(AP1)))
                self.assertEqual((c["rssi"], c["band"], c["txMbps"], c["apMac"], c["wired"]), (-60, "5 GHz", 100.0, AP1.upper(), False))
        with self.assertRaises(KeyedError) as e:
            self.read("omada", self.omada(), "wrong")
        self.assertEqual(e.exception.key, "vndErrLogin")

    def test_fritzbox_with_many_old_entries(self) -> None:
        def answer(method, path, body):
            if "GetHostNumberOfEntries" in body:
                return 200, "<NewHostNumberOfEntries>300</NewHostNumberOfEntries>"
            i = int(body.split("<NewIndex>")[1].split("<")[0])
            return 200, f"<NewActive>{int(i == 299)}</NewActive><NewMACAddress>{PC}</NewMACAddress><NewIPAddress>192.0.2.5</NewIPAddress>"
        self.assertEqual([c["mac"] for c in self.read("fritzbox", self.device(answer))["clients"]], upper(PC))

    def test_unifi_line_that_is_unknown_or_down(self) -> None:
        for said, up in (("ok", True), ("error", False), ("unknown", None)):
            self.assertIs(self.read("unifi", self.unifi(said))["wan"].get("up"), up, said)

    def test_unifi_password_follows_no_redirect(self) -> None:
        other = self.unifi()
        with self.assertRaises(KeyedError) as e:
            self.read("unifi", self.device(lambda m, p, b: (307, "", {"Location": other.url + p})))
        self.assertEqual((e.exception.key, other.calls), ("errRedirected", []))
        self.assertTrue(lannoc_unifi.API_KEY_USER)


if __name__ == "__main__":
    import unittest
    unittest.main()
