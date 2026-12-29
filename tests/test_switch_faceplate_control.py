"""Synthetic bidirectional tests for live switch port control (Aruba, RouterOS, UniFi) and capabilities."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_server
import z9_switch_control as sc
import z9_switch_port_notes as spn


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

    def test_routeros_and_unifi_port_control(self) -> None:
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

            # RouterOS VLAN: the bridge port is looked up first, and changed by its number
            op_vlan = _MockOpener(body=b'[{".id":"*7","interface":"ether4","pvid":"1"}]')
            r_v = spn.execute_switch_port_action(dd, saved_ros, topo_ros, {"switchId": "sw-ros", "port": "4", "action": "set_vlan", "vlan": "30"}, opener=op_vlan, bounce_sec=0)
            self.assertTrue(r_v["ok"], r_v)
            self.assertIn(("PATCH", "/rest/interface/bridge/port/*7"), [(m, u.split(":443")[-1]) for m, u, _ in op_vlan.calls])
            r_none = spn.execute_switch_port_action(dd, saved_ros, topo_ros, {"switchId": "sw-ros", "port": "4", "action": "set_vlan", "vlan": "31"}, opener=_MockOpener(body=b"[]"), bounce_sec=0)
            self.assertFalse(r_none["ok"])
            self.assertEqual(topo_ros["nodes"][0]["portVlans"]["4"]["vlan"], "30", "a refused change is not noted as done")

            # SwOS: all writable fields of the page are sent back together, and only one port differs
            topo_swos = self._topo_with_switch("sw-swos", "192.168.50.12")
            saved_swos = {"swos": {"switches": [{"host": "192.168.50.12", "port": 80, "user": "admin", "password": "pw"}]}}
            pages = {
                "/link.b": b"{en:0x0f,blkp:0x00,an:0x0f,dpxc:0x0f,fctc:0x0f,fctr:0x00,lnk:0x03,spdc:[0x00,0x00,0x00,0x00],nm:['5031','5032','','5034']}",
                "/fwd.b": b"{fp1:0x0e,vlan:[0x01,0x01,0x00,0x01],vlni:[0x00,0x00,0x00,0x00],dvid:[0x0001,0x000a,0x0001,0x0001],fvid:0x00}",
                "/vlan.b": b"[{nm:'',vid:0x0014,mbr:0x0c},{nm:'',vid:0x001e,mbr:0x01}]",
            }
            posts: list[tuple[str, bytes]] = []
            def swos_opener(req, timeout: float = 8.0):
                path = req.full_url.split(":80")[-1]
                if req.get_method() == "POST":
                    posts.append((path, req.data))
                    pages[path] = req.data
                return 200, pages[path], {}
            def swos(port, action, **more):
                return spn.execute_switch_port_action(dd, saved_swos, topo_swos, {"switchId": "sw-swos", "port": port, "action": action, **more}, opener=swos_opener, bounce_sec=0)
            res = swos("4", "set_label", label="AP-1")
            self.assertTrue(res["ok"] and res["appliedOnSwitch"], res)
            self.assertEqual(posts, [("/link.b", b"{en:0x0f,nm:['5031','5032','','41502d31'],an:0x0f,spdc:[0x00,0x00,0x00,0x00],dpxc:0x0f,fctc:0x0f,fctr:0x00}")])
            posts.clear()
            res = swos("4", "set_vlan", vlan="20")
            self.assertTrue(res["ok"] and res["appliedOnSwitch"], res)
            self.assertEqual(posts, [("/fwd.b", b"{vlan:[0x01,0x01,0x00,0x01],vlni:[0x00,0x00,0x00,0x00],dvid:[0x01,0x0a,0x01,0x14],fvid:0x00}")])
            posts.clear()
            for port, action, more in (("4", "set_vlan", {"vlan": "30"}), ("4", "set_vlan", {"vlan": "99"}), ("3", "set_vlan", {"vlan": "20"}),
                                       ("9", "set_label", {"label": "x"}), ("4", "set_poe", {"poeEnabled": True}), ("4", "poe_bounce", {})):
                self.assertFalse(swos(port, action, **more)["ok"], (port, action, more))
            pages["/link.b"] = b"{i01:0x0f,i0a:['5031','5032','5033','5034']}"  # SwOS Lite
            self.assertFalse(swos("4", "set_label", label="x")["ok"])
            self.assertEqual(posts, [], "nothing is sent when the change is not possible")

            # UniFi: power-cycle via cmd/devmgr + safe read-modify-write of port_overrides (other ports preserved!)
            topo_uni = self._topo_with_switch("sw-uni", "192.168.50.13", vendor="Ubiquiti UniFi", mac="aa:bb:cc:dd:ee:ff")
            saved_uni = {"asus": {"routerType": "unifi", "host": "192.168.50.2", "port": 443, "password": "api-key-123"}}
            uni_calls: list[tuple[str, str, bytes]] = []
            def console(_name, req, *_a, **_k):
                self.assertEqual(req.get_header("X-api-key"), "api-key-123")
                uni_calls.append((req.get_method(), req.full_url, req.data or b""))
                if req.get_method() == "GET" and "/stat/device/" in req.full_url:
                    return {"data": [{"_id": "dev-abc", "port_overrides": [{"port_idx": 1, "name": "Uplink", "poe_mode": "auto"}]}]}
                if req.get_method() == "GET" and "/rest/networkconf" in req.full_url:
                    return {"data": [{"_id": "net-v20", "vlan": 20, "vlan_enabled": True}]}
                return {"meta": {"rc": "ok"}, "data": []}
            patched = mock.patch("z9_unifi.ask_device_json", console)
            patched.start()
            self.addCleanup(patched.stop)
            r3 = spn.execute_switch_port_action(dd, saved_uni, topo_uni, {"switchId": "sw-uni", "port": "4", "action": "poe_bounce"}, bounce_sec=0)
            self.assertTrue(r3["ok"] and r3["vendor"] == "unifi")
            self.assertTrue(any("/cmd/devmgr" in u and b'"power-cycle"' in b for _, u, b in uni_calls))
            uni_calls.clear()
            r4 = spn.execute_switch_port_action(dd, saved_uni, topo_uni, {"switchId": "sw-uni", "port": "4", "action": "set_vlan", "vlan": "20"}, bounce_sec=0)
            self.assertTrue(r4["ok"] and r4["appliedOnSwitch"])
            put_body = json.loads([b for m, u, b in uni_calls if m == "PUT" and "/rest/device/dev-abc" in u][0].decode())
            self.assertEqual(len(put_body["port_overrides"]), 2)
            self.assertEqual(put_body["port_overrides"][0], {"port_idx": 1, "name": "Uplink", "poe_mode": "auto"})
            self.assertEqual(put_body["port_overrides"][1], {"port_idx": 4, "native_networkconf_id": "net-v20"})
            # Missing VLAN in UniFi is refused cleanly without PUTting
            uni_calls.clear()
            r5 = spn.execute_switch_port_action(dd, saved_uni, topo_uni, {"switchId": "sw-uni", "port": "4", "action": "set_vlan", "vlan": "999"}, bounce_sec=0)
            self.assertFalse(r5["ok"])
            self.assertFalse(any(m == "PUT" for m, _, _ in uni_calls))

    def test_a_switch_is_not_found_by_its_name(self) -> None:
        node = {"id": "x", "label": "Core-SW-01", "ips": ["192.0.2.50"]}
        saved = {"aruba": {"switches": [{"host": "192.0.2.10", "name": "Core-SW-01", "user": "u", "password": "p"}]}}
        self.assertIsNone(sc.find_managed_switch_credentials(saved, node))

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
