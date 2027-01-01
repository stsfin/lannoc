"""The ticket desk as a report: its period, its numbers, whose tickets are in it, and its files."""
from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for d in sorted({p.parent for p in (ROOT / "modules").rglob("*.py")}):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import z9_enterprise_store as store  # noqa: E402
from z9_scheduled_reports import generate_report, report_period, save_report_schedule  # noqa: E402

UTC = timezone.utc
START, END = datetime(2026, 12, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)


def at(day: int, hour: int = 0) -> str:
    return (START + timedelta(days=day - 1, hours=hour)).isoformat()


def ticket(tid: str, opened: str, **more) -> dict:
    return {"id": tid, "title": f"Synthetic {tid}", "status": "open", "priority": "medium", "source": "email", "customer_id": "c1", "customer_name": "Synthetic Oy",
            "requester_email": "anna@customer.example", "created_at": opened, "updated_at": opened, "sla_due_at": at(90), "notes": [], **more}


def closed(when: str, **more) -> dict:
    return {"status": "closed", "history": [{"at": when, "by": "mia", "from": "open", "to": "closed"}], **more}


class TicketReportTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_tkr_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        answer = {"author": "mia", "at": at(2, 3), "text": "Hello", "mailed_to": "anna@customer.example"}
        self.rows = [
            ticket("TKT-000001", at(2), **closed(at(3)), notes=[answer], sla_due_at=at(4)),  # answered after 3 h, completed after 24 h
            ticket("TKT-000002", at(-20), **closed(at(5), sla_due_at=at(2))),  # from November, completed too late
            ticket("TKT-000003", at(10), source="phone", customer_id="c2", customer_name="=Other", sla_due_at=at(11)),  # still open and late
            ticket("TKT-000004", at(6), **closed(at(7), close_reason="spam")),
            ticket("TKT-000005", at(6), **closed(at(7), close_reason="duplicate", merged_into="TKT-000001")),
            ticket("TKT-000006", at(40)),  # after the period
            ticket("TKT-000007", at(-30), status="resolved", updated_at=at(8)),  # from before the changes of states were kept
        ]
        with store._STATE_LOCK:
            st = store._load_state(self.dir)
            st["tickets"] = self.rows
            store._save_state(self.dir, st)

    def report(self, customer: str = "", lang: str = "en", allowed=None) -> dict:
        return generate_report(self.dir, "ticket_desk", customer, period=(START, END), lang=lang, allowed_customers=allowed)

    def test_the_numbers(self) -> None:
        r = self.report()
        self.assertEqual(r["summary"], {"opened": 2, "completed": 3, "open_now": 2, "over_time_limit": 2, "hours_first_answer": 3.0,
                                        "hours_completion": round((24 + 25 * 24 + 38 * 24) / 3, 1)})
        self.assertEqual([x["number"][-1] for x in r["rows"]], ["7", "2", "1", "3"])
        self.assertEqual([x["number"][-1] for x in r["rows"] if x["over_time_limit"]], ["2", "3"])
        self.assertEqual(r["report"]["title"], "Ticket report 2026-12-01 – 2026-12-31")
        self.assertNotIn("Synthetic TKT-000004", r["html"])
        self.assertIn("<td>They called</td><td>1</td>", r["html"])

    def test_one_customer_and_what_a_role_may_see(self) -> None:
        self.assertEqual(self.report("c2")["summary"]["opened"], 1)
        self.assertEqual(self.report("all")["summary"]["opened"], 2)
        self.assertEqual(self.report(allowed={"c1"})["summary"], self.report("c1")["summary"])
        none = self.report("c1", allowed={"c2"})
        self.assertEqual((none["rows"], none["summary"]["hours_completion"], none["csv"]), ([], "–", ""))
        self.assertIn("No tickets in this period.", none["html"])

    def test_the_files(self) -> None:
        r = self.report(lang="fi")
        head, *rows = csv.reader(io.StringIO(r["csv"]))
        self.assertEqual((head[1], len(rows)), ("Nimi", 4))
        self.assertTrue(rows[3][2].startswith("'="), rows[3])  # no formula in a spreadsheet
        self.assertIn('<html lang="fi">', r["html"])
        self.assertNotIn("Over Their", r["html"])
        self.assertIn('dir="rtl"', self.report(lang="ar")["html"])
        other = generate_report(self.dir, "patch_summary", rmm_agents=[{"agent_id": "a", "hostname": "<b>syn"}])
        self.assertIn("<th>Hostname</th>", other["html"])
        self.assertIn("&lt;b&gt;syn", other["html"])
        self.assertTrue(other["csv"].startswith("hostname,customer,"))

    def test_the_period_of_a_schedule(self) -> None:
        now = datetime(2027, 1, 1, 7, tzinfo=UTC)  # a Friday
        self.assertEqual(report_period("monthly", now), (START, END))
        self.assertEqual(report_period("daily", now), (END - timedelta(days=1), END))
        self.assertEqual(report_period("weekly", now), (datetime(2026, 12, 21, tzinfo=UTC), datetime(2026, 12, 28, tzinfo=UTC)))
        self.assertEqual(report_period("monthly", datetime(2027, 3, 31, tzinfo=UTC))[0], datetime(2027, 2, 1, tzinfo=UTC))
        self.assertEqual(save_report_schedule(self.dir, {"name": "Synthetic", "report_types": ["ticket_desk"]})["schedule"]["report_types"], ["ticket_desk"])


if __name__ == "__main__":
    unittest.main()
