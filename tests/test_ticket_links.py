"""Merging, splitting and linking tickets, and where the e-mails to a duplicate go. Everything is synthetic."""
from __future__ import annotations

import unittest

from test_ticket_mail import Case
import z9_tickets as tk
from msp_fleet_case import FleetCase
from z9_common import KeyedError
from z9_portal_access import portal_reply_ticket
from z9_ticket_links import link_tickets, merge_tickets, split_ticket


class LinkTests(Case):
    def make(self, actor: str = "tech", **kw) -> str:
        return tk.create_ticket(self.dir, {"title": "Synthetic", **kw}, actor=actor)["ticket"]["id"]

    def get(self, tid: str) -> dict:
        return next(t for t in self.tickets() if t["id"] == tid)

    def refused(self, key: str, *args) -> None:
        with self.assertRaises(KeyedError) as e:
            merge_tickets(self.dir, *args, "tech")
        self.assertEqual(e.exception.key, key)

    def test_merge_copies_the_messages_and_passes_later_mails_on(self) -> None:
        self.take(text="First report.")
        into = self.tickets()[0]["id"]
        self.take(subject="Again", text="Same thing.", mid="<m2@customer.example>", sender="bob@other.example")
        dup = next(t["id"] for t in self.tickets() if t["id"] != into)
        tk.update_ticket(self.dir, {"id": dup, "note": "for us"}, actor="tech")
        merge_tickets(self.dir, dup, into, "tech")
        d, i = self.get(dup), self.get(into)
        self.assertEqual((d["status"], d["close_reason"], d["merged_into"], i["status"]), ("closed", "duplicate", into, "open"))
        self.assertEqual([(n["author"], n["text"], n.get("from_ticket")) for n in i["notes"]], [("mail:bob@other.example", "Same thing.", dup), ("tech", "for us", dup)])
        # bob is no part of the other ticket, but was of his own; by number and by the mail he answers
        tk.update_ticket(self.dir, {"id": into, "status": "resolved"})
        self.assertEqual(self.take(sender="bob@other.example", subject=f"Re: [{dup}] Again", text="More.", mid="<m3@other.example>"), "note")
        self.assertEqual(self.take(sender="bob@other.example", subject="Re: Again", text="Even more.", mid="<m4@other.example>", In_Reply_To="<m2@customer.example>"), "note")
        self.assertEqual(self.take(sender="bob@other.example", subject=f"Re: [{dup}] Again", text="More.", mid="<m3@other.example>"), "again")
        self.assertEqual(([n["text"] for n in self.get(into)["notes"]][2:], self.get(into)["status"], self.get(dup)["status"]), (["More.", "Even more."], "open", "closed"))
        self.assertEqual(self.take(sender="eve@gmail.com", subject=f"Re: [{dup}]", mid="<e@gmail.com>"), "ticket", "a stranger still can't")
        self.refused("tktErrMerged", dup, into)
        self.refused("tktErrMerged", into, dup)
        self.refused("tktErrGone", into, "TKT-000000")
        # opened again, it is a ticket of its own
        tk.update_ticket(self.dir, {"id": dup, "status": "open"})
        self.assertNotIn("merged_into", self.get(dup))

    def test_customers_are_kept_apart(self) -> None:
        a, b, none = self.make(customer_id="a", customer_name="A", site="North"), self.make(customer_id="b", customer_name="B"), self.make()
        self.refused("tktErrMergeCust", a, b)
        merge_tickets(self.dir, a, none, "tech")
        self.assertEqual([self.get(none)[k] for k in ("customer_id", "customer_name", "site")], ["a", "A", "North"])
        with self.assertRaises(ValueError):
            merge_tickets(self.dir, b, b, "tech")

    def test_the_portal_and_the_tray_follow_too(self) -> None:
        into, dup = self.make(customer_id="a"), self.make("portal:anna", customer_id="a")
        merge_tickets(self.dir, dup, into, "tech")
        self.assertTrue(portal_reply_ticket(self.dir, "a", dup, "anna", "From the portal")["ok"])
        self.assertEqual(self.get(into)["notes"][-1]["text"], "From the portal")
        agent = {"agent_id": "syn", "hostname": "SYN-PC", "customer_id": "a"}
        mine = tk.take_support_request(self.dir, agent, "anna", "Help")["ticket"]["id"]
        merge_tickets(self.dir, mine, into, "tech")
        tk.take_support_request(self.dir, agent, "anna", "Help again")
        self.assertEqual(self.get(into)["notes"][-1]["text"], "Help again")

    def test_split(self) -> None:
        self.take()
        old = self.tickets()[0]["id"]
        self.take(subject=f"[{old}]", text="And the scanner.", mid="<m2@customer.example>")
        note = self.get(old)["notes"][0]["id"]
        new = split_ticket(self.dir, old, note, "Scanner", "tech")["ticket"]
        self.assertEqual([new[k] for k in ("title", "description", "created_by", "requester_email", "source")],
                         ["Scanner", "And the scanner.", "mail:anna@customer.example", "anna@customer.example", "email"])
        self.assertEqual((self.get(old)["links"], self.get(new["id"])["links"]), ([{"id": new["id"], "kind": "related"}], [{"id": old, "kind": "related"}]))
        self.assertEqual(len(self.get(old)["notes"]), 1)
        self.assertEqual(split_ticket(self.dir, old, "first", "", "tech")["ticket"]["description"], "It does not print.")
        with self.assertRaises(KeyedError):
            split_ticket(self.dir, old, "note_none", "", "tech")

    def test_links(self) -> None:
        a, b, c = self.make(), self.make(), self.make()
        link_tickets(self.dir, a, b, "parent")
        link_tickets(self.dir, a, c, "related")
        self.assertEqual((self.get(a)["links"], self.get(b)["links"]), ([{"id": b, "kind": "parent"}, {"id": c, "kind": "related"}], [{"id": a, "kind": "child"}]))
        link_tickets(self.dir, b, a, "related")
        self.assertEqual([self.get(x)["links"] for x in (a, b)], [[{"id": c, "kind": "related"}, {"id": b, "kind": "related"}], [{"id": a, "kind": "related"}]])
        link_tickets(self.dir, a, b, "")
        self.assertEqual(self.get(b)["links"], [])
        tk.delete_ticket(self.dir, c)
        self.assertEqual(self.get(a)["links"], [])
        for bad in ((a, a, "related"), (a, b, "nonsense")):
            with self.assertRaises(ValueError):
                link_tickets(self.dir, *bad)


class RouteTests(FleetCase):
    def test_both_tickets_have_to_be_theirs(self) -> None:
        import business_mode as bm
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        token = {}
        for name, group, limits in (("syn-op", "Operators", {"customers": [{"id": "syn-a", "sites": []}]}), ("syn-view", "Viewers", {})):
            bm.upsert_user({}, {"username": name, "password": "Synthetic-pass-1", "groupIds": [groups[group]], "limits": limits})
            token[name] = bm.login_user({}, name, "Synthetic-pass-1")["token"]
        a, a2, b = (tk.create_ticket(self.d, {"title": "Synthetic", "customer_id": c}, actor="x")["ticket"]["id"] for c in ("syn-a", "syn-a", "syn-b"))
        ask = lambda who, what, body: self.raw("POST", f"/api/v57/tickets/{what}", body, headers={"X-Z9-Token": token[who]})[0]  # noqa: E731
        for what, body in (("link", {"id": a, "other": b, "kind": "related"}), ("merge", {"id": a, "into": b}), ("split", {"id": b, "note": "first"})):
            self.assertEqual(ask("syn-op", what, body), 403, what)
        for what, body in (("link", {"id": a, "other": a2, "kind": "related"}), ("split", {"id": a, "note": "first"}), ("merge", {"id": a, "into": a2})):
            self.assertEqual(ask("syn-view", what, body), 403, what)
            self.assertEqual(ask("syn-op", what, body), 200, what)


if __name__ == "__main__":
    unittest.main()
