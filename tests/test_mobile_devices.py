"""Synthetic bidirectional tests for mobile device away-mode, bulk toggle, suggestions, and suppression."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_server  # noqa: F401 - wires sys.path for modules
import lannoc_flow_scheduler
import lannoc_health_score
import lannoc_mobile_devices
import lannoc_self_healing
import lannoc_status_history


class TestMobileDevices(unittest.TestCase):
    def test_health_score_and_uptime_ignore_away_mobile_device(self) -> None:
        topo = {
            "nodes": [
                {"id": "gw", "label": "Gateway", "online": True, "critical": True},
                {"id": "laptop", "label": "Work Laptop", "online": False, "critical": True, "mobileDevice": True},
            ]
        }
        hs = lannoc_health_score.compute_health_score(topo)
        self.assertEqual(hs["breakdown"]["availability"]["away"], 1)
        self.assertEqual(hs["breakdown"]["availability"]["criticalOffline"], 0)
        self.assertEqual(hs["breakdown"]["availability"]["score"], 40.0)

        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            # Record 1 online sample, then 3 away samples for laptop
            lannoc_status_history.record_sample(dd, [{"id": "laptop", "online": True, "mobileDevice": True}], now=1700000000)
            for i in range(3):
                lannoc_status_history.record_sample(dd, [{"id": "laptop", "online": False, "mobileDevice": True}], now=1700000300 + i * 300)
            hist = lannoc_status_history.device_history(dd, days=7, now=1700002000)
            self.assertEqual(hist["laptop"]["uptime_pct"], 100.0)

    def test_self_healing_and_offline_flow_suppressed_for_mobile_device(self) -> None:
        topo = {
            "nodes": [
                {"id": "lap1", "label": "MacBook", "ips": ["192.168.50.88"], "online": False, "mobileDevice": True},
            ]
        }
        saved = {
            "v40SelfHeal": [
                {"id": "r1", "enabled": True, "target": "192.168.50.88", "offlineMin": 1, "action": "alert", "cooldownMin": 5}
            ]
        }
        due = lannoc_self_healing.due_self_heal_rules(saved, topo)
        self.assertEqual(due, [])

        import datetime as _dt
        msg, _ = lannoc_flow_scheduler._flow_trigger_reason(
            saved, topo, Path("."), "f1", "n1", "trigger_offline",
            {"target": "192.168.50.88", "offlineMin": 0}, _dt.datetime.now(_dt.timezone.utc), True, {},
        )
        self.assertEqual(msg, "")

    def test_suggestions_and_bulk_toggle_do_not_auto_mark(self) -> None:
        topo = {
            "nodes": [
                {"id": "rtr", "label": "Core Router", "category": "router", "ips": ["192.168.50.1"], "online": True},
                {"id": "tab1", "label": "iPad", "category": "client", "ips": ["192.168.50.40"], "online": False, "lastSeen": "2026-12-25T10:00:00Z"},
                {"id": "lap2", "label": "Laptop", "category": "workstation", "ips": ["192.168.50.41"], "online": False},
            ]
        }
        events = [
            {"kind": "offline", "nodeId": "rtr"},
            {"kind": "online", "nodeId": "rtr"},
            {"kind": "offline", "nodeId": "rtr"},
            {"kind": "online", "nodeId": "rtr"},
            {"kind": "offline", "nodeId": "tab1"},
            {"kind": "online", "nodeId": "tab1"},
            {"kind": "offline", "nodeId": "tab1"},
            {"kind": "online", "nodeId": "tab1"},
        ]
        sug = lannoc_mobile_devices.suggest_mobile_devices(topo, events, min_transitions=4)
        self.assertEqual([s["id"] for s in sug], ["tab1"])
        # Never auto-sets mobileDevice
        self.assertFalse(topo["nodes"][1].get("mobileDevice"))

        # Bulk set both tab1 and lap2, then unmark lap2
        res_on = lannoc_mobile_devices.bulk_set_mobile(topo, ["tab1", "lap2"], True)
        self.assertEqual(res_on["count"], 2)
        self.assertTrue(lannoc_mobile_devices.is_device_away(topo["nodes"][1]))
        self.assertTrue(lannoc_mobile_devices.is_device_away(topo["nodes"][2]))
        res_off = lannoc_mobile_devices.bulk_set_mobile(topo, ["lap2"], False)
        self.assertEqual(res_off["count"], 1)
        self.assertFalse(lannoc_mobile_devices.is_mobile_device(topo["nodes"][2]))


class TestMobileDevicesLiveApi(live_server.LiveServerCase):
    def test_get_and_post_mobile_devices_roundtrip(self) -> None:
        st_t, topo = self.call("GET", "/api/topology")
        self.assertEqual(st_t, 200)
        nid = topo["nodes"][0]["id"]
        status, res = self.call("POST", "/api/map/mobile-devices", {"nodeIds": [nid], "mobile": True})
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        self.assertIn(nid, res["updated"])

        st_get, data = self.call("GET", "/api/map/mobile-devices")
        self.assertEqual(st_get, 200)
        self.assertIn(nid, data["mobileNodeIds"])

        # Bidirectional: unmark and verify
        status2, res2 = self.call("POST", "/api/map/mobile-devices", {"nodeIds": [nid], "mobile": False})
        self.assertEqual(status2, 200)
        st_get2, data2 = self.call("GET", "/api/map/mobile-devices")
        self.assertEqual(st_get2, 200)
        self.assertNotIn(nid, data2["mobileNodeIds"])


if __name__ == "__main__":
    unittest.main()
