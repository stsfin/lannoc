"""The e-mails that Z9 sends to customers by itself: which go out, with the texts of Z9 or with own ones."""
from __future__ import annotations

import unittest
from unittest import mock

from test_ticket_mail import Case, tm, z9_tickets

import z9_ticket_mail_texts as texts  # noqa: E402  (test_ticket_mail sets the path)
from z9_page_text import ui_text  # noqa: E402
from z9_rmm_customers import save_customer  # noqa: E402


class _NowThread:
    """What the ticket desk does in the background, at once."""
    def __init__(self, target, **_):
        self.start = target


class TextTests(Case):
    def setUp(self) -> None:
        super().setUp()
        self.patch(tm.threading, "Thread", _NowThread)
        self.log: list[str] = []
        self.patch(z9_tickets, "on_change", lambda event, tkt: tm.tell(self.dir, lambda: self.settings, event, tkt, self.log.append))
        self.settings["ticketMail"].update(tellLogged=True, tellDone=True)

    def make(self, **body) -> dict:
        return z9_tickets.create_ticket(self.dir, {"title": "Scanner", "source": "phone", "requester_email": "anna@customer.example", "customer_name": "Synthetic Anna", **body}, actor="mia")["ticket"]

    def finish(self, tkt: dict, **body) -> None:
        z9_tickets.update_ticket(self.dir, {"id": tkt["id"], "status": "closed", **body}, actor="mia")

    def to_customer(self) -> list[str]:
        return [body.split("##\n\n")[-1] for to, _, body, _ in self.sent if to == "anna@customer.example"]

    def test_who_called_gets_the_number(self) -> None:
        tkt = self.make()
        self.assertEqual(self.to_customer(), [f"We have opened a ticket for your request. Its number is {tkt['id']}. To add something, reply to this e-mail."])
        self.assertEqual(self.sent[0][3]["Auto-Submitted"], "auto-generated")
        self.finish(tkt)
        self.assertIn(f"{tkt['id']} has been completed", self.to_customer()[1])
        self.sent.clear()
        for source in ("email", "tray", "customer_portal", "alert", "psa:zammad", "manual"):  # not entered for somebody who called
            self.make(source=source)
        self.make(requester_email="")
        self.settings["ticketMail"]["tellLogged"] = False
        self.make()
        self.assertEqual((self.sent, self.log), ([], []))

    def test_a_mail_gets_one_answer(self) -> None:
        self.take()
        self.assertEqual(len(self.sent), 1)
        self.assertIn("We have received your message", self.sent[0][2])

    def test_a_quiet_ticket(self) -> None:
        self.settings["ticketMail"]["notify"] = "tech@z9.example"
        tkt = self.make(no_mail=True)
        self.assertEqual((tkt["no_mail"], [m[0] for m in self.sent]), (True, ["tech@z9.example"]))  # the technicians still hear of it
        self.finish(tkt)
        self.assertEqual(self.to_customer(), [])
        loud = self.make(no_mail=True)
        z9_tickets.update_ticket(self.dir, {"id": loud["id"], "no_mail": False})
        self.finish(loud)
        self.assertEqual(len(self.to_customer()), 1)
        self.assertNotIn("no_mail", self.make(no_mail="yes"))

    def test_own_texts(self) -> None:
        self.settings["ticketMailTexts"] = {"logged": "Hello {name},\n\n{title} is {id}. {other}", "done": "Bye {name}!"}
        tkt = self.make(title="Hook {name} {id}")  # what a customer wrote is no placeholder
        self.assertEqual(self.to_customer()[-1], f"Hello Synthetic Anna,\n\nHook {{name}} {{id}} is {tkt['id']}. {{other}}")
        self.make(customer_name="anna@customer.example")  # nobody is called like that
        self.assertTrue(self.to_customer()[-1].startswith("Hello,\n"))
        self.finish(tkt, close_reason="solved")
        self.assertEqual(self.to_customer()[-1], "Bye Synthetic Anna!")
        n = len(self.sent)
        self.finish(self.make(), close_reason="spam")
        self.assertEqual(len(self.sent), n + 1)  # only the number

    def test_without_an_own_text_in_the_language_of_the_customer(self) -> None:
        cid = save_customer(self.dir, {"name": "Synthetic Oy", "contact": "anna@customer.example"})["customer"]["id"]
        rows = texts.list_customers(self.dir)["customers"]
        self.patch(texts, "list_customers", lambda _: {"customers": [{**c, "lang": "fi"} for c in rows]})
        tkt = self.make(customer_id=cid)
        self.finish(tkt)
        want = [ui_text("fi", texts.STANDARD[k][0], "").replace("{id}", tkt["id"]) for k in ("logged", "done")]
        self.assertEqual(self.to_customer(), want)

    def test_saving(self) -> None:
        def req(body=None, may=True):
            r = mock.Mock(data_dir=self.dir)
            r.body, r.settings, r.update_settings = (lambda **k: body), (lambda: self.settings), (lambda fn: fn(self.settings))
            r.http._report_admin_ok = lambda: may
            return r
        texts._route_texts_save(req({"own": {"done": "  Done {id}  \n\n", "logged": "", "nonsense": "x"}}))
        self.assertEqual(self.settings["ticketMailTexts"], {"done": "Done {id}"})
        r = req()
        texts._route_texts(r)
        self.assertEqual(r.send.call_args[0], (200, {"ok": True, "own": {"done": "Done {id}"}}))
        r = req(may=False)
        texts._route_texts(r)
        self.assertEqual(r.send.call_args[0][0], 403)
        with self.assertRaises(ValueError):
            texts._route_texts_save(req({"own": "x"}))


if __name__ == "__main__":
    unittest.main()
