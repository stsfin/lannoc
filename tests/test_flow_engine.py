"""Visual flows: what starts, in what order, what a pause holds back and what is refused. Synthetic flows only."""
import _paths  # noqa: F401
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_flow_approvals
import lannoc_flow_blocks
import lannoc_flow_engine
import lannoc_flow_scheduler
import lannoc_flow_webhooks
import lannoc_flows
import lannoc_quarantine_list
import lannoc_replacement_forecast
from lannoc_common import KeyedError

NOW = "logic_time_window"  # a block that only says yes: node() opens the window all day


def flow(fid, nodes, edges=(), **more):
    return {"id": fid, "name": fid, "enabled": True, "nodes": nodes, "edges": [{"from": a, "to": b, "branch": c} for a, b, c in edges], **more}


def node(nid, ntype, label="", **cfg):
    if ntype == NOW:
        cfg = {"startHHMM": "00:00", "endHHMM": "23:59", **cfg}
    return {"id": nid, "type": ntype, "label": label or nid, "cfg": cfg}


class FlowCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_flow_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.reset()
        self.addCleanup(self.reset)

    def reset(self):
        lannoc_flow_scheduler._SCHED_STATE["runTimestamps"].clear()
        lannoc_flow_scheduler._SCHED_STATE["lastError"] = ""
        lannoc_flow_scheduler._TRIG_STATE.get("waiting", {}).clear()
        lannoc_flow_scheduler._TRIG_STATE["active"].clear()
        lannoc_flow_blocks._FLOW_SOUNDS.clear()

    def run_flow(self, flows, fid, dry=False, **kw):
        res = lannoc_flow_engine.execute_flow({"v41Flows": flows}, {"nodes": []}, self.d, fid, dry_run=dry, **kw)
        return res, {t["nodeId"]: t for t in res["trace"]}


class EngineTests(FlowCase):
    def test_number_fields_take_variables_and_a_bad_one_fails_only_its_block(self):
        f = flow("p", [node("a", "logic_ping", host="{{node.ip}}", port="{{webhook.port}}"), node("b", "logic_ping", host="192.0.2.8", port="abc"), node("c", NOW)], [("b", "c", "fail")])
        with mock.patch.object(lannoc_flow_blocks, "_tcp_or_ping_check", return_value=True) as chk:
            _, t = self.run_flow([f], "p", initial_ctx={"node.ip": "192.0.2.7", "webhook.port": "8443"})
        self.assertEqual(chk.call_args.args[:2], ("192.0.2.7", 8443))
        self.assertEqual((t["b"]["branch"], t["c"]["branch"]), ("fail", "ok"))
        self.assertEqual(chk.call_count, 1)

    def test_subflow_waiting_for_approval_holds_back_its_parent(self):
        sub = flow("sub", [node("g", "logic_approval"), node("x", NOW)], [("g", "x", "ok")])
        par = flow("par", [node("s", "act_subflow", flowId="sub"), node("z", NOW)], [("s", "z", "ok")])
        _, t = self.run_flow([sub, par], "par")
        self.assertEqual((t["s"]["branch"], "z" in t), ("fail", False), "the parent does not go on as if it were done")
        self.assertEqual([(h["flowId"], h["status"]) for h in lannoc_flows.list_flow_history(self.d)], [("par", "warn"), ("sub", "paused")])
        self.assertEqual(lannoc_flow_approvals.list_approvals(self.d)[0]["flowId"], "sub")

    def test_quarantine_block_lists_the_device_but_does_not_claim_a_block(self):
        _, t = self.run_flow([flow("q", [node("q", "act_quarantine", target="192.0.2.66")])], "q")
        self.assertEqual(t["q"]["branch"], "fail", t["q"]["detail"])
        self.assertEqual([x["ip"] for x in lannoc_quarantine_list.list_quarantined(self.d)], ["192.0.2.66"])

    def test_sound_block_reaches_open_pages_only_on_a_real_run(self):
        f = flow("s", [node("n", "notify_audio", message="Synthetic alarm")])
        self.run_flow([f], "s", dry=True, initial_ctx={"trigger.reason": "synthetic"})
        self.run_flow([f], "s")  # by hand: the page that ran it plays the sound itself
        self.assertEqual(lannoc_flow_blocks.recent_flow_sounds(), [])
        self.run_flow([f], "s", initial_ctx={"trigger.reason": "synthetic"})
        self.assertEqual([(e["kind"], e["label"]) for e in lannoc_flow_blocks.recent_flow_sounds()], [("flow", "Synthetic alarm")])

    def test_a_failed_block_is_named_in_the_history(self):
        self.run_flow([flow("f", [node("u", "no_such_block", "Mystery")])], "f")
        row = lannoc_flows.list_flow_history(self.d)[0]
        self.assertEqual(row["status"], "warn")
        self.assertTrue(row["failed"].startswith("Mystery: "))

    def test_open_tickets_block_sees_the_tickets_in_z9(self):
        from lannoc_tickets import create_ticket
        create_ticket(self.d, {"title": "Printer on fire", "priority": "high"}, actor="test")
        res, _ = self.run_flow([flow("f", [node("p", "pull_tickets")])], "f")
        self.assertIn("1 open ticket(s)", res["trace"][0]["detail"])
        self.assertIn("Printer on fire", res["trace"][0]["detail"])

    def test_a_condition_that_says_no_is_not_a_failure(self):
        self.run_flow([flow("f", [node("i", "logic_if", field="prev.output", op="==", value="x")])], "f")
        self.assertEqual([lannoc_flows.list_flow_history(self.d)[0][k] for k in ("status", "failed")], ["ok", ""])


    def test_no_as_text_does_not_turn_a_condition_around(self):
        for value, branch in ((False, "ok"), ("false", "ok"), ("no", "ok"), ("0", "ok"), ("", "ok"), (True, "fail"), ("true", "fail"), ("1", "fail")):
            blocks = [node("i", "logic_if", field="node.ip", op="==", value="192.0.2.7", negate=value),
                      node("g", "logic_and_or", rules=[{"field": "node.ip", "op": "==", "value": "192.0.2.7"}], negate=value)]
            for b in blocks:
                _, t = self.run_flow([flow("f", [b])], "f", initial_ctx={"node.ip": "192.0.2.7"})
                self.assertEqual(t[b["id"]]["branch"], branch, (b["type"], value))


class BlockTests(unittest.TestCase):
    def test_every_block_of_the_editor_has_a_function(self):
        js = (Path(lannoc_flow_blocks.__file__).parent / "lannoc-flow-blocks.js").read_text(encoding="utf-8")
        known = set(re.findall(r"\b(?:act|logic|pull|notify)_[a-z]+(?:_[a-z]+)*\b", js))
        self.assertGreater(len(known), 25)
        self.assertEqual(known - set(lannoc_flow_blocks.BLOCKS), set())


class ApprovalTests(FlowCase):
    def ask(self):
        f = flow("a", [node("g", "logic_approval"), node("yes", NOW), node("no", NOW)], [("g", "yes", "ok"), ("g", "no", "fail")])
        self.run_flow([f], "a", initial_ctx={"node.ip": "192.0.2.5"})
        return lannoc_flow_approvals.list_approvals(self.d)[0]

    def test_asked_answered_once_and_the_values_are_kept(self):
        a = self.ask()
        self.assertEqual((a["status"], a["ctx"]["node.ip"]), ("pending", "192.0.2.5"))
        self.assertEqual(lannoc_flow_approvals.decide_approval(self.d, a["id"], "approve")["approval"]["status"], "approved")
        with self.assertRaises(KeyedError) as cm:
            lannoc_flow_approvals.decide_approval(self.d, a["id"], "deny")
        self.assertEqual(cm.exception.refusal()["error_key"], "errApprDone")

    def test_a_week_old_question_is_out_of_date(self):
        a = self.ask()
        old = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 8 * 86400))
        lannoc_flow_approvals._save_approvals(self.d, [{**a, "createdAt": old}])
        self.assertEqual(lannoc_flow_approvals.list_approvals(self.d)[0]["status"], "expired")
        with self.assertRaises(KeyedError):
            lannoc_flow_approvals.decide_approval(self.d, a["id"], "approve")


class SchedulerTests(FlowCase):
    def tick(self, flows, topo=None, **kw):
        return lannoc_flow_scheduler.evaluate_scheduled_flows({"v41Flows": flows}, topo or {"nodes": []}, self.d, **kw)

    def test_only_the_branch_of_the_trigger_that_fired_runs(self):
        f = flow("two", [node("c", "trigger_cron", cron="* * * * *"), node("o", "trigger_offline", target="192.0.2.1"), node("w1", NOW), node("w2", NOW)],
                 [("c", "w1", "ok"), ("o", "w2", "ok")])
        with mock.patch.object(lannoc_flow_scheduler, "execute_flow", wraps=lannoc_flow_engine.execute_flow) as ex:
            self.assertEqual([t["flowId"] for t in self.tick([f])["triggered"]], ["two"])
        self.assertEqual(ex.call_args.kwargs["start_at"], ("c",))

    def test_an_outage_during_the_pause_runs_after_it(self):
        f = flow("held", [node("o", "trigger_offline", target="192.0.2.1", offlineMin=0)])
        off = {"nodes": [{"id": "r", "label": "r", "ips": ["192.0.2.1"], "online": False}]}
        lannoc_flow_scheduler.record_circuit_run("held")
        self.assertEqual(self.tick([f], off)["triggered"], [])
        lannoc_flow_scheduler._SCHED_STATE["runTimestamps"].clear()
        self.assertEqual(len(self.tick([f], off)["triggered"]), 1)
        lannoc_flow_scheduler._SCHED_STATE["runTimestamps"].clear()
        self.assertEqual(self.tick([f], off)["triggered"], [], "one outage, one run")

    def test_a_trial_leaves_no_history_and_moves_nothing(self):
        f = flow("t", [node("c", "trigger_cron", cron="* * * * *")])
        self.assertEqual(len(self.tick([f], force_dry=True)["triggered"]), 1)
        self.assertEqual(lannoc_flows.list_flow_history(self.d), [])
        self.assertEqual(len(self.tick([f])["triggered"]), 1)

    def test_turned_off_flows_stay_off_and_one_broken_flow_does_not_stop_the_rest(self):
        cron = [node("c", "trigger_cron", cron="* * * * *")]
        real = lannoc_flow_engine.execute_flow

        def broken(saved, topo, d, fid, **kw):
            if fid == "bad":
                raise RuntimeError("synthetic fault")
            return real(saved, topo, d, fid, **kw)
        with mock.patch.object(lannoc_flow_scheduler, "execute_flow", broken):
            res = self.tick([flow("off", cron, enabled=False) | {"enabled": False}, flow("bad", cron), flow("good", cron)])
        self.assertEqual([t["flowId"] for t in res["triggered"]], ["good"])
        self.assertIn("synthetic fault", res["errors"][0])


class StorageTests(FlowCase):
    def refused(self, saved, body):
        with self.assertRaises(KeyedError) as cm:
            lannoc_flows.save_flow(saved, body)
        return cm.exception.refusal()

    def test_the_26th_flow_is_refused_and_nothing_disappears(self):
        s = {"v41Flows": []}
        for i in range(25):
            lannoc_flows.save_flow(s, {"id": f"f{i}", "nodes": []})
        r = self.refused(s, {"id": "f25", "nodes": []})
        self.assertEqual((r["error_key"], r["error_params"]), ("v63ErrFull", {"n": 25}))
        self.assertEqual(len(s["v41Flows"]), 25)
        lannoc_flows.save_flow(s, {"id": "f3", "name": "renamed", "nodes": []})  # changing one still works
        self.assertEqual(len(s["v41Flows"]), 25)

    def test_what_cannot_be_a_flow_is_refused(self):
        s = {"v41Flows": [flow("keep", [node("a", NOW)])]}
        self.assertEqual(self.refused(s, {"id": "x", "nodes": ["text"]})["error_key"], "errFlowJson")
        self.assertEqual(self.refused(s, {"id": "x", "nodes": [node(str(i), NOW) for i in range(61)]})["error_key"], "errFlowTooBig")
        self.assertEqual(self.refused(s, {"id": "keep", "nodes": [], "limited": True})["error_key"], "errFlowLimited")
        self.assertEqual(len(s["v41Flows"][0]["nodes"]), 1)

    def test_the_example_flow_is_off_until_someone_turns_it_on(self):
        self.assertFalse(lannoc_flows.list_flows({})[0]["enabled"])

    def test_a_webhook_does_not_start_a_flow_that_is_off(self):
        f = flow("w", [node("h", "trigger_webhook"), node("c", "trigger_cron"), node("x", NOW), node("y", NOW)], [("h", "x", "ok"), ("c", "y", "ok")])
        s = {"v41Flows": [f]}
        key = lannoc_flow_webhooks.ensure_flow_webhook(s, "w")["secret"]
        r = lannoc_flow_webhooks.trigger_flow_webhook(s, {}, self.d, "w", key, {"ip": "192.0.2.9"})
        self.assertEqual([t["nodeId"] for t in r["trace"]], ["h", "x"])
        f["enabled"] = False
        with self.assertRaises(PermissionError):
            lannoc_flow_webhooks.trigger_flow_webhook(s, {}, self.d, "w", key, {})


class ForecastTests(unittest.TestCase):
    def test_costs_land_in_the_year_the_warranty_ends(self):
        y = time.localtime().tm_year
        def dev(i, **asset): return {"id": i, "label": i, "asset": asset}
        r = lannoc_replacement_forecast.build_tco_forecast({}, {"nodes": [dev("a", cost=900, warrantyEnd=f"{y + 1}-05-01"), dev("b", cost=100, warrantyEnd="2020-01-01"),
                                                   dev("c", cost=50), dev("d", cost=70, warrantyEnd=f"{y + 9}-01-01"), dev("e")]})
        self.assertEqual([x["eur"] for x in r["byYear"]], [100, 900, 0])
        self.assertEqual((r["total3YearEur"], r["assetCount"], r["undatedCount"], r["undatedEur"]), (1000, 4, 1, 50))


if __name__ == "__main__":
    unittest.main()
