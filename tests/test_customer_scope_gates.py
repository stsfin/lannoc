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
        import z9_rmm_agent as rmm
        self.rmm = rmm
        perms = {p: True for p in set(self.sm.RMM_PERMISSION_POST_PATHS.values()) | {"rmm_view", "rmm_updates"} if p != "settings_access"}
        rmm.save_user_group(self.d, {"id": ROLE, "name": "Synthetic full A", "customer_ids": ["syn-a"], "permissions": perms})
        self.step = {"X-Z9-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def ask(self, method: str, path: str, body: object = None, role: str = ROLE, **headers: str):
        return self.raw(method, path, body, headers={"X-Z9-Rmm-Group": role, **self.step, **headers})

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
        self.save_map({"nodes": [{"id": "node-a-srv", "label": "a"}, {"id": "node-b-pc", "label": "b"}], "links": []})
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
            self.assertEqual((st, b"commonErrScope" in raw), (403, True), (path, body, raw[:120]))
        self.assertEqual(self.ask("POST", T + "update", {"id": mine, "status": "closed"})[0], 200)
        self.assertEqual(self.ask("POST", T + "create", {"title": "x", "customer_id": "syn-a"})[0], 200)

    def test_software_from_the_comstore_needs_a_role_its_customers_and_a_confirmation(self) -> None:
        import z9_comstore
        url, item = "/api/v82/comstore/install", z9_comstore.COMSTORE_CATALOG[0]["id"]
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "View", "permissions": {"rmm_view": True}})
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]}, role="ugrp_syn_view")[0], 403)
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv", "b-pc"]})[0], 403)
        st, raw, _ = self.raw("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]})
        self.assertEqual((st, b"step_up_required" in raw), (403, True))
        self.assertEqual(z9_comstore.get_comstore_state(self.d)["deployments"], [])
        self.assertEqual(self.ask("POST", url, {"item_id": item, "target_agent_ids": ["a-srv"]})[0], 200)
        self.assertEqual(z9_comstore.get_comstore_state(self.d)["deployments"][0]["targets"], ["a-srv"])

    def store(self, **rows: object) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st.update(rows)
            self.rmm._save_state(self.d, st)

    def two_of_each(self) -> None:
        """Groups, schedules, commands, runs, rules and tokens of both customers, and some for everybody."""
        ep = {"a": "a-srv", "b": "b-pc"}
        self.store(
            asset_groups=[{"id": f"grp-{c}", "name": f"G {c}", "customer_id": f"syn-{c}"} for c in "ab"]
            + [{"id": "grp-members", "name": "Members", "customer_id": "", "agent_ids": ["a-srv"]}, {"id": "grp-all", "name": "All", "customer_id": "", "os_filter": "windows"}],
            schedules=[{"id": f"sch-{c}", "name": f"S {c}", "target_type": "agent", "target_id": ep[c], "run_type": "script", "script": "true"} for c in "ab"]
            + [{"id": "sch-flow", "name": "F", "target_type": "agent", "target_id": "a-srv", "run_type": "flow", "flow_id": "x"}],
            commands={f"cmd-{c}": {"cmd_id": f"cmd-{c}", "agent_id": ep[c], "status": "queued", "created_at": self.rmm._now_iso()} for c in "ab"},
            rolling_runs=[{"id": f"run-{c}", "state": "running", "current_idx": 0, "steps": [{"agent_id": ep[c], "status": "pending"}]} for c in "ab"],
            onboarding_rules=[{"id": f"onb-{c}", "name": c, "customer_id": f"syn-{c}"} for c in "ab"] + [{"id": "onb-all", "name": "x", "customer_id": ""}],
            enroll_tokens=[{"token_id": f"enr-{c}", "customer_id": f"syn-{c}", "expires_at": 4e9} for c in "ab"],
            custom_scripts=[{"id": "custom-1", "name": "Shared", "script": "true", "shell": "bash", "os": "linux"}])

    def test_ids_that_lead_to_another_customer_are_refused(self) -> None:
        self.two_of_each()
        sched = {"name": "N", "run_type": "script", "script": "true"}
        refused = [
            ("groups/save", {"id": "grp-b", "name": "x", "customer_id": "syn-a"}), ("groups/save", {"name": "x"}), ("groups/save", {"name": "x", "customer_id": "syn-b"}),
            ("groups/save", {"name": "x", "customer_id": "syn-a", "agent_ids": ["b-pc"]}), ("groups/delete", {"id": "grp-b"}), ("groups/delete", {"id": "grp-all"}),
            ("schedules/save", {**sched, "target_type": "agent", "target_id": "b-pc"}), ("schedules/save", {**sched, "target_id": "grp-b"}),
            ("schedules/save", {**sched, "target_type": "GROUP", "target_id": "grp-all"}), ("schedules/save", {**sched, "id": "sch-b", "target_type": "agent", "target_id": "a-srv"}),
            ("schedules/save", {**sched, "run_type": "flow", "flow_id": "x", "target_type": "agent", "target_id": "a-srv"}),
            ("schedules/run-now", {"id": "sch-b"}), ("schedules/run-now", {"id": "sch-flow"}), ("schedules/delete", {"id": "sch-b"}),
            ("commands/cancel", {"cmd_id": "cmd-b"}), ("commands/cancel", {"cmd_id": "cmd-b", "agent_id": "a-srv"}), ("commands/clear", {}),
            ("rolling-runs/abort", {"run_id": "run-b"}), ("log-alerts/scan", {"rule_id": "r"}),
            ("enroll-token", {"label": "x"}), ("enroll-token", {"customer_id": "syn-b"}), ("enroll-token", {"customer_id": "syn-a", "group_id": "grp-b"}), ("enroll-tokens/revoke", {"token_id": "enr-b"}),
            ("ops/wol", {"relay_agent_id": "b-pc", "mac": "02:00:00:00:00:01"}), ("ops/fim-paths", {"group_id": "grp-b", "paths": []}),
            ("services/watchlist", {"target_type": "agent", "target_id": "b-pc", "watched": []}), ("services/watchlist", {"target_type": "group", "target_id": "grp-b", "watched": []}),
            ("topology-links/confirm", {"links": [{"agent_id": "b-pc", "node_id": "sw"}]}),
            ("bulk-action", {"action": "assign_location", "agent_ids": ["a-srv"], "customer_id": "syn-b"}), ("dispatch-target", {"target_type": "group", "target_id": "grp-b", "script": "true"}),
            ("scripts/save", {"id": "custom-1", "name": "Shared", "script": "false"}), ("scripts/delete", {"id": "custom-1"}),
        ]
        import z9_rmm_scope_gate as gate
        refused += [(name, {"id": "x", "name": "x"}) for name in sorted(gate.FOR_EVERY_CUSTOMER)]
        before = self.rmm._load_state(self.d)
        keep = {k: before.get(k) for k in ("asset_groups", "schedules", "commands", "onboarding_rules", "enroll_tokens", "custom_scripts", "auto_update", "customers")}
        for name, body in refused:
            st, raw, _ = self.ask("POST", RMM + name, body)
            self.assertEqual(st, 403, (name, body, raw[:160]))
            if not (name in ("customers/save", "customers/delete") or name.startswith("user-groups")):  # these need another permission too
                self.assertTrue(b"ErrScope" in raw or REFUSED in raw, (name, body, raw[:160]))
        after = self.rmm._load_state(self.d)
        # the server looks for a new agent release in the background, and may write what it found in the meantime
        found = ("target_version", "last_checked_at", "binaries")
        kept, now = ({k: {f: x for f, x in v.items() if f not in found} if k == "auto_update" else v for k, v in ((k, st.get(k)) for k in keep)} for st in (keep, after))
        self.assertEqual(now, kept)

    def test_a_group_of_its_customer_with_a_foreign_endpoint_picked_by_hand(self) -> None:
        self.two_of_each()
        st = self.rmm._load_state(self.d)
        next(g for g in st["asset_groups"] if g["id"] == "grp-a")["agent_ids"] = ["b-pc"]
        self.store(asset_groups=st["asset_groups"], schedules=[{"id": "sch-mix", "name": "M", "target_type": "group", "target_id": "grp-a", "run_type": "script", "script": "true"}])
        for name, body in (("schedules/save", {"name": "N", "run_type": "script", "script": "true", "target_type": "group", "target_id": "grp-a"}), ("schedules/run-now", {"id": "sch-mix"})):
            self.assertEqual(self.ask("POST", RMM + name, body)[0], 403, name)
        self.assertFalse([c for c in self.rmm._load_state(self.d)["commands"].values() if c["agent_id"] == "b-pc" and "Scheduled" in str(c.get("script_name"))])

    def test_its_own_customer_still_works(self) -> None:
        self.two_of_each()
        for name, body in (
                ("groups/save", {"id": "grp-a", "name": "Renamed", "customer_id": "syn-a"}), ("schedules/save", {"name": "N", "run_type": "script", "script": "true", "target_type": "agent", "target_id": "a-srv"}),
                ("schedules/save", {"name": "N2", "run_type": "script", "script": "true", "target_type": "group", "target_id": "grp-a"}), ("schedules/delete", {"id": "sch-a"}),
                ("commands/cancel", {"cmd_id": "cmd-a"}), ("rolling-runs/abort", {"run_id": "run-a"}), ("enroll-token", {"customer_id": "syn-a", "group_id": "grp-a"}),
                ("enroll-tokens/revoke", {"token_id": "enr-a"}), ("services/watchlist", {"agent_id": "a-srv", "watched": ["Spooler"]}), ("scripts/save", {"name": "Mine", "script": "true"}),
                ("bulk-action", {"action": "assign_location", "agent_ids": ["a-srv"], "customer_id": "syn-a", "site": "North"}), ("commands/clear", {"agent_id": "a-srv"}), ("groups/delete", {"id": "grp-a"})):
            st, raw, _ = self.ask("POST", RMM + name, body)
            self.assertEqual(st, 200, (name, body, raw[:200]))
        self.assertIn("cmd-b", self.rmm._load_state(self.d)["commands"])

    def test_lists_of_groups_schedules_runs_rules_and_tokens(self) -> None:
        import json
        self.two_of_each()
        for method, name, key, want, total in (
                ("GET", "groups", "groups", {"grp-a", "grp-members"}, 4), ("GET", "schedules", "schedules", {"sch-a"}, 3), ("GET", "rolling-runs", "runs", {"run-a"}, 2),
                ("GET", "onboarding", "rules", {"onb-a"}, 3), ("POST", "enroll-tokens/list", "tokens", {"enr-a"}, 2)):
            body = {} if method == "POST" else None
            rows = json.loads(self.ask(method, RMM + name, body)[1])[key]
            self.assertEqual({r.get("id") or r.get("token_id") for r in rows}, want, name)
            self.assertEqual(len(json.loads(self.raw(method, RMM + name, body)[1])[key]), total, name)

    def test_a_live_session_needs_the_role_that_could_have_started_it(self) -> None:
        import z9_file_relay as fr
        self.use_emergency_session()  # may ask with any role
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "View", "permissions": {"rmm_view": True}})
        stores = ((self.rmm._RD_SESSIONS, "rd"), (self.rmm._PTY_SESSIONS, "pty"), (fr._SESS, "fs"))
        for store, kind in stores:
            for aid in ("a-srv", "b-pc"):
                store[f"{kind}-{aid}"] = {"session_id": f"{kind}-{aid}", "agent_id": aid}
                self.addCleanup(store.pop, f"{kind}-{aid}", None)
        gets = ("rd/ws", "rd/poll", "rd/rtc/signal", "rd/chat", "pty/ws", "pty/poll", "fs/status")
        posts = ("rd/input", "rd/stop", "rd/chat", "rd/rtc/signal", "pty/input", "pty/stop", "fs/request", "fs/stop")
        ws = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "c3ludGhldGljLWtleS0xMg==", "Sec-WebSocket-Version": "13"}
        for role, aid in ((ROLE, "b-pc"), ("ugrp_syn_view", "a-srv")):
            for name in gets:
                sid = f"{name.split('/')[0]}-{aid}"
                extra = ws if name.endswith("/ws") else {}
                self.assertEqual(self.ask("GET", f"{RMM}{name}?session_id={sid}", role=role, **extra)[0], 403, (role, name))
                self.assertEqual(self.raw("GET", f"{RMM}{name}?session_id={sid}&role={role}", headers=extra)[0], 403, (role, name, "role in the address"))
            for name in posts:
                self.assertEqual(self.ask("POST", RMM + name, {"session_id": f"{name.split('/')[0]}-{aid}"}, role=role)[0], 403, (role, name))
        self.assertTrue(all(not store[f"{kind}-{aid}"].get("stop") for store, kind in stores for aid in ("a-srv", "b-pc")))
        import z9_rmm_scope_gate as gate
        from types import SimpleNamespace
        req = SimpleNamespace(data_dir=self.d, query=lambda k: "", group=lambda r=None: ROLE, send=self.fail)
        self.assertTrue(gate.session_allowed(req, self.rmm._PTY_SESSIONS["pty-a-srv"], "rmm_scripting"))

    def test_session_recordings_of_another_customer_stay_hidden(self) -> None:
        import json
        import z9_session_log as slog
        rows = [{"id": f"rec-{a}", "kind": "script", "agent_id": a, "hostname": a.upper(), "stdout": "synthetic"} for a in ("a-srv", "b-pc")]
        from unittest import mock
        with mock.patch.object(slog, "_load", lambda d: [dict(r) for r in rows]):
            got = json.loads(self.ask("GET", RMM + "session-log")[1])
            self.assertIn("rec-a-srv", json.dumps(got))
            self.assertNotIn("rec-b-pc", json.dumps(got))
            self.assertEqual(self.ask("GET", RMM + "session-log/entry?id=rec-b-pc")[0], 403)
            self.assertEqual(self.ask("GET", RMM + "session-log/entry?id=rec-a-srv")[0], 200)
            self.assertEqual(self.ask("POST", RMM + "session-log/summarize", {"id": "rec-b-pc"})[0], 403)

    def test_a_view_only_role_cannot_change_what_later_runs(self) -> None:
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "View", "permissions": {"rmm_view": True}})
        for name in ("scripts/save", "scripts/delete", "onboarding/save", "onboarding/delete", "log-alerts/save", "log-alerts/delete", "topology-links/confirm",
                     "patch-rings/save", "patch-rings/delete", "patch-rings/evaluate", "patch-rings/promote", "patch-rings/halt"):
            st, raw, _ = self.ask("POST", RMM + name, {"id": "x", "name": "x", "script": "true"}, role="ugrp_syn_view")
            self.assertEqual((st, b"rmmErrNoPermission" in raw), (403, True), (name, raw[:160]))

    def test_quick_jobs_laps_cve_and_policies_ask_role_customer_and_confirmation(self) -> None:
        self.rmm.save_user_group(self.d, {"id": "ugrp_syn_view", "name": "View", "permissions": {"rmm_view": True}})
        job = "/api/v56/noc/quick-jobs/create"
        for path, body in ((job, {"name": "x", "script": "true", "target_agent_ids": ["b-pc"]}), ("/api/v86/cve/patch", {"agent_id": "b-pc", "cve": "CVE-1"}),
                           ("/api/v86/laps/reveal", {"agent_id": "b-pc"}), ("/api/v86/laps/rotate", {"agent_id": "b-pc"}), ("/api/v56/policies/assign", {"agent_id": "b-pc", "folder_id": "x"})):
            st, raw, _ = self.ask("POST", path, body)
            self.assertEqual((st, b"epErrScope" in raw), (403, True), (path, raw[:160]))
            mine = {**body, "agent_id": "a-srv"} if "agent_id" in body else {**body, "target_agent_ids": ["a-srv"]}
            st, raw, _ = self.ask("POST", path, mine, role="ugrp_syn_view")
            self.assertEqual((st, b"rmmErrNoPermission" in raw), (403, True), (path, raw[:160]))
        for path in ("/api/v86/laps/policy", "/api/v56/policies/save", "/api/v56/policies/delete", "/api/v56/noc/rules/save", "/api/v56/noc/rules/delete", "/api/v56/noc/probes/save", "/api/v56/noc/probes/delete"):
            st, raw, _ = self.ask("POST", path, {"id": "x", "name": "x"})
            self.assertEqual((st, b"commonErrScope" in raw), (403, True), (path, raw[:160]))
        mine = {"name": "x", "script": "true", "target_agent_ids": ["a-srv"]}
        st, raw, _ = self.raw("POST", job, mine)
        self.assertEqual((st, b"step_up_required" in raw), (403, True), raw[:160])
        self.assertEqual(self.ask("POST", job, mine)[0], 200)

    def test_billing_and_portal_keep_to_the_customer(self) -> None:
        import json
        P = "/api/v56/psa/"
        ids = {c: json.loads(self.raw("POST", P + "contracts/save", {"name": f"Contract {c}", "customer_id": f"syn-{c}"})[1])["contract"]["id"] for c in "ab"}
        for c in "ab":
            self.assertEqual(self.raw("POST", P + "alerts/dedup", {"alert_key": f"k-{c}", "title": f"Alert {c}", "customer_id": f"syn-{c}"})[0], 200)
            self.assertEqual(self.raw("POST", P + "time", {"customer_id": f"syn-{c}", "ticket_id": f"T-{c}", "minutes": 15})[0], 200)
        for path, body in ((P + "contracts/save", {"name": "x", "customer_id": "syn-b"}), (P + "contracts/save", {"id": ids["b"], "name": "x", "customer_id": "syn-a"}),
                           (P + "contracts/save", {"id": ids["b"].ljust(48) + "z", "name": "x", "customer_id": "syn-b"}), (P + "invoices/generate", {"customer_id": "syn-b"}),
                           (P + "time", {"customer_id": "syn-b", "minutes": 5}), (P + "alerts/autoclose", {"alert_key": "k-b"}), (P + "alerts/dedup", {"alert_key": "k-b", "customer_id": "syn-a"}),
                           (P + "custom-fields/def", {"key": "x"}), (P + "custom-fields/set", {"scope": "customer", "target_id": "syn-b", "values": {}}),
                           (P + "custom-fields/set", {"scope": "asset", "target_id": "b-pc", "values": {}}), ("/api/v56/portal/tokens/create", {"customer_id": "syn-b"})):
            st, raw, _ = self.ask("POST", path, body)
            self.assertEqual((st, b"ErrScope" in raw), (403, True), (path, body, raw[:160]))
        self.assertEqual(self.ask("GET", P + "custom-fields?scope=asset&target_id=b-pc")[0], 403)
        mine = self.ask("GET", P + "summary")[1]
        self.assertIn(b"syn-a", mine)
        self.assertNotIn(b"syn-b", mine)
        self.assertIn(b"syn-b", self.raw("GET", P + "summary")[1])
        self.assertEqual(self.ask("POST", P + "contracts/save", {"id": ids["a"], "name": "New name", "customer_id": "syn-a"})[0], 200)
        self.assertEqual(self.ask("POST", "/api/v56/portal/tokens/create", {"customer_id": "syn-a"})[0], 200)

    def test_the_enterprise_settings_are_for_administrators(self) -> None:
        reads_only_or_checks_itself = {"/api/v82/patch-policies/evaluate", "/api/v82/flow-blocks/test", "/api/v82/comstore/install"}
        for r in self.sm.ROUTER.routes():
            if r.method == "POST" and r.path.startswith("/api/v82/") and r.path not in reads_only_or_checks_itself:
                self.assertIn(r.path, self.sm.ADMIN_PROTECTED_POST_PATHS)


if __name__ == "__main__":
    unittest.main()
