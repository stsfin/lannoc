"""Synthetic bidirectional tests for live switch port control (Aruba, RouterOS, SwOS, UniFi) and capabilities."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import live_server
import lannoc_switch_control as sc
import lannoc_switch_port_notes as spn


class _MockOpener:
    def __init__(self, status: int = 200, body: bytes = b'{"cookie":"sessionId=abc"}') -> None:
        self.calls: list[tuple[str, str, bytes]] = []
        self.status = status
        self.body = body

    def __call__(self, req, timeout: float = 8.0):
        self.calls.append((req.get_method(), req.full_url, req.data or b""))
        return self.status, self.body, {}


class TestSwitchFaceplateControl(unittest.TestCase):
    def _topo_with_switch(self, sw_id: str, ip: str, vendor: str = "", mac: str = "") -> dict:
        return {
            "nodes": [
                {
                    "id": sw_id,
                    "label": "Core-SW-01",
                    "category": "switch",
                    "ips": [ip],
                    "mac": mac,
                    "vendor": vendor,
                    "switchPorts": [
                        {"port": 4, "name": "ether4", "up": True, "speed": "1G", "poeWatts": 12.4},
                    ],
                }
            ],
            "links": [],
        }

    def test_aruba_set_vlan_label_poe_and_bounce(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            topo = self._topo_with_switch("sw-aruba", "192.168.50.10")
            saved = {"aruba": {"switches": [{"host": "192.168.50.10", "port": 443, "user": "admin", "password": "secret", "useHttps": True}]}}
            op = _MockOpener()

            # Set VLAN
            r_vlan = spn.execute_switch_port_action(dd, saved, topo, {"switchId": "sw-aruba", "port": "4", "action": "set_vlan", "vlan": "20"}, opener=op, bounce_sec=0)
            self.assertTrue(r_vlan["ok"])
            self.assertTrue(r_vlan["appliedOnSwitch"])
            self.assertEqual(r_vlan["vendor"], "aruba")
            self.assertTrue(any(m == "PUT" and "/rest/v7/vlans-ports/20-4" in u for m, u, _ in op.calls))
            self.assertEqual(topo["nodes"][0]["portVlans"]["4"]["vlan"], "20")

            # Bounce PoE sends PUT off then PUT on, and logs out
            op.calls.clear()
            r_bounce = spn.execute_switch_port_action(dd, saved, topo, {"switchId": "sw-aruba", "port": "4", "action": "poe_bounce"}, opener=op, bounce_sec=0)
            self.assertTrue(r_bounce["ok"])
            poe_puts = [json.loads(b.decode()) for m, u, b in op.calls if m == "PUT" and u.endswith("/ports/4/poe")]
            self.assertEqual([p["is_poe_enabled"] for p in poe_puts], [False, True])
            self.assertTrue(any(m == "DELETE" and u.endswith("/login-sessions") for m, u, _ in op.calls))

            # Switch HTTP 500 error propagates honestly (does NOT pretend success)
            op_err = _MockOpener(status=500)
            r_fail = spn.execute_switch_port_action(dd, saved, topo, {"switchId": "sw-aruba", "port": "4", "action": "set_label", "label": "AP-Lobby"}, opener=op_err, bounce_sec=0)
            self.assertFalse(r_fail["ok"])

    def test_routeros_swos_and_unifi_port_control(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            # RouterOS: resolves port 4 -> ether4
            topo_ros = self._topo_with_switch("sw-ros", "192.168.50.11")
            saved_ros = {"routeros": {"devices": [{"host": "192.168.50.11", "port": 443, "user": "admin", "password": "pw", "useHttps": True}]}}
            op_ros = _MockOpener()
            r1 = spn.execute_switch_port_action(dd, saved_ros, topo_ros, {"switchId": "sw-ros", "port": "4", "action": "poe_bounce"}, opener=op_ros, bounce_sec=0)
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["vendor"], "routeros")
            self.assertTrue(any(m == "POST" and "/rest/interface/ethernet/poe/power-cycle" in u and b'"ether4"' in b for m, u, b in op_ros.calls))

            # SwOS: label + PoE off -> on
            topo_swos = self._topo_with_switch("sw-swos", "192.168.50.12")
            saved_swos = {"swos": {"switches": [{"host": "192.168.50.12", "port": 80, "user": "admin", "password": "pw"}]}}
            op_swos = _MockOpener()
            r2 = spn.execute_switch_port_action(dd, saved_swos, topo_swos, {"switchId": "sw-swos", "port": "4", "action": "set_poe", "poeEnabled": False}, opener=op_swos, bounce_sec=0)
            self.assertTrue(r2["ok"])
            self.assertEqual(r2["vendor"], "swos")
            self.assertTrue(any(u.endswith("/poe.b") and b"0x00" in b for _, u, b in op_swos.calls))
            self.assertFalse(topo_swos["nodes"][0]["switchPorts"][0]["poeEnabled"])

            # UniFi: power-cycle via cmd/devmgr
            topo_uni = self._topo_with_switch("sw-uni", "192.168.50.13", vendor="Ubiquiti UniFi", mac="aa:bb:cc:dd:ee:ff")
            saved_uni = {"asus": {"routerType": "unifi", "host": "192.168.50.2", "port": 443, "password": "api-key-123"}}
            op_uni = _MockOpener()
            r3 = spn.execute_switch_port_action(dd, saved_uni, topo_uni, {"switchId": "sw-uni", "port": "4", "action": "poe_bounce"}, opener=op_uni, bounce_sec=0)
            self.assertTrue(r3["ok"])
            self.assertEqual(r3["vendor"], "unifi")
            self.assertTrue(any("/cmd/devmgr" in u and b'"power-cycle"' in b for _, u, b in op_uni.calls))

    def test_unmanaged_switch_notes_map_only_and_refuses_poe_bounce(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            topo = self._topo_with_switch("sw-dumb", "192.168.50.99")
            r_lbl = spn.execute_switch_port_action(dd, {}, topo, {"switchId": "sw-dumb", "port": "2", "action": "set_label", "label": "Printer"})
            self.assertTrue(r_lbl["ok"])
            self.assertFalse(r_lbl["appliedOnSwitch"])
            self.assertEqual(topo["nodes"][0]["portLabels"]["2"], "Printer")

            r_poe = spn.execute_switch_port_action(dd, {}, topo, {"switchId": "sw-dumb", "port": "2", "action": "poe_bounce"})
            self.assertFalse(r_poe["ok"])
            self.assertIn("Settings", r_poe["error"])


class TestSwitchCapabilitiesLive(live_server.LiveServerCase):
    def test_capabilities_endpoint_returns_managed_map(self) -> None:
        st, data = self.call("GET", "/api/v52/switch/capabilities")
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertIsInstance(data["managed"], dict)


if __name__ == "__main__":
    unittest.main()
