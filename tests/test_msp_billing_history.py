"""Tests for monthly MSP billing snapshots and viewing/exporting past months."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "rmm", "map", "automation", "security", "integrations", "iot"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_msp_billing as billing  # noqa: E402
import lannoc_rmm_agent as rmm  # noqa: E402


class TestMspBillingHistory(unittest.TestCase):
    def test_snapshot_past_month_survives_later_changes_and_respects_scope(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            c1 = rmm.save_customer(dd, {"name": "Alpha Co"})["customer"]["id"]
            c2 = rmm.save_customer(dd, {"name": "Beta Co"})["customer"]["id"]

            topo_jan = {
                "nodes": [
                    {"id": "r1", "category": "router", "customerId": c1},
                    {"id": "sw1", "category": "switch", "customerId": c1},
                    {"id": "r2", "category": "router", "customerId": c2},
                ]
            }
            # Capture a past month snapshot (2026-01)
            snap = billing.snapshot_billing_month(dd, topo_jan, month="2026-01")
            self.assertEqual(snap["total_seats"], 3)

            # Live topology changes later (all gear removed)
            live = billing.get_msp_billing_summary(dd, {"nodes": []})
            self.assertEqual(live["total_seats"], 0)
            self.assertFalse(live["is_snapshot"])
            self.assertIn("2026-01", live["available_months"])

            # Past month still reflects 2026-01 seats
            past = billing.get_msp_billing_summary(dd, {"nodes": []}, month="2026-01")
            self.assertTrue(past["is_snapshot"])
            self.assertEqual(past["total_seats"], 3)

            # Scope filtering applies to past month too
            past_c1 = billing.get_msp_billing_summary(dd, {"nodes": []}, month="2026-01", scope=[c1])
            self.assertEqual(past_c1["total_seats"], 2)
            self.assertEqual(len(past_c1["customers"]), 1)

            # CSV export for past month works
            csv_txt = billing.export_msp_billing_csv(dd, {"nodes": []}, month="2026-01", scope=[c1])
            self.assertIn("2026-01", csv_txt)
            self.assertIn("Alpha Co", csv_txt)
            self.assertNotIn("Beta Co", csv_txt)

            # Unsaved past month raises KeyError
            with self.assertRaises(KeyError):
                billing.get_msp_billing_summary(dd, {"nodes": []}, month="2020-05")

    def test_the_month_is_kept_without_anyone_opening_the_page(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(billing, "_kept_at", 0.0):
            dd, gear = pathlib.Path(td), {"nodes": [{"id": "r1", "category": "router"}]}
            billing.get_msp_billing_summary(dd, gear)
            self.assertFalse(billing.keep_billing_month(dd, gear), "no customers yet")
            self.assertEqual(list(dd.glob("msp_billing_history*")), [], "looking at the bill writes nothing")
            rmm.save_customer(dd, {"name": "Alpha Co"})
            self.assertTrue(billing.keep_billing_month(dd, gear))
            self.assertFalse(billing.keep_billing_month(dd, {"nodes": []}), "once an hour")
            with mock.patch.object(billing, "_kept_at", 1.0):
                self.assertTrue(billing.keep_billing_month(dd, {"nodes": gear["nodes"] * 2}))
            (kept,) = billing._load_snapshots(dd).values()
            self.assertEqual(kept["total_seats"], 2, "the last state of the month stays")


if __name__ == "__main__":
    unittest.main()
