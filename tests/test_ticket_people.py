"""Tickets that wait until a date, tags, and who is told about a ticket. Everything is synthetic."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from msp_fleet_case import FleetCase
import z9_ticket_people as people
import z9_tickets as tk
from z9_common import KeyedError
from z9_enterprise_store import _load_state, _save_state, _STATE_LOCK
from z9_page_alerts import shown_alerts
from z9_portal_access import portal_reply_ticket
from z9_ticket_links import merge_tickets
from z9_ticket_pending import come_back, wait_until
from z9_ticket_tags import change_tags

PW = "Synthetic-pass-1"


class WaitAndTagTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def make(self, **kw) -> str:
        return tk.create_ticket(self.dir, {"title": "Synthetic", **kw}, actor="tech")["ticket"]["id"]

    def get(self, tid: str) -> dict:
        return next(t for t in tk.list_tickets(self.dir)["tickets"] if t["id"] == tid)

    def wait(self, tid: str, then: str) -> None:
        wait_until(self.dir, {"id": tid, "until": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(), "then": then}, "tech")

    def an_hour_later(self) -> None:
        with _STATE_LOCK:
            st = _load_state(self.dir)
            for t in st["tickets"]:
                if t.get("pending_until"):
                    t["pending_until"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
            _save_state(self.dir, st)

    def test_it_comes_back_or_closes(self) -> None:
        back, closes, answered, no_date = (self.make(customer_id="syn-a") for _ in range(4))
        self.wait(back, "open")
        self.wait(closes, "close")
        self.wait(answered, "close")
        wait_until(self.dir, {"id": no_date, "until": ""}, "tech")
        told: list[str] = []
        self.assertEqual(come_back(self.dir, told.append), [], "nothing is due yet")
        tk.update_ticket(self.dir, {"id": answered, "note": "Here it is"}, actor="mail:colleague@customer.example")
        self.an_hour_later()
        self.assertEqual(set(come_back(self.dir, lambda t: told.append(t["id"]))), {back, closes, answered})
        self.assertEqual([(self.get(x)["status"], self.get(x).get("close_reason")) for x in (back, closes, answered, no_date)],
                         [("open", None), ("closed", "no_reply"), ("open", None), ("pending", None)])
        self.assertEqual(set(told), {back, answered})
        self.assertFalse([k for x in (back, closes, answered) for k in self.get(x) if k.startswith("pending_")])
        self.assertEqual(come_back(self.dir, told.append), [])

    def test_another_state_forgets_the_date(self) -> None:
        tid = self.make(customer_id="syn-a")
        self.wait(tid, "close")
        portal_reply_ticket(self.dir, "syn-a", tid, "anna", "Any news?")
        self.assertEqual((self.get(tid)["status"], "pending_until" in self.get(tid)), ("open", False))
        for bad, error in (({"id": tid, "until": "2020-01-01T00:00:00Z"}, KeyedError), ({"id": tid, "until": "soon"}, ValueError)):
            with self.assertRaises(error):
                wait_until(self.dir, bad, "tech")
        self.assertFalse(wait_until(self.dir, {"id": "TKT-0"}, "tech")["ok"])

    def test_tags(self) -> None:
        a, b = self.make(), self.make()
        change_tags(self.dir, [a], "Printer,  second   floor ,printer", None)
        self.assertEqual(self.get(a)["tags"], ["Printer", "second floor"])
        change_tags(self.dir, [a, b], ["PRINTER", "new"], ["Second Floor"])
        self.assertEqual([self.get(x)["tags"] for x in (a, b)], [["Printer", "new"], ["Printer", "new"]])
        with self.assertRaises(KeyedError) as e:
            change_tags(self.dir, [a], [f"t{i}" for i in range(19)], None)
        self.assertEqual((e.exception.key, self.get(a)["tags"]), ("tktTagErrFull", ["Printer", "new"]))
        change_tags(self.dir, [b], "late", "printer")
        merge_tickets(self.dir, b, a, "tech")
        self.assertEqual(self.get(a)["tags"], ["Printer", "new", "late"])

    def test_names_in_a_text(self) -> None:
        names = ["mia", "mia.k", "Tom", "jo@syn.example"]
        for text, want in (("@mia look", ["mia"]), ("ask @MIA.K.", ["mia.k"]), ("(@tom), @mia.", ["mia", "Tom"]), ("mail x@mia.example or @miau", []), ("@jo@syn.example?", ["jo@syn.example"])):
            self.assertEqual(people.named_in(text, names), want, text)


class ToldTests(FleetCase):
    def setUp(self) -> None:
        super().setUp()
        import business_mode as bm
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        self.token = {}
        for name, group, limits in (("syn-tech", "Operators", {}), ("syn-one", "Operators", {"customers": [{"id": "syn-a", "sites": []}]}), ("syn-admin", "Administrators", {})):
            bm.upsert_user({}, {"username": name, "displayName": name.title(), "password": PW, "groupIds": [groups[group]], "limits": limits})
            self.token[name] = bm.login_user({}, name, PW)["token"]
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("v43Push", None))

    def ask(self, who: str, what: str, body: dict) -> tuple[int, dict]:
        return self.call("POST", f"/api/v57/tickets/{what}", body, headers={"X-Z9-Token": self.token[who]})

    def alerts(self, who: str, tid: str) -> list[str]:
        """About this ticket: the synthetic ones of FleetCase are new tickets too."""
        rows = shown_alerts(self.d, self.sm._read_settings_under_lock(), who)
        return [a["titleKey"] for a in rows if (a.get("params") or {}).get("ticket") == tid]

    def test_a_note_tells_who_it_names(self) -> None:
        with mock.patch.object(people, "tell_new"):
            b = tk.create_ticket(self.d, {"title": "Synthetic", "customer_id": "syn-b"}, actor="x")["ticket"]["id"]
        with mock.patch("z9_mobile_push.send_to_people", return_value=([], [])) as push:
            st, res = self.ask("syn-tech", "update", {"id": b, "note": "@syn-admin @syn-one @syn-tech @nobody please"})
        self.assertEqual((st, res["named"]), (200, {"told": ["Syn-Admin"], "blocked": ["Syn-One"]}))
        self.assertEqual([self.alerts(x, b) for x in self.token], [[], [], ["pageAlertMention"]])
        with mock.patch("z9_mobile_push.send_to_people", return_value=([], [])) as to_tech:
            self.ask("syn-admin", "update", {"id": b, "note": "@syn-tech and @syn-one"})
        self.assertEqual([to_tech.call_args.args[4](x) for x in ("syn-admin", "syn-one", "syn-tech")], [False, False, True], "a technician too, if they may see it")
        listens, url = push.call_args.args[4], push.call_args.kwargs["url"]
        self.assertEqual(([listens(x) for x in ("syn-admin", "syn-one", "syn-tech")], url), ([True, False, False], f"/tickets/{b}"))
        with mock.patch("z9_mobile_push.send_to_people", return_value=([], [])) as push, mock.patch("z9_alert_routing.is_in_quiet_hours", return_value=True):
            self.ask("syn-admin", "update", {"id": b, "note": "@syn-tech thanks"})
        self.assertEqual((push.call_count, self.alerts("syn-tech", b)), (0, ["pageAlertMention"] * 2), "the quiet hours count for phones, not for open pages")

    def test_a_new_ticket_and_one_that_comes_back(self) -> None:
        settings = (self.sm._read_settings_under_lock, self.sm._update_settings_under_lock)
        ticket = {"id": "TKT-00AA00", "title": "Synthetic", "customer_id": "syn-b", "created_by": "syn-tech", "assignee": "SYN-tech"}
        with mock.patch("z9_mobile_push.send_to_people", return_value=([], [])), mock.patch.object(people.threading, "Thread", _AtOnce):
            people.tell_new(self.d, *settings, ticket, self.fail)
            self.assertEqual([self.alerts(x, "TKT-00AA00") for x in self.token], [[], [], ["pageAlertTktNew"]])
            people.tell_back(self.d, *settings, ticket)
            people.tell_back(self.d, *settings, {**ticket, "assignee": "somebody of the helpdesk"})
            people.tell_back(self.d, *settings, {**ticket, "assignee": "syn-one"})
        self.assertEqual([self.alerts(x, "TKT-00AA00") for x in self.token], [["pageAlertTktBack"], [], ["pageAlertTktNew"]])

    def test_who_may_tag_and_let_wait(self) -> None:
        a, b = (tk.create_ticket(self.d, {"title": "Synthetic", "customer_id": c}, actor="x")["ticket"]["id"] for c in ("syn-a", "syn-b"))
        until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        self.assertEqual([self.ask("syn-one", "tags", {"ids": ids, "add": "x"})[0] for ids in ([a], [a, b], [])], [200, 403, 400])
        self.assertEqual([self.ask("syn-one", "pending", {"id": x, "until": until})[0] for x in (a, b)], [200, 403])
        seen = self.call("GET", "/api/v57/tickets/dashboard", headers={"X-Z9-Token": self.token["syn-one"]})[1]["events"]
        self.assertEqual({a, b} & {e["id"] for e in seen}, {a}, "the overview shows only the tickets of this customer")


class _AtOnce:
    """A thread that is over when it was started."""
    def __init__(self, target, args=(), kwargs=None, **_kw) -> None:
        self.run = lambda: target(*args, **(kwargs or {}))

    def start(self) -> None:
        self.run()


if __name__ == "__main__":
    unittest.main()
