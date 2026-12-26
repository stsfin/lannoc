"""Synthetic tests for Dell iDRAC Redfish & UPS/NUT watts on the map and anti-double-counting in power cost."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ilo_client as ic
import lannoc_smart_plug_meters as spm
import lannoc_spot_price as sp
import lannoc_ups as ups
import lannoc_warroom as wr


class TestPowerCostMeters(unittest.TestCase):
    def test_dell_idrac_redfish_paths_and_power_watts(self) -> None:
        responses = {
            "/redfish/v1/": {"RedfishVersion": "1.15.0"},
            "/redfish/v1/Systems/": {"Members": [{"@odata.id": "/redfish/v1/Systems/System.Embedded.1"}]},
            "/redfish/v1/Managers/": {"Members": [{"@odata.id": "/redfish/v1/Managers/iDRAC.Embedded.1"}]},
            "/redfish/v1/Chassis/": {"Members": [{"@odata.id": "/redfish/v1/Chassis/System.Embedded.1"}]},
            "/redfish/v1/Systems/System.Embedded.1": {
                "Manufacturer": "Dell Inc.",
                "Model": "PowerEdge R740",
                "SerialNumber": "DL-SYN-01",
                "HostName": "pve-dell-1",
                "PowerState": "On",
                "Status": {"Health": "OK"},
                "ProcessorSummary": {"Count": 2, "Model": "Xeon Gold"},
                "MemorySummary": {"TotalSystemMemoryGiB": 128},
            },
            "/redfish/v1/Managers/iDRAC.Embedded.1": {"FirmwareVersion": "6.10.30.00"},
            "/redfish/v1/Chassis/System.Embedded.1/Thermal/": {"Temperatures": [{"Name": "System Board Inlet Temp", "ReadingCelsius": 23}]},
            "/redfish/v1/Chassis/System.Embedded.1/Power/": {"PowerControl": [{"PowerConsumedWatts": 145}]},
        }
        client = ic.IloClient(ic.IloConfig(enabled=True, host="192.0.2.80", user="root", password="calvin"))
        with mock.patch.object(client, "_get_json", side_effect=lambda base, path, *a: responses[path]):
            snap = client.fetch_snapshot()
        self.assertTrue(snap["ok"])
        self.assertEqual(snap["bmcKind"], "idrac")
        self.assertEqual(snap["powerWatts"], 145)

        topo = {"nodes": [{"id": "dell-1", "label": "pve-dell-1", "category": "server", "ips": ["192.0.2.80"]}], "links": []}
        res = ic.apply_ilo_snapshot(topo, snap, "2026-12-26T15:30:00Z", host="192.0.2.80")
        self.assertEqual(res["matched"], 1)
        self.assertEqual(topo["nodes"][0]["ilo"]["bmcKind"], "idrac")
        self.assertEqual(topo["nodes"][0]["ilo"]["powerWatts"], 145)

    def test_ups_watts_on_map_and_no_double_counting(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            wr.set_smart_plug_link(d, "192.0.2.90", "nas-1")
            spm.record_plug_reading(d, "192.0.2.90", 60.0, label="NAS Plug", node_id="nas-1")
            ups.save_ups_power_mappings(d, "ups-1", ["dell-1", "nas-1"])

            topo = {
                "nodes": [
                    {"id": "dell-1", "label": "PowerEdge R740", "category": "server", "ilo": {"bmcKind": "idrac", "manufacturer": "Dell Inc.", "powerWatts": 140}},
                    {"id": "nas-1", "label": "TrueNAS", "category": "nas"},
                    {"id": "ups-1", "label": "Rack UPS", "category": "ups", "ips": ["192.0.2.99"]},
                ],
                "links": [],
            }
            applied = ups.apply_ups_snapshot(topo, {"ok": True, "protocol": "nut", "host": "192.0.2.99", "model": "Smart-UPS 1500", "status": "OL", "chargePct": 100, "loadPct": 30, "realPowerW": 300.0}, "2026-12-26T15:35:00Z")
            self.assertEqual(applied["matched"], 1)
            self.assertEqual(topo["nodes"][2]["ups"]["powerWatts"], 300.0)

            costs = sp.compute_rack_and_server_costs({}, topo, 0.20, data_dir=d)
            # 140 W (idrac) + 60 W (smart_plug) + 100 W (remaining UPS load) == 300 W total (no double-counting!)
            self.assertEqual(costs["totalWatts"], 300.0)
            by_id = {s["nodeId"]: s for s in costs["servers"]}
            self.assertEqual(by_id["dell-1"]["source"], "idrac")
            self.assertEqual(by_id["nas-1"]["source"], "smart_plug")
            self.assertEqual(by_id["ups-1"]["source"], "ups")
            self.assertEqual(by_id["ups-1"]["watts"], 100.0)

            # When protected devices already meet/exceed UPS load, UPS adds 0 W
            topo["nodes"][2]["ups"]["powerWatts"] = 180.0
            costs2 = sp.compute_rack_and_server_costs({}, topo, 0.20, data_dir=d)
            self.assertEqual(costs2["totalWatts"], 200.0)
            self.assertNotIn("ups-1", {s["nodeId"] for s in costs2["servers"]})


if __name__ == "__main__":
    unittest.main()
