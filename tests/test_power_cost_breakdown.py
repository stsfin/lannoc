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

    def test_smart_plug_idrac_and_ups_remainder_without_double_counting(self):
        import lannoc_smart_plug_meters as spm
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            spm.record_plug_reading(dd, "192.168.50.42", 45.0, kwh_total=12.0, label="NAS Plug", source="kasa", node_id="nas-1")
            topo = {
                "nodes": [
                    {"id": "nas-1", "label": "TrueNAS"},
                    {"id": "dell-1", "label": "PowerEdge R740", "idrac": {"powerWatts": 120.0}, "upsNodeId": "ups-a"},
                    {"id": "ups-a", "label": "Rack UPS A", "ups": {"realPowerW": 200.0}},
                ],
                "links": [],
            }
            saved = {"v53PlugLinks": {"192.168.50.42": "nas-1"}, "v41PowerRateEur": 0.20}
            fake_hours = [{"hour": h, "centsKwh": 20.0} for h in range(24)]
            with mock.patch.object(sp, "_fetch_spot_hinta_hours", return_value=fake_hours):
                res = sp.get_spot_price_summary(saved, topo, dd)
            by_label = {s["label"]: s for s in res["servers"]}
            # Smart plug (45W) + Dell iDRAC (120W) + UPS A unmetered remainder (200 - 120 = 80W) = 245W total
            self.assertEqual(by_label["TrueNAS"]["source"], "smart_plug")
            self.assertEqual(by_label["TrueNAS"]["watts"], 45.0)
            self.assertEqual(by_label["PowerEdge R740"]["source"], "idrac")
            self.assertEqual(by_label["PowerEdge R740"]["watts"], 120.0)
            self.assertEqual(by_label["Rack UPS A"]["source"], "ups")
            self.assertEqual(by_label["Rack UPS A"]["watts"], 80.0)
            self.assertEqual(res["totalWatts"], 245.0)


if __name__ == "__main__":
    unittest.main()
