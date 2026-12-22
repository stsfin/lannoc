"""The post-mortem of a war room incident as a file (/api/v63/warroom/postmortem)."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase

OLD = {"id": "WR-1", "title": "Oldest outage", "owner": "Syn", "startedAt": "2026-12-01T08:00:00Z", "resolvedAt": "2026-12-01T09:00:00Z"}
NEW = {"id": "WR-2", "title": "Newest <outage>", "owner": "Syn", "startedAt": "2026-12-10T08:00:00Z", "resolvedAt": "2026-12-10T09:30:00Z", "resolvedBy": "Tester"}


def note(ts: str, text: str) -> dict:
    return {"id": text, "nodeId": "n1", "nodeLabel": "Core switch", "author": "Syn", "text": text, "ts": ts}


def lock(label: str, secs: int) -> dict:
    return {"nodeLabel": label, "owner": "Syn", "action": "Reboot", "acquiredAt": "x", "expiresEpoch": time.time() + secs}


class WarroomReportTests(LiveServerCase):
    def room(self, **state: object) -> None:
        (self.d / "v53_war_room.json").write_text(json.dumps({"active": False, "incident": None, "locks": {}, "engineers": {}, "notes": [
            note("2026-12-10T08:30:00Z", "during the newest"), note("2026-12-01T08:30:00Z", "during the oldest")], "history": [NEW, OLD], **state}), encoding="utf-8")

    def report(self, fmt: str = "md") -> tuple[int, str, str]:
        st, raw, hdr = self.raw("GET", f"/api/v63/warroom/postmortem?format={fmt}")
        return st, raw.decode("utf-8"), str(hdr.get("Content-Disposition") or "")

    def test_the_last_incident_with_its_times_and_notes(self) -> None:
        self.room()
        st, text, name = self.report()
        self.assertEqual(st, 200)
        for want in ("Newest <outage>", "2026-12-10T08:00:00Z", "2026-12-10T09:30:00Z", "Tester", "during the newest", "Core switch"):
            self.assertIn(want, text)
        self.assertNotIn("Oldest outage", text)
        self.assertNotIn("during the oldest", text)
        self.assertIn(".md", name)

    def test_the_open_incident_comes_first_with_the_locks_that_still_hold(self) -> None:
        self.room(active=True, incident={"id": "WR-3", "title": "Open now", "owner": "Syn", "startedAt": "2026-12-20T08:00:00Z"},
                  locks={"a": lock("Held device", 300), "b": lock("Past device", -5)})
        text = self.report()[1]
        self.assertIn("Open now", text)
        self.assertIn("Held device", text)
        self.assertNotIn("Past device", text)
        self.assertNotIn("during the newest", text)

    def test_html_is_escaped_and_carries_the_product_name(self) -> None:
        self.room()
        text = self.report("html")[1]
        self.assertIn("Newest &lt;outage&gt;", text)
        self.assertNotIn("<outage>", text)
        for t in (text, self.report()[1]):
            self.assertIn("Z9 Control Center", t)
            self.assertNotIn("LAN NOC", t)

    def test_without_an_incident_none_is_made_up(self) -> None:
        self.room(history=[], notes=[])
        st, text, _ = self.report()
        self.assertEqual(st, 404)
        self.assertTrue(json.loads(text)["error_key"])


if __name__ == "__main__":
    unittest.main()
