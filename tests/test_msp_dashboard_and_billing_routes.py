"""MSP dashboard, start page and billing (/api/v61/msp-*, /home-view) with two made-up customers."""
from __future__ import annotations

import csv
import io
import time
import unittest

from msp_fleet_case import FleetCase

D, B, H = "/api/v61/msp-dashboard", "/api/v61/msp-billing", "/api/v61/home-view"


class DashboardTests(FleetCase):
    def test_the_numbers(self) -> None:
        r = self.call("GET", D)[1]
        f = r["fleet"]
        self.assertEqual((f["total_agents"], f["online_agents"], f["offline_agents"], f["stale_agents_7d"], f["mdm_devices"]), (3, 2, 1, 1, 1))
        self.assertEqual((r["patching"]["agents_needing_updates"], r["patching"]["patch_compliance_pct"]), (1, 66.7))
        # a-lap never said whether it has antivirus or encryption: it is left out, not counted as bad.
        self.assertEqual((r["security"]["av_protected_pct"], r["security"]["encryption_compliant_pct"]), (50.0, 50.0))
        self.assertEqual((r["operations"]["open_tickets"], r["operations"]["expiring_warranties_90d"]), (2, 1))

    def test_the_customer_cards(self) -> None:
        cards = {c["customer_id"]: c for c in self.call("GET", D)[1]["customers"]}
        self.assertEqual(set(cards), {"syn-a", "syn-b"})
        a = cards["syn-a"]
        self.assertEqual((a["name"], a["agents"], a["online"], a["open_tickets"], a["needing_updates"]), ("Synthetic Alpha", 2, 1, 1, 1))

    def test_nothing_enrolled_is_not_100_percent(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"] = {}
            self.rmm._save_state(self.d, st)
        r = self.call("GET", D)[1]
        self.assertEqual((r["patching"]["patch_compliance_pct"], r["security"]["av_protected_pct"]), (None, None))

    def test_open_critical_incidents_are_counted(self) -> None:
        self.call("POST", "/api/v28/incidents", {"title": "Synthetic outage", "severity": "critical"})
        self.call("POST", "/api/v28/incidents", {"title": "Old outage", "severity": "critical", "status": "resolved"})
        self.assertEqual(self.call("GET", D)[1]["security"]["active_critical_alerts"], 1)

    def test_a_role_sees_only_its_customers(self) -> None:
        r = self.as_tech(D)
        self.assertEqual(([c["customer_id"] for c in r["customers"]], r["fleet"]["total_agents"], r["operations"]["open_tickets"]), (["syn-a"], 2, 1))
        self.assertEqual({c["customer_id"] for c in self.as_tech(B + "/summary")["customers"]}, {"syn-a"})
        self.assertNotIn(b"Beta", self.raw("GET", B + "/export.csv", headers={"X-LanMap-Rmm-Group": "ugrp_syn_fleet_a"})[1])

    def test_the_start_page(self) -> None:
        self.assertEqual(self.call("POST", H, {"default_home_view": "msp"})[1]["default_home_view"], "msp")
        self.assertEqual(self.call("GET", H)[1]["default_home_view"], "msp")
        self.assertEqual(self.call("POST", H, {"default_home_view": "elsewhere"})[1]["default_home_view"], "map")


class BillingTests(FleetCase):
    def test_what_is_counted(self) -> None:
        self.assertEqual(self.call("POST", B + "/rates", {"currency": "eur", "server": 30, "workstation": 10, "network_gear": 5, "mdm_device": 1})[0], 200)
        r = self.call("GET", B + "/summary")[1]
        rows = {c["customer_id"]: c for c in r["customers"]}
        # A Linux workstation is a workstation; a revoked endpoint is not billed.
        self.assertEqual((rows["syn-a"]["servers"], rows["syn-a"]["workstations"], rows["syn-a"]["monthly_total"]), (1, 1, 40.0))
        self.assertEqual((rows["syn-b"]["workstations"], rows["default"]["network_gear"], rows["default"]["mdm_devices"]), (1, 1, 1))
        self.assertEqual((r["grand_total"], r["currency"]), (56.0, "EUR"))

    def test_the_rates_stay_numbers(self) -> None:
        st, res = self.raw("POST", B + "/rates", b'{"server": NaN, "workstation": -5, "mdm_device": "x"}')[:2]
        self.assertNotIn(b"NaN", res)
        self.assertEqual(self.call("GET", B + "/rates")[1]["rates"]["workstation"], 0.0)
        self.assertNotIn(b"NaN", self.raw("GET", B + "/summary")[1])

    def test_the_csv(self) -> None:
        self.rmm.save_customer(self.d, {"id": "syn-a", "name": "=cmd()"})
        st, raw, hdr = self.raw("GET", B + "/export.csv?month=" + time.strftime("%Y-%m"))
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual((st, len(rows[0]), rows[1][0]), (200, 9, time.strftime("%Y-%m")))
        self.assertIn("'=cmd()", [r[2] for r in rows])
        self.assertNotIn("lannoc", hdr["Content-Disposition"])

    def test_another_month_is_refused(self) -> None:
        """Only today's seats are known: a bill for January with them would be made up."""
        for path in ("/export.csv", "/summary"):
            st, raw, _ = self.raw("GET", B + path + "?month=2020-01")
            self.assertEqual((st, b"v61BillPast" in raw), (400, True), path)

    def test_network_gear_as_the_map_stores_it(self) -> None:
        self.save_map({"nodes": [{"id": f"n{i}", "category": c, "label": c} for i, c in enumerate(
            ("router", "ap", "switch", "unmanaged_switch", "modem", "wan", "pc", "patch_panel", "iot"))], "links": []})
        rows = {c["customer_id"]: c for c in self.call("GET", B + "/summary")[1]["customers"]}
        self.assertEqual(rows["default"]["network_gear"], 4)

    def test_the_month_cannot_add_a_header(self) -> None:
        for path in ("/export.csv", "/summary"):
            st, _, hdr = self.raw("GET", B + path + "?month=x%0d%0aX-Injected:%201")
            self.assertEqual((st, hdr["X-Injected"]), (400, None), path)


if __name__ == "__main__":
    unittest.main()
