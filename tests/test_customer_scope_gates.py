"""A role limited to some customers stays inside them on every RMM route, and what changes settings names a gate."""
from __future__ import annotations

import unittest

from msp_fleet_case import FleetCase

RMM = "/api/v56/rmm-agent/"
ROLE = "ugrp_syn_full_a"
REFUSED = b"cannot manage this customer"


class CustomerScopeGateTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        perms = {p: True for p in set(self.sm.RMM_PERMISSION_POST_PATHS.values()) | {"rmm_view", "rmm_updates"} if p != "settings_access"}
        rmm.save_user_group(self.d, {"id": ROLE, "name": "Synthetic full A", "customer_ids": ["syn-a"], "permissions": perms})
        self.step = {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def ask(self, method: str, path: str, body: object = None, role: str = ROLE, **headers: str):
        return self.raw(method, path, body, headers={"X-LanMap-Rmm-Group": role, **self.step, **headers})

    def test_every_rmm_route_checks_the_endpoint_whatever_the_content_type(self) -> None:
        for r in self.sm.ROUTER.routes():
            if r.method == "POST" and r.path.startswith(RMM) and r.path not in self.sm.LOGIN_GATE_EXEMPT_POST_PATHS:
                for ctype in ("application/json", "text/plain", "application/octet-stream"):
                    st, raw, _ = self.ask("POST", r.path, {"agent_id": "b-pc"}, **{"Content-Type": ctype})
                    self.assertEqual((st, REFUSED in raw), (403, True), (r.path, ctype, raw[:120]))

    def test_a_second_id_in_the_address_is_checked_too(self) -> None:
        for q in ("agent_id=b-pc", "agent_id=a-srv&agentId=b-pc", "agent_id=a-srv&agent_id=b-pc"):
            self.assertEqual(self.ask("GET", RMM + "commands?" + q)[0], 403, q)

    def test_lists_and_exports_show_only_its_customers(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            for aid in ("a-srv", "b-pc"):
                st["agents"][aid].update(warranty={"warranty_end": "2020-01-01"}, linked_topology_node_id="node-" + aid)
            self.rmm._save_state(self.d, st)
        for aid in ("a-srv", "b-pc"):
            self.rmm._append_audit(self.d, {"event": "synthetic", "agent_id": aid})
        self.rmm._append_audit(self.d, {"event": "synthetic_settings", "customer_id": "syn-b"})
        for path in (RMM + "customers", RMM + "compliance.csv", RMM + "warranty-digest", RMM + "topology-links", RMM + "audit",
                     "/api/v57/tickets", "/api/v82/overview", "/api/v82/scorecard"):
            st, mine, _ = self.ask("GET", path)
            self.assertEqual(st, 200, (path, mine[:200]))
            for other in (b"b-pc", b"B-PC", b"syn-b", b"Synthetic Beta"):
                self.assertNotIn(other, mine, path)
            everything = self.raw("GET", path)[1]
            self.assertTrue(b"b-pc" in everything or b"B-PC" in everything or b"syn-b" in everything, path)
            self.assertTrue(b"a-srv" in mine or b"A-SRV" in mine or b"syn-a" in mine, path)
        self.assertEqual(self.ask("GET", "/api/v82/compliance-audit")[0], 403)

    def test_tickets_of_another_customer_cannot_be_changed(self) -> None:
        rows = {t["title"]: t for t in self.call("GET", "/api/v57/tickets")[1]["tickets"]}
        theirs, mine = rows["Printer jam at syn-b"]["id"], rows["Printer jam at syn-a"]["id"]
        T = "/api/v57/tickets/"
        for path, body in ((T + "update", {"id": theirs, "status": "closed"}), (T + "delete", {"id": theirs}), (T + "delete", {"id": "none"}),
                           (T + "update", {"id": mine, "customer_id": "syn-b"}), (T + "create", {"title": "x", "customer_id": "syn-b"}), (T + "create", {"title": "x"})):
            st, raw, _ = self.ask("POST", path, body)
            self.assertEqual((st, b"v63ErrScope" in raw), (403, True), (path, body, raw[:120]))
        self.assertEqual(self.ask("POST", T + "update", {"id": mine, "status": "closed"})[0], 200)
        self.assertEqual(self.ask("POST", T + "create", {"title": "x", "customer_id": "syn-a"})[0], 200)

    def test_software_from_the_comstore_needs_a_role_its_customers_and_a_confirmation(self) -> None:
        import lannoc_comstore_scale as cs
        url, item = "/api/v82/comstore/install", cs.COMSTORE_CATALOG[0]["id"]
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "View", "permissions": {"rmm_view": True}})
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]}, role="ugrp_syn_view")[0], 403)
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv", "b-pc"]})[0], 403)
        st, raw, _ = self.raw("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]})
        self.assertEqual((st, b"step_up_required" in raw), (403, True))
        self.assertEqual(cs.get_comstore_state(self.d)["deployments"], [])
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]})[0], 200)
        self.assertEqual(cs.get_comstore_state(self.d)["deployments"][0]["targets"], ["a-srv"])

    def test_the_enterprise_settings_are_for_administrators(self) -> None:
        reads_only_or_checks_itself = {"/api/v82/patch-policies/evaluate", "/api/v82/flow-blocks/test", "/api/v82/comstore/install"}
        for r in self.sm.ROUTER.routes():
            if r.method == "POST" and r.path.startswith("/api/v82/") and r.path not in reads_only_or_checks_itself:
                self.assertIn(r.path, self.sm.ADMIN_PROTECTED_POST_PATHS)


if __name__ == "__main__":
    unittest.main()
