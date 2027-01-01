"""Batch 17 routes through the router, against synthetic data in both directions: /api/v29 TrueNAS pools, HA power sensors,
annotations, port baseline; /api/v35 VPN mesh settings and digest preview; /api/v51 AI options and helpers; /api/noc vendor
configs / live / poll / probe, syslog and traps, cable trace, DHCP/DNS, firmware EOL.
Outside calls (TrueNAS, Home Assistant, vendor APIs, the local AI model, UDP listeners) are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import z9_expiry_calendar
import z9_iperf3
import z9_firmware_age
import z9_dhcp_dns_check
import z9_path_trace
import z9_port_baseline
import z9_vlan_audit
import z9_isp_uptime
import z9_annotations
import z9_device_history
import z9_health_score
import z9_dns_blockers
import z9_ai_flow_builder
import z9_ai_reports
import z9_import_match
import z9_local_ai
import z9_map_query
import z9_device_poll
import z9_digest_preview
import z9_ha_power
import z9_truenas_pools
import z9_proxmox
import z9_router
import z9_syslog_traps
import z9_vendor_clients
import z9_vpn_mesh


NEW = (z9_dns_blockers, z9_truenas_pools, z9_ha_power, z9_health_score, z9_device_history, z9_annotations,
       z9_isp_uptime, z9_vlan_audit, z9_port_baseline, z9_path_trace, z9_dhcp_dns_check, z9_firmware_age, z9_iperf3, z9_expiry_calendar)

AI = (z9_local_ai, z9_ai_flow_builder, z9_ai_reports, z9_import_match, z9_map_query)


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body


class Batch17RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b17_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.topo = {"nodes": [
            {"id": "gw", "label": "Synthetic router", "ip": "10.95.0.1", "category": "router", "ports": [22, 443]},
            {"id": "nas", "label": "Synthetic NAS", "ip": "10.95.0.5", "category": "nas", "ports": [445]},
        ], "links": [{"from": "gw", "to": "nas"}]}

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            return res
        self.loader = lambda: self.topo
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "load_topology": lambda: self.topo,
            "topology_loader": lambda: self.loader,
        })
        for mod in (*NEW, z9_vpn_mesh, z9_digest_preview, z9_proxmox, *AI,
                    z9_device_poll, z9_vendor_clients, z9_syslog_traps):
            self.router.add(mod)

    def call(self, method, path, body=None, qs=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, qs or {}), path)
        return http.sent[-1]

    def test_route_counts(self):
        mods = (*NEW, z9_vpn_mesh, z9_digest_preview, z9_proxmox, *AI,
                z9_device_poll, z9_vendor_clients, z9_syslog_traps)
        paths = {(m, p) for mod in mods for m, p, *_ in mod.ROUTES if p.startswith(("/api/v29/", "/api/v35/", "/api/v51/", "/api/noc/"))}
        self.assertEqual(len(paths), 28)

    def test_truenas_and_ha_power(self):
        self.saved = {"truenas": {"host": "127.0.0.1"}}
        with mock.patch.object(z9_truenas_pools, "fetch_truenas_pools", return_value={"ok": True, "pools": []}) as tn:
            st, res = self.call("GET", "/api/v29/truenas-pools")
        self.assertEqual((st, tn.call_args.args[0]), (200, {"truenas": {"host": "127.0.0.1"}}))
        self.assertTrue(callable(tn.call_args.kwargs["ws_call_fn"]), "the TrueNAS websocket helper is passed along")
        with mock.patch.object(z9_ha_power, "fetch_ha_power_sensors", return_value={"ok": True, "sensors": []}):
            st, res = self.call("GET", "/api/v29/ha-power-sensors")
        self.assertEqual(res, {"ok": True, "sensors": []})

    def test_annotations_round_trip(self):
        st, res = self.call("POST", "/api/v29/annotations", {"annotations": [{"text": "Synthetic note", "x": 10.6, "y": "20"}, {"text": "  "}]})
        self.assertEqual([(a["text"], a["x"], a["y"]) for a in res["annotations"]], [("Synthetic note", 11, 20)])
        st, res = self.call("GET", "/api/v29/annotations")
        self.assertEqual(res["annotations"][0]["text"], "Synthetic note")
        st, res = self.call("POST", "/api/v29/annotations", None)
        self.assertEqual(st, 400)

    def test_port_baseline(self):
        st, res = self.call("POST", "/api/v29/port-baseline", {})
        self.assertEqual(st, 200)
        self.topo["nodes"][1]["ports"] = [445, 3389]
        st, res = self.call("GET", "/api/v29/port-baseline")
        self.assertIn("3389", str(res), "a newly opened port shows in the diff")

    def test_vpn_mesh_and_digest(self):
        st, res = self.call("POST", "/api/v35/vpn-mesh/config", {"enabled": True, "provider": "wireguard?", "apiToken": "synthetic-token"})
        self.assertEqual(res["config"]["provider"], "tailscale")
        self.assertNotIn("synthetic-token", str(res))
        self.assertEqual(self.saved["vpnMesh"]["apiToken"], "synthetic-token")
        st, res = self.call("GET", "/api/v35/vpn-mesh/config")
        self.assertTrue(res["config"]["enabled"])
        with mock.patch.object(z9_digest_preview, "build_v35_digest_summary", side_effect=RuntimeError("synthetic")):
            st, res = self.call("GET", "/api/v35/digest-preview")
        self.assertEqual((st, res), (400, {"ok": False, "error": "synthetic"}))

    def test_ai_options_and_helpers(self):
        self.assertEqual(self.call("POST", "/api/v51/ai/options", {"summarizeTerminalSessions": True})[1]["summarizeTerminalSessions"], True)
        self.assertEqual(self.call("GET", "/api/v45/ai/config")[1]["config"]["summarizeTerminalSessions"], True)  # where the terminal looks
        st, res = self.call("POST", "/api/v51/ai/options", {"enableFlowTriage": 0, "defaultLang": "finnish-long"})
        self.assertTrue(res["summarizeTerminalSessions"])  # saving the others leaves it
        self.assertEqual(self.saved["v51AiOpts"], {"enableFlowTriage": False, "defaultLang": "finnish-"})
        st, res = self.call("GET", "/api/v51/ai/options")
        self.assertEqual(st, 200)
        for path, fn, body, check in (
            ("/api/v51/ai/build-flow", "generate_flow_from_prompt", {"prompt": "wake the NAS", "lang": "fi"}, lambda c: (c.args[1], c.kwargs["lang"]) == ("wake the NAS", "fi")),
            ("/api/v51/ai/exec-summary", "generate_ai_exec_summary", None, lambda c: c.args[1] is self.topo and c.kwargs["lang"] == ""),
            ("/api/v51/ai/incident-report", "draft_ai_incident_report", {"incidentId": "i1"}, lambda c: c.args[3] == {"incidentId": "i1"}),
            ("/api/v51/ai/fuzzy-match", "ai_fuzzy_match_import", {"rawText": "nas 10.95.0.5"}, lambda c: c.args[2] == "nas 10.95.0.5"),
            ("/api/v51/ai/explain", "ai_explain_diff_or_cve", {"content": "CVE-0000-0000", "kind": "cve"}, lambda c: c.kwargs["kind"] == "cve"),
            ("/api/v51/ai/map-query", "ai_nl_map_query", {"query": "offline NAS"}, lambda c: c.args[2] == "offline NAS"),
        ):
            home = next(m for m in AI if any(r[1] == path for r in m.ROUTES))
            with mock.patch.object(home, fn, return_value={"ok": True}) as m:
                st, res = self.call("POST", path, body)
            self.assertEqual(st, 200, path)
            self.assertTrue(check(m.call_args), path)
        with mock.patch.object(z9_map_query, "ai_nl_map_query", side_effect=RuntimeError("model offline")):
            st, res = self.call("POST", "/api/v51/ai/map-query", {"query": "x"})
        self.assertEqual((st, res["error"]), (400, "model offline"))

    def test_vendor_configs_live_poll_probe(self):
        st, res = self.call("POST", "/api/noc/vendor-configs", {"configs": [{"id": "v1", "vendor": "UniFi", "host": "127.0.0.1", "password": "synthetic-pw"}]})
        self.assertEqual((res["configs"][0]["vendor"], res["configs"][0]["host"]), ("unifi", "127.0.0.1"))
        self.assertNotIn("synthetic-pw", str(res))
        st, res = self.call("GET", "/api/noc/vendor-configs")
        self.assertNotIn("c-pw", str(res), "no part of a password goes out")
        self.assertEqual(res["configs"][0]["id"], "v1")
        st, res = self.call("GET", "/api/noc/vendor-live")
        self.assertEqual(st, 200)
        with mock.patch.object(z9_device_poll, "poll_all_vendor_configs", return_value={"ok": True, "polled": 1}) as poll:
            st, res = self.call("POST", "/api/noc/vendor-poll", {})
        self.assertEqual((res["polled"], poll.call_args.args[0]), (1, self.d))
        with mock.patch.object(z9_vendor_clients, "dispatch_vendor_probe", return_value={"ok": False, "error": "synthetic"}) as probe:
            st, res = self.call("POST", "/api/noc/vendor-probe", {"vendor": "unifi", "host": "127.0.0.1"})
        self.assertEqual(probe.call_args.args[0], {"vendor": "unifi", "host": "127.0.0.1"})

    def test_one_vendor_config_is_added_or_deleted_without_the_others(self):
        for host in ("127.0.0.1", "127.0.0.2"):
            st, res = self.call("POST", "/api/noc/vendor-configs", {"action": "add", "config": {"vendor": "huawei", "host": host, "password": f"synthetic-{host}"}})
        first, second = res["configs"]
        self.assertNotEqual(first["id"], second["id"])
        st, res = self.call("POST", "/api/noc/vendor-configs", {"action": "delete", "id": first["id"]})
        self.assertEqual([c["host"] for c in res["configs"]], ["127.0.0.2"])
        kept = z9_device_poll.get_vendor_configs(self.d, include_secrets=True)
        self.assertEqual(kept[0]["password"], "synthetic-127.0.0.2")
        st, res = self.call("POST", "/api/noc/vendor-configs", {"action": "delete", "id": "unknown"})
        self.assertEqual(len(res["configs"]), 1)

    def test_syslog_actions(self):
        st, res = self.call("POST", "/api/noc/syslog", {"action": "test"})
        self.assertEqual(res["events"][0]["sourceIp"], "127.0.0.1")
        st, res = self.call("GET", "/api/noc/syslog")
        self.assertEqual(len(res["events"]), 1)
        st, res = self.call("POST", "/api/noc/syslog", {"action": "clear"})
        self.assertEqual(res["events"], [])
        with mock.patch.object(z9_syslog_traps, "start_syslog_trap_listeners", return_value={"ok": True}) as start:
            self.call("POST", "/api/noc/syslog", {})
            st, res = self.call("POST", "/api/noc/syslog", {"syslogPort": 70000})
        self.assertEqual((st, res["error_key"], start.call_count), (400, "errNumberRange", 1))
        self.assertEqual(start.call_args.args[1:], (self.loader, 5140, 1620), "the listener gets the loader, not a snapshot")
        with mock.patch.object(z9_syslog_traps, "stop_syslog_trap_listeners", return_value={"ok": True, "running": False}) as stop:
            st, res = self.call("POST", "/api/noc/syslog", {"action": "STOP"})
        stop.assert_called_once_with()

    def test_dns_check_answers_in_time_and_leaves_other_connections_alone(self):
        import socket
        import threading
        import z9_dhcp_dns_check as tools
        slow = threading.Event()
        self.addCleanup(slow.set)

        def ptr(ip):
            if ip.endswith(".9"):
                slow.wait(10)
            return ("syn.example", [], [])

        nodes = [{"id": "a", "ip": "192.0.2.1"}, {"id": "b", "ip": "192.0.2.2"}, {"id": "c", "ip": "192.0.2.9"}]
        with mock.patch.object(z9_dhcp_dns_check.socket, "gethostbyaddr", ptr), mock.patch.object(z9_dhcp_dns_check.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("192.0.2.1", 0))]), \
                mock.patch.object(tools, "DNS_CHECK_SEC", 0.5):
            t0 = time.monotonic()
            rows = z9_dhcp_dns_check.analyze_dhcp_and_dns({"nodes": nodes})["dnsRows"]
            self.assertLess(time.monotonic() - t0, 5)
        self.assertEqual([(r["nodeId"], r["ptr"], r["mismatch"]) for r in rows], [("a", "syn.example", False), ("b", "syn.example", True), ("c", "", False)])
        self.assertIsNone(socket.getdefaulttimeout())

    def test_trace_dhcp_dns_and_eol(self):
        st, res = self.call("GET", "/api/noc/trace-path", qs={"nodeId": ["nas"]})
        self.assertEqual(st, 200)
        st, res = self.call("GET", "/api/noc/dhcp-dns")
        self.assertEqual(st, 200)
        st, res = self.call("GET", "/api/noc/firmware-eol")
        self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main()
