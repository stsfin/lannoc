"""Updates planned by a policy folder: when they go out, to whom, and who may plan them. The clock is made up."""
from __future__ import annotations

import datetime
import time
from unittest import mock

import live_server
import z9_policies as pol
import z9_policy_updates as upd
import z9_rmm_agent as rmm


def at(day: int, hour: int, minute: int = 0) -> float:
    return datetime.datetime(2027, 3, day, hour, minute).timestamp()  # 1 March 2027 is a Monday


class PolicyFolderUpdatesTests(live_server.LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        for name in ("rmm_policies.json", "rmm_agents.json"):  # the tests share one folder
            (self.d / name).unlink(missing_ok=True)

    def _pc(self, name: str, os_name: str = "linux", customer: str = "", execute: bool = True) -> str:
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": rmm.create_enrollment_token(self.d)["token"], "hostname": name, "os": os_name})["agent_id"]
        st = rmm._load_state(self.d)
        st["agents"][aid]["capabilities"] = {"remote_exec": execute}
        st["agents"][aid]["customer_id"] = customer
        rmm._save_state(self.d, st)
        return aid

    def _folder(self, when: float, **body) -> str:
        with mock.patch("time.time", lambda: when):
            res = pol.save_policy_folder(self.d, body)
        self.assertTrue(res["ok"], res)
        return res["folder"]["id"]

    def _sent(self) -> dict[str, dict]:
        return {c["hostname"]: c for c in rmm._load_state(self.d)["commands"].values() if "[Policy Folder Updates]" in c["script_name"]}

    def test_once_at_the_planned_time_to_the_members(self) -> None:
        mine, off, _other = self._pc("syn-a"), self._pc("syn-readonly", execute=False), self._pc("syn-other")
        fid = self._folder(at(1, 12), name="Night", overrides={"patch_schedule": {"enabled": True, "day_of_week": "wed", "time": "03:30", "auto_reboot": True}})
        for a in (mine, off):
            pol.assign_agent_policy(self.d, a, fid)
        self.assertEqual(upd.send_due_updates(self.d, at(3, 3, 29)), [])
        self.assertEqual(upd.send_due_updates(self.d, at(3, 3, 30)), [{"folder_id": fid, "name": "Night", "sent": 1, "skipped": 1}])
        self.assertEqual(list(self._sent()), ["syn-a"])
        self.assertIn("Scheduled Patch Reboot", self._sent()["syn-a"]["script"])
        self.assertEqual(self._sent()["syn-a"]["wait_sec"], 3600, "a computer that comes back later must not restart in working hours")
        self.assertEqual(upd.send_due_updates(self.d, at(3, 3, 31)), [])
        self.assertEqual(upd.send_due_updates(self.d, at(4, 3, 30)), [])
        self.assertEqual(len(upd.send_due_updates(self.d, at(10, 3, 35))), 1)
        self.assertEqual(len(self._sent()), 1)  # the one that still waited was replaced
        row = pol.list_policies(self.d)["folders"][0]
        self.assertEqual((row["last_updates"]["sent"], row["last_updates"]["skipped"]), (1, 1))

    def test_a_run_missed_for_long_or_before_the_plan_is_left_out(self) -> None:
        aid = self._pc("syn-a")
        plan = {"patch_schedule": {"enabled": True, "day_of_week": "daily", "time": "03:00"}}
        fid = self._folder(at(1, 3, 20), name="F", overrides=plan)
        pol.assign_agent_policy(self.d, aid, fid)
        self.assertEqual(upd.send_due_updates(self.d, at(1, 3, 21)), [])  # planned after today's time
        self.assertEqual(upd.send_due_updates(self.d, at(2, 5)), [])  # the server was off
        self._folder(at(3, 3, 0), id=fid, name="Renamed", overrides=plan)  # another change does not cost a run
        self.assertEqual(len(upd.send_due_updates(self.d, at(3, 3, 1))), 1)
        self.assertNotIn("Scheduled Patch Reboot", self._sent()["syn-a"]["script"])

    def test_shortly_before_midnight(self) -> None:
        fid = self._folder(at(1, 12), name="Late", overrides={"patch_schedule": {"enabled": True, "day_of_week": "mon", "time": "23:59"}})
        pol.assign_agent_policy(self.d, self._pc("syn-a"), fid)
        self.assertEqual(len(upd.send_due_updates(self.d, at(2, 0, 1))), 1)

    def test_folders_below_and_customers(self) -> None:
        top = self._folder(at(1, 12), name="Top", customer_id="c1", overrides={"patch_schedule": {"enabled": True, "day_of_week": "daily", "time": "02:00"}})
        below = self._folder(at(1, 12), name="Below", parent_id=top, overrides={})
        never = self._folder(at(1, 12), name="Never", parent_id=top, overrides={"patch_schedule": {"enabled": False}})
        self._pc("syn-customer", customer="c1")
        pol.assign_agent_policy(self.d, self._pc("syn-below"), below)
        pol.assign_agent_policy(self.d, self._pc("syn-never"), never)
        upd.send_due_updates(self.d, at(2, 2))
        self.assertEqual(sorted(self._sent()), ["syn-below", "syn-customer"])

    def test_an_old_plan_in_utc_hours_does_nothing(self) -> None:
        fid = self._folder(at(1, 12), name="Old", overrides={})
        st = pol._load(self.d)
        st["folders"][0]["overrides"] = {"patch_schedule": {"enabled": True, "day_of_week": "daily", "hour_utc": 3}}
        pol._save(self.d, st)
        pol.assign_agent_policy(self.d, self._pc("syn-a"), fid)
        self.assertEqual([upd.send_due_updates(self.d, at(2, h)) for h in range(24)], [[]] * 24)

    def test_page_shows_and_checks_the_plan(self) -> None:
        aid = self._pc("syn-a")
        status, res = self.call("POST", "/api/v56/policies/save", {"name": "X", "overrides": {"patch_schedule": {"enabled": True, "day_of_week": "sun", "time": ""}}})
        self.assertEqual(res.get("error_key"), "polUpdErrTime")
        _, res = self.call("POST", "/api/v56/policies/save", {"name": "X", "overrides": {"patch_schedule": {"enabled": True, "day_of_week": "sun", "time": "04:00"}}})
        self.call("POST", "/api/v56/policies/assign", {"agent_id": aid, "folder_id": res["folder"]["id"]})
        rows = [i for i in self.call("GET", f"/api/v56/rmm-agent/upcoming?agent_id={aid}")[1]["items"] if i.get("via_folder")]
        self.assertEqual([(r["name"], r["interval_min"]) for r in rows], [("X", 10080)])
        nxt = datetime.datetime.fromtimestamp(rows[0]["next_ts"])
        self.assertEqual((nxt.weekday(), nxt.hour, nxt.minute), (6, 4, 0))
        self.assertGreater(rows[0]["next_ts"], time.time())

    def test_planning_needs_the_right_to_run_scripts(self) -> None:
        plan = {"patch_schedule": {"enabled": True, "day_of_week": "sun", "time": "04:00"}}
        with mock.patch.object(rmm, "check_rmm_permission", lambda _d, _g, perm, **_k: (perm != "rmm_scripting", "" if perm != "rmm_scripting" else "no")):
            self.assertEqual(self.call("POST", "/api/v56/policies/save", {"name": "X", "overrides": plan})[0], 403)
            self.assertEqual(self.call("POST", "/api/v56/policies/save", {"name": "X", "overrides": {"tray_brand_name": "Syn"}})[0], 200)
