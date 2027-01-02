"""Limits of one account: some customers or sites, or read-only. The server keeps to them on every route."""
from __future__ import annotations

import json
import unittest

from msp_fleet_case import FleetCase

PW = "Synthetic-pass-1"
RMM = "/api/v56/rmm-agent/"
USERS = "/api/v34/business/users"


class AccountLimitTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        import business_mode as bm
        self.bm = bm
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["a-srv"]["site"], st["agents"]["a-lap"]["site"] = "North", "South"
            st["customers"][0]["sites"] = ["North", "South"]
            self.rmm._save_state(self.d, st)
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        self.admins = groups["Administrators"]
        bm.upsert_user({}, {"username": "syn-boss", "password": PW, "groupIds": [self.admins]})

    def account(self, limits: dict | None, name: str = "syn-tech") -> str:
        """An administrator with these limits; its token."""
        self.bm.upsert_user({}, {"username": name, "password": PW, "groupIds": [self.admins], "limits": limits or {}})
        return self.bm.login_user({}, name, PW)["token"]

    def ask(self, tok: str, method: str, path: str, body: object = None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, headers={"X-Z9-Token": tok, "X-Z9-Rmm-Group": "ugrp_admins"})
        return st, json.loads(raw)

    def endpoints(self, tok: str) -> set[str]:
        return {a["agent_id"] for a in self.ask(tok, "GET", RMM + "list")[1]["agents"] if not a.get("revoked")}

    def test_without_limits_nothing_changes(self) -> None:
        self.assertEqual(self.endpoints(self.account(None)), {"a-srv", "a-lap", "b-pc"})

    def test_one_customer(self) -> None:
        tok = self.account({"customers": [{"id": "syn-a", "sites": []}]})
        self.assertEqual(self.endpoints(tok), {"a-srv", "a-lap"})
        self.assertEqual({c["id"] for c in self.ask(tok, "GET", RMM + "customers")[1]["customers"]}, {"syn-a"})
        self.assertEqual({t["customer_id"] for t in self.ask(tok, "GET", "/api/v57/tickets")[1]["tickets"]}, {"syn-a"})
        self.assertEqual(self.ask(tok, "POST", RMM + "location", {"agent_id": "b-pc", "site": "x"})[0], 403)

    def test_one_site(self) -> None:
        tok = self.account({"customers": [{"id": "syn-a", "sites": ["north"]}]})
        self.assertEqual(self.endpoints(tok), {"a-srv"})
        customer, = self.ask(tok, "GET", RMM + "customers")[1]["customers"]
        self.assertEqual((customer["sites"], customer["agent_count"]), (["North"], 1))
        for body in ({"agent_id": "a-lap", "site": "North"}, {"agent_id": "a-srv", "site": "South"}, {"agent_id": "a-srv", "customer_id": "syn-b"}):
            self.assertEqual(self.ask(tok, "POST", RMM + "location", body)[0], 403, body)
        self.assertEqual(self.ask(tok, "POST", RMM + "location", {"agent_id": "a-srv", "room": "1"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", RMM + "bulk-action", {"agent_ids": ["a-srv"], "action": "assign_location", "site": "South"})[0], 403)
        self.assertEqual(self.ask(tok, "GET", "/api/v57/tickets")[1]["tickets"], [])  # they name no site
        st, res = self.ask(tok, "POST", "/api/v57/tickets/create", {"title": "Syn", "customer_id": "syn-a"})
        self.assertEqual((st, (res.get("ticket") or {}).get("site")), (200, "north"), res)
        self.assertEqual(len(self.ask(tok, "GET", "/api/v57/tickets")[1]["tickets"]), 1)
        self.assertNotIn("a-lap", self.raw("GET", RMM + "compliance.csv", headers={"X-Z9-Token": tok})[1].decode().lower())

    def test_a_technician_works_with_the_rights_of_the_role(self) -> None:
        """Not only administrators: the groups in the table of the manual do what it says, inside the limits."""
        groups = {g["name"]: g["id"] for g in self.bm.list_users_and_groups({})["groups"]}
        self.bm.upsert_user({}, {"username": "syn-net", "password": PW, "groupIds": [groups["Network Engineers"]], "limits": {"customers": [{"id": "syn-a"}]}})
        tok = self.bm.login_user({}, "syn-net", PW)["token"]
        st, res = self.ask(tok, "POST", RMM + "scripts/save", {"name": "Syn", "shell": "bash", "body": "true", "script": "true"})
        self.assertEqual(st, 200, res)
        self.assertTrue(self.ask(tok, "POST", RMM + "rd/start", {"agent_id": "a-srv"})[1]["step_up_required"])
        self.assertEqual(self.ask(tok, "POST", RMM + "rd/start", {"agent_id": "b-pc"})[1]["error_key"], "epErrScope")
        for name in ("location", "enroll-token", "user-groups/save", "rd/webrtc-config", "customers/save"):
            self.assertEqual(self.ask(tok, "POST", RMM + name, {"agent_id": "a-srv", "customer_id": "syn-a", "name": "x"})[0], 403, name)

    def test_a_viewer_can_change_nothing_under_rmm(self) -> None:
        groups = {g["name"]: g["id"] for g in self.bm.list_users_and_groups({})["groups"]}
        self.bm.upsert_user({}, {"username": "syn-view", "password": PW, "groupIds": [groups["Viewers"]]})
        tok = self.bm.login_user({}, "syn-view", PW)["token"]
        # What is left: asks for a confirmation first, needs a live session of their own, only reads, or is the confirmation itself.
        fine = {"rd/start", "pty/start", "pty/install-python", "fs/start", "rd/rtc/signal", "rd/chat", "rd/input", "rd/stop", "pty/input", "pty/stop",
                "rd/join", "rd/guest", "pty/join", "pty/guest",
                "fs/request", "fs/stop", "ops/processes", "ops/logs/explain", "ask/act"}
        for r in self.sm.ROUTER.routes():
            name = r.path[len(RMM):]
            if r.method == "POST" and r.path.startswith(RMM) and r.path not in self.sm.LOGIN_GATE_EXEMPT_POST_PATHS and name not in fine and not name.startswith("step-up"):
                st, res = self.ask(tok, "POST", r.path, {"agent_id": "a-srv", "agent_ids": ["a-srv"], "id": "x"})
                self.assertEqual((st, res.get("step_up_required")), (403, None), (name, res))

        self.assertEqual(self.ask(tok, "POST", "/api/v57/tickets/create", {"title": "Syn"})[0], 403)
        self.assertEqual(self.ask(tok, "POST", "/api/v57/tickets/bulk", {"ids": ["x"], "status": "closed"})[0], 403)

    def test_an_operator_works_with_tickets(self) -> None:
        groups = {g["name"]: g["id"] for g in self.bm.list_users_and_groups({})["groups"]}
        self.bm.upsert_user({}, {"username": "syn-op", "password": PW, "groupIds": [groups["Operators"]]})
        tok = self.bm.login_user({}, "syn-op", PW)["token"]
        st, res = self.ask(tok, "POST", "/api/v57/tickets/create", {"title": "Syn"})
        self.assertEqual(st, 200, res)
        tid = res["ticket"]["id"]
        self.assertEqual(self.ask(tok, "POST", "/api/v57/tickets/update", {"id": tid, "status": "closed"})[0], 200)
        self.assertEqual(self.ask(tok, "POST", "/api/v57/tickets/delete", {"id": tid})[0], 403)

    def test_the_customers_of_the_role_still_count(self) -> None:
        from z9_rmm_roles import _limited_scope
        both = {"customers": [{"id": "syn-a", "sites": ["North"]}, {"id": "syn-b", "sites": []}]}
        self.assertEqual(list(_limited_scope(["syn-a"], both)), [])
        self.assertEqual(_limited_scope(["syn-a"], both).sites, {"syn-a": {"north"}})
        self.assertEqual(list(_limited_scope(None, {"readOnly": True}) or ["all"]), ["all"])

    def test_read_only(self) -> None:
        tok = self.account({"readOnly": True})
        self.assertEqual(self.endpoints(tok), {"a-srv", "a-lap", "b-pc"})
        for path in (RMM + "location", RMM + "bulk-action", "/api/save-topology", USERS, "/api/v57/tickets/create", "/api/settings"):
            st, res = self.ask(tok, "POST", path, {"title": "x", "agent_id": "a-srv"})
            self.assertEqual((st, res.get("error_key")), (403, "accErrReadOnly"), path)
        self.assertEqual(self.ask(tok, "POST", "/api/v34/business/prefs", {"lang": "fi"})[0], 200)
        groups = self.ask(tok, "GET", RMM + "user-groups")[1]["groups"]
        self.assertEqual({p for g in groups for p, on in g["permissions"].items() if on}, {"rmm_view"})

    def test_a_limited_account_cannot_lift_its_limit(self) -> None:
        tok = self.account({"customers": [{"id": "syn-a", "sites": []}]})
        self.assertEqual(self.ask(tok, "GET", "/api/v34/business/me")[1]["user"]["permissions"], ["cmdb:read", "cmdb:write", "itam:read", "itam:write", "map:read"])
        self.assertEqual(self.ask(tok, "POST", USERS, {"username": "syn-tech", "limits": {}})[0], 403)
        self.assertEqual(self.ask(tok, "POST", RMM + "user-groups/save", {"name": "x"})[0], 403)
        self.assertFalse(self.bm.account_may({}, "syn-tech", "settings:write"))

    def test_a_change_counts_at_once_and_other_changes_keep_the_limit(self) -> None:
        tok = self.account(None)
        self.bm.upsert_user({}, {"username": "syn-tech", "limits": {"customers": [{"id": "syn-b"}]}})
        self.assertEqual(self.endpoints(tok), {"b-pc"})
        self.bm.upsert_user({}, {"username": "syn-tech", "displayName": "Syn"})
        self.assertEqual(self.endpoints(tok), {"b-pc"})

    def test_somebody_stays_a_whole_administrator(self) -> None:
        self.account({"readOnly": True})
        with self.assertRaises(ValueError):
            self.bm.upsert_user({}, {"username": "syn-boss", "limits": {"readOnly": True}})

    def test_the_limit_goes_along_to_the_standby(self) -> None:
        self.account({"readOnly": True})
        copy = self.bm.export_local_accounts({})
        self.bm.upsert_user({}, {"username": "syn-tech", "limits": {}})
        self.assertTrue(self.bm.load_local_accounts({}, json.loads(json.dumps(copy))))
        limits = {u["username"]: u["limits"] for u in self.bm.list_users_and_groups({})["users"]}
        self.assertEqual(limits, {"syn-boss": {}, "syn-tech": {"readOnly": True}})

    def test_what_is_no_limit_is_refused(self) -> None:
        for bad in ("x", {"customers": "syn-a"}, {"customers": [{"id": ""}]}, {"customers": ["syn-a"]}):
            with self.assertRaises(ValueError, msg=str(bad)):
                self.bm.upsert_user({}, {"username": "syn-new", "password": PW, "limits": bad})


if __name__ == "__main__":
    unittest.main()
