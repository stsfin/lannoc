"""Incident timeline & post-mortem log: closing resolved incidents, auto-resolve and delete (synthetic data)."""
import _paths  # noqa: F401
import tempfile
import time
import unittest
from pathlib import Path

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
        # pretend the outage was logged 2 hours ago
        items = inc_log._load_incidents_raw(self.d)
        items[0]["startedAt"] = _iso(now - 7200)
        inc_log._save_incidents_raw(self.d, items)
        rows = inc_log.sync_incidents_from_history(self.d, hist, {})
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


if __name__ == "__main__":
    unittest.main()
