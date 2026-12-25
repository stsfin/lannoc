"""Maintenance windows and RMM endpoints: who a window covers, how long, and what it does to alert tickets."""
import _paths  # noqa: F401
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import lannoc_maintenance as mw
import lannoc_psa_billing as psa
import lannoc_rmm_agent as rmm


class WindowTimeTests(unittest.TestCase):
    def test_a_long_weekly_window_runs_to_its_end(self):
        w = {"recurrence": "weekly", "weekdays": [4], "start_time": "18:00", "duration_min": 3 * 1440}  # Friday, 3 days
        start = datetime(2026, 6, 5, 18, 0, tzinfo=timezone.utc)
        for hours, want in ((-1, False), (1, True), (47, True), (71, True), (73, False)):
            self.assertEqual(mw.is_window_active(w, start + timedelta(hours=hours)), want, hours)
        self.assertEqual(mw.next_start(w, start + timedelta(hours=60)), start)

    def test_day_31_means_the_last_day_of_a_shorter_month(self):
        w = {"recurrence": "monthly", "day_of_month": 31, "start_time": "02:00", "duration_min": 60}
        self.assertTrue(mw.is_window_active(w, datetime(2026, 2, 28, 2, 30, tzinfo=timezone.utc)))
        self.assertTrue(mw.is_window_active(w, datetime(2026, 1, 31, 2, 30, tzinfo=timezone.utc)))
        self.assertFalse(mw.is_window_active(w, datetime(2026, 1, 30, 2, 30, tzinfo=timezone.utc)))


class EndpointTicketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_mwe_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "os": "linux", "customer_id": c, "site": "HQ", "capabilities": {}}
                            for a, c in (("a-in", "syn-a"), ("a-out", "syn-b"))}
            st["asset_groups"] = [{"id": "grp1", "name": "Pilot", "agent_ids": ["a-in"]}]
            rmm._save_state(self.d, st)

    def window(self, scope, sid, **more):
        now = datetime.now(timezone.utc)
        r = mw.save_window(self.d, {"name": "Work", "scope_type": scope, "scope_id": sid, "recurrence": "once",
                                    "start_iso": (now - timedelta(hours=1)).isoformat(), "end_iso": (now + timedelta(hours=1)).isoformat(), **more})
        self.assertTrue(r["ok"], r)
        return r["window"]["id"]

    def alert(self, aid, severity="warn", title="Disk full"):
        self.assertTrue(rmm.handle_script_callback(self.d, aid, {"action": "alert", "title": title, "severity": severity})["ok"])

    def tickets(self):
        return sorted((t["agent_id"], t["title"]) for t in psa.get_psa_summary(self.d)["dedup_open_tickets"])

    def test_every_scope_holds_back_only_its_own_endpoints(self):
        for scope, sid in (("customer", "syn-a"), ("group", "grp1"), ("agent", "a-in")):
            with self.subTest(scope):
                wid = self.window(scope, sid)
                self.alert("a-in", title=f"In {scope}")
                self.alert("a-out", title=f"Out {scope}")
                self.assertNotIn(("a-in", f"In {scope}"), self.tickets())
                self.assertIn(("a-out", f"Out {scope}"), self.tickets())
                mw.delete_window(self.d, wid)

    def test_held_ticket_opens_after_the_window_if_the_alert_is_still_there(self):
        wid = self.window("customer", "syn-a")
        self.alert("a-in", title="Stays")
        self.alert("a-in", title="Clears")
        rmm.handle_script_callback(self.d, "a-in", {"action": "clear_alert", "title": "Clears"})
        rmm.ingest_agent_telemetry(self.d, "a-in", {"cpu_pct": 1})
        self.assertEqual(self.tickets(), [])
        mw.delete_window(self.d, wid)
        rmm.ingest_agent_telemetry(self.d, "a-in", {"cpu_pct": 1})
        self.assertEqual(self.tickets(), [("a-in", "Stays")])

    def test_critical_alerts_and_non_muting_windows_open_tickets_at_once(self):
        self.window("customer", "syn-a")
        self.alert("a-in", severity="critical", title="Canary")
        self.assertEqual(self.tickets(), [("a-in", "Canary")])
        self.window("customer", "syn-b", mute_alerts=False)
        self.alert("a-out", title="Loud")
        self.assertIn(("a-out", "Loud"), self.tickets())

    def test_a_window_without_an_id_is_refused_and_an_old_one_covers_nobody(self):
        for scope in ("customer", "site", "group", "agent", "device"):
            r = mw.save_window(self.d, {"name": "x", "scope_type": scope, "recurrence": "daily"})
            self.assertEqual((r["ok"], r.get("error_key")), (False, "v259ErrScopeId"))
            self.assertFalse(mw._window_matches_agent({"scope_type": scope, "scope_id": ""}, {"agent_id": "a-in"}))


if __name__ == "__main__":
    unittest.main()
