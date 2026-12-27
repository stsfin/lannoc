"""ComStore, update rules and the audit log with made-up endpoints: names, faults of one endpoint, confirmations."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_compliance_log
import lannoc_comstore
import lannoc_fleet_scorecard
import lannoc_patch_approval
from live_server import LiveServerCase

ITEMS = {c["id"]: c for c in lannoc_comstore.COMSTORE_CATALOG}


def pc(aid: str, *software: str, **more) -> dict:
    return {"agent_id": aid, "os": "windows", "online": True, "capabilities": {"remote_exec": True},
            "inventory": {"software": [{"name": s} for s in software]}, **more}


class _Folder(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class ComstoreTests(_Folder):
    def test_an_app_is_found_under_the_name_it_installs_with(self) -> None:
        for app, listed, want in (("app-chrome", "Google Chrome", True), ("app-tailscale", "Tailscale", True), ("app-adobe-reader", "Adobe Acrobat (64-bit)", True),
                                  ("app-adobe-reader", "Adobe Acrobat 2020", False), ("app-chrome", "Google Chrome Beta", False)):
            self.assertIs(lannoc_comstore._agent_has_item(pc("a", listed), ITEMS[app]), want, listed)

    def test_nothing_newer_is_no_failure(self) -> None:
        for build in (lannoc_comstore.build_comstore_install_script, lannoc_comstore.build_comstore_upgrade_script):
            self.assertIn("-in -1978335189, -1978335135) { exit 0 }", build(ITEMS["app-git"], "windows")[1])
        self.assertNotIn("|| brew", lannoc_comstore.build_comstore_upgrade_script(ITEMS["app-git"], "macos")[1])

    def test_an_install_gets_half_an_hour(self) -> None:
        got = {}
        rec = lannoc_comstore.record_comstore_deployment(self.d, "app-git", ["a", "gone"], agents_lookup_fn=lambda: [pc("a")],
                                            dispatch_fn=lambda *a, **kw: got.update(kw) or {"ok": True, "cmd_id": "c1"})
        self.assertEqual((got["timeout_sec"], rec["dispatched_count"], list(rec["errors"])), (1800, 1, ["gone"]))

    def test_one_endpoint_with_a_fault_does_not_stop_the_policy(self) -> None:
        lannoc_comstore.upsert_comstore_policy(self.d, {"name": "All", "app_ids": ["app-git"], "scheduled": True})

        def send(aid: str, *_a) -> dict:
            if aid == "a":
                raise OSError("disk full")
            return {"ok": True}
        run = lambda: lannoc_comstore.enforce_comstore_policies(self.d, dispatch_fn=send, agents_lookup_fn=lambda: [pc("a"), pc("b")], scheduled=True)  # noqa: E731
        res = run()
        self.assertEqual(([x["agent_id"] for x in res["dispatched"]], [x["reason"] for x in res["skipped"]]), (["b"], ["disk full"]))
        self.assertIn("sent_lately", [x["reason"] for x in run()["skipped"]])


class UpdateRuleTests(_Folder):
    def test_one_endpoint_with_a_fault_does_not_stop_the_others(self) -> None:
        lannoc_patch_approval.upsert_patch_policy(self.d, {"name": "Now", "categories": ["security"], "delay_days": 0})
        upd = {"telemetry": {"available_updates": [{"id": "KB1", "kb": "KB1", "severity": "security"}]}}
        sent = []

        def install(_d, aid, update_ids=None, actor=""):
            if aid == "a":
                raise OSError("disk full")
            sent.append(aid)
            return {"ok": True, "command": {}}
        agents = [pc("a", hostname="PC-A", **upd), pc("b", **upd)]
        for _ in range(2):
            res = lannoc_patch_approval.run_auto_patch_approval(self.d, agents=agents, install_fn=install)
        self.assertEqual((sent, res["failed"]), (["b"], [{"agent_id": "a", "hostname": "PC-A", "error": "disk full"}]))


class ScorecardNameTests(unittest.TestCase):
    def test_customers_have_their_names(self) -> None:
        sc = lannoc_fleet_scorecard.compute_executive_scorecard([{"agent_id": "1", "customer_id": "cus_9f", "customer_name": "Syn Oy", "online": True}, {"agent_id": "2"}])
        self.assertEqual([b["customer"] for b in sc["customer_breakdown"]], ["Syn Oy", ""])
        page = lannoc_fleet_scorecard.render_scorecard_html(sc)
        self.assertNotIn("cus_9f", page)
        self.assertIn("v61NoCustomer", page)


class AuditChainTests(_Folder):
    def test_a_name_with_a_line_separator_does_not_break_the_chain(self) -> None:
        for name in ("a\u2028b", "c\x85d", "e\nf"):
            lannoc_compliance_log.append_compliance_audit(self.d, name, "test")
        res = lannoc_compliance_log.query_compliance_audit(self.d)
        self.assertEqual((res["chain_valid"], res["total_records"]), (True, 3))

    def test_an_interrupted_write_costs_one_record(self) -> None:
        lannoc_compliance_log.append_compliance_audit(self.d, "one", "test")
        p = lannoc_compliance_log._audit_chain_path(self.d)
        p.write_bytes(p.read_bytes() + b'{"seq": 2, "act\xc3')
        lannoc_compliance_log.append_compliance_audit(self.d, "three", "test")
        res = lannoc_compliance_log.query_compliance_audit(self.d)
        self.assertEqual((res["chain_valid"], res["broken_at_line"], [r["actor"] for r in res["records"]]), (False, 2, ["three", "one"]))


class ConfirmationTests(LiveServerCase):
    def test_settings_that_did_nothing_are_gone(self) -> None:
        for path in ("tenancy/so", "tenancy/scope/save", "patch-cache/save", "rd-recording/save", "scale/save"):
            self.assertEqual(self.call("POST", "/api/v82/" + path, {"name": "x"})[0], 404, path)
        told = self.call("GET", "/api/v82/overview")[1]
        self.assertFalse({"tenancy", "rd_recording", "scale"} & set(told))
        for name in ("lannoc-fleet-scorecard.js", "lannoc-update-rules.js", "lannoc-comstore.js"):
            page = (Path(__file__).resolve().parents[1] / "modules" / "rmm" / name).read_text(encoding="utf-8")
            self.assertNotIn("v83NotActive", page)

    def test_what_installs_updates_asks_first(self) -> None:
        import lannoc_rmm_agent as rmm
        run, auto = "/api/v82/patch-enterprise/evaluate-now", "/api/v82/patch-enterprise/auto-install"
        ok = lambda: {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}  # noqa: E731
        for path, body in ((run, {}), (auto, {"enabled": True})):
            st, res = self.call("POST", path, body)
            self.assertEqual((st, res["error_key"]), (403, "v87StepUpNeeded"), path)
            self.assertEqual(self.call("POST", path, body, headers=ok())[0], 200, path)
        self.assertTrue(lannoc_patch_approval.get_patch_enterprise_state(self.d)["auto_install"])
        self.assertEqual(self.call("POST", auto, {"enabled": False})[0], 200)
        self.assertFalse(lannoc_patch_approval.get_patch_enterprise_state(self.d)["auto_install"])

    def test_deletes_are_in_the_audit_log(self) -> None:
        self.call("POST", "/api/v82/patch-policies/save", {"id": "p1", "name": "Mine"})
        self.call("POST", "/api/v82/patch-policies/delete", {"id": "p1"})
        self.call("POST", "/api/v82/config-compliance/save", {"id": "r1", "name": "Rule"})
        self.call("POST", "/api/v82/config-compliance/delete", {"id": "r1"})
        said = [(r["action"], r["target"]) for r in self.call("GET", "/api/v82/compliance-audit")[1]["records"]]
        for want in (("patch.delete_policy", "p1"), ("config_compliance.save_rule", "Rule"), ("config_compliance.delete_rule", "r1")):
            self.assertIn(want, said)


if __name__ == "__main__":
    unittest.main()
