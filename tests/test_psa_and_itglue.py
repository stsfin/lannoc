"""Helpdesk tickets and the IT Glue sync against a made-up service."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import lannoc_helpdesk
import lannoc_itglue
from http_recorder import Recorder
from lannoc_common import write_json


class Base(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_psa_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def recorder(self, answer) -> Recorder:
        rec = Recorder(answer)
        self.addCleanup(rec.close)
        return rec


class TicketTests(Base):
    def test_jira_takes_the_step_that_leads_to_done(self) -> None:
        steps = [{"id": "11", "to": {"statusCategory": {"key": "indeterminate"}}}, {"id": "42", "to": {"statusCategory": {"key": "done"}}}]
        rec = self.recorder(lambda m, p, b: (200, {"transitions": steps}) if m == "GET" else (201, {"key": "OPS-1", "id": "1"}))
        saved = {"v48Ticketing": {"enabled": True, "provider": "jira", "baseUrl": rec.url, "email": "a@example.test", "apiToken": "t", "projectKey": "OPS"}}
        t = lannoc_helpdesk.create_psa_ticket(saved, self.d, "", "text", node_id="n1")["ticket"]
        self.assertEqual((t["subject"], t["remoteId"]), ("Z9 Control Center Alert", "OPS-1"), t)
        self.assertTrue(lannoc_helpdesk.resolve_ticket(saved, self.d, t["id"])["remote"])
        self.assertEqual(rec.calls[-1][:3], ("POST", "/rest/api/3/issue/OPS-1/transitions", {"transition": {"id": "42"}}))
        steps.pop()
        t2 = lannoc_helpdesk.create_psa_ticket(saved, self.d, "Other", "text", node_id="n2")["ticket"]
        res = lannoc_helpdesk.resolve_ticket(saved, self.d, t2["id"])
        self.assertEqual((res["remote"], res["ticket"]["status"]), (False, "resolved"))
        self.assertIn("no step to a done", res["ticket"]["note"])

    def test_a_ticket_of_another_helpdesk_is_left_alone(self) -> None:
        old = self.recorder(lambda m, p, b: (201, {"ticket": {"id": 5}}))
        now = self.recorder(lambda m, p, b: (200, {}))
        cfg = {"enabled": True, "provider": "zendesk", "baseUrl": old.url, "email": "a@example.test", "apiToken": "t"}
        t = lannoc_helpdesk.create_psa_ticket({"v48Ticketing": cfg}, self.d, "S", "D")["ticket"]
        res = lannoc_helpdesk.resolve_ticket({"v48Ticketing": {**cfg, "baseUrl": now.url}}, self.d, t["id"])
        self.assertEqual((res["remote"], now.calls), (False, []))

    def test_no_ticket_is_lost_when_many_come_at_once(self) -> None:
        ts = [threading.Thread(target=lannoc_helpdesk.create_psa_ticket, args=({}, self.d, f"S{i}", "D")) for i in range(12)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(lannoc_helpdesk.list_psa_tickets(self.d)), 12)


class ItGlueTests(Base):
    TOPO = {"nodes": [{"id": "sw", "label": "Switch", "category": "switch", "ips": ["192.0.2.3"], "mac": "02:00:00:00:00:03", "asset": {"serial": "SN1"}},
                      {"id": "pc", "label": "PC", "category": "compute", "ip": "192.0.2.4"}]}

    def answer(self, method, path, body):
        if path.startswith("/configuration_types"):
            return 200, {"data": [{"id": "1", "attributes": {"name": "Other"}}, {"id": "9", "attributes": {"name": "Network Switch"}}]}
        if method == "PATCH" and path.endswith("/gone"):
            return 404, {}
        if method == "POST":
            self.n = getattr(self, "n", 100) + 1
            return 201, {"data": {"id": str(self.n)}}
        return 200, {"data": {"id": path.rsplit("/", 1)[-1]}}

    def test_create_update_and_schedule(self) -> None:
        rec = self.recorder(self.answer)
        cfg = {"enabled": True, "region": "eu", "apiKey": "ITG.k", "organizationId": "7", "syncIntervalMin": 60}
        saved = {"v48ItGlue": cfg}
        with mock.patch.dict(lannoc_itglue.ITGLUE_REGIONS, {"eu": (rec.url, "https://app.example.test")}):
            self.assertEqual((lannoc_itglue.sync_itglue(saved, self.TOPO, self.d, dry_run=True)["deviceCount"], rec.calls), (2, []))
            res = lannoc_itglue.sync_itglue(saved, self.TOPO, self.d)
            self.assertEqual((res["ok"], res["syncedCount"]), (True, 2), res)
            sent = [b["data"]["attributes"] for m, _, b, _ in rec.calls if m == "POST"]
            self.assertEqual([(a["name"], a["configuration-type-id"], a["serial-number"]) for a in sent], [("Switch", "9", "SN1"), ("PC", "1", None)])
            rec.calls.clear()
            links = lannoc_itglue.get_itglue_links(self.d)
            links["pc"]["itglueId"] = "gone"  # deleted in IT Glue by hand
            write_json(lannoc_itglue._itglue_links_path(self.d), links)
            self.assertEqual(lannoc_itglue.sync_itglue(saved, self.TOPO, self.d)["syncedCount"], 2)
            self.assertEqual([m for m, *_ in rec.calls], ["PATCH", "PATCH", "GET", "POST"])
        self.assertTrue(lannoc_itglue.itglue_sync_due(saved))
        lannoc_itglue._note_itglue_sync(saved, res)
        self.assertEqual((lannoc_itglue.itglue_sync_due(saved), cfg["lastSyncSummary"]), (False, "2/2"))
        cfg["lastSyncAt"] = "2020-01-01T00:00:00Z"
        self.assertTrue(lannoc_itglue.itglue_sync_due(saved))
        cfg["enabled"] = False
        self.assertFalse(lannoc_itglue.itglue_sync_due(saved))

    def test_errors_are_told_and_stop_early(self) -> None:
        with self.assertRaises(ValueError):
            lannoc_itglue.sync_itglue({"v48ItGlue": {"enabled": True}}, self.TOPO, self.d)
        rec = self.recorder(lambda m, p, b: (401, {"errors": ["bad key"]}))
        topo = {"nodes": [{"id": f"n{i}", "label": f"N{i}"} for i in range(20)]}
        with mock.patch.dict(lannoc_itglue.ITGLUE_REGIONS, {"eu": (rec.url, "")}):
            res = lannoc_itglue.sync_itglue({"v48ItGlue": {"apiKey": "k", "organizationId": "7"}}, topo, self.d)
        self.assertEqual((res["ok"], res["syncedCount"], len(rec.calls)), (False, 0, 3))


if __name__ == "__main__":
    unittest.main()
