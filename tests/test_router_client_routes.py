"""The ASUS (and other home / office router) and Nokia SR OS routes on a real server. Only the connection to the router is
synthetic: the settings go out to it, and its clients, leases and traffic come in and onto the map through the real code."""
from __future__ import annotations

import copy
import json
import unittest
import urllib.request
from unittest import mock

from live_server import REAL_URLOPEN, LiveServerCase
from lannoc_client_sync import login_refused

SNAP = {"clients": {"02:00:00:00:00:05": {"ip": "192.0.2.5", "online": True, "name": "syn-laptop"},
                    "02:00:00:00:00:99": {"ip": "192.0.2.99", "online": True, "name": "syn-stranger"}},
        "aimeshNodes": [], "router": {"model": "Synthetic GT-AX", "wanConnected": True, "wanRxMbps": 12.5, "wanTxMbps": 3.5}}
LIVE = {"cpuPct": 7, "memPct": 40, "wanRxMbps": 12.5, "wanTxMbps": 3.5}


class RouterClientRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "gw", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.1"], "macs": []},
            {"id": "pc", "label": "Synthetic laptop", "category": "pc", "ips": ["192.0.2.5"], "mac": "02:00:00:00:00:05", "macs": ["02:00:00:00:00:05"], "online": False}]})
        self.sm._update_settings_under_lock(lambda cur: (cur.pop("asus", None), cur.pop("nokia", None)))
        self.asus = self.sm._asus
        self.addCleanup(setattr, self.asus, "cfg", copy.copy(self.asus.cfg))
        self.addCleanup(setattr, self.sm, "_last_new_macs", self.sm._last_new_macs)
        self.sm._last_new_macs = []
        for name, fn in (("_lookup_new_mac_info", lambda mac, vendor="": ("Synthetic vendor", {})), ("resolve_hostname", lambda ip: "")):
            p = mock.patch.object(self.sm, name, fn)  # these would ask the internet and the DNS server
            p.start()
            self.addCleanup(p.stop)

    def configure(self, **kw) -> None:
        cfg = copy.copy(self.asus.cfg)
        for k, v in {"host": "192.0.2.1", "user": "admin", "password": "syn-saved", "https": False, "port": 80, **kw}.items():
            object.__setattr__(cfg, k, v)
        self.asus.cfg = cfg
        self.forget_live()

    def forget_live(self) -> None:
        """What saving the settings does: the next live request asks the router again."""
        for mod, attr in ((self.sm, "_live_cache_payload"), (getattr(self.sm, "_lannoc_asus_sync_mod", None), "_live_payload")):
            if mod is not None and hasattr(mod, attr):
                setattr(mod, attr, None)

    def patch(self, name: str, fn) -> None:
        p = mock.patch.object(self.asus, name, fn)
        p.start()
        self.addCleanup(p.stop)

    def node(self, nid: str) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == nid)

    # --- ASUS ----------------------------------------------------------------------------------------------------
    def test_scans_and_syncs_only_by_post_and_signed_in(self) -> None:
        self.configure()
        ran = []
        self.patch("fetch_snapshot", lambda: ran.append(1) or copy.deepcopy(SNAP))
        with mock.patch.object(self.sm, "run_quick_scan", lambda *a, **k: ran.append(2) or {"ok": True}):
            for path in ("/api/asus-sync", "/api/quick-scan"):
                self.assertEqual(self.raw("GET", path)[0], 404, path)
                self.assertEqual(self.call("POST", path, {}, token=False)[0], 401, path)
        self.assertEqual(ran, [])

    def test_status_live_and_not_configured(self) -> None:
        self.configure(host="", password="")
        st, res = self.call("GET", "/api/asus-status")
        self.assertEqual((st, res["configured"], res["host"]), (200, False, ""))
        self.assertEqual(self.call("GET", "/api/asus-live")[1]["error_key"], "routerNotSetUp")
        st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual((st, res["configured"]), (400, False))
        self.configure()
        asked = []
        self.patch("fetch_live_stats", lambda: asked.append(1) or dict(LIVE))
        st, res = self.call("GET", "/api/asus-live")
        self.assertEqual((res["ok"], res["live"]["cpuPct"], len(res["history"]) > 0), (True, 7, True), res)
        self.assertEqual(self.call("GET", "/api/asus-live")[1]["live"]["cpuPct"], 7)
        self.assertEqual(len(asked), 1)  # several viewers share one answer
        self.assertIs(self.call("GET", "/api/asus-status")[1]["connected"], True)
        self.forget_live()

        def down():
            raise RuntimeError("Synthetic router down")
        self.patch("fetch_live_stats", down)
        self.assertEqual(self.call("GET", "/api/asus-live")[1]["error"], "Synthetic router down")
        self.assertEqual(self.call("GET", "/api/asus-status")[1]["lastError"], "Synthetic router down")

    def test_live_stream(self) -> None:
        self.configure()
        self.patch("fetch_live_stats", lambda: dict(LIVE))
        req = urllib.request.Request(self.base + "/api/asus-stream", headers={"X-LanMap-Token": self.token})
        with REAL_URLOPEN(req, timeout=20) as r:
            self.assertEqual((r.status, r.headers["Content-Type"]), (200, "text/event-stream"))
            self.assertEqual(r.readline(), b"event: stats\n")
            self.assertEqual(json.loads(r.readline().decode("utf-8")[len("data: "):])["live"]["wanRxMbps"], 12.5)

    def test_sync_puts_the_routers_clients_on_the_map(self) -> None:
        self.configure()
        self.patch("fetch_snapshot", lambda: copy.deepcopy(SNAP))
        told = []
        with mock.patch.object(self.sm._alerts, "notify", lambda *a: told.append(a[0])):
            st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual((st, res["matchedClients"], res["version"], [m["mac"] for m in res["newMacs"]]), (200, 1, 2, ["02:00:00:00:00:99"]), res)
        self.assertEqual(res["topology"]["meta"]["version"], 2)
        self.assertIs(self.node("pc")["online"], True)
        self.assertEqual([m["mac"] for m in self.sm._last_new_macs], ["02:00:00:00:00:99"])
        self.assertIn("new_mac", told)
        events = [(e["kind"], e["nodeId"]) for e in self.sm._history.get_payload()["events"]]
        self.assertIn(("online", "pc"), events)
        self.assertIn(("new_mac", "02:00:00:00:00:99"), events)

        def down():
            raise RuntimeError("Synthetic router down")
        self.patch("fetch_snapshot", down)
        self.assertEqual(self.call("POST", "/api/asus-sync", {}), (400, {"ok": False, "configured": True, "error": "Synthetic router down"}))

    def test_test_uses_typed_values_over_saved_ones(self) -> None:
        self.configure()
        seen = []
        self.patch("test_connection", lambda cfg: seen.append(cfg) or {"ok": True, "model": "Synthetic GT-AX"})
        self.assertEqual(self.call("POST", "/api/asus-test", {"asus": {"host": "192.0.2.77", "https": True, "port": "x", "password": "syn-new"}})[0], 200)
        self.assertEqual((seen[0].host, seen[0].https, seen[0].port, seen[0].user, seen[0].password), ("192.0.2.77", True, 8443, "admin", "syn-new"))
        self.assertEqual(self.call("POST", "/api/asus-test", {"asus": {"host": "192.0.2.77", "password": ""}})[1]["error_key"], "errSecretNewAddress")
        seen.clear()
        self.assertEqual(self.call("POST", "/api/asus-test", {"password": ""})[0], 200)
        self.assertEqual(seen[0].password, "syn-saved")
        self.call("POST", "/api/asus-test", {"clearPassword": True})
        self.assertEqual((seen[1].host, seen[1].password), ("192.0.2.1", ""))

        def bad(cfg):
            raise RuntimeError("Synthetic login refused")
        self.patch("test_connection", bad)
        self.assertEqual(self.call("POST", "/api/asus-test", {}), (400, {"ok": False, "error": "Synthetic login refused"}))
        self.assertEqual(self.call("POST", "/api/asus-test", {}, token=False)[0], 401)

    # --- UniFi, OPNsense, pfSense, Omada, FRITZ!Box --------------------------------------------------------------
    def alt(self, res: dict, fail=None):
        calls = []

        def fetch(*a, site):
            calls.append(a)
            return copy.deepcopy(res)
        for mod in (self.sm, getattr(self.sm, "_lannoc_asus_sync_mod", None)):
            if mod is not None and hasattr(mod, "fetch_alt_router_sync"):
                p = mock.patch.object(mod, "fetch_alt_router_sync", fail or fetch)
                p.start()
                self.addCleanup(p.stop)
        self.sm._update_settings_under_lock(lambda cur: cur.update({"asus": {"routerType": "unifi"}}))
        return calls

    def test_other_router_types(self) -> None:
        self.configure(host="")
        calls = self.alt({"ok": True, "clients": [{"mac": "02-00-00-00-00-05", "ip": "192.0.2.55", "rssi": -50, "hostname": "syn-laptop"}, {"mac": "02:00:00:00:00:77"}],
                          "leases": [{"mac": "02:00:00:00:00:05", "static": True}], "aps": [{}], "wan": {"rxMbps": 9, "txMbps": 2}})
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[0], 400)  # no address yet
        self.configure(host="192.0.2.1", port=8443, https=True)
        st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual((st, res["routerType"], res["matchedClients"], res["clientCount"]), (200, "unifi", 1, 2), res)
        self.assertEqual(calls[0][:4], ("unifi", "192.0.2.1", 8443, True))
        pc = self.node("pc")
        self.assertEqual((pc["online"], pc["wifi"]["rssi"], pc["dhcpName"], pc["dhcpStatic"], pc["ips"]), (True, -50, "syn-laptop", True, ["192.0.2.55"]))
        # what the page reads after a sync, as for an ASUS router
        self.assertEqual((res["matchedClients"], res["router"]["wanRxMbps"], res["version"], res["topology"]["meta"]["version"]), (1, 9, 2, 2))
        self.assertTrue(res["syncedAt"] and res["durationMs"] >= 0 and [m["mac"] for m in res["newMacs"]] == ["02:00:00:00:00:77"])
        self.assertIs(self.call("GET", "/api/asus-status")[1]["connected"], True)

        def refuse(*a, site):
            raise login_refused()
        self.alt({}, refuse)
        st, res = self.call("POST", "/api/asus-sync", {})
        self.assertEqual((st, res["error_key"], self.call("GET", "/api/asus-status")[1]["lastProblems"][0]["error_key"]), (400, "vndErrLogin", "vndErrLogin"))

    def test_brand_choice_is_saved_and_used_everywhere(self) -> None:
        save = lambda **kw: self.call("POST", "/api/settings", {"asus": {"host": "192.0.2.1", "port": 443, "https": True, "user": "syn", "password": "syn-pw", **kw}})
        self.assertEqual(self.call("GET", "/api/settings")[1]["asus"]["routerType"], "asus")
        self.assertEqual(save(routerType="unifi")[1]["asus"]["routerType"], "unifi")
        self.assertEqual(save(routerType="fax")[0], 400)
        self.assertEqual(save()[1]["asus"]["routerType"], "unifi")  # an older page that does not send it keeps it
        self.assertEqual(self.call("GET", "/api/asus-status")[1]["routerType"], "unifi")
        asus_calls = []
        for name in ("fetch_live_stats", "fetch_snapshot", "test_connection"):
            self.patch(name, lambda *a: asus_calls.append(a) or {})
        calls = self.alt({"ok": True, "clients": [{"mac": "02:00:00:00:00:05", "ip": "192.0.2.5"}], "leases": [], "aps": [{}], "wan": {}})
        # test: reads the router typed in the form, without touching the map
        st, res = self.call("POST", "/api/asus-test", {"asus": {"routerType": "omada", "host": "192.0.2.9", "port": 8043, "password": "syn-pw"}})
        self.assertEqual((st, res["model"], res["clientCount"], res["apCount"]), (200, "TP-Link Omada", 1, 1), res)
        self.assertEqual(calls[-1], ("omada", "192.0.2.9", 8043, True, False, "syn", "syn-pw"))
        self.assertIs(self.node("pc")["online"], False)
        self.assertEqual(self.call("POST", "/api/asus-test", {"routerType": "fax"})[0], 400)
        # live figures: a clear answer
        self.assertEqual(self.call("GET", "/api/asus-live")[1]["error_key"], "routerLiveAsusOnly")
        # sync and scan use the saved brand
        self.assertEqual(self.call("POST", "/api/asus-sync", {})[1]["router"]["model"], "UniFi")
        n = len(calls)
        self.sm._update_settings_under_lock(lambda cur: cur["asus"].update({"host": "192.0.2.1"}))
        topo = self.sm.load_topology()
        for node in topo["nodes"]:
            node["online"] = False
        self.save_map(topo)
        with mock.patch.object(self.sm, "get_local_host_entries", lambda net: {}), mock.patch.object(self.sm, "ping_one", lambda ip: (ip, None)), \
                mock.patch.object(self.sm, "check_internet_connectivity", lambda: (True, 5)), mock.patch.object(self.sm, "read_linux_arp", lambda net: {}), \
                mock.patch.object(self.sm, "run_os_discovery_tools", lambda net: {}):
            st, res = self.call("POST", "/api/quick-scan", {})
        self.assertEqual((st, len(calls)), (200, n + 1), res)
        self.assertEqual(calls[-1][0], "unifi")
        self.assertIs(self.node("pc")["online"], True)
        self.assertEqual(asus_calls, [])  # the ASUS sign-in was never tried on it
        # another brand: what was known about the old router is forgotten
        self.assertIs(self.call("GET", "/api/asus-status")[1]["connected"], True)
        save(routerType="opnsense")
        self.assertIs(self.call("GET", "/api/asus-status")[1]["connected"], False)
        save(routerType="asus")

    # --- Nokia SR OS ---------------------------------------------------------------------------------------------
    def test_nokia_settings_test_and_sync(self) -> None:
        import nokia_client
        form = {"enabled": True, "mode": "sros", "host": "192.0.2.200", "port": "x", "username": "syn", "password": "syn-pw", "community": "syn-comm",
                "snmpVersion": "v2c", "pollMin": 99, "alertOnChange": True}
        self.assertEqual(self.call("POST", "/api/v24/nokia/save", form), (200, {"ok": True}))
        self.call("POST", "/api/v24/nokia/save", {**form, "password": "", "community": ""})  # empty keeps the saved ones
        res = self.call("GET", "/api/v24/nokia")[1]
        self.assertEqual({k: res["config"][k] for k in ("mode", "host", "port", "hasPassword", "hasCommunity", "hasToken", "pollMin")},
                         {"mode": "sros", "host": "192.0.2.200", "port": 161, "hasPassword": True, "hasCommunity": True, "hasToken": False, "pollMin": 60})
        self.assertNotIn("syn-", json.dumps(res))
        used = []
        snap = {"ok": True, "mode": "sros", "elementCount": 1, "elements": [{"name": "syn-7750", "ip": "192.0.2.200", "model": "7750 SR-1", "ports": [],
                                          "sros": {"host": "192.0.2.200", "name": "syn-7750", "counts": {"services": 3}}}]}

        def client(what):
            return lambda self_: used.append((what, self_.cfg)) or ({"ok": True, "model": "7750 SR-1"} if what == "test" else copy.deepcopy(snap))
        with mock.patch.object(nokia_client.NokiaSwitchClient, "test_connection", client("test")), \
                mock.patch.object(nokia_client.NokiaSwitchClient, "fetch_snapshot", client("sync")):
            self.assertEqual(self.call("POST", "/api/v24/nokia/test", {"host": "192.0.2.201", "community": "syn-new"})[1]["model"], "7750 SR-1")
            self.assertEqual((used[0][1].host, used[0][1].password, used[0][1].community), ("192.0.2.201", "syn-pw", "syn-new"))
            self.assertEqual(self.call("POST", "/api/v24/nokia/test", {"host": "192.0.2.201"})[1]["error_key"], "errSecretNewAddress")
            st, res = self.call("POST", "/api/v24/nokia/sync", {"importUnmatched": True})
        self.assertEqual((st, res["imported"], res["version"], res["srosChanges"]), (200, 1, 2, 0), res)
        self.assertEqual(res["snapshot"]["elements"][0]["srosCounts"], {"services": 3})
        self.assertNotIn("sros", res["snapshot"]["elements"][0])
        self.assertTrue(any("syn-7750" in str(n["label"]) for n in self.sm.load_topology()["nodes"]))
        st, res = self.call("GET", "/api/v24/nokia/services")
        self.assertEqual((st, res["ok"], "192.0.2.200" in res["hosts"]), (200, True, True), res)

        def down(self_):
            raise RuntimeError("Synthetic SNMP timeout")
        with mock.patch.object(nokia_client.NokiaSwitchClient, "fetch_snapshot", down):
            self.assertEqual(self.call("POST", "/api/v24/nokia/sync", {}), (400, {"ok": False, "error": "Synthetic SNMP timeout"}))
        for what in ("save", "test", "sync"):
            self.assertEqual(self.call("POST", f"/api/v24/nokia/{what}", {}, token=False)[0], 401, what)


if __name__ == "__main__":
    unittest.main()
