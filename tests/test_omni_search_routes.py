"""Search All (/api/v61/omni-search): every group finds what its own page stores. All data is made up."""
from __future__ import annotations

import unittest

from msp_fleet_case import FleetCase

U = "/api/v61/omni-search?q="


class OmniSearchTests(FleetCase):
    def titles(self, q: str, group: str) -> list[str]:
        st, res = self.call("GET", U + q)
        self.assertEqual(st, 200, res)
        return [x["title"] for x in res["groups"].get(group, [])]

    def test_devices_and_endpoints(self) -> None:
        self.assertEqual(self.titles("192.0.2.2", "devices"), ["Synthetic switch"])
        g = self.call("GET", U + "a-srv")[1]["groups"]["rmm_agents"]
        self.assertEqual([(x["title"], x["status"], x["action"]) for x in g], [("A-SRV", "online", "open_rmm_agent")])
        self.assertEqual(self.titles("sn-a-srv", "rmm_agents"), ["A-SRV"], "by serial number")
        self.assertEqual(self.titles("b-old", "rmm_agents"), [], "a revoked endpoint is gone")

    def test_devices_by_their_kind(self) -> None:
        self.assertEqual(self.titles("switch+192.0.2.2", "devices"), ["Synthetic switch"])
        g = self.call("GET", U + "iot")[1]["groups"]["devices"]
        self.assertEqual([(x["title"], x["category"]) for x in g], [("Synthetic camera", "iot")])

    def test_tickets_runbooks_warranties_and_mdm(self) -> None:
        self.assertEqual(self.titles("jam+syn-b", "tickets"), ["Printer jam at syn-b"])
        self.assertEqual(sorted(self.titles("zebra", "wiki")), ["Restore syn-a", "Restore syn-b"], "by the text of the runbook")
        self.assertEqual(self.titles("SN-B-PC", "warranties"), ["B-PC"])
        self.assertEqual(self.titles("synmdm1", "mdm_devices"), ["SYN-TABLET"])

    def test_flows_incidents_changes_and_customers(self) -> None:
        self.set_settings(v41Flows=[{"id": "f1", "name": "Synthetic nightly flow", "enabled": False}])
        self.assertEqual(self.titles("nightly", "flows"), ["Synthetic nightly flow"])
        self.assertEqual(self.call("POST", "/api/v28/incidents", {"title": "Synthetic outage", "severity": "critical"})[0], 200)
        self.assertEqual(self.titles("outage", "alerts"), ["Synthetic outage"])
        self.assertEqual(self.titles("north", "customers"), ["Synthetic Alpha"], "by site")

    def test_a_role_finds_only_its_customers(self) -> None:
        g = self.as_tech(U + "syn")["groups"]
        self.assertEqual([x["title"] for x in g["customers"]], ["Synthetic Alpha"])
        self.assertTrue(g["tickets"] and all("syn-b" not in x["title"] for x in g["tickets"]))
        self.assertEqual([x["title"] for x in g["wiki"]], ["Restore syn-a"])
        self.assertEqual(self.as_tech(U + "b-pc")["total"], 0)

    def test_every_result_says_how_to_open_it(self) -> None:
        g = self.call("GET", U + "syn&limit=25")[1]["groups"]
        self.assertEqual({x["action"] for x in g["tickets"]}, {"open_customer"})
        self.assertEqual([(x["id"], x["action"]) for x in self.call("GET", U + "SN-B-PC")[1]["groups"]["warranties"]], [("b-pc", "open_rmm_agent")])
        self.assertEqual([x["action"] for x in self.call("GET", U + "dnsbl")[1]["groups"]["settings"]], ["open_audit_card"])

    def test_an_odd_limit(self) -> None:
        self.assertEqual(self.call("GET", U + "a&limit=abc")[0], 200)
        self.assertEqual(len(self.call("GET", U + "jam&limit=1")[1]["groups"]["tickets"]), 1)


if __name__ == "__main__":
    unittest.main()
