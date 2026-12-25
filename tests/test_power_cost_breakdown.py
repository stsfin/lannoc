"""Tests for per-server and per-rack €/month power cost calculation combining iLO and rack watts with spot price."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "iot", "automation"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_spot_price as sp  # noqa: E402


class TestPowerCostPerServerAndRack(unittest.TestCase):
    def test_combines_ilo_and_rack_watts_with_spot_price_without_double_counting(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            # Rack 1 contains srv-1 (rated 100W in rack, but live iLO reads 150W -> live iLO wins!) and sw-1 (40W rack)
            (dd / "rack_cabinets.json").write_text(json.dumps({
                "cabinets": [
                    {
                        "id": "cab-1",
                        "name": "Main 42U",
                        "slots": [
                            {"nodeId": "srv-1", "label": "Proxmox Host", "watts": 100},
                            {"nodeId": "sw-1", "label": "Core Switch", "watts": 40},
                        ],
                    }
                ]
            }), encoding="utf-8")
            topo = {
                "nodes": [
                    {"id": "srv-1", "label": "Proxmox Host", "ilo": {"powerWatts": 150}},
                    {"id": "ups-1", "label": "Rack UPS", "ups": {"realPowerW": 190}},
                    {"id": "srv-2", "label": "Loose server", "ilo": {"powerWatts": 60}},
                    {"id": "idle-1", "label": "Unmeasured PC"},
                ]
            }
            saved = {"v49SpotPrice": {"region": "FI", "marginCents": 0.0, "transferCents": 0.0}}
            fake_hours = [{"hour": h, "centsKwh": 10.0} for h in range(24)]  # 0.10 EUR/kWh

            with mock.patch.object(sp, "_fetch_spot_hinta_hours", return_value=fake_hours):
                res = sp.get_spot_price_summary(saved, topo, dd)

            # 150 (iLO, not the typed 100) + 40 (typed) + 60 (iLO, in no rack). The UPS feeds these: its load is not added to them.
            self.assertEqual(res["totalWatts"], 250.0)
            self.assertEqual(len(res["racks"]), 1)
            self.assertEqual(res["racks"][0]["name"], "Main 42U")
            self.assertEqual(res["racks"][0]["watts"], 190.0)
            self.assertAlmostEqual(res["racks"][0]["eurMonth"], round(190.0 / 1000.0 * 24.0 * 30.4 * 0.10, 2), places=2)

            by_label = {s["label"]: s for s in res["servers"]}
            self.assertEqual(by_label["Proxmox Host"]["watts"], 150.0)
            self.assertEqual(by_label["Proxmox Host"]["source"], "ilo")
            self.assertEqual((by_label["Loose server"]["source"], by_label["Core Switch"]["source"]), ("ilo", "rack"))
            self.assertNotIn("Rack UPS", by_label)
            self.assertNotIn("Unmeasured PC", by_label)

    def test_idrac_smart_plug_and_standalone_ups_watts(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            fake_hours = [{"hour": h, "centsKwh": 10.0} for h in range(24)]
            saved = {"v49SpotPrice": {"region": "FI", "marginCents": 0.0, "transferCents": 0.0}}

            # Dell iDRAC + smart plug + separate UPS with non-overlapping protected nodes
            topo = {
                "nodes": [
                    {"id": "dell-1", "label": "PowerEdge R740", "idrac": {"powerWatts": 180}},
                    {"id": "nas-1", "label": "Synology NAS", "smartPlugWatts": 45},
                    {"id": "ups-a", "label": "UPS-A", "ups": {"realPowerW": 210}, "protectedNodeIds": ["dell-1"]},
                    {"id": "ups-b", "label": "UPS-B", "ups": {"realPowerW": 95}, "protectedNodeIds": ["unmeasured-sw"]},
                ]
            }
            with mock.patch.object(sp, "_fetch_spot_hinta_hours", return_value=fake_hours):
                res = sp.get_spot_price_summary(saved, topo, dd)

            # 180 (iDRAC) + 45 (smart plug) + 95 (UPS-B, since unmeasured-sw is not counted) = 320W; UPS-A skipped!
            self.assertEqual(res["totalWatts"], 320.0)
            by_label = {s["label"]: s for s in res["servers"]}
            self.assertEqual(by_label["PowerEdge R740"]["source"], "idrac")
            self.assertEqual(by_label["Synology NAS"]["source"], "smart_plug")
            self.assertEqual(by_label["UPS-B"]["source"], "ups")
            self.assertNotIn("UPS-A", by_label)

            # Standalone UPS only (no individually measured devices) -> counted
            topo_ups_only = {"nodes": [{"id": "ups-only", "label": "Main UPS", "ups": {"realPowerW": 140}}]}
            with mock.patch.object(sp, "_fetch_spot_hinta_hours", return_value=fake_hours):
                res2 = sp.get_spot_price_summary(saved, topo_ups_only, dd)
            self.assertEqual(res2["totalWatts"], 140.0)
            self.assertEqual(res2["servers"][0]["source"], "ups")


if __name__ == "__main__":
    unittest.main()
