"""Audit bundles of a site without internet (/api/v61/airgap): export here, import there. All data is made up."""
from __future__ import annotations

import json
import shutil
import unittest

from msp_fleet_case import FleetCase

A = "/api/v61/airgap"


class AirgapBundleTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        shutil.rmtree(self.d / "airgap_sites", ignore_errors=True)

    def test_out_and_in_again(self) -> None:
        st, b = self.call("GET", A + "/export-audit?site_tag=Syn%20Plant")
        self.assertEqual((st, b["payload"]["app_version"], len(b["payload"]["topology_nodes"])), (200, self.sm.APP_VERSION, 2))
        self.assertEqual({t["status"] for t in b["payload"]["open_tickets"]}, {"open"})
        for _ in range(2):
            st, res = self.call("POST", A + "/import-audit", b)
            self.assertEqual((st, res["site"]["ticket_count"], res["site"]["node_count"]), (200, 2, 2))
        self.assertEqual([s["site_tag"] for s in self.call("GET", A + "/sites")[1]["sites"]], ["Syn Plant"])

    def test_a_bundle_saved_by_the_browser(self) -> None:
        def as_js(x: object) -> object:  # JavaScript has one kind of number: 100.0 is written as 100
            if isinstance(x, dict):
                return {k: as_js(v) for k, v in x.items()}
            if isinstance(x, list):
                return [as_js(v) for v in x]
            return int(x) if isinstance(x, float) and x.is_integer() else x
        b = self.call("GET", A + "/export-audit")[1]
        self.assertIn(50.0, b["payload"]["security_summary"].values())
        self.assertEqual(self.call("POST", A + "/import-audit", as_js(b))[0], 200)

    def test_a_damaged_bundle_is_refused(self) -> None:
        b = self.call("GET", A + "/export-audit")[1]
        b["payload"]["site_tag"] = "Other"
        for bad in (b, {"format": "x"}, {"format": b["format"], "sha256": "0" * 64}):
            st, res = self.call("POST", A + "/import-audit", bad)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        self.assertEqual(self.call("GET", A + "/sites")[1]["count"], 0)

    def test_two_sites_with_similar_names_both_stay(self) -> None:
        for tag in ("Plant%20A", "Plant_A"):
            self.call("POST", A + "/import-audit", self.call("GET", A + "/export-audit?site_tag=" + tag)[1])
        self.assertEqual(self.call("GET", A + "/sites")[1]["count"], 2)

    def test_the_export_needs_a_role_for_every_customer(self) -> None:
        # It holds the audit log, the map and the tickets of all customers.
        st, raw, _ = self.raw("GET", A + "/export-audit", headers={"X-LanMap-Rmm-Group": "ugrp_syn_fleet_a"})
        self.assertEqual((st, b"syn-b" in raw), (403, False), json.loads(raw).get("error"))


if __name__ == "__main__":
    unittest.main()
