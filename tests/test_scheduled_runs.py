"""RMM schedules, groups and one-by-one runs: a script by schedule asks for a confirmation, keeps its time of day, and
one endpoint or schedule that cannot go on does not hold up the others. The endpoints are made up."""
import _paths  # noqa: F401
import datetime
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_rmm_admin_routes as routes
import lannoc_rmm_agent as rmm
import lannoc_rmm_schedules as schedules


class ScheduledRunTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_sched_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "os": "linux", "last_seen_ts": time.time(), "signing_key": "00" * 32,
                                "capabilities": {"remote_exec": a != "syn-read"}} for a in ("syn-read", "syn-a", "syn-b")}
            rmm._save_state(self.d, st)

    def sent(self, text):
        return [c for c in rmm._load_state(self.d)["commands"].values() if text in c["script_name"]]

    def schedule(self, target="syn-a", **more):
        body = {"name": "syn", "target_type": "agent" if target.startswith("syn") else "group", "target_id": target, "run_type": "script", "script": "true", **more}
        return rmm.save_rmm_schedule(self.d, body)["schedule"]["id"]

    def group(self):
        return rmm.save_asset_group(self.d, {"name": "g", "agent_ids": ["syn-read", "syn-a", "syn-b"]})["group"]["id"]

    def due(self):
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            for s in st["schedules"]:
                s["next_run_ts"] = time.time() - 1
            rmm._save_state(self.d, st)
        return rmm.evaluate_due_rmm_schedules(self.d)

    def test_one_that_fails_does_not_hold_up_the_others(self):
        bad, good = self.schedule(), self.schedule("syn-b")
        real = schedules.dispatch_to_target

        def send(d, kind, target, *a, **k):
            if target == "syn-a":
                raise RuntimeError("synthetic")
            return real(d, kind, target, *a, **k)
        with mock.patch.object(schedules, "dispatch_to_target", send), mock.patch("builtins.print"):
            self.assertEqual([r["schedule_id"] for r in self.due()], [good], bad)

    def test_a_scheduled_script_gets_ten_minutes(self):
        rmm.run_rmm_schedule_now(self.d, self.schedule())
        self.assertEqual([c["timeout_sec"] for c in self.sent("Scheduled")], [600])

    def test_one_by_one_leaves_out_an_endpoint_that_takes_no_commands(self):
        sid = self.schedule(self.group(), run_type="patch", patch_policy={"rolling": True})
        res = rmm.run_rmm_schedule_now(self.d, sid)
        self.assertEqual(res["summary_params"], {"n": 2, "s": 1})
        self.assertEqual([(s["agent_id"], s["status"]) for s in rmm.list_rolling_runs(self.d)["runs"][0]["steps"]], [("syn-a", "running"), ("syn-b", "pending")])
        bulk = rmm.run_bulk_rmm_action(self.d, {"action": "script", "script": "true", "agent_ids": ["syn-read", "syn-a", "syn-b"], "rolling": True})
        self.assertEqual((bulk["ok"], bulk["count"], [s["error_key"] for s in bulk["skipped"]]), (True, 2, ["v84ErrRemoteExecDisabled"]))
        alone = rmm.start_rolling_run(self.d, "reboot", ["syn-read"])
        self.assertEqual((alone["ok"], alone["error_key"]), (False, "v84ErrRemoteExecDisabled"))

    def test_the_next_one_by_one_run_waits_for_the_one_before(self):
        sid = self.schedule(self.group(), run_type="patch", patch_policy={"rolling": True})
        rmm.run_rmm_schedule_now(self.d, sid)
        self.assertEqual(rmm.run_rmm_schedule_now(self.d, sid)["summary_params"], {"n": 0, "s": 3})
        self.assertEqual(len(rmm.list_rolling_runs(self.d)["runs"]), 1)
        rmm.abort_rolling_run(self.d, rmm.list_rolling_runs(self.d)["runs"][0]["id"])
        self.assertEqual(rmm.run_rmm_schedule_now(self.d, sid)["summary_params"], {"n": 2, "s": 1})

    def test_no_shell_given_on_a_windows_with_a_longer_name(self):
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"]["syn-a"]["os"] = "Windows 11"
            rmm._save_state(self.d, st)
        self.assertEqual(rmm.dispatch_signed_command(self.d, "syn-a", "hostname")["command"]["shell"], "powershell")

    def in_helsinki(self):
        """The computer's clock follows Helsinki: summer time began on 2026-03-29 at 03:00 and ended on 2026-10-25."""
        if hasattr(time, "tzset"):
            env = mock.patch.dict("os.environ", {"TZ": "EET-2EEST,M3.5.0/3,M10.5.0/4"})
            env.start()
            time.tzset()
            self.addCleanup(time.tzset)
            self.addCleanup(env.stop)
        if datetime.datetime(2026, 7, 1).astimezone().utcoffset() == datetime.datetime(2026, 1, 1).astimezone().utcoffset():
            self.skipTest("the clock of this computer has no summer time")

    def runs_at(self, first, days, every=1440):
        """The clock times of the runs of a schedule, each worked out by the scheduler after the one before."""
        start = datetime.datetime.fromisoformat(first).timestamp()
        with mock.patch.object(schedules.time, "time", return_value=start - 3600):
            self.schedule(interval_min=every, first_run_ts=start)
        out = []
        for _ in range(days):
            at = rmm._load_state(self.d)["schedules"][0]["next_run_ts"]
            out.append(datetime.datetime.fromtimestamp(at).strftime("%d %H:%M"))
            with mock.patch.object(schedules.time, "time", return_value=at + 5), mock.patch.object(schedules, "run_rmm_schedule_now", return_value={}):
                rmm.evaluate_due_rmm_schedules(self.d)
        return out

    def test_a_daily_run_keeps_its_time_when_the_clocks_change(self):
        self.in_helsinki()
        self.assertEqual(self.runs_at("2026-03-27T02:00", 4), ["27 02:00", "28 02:00", "29 02:00", "30 02:00"])

    def test_a_time_that_is_left_out_moves_only_that_day(self):
        self.in_helsinki()
        self.assertEqual(self.runs_at("2026-03-28T03:30", 3), ["28 03:30", "29 04:30", "30 03:30"])

    def test_a_weekly_run_keeps_its_time_in_autumn(self):
        self.in_helsinki()
        self.assertEqual(self.runs_at("2026-10-20T22:00", 2, every=10080), ["20 22:00", "27 22:00"])

    def test_a_script_needs_a_fresh_confirmation(self):
        body = {"name": "syn", "target_type": "agent", "target_id": "syn-a", "script": "true"}

        def ask(route, sent, token=None):
            req, got = mock.Mock(data_dir=self.d), []
            req.body.return_value = sent
            req.actor.side_effect = lambda stp=None: (stp or {}).get("actor", "admin")
            req.send_result.side_effect = lambda res: got.append(200 if res["ok"] else 400)
            req.require_step_up.side_effect = lambda *a: (True, token) if token else (got.append(403), (False, None))[1]
            route(req)
            return got[0]
        sid = self.schedule()
        self.assertEqual(ask(routes._route_schedules_save, body), 403)
        self.assertEqual(ask(routes._route_schedules_save, {**body, "run_type": " SCRIPT "}), 403)
        self.assertEqual(ask(routes._route_schedules_run_now, {"id": sid}), 403)
        self.assertEqual((len(rmm._load_state(self.d)["schedules"]), self.sent("Scheduled")), (1, []))
        self.assertEqual(ask(routes._route_schedules_save, body, {"actor": "syn"}), 200)
        self.assertEqual(ask(routes._route_schedules_run_now, {"id": sid}, {"actor": "syn"}), 200)
        self.assertEqual(ask(routes._route_schedules_save, {**body, "run_type": "patch"}), 200, "updates do not ask, by hand neither")
        row = next(s for s in rmm.list_rmm_schedules(self.d)["schedules"] if s["id"] == sid)
        self.assertEqual(ask(routes._route_schedules_save, {**row, "enabled": False, "script": "false"}), 403, "another script, to be resumed later")
        self.assertEqual(ask(routes._route_schedules_save, {**row, "enabled": False}), 200, "only paused")
        self.assertEqual(ask(routes._route_schedules_save, {**row, "enabled": True}), 403, "resumed")


if __name__ == "__main__":
    unittest.main()
