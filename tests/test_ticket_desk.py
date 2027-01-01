"""The ticket desk: how a ticket came in, the last contact with the customer, closing with a reason, several tickets at once, and help asked for
with the tray icon of the agent. All tickets, customers and endpoints are synthetic."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for d in sorted({p.parent for p in (ROOT / "modules").rglob("*.py")}):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import z9_rmm_agent as rmm  # noqa: E402
import z9_ticket_mail as tm  # noqa: E402
import z9_tickets as tk  # noqa: E402
from msp_fleet_case import FleetCase  # noqa: E402


class DeskTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_desk_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        p = mock.patch.object(tk, "on_change", None)
        p.start()
        self.addCleanup(p.stop)

    def make(self, **kw) -> dict:
        return tk.create_ticket(self.d, {"title": "Synthetic", **kw}, actor=kw.pop("actor", "tech"))["ticket"]

    def get(self, tid: str) -> dict:
        return next(t for t in tk.list_tickets(self.d)["tickets"] if t["id"] == tid)

    def test_how_it_came_in(self) -> None:
        for source, way in (("phone", "phone"), ("call", "call"), ("person", "person"), ("email", "email"), ("tray", "tray"), ("customer_portal", "portal"),
                            ("syslog", "alert"), ("flow", "flow"), ("psa:zammad", "helpdesk"), ("", "other"), ("something-old", "other")):
            self.assertEqual(self.get(self.make(source=source)["id"])["way_in"], way, source)

    def test_last_contact_counts_only_what_the_customer_wrote_or_got(self) -> None:
        t = self.make(source="email")
        times = iter(f"2030-01-0{n}T00:00:00Z" for n in range(1, 9))
        with mock.patch.object(tk, "_now_iso_utc", lambda: next(times)):
            self.assertEqual(self.get(t["id"])["last_contact_at"], t["created_at"])
            for body, actor in (({"note": "from them"}, "mail:a@syn.example"), ({"note": "to them", "mailed_to": "a@syn.example"}, "tech"), ({"note": "for us"}, "tech")):
                before = self.get(t["id"])["last_contact_at"]
                tk.update_ticket(self.d, {"id": t["id"], **body}, actor=actor)
                after = self.get(t["id"])
                if body["note"] == "for us":
                    self.assertEqual(after["last_contact_at"], before)
                else:
                    self.assertEqual(after["last_contact_at"], after["notes"][-1]["at"])

    def test_a_reason_stays_until_the_ticket_is_open_again(self) -> None:
        tid = self.make()["id"]
        tk.update_ticket(self.d, {"id": tid, "status": "closed", "close_reason": "nonsense"})
        self.assertNotIn("close_reason", self.get(tid))
        tk.update_ticket(self.d, {"id": tid, "status": "closed", "close_reason": "spam"})
        self.assertEqual(self.get(tid)["close_reason"], "spam")
        tk.update_ticket(self.d, {"id": tid, "note": "still closed"})
        self.assertEqual(self.get(tid)["close_reason"], "spam")
        tk.update_ticket(self.d, {"id": tid, "status": "open"})
        self.assertNotIn("close_reason", self.get(tid))

    def test_another_customer_takes_the_site_away(self) -> None:
        tid = self.make(customer_id="a", customer_name="Synthetic A", site="North")["id"]
        tk.update_ticket(self.d, {"id": tid, "customer_id": "a", "customer_name": "Synthetic A"})
        self.assertEqual(self.get(tid)["site"], "North")
        tk.update_ticket(self.d, {"id": tid, "customer_id": "b", "customer_name": "Synthetic B"})
        self.assertEqual([self.get(tid).get(k) for k in ("customer_id", "customer_name", "site")], ["b", "Synthetic B", ""])
        tk.update_ticket(self.d, {"id": tid, "site": "South"})
        self.assertEqual(self.get(tid)["site"], "South")

    def test_the_customer_hears_of_solved_tickets_but_not_of_spam(self) -> None:
        settings = {"mail": {"provider": "smtp", "smtpHost": "mail.z9.example", "from": "help@z9.example"}, "ticketMail": {"enabled": True, "tellDone": True}}
        sent = []
        with mock.patch.object(tm, "send_report_email", lambda cfg, *a, **k: sent.append(cfg["to"]) or {"ok": True}):
            for reason in ("solved", "no_reply", "spam", "duplicate"):
                t = self.make(requester_email=f"{reason}@syn.example")
                t = tk.update_ticket(self.d, {"id": t["id"], "status": "closed", "close_reason": reason})["ticket"]
                tm.tell(self.d, lambda: settings, "done", t, print)
            self.assertEqual(sent, ["solved@syn.example", "no_reply@syn.example"])
            # a ticket that starts with an e-mail from us: its own text is sent, and no second copy of it is kept
            t = self.make(requester_email="new@syn.example", description="Hello " * 500, source="email")
            res = tm.reply(self.d, settings, t["id"], "", "tech", first=True)
            self.assertTrue(res["ok"], res)
            self.assertEqual((sent[-1], self.get(t["id"])["mailed_to"], self.get(t["id"])["notes"]), ("new@syn.example", "new@syn.example", []))

    def test_help_asked_for_in_the_tray(self) -> None:
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"]["syn"] = {"agent_id": "syn", "hostname": "SYN-PC", "customer_id": "a", "customer_name": "Synthetic A", "site": "North"}
            rmm._save_state(self.d, st)
        ask = lambda user, text: self.assertTrue(rmm.handle_support_request(self.d, {"agent_id": "syn", "user": user, "message": text})["ok"])  # noqa: E731
        ask("anna", "The printer is stuck\nSecond line")
        ask("anna", "Still stuck")
        ask("bob", "No sound")
        bob, anna = tk.list_tickets(self.d)["tickets"]
        self.assertEqual([anna.get(k) for k in ("title", "way_in", "created_by", "hostname", "agent_id", "customer_id", "customer_name", "site")],
                         ["The printer is stuck", "tray", "tray:anna", "SYN-PC", "syn", "a", "Synthetic A", "North"])
        self.assertEqual(([n["text"] for n in anna["notes"]], bob["title"]), (["Still stuck"], "No sound"))
        tk.update_ticket(self.d, {"id": anna["id"], "status": "closed", "close_reason": "solved"})
        ask("anna", "Now the scanner")
        self.assertEqual(len(tk.list_tickets(self.d)["tickets"]), 3, "a closed ticket is not written to")


class RouteTests(FleetCase):
    def test_the_address_of_a_ticket_leads_to_the_page(self) -> None:
        import http.client
        for path, answer in (("/tickets/TKT-12AB34", (302, "/?ticket=TKT-12AB34")), ("/tickets/TKT-1/../x", (404, None)), ("/tickets/x", (404, None))):
            con = http.client.HTTPConnection(self.base.split("//")[1], timeout=10)
            self.addCleanup(con.close)
            con.request("GET", path)
            r = con.getresponse()
            self.assertEqual((r.status, r.getheader("Location")), answer, path)

    def test_several_at_once_only_where_one_may(self) -> None:
        import business_mode as bm
        self.sm._auth_throttle._state.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        group = next(g["id"] for g in bm.list_users_and_groups({})["groups"] if g["name"] == "Administrators")
        bm.upsert_user({}, {"username": "syn-tech", "password": "Synthetic-pass-1", "groupIds": [group], "limits": {"customers": [{"id": "syn-a", "sites": []}]}})
        tok = bm.login_user({}, "syn-tech", "Synthetic-pass-1")["token"]
        ids = [tk.create_ticket(self.d, {"title": "Synthetic", "customer_id": c}, actor="x")["ticket"]["id"] for c in ("syn-a", "syn-a", "syn-b")]
        bulk = lambda body: self.raw("POST", "/api/v57/tickets/bulk", body, headers={"X-Z9-Token": tok, "X-Z9-Rmm-Group": "ugrp_admins"})[0]  # noqa: E731
        now = lambda: [next(t for t in tk.list_tickets(self.d)["tickets"] if t["id"] == i) for i in ids]  # noqa: E731
        self.assertEqual(bulk({"ids": ids, "status": "closed"}), 403)
        self.assertEqual([t["status"] for t in now()], ["open"] * 3, "nothing is changed when one of them is not theirs")
        self.assertEqual(bulk({"ids": ids[:2], "status": "closed", "close_reason": "spam", "title": "not this way"}), 200)
        self.assertEqual([(t["status"], t.get("close_reason"), t["title"]) for t in now()], [("closed", "spam", "Synthetic")] * 2 + [("open", None, "Synthetic")])
        self.assertEqual(bulk({"ids": ids[:2], "assignee": "syn-tech"}), 200)
        self.assertEqual([t["assignee"] for t in now()][:2], ["syn-tech"] * 2)
        for body in ({"ids": []}, {"ids": ids[:1]}, {"status": "closed"}, {"ids": "x", "status": "closed"}):
            self.assertEqual(bulk(body), 400, body)
        st, raw, _ = self.raw("POST", "/api/v57/tickets/update", {"id": ids[0], "requester_email": "no address"}, headers={"X-Z9-Token": tok, "X-Z9-Rmm-Group": "ugrp_admins"})
        self.assertEqual(st, 400, raw)
        self.assertIn(b"emlErrAddress", raw)


if __name__ == "__main__":
    unittest.main()
