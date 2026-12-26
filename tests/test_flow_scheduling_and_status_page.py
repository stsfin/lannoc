"""Flows that start by themselves: side by side, across a restart, one run per endpoint; what the status page tells, and flows
made from a description. Synthetic data only."""
import _paths  # noqa: F401
import datetime
import json
import re
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import lannoc_ai_flow_builder
import lannoc_ai_reports
import lannoc_flow_approvals
import lannoc_flow_engine
import lannoc_flow_scheduler
import lannoc_flows
import lannoc_map_query
import lannoc_secret_refs
import lannoc_status_page
import lannoc_maintenance as maintenance
import lannoc_rmm_agent as rmm
from lannoc_common import KeyedError
from test_flow_engine import NOW, FlowCase, flow, node

OFF = {"nodes": [{"id": "r", "label": "r", "ips": ["192.0.2.1"], "online": False}]}
CRON = [node("c", "trigger_cron", cron="* * * * *")]


def soon(check, sec=5.0):
    end = time.monotonic() + sec
    while not check() and time.monotonic() < end:
        time.sleep(0.01)
    return check()


class Case(FlowCase):
    def reset(self):
        super().reset()
        for part in lannoc_flow_scheduler._TRIG_STATE.values():
            part.clear()
        lannoc_flow_scheduler._SCHED_STATE["startedAt"] = 0.0

    def tick(self, flows, topo=None, saved=None, **kw):
        return lannoc_flow_scheduler.evaluate_scheduled_flows({"v41Flows": flows, **(saved or {})}, topo or {"nodes": []}, self.d, **kw)["triggered"]

    def next_hour(self):
        lannoc_flow_scheduler._SCHED_STATE["runTimestamps"].clear()


class SideBySideTests(Case):
    def test_a_flow_that_waits_holds_up_no_other_and_starts_once(self):
        go, started = threading.Event(), []
        self.addCleanup(go.set)

        def run(saved, topo, d, fid, **kw):
            started.append(fid)
            if fid == "slow":
                go.wait(10)
            return {"ok": True, "trace": []}
        flows = [flow("slow", CRON), flow("quick", CRON)]
        with mock.patch.object(lannoc_flow_scheduler, "execute_flow", run):
            t0 = time.monotonic()
            self.tick(flows, background=True)
            self.assertLess(time.monotonic() - t0, 3)
            self.assertTrue(soon(lambda: "quick" in started))
            self.next_hour()
            lannoc_flow_scheduler._TRIG_STATE["cronLast"].clear()
            self.tick(flows, background=True)
            self.assertTrue(soon(lambda: started.count("quick") == 2))
            self.assertEqual(started.count("slow"), 1, "it is still running")
            go.set()
            self.assertTrue(soon(lambda: not lannoc_flow_scheduler._RUNNING_FLOWS))
            self.next_hour()
            self.tick(flows, background=True)
            self.assertTrue(soon(lambda: started.count("slow") == 2), "the start that had to wait")
            self.assertTrue(soon(lambda: not lannoc_flow_scheduler._RUNNING_FLOWS))

    def test_a_fault_in_the_background_is_told(self):
        with mock.patch.object(lannoc_flow_scheduler, "execute_flow", side_effect=RuntimeError("synthetic fault")):
            self.tick([flow("bad", CRON)], background=True)
            self.assertTrue(soon(lambda: not lannoc_flow_scheduler._RUNNING_FLOWS))
        told = lannoc_flow_scheduler._SCHED_STATE["lastError"]  # the fault may come before the end of this round or after it
        self.tick([], background=True)
        self.assertIn("synthetic fault", told + lannoc_flow_scheduler._SCHED_STATE["lastError"])

    def test_a_flow_of_an_rmm_schedule_holds_up_nothing(self):
        go, started = threading.Event(), []
        self.addCleanup(go.set)
        sid = rmm.save_rmm_schedule(self.d, {"name": "syn", "target_type": "agent", "target_id": "syn", "run_type": "flow", "flow_id": "f", "interval_min": 5, "enabled": True})["schedule"]["id"]

        def due():
            st = rmm._load_state(self.d)
            for x in st["schedules"]:
                x["next_run_ts"] = 1
            rmm._save_state(self.d, st)
            t0 = time.monotonic()
            rmm.evaluate_due_rmm_schedules(self.d, run_flow_fn=lambda fid: started.append(fid) or go.wait(10) and {"ok": True}, flows_in_background=True)
            self.assertLess(time.monotonic() - t0, 3)
        due()
        self.assertTrue(soon(lambda: started == ["f"]))
        due()
        self.assertEqual(started, ["f"], "still running")
        go.set()

        def summary():
            return next(x for x in rmm._load_state(self.d)["schedules"] if x["id"] == sid).get("last_run_key")
        self.assertTrue(soon(lambda: summary() == "v90SchedFlowOk"))

    def test_an_rmm_schedule_tells_that_the_flow_failed(self):
        sid = rmm.save_rmm_schedule(self.d, {"name": "syn", "target_type": "agent", "target_id": "syn", "run_type": "flow", "flow_id": "f", "interval_min": 5, "enabled": True})["schedule"]["id"]
        res = rmm.run_rmm_schedule_now(self.d, sid, run_flow_fn=lambda fid: {"ok": True, "failed": "Restart: synthetic"})
        self.assertEqual((res["ok"], res.get("error_key")), (False, "v90SchedFlowFail"))


    def test_a_pause_of_a_day_lasts_a_day(self):
        lannoc_flow_scheduler._SCHED_STATE["runTimestamps"]["f"] = [time.time() - 7200]
        self.assertFalse(lannoc_flow_scheduler.check_circuit_breaker("f", 3, 86400)[0])
        self.assertTrue(lannoc_flow_scheduler.check_circuit_breaker("f", 3, 3600)[0])

    def test_a_flow_that_was_off_does_not_run_for_that_time(self):
        hour_ago = datetime.datetime.now() - datetime.timedelta(hours=1)
        f = flow("c", [node("c", "trigger_cron", cron=f"{hour_ago.minute} {hour_ago.hour} * * *")])
        lannoc_flow_scheduler._TRIG_STATE["cronLast"]["c:c"] = hour_ago - datetime.timedelta(minutes=5)
        self.tick([{**f, "enabled": False}])
        self.assertEqual(self.tick([f]), [])
        lannoc_flow_scheduler._TRIG_STATE["cronLast"]["c:c"] = hour_ago - datetime.timedelta(days=2)
        self.assertEqual(len(self.tick([f])), 1, "after a long gap the last three hours count, not the first")


class RestartTests(Case):
    def restart(self):
        self.reset()
        lannoc_flow_scheduler.load_trigger_state(self.d)

    def test_an_outage_from_before_a_restart_is_not_new(self):
        f = flow("o", [node("t", "trigger_offline", target="192.0.2.1", offlineMin=0)])
        self.assertEqual(len(self.tick([f], OFF)), 1)
        self.restart()
        self.next_hour()
        self.assertEqual(self.tick([f], OFF), [])
        self.assertEqual(self.tick([f], {"nodes": [{**OFF["nodes"][0], "online": None}]}), [], "not scanned yet")
        self.assertEqual(self.tick([f], OFF), [])
        self.tick([f], {"nodes": [{**OFF["nodes"][0], "online": True}]})
        self.assertEqual(len(self.tick([f], OFF)), 1, "a new outage")

    def test_the_limit_and_a_waiting_start_survive(self):
        f = flow("o", [node("t", "trigger_offline", target="192.0.2.1", offlineMin=0)])
        lannoc_flow_scheduler.record_circuit_run("o")
        self.assertEqual(self.tick([f], OFF), [])
        self.restart()
        self.assertEqual(self.tick([f], OFF), [], "the pause goes on")
        self.next_hour()
        self.assertEqual(len(self.tick([f], OFF)), 1)

    def test_a_schedule_runs_once_in_its_minute(self):
        self.assertEqual(len(self.tick([flow("c", CRON)])), 1)
        before = datetime.datetime.now().minute
        self.restart()
        self.next_hour()
        got = self.tick([flow("c", CRON)])
        if datetime.datetime.now().minute == before:
            self.assertEqual(got, [])

    def test_a_damaged_file_stops_nothing(self):
        (self.d / lannoc_flow_scheduler._TRIGGER_FILE).write_text('{"active": 5, "cronLast": {"x": "?"}, "runTimestamps": {"f": "x"}, "waiting": []}', encoding="utf-8")
        self.restart()
        self.assertEqual(len(self.tick([flow("c", CRON)])), 1)

    def test_endpoints_get_time_to_report_after_a_start(self):
        f = flow("e", [node("t", "trigger_rmm_endpoint", condition="agent_offline")])
        with mock.patch.object(rmm, "list_rmm_agents", return_value={"agents": [{"agent_id": "a", "hostname": "syn-a", "online": False}]}):
            lannoc_flow_scheduler._SCHED_STATE["startedAt"] = time.time()
            self.assertEqual(self.tick([f]), [])
            lannoc_flow_scheduler._SCHED_STATE["startedAt"] = time.time() - 3600
            self.assertEqual(len(self.tick([f])), 1)

    def test_a_ups_that_does_not_answer_is_not_a_full_one(self):
        import lannoc_ups
        f = flow("u", [node("t", "trigger_ups_battery", target="192.0.2.9", thresholdPct=20)])
        got = []
        for charge in (10, None, 10):
            self.next_hour()
            with mock.patch.object(lannoc_ups, "fetch_nut_ups", return_value={"chargePct": charge}):
                got.append(len(self.tick([f])))
        self.assertEqual(got, [1, 0, 0])


class AnyOneTests(Case):
    def test_every_endpoint_gets_its_own_run(self):
        f = flow("e", [node("t", "trigger_rmm_endpoint", condition="agent_offline")])
        down = set()

        def agents(d):
            return {"agents": [{"agent_id": a, "hostname": f"syn-{a}", "online": a not in down} for a in "abc"]}

        def ran():
            self.next_hour()
            with mock.patch.object(rmm, "list_rmm_agents", agents), mock.patch.object(lannoc_flow_scheduler, "execute_flow", return_value={"trace": []}) as ex:
                self.tick([f])
            return [c.kwargs["initial_ctx"]["agent.id"] for c in ex.call_args_list]
        down.add("a")
        self.assertEqual(ran(), ["a"])
        self.assertEqual(ran(), [])
        down.add("b")
        self.assertEqual(ran(), ["b"], "a second one while the first is still down")
        down.clear()
        self.assertEqual(ran(), [])
        down.update("abc")
        self.assertEqual([ran(), ran()], [["a"], ["b"]], "one after another, as the limit allows")
        down.discard("c")
        self.assertEqual(ran(), [], "c is back before its turn")

    def test_a_second_certificate_is_told(self):
        f = flow("s", [node("t", "trigger_ssl_expiry", daysLeft=14)])

        def run(*days):
            self.next_hour()
            certs = [{"target": f"{n}.example", "daysLeft": d} for n, d in zip("ab", days)]
            with mock.patch.object(lannoc_flow_scheduler, "execute_flow", return_value={"trace": []}) as ex:
                self.tick([f], saved={"trackedDomainsCerts": certs})
            return [c.kwargs["initial_ctx"]["node.label"] for c in ex.call_args_list]
        self.assertEqual([run(5, 90), run(5, 90), run(5, 9), run(4, 8)], [["a.example"], [], ["b.example"], []])

    def test_more_than_twenty_events_at_once(self):
        f = flow("w", [node("t", "trigger_win_event", eventId="7")])
        events = [{"agent_id": "a", "ts": str(i), "event_id": "7", "hostname": "syn"} for i in range(200)]
        with mock.patch.object(rmm, "query_agent_events", side_effect=lambda d, limit=100, **kw: {"events": events[:limit]}):
            self.tick([f])
            events[:0] = [{"agent_id": "a", "ts": f"n{i}", "event_id": "7", "hostname": "syn"} for i in range(30)]
            self.assertEqual(len(self.tick([f])), 1)
            self.assertIn("30", lannoc_flow_scheduler._SCHED_STATE["recentEvents"][0]["reason"], "it says how many")
            for n in range(12):
                events[:0] = [{"agent_id": "a", "ts": f"{n}-{i}", "event_id": "7"} for i in range(100)]
                self.tick([f])
        self.assertLessEqual(len(lannoc_flow_scheduler._TRIG_STATE["seenEvents"]["w:t"]), 1000)


class SubflowTests(Case):
    def parent(self, *sub):
        flows = [flow("sub", list(sub), [("s", sub[1]["id"], "ok")]), flow("par", [node("p", "act_subflow", flowId="sub"), node("z", NOW)], [("p", "z", "ok")])]
        return self.run_flow(flows, "par")[1]

    def test_a_failed_step_fails_the_block(self):
        t = self.parent(node("s", "trigger_webhook"), node("u", "no_such_block", "Mystery"))
        self.assertEqual((t["p"]["branch"], "z" in t), ("fail", False))
        self.assertIn("Mystery", t["p"]["detail"])

    def test_a_check_that_says_no_does_not(self):
        t = self.parent(node("s", "trigger_webhook"), node("i", "logic_if", field="prev.output", op="==", value="never"))
        self.assertEqual((t["p"]["branch"], "z" in t), ("ok", True))

    def test_no_problems_is_an_answer(self):
        with mock.patch.object(rmm, "list_rmm_agents", return_value={"agents": []}):
            self.run_flow([flow("f", [node("p", "pull_rmm")])], "f")
        self.assertEqual(lannoc_flows.list_flow_history(self.d)[0]["status"], "ok")


class ApprovalOffTests(Case):
    def ask(self, **ctx):
        f = flow("a", [node("g", "logic_approval"), node("y", NOW)], [("g", "y", "ok")])
        self.run_flow([f], "a", initial_ctx=ctx)
        return f | {"enabled": False}, lannoc_flow_approvals.list_approvals(self.d)[0]["id"]

    def test_yes_does_not_start_a_flow_that_was_turned_off(self):
        f, aid = self.ask(**{"trigger.reason": "synthetic"})
        with self.assertRaises(KeyedError) as cm:
            lannoc_flow_approvals.check_approval_flow({"v41Flows": [f]}, self.d, aid, "approve")
        self.assertEqual(cm.exception.refusal()["error_key"], "errFlowOff")
        self.assertEqual(lannoc_flow_approvals.list_approvals(self.d)[0]["status"], "pending")
        lannoc_flow_approvals.check_approval_flow({"v41Flows": [f]}, self.d, aid, "deny")

    def test_one_that_was_run_by_hand_goes_on(self):
        f, aid = self.ask()
        lannoc_flow_approvals.check_approval_flow({"v41Flows": [f]}, self.d, aid, "approve")

    def test_a_long_job_is_answered_before_it_ends(self):
        go = threading.Event()
        self.addCleanup(go.set)
        self.assertIsNone(lannoc_flow_engine.result_within(0.05, lambda: go.wait(10)))
        self.assertEqual(lannoc_flow_engine.result_within(5, lambda: "done"), "done")
        with self.assertRaises(PermissionError):
            lannoc_flow_engine.result_within(5, mock.Mock(side_effect=PermissionError("no")))


class StatusPageTests(Case):
    NODES = [{"id": "gw", "label": "Gateway", "online": True, "ips": ["192.0.2.1"], "room": "Hall"},
             {"id": "cam", "label": "Bedroom camera", "online": True, "ips": ["192.0.2.50"], "room": "Bedroom"}]

    def page(self, nodes=None, **cfg):
        return lannoc_status_page.build_status_page_html({"statusPage": cfg}, {"nodes": self.NODES if nodes is None else nodes}, self.d)

    def test_maintenance_of_hidden_devices_stays_hidden(self):
        for target in ("Bedroom camera", "192.0.2.50", "Bedroom", "Not on the map", "Gateway", "192.0.2.1", "*"):
            maintenance.add_ops_advisor_window(self.d, {"target": target, "reason": f"why-{target}", "start": "2020-01-01T00:00", "end": "2099-01-01T00:00"})
        page = self.page(excludeIds=["cam"])
        self.assertEqual(sorted(re.findall(r"why-([^<]*)<", page)), ["*", "192.0.2.1", "Gateway"])
        self.assertNotIn("Bedroom", page)
        self.assertNotIn("<span>192.0.2.1", page, "addresses are not shown")
        self.assertIn("<span>192.0.2.1", self.page(excludeIds=["cam"], showIps=True))

    def test_nothing_checked_is_not_operational(self):
        unknown = [{k: v for k, v in n.items() if k != "online"} for n in self.NODES]
        for nodes in (unknown, []):
            page = self.page(nodes)
            self.assertNotIn("All Systems Operational", page.split("<script")[0])
            self.assertIn('data-state="unknown"', page)
        self.assertIn("All Systems Operational", self.page().split("<script")[0])
        self.assertIn("All Systems Operational", self.page(filterMode="offline_only").split("<script")[0], "nothing is offline")


class DescriptionTests(Case):
    def build(self, prompt, answer=""):
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=(json.dumps(answer) if answer else "", "synthetic")) as llm:
            res = lannoc_ai_flow_builder.generate_flow_from_prompt({}, prompt)
        self.asked = llm.call_args.args[1]
        return res["flow"], res["source"]

    def types(self, prompt):
        return [n["type"] for n in self.build(prompt)[0]["nodes"]]

    def test_whole_words_count(self):
        for prompt, want in (
            ("When backups fail, open a ticket", ["trigger_webhook", "act_ticket"]),
            ("If the UPS battery is low send an alert", ["trigger_ups_battery", "notify_alert"]),
            ("when the NAS goes offline, restart its smart plug and open a ticket", ["trigger_offline", "act_plug", "act_ticket"]),
            ("when the home server is down let AI analyze it", ["trigger_offline", "act_ai_analyze"]),
            ("at 7 wake the NAS", ["trigger_cron", "act_wol"]),
            ("kun akku on vähissä, tee tiketti", ["trigger_ups_battery", "act_ticket"]),
            ("kun laite 192.0.2.7 ei vastaa, käynnistä se uudelleen", ["trigger_offline", "act_plug"]),
            ("kun NAS ei vastaa, käynnistä sen pistorasia uudelleen ja tee tiketti", ["trigger_offline", "act_plug", "act_ticket"]),
            ("joka aamu klo 7 käynnistä NAS", ["trigger_cron", "act_wol"]),
            ("ilmoita laite, joka on alhaalla", ["trigger_offline", "notify_alert"]),
            ("whenever the NAS is down between 22:00 and 06:00 alert me", ["trigger_offline", "notify_alert"]),
            ("every sunday at 23:45 restart docker", ["trigger_cron", "act_docker"]),
        ):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.types(prompt), want)

    def test_it_is_off_and_has_no_made_up_values(self):
        fl, _ = self.build("when the NAS goes offline restart its plug")
        self.assertFalse(fl["enabled"])
        self.assertEqual((fl["nodes"][0]["cfg"]["target"], fl["nodes"][1]["cfg"]["plug"]), ("", ""))
        self.assertEqual(self.build("when 192.0.2.7 goes offline alert me")[0]["nodes"][0]["cfg"]["target"], "192.0.2.7")
        model = {"name": "x", "enabled": True, "nodes": [{"id": "a", "type": "trigger_offline", "cfg": {"target": "192.168.0.1"}},
                                                         {"id": "b", "type": "logic_http_check", "cfg": {"url": "http://192.0.2.7/"}}], "edges": []}
        fl, src = self.build("when the NAS is down check 192.0.2.7", model)
        self.assertEqual((src, fl["enabled"], [n["cfg"] for n in fl["nodes"]]), ("synthetic", False, [{"target": ""}, {"url": "http://192.0.2.7/"}]))

    def test_a_block_that_does_not_exist_is_refused(self):
        fl, src = self.build("when the NAS goes offline open a ticket", {"name": "x", "nodes": [{"id": "a", "type": "trigger_magic"}], "edges": []})
        self.assertEqual((src, [n["type"] for n in fl["nodes"]]), ("fallback_invalid_answer", ["trigger_offline", "act_ticket"]))

    def test_the_model_knows_every_block_of_the_page(self):
        js = (Path(lannoc_flow_engine.__file__).parent / "lannoc-flow-blocks.js").read_text(encoding="utf-8")
        page = dict(re.findall(r'\{ type: "([a-z_]+)", icon: .*?, cfg: (\{.*\}) \},', js))
        self.assertGreater(len(page), 40)
        self.assertEqual(set(lannoc_ai_flow_builder.FLOW_BLOCKS), set(page))
        for kind, cfg in page.items():
            self.assertEqual(set(lannoc_ai_flow_builder.FLOW_BLOCKS[kind]) - set(re.findall(r"[{,] (\w+): ", cfg)), set(), kind)
        self.build("x")
        self.assertEqual([k for k in page if k not in self.asked], [])
        self.assertIn("blockId", self.asked)


class RealModelAnswerTests(FlowCase):
    """What a real 9B model answered on 2026-12-24, with synthetic names."""

    def build(self, prompt, *answers):
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", side_effect=[(json.dumps(a) if isinstance(a, dict) else a, "synthetic") for a in answers]) as llm:
            res = lannoc_ai_flow_builder.generate_flow_from_prompt({}, prompt)
        return res["source"], res["flow"]["nodes"], llm

    @staticmethod
    def answer(*nodes):
        return {"name": "x", "nodes": [{"id": f"n{i}", "type": t, "cfg": c} for i, (t, c) in enumerate(nodes)], "edges": []}

    def test_an_invented_block_name_gets_a_second_try(self):
        bad = self.answer(("trigger_offline", {"target": "nas"}), ("act_rmm_open_ticket", {}))
        good = self.answer(("trigger_offline", {"target": "nas"}), ("act_plug", {"plug": "nas_smart_plug", "offSec": 0}), ("logic_delay", {"delaySec": 60}), ("act_ticket", {}))
        src, nodes, llm = self.build("When the NAS is offline, power cycle its plug, wait 60 seconds and open a ticket", bad, good)
        self.assertEqual((src, [n["type"] for n in nodes]), ("synthetic", ["trigger_offline", "act_plug", "logic_delay", "act_ticket"]))
        self.assertIn("act_rmm_open_ticket", llm.call_args_list[1].args[2])
        self.assertEqual((nodes[0]["cfg"]["target"], nodes[1]["cfg"]), ("nas", {"plug": "", "offSec": 10}))
        self.assertEqual(self.build("When the NAS is offline open a ticket", bad, bad)[0], "fallback_invalid_answer")
        self.assertEqual(self.build("When the NAS is offline open a ticket", "Sorry, no.", ""), ("fallback_invalid_answer", mock.ANY, mock.ANY))

    def test_names_that_nobody_said_stay_empty(self):
        src, nodes, llm = self.build("Every weekday at 7:30 wake syn-desk, run updates and mail ops@syn.test", self.answer(
            ("trigger_cron", {"cron": "30 7 * * 1-5"}), ("act_wol", {"mac": "syn-desk-mac-address"}), ("act_ansible", {"playbook": "updates.yml", "limit": "all_hosts"}),
            ("act_email", {"to": "ops@syn.test", "subject": "Done"}), ("act_email", {"to": "user@example.com"}), ("act_bash_ssh", {"host": "syn-desk", "user": "root", "script": "uptime"})))
        self.assertEqual([n["cfg"] for n in nodes[1:]], [{"mac": ""}, {"playbook": "updates.yml", "limit": ""}, {"to": "ops@syn.test", "subject": "Done"}, {"to": ""},
                                                         {"host": "syn-desk", "user": "", "script": "uptime"}])
        self.assertEqual(llm.call_count, 1)

    def test_a_condition_that_does_not_exist_is_not_taken(self):
        src, nodes, _ = self.build("When a backup fails open a ticket", self.answer(("trigger_rmm_endpoint", {"condition": "backup_fail"}), ("act_ticket", {})),
                                   self.answer(("trigger_webhook", {}), ("act_ticket", {})))
        self.assertEqual((src, nodes[0]["type"]), ("synthetic", "trigger_webhook"))

    def test_a_model_that_is_loaded_first_gets_the_time(self):
        with mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=("WARN x", "synthetic")) as llm:
            lannoc_ai_reports.ai_triage_for_flow({}, "x")
        self.assertGreaterEqual(llm.call_args.kwargs["timeout"], 60)


class SmallerTests(Case):
    def test_an_ai_step_without_a_model_decides_nothing(self):
        with mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=("", "fallback_disabled")):
            for mode in ("triage", "extract", "summarize"):
                r = lannoc_ai_reports.ai_triage_for_flow({}, "error: synthetic", mode=mode)
                self.assertEqual((r["ok"], r["branch"], r["severity"]), (False, "fail", "unknown"))

    def test_severity_words(self):
        for answer, want in (("This is not critical, ignore it.", "ignore"), ("CRITICAL: disk", "critical"), ("Not critical.", "warn"),
                             ("Severity: WARN. It could become critical.", "warn"), ("[IGNORE] fine", "ignore"), ("Non-critical warning", "warn")):
            with self.subTest(answer=answer), mock.patch.object(lannoc_ai_reports, "_call_local_llm", return_value=(answer, "synthetic")):
                self.assertEqual(lannoc_ai_reports.ai_triage_for_flow({}, "x")["severity"], want)

    def test_a_plug_stays_off_as_long_as_asked(self):
        import lannoc_smart_plugs as plugs
        for asked, want in ((120, 120), (600, 600), (5, 5)):
            with mock.patch.object(plugs, "_cycle_shelly", return_value={"ok": True}) as cycle:
                _, t = self.run_flow([flow("p", [node("p", "act_plug", target="192.0.2.3", offSec=asked)])], "p")
            self.assertEqual((cycle.call_args.args[1], t["p"]["branch"]), (want, "ok"))
        _, t = self.run_flow([flow("p", [node("p", "act_plug", target="192.0.2.3", offSec=86400)])], "p")
        self.assertEqual(t["p"]["branch"], "fail", "too long is said, not shortened")

    def test_finnish_map_search(self):
        topo = {"nodes": [{"id": "1", "label": "Synthetic A", "category": "camera"}, {"id": "2", "label": "Synthetic B", "category": "printer"}]}
        with mock.patch.object(lannoc_map_query, "_call_local_llm", return_value=("", "")):
            self.assertEqual([lannoc_map_query.ai_nl_map_query({}, topo, q)["matchedIds"] for q in ("näytä kamerat", "tulostin")], [["1"], ["2"]])

    def test_the_vault_token_follows_no_redirect(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        seen = []

        class Vault(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers.get("X-Vault-Token")))
                self.send_response(302 if self.path != "/other" else 200)
                self.send_header("Location", "/other")
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), Vault)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        saved = {"v43Secrets": {"vaultEnabled": True, "vaultUrl": f"http://127.0.0.1:{srv.server_port}", "vaultToken": "syn"}}
        self.assertIsNone(lannoc_secret_refs.resolve_secret_ref("${VAULT:a#b}", saved)[0])
        self.assertEqual([p for p, _ in seen], ["/v1/secret/data/a"])


if __name__ == "__main__":
    unittest.main()
