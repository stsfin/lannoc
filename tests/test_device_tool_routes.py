"""The tools for the devices on the map, on a real server: diagnostics, service checks, metrics, MAC lookup, LLDP links,
Wake-on-LAN and power, containers, UPS, DNS blocker and the domain / certificate tracker. Nothing leaves this computer: what
would talk to a device or the internet is synthetic."""
from __future__ import annotations

import copy
import json
import sys
import threading
import unittest
from unittest import mock

from live_server import LiveServerCase

A, B = "02:00:00:00:00:0A", "02:00:00:00:00:0B"


class DeviceToolRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1, "subnet": "192.0.2.0/24"}, "links": [], "nodes": [
            {"id": "sw1", "label": "Switch A", "category": "switch", "ips": ["192.0.2.10"], "mac": A, "macs": [A]},
            {"id": "sw2", "label": "Switch B", "category": "switch", "ips": ["192.0.2.11"], "mac": B, "macs": [B], "ports": [22, 4242]}]})
        self.said: list = []
        p = mock.patch.object(self.sm._alerts, "notify", lambda *a: self.said.append(a[:2]))
        p.start()
        self.addCleanup(p.stop)

    def fake(self, name: str, fn) -> list:
        """Replaces a function in every module that has it; returns the list of its calls."""
        calls: list = []

        def stand_in(*a, **k):
            calls.append((a, k))
            return fn(*a, **k)
        orig = next(getattr(m, name) for m in list(sys.modules.values()) if callable(getattr(m, name, None)) and getattr(getattr(m, name), "__module__", "") == m.__name__)
        for m in list(sys.modules.values()):
            if getattr(m, name, None) is orig:
                p = mock.patch.object(m, name, stand_in)
                p.start()
                self.addCleanup(p.stop)
        return calls

    def node(self, nid: str) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == nid)

    def test_every_tool_needs_sign_in(self) -> None:
        for path in ("diagnostics", "docker-containers", "discover-services", "node-metrics", "service-check", "lldp/discover", "mac-enrich", "mac-cache/clear",
                     "wol", "power-action", "v33/power-cycle", "ups-status", "dns-guard", "domains-certs", "domains-certs/check"):
            self.assertEqual(self.call("POST", "/api/" + path, {}, token=False)[0], 401, path)
        for path in ("mac-lookup?mac=" + A, "domains-certs"):
            self.assertEqual(self.call("GET", "/api/" + path, token=False)[0], 401, path)

    def test_diagnostics(self) -> None:
        calls = self.fake("run_diagnostics", lambda ip, mode: {"ok": True, "mode": mode, "openPorts": [22, 443]})
        self.assertEqual(self.call("POST", "/api/diagnostics", {"ip": "192.0.2.11", "mode": "Ping"})[1]["mode"], "ping")
        self.call("POST", "/api/diagnostics", {"ip": "192.0.2.11", "mode": "ports", "nodeId": "sw2"})
        self.assertEqual(self.node("sw2")["ports"], [22, 4242])  # only saved when asked
        st, res = self.call("POST", "/api/diagnostics", {"ip": "192.0.2.11", "mode": "ports", "nodeId": "sw2", "savePorts": "yes"})
        self.assertEqual((st, self.node("sw2")["ports"], "topology" in res), (200, [22, 443, 4242], True))  # a port added by hand stays
        self.assertEqual(calls[0][0], ("192.0.2.11", "ping"))
        self.assertEqual(self.call("POST", "/api/diagnostics", ["x"]), (400, {"ok": False, "error": "Invalid JSON body"}))
        self.assertEqual(self.call("POST", "/api/diagnostics")[0], 400)

    def test_diagnostics_refuses_a_bad_address(self) -> None:
        self.assertEqual(self.call("POST", "/api/diagnostics", {"ip": "192.0.2.1; reboot", "mode": "ping"})[0], 400)

    def test_service_check(self) -> None:
        calls = self.fake("probe_topology_services", lambda topo, deep=False, node_ids=None, **k: {
            "checked": 2, "up": 1, "down": 1, "durationMs": 5, "downTransitions": [{"nodeId": "sw1", "label": "Switch A", "name": "Web", "port": 443}],
            "expiringTls": [{"nodeId": "sw2", "label": "Switch B", "name": "Web", "port": 443, "tlsDaysLeft": 3}]})
        st, res = self.call("POST", "/api/service-check", {"deep": True, "nodeIds": ["sw1", " "]})
        self.assertEqual((st, res["checked"], res["up"], res["down"], "topology" in res), (200, 2, 1, 1, True))
        self.assertEqual(calls[0][1], {"deep": True, "node_ids": ["sw1"]})
        self.assertEqual(self.said, [("service_down", "sw1"), ("tls_expiring", "sw2")])
        self.assertIn(("service_down", "sw1"), [(e["kind"], e["nodeId"]) for e in self.sm._history.get_payload()["events"]])

    def test_node_metrics(self) -> None:
        def store(topo, results):
            topo["nodes"][0]["cpuPct"] = 42
            return 1
        planned = self.fake("plan_metrics_targets", lambda topo, cfg, node_id=None: [node_id])
        self.fake("probe_metrics_targets", lambda jobs, cfg, silent: silent.append({"name": "Switch B", "error": "x"}) or jobs)
        self.fake("apply_metrics_results", store)
        st, res = self.call("POST", "/api/node-metrics", {"nodeId": " sw1 "})
        self.assertEqual((st, res["updated"], self.node("sw1")["cpuPct"], planned[0][1], res["targets"], res["silent"]), (200, 1, 42, {"node_id": "sw1"}, 1, [{"name": "Switch B", "error": "x"}]))
        self.assertEqual(self.call("POST", "/api/node-metrics", ["x"])[0], 400)

    def test_node_metrics_of_an_unknown_device(self) -> None:
        self.assertEqual(self.call("POST", "/api/node-metrics", {"nodeId": "gone"})[0], 404)

    def test_mac_lookup_enrich_and_clear(self) -> None:
        ml = self.sm._mac_lookup
        info = {"mac": A, "company": "Synthetic Ltd"}
        with mock.patch.object(ml, "lookup", lambda mac, force_refresh=False: (dict(info), not force_refresh)):
            st, res = self.call("GET", "/api/mac-lookup?mac=" + A)
            self.assertIsInstance(res.pop("cacheCount"), int)  # how many depends on the lookups at the start of the server
            self.assertEqual((st, res), (200, {"ok": True, "mac": A, "cached": True, "info": info}))
            self.assertIs(self.call("GET", f"/api/mac-lookup?mac={A}&refresh=1")[1]["cached"], False)
        self.assertEqual(self.call("GET", "/api/mac-lookup")[0], 400)
        self.assertEqual(self.call("GET", "/api/mac-lookup?mac=zz")[0], 400)
        seen = []

        def enrich(topo, node_id=None, force=False):
            seen.append((node_id, force))
            topo["nodes"][0]["vendor"] = "Synthetic Ltd"
            return {"totalNodes": 2, "enriched": 1, "fromCache": 0, "apiCalls": 1, "errors": 0, "cacheCount": 1}
        with mock.patch.object(ml, "enrich_topology", enrich):
            st, res = self.call("POST", "/api/mac-enrich", {"nodeId": "sw1", "force": "true"})
        self.assertEqual((st, res["enriched"], seen, self.node("sw1")["vendor"]), (200, 1, [("sw1", True)], "Synthetic Ltd"))
        self.assertEqual(self.call("POST", "/api/mac-enrich", {"nodeId": "gone"})[0], 404)
        self.assertEqual(self.call("POST", "/api/mac-enrich", ["x"])[0], 400)
        self.assertEqual(self.call("POST", "/api/mac-cache/clear", {}), (200, {"ok": True, "cacheCount": 0}))

    def test_lldp_neighbours_become_links(self) -> None:
        def poll(host, **kw):
            if host == "192.0.2.11":
                raise OSError("Synthetic timeout")
            return [{"remoteMac": B, "remoteName": "", "localPort": "ether7", "remotePort": "Port 3", "protocol": "LLDP"}, {"remoteName": "stranger", "localPort": "ether8"}]
        calls = self.fake("poll_lldp_cdp_neighbors", poll)
        st, res = self.call("POST", "/api/lldp/discover", {"community": "syn"})
        self.assertEqual((st, res["polled"], res["neighborsFound"], res["linksCreated"], res["linksConfirmed"]), (200, 1, 2, 1, 0), res)
        link = self.sm.load_topology()["links"][0]
        self.assertEqual((link["from"], link["to"], link["srcPort"], link["dstPort"], link["confirmed"]), ("sw1", "sw2", 7, 3, True))
        self.assertEqual((calls[0][1]["community"], calls[0][1]["version"]), ("syn", "v2c"))
        self.assertEqual(self.call("POST", "/api/lldp/discover", {"host": "192.0.2.10"})[1]["linksCreated"], 0)
        # a link drawn by hand the other way round is confirmed, with the ports on the right ends
        topo = self.sm.load_topology()
        topo["links"] = [{"id": "l1", "from": "sw2", "to": "sw1", "type": "ethernet"}]
        self.save_map(topo)
        self.assertEqual(self.call("POST", "/api/lldp/discover", {})[1]["linksConfirmed"], 1)
        link = self.sm.load_topology()["links"][0]
        self.assertEqual((link["srcPort"], link["dstPort"], link["confirmed"]), (3, 7, True))

    def test_wake_on_lan(self) -> None:
        woken = self.fake("send_wol", lambda mac, subnet: ["192.0.2.255:9"])
        self.assertEqual(self.call("POST", "/api/wol", {"nodeId": "sw1"}), (200, {"ok": True, "sent": [{"mac": A, "targets": ["192.0.2.255:9"]}]}))
        self.assertEqual(len(self.call("POST", "/api/wol", {"mac": f"{A} / {B.lower().replace(':', '-')}, {A}"})[1]["sent"]), 2)
        self.assertEqual([c[0][0] for c in woken], [A, A, B])
        for bad in ({}, {"mac": "zz"}, {"nodeId": "gone"}):
            st, res = self.call("POST", "/api/wol", bad)
            self.assertEqual((st, res["error_key"]), (400, "wolErrMac"))

    def test_power(self) -> None:
        calls = self.fake("remote_power_action", lambda *a, **k: {"ok": True})
        with mock.patch.object(self.sm, "_get_raw_integrations_settings", lambda: {"windowsUser": "u", "windowsPass": "syn-w", "windowsPort": 2222, "windowsHost": "192.0.2.19, 192.0.2.20", "truenasHost": "192.0.2.21", "truenasApiKey": "syn-t"}):
            self.assertEqual(self.call("POST", "/api/power-action", {"kind": "Windows", "host": "192.0.2.20", "action": "Reboot"}), (200, {"ok": True}))
            self.call("POST", "/api/power-action", {"kind": "truenas", "host": "192.0.2.21", "action": "shutdown"})
            self.assertEqual(self.call("POST", "/api/power-action", {"kind": "toaster"})[1]["ok"], False)
            for kind in ("windows", "truenas"):  # the saved password and key go only to the addresses of Settings
                res = self.call("POST", "/api/power-action", {"kind": kind, "host": "192.0.2.99", "action": "shutdown"})[1]
                self.assertEqual((res["ok"], res["error_key"]), (False, "pwrErrHost"))
        self.assertEqual(calls, [(("windows", "192.0.2.20", "reboot"), {"user": "u", "secret": "syn-w", "port": 2222}), (("truenas", "https://192.0.2.21", "shutdown"), {"user": "", "secret": "syn-t", "port": 22})])
        plugs = self.fake("power_cycle_plug", lambda saved, body: {"ok": True, "target": body["target"]})
        self.assertEqual(self.call("POST", "/api/v33/power-cycle", {"target": "192.0.2.30"}), (200, {"ok": True, "target": "192.0.2.30"}))
        self.assertEqual(len(plugs), 1)
        self.assertEqual(self.call("POST", "/api/v33/power-cycle")[0], 400)

    def test_containers_ssdp_and_ups(self) -> None:
        self.fake("discover_ssdp_services", lambda sec: [{"ip": "192.0.2.40"}])
        self.assertEqual(self.call("POST", "/api/discover-services", {}), (200, {"ok": True, "found": [{"ip": "192.0.2.40"}]}))
        import lannoc_docker
        with mock.patch.object(lannoc_docker, "fetch_device_containers", lambda ip, cfg, nodes: {"ok": True, "ip": ip}):
            self.assertEqual(self.call("POST", "/api/docker-containers", {"ip": "192.0.2.41"}), (200, {"ok": True, "ip": "192.0.2.41"}))
        ups = self.fake("fetch_nut_ups", lambda ip, port, name: {"ok": True, "chargePct": 99.0})
        self.assertEqual(self.call("POST", "/api/ups-status", {"ip": "192.0.2.42"})[1]["chargePct"], 99.0)
        self.assertEqual(ups[0][0], ("192.0.2.42", 3493, "ups"))

    def test_dns_blocker_settings(self) -> None:
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) for k in list(cur) if k.startswith("dns")])
        calls = self.fake("fetch_dns_guard_stats", lambda cfg: {"ok": True})
        self.call("POST", "/api/dns-guard", {"url": "http://192.0.2.50", "type": "pihole", "token": "typed"})
        self.sm._update_settings_under_lock(lambda cur: cur.update({"dnsBlockerProvider": "adguard", "dnsBlockerUrl": "http://192.0.2.51", "dnsBlockerUser": "u", "dnsBlockerSecret": "syn"}))
        self.call("POST", "/api/dns-guard", {})
        self.sm._update_settings_under_lock(lambda cur: cur.update({"dnsGuard": {"url": "http://192.0.2.52"}}))
        self.call("POST", "/api/dns-guard", {})
        self.assertEqual([c[0][0]["url"][-2:] for c in calls], ["50", "51", "52"])
        self.assertEqual(calls[1][0][0]["token"], "u:syn")

    # --- domains and certificates -----------------------------------------------------------------------------------
    def test_domains_and_certificates(self) -> None:
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("trackedDomainsCerts", None))
        free: list[bool] = []
        during = []

        def checked(target, *a, **k):
            def other_request():
                got = self.sm._settings_lock.acquire(timeout=1)
                free.append(got)
                if got:
                    self.sm._settings_lock.release()
            t = threading.Thread(target=other_request)
            t.start()
            t.join()
            if free[-1] and during:
                during.pop()()
            return {"ok": True, "daysLeft": 5 if target == "soon.example.com" else 200}
        self.fake("check_ssl_cert", checked)
        self.fake("check_domain_rdap", checked)
        items = [{"type": "ssl", "target": "soon.example.com"}, {"type": "domain", "target": "example.com"}]
        st, res = self.call("POST", "/api/domains-certs", {"items": items})
        self.assertEqual((st, [i["daysLeft"] for i in res["items"]], len(res["expiring"])), (200, [5, 200], 1), res)
        self.assertEqual(self.said, [("tls_expiring", "soon.example.com")])
        self.assertEqual([i["target"] for i in self.call("GET", "/api/domains-certs")[1]["items"]], ["soon.example.com", "example.com"])
        self.assertEqual(free, [True, True], "the settings lock was held while asking the internet")

        # someone removes one and adds another while a check runs: their list is kept, with the new results on it
        def edit():
            self.sm._update_settings_under_lock(lambda cur: cur.update({"trackedDomainsCerts": [
                {"type": "ssl", "target": "soon.example.com", "warnDays": 60}, {"type": "ssl", "target": "new.example.com"}]}))
        during.append(edit)
        self.assertEqual(self.call("POST", "/api/domains-certs/check", {})[0], 200)
        now = self.call("GET", "/api/domains-certs")[1]["items"]
        self.assertEqual([(i["target"], i.get("daysLeft"), i.get("warnDays")) for i in now], [("soon.example.com", 5, 60), ("new.example.com", None, None)])
        json.dumps(copy.deepcopy(now))


if __name__ == "__main__":
    unittest.main()
