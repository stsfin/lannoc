"""Synthetic tests for reading connected clients from Sagemcom, OpenWrt, and pfSense into the map."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from unittest import mock

import lannoc_network_devices as nd
import router_fw_client as rfw


class TestGatewayClients(unittest.TestCase):
    def test_openwrt_ubus_reads_dhcp_leases_as_clients(self) -> None:
        def fake_http(url, method="GET", headers=None, body=None, verify_ssl=False, timeout=8.0):
            import json
            req = json.loads(body.decode("utf-8"))
            obj, meth = req["params"][1], req["params"][2]
            if obj == "session":
                return {"result": [0, {"ubus_rpc_session": "sid-1"}]}
            if obj == "system" and meth == "board":
                return {"result": [0, {"hostname": "owrt-gw", "model": "GL-MT6000", "release": {"version": "23.05"}}]}
            if obj == "system" and meth == "info":
                return {"result": [0, {"uptime": 1200, "load": [6553, 0, 0], "memory": {"total": 100, "available": 60}}]}
            if obj == "network.interface":
                return {"result": [0, {"interface": []}]}
            if obj == "luci-rpc" and meth == "getDHCPLeases":
                return {"result": [0, {"dhcp_leases": [{"macaddr": "aa:bb:cc:dd:ee:01", "ipaddr": "192.168.50.41", "hostname": "Laptop-1"}]}]}
            return {"result": [0, {}]}

        with mock.patch.object(rfw, "_http_req", side_effect=fake_http):
            res = rfw._poll_openwrt("https://192.168.50.1", "root", "pw", False)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["clients"]), 1)
        self.assertEqual(res["clients"][0]["mac"], "AA:BB:CC:DD:EE:01")
        self.assertEqual(res["clients"][0]["ip"], "192.168.50.41")
        self.assertFalse(res["clients"][0]["online"], "a lease does not say that the device is there")

    def test_pfsense_rest_reads_dhcp_leases_as_clients(self) -> None:
        def fake_http(url, method="GET", headers=None, body=None, verify_ssl=False, timeout=8.0):
            if "/status/system" in url:
                return {"data": {"hostname": "pfs-gw", "version": "2.7.2"}}
            if "/status/interfaces" in url:
                return {"data": []}
            if "/dhcp_server/leases" in url:
                return {"data": [{"mac": "aa:bb:cc:dd:ee:02", "ip": "192.168.50.42", "hostname": "NAS-1", "online_status": "active/online"},
                                 {"mac": "aa:bb:cc:dd:ee:09", "ip": "192.168.50.49", "state": "active", "online_status": "idle/offline"}]}
            raise RuntimeError("not found")

        with mock.patch.object(rfw, "_http_req", side_effect=fake_http):
            res = rfw._poll_pfsense("https://192.168.50.1", "", "api-key", False)
        self.assertTrue(res["ok"])
        self.assertEqual([(c["mac"], c["online"]) for c in res["clients"]], [("AA:BB:CC:DD:EE:02", True), ("AA:BB:CC:DD:EE:09", False)])

    def test_network_devices_merge_passes_sagemcom_and_openwrt_clients_to_map(self) -> None:
        applied: list[dict] = []
        rt = {"apply": lambda topo, snap, now, seen_ids=None, main=False: (applied.append(snap) or {"matchedClients": len(snap.get("clients") or {}), "newMacs": []})}
        topo = {"nodes": [{"id": "m1", "label": "Sagemcom", "category": "modem", "ips": ["192.168.50.1"]}], "links": []}
        res_sag = {"ok": True, "host": "192.168.50.1", "model": "F-3896", "clients": [{"mac": "AA:BB:CC:DD:EE:03", "ip": "192.168.50.55", "name": "TV", "online": True}]}
        out_sag = nd._merge({"type": "sagemcom", "host": "192.168.50.1"}, res_sag, topo, "2026-12-26T15:00:00Z", rt)
        self.assertEqual(out_sag["matchedClients"], 1)
        self.assertEqual(len(applied), 1)

        res_ow = {"ok": True, "clients": [{"mac": "AA:BB:CC:DD:EE:04", "ip": "192.168.50.56", "name": "Phone", "online": True}]}
        out_ow = nd._merge({"type": "openwrt", "host": "192.168.50.2"}, res_ow, topo, "2026-12-26T15:00:00Z", rt)
        self.assertEqual(out_ow["matched"], 1)


if __name__ == "__main__":
    unittest.main()
