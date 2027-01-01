"""Checklists of tickets and their templates. Everything is synthetic."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from msp_fleet_case import FleetCase
import z9_tickets as tk
from z9_common import KeyedError
from z9_ticket_checklist import change_checklist, save_template, templates
from z9_ticket_links import merge_tickets


class ChecklistTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def make(self, **kw) -> str:
        return tk.create_ticket(self.dir, {"title": "Synthetic", **kw}, actor="tech")["ticket"]["id"]

    def rows(self, tid: str) -> list[dict]:
        return next(t for t in tk.list_tickets(self.dir)["tickets"] if t["id"] == tid)["checklist"]

    def texts(self, tid: str) -> list[str]:
        return [x.get("text") or x["ticket"] for x in self.rows(tid)]

    def test_items(self) -> None:
        tid = self.make()
        change = lambda **kw: change_checklist(self.dir, {"id": tid, **kw}, "tech")  # noqa: E731
        change(add="  One \n\n Two")
        change(add=["Three"])
        one, two, three = (x["id"] for x in self.rows(tid))
        change(item=one, done=True)
        row = self.rows(tid)[0]
        self.assertEqual((row["done"], row["done_by"], bool(row["done_at"]), self.rows(tid)[1]["done"]), (True, "tech", True, False))
        change(item=one, done=False)
        self.assertNotIn("done_by", self.rows(tid)[0])
        change(item=one, move=-1)
        change(item=three, move=-1)
        change(item=two, text="Second")
        change(item=two, text="  ")
        self.assertEqual(self.texts(tid), ["One", "Three", "Second"])
        change(item=three, remove=True)
        self.assertEqual(self.texts(tid), ["One", "Second"])
        for kw, key in (({"item": three, "done": True}, "tktListErrGone"), ({"add": ["x"] * 99}, "tktListErrFull"), ({"use": "list_none"}, "tktListErrGone"), ({"id": "TKT-0", "add": "x"}, "tktErrGone")):
            with self.assertRaises(KeyedError) as e:
                change(**kw)
            self.assertEqual(e.exception.key, key)

    def test_an_item_that_is_a_ticket(self) -> None:
        tid, far, other = self.make(), self.make(title="Order the laptop"), self.make()
        for _ in range(2):
            change_checklist(self.dir, {"id": tid, "add_ticket": far}, "tech")
        self.assertEqual([x["done"] for x in self.rows(tid)], [False])
        item = self.rows(tid)[0]["id"]
        with self.assertRaises(ValueError):
            change_checklist(self.dir, {"id": tid, "item": item, "done": True}, "tech")
        with self.assertRaises(ValueError):
            change_checklist(self.dir, {"id": tid, "add_ticket": tid}, "tech")
        merge_tickets(self.dir, far, other, "tech")
        self.assertFalse(self.rows(tid)[0]["done"], "the work goes on in the other ticket")
        tk.update_ticket(self.dir, {"id": other, "status": "resolved"})
        self.assertTrue(self.rows(tid)[0]["done"])
        tk.delete_ticket(self.dir, far)
        self.assertEqual((self.texts(tid), self.rows(tid)[0]["done"]), (["Order the laptop"], False))

    def test_templates(self) -> None:
        new = save_template(self.dir, {"name": "New employee", "items": "Account\nLaptop", "ways": ["phone", "nonsense"]})["template"]
        visit = save_template(self.dir, {"name": "Visit", "items": ["Backups"], "ways": ["phone"]})["template"]
        self.assertEqual((new["ways"], [x["name"] for x in templates(self.dir)]), (["phone"], ["New employee", "Visit"]))
        self.assertEqual(self.texts(self.make(source="phone", checklist=visit["id"])), ["Backups", "Account", "Laptop"])
        self.assertEqual(self.texts(self.make(source="email")), [])
        self.assertEqual(self.texts(self.make(source="flow", checklist="new EMPLOYEE")), ["Account", "Laptop"])
        self.assertEqual(tk.create_ticket(self.dir, {"title": "x", "checklist": "Gone"})["checklist_missing"], "Gone")
        tid = self.make()
        change_checklist(self.dir, {"id": tid, "use": new["id"]}, "tech")
        with self.assertRaises(KeyedError) as e:
            save_template(self.dir, {"name": "visit", "items": "x"})
        self.assertEqual(e.exception.key, "tktListErrName")
        save_template(self.dir, {"id": visit["id"], "name": "visit", "items": "x"})
        for bad in ({"name": "", "items": "x"}, {"name": "x", "items": " \n "}):
            with self.assertRaises(ValueError):
                save_template(self.dir, bad)
        save_template(self.dir, {"id": new["id"], "delete": True})
        self.assertEqual((self.texts(tid), [x["name"] for x in templates(self.dir)]), (["Account", "Laptop"], ["visit"]))

    def test_merge_takes_the_items_along(self) -> None:
        a, b = self.make(), self.make()
        change_checklist(self.dir, {"id": a, "add": "From a"}, "tech")
        change_checklist(self.dir, {"id": a, "add_ticket": b}, "tech")
        change_checklist(self.dir, {"id": b, "add": "From b"}, "tech")
        merge_tickets(self.dir, a, b, "tech")
        self.assertEqual(self.texts(b), ["From b", "From a"])


class RouteTests(FleetCase):
    def test_who_may_change_them(self) -> None:
        import business_mode as bm
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups({})["groups"]}
        token = {}
        for name, group, limits in (("syn-all", "Operators", {}), ("syn-one", "Operators", {"customers": [{"id": "syn-a", "sites": []}]}), ("syn-view", "Viewers", {})):
            bm.upsert_user({}, {"username": name, "password": "Synthetic-pass-1", "groupIds": [groups[group]], "limits": limits})
            token[name] = bm.login_user({}, name, "Synthetic-pass-1")["token"]
        a, b = (tk.create_ticket(self.d, {"title": "Synthetic", "customer_id": c}, actor="x")["ticket"]["id"] for c in ("syn-a", "syn-b"))
        ask = lambda who, what, body: self.raw("POST", f"/api/v57/tickets/{what}", body, headers={"X-Z9-Token": token[who]})[0]  # noqa: E731
        self.assertEqual([ask(w, "checklist", {"id": a, "add": "x"}) for w in token], [200, 200, 403])
        self.assertEqual([ask("syn-one", "checklist", x) for x in ({"id": b, "add": "x"}, {"id": a, "add_ticket": b})], [403, 403])
        self.assertEqual([ask(w, "checklist-template", {"name": w, "items": "x"}) for w in token], [200, 403, 403])


if __name__ == "__main__":
    unittest.main()
