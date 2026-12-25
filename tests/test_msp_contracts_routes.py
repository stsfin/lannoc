"""Contracts and the wider MSP summary (/api/v63/msp/*)."""
from __future__ import annotations

import datetime
import json
import unittest

from live_server import LiveServerCase

TECH_A = "ugrp_syn_contract_a"


def day(n: int) -> str:
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=n)).date().isoformat()


class MspContractTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_enterprise_store as desk
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "msp_contracts.json").unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["customers"] = [{"id": c, "name": c.upper()} for c in ("syn-a", "syn-b")]
            st["agents"] = {a: {"agent_id": a, "hostname": a, "customer_id": c, "telemetry": tel, **more} for a, c, tel, more in (
                ("ok-a", "syn-a", {"pending_updates": 0}, {}), ("late-a", "syn-a", {"pending_updates": 3}, {}), ("new-a", "syn-a", {}, {}),
                ("ok-b", "syn-b", {"pending_updates": 0}, {}), ("ok-b2", "syn-b", {"pending_updates": 0}, {}), ("gone-b", "syn-b", {"pending_updates": 9}, {"revoked": True}))}
            rmm._save_state(self.d, st)
        with desk._STATE_LOCK:
            st = desk._load_state(self.d)
            st["tickets"] = [{"id": i, "title": i, "customer_id": c, "status": s} for i, c, s in (("t-a", "syn-a", "open"), ("t-b", "syn-b", "open"), ("t-done", "syn-a", "resolved"))]
            desk._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})

    def go(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins") -> tuple[int, dict]:
        st, raw, _ = self.raw(method, "/api/v63/msp/" + path, body, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def contract(self, cid: str, renewal: str = "", group: str = "ugrp_admins") -> tuple[int, dict]:
        return self.go("POST", "contract", {"customer_id": cid, "renewal_date": renewal}, group)

    def test_patch_level_counts_only_what_is_known(self) -> None:
        res = self.go("GET", "expanded")[1]
        self.assertEqual((res["current_compliance_pct"], res["endpoints_known"], res["endpoints_total"]), (75.0, 4, 5))

    def test_no_history_is_made_up(self) -> None:
        self.assertNotIn("compliance_sparkline", self.go("GET", "expanded")[1])

    def test_open_tickets_come_from_the_ticket_desk(self) -> None:
        self.assertEqual(sorted(t["id"] for t in self.go("GET", "expanded")[1]["open_tickets_queue"]), ["t-a", "t-b"])

    def test_renewals_that_are_near_and_those_that_passed(self) -> None:
        self.contract("syn-a", day(20))
        self.contract("syn-b", day(-5))
        res = self.go("GET", "expanded")[1]
        self.assertEqual([r["customer_id"] for r in res["renewals_soon"]], ["syn-a"])
        self.assertEqual([(r["customer_id"], r["days_left"]) for r in res["renewals_overdue"]], [("syn-b", -5)])
        self.contract("syn-a", day(0))
        self.assertEqual(self.go("GET", "expanded")[1]["renewals_soon"][0]["days_left"], 0)

    def test_a_role_sees_and_changes_only_its_customers(self) -> None:
        self.contract("syn-a", day(20))
        self.contract("syn-b", day(20))
        res = self.go("GET", "expanded", group=TECH_A)[1]
        self.assertEqual((list(res["contracts"]), [t["id"] for t in res["open_tickets_queue"]], res["current_compliance_pct"]), (["syn-a"], ["t-a"], 50.0))
        self.assertEqual([r["customer_id"] for r in res["renewals_soon"]], ["syn-a"])
        self.assertEqual(self.contract("syn-b", group=TECH_A)[0], 403)
        self.assertEqual(self.contract("syn-a", group=TECH_A)[0], 200)

    def test_bad_values_are_refused(self) -> None:
        for body in ({"customer_id": ""}, {"customer_id": "nobody"}, {"customer_id": "syn-a", "renewal_date": "soon"},
                     {"customer_id": "syn-a", "sla_target_pct": "nan"}, {"customer_id": "syn-a", "sla_target_pct": 120}):
            st, res = self.go("POST", "contract", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)

    def test_the_contract_of_a_removed_customer_is_gone(self) -> None:
        self.contract("syn-b", day(-5))
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["customers"] = [c for c in st["customers"] if c["id"] != "syn-b"]
            self.rmm._save_state(self.d, st)
        res = self.go("GET", "expanded")[1]
        self.assertEqual((res["contracts"], res["renewals_overdue"]), ({}, []))

if __name__ == "__main__":
    unittest.main()
