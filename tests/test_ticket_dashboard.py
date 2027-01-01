"""The overview of the ticket desk: what is kept of a ticket, and the numbers from it. Everything is synthetic."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from msp_fleet_case import FleetCase
import z9_tickets as tk
from z9_enterprise_store import _load_state, _save_state, _STATE_LOCK
from z9_ticket_dashboard import dashboard
from z9_ticket_links import merge_tickets

NAMES = {"mia synthetic": "mia", "mia": "mia"}


def name_of(name: str) -> str:
    return NAMES.get(name.casefold(), name.casefold())


class NumbersTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def make(self, **kw) -> str:
        return tk.create_ticket(self.dir, {"title": "Synthetic", **kw}, actor="tech")["ticket"]["id"]

    def change(self, tid: str, actor: str = "mia", **kw) -> None:
        self.assertTrue(tk.update_ticket(self.dir, {"id": tid, **kw}, actor=actor)["ok"])

    def shift(self, tid: str, **back: timedelta) -> None:
        """Moves the times of a ticket into the past: created, notes, history."""
        with _STATE_LOCK:
            st = _load_state(self.dir)
            t = next(x for x in st["tickets"] if x["id"] == tid)
            for row, key, by in [(t, "created_at", back.get("created"))] + [(x, "at", back.get(k)) for k in ("notes", "history") for x in t.get(k) or []]:
                if by:
                    row[key] = (datetime.now(timezone.utc) - by).isoformat()
            _save_state(self.dir, st)

    def numbers(self, me: str = "mia", days: int = 30) -> dict:
        return dashboard(tk.list_tickets(self.dir)["tickets"], me, name_of, days)

    def test_nothing_yet(self) -> None:
        n = self.numbers()
        self.assertEqual((n["people"], n["ways"], n["events"], n["mine"]["answer"], n["average"]["have"]), (0, {}, [], None, 0))

    def test_mine_beside_the_average(self) -> None:
        a, b, c = self.make(assignee="mia"), self.make(assignee="Mia Synthetic"), self.make(assignee="tom")
        self.make()  # nobody has it
        self.change(a, status="in_progress")
        self.change(b, status="resolved")
        self.change(b, status="closed")
        self.change(c, status="closed", actor="tom")
        self.change(c, status="open", actor="mail:anna@customer.example")
        with _STATE_LOCK:
            st = _load_state(self.dir)
            next(t for t in st["tickets"] if t["id"] == c)["sla_due_at"] = "2026-01-01T00:00:00Z"
            _save_state(self.dir, st)
        n = self.numbers()
        self.assertEqual(n["mine"], {"have": 1, "in_progress": 1, "overdue": 0, "done": 1, "reopened": 0, "answer": None})
        self.assertEqual(n["average"], {"have": 1, "in_progress": 0.5, "overdue": 0.5, "done": 0.5, "reopened": 0.5, "answer": None})
        self.assertEqual(n["people"], 2)
        self.shift(b, history=timedelta(days=40))
        self.assertEqual((self.numbers()["mine"]["done"], self.numbers(days=90)["mine"]["done"]), (0, 1))

    def test_time_until_the_first_answer(self) -> None:
        mail, portal, phone = self.make(source="email", requester_email="anna@customer.example"), self.make(source="customer_portal"), self.make(source="phone")
        self.change(mail, note="only for us")
        self.change(mail, note="Hello again", actor="mail:anna@customer.example")
        self.assertIsNone(self.numbers()["mine"]["answer"], "a note is no answer when there is an address")
        self.change(mail, note="On its way", mailed_to="anna@customer.example")
        self.change(portal, note="Done", actor="tom")
        self.change(phone, note="x")
        self.shift(mail, created=timedelta(hours=2), notes=timedelta(microseconds=1))
        self.shift(portal, created=timedelta(hours=4), notes=timedelta(microseconds=1))
        n = self.numbers()
        self.assertEqual([round(n[k]["answer"] / 3600, 1) for k in ("mine", "average")], [2, 3])

    def test_ways_and_what_is_left_out(self) -> None:
        keep, dup, spam, old = (self.make(source="email", assignee="mia") for _ in range(4))
        self.make(source="phone")
        merge_tickets(self.dir, dup, keep, "mia")
        self.change(spam, status="closed", close_reason="spam")
        self.shift(old, created=timedelta(days=45))
        n = self.numbers()
        self.assertEqual((n["ways"], n["mine"]["done"], n["mine"]["have"]), ({"email": 1, "phone": 1}, 0, 2))

    def test_what_happened_last(self) -> None:
        a = self.make(title="First")
        self.change(a, note="n")
        self.change(a, note="m", mailed_to="anna@customer.example")
        self.change(a, note="c", actor="portal:anna")
        self.change(a, status="resolved")
        self.change(a, status="resolved")
        self.change(a, status="open")
        ev = self.numbers()["events"]
        self.assertEqual([e["what"] for e in ev], ["reopened", "resolved", "customer", "answer", "note", "created"])
        self.assertEqual((ev[0]["by"], ev[0]["id"], ev[0]["title"]), ("mia", a, "First"))


class RouteTests(FleetCase):
    def test_asked_for(self) -> None:
        status, n = self.call("GET", "/api/v57/tickets/dashboard?days=7")
        self.assertEqual((status, n["days"], set(n["mine"])), (200, 7, {"have", "in_progress", "overdue", "done", "reopened", "answer"}))
        self.assertEqual(self.call("GET", "/api/v57/tickets/dashboard?customer=nobody")[1]["events"], [])
        self.assertEqual(self.call("GET", "/api/v57/tickets/dashboard", token=False)[0], 401)


if __name__ == "__main__":
    unittest.main()
