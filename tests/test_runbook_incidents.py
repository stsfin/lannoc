"""The runbook card's incidents (settings "v42Incidents") live in the incident log (synthetic data)."""
import _paths  # noqa: F401
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_incident_log as inc_log
import lannoc_device_runbook as watchtower


def _local(ts: str) -> str:
    """The UTC ISO time the incident log should store for a v42 local-time stamp."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.mktime(time.strptime(ts, "%Y-%m-%d %H:%M"))))


class RunbookIncidentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_rbinc_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def _log(self):
        return {x["id"]: x for x in inc_log._load_incidents_raw(self.d)}

    def test_move_from_settings_once(self):
        saved = {"v42Runbooks": {"sw-core": "# steps"}, "v42Incidents": [
            {"id": "inc_aaa1", "ts": "2026-12-01 08:30", "title": "WAN flap on ONT", "severity": "warn", "node": "ont-1", "notes": "fibre", "resolved": False},
            {"id": "inc_bbb2", "ts": "2026-11-20 22:05", "title": "Switch reboot", "severity": "critical", "node": "", "notes": "", "resolved": True},
            {"id": "inc_bad", "ts": "", "title": "  ", "resolved": False},
        ]}
        self.assertEqual(inc_log.migrate_runbook_incidents(self.d, saved), 2)
        self.assertNotIn("v42Incidents", saved)
        self.assertEqual(saved["v42Runbooks"], {"sw-core": "# steps"}, "runbooks stay in settings")
        log = self._log()
        a, b = log["inc_aaa1"], log["inc_bbb2"]
        self.assertEqual((a["title"], a["severity"], a["status"], a["source"]), ("WAN flap on ONT", "warning", "open", "runbook"))
        self.assertEqual(a["startedAt"], _local("2026-12-01 08:30"))
        self.assertEqual(a["affectedNodes"], [{"id": "ont-1", "label": "ont-1"}])
        self.assertEqual(a["rootCause"], "fibre")
        self.assertEqual((b["severity"], b["status"], b["affectedNodes"]), ("critical", "resolved", []))
        # nothing left to move: no settings write
        self.assertIsNone(inc_log.migrate_runbook_incidents(self.d, saved))
        # an id already in the log is not added twice
        again = {"v42Incidents": [{"id": "inc_aaa1", "ts": "2026-12-01 08:30", "title": "WAN flap on ONT"}]}
        self.assertEqual(inc_log.migrate_runbook_incidents(self.d, again), 0)
        self.assertEqual(len(self._log()), 2)

    def test_empty_or_broken_list_is_just_dropped(self):
        for value in ([], None, "junk"):
            saved = {"v42Incidents": value}
            self.assertEqual(inc_log.migrate_runbook_incidents(self.d, saved), 0)
            self.assertNotIn("v42Incidents", saved)
        self.assertEqual(self._log(), {})

    def test_old_routes_write_to_the_log_and_both_cards_see_it(self):
        # in: the runbook card's old API
        res = watchtower.add_incident_entry(self.d, {"title": "DNS outage", "severity": "warn", "node": "pihole"})
        inc_id = res["incident"]["id"]
        self.assertEqual(res["incidents"][0]["title"], "DNS outage")
        self.assertFalse(res["incidents"][0]["resolved"])
        # out: the Audit incident log sees it
        rec = self._log()[inc_id]
        self.assertEqual((rec["severity"], rec["status"], rec["affectedNodes"][0]["id"]), ("warning", "open", "pihole"))
        # the old resolve button flips, both ways
        self.assertTrue(watchtower.resolve_incident_entry(self.d, inc_id)[0]["resolved"])
        self.assertEqual(self._log()[inc_id]["status"], "resolved")
        self.assertFalse(watchtower.resolve_incident_entry(self.d, inc_id)[0]["resolved"])
        self.assertEqual(self._log()[inc_id]["status"], "open")
        # in: the Audit incident log changes it; out: the runbook view shows it
        inc_log.save_incident(self.d, {"id": inc_id, "status": "resolved"})
        view = watchtower.list_runbooks_and_incidents({"v42Runbooks": {"a": "x"}}, self.d)
        self.assertEqual(view["runbooks"], {"a": "x"})
        self.assertTrue(next(i for i in view["incidents"] if i["id"] == inc_id)["resolved"])
        # closed incidents leave the runbook view, as they leave the Audit card
        inc_log.close_resolved_incidents(self.d)
        self.assertEqual(watchtower.list_runbooks_and_incidents({}, self.d)["incidents"], [])

    def test_unknown_id_and_missing_title(self):
        self.assertEqual(watchtower.resolve_incident_entry(self.d, "nope"), [])
        with self.assertRaises(ValueError):
            watchtower.add_incident_entry(self.d, {"title": ""})


if __name__ == "__main__":
    unittest.main()
