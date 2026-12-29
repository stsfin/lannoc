"""What a check-in, a command result, a bulk action, a support request and the event search do when something is odd: broken
numbers, answers sent twice or never, many endpoints, a slow maker's site, guesses at the PIN. On a real server with
made-up endpoints."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
from unittest import mock

import test_rmm_enroll_and_dispatch_routes as flow

R = flow.R
HOUR_AGO = "2026-01-01T00:00:00Z"


class RmmCheckInAndBulkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.x = flow.RmmEnrollAndDispatchRouteTests("test_route_tables")  # its server and helpers, not its tests
        cls.x.setUpClass()
        cls.dir = cls.x.sm.DATA_DIR
        import z9_rmm_agent
        cls.rmm = z9_rmm_agent

    @classmethod
    def tearDownClass(cls) -> None:
        cls.x.tearDownClass()

    def state(self) -> dict:
        return self.rmm._load_state(self.dir)

    def change(self, change) -> None:
        with self.rmm._STATE_LOCK:
            st = self.state()
            change(st)
            self.rmm._save_state(self.dir, st)

    def check_in(self, token: str, **more) -> dict:
        st, res = self.x.agent("telemetry", {"os": "windows", "agent_version": "5.28.1", "cpu_pct": 5, **more}, token)
        self.assertEqual(st, 200, res)
        return res

    def script(self, aid: str) -> str:
        st, res = self.x.op("POST", "dispatch", {"agent_id": aid, "script": "x", "shell": "powershell"}, step_up=self.x.step_up_token())
        self.assertEqual(st, 200, res)
        return res["command"]["cmd_id"]

    def bulk(self, **body) -> tuple[int, dict]:
        return self.x.op("POST", "bulk-action", body, step_up=self.x.step_up_token())

    # --- check-in ---

    def test_odd_values_do_not_stop_a_check_in_or_break_the_list(self) -> None:
        _, tok = self.x.enroll("SYN-ODD")
        for key, value in (("cpu_pct", "abc"), ("cpu_pct", float("nan")), ("load_1m", float("inf")), ("pending_updates", "x"), ("disks", "x"),
                           ("critical_events", 5), ("event_logs", {"a": 1}), ("services", 7)):
            self.check_in(tok, **{key: value})
        text = json.dumps(self.x.op("GET", "list")[1])
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)

    def test_the_warranty_question_does_not_hold_up_the_list(self) -> None:
        import z9_hardware_warranty
        aid, tok = self.x.enroll("SYN-WARRANTY")
        asked, go_on = threading.Event(), threading.Event()

        def slow(*_a, **_k):
            asked.set()
            go_on.wait(20)
            return {"ok": True, "item": {"warranty_end": "2030-01-01"}}

        with mock.patch.object(z9_hardware_warranty, "lookup_hardware_warranty", slow):
            self.check_in(tok, manufacturer="HP", serial_number="SYN123")
            self.assertTrue(asked.wait(10))
            self.assertEqual(self.x.op("GET", "list")[0], 200)  # would wait for go_on
            go_on.set()
            for _ in range(100):
                if (self.state()["agents"][aid].get("warranty") or {}).get("warranty_end"):
                    break
                time.sleep(0.05)
        self.assertEqual(self.state()["agents"][aid]["warranty"]["warranty_end"], "2030-01-01")

    def test_one_failing_step_does_not_stop_the_others(self) -> None:
        import z9_endpoint_rules
        import z9_quick_jobs
        import z9_security_ops
        _, tok = self.x.enroll("SYN-STEPS")
        with mock.patch.object(z9_security_ops, "record_device_snapshot_and_diff", side_effect=ZeroDivisionError), \
                mock.patch.object(z9_quick_jobs, "flush_offline_quick_jobs", side_effect=ZeroDivisionError) as jobs, \
                mock.patch.object(z9_endpoint_rules, "apply_rules_at_check_in") as rules, mock.patch.object(sys, "stderr"):
            self.check_in(tok)
        self.assertTrue(jobs.called and rules.called)

    def test_a_forced_update_of_a_new_agent_is_not_kept_for_later(self) -> None:
        aid, tok = self.x.enroll("SYN-FORCE")
        binaries = {"windows-x86_64": {"url": "http://127.0.0.1/a", "sha256": "a" * 64}}
        self.change(lambda st: st["auto_update"].update(enabled=False, target_version="5.28.1", binaries=binaries))
        self.assertEqual(self.bulk(action="force_update", agent_ids=[aid])[0], 200)
        self.check_in(tok)
        self.change(lambda st: st["auto_update"].update(target_version="5.99.0"))
        self.assertFalse(self.check_in(tok).get("update"))

    def test_an_uninstall_is_sent_again_until_the_endpoint_is_quiet(self) -> None:
        aid, tok = self.x.enroll("SYN-GONE")
        self.check_in(tok, event_logs=[{"log": "System", "event_id": "1"}])
        self.assertEqual(self.x.op("GET", f"events?agent_id={aid}")[1]["total"], 1)
        st, res = self.x.op("POST", "revoke", {"agent_id": aid, "delete": True, "uninstall": True})
        self.assertEqual(st, 200, res)
        for _ in range(2):  # the first answer may have got lost
            self.assertIn("uninstall", json.dumps(self.check_in(tok)))
        self.assertIn(aid, [a["agent_id"] for a in self.x.op("GET", "list")[1]["agents"]])
        self.change(lambda s: s["agents"][aid].update(last_seen_ts=time.time() - 200))
        self.assertNotIn(aid, [a["agent_id"] for a in self.x.op("GET", "list")[1]["agents"]])
        self.assertEqual(self.x.agent("telemetry", {}, tok)[0], 401)
        self.assertFalse((self.dir / "rmm_event_logs" / f"{aid}.json").exists())

    # --- commands ---

    def test_a_command_that_only_sent_some_output_ends_too(self) -> None:
        aid, tok = self.x.enroll("SYN-HANG")
        cid = self.script(aid)
        self.check_in(tok)
        self.x.agent("command-chunk", {"cmd_id": cid, "stdout_chunk": "a"}, tok)
        self.assertEqual(self.state()["commands"][cid]["status"], "running")
        self.x.op("GET", "list")
        self.assertEqual(self.state()["commands"][cid]["status"], "running")
        self.change(lambda st: st["commands"][cid].update(dispatched_at=HOUR_AGO))
        self.x.op("GET", "list")
        self.assertEqual(self.state()["commands"][cid]["status"], "timed_out")
        # the agent was only slow: what it says still counts
        self.assertEqual(self.x.agent("command-result", {"cmd_id": cid, "exit_code": 0, "stdout": "late"}, tok)[0], 200)
        self.assertEqual(self.state()["commands"][cid]["status"], "completed")

    def test_a_result_counts_once_and_keeps_its_end(self) -> None:
        aid, tok = self.x.enroll("SYN-TWICE")
        cid = self.script(aid)
        self.check_in(tok)
        self.assertEqual(self.x.agent("command-result", {"cmd_id": cid, "exit_code": 0, "stdout": "y" * 40000 + "THE END"}, tok)[0], 200)
        self.assertEqual(self.x.agent("command-result", {"cmd_id": cid, "exit_code": 1, "stdout": "again"}, tok)[0], 200)
        cmd = self.state()["commands"][cid]
        self.assertEqual((cmd["status"], cmd["exit_code"], len(cmd["stdout"])), ("completed", 0, 32000))
        self.assertTrue(cmd["stdout"].startswith("[…]") and cmd["stdout"].endswith("THE END"))

    # --- bulk ---

    def test_bulk_says_what_it_skipped(self) -> None:
        win, _ = self.x.enroll("SYN-WIN")
        lin, _ = self.x.enroll("syn-lin", "linux")
        for rolling in (False, True):
            st, res = self.bulk(action="script", agent_ids=[win, lin], script="echo", shell="bash", rolling=rolling)
            self.assertEqual((st, res["count"], [(s["agent_id"], s["error_key"]) for s in res["skipped"]]), (200, 1, [(win, "bulkErrShellOs")]), res)
        st, res = self.bulk(action="script", agent_ids=[win], script="echo", shell="bash")
        self.assertEqual((st, res["error_key"]), (400, "bulkErrShellOs"))
        st, res = self.bulk(action="assign_location", agent_ids=[lin], customer_id="cust_nope", customer_name="Made up")
        self.assertEqual((st, res["error_key"]), (400, "commonErrGone"))
        self.assertNotEqual(self.state()["agents"][lin].get("customer_name"), "Made up")
        st, res = self.bulk(action="assign_location", agent_ids=[lin, "agt_none"], site="S")
        self.assertEqual((st, res["count"], res["skipped"][0]["error_key"]), (200, 1, "commonErrAgentNotFound"))

    def test_bulk_changes_and_logs_only_what_was_chosen(self) -> None:
        from unittest import mock as m
        import z9_rmm_bulk_actions as B
        aid, _ = self.x.enroll("SYN-PART")
        self.change(lambda st: st["agents"][aid].update({"customer_id": "syn-keep", "customer_name": "Synthetic Keep", "site": "Old"}))
        with m.patch.object(B, "_append_audit") as log:
            self.assertEqual(self.bulk(action="assign_location", agent_ids=[aid], site="New")[1]["count"], 1)
        ag = self.state()["agents"][aid]
        self.assertEqual((ag["customer_id"], ag["customer_name"], ag["site"]), ("syn-keep", "Synthetic Keep", "New"))
        entry = log.call_args.args[1]
        self.assertEqual((entry["site"], "customer" in entry), ("New", False))

    def test_bulk_takes_all_endpoints_or_says_it_does_not(self) -> None:
        aid, _ = self.x.enroll("SYN-MANY")
        ids = [f"agt_syn{i}" for i in range(130)]
        self.change(lambda st: st["agents"].update({i: {**st["agents"][aid], "agent_id": i, "token_hash": i} for i in ids}))
        self.assertEqual(self.bulk(action="assign_location", agent_ids=ids, site="S")[1]["count"], 130)
        st, res = self.bulk(action="assign_location", agent_ids=[f"a{i}" for i in range(501)], site="S")
        self.assertEqual((st, res["error_key"], res["error_params"]), (400, "bulkErrMax", {"n": 500}))
        self.assertEqual(self.bulk(action="script", agent_ids=5, script="x")[1]["error_key"], "epErrNoTargets")
        self.change(lambda st: [st["agents"].pop(i) for i in ids])

    def test_a_bulk_restart_needs_a_way_to_confirm_it(self) -> None:
        aid, _ = self.x.enroll("SYN-RESTART")
        self.assertEqual(self.x.op("POST", "bulk-action", {"action": "reboot", "agent_ids": [aid]})[1]["error_key"], "commonStepUpNeeded")
        with mock.patch.object(self.x.sm, "_step_up_available", return_value=False):
            for path, body in (("reboot", {"agent_id": aid}), ("bulk-action", {"action": "reboot", "agent_ids": [aid]})):
                st, res = self.x.op("POST", path, body)
                self.assertEqual((st, res.get("error_key")), (403, "authSetupRequired"), path)

    def test_the_pin_cannot_be_guessed_at_the_step_up(self) -> None:
        self.addCleanup(self.x.sm._auth_throttle._state.clear)
        answers = [self.x.op("POST", "step-up", {"pin": f"guess-{i}"}) for i in range(8)]
        self.assertEqual([a[1].get("error_key") for a in answers][:5], ["acctWrongPassword"] * 5)
        self.assertIn("authTooManyAttempts", [a[1].get("error_key") for a in answers[5:]])
        state = self.x.sm._auth_throttle._state  # the first lock lasts two seconds, which a busy computer can use up
        state.update({k: (n, until + 60) for k, (n, until) in state.items()})
        self.assertEqual(self.x.op("POST", "step-up", {"pin": flow.PIN})[1].get("error_key"), "authTooManyAttempts")

    def test_the_page_never_sends_the_answer_of_the_question_as_its_token(self) -> None:
        """ensureRmmStepUp() says yes or no; rmmHeaders() holds the token. The bulk bar once sent the word "true"."""
        from pathlib import Path
        ask = Path(flow.ROOT, "modules", "security", "z9-step-up.js").read_text(encoding="utf-8")
        self.assertIn("return true", ask)
        for p in Path(flow.ROOT, "modules").rglob("*.js"):
            self.assertNotRegex(p.read_text(encoding="utf-8"), r"(?i)tok\w* = await (window\.)?(ensureRmmStepUp|Z9StepUp\.ensure)", p.name)

    # --- support request ---

    def test_support_requests_are_limited(self) -> None:
        old, old_tok = self.x.enroll("SYN-HELP")
        new, tok = self.x.enroll("SYN-HELP")
        self.check_in(tok, hostname="SYN-HELP")
        # Unauthenticated support request is refused (401)
        self.assertEqual(self.x.raw("POST", R + "support-request", {"hostname": "syn-help", "message": "unauth"})[0], 401)
        hdrs = {"Authorization": f"Bearer {tok}"}
        ask = [self.x.raw("POST", R + "support-request", {"message": f"m{i}"}, hdrs)[:2] for i in range(7)]
        self.assertEqual([a[0] for a in ask], [200] * 5 + [429] * 2)
        self.assertEqual(ask[-1][1]["error_key"], "authTooManyAttempts")
        self.assertNotIn(new, json.dumps(ask))
        agents = self.state()["agents"]
        self.assertEqual((len(agents[new].get("alerts") or []) > 0, agents[old].get("alerts") or []), (True, []), "the authenticated agent gets the alert")
        self.change(lambda st: st["agents"][old].update(revoked=True))
        self.assertEqual(self.x.raw("POST", R + "support-request", {"message": "m"}, {"Authorization": f"Bearer {old_tok}"})[0], 401)

    # --- events ---

    def test_the_newest_events_of_all_endpoints_come_first(self) -> None:
        one, tok1 = self.x.enroll("SYN-EV1")
        two, tok2 = self.x.enroll("SYN-EV2")
        ev = {"log": "System", "level": "Error", "event_id": "9"}
        self.check_in(tok1, event_logs=[{**ev, "time": "2026-12-01T00:00:00Z", "message": "old"}] * 120)
        self.check_in(tok2, event_logs=[{**ev, "time": "2026-12-23T00:00:00Z", "message": "new"}])
        self.check_in(tok2)  # the log only comes every couple of minutes
        self.assertEqual(self.x.op("GET", "events?event_id=9")[1]["events"][0]["message"], "new")
        res = self.rmm.query_agent_events(self.dir, event_id="9", limit=5, only_agents={one})
        self.assertEqual(({e["agent_id"] for e in res["events"]}, res["total"]), ({one}, 120))
        self.assertEqual(self.x.op("GET", f"events?agent_id={two}")[1]["total"], 1)
        self.assertNotIn("new", json.dumps(self.state()["agents"][two]), "the store is written at every check-in")

    def test_an_old_error_does_not_start_a_flow_or_a_rule_again(self) -> None:
        """An agent that sends no event log repeats its short list of errors at every check-in."""
        import z9_flow_scheduler
        aid, tok = self.x.enroll("SYN-OLD")
        line = "7034: Service Control Manager - The Syn service ended."
        config = {"agentId": aid, "eventId": "7034", "logName": "System"}

        def flow_starts() -> bool:
            return bool(z9_flow_scheduler._flow_trigger_reason({}, {}, self.dir, "syn-flow", "n1", "trigger_win_event", config,
                                                               datetime.datetime.now(), True, {})[0])

        def ids(want_id: str) -> list[str]:
            return [e["event_id"] for e in self.rmm.query_agent_events(self.dir, agent_id=aid, event_id=want_id)["events"]]

        self.check_in(tok, critical_events=[line])
        first = self.rmm.query_agent_events(self.dir, agent_id=aid)["events"]
        flow_starts()  # learns what is there already
        self.change(lambda st: st["agents"][aid]["telemetry"].update(reported_at="2030-01-01T00:00:00Z"))
        self.assertEqual(self.rmm.query_agent_events(self.dir, agent_id=aid)["events"], first)
        self.assertEqual((first[0]["time"], first[0]["source"], ids("7034"), ids("703")), ("", "Service Control Manager", ["7034"], []))
        self.assertFalse(flow_starts())
        self.check_in(tok, critical_events=["7034: Service Control Manager - Another service ended.", line])
        self.assertTrue(flow_starts())
        self.assertFalse(flow_starts())

    def test_the_live_stream_ends_and_goes_on_where_it_stopped(self) -> None:
        _, tok = self.x.enroll("SYN-LIVE")
        self.check_in(tok)

        def read(**headers) -> str:
            req = urllib.request.Request(self.x.base + R + "events?stream=1", headers={"X-Z9-Token": self.x.token, **headers})
            with urllib.request.urlopen(req, timeout=10) as r:  # an open connection would end in a timeout
                return r.read().decode()

        last = [ln[4:] for ln in read().splitlines() if ln.startswith("id: ")][-1]
        self.check_in(tok)
        again = [int(ln[4:]) for ln in read(**{"Last-Event-ID": last}).splitlines() if ln.startswith("id: ")]
        self.assertTrue(again and min(again) > int(last), again)
        self.assertIn("id: ", read(**{"Last-Event-ID": "999999"}), "a number from before the server restarted")

    # --- installers ---

    def test_an_installer_replaces_the_agent_only_after_the_enrollment(self) -> None:
        for name, enroll, swap in (("install.sh", '"$NEW" enroll', 'mv -f "$NEW"'), ("install-py.sh", '"$TMP" enroll', 'mv -f "$TMP"'),
                                   ("install.ps1", "& $NewExe enroll", "Move-Item -Path $NewExe")):
            text = self.x.raw("GET", R + name + "?token=syn-tok")[1].decode()
            self.assertLess(0, text.index(enroll), name)
            self.assertLess(text.index(enroll), text.index(swap), name)
            self.assertLess(text.index(enroll), min(i for i in (text.find("systemctl disable"), text.find("Stop-Service"), text.find("systemctl stop"), 10 ** 9) if i > 0), name)
            self.assertNotIn("{{", text, name)

    @unittest.skipUnless(sys.platform == "win32", "needs Windows PowerShell")
    def test_the_windows_scripts_parse(self) -> None:
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("install.ps1", "companion-install.ps1"):
                Path(tmp, name).write_bytes(self.x.raw("GET", R + name + "?token=syn-tok")[1])
            check = ("$bad=0; Get-ChildItem '" + tmp + "' | ForEach-Object { $e=$null; [void][Management.Automation.Language.Parser]::ParseFile($_.FullName,[ref]$null,[ref]$e); "
                     "$e | ForEach-Object { $bad++; $_.ToString() } }; exit $bad")
            run = subprocess.run(["powershell", "-NoProfile", "-Command", check], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout)


if __name__ == "__main__":
    unittest.main()
