"""Incident timeline & post-mortem log: closing resolved incidents, auto-resolve and delete (synthetic data)."""
import _paths  # noqa: F401
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_incident_log as inc_log


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _outage(ts: float, node: str = "sw-core") -> dict:
    return {"type": "device_offline", "nodeId": node, "label": node, "ts": _iso(ts)}


class IncidentLogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_inc_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def _ids(self):
        return {x["id"]: x for x in inc_log._load_incidents_raw(self.d)}

    def test_close_resolved_keeps_notes_and_reopen_opens_again(self):
        a = inc_log.save_incident(self.d, {"title": "ISP fibre drop", "status": "resolved", "rootCause": "Cut cable", "resolution": "ISP fixed it"})
        time.sleep(0.002)
        b = inc_log.save_incident(self.d, {"title": "Switch reboot"})  # still open
        self.assertEqual(inc_log.close_resolved_incidents(self.d), 1)
        rows = self._ids()
        self.assertTrue(rows[a["id"]]["closed"])
        self.assertEqual((rows[a["id"]]["rootCause"], rows[a["id"]]["resolution"]), ("Cut cable", "ISP fixed it"))
        self.assertFalse(rows[b["id"]].get("closed"))
        # nothing left to close
        self.assertEqual(inc_log.close_resolved_incidents(self.d), 0)
        # what the card reads back (GET) carries the flag
        listed = {x["id"]: x for x in inc_log.sync_incidents_from_history(self.d, {"events": []}, {})}
        self.assertTrue(listed[a["id"]]["closed"])
        # Reopen from the card
        inc_log.save_incident(self.d, {"id": a["id"], "status": "open"})
        self.assertFalse(self._ids()[a["id"]]["closed"])

    def test_auto_grouped_outage_resolves_itself_once_over(self):
        now = time.time()
        hist = {"events": [_outage(now - 600)]}
        rows = inc_log.sync_incidents_from_history(self.d, hist, {})
        self.assertEqual(rows[0]["status"], "open")  # outage 10 min ago: still open
        with mock.patch.object(inc_log.time, "time", return_value=now + 7200):
            rows = inc_log.sync_incidents_from_history(self.d, hist, {})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "resolved")
        self.assertTrue(rows[0]["resolvedAt"])

    def test_auto_resolve_leaves_a_reopened_incident_alone(self):
        old = time.time() - 7200
        rows = inc_log.sync_incidents_from_history(self.d, {"events": [_outage(old)]}, {})
        self.assertEqual(rows[0]["status"], "resolved")
        inc_log.save_incident(self.d, {"id": rows[0]["id"], "status": "open"})
        rows = inc_log.sync_incidents_from_history(self.d, {"events": [_outage(old)]}, {})
        self.assertEqual(rows[0]["status"], "open")

    def test_deleted_auto_incident_does_not_come_back(self):
        hist = {"events": [_outage(time.time() - 7200)]}
        rows = inc_log.sync_incidents_from_history(self.d, hist, {})
        self.assertEqual(len(rows), 1)
        self.assertTrue(inc_log.delete_incident(self.d, rows[0]["id"]))
        self.assertEqual(inc_log.sync_incidents_from_history(self.d, hist, {}), [])
        # a new outage is still grouped
        hist["events"].append(_outage(time.time() - 3600 * 5, "ap-attic"))
        self.assertEqual(len(inc_log.sync_incidents_from_history(self.d, hist, {})), 1)

    # --- from the history of a real map: offline and online events, devices with a state ---------------------------------
    def sync(self, events, online, now=None, **more):
        topo = {"nodes": [{"id": i, "label": i.upper(), "category": more.get(i, "switch"), "online": up} for i, up in online.items()]}
        hist = {"events": [{"ts": _iso(ts), "kind": kind, "nodeId": nid, "label": nid} for ts, kind, nid in events]}
        with mock.patch.object(inc_log.time, "time", return_value=now or self.now):
            return inc_log.sync_incidents_from_history(self.d, hist, topo)

    now = 1_800_000_000

    def test_stays_open_and_grows_until_the_device_is_back(self):
        down = (self.now - 4 * 3600, "offline", "sw")
        row = self.sync([down], {"sw": False})[0]
        self.assertEqual((row["status"], row["durationMin"], row["titleKey"], row["titleParams"]), ("open", 240, "incAutoOne", {"name": "SW"}))
        rows = self.sync([down, (self.now, "online", "sw")], {"sw": True}, now=self.now + 60)
        self.assertEqual([(r["status"], r["durationMin"], r["resolvedAt"]) for r in rows], [("resolved", 240, _iso(self.now))])

    def test_group_and_internet_outage(self):
        t = self.now - 7200
        rows = self.sync([(t, "offline", "a"), (t + 300, "offline", "isp"), (t + 600, "online", "a"), (t + 1800, "online", "isp"),
                          (t + 3600, "offline", "b"), (t + 3660, "online", "b")], {"a": True, "b": True, "isp": True}, isp="wan")
        self.assertEqual([(r["titleKey"], r["severity"], r["durationMin"], len(r["affectedNodes"])) for r in rows],
                         [("incAutoOne", "warning", 1, 1), ("incAutoWan", "critical", 30, 2)])

    def test_same_incident_when_old_events_leave_the_history(self):
        t = self.now - 7200
        first, second = (t, "offline", "a"), (t + 800, "offline", "b")
        both = self.sync([first, second], {"a": False, "b": False})[0]
        left = self.sync([second], {"a": False, "b": False})
        self.assertEqual([(r["id"], r["startedAt"], len(r["affectedNodes"]), r["durationMin"]) for r in left], [(both["id"], _iso(t), 2, 120)])
        gone = self.sync([], {"a": True, "b": True})
        self.assertEqual([r["status"] for r in gone], ["resolved"], "nothing left in the history and all are back")

    def test_what_a_person_wrote_stays(self):
        down = (self.now - 3600, "offline", "a")
        row = self.sync([down], {"a": False})[0]
        inc_log.save_incident(self.d, {"id": row["id"], "title": "Cable cut", "severity": "critical", "rootCause": "Digger"})
        row = self.sync([down, (self.now - 60, "online", "a")], {"a": True})[0]
        self.assertEqual((row["title"], row.get("titleKey"), row["severity"], row["rootCause"], row["status"]), ("Cable cut", None, "critical", "Digger", "resolved"))


if __name__ == "__main__":
    unittest.main()
