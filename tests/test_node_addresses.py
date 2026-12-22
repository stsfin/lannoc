"""Features that look a device up by address find it on a map that keeps addresses in "ips", as Z9's own maps do."""
import _paths  # noqa: F401

import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_automation
import lannoc_common as common
import lannoc_crypto_cmdb
import lannoc_ops_advisor
import lannoc_rogue_mac
import lannoc_tls_radar
import lannoc_watchtower_arp

TOPO = {"nodes": [
    {"id": "sw", "label": "Syn-Switch", "category": "switch", "ips": ["10.9.0.2"], "mac": "02:00:00:00:00:02", "online": True},
    {"id": "web", "label": "Syn-Web", "category": "server", "ips": ["10.9.0.3", "10.9.1.3"], "mac": "02:00:00:00:00:03", "online": False,
     "services": [{"port": 443, "name": "https"}]},
], "links": [{"source": "sw", "target": "web"}]}


class NodeAddressTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_ips_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_helper(self):
        self.assertEqual(common.node_ips({"ip": "10.9.0.1", "ips": ["10.9.0.1", "", None, "10.9.0.4"]}), ["10.9.0.1", "10.9.0.4"])
        self.assertEqual(common.node_ips({"ips": "10.9.0.1"}), [])
        self.assertEqual(common.node_ips(None), [])

    def test_url_helpers_keep_the_secret_out_of_answers_and_in_the_file(self):
        full = "http://admin:syn-pass@10.9.0.5:81/snap.jpg?token=syn-secret"
        shown = common.url_without_secrets(full)
        self.assertEqual(shown, "http://10.9.0.5:81/snap.jpg?…")
        self.assertEqual(common.kept_url(shown, full), full)
        self.assertEqual(common.kept_url("http://10.9.0.6/x", full), "http://10.9.0.6/x")

    def test_ip_conflict_is_found_and_stays_acknowledged(self):
        a = {"id": "a", "label": "Syn-A", "ips": ["10.9.0.9"], "mac": "02:00:00:00:00:0A", "online": True}
        b = {"id": "b", "label": "Syn-B", "ips": ["10.9.0.9"], "mac": "02:00:00:00:00:0B", "online": True}
        c = {"id": "c", "label": "Syn-C", "ips": ["10.9.0.10"], "mac": "02:00:00:00:00:0C", "online": True}
        self.scan(a, c)
        self.assertEqual([x["type"] for x in self.scan({**a, "online": False}, c, b)], ["new_mac"])  # DHCP gave the address on
        both = self.scan(a, c, b)
        self.assertEqual([(x["type"], x["name"]) for x in both], [("mac_conflict", "Syn-B")])
        f = self.d / "rogue_macs.json"
        st = json.loads(f.read_text(encoding="utf-8"))
        for x in st["alerts"]:
            x["acked"] = True
        f.write_text(json.dumps(st), encoding="utf-8")
        self.assertEqual(self.scan(a, c, b), [])

    def scan(self, *nodes):
        return lannoc_rogue_mac.evaluate_rogue_devices(self.d, list(nodes))["newFindings"]

    def test_a_flow_and_a_self_healing_rule_that_name_a_device_by_ip_fire(self):
        reason, ctx = lannoc_automation._flow_trigger_reason({}, TOPO, self.d, "syn-f", "n1", "trigger_offline", {"target": "10.9.1.3", "offlineMin": 0},
                                                             dt.datetime(2026, 1, 1), True, {})
        self.assertIn("Syn-Web", reason)
        self.assertEqual(ctx["node.ip"], "10.9.0.3")
        saved = {}
        rid = lannoc_ops_advisor.save_self_heal_rule(saved, {"target": "10.9.0.3", "offlineMin": 1})["id"]
        with mock.patch.dict(lannoc_ops_advisor._SELF_HEAL_OFFLINE_SINCE, {rid: time.time() - 90}):
            self.assertEqual(lannoc_ops_advisor.due_self_heal_rules(saved, TOPO), [rid])

    def test_certificate_targets_and_arp_baseline_come_from_the_map(self):
        (self.d / "topology.json").write_text(json.dumps(TOPO), encoding="utf-8")
        self.assertEqual([(t["host"], t["port"]) for t in lannoc_tls_radar.discover_topology_targets(self.d)], [("10.9.0.3", 443)])
        saved = {}
        with mock.patch.object(lannoc_watchtower_arp, "_read_arp_table", lambda: []):
            lannoc_watchtower_arp.approve_arp_baseline(saved, TOPO)
        self.assertEqual(saved["v42ArpBaseline"], {"10.9.0.2": "02:00:00:00:00:02", "10.9.0.3": "02:00:00:00:00:03", "10.9.1.3": "02:00:00:00:00:03"})

    def test_crypto_check_asks_the_services_of_a_map_device(self):
        asked = []
        with mock.patch.object(lannoc_crypto_cmdb, "_probe_tls_host", lambda h, p=443, *a, **k: asked.append((h, p)) or {"ok": False}), \
                mock.patch.object(lannoc_crypto_cmdb, "_probe_ssh_host", lambda *a, **k: {"ok": False}):
            lannoc_crypto_cmdb.run_crypto_audit({}, TOPO)
        self.assertIn(("10.9.0.3", 443), asked)

    def test_ai_gets_the_newest_events_and_real_addresses(self):
        import lannoc_visibility as vis
        events = [{"ts": f"2026-01-{30 - i:02d}T00:00:00Z", "kind": "offline", "label": f"Syn-{i:02d}"} for i in range(30)]  # newest first, as stored
        hist, topo = self.d / "history.json", self.d / "topology.json"
        hist.write_text(json.dumps({"events": events}), encoding="utf-8")
        topo.write_text(json.dumps(TOPO), encoding="utf-8")
        text = vis._build_noc_context(self.d, topo, hist)
        self.assertIn("Syn-00", text)
        self.assertNotIn("Syn-29", text)
        self.assertIn("10.9.0.3", text)


if __name__ == "__main__":
    unittest.main()
