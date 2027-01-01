"""Tickets by e-mail, with synthetic mail servers: in over IMAP, Gmail and Microsoft 365, and the answers out."""
from __future__ import annotations

import base64
import datetime
import email
import email.policy
import imaplib
import io
import json
import re
import socketserver
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for d in sorted({p.parent for p in (ROOT / "modules").rglob("*.py")}):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import z9_mail_reader as reader  # noqa: E402
import z9_ticket_mail as tm  # noqa: E402
import z9_tickets  # noqa: E402
from z9_rmm_customers import save_customer  # noqa: E402

REAL_IMAP = imaplib.IMAP4


def letter(sender: str = "Synthetic Anna <anna@customer.example>", subject: str = "Printer is broken", text: str = "It does not print.", mid: str = "<m1@customer.example>",
           html: str = "", files: tuple[str, ...] = (), **headers: str) -> bytes:
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = sender, "help@z9.example", subject, mid
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    if text:
        m.set_content(text)
    if html:
        (m.add_alternative if text else m.set_content)(html, subtype="html")
    for name in files:
        m.add_attachment(b"synthetic", maintype="application", subtype="pdf", filename=name)
    return m.as_bytes()


class ImapServer(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = True, True

    def __init__(self) -> None:
        self.box: dict[int, bytes] = {}
        self.validity, self.seen_commands = 7, []
        super().__init__(("127.0.0.1", 0), ImapSession)
        threading.Thread(target=self.serve_forever, daemon=True).start()


class ImapSession(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        def say(text: str) -> None:
            self.wfile.write(text.encode() + b"\r\n")
        srv = self.server
        say("* OK syn")
        for raw in self.rfile:
            tag, _, cmd = raw.decode().strip().partition(" ")
            srv.seen_commands.append(cmd)
            up = cmd.upper()
            if up.startswith("CAPABILITY"):
                say("* CAPABILITY IMAP4rev1")
            elif up.startswith("LOGIN") and "syn-pw" not in cmd:
                say(f"{tag} NO [AUTHENTICATIONFAILED] wrong password")
                continue
            elif up.startswith("EXAMINE"):
                say(f"* {len(srv.box)} EXISTS")
                say(f"* OK [UIDVALIDITY {srv.validity}] ok")
            elif up.startswith("UID SEARCH"):
                found = sorted(srv.box)
                m = re.search(r"UID (\d+):\*", cmd[10:])
                if m:  # as a real server does it: "9:*" also finds 8 when 8 is the last one
                    found = [u for u in found if u >= int(m.group(1))] or found[-1:]
                say("* SEARCH " + " ".join(map(str, found)))
            elif up.startswith("UID FETCH"):
                uid = int(cmd.split()[2])
                body = srv.box.get(uid)
                if body is not None:
                    self.wfile.write(f"* 1 FETCH (UID {uid} BODY[]<0> {{{len(body)}}}\r\n".encode() + body + b")\r\n")
            elif up.startswith("LOGOUT"):
                say("* BYE")
                say(f"{tag} OK")
                return
            say(f"{tag} OK done")


class Case(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_tkm_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.sent: list[tuple[str, str, str, dict]] = []
        self.answer: dict = {"ok": True}

        self.pages: list[tuple[str, list]] = []  # the same e-mails as HTML, with their pictures

        def send(cfg, subject, body, atts, headers=None, html="", pictures=()):
            self.sent.append((cfg["to"], subject, body, headers or {}))
            self.files = atts
            self.pages.append((html, list(pictures)))
            return dict(self.answer)
        self.patch(tm, "send_report_email", send)
        self.patch(tm, "_recent", {})
        self.patch(z9_tickets, "on_change", None)
        self.settings = {"mail": {"provider": "smtp", "smtpHost": "mail.z9.example", "from": "help@z9.example"},
                         "ticketMail": {"enabled": True, "confirm": True, "who": "all", "imapHost": "127.0.0.1", "imapUser": "help@z9.example", "imapPassword": "syn-pw"}}

    def patch(self, where, name, value) -> None:
        p = mock.patch.object(where, name, value)
        p.start()
        self.addCleanup(p.stop)

    def tickets(self) -> list[dict]:
        return z9_tickets.list_tickets(self.dir)["tickets"]

    def take(self, **kw) -> str:
        return tm.take(self.dir, self.settings, letter(**kw))


class TicketTests(Case):
    def test_a_mail_opens_a_ticket_and_the_sender_gets_its_number(self) -> None:
        self.assertEqual(self.take(files=("photo.pdf",)), "ticket")
        t = self.tickets()[0]
        self.assertEqual((t["title"], t["requester_email"], t["source"], t["customer_name"], t["created_by"], t["status"]),
                         ("Printer is broken", "anna@customer.example", "email", "Synthetic Anna", "mail:anna@customer.example", "open"))
        self.assertEqual((t["description"], [x["name"] for x in t["files"]]), ("It does not print.", ["photo.pdf"]))
        to, subject, body, headers = self.sent[0]
        self.assertEqual((to, subject), ("anna@customer.example", f"[{t['id']}] Printer is broken"))
        self.assertIn(t["id"], body)
        self.assertTrue(body.startswith("##- "))
        self.assertEqual((headers["Auto-Submitted"], headers["X-Z9-Auto"], headers["In-Reply-To"]), ("auto-generated", "1", "<m1@customer.example>"))
        self.assertEqual(self.take(), "again")
        self.assertEqual(len(self.tickets()), 1)

    def test_an_answer_becomes_a_note_and_opens_the_ticket_again(self) -> None:
        self.take()
        tid, ack = self.tickets()[0]["id"], self.sent[0][3]["Message-ID"]
        z9_tickets.update_ticket(self.dir, {"id": tid, "status": "resolved"})
        quoted = "Still broken.\n\nOn Fri, 1 Jan 2027 at 10:00, Help <help@z9.example> wrote:\n\n> ##- Write your reply above this line -##\n>\n> We have received"
        self.assertEqual(self.take(subject=f"Re: [{tid}] Printer is broken", text=quoted, mid="<m2@customer.example>"), "note")
        t = self.tickets()[0]
        self.assertEqual((t["status"], [(n["author"], n["text"]) for n in t["notes"]]), ("open", [("mail:anna@customer.example", "Still broken.")]))
        # without the number in the subject the mail it answers names the ticket
        self.assertEqual(self.take(subject="Re: Printer", mid="<m3@customer.example>", In_Reply_To=ack), "note")
        # a colleague of the same company too
        self.assertEqual(self.take(sender="bob@customer.example", subject=f"[{tid}]", mid="<m4@customer.example>"), "note")
        self.assertEqual(len(self.tickets()), 1)

    def test_a_stranger_who_guesses_the_number_does_not_get_into_the_ticket(self) -> None:
        self.take(sender="anna@gmail.com")
        tid = self.tickets()[0]["id"]
        self.assertEqual(self.take(sender="eve@gmail.com", subject=f"Re: [{tid}] x", mid="<e@gmail.com>"), "ticket")
        self.assertEqual([len(t["notes"]) for t in self.tickets()], [0, 0])

    def test_no_endless_answers(self) -> None:
        for why, kw in (("reply", {"Auto_Submitted": "auto-replied"}), ("reply", {"X_Z9_Auto": "1"}), ("list", {"List_Id": "<news.example>"}), ("list", {"Precedence": "bulk"}),
                        ("bounce", {"sender": "MAILER-DAEMON@mx.example"}), ("bounce", {"Return_Path": "<>"}), ("own", {"sender": "Help@z9.example"}), ("own", {"sender": "nobody"})):
            self.assertEqual(self.take(**kw), why, kw)
        self.assertEqual((self.tickets(), self.sent), ([], []))
        # a device that reports a fault: a ticket, but no answer to it
        self.assertEqual(self.take(sender="no-reply@nas.example"), "ticket")
        self.assertEqual(self.take(sender="nas@nas.example", mid="<n2@x>", Auto_Submitted="auto-generated"), "ticket")
        self.assertEqual(self.sent, [])
        self.assertEqual([self.take(sender="loop@x.example", mid=f"<{i}@x>") for i in range(12)], ["ticket"] * 10 + ["many"] * 2)

    def test_customers(self) -> None:
        a = save_customer(self.dir, {"name": "Synthetic Ltd", "contact": "Anna, anna@customer.example, 555-0100"})["customer"]
        b = save_customer(self.dir, {"name": "Synthetic Shop", "contact": "owner@gmail.com"})["customer"]
        self.take(sender="bob@customer.example")
        self.take(sender="owner@gmail.com", mid="<2@x>")
        self.take(sender="other@gmail.com", mid="<3@x>")
        by = {t["requester_email"]: t["customer_id"] for t in self.tickets()}
        self.assertEqual(by, {"bob@customer.example": a["id"], "owner@gmail.com": b["id"], "other@gmail.com": ""})
        self.settings["ticketMail"]["who"] = "known"
        self.assertEqual([self.take(sender="other@gmail.com", mid="<4@x>"), self.take(mid="<5@x>")], ["unknown", "ticket"])

    def test_reply_of_a_technician(self) -> None:
        self.take()
        tid = self.tickets()[0]["id"]
        self.settings["mail"]["from"] = "Support <support@z9.example>"
        res = tm.reply(self.dir, self.settings, tid, "New toner is on its way.", "tech1")
        self.assertTrue(res["ok"], res)
        to, subject, body, headers = self.sent[-1]
        self.assertEqual((to, subject, headers["Reply-To"], "X-Z9-Auto" in headers), ("anna@customer.example", f"[{tid}] Printer is broken", "help@z9.example", False))
        self.assertTrue(body.endswith("New toner is on its way."))
        note = self.tickets()[0]["notes"][0]
        self.assertEqual((note["author"], note["text"], note["mailed_to"]), ("tech1", "New toner is on its way.", "anna@customer.example"))
        self.answer = {"ok": False, "error": "Synthetic refusal"}
        self.assertFalse(tm.reply(self.dir, self.settings, tid, "x", "tech1")["ok"])
        self.assertEqual(len(self.tickets()[0]["notes"]), 1, "a reply that was not sent is not a note")
        own = z9_tickets.create_ticket(self.dir, {"title": "By hand"})["ticket"]["id"]
        self.assertEqual([tm.reply(self.dir, self.settings, x, y, "t").get("error_key") for x, y in ((own, "x"), (tid, " "), ("nope", "x"))], ["tktMailErrNobody", "errFillFields", None])
        self.settings["mail"] = {}
        self.assertEqual(tm.reply(self.dir, self.settings, tid, "x", "t")["error_key"], "tktMailErrSetUp")

    def test_signature_of_whoever_writes(self) -> None:
        self.take()
        tid = self.tickets()[0]["id"]
        self.assertNotIn("-- \n", self.sent[-1][2], "an e-mail that Z9 sends by itself has none")
        (self.dir / "profiles.json").write_text('{"vera": {"signature": "Vera Synthetic\\n+358 0000"}, "": {"signature": "The desk"}}', "utf-8")
        for who, end in (("Vera", "On its way.\n\n-- \nVera Synthetic\n+358 0000"), ("Admin PIN", "On its way.\n\n-- \nThe desk"), ("tom", "On its way.")):
            self.assertTrue(tm.reply(self.dir, self.settings, tid, "On its way.", who)["ok"])
            self.assertTrue(self.sent[-1][2].endswith(end), self.sent[-1][2])
            self.assertEqual(self.tickets()[0]["notes"][-1]["text"], "On its way.", "the ticket keeps the answer alone")

    def test_who_is_told(self) -> None:
        said = threading.Event()

        def run(event: str, ticket: dict) -> None:
            said.clear()
            before = {t.ident for t in threading.enumerate()}
            tm.tell(self.dir, lambda: self.settings, event, ticket, lambda x: None)
            for t in threading.enumerate():
                if t.ident not in before:
                    t.join(10)
        self.settings["ticketMail"].update(notify="tech@z9.example, two@z9.example", confirm=False)
        self.patch(z9_tickets, "on_change", run)
        self.take()
        t = self.tickets()[0]
        self.assertEqual([(x[0], x[1]) for x in self.sent], [("tech@z9.example, two@z9.example", f"[{t['id']}] Printer is broken")])
        self.assertIn("anna@customer.example", self.sent[0][2])
        z9_tickets.update_ticket(self.dir, {"id": t["id"], "status": "resolved"})
        self.assertEqual(len(self.sent), 1)
        self.settings["ticketMail"]["tellDone"] = True
        z9_tickets.update_ticket(self.dir, {"id": t["id"], "status": "closed"})
        self.assertEqual(len(self.sent), 1, "it was done already")
        z9_tickets.update_ticket(self.dir, {"id": t["id"], "status": "open"})
        z9_tickets.update_ticket(self.dir, {"id": t["id"], "status": "resolved"})
        self.assertEqual((self.sent[1][0], t["id"] in self.sent[1][2]), ("anna@customer.example", True))
        # a technician who answers the notice writes a note
        self.assertEqual(self.take(sender="tech@z9.example", subject=f"Re: [{t['id']}]", mid="<t@z9>"), "note")
        self.assertEqual(self.tickets()[0]["status"], "resolved")


class ParseTests(unittest.TestCase):
    def test_html_and_odd_mail(self) -> None:
        got = reader.parse(letter(text="", html="<html><head><style>p{}</style><title>t</title></head><body><p>Hello&nbsp;there</p><div>Line<br>two</div><script>x()</script></body></html>"))
        self.assertEqual(got["text"], "Hello there\n\nLine\ntwo")
        odd = b"From: =?utf-8?q?J=C3=A4rvi?= <J@Example.com>\r\nSubject: =?iso-8859-1?q?P=E4iv=E4?=\r\nContent-Type: text/plain; charset=nonsense\r\n\r\nhei\xff\r\n"
        got = reader.parse(odd)
        self.assertEqual((got["from"], got["name"], got["subject"], got["text"][:3]), ("j@example.com", "Järvi", "Päivä", "hei"))
        for raw in (b"", b"\x00\xff", b"From: a\r\n\r\n", letter(files=("a.pdf", "b.pdf"))[:600]):
            reader.parse(raw)

    def test_only_the_reply(self) -> None:
        cases = {
            "Yes.\n\n-----Original Message-----\nFrom: x": "Yes.",
            "Yes.\n\nVon: Help\nGesendet: Freitag\nAn: Anna\nBetreff: x\n\n##- Schreiben Sie darüber -##\nold": "Yes.",
            "Yes.\n\nAm Fr., 1. Jan. 2027 um 10:00 Uhr schrieb Help\n<help@z9.example>:\n> ##- x -##": "Yes.",
            "Two things:\n1. a\n2. b": "Two things:\n1. a\n2. b",
            "Please do these things:": "Please do these things:",
            "> only quoted": "> only quoted",
        }
        for text, want in cases.items():
            self.assertEqual(reader.only_the_reply(text), want, text)


class MailboxTests(Case):
    def setUp(self) -> None:
        super().setUp()
        self.srv = ImapServer()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        port = self.srv.server_address[1]
        self.patch(imaplib, "IMAP4_SSL", lambda host, p, ssl_context=None, timeout=None: REAL_IMAP(host, port, timeout))

    def check(self) -> dict:
        return tm.check(self.dir, self.settings)

    def test_imap_takes_each_new_mail_once_and_changes_nothing(self) -> None:
        self.srv.box = {3: letter(subject="Old", mid="<old@x>")}
        self.assertEqual(self.check(), {"ok": True, "tickets": 0, "notes": 0, "skipped": 0})
        self.assertEqual(self.check()["tickets"], 0)
        self.srv.box.update({5: letter(mid="<5@x>"), 6: letter(subject="Two", mid="<6@x>"), 7: letter(mid="<7@x>", List_Id="<n>")})
        self.assertEqual(self.check(), {"ok": True, "tickets": 2, "notes": 0, "skipped": 1})
        self.assertEqual(self.check()["tickets"], 0)
        self.assertEqual({t["title"] for t in self.tickets()}, {"Printer is broken", "Two"})
        said = " ".join(self.srv.seen_commands).upper()
        self.assertNotIn("STORE", said)
        self.assertNotIn(" SELECT", said)
        self.assertIn("BODY.PEEK", said)
        state = json.loads((self.dir / "ticket_mail.json").read_text("utf-8"))
        self.assertEqual((state["lastUid"], state["made"], state["left"][0]["why"]), (7, 2, "list"))
        self.assertNotIn("syn-pw", json.dumps(state))
        # the server numbers its mail anew: what is there already is not taken twice
        self.srv.validity, self.srv.box = 8, {1: letter(mid="<5@x>"), 2: letter(subject="Three", mid="<9@x>")}
        self.assertEqual(self.check()["tickets"], 1)
        self.assertEqual(len(self.tickets()), 3)

    def test_many_come_in_steps(self) -> None:
        self.check()
        self.srv.box = {i: letter(sender=f"p{i}@c{i}.example", mid=f"<{i}@x>") for i in range(1, 31)}
        self.assertEqual([self.check()["tickets"], self.check()["tickets"]], [25, 5])

    def test_what_goes_wrong_is_told(self) -> None:
        self.settings["ticketMail"]["imapPassword"] = "wrong"
        res = self.check()
        self.assertEqual((res["ok"], res["error_key"]), (False, "emlErrLogin"))
        self.assertEqual(json.loads((self.dir / "ticket_mail.json").read_text("utf-8"))["lastErrorKey"], "emlErrLogin")
        self.settings["ticketMail"]["imapPassword"] = "syn-pw"
        self.check()
        self.assertEqual(json.loads((self.dir / "ticket_mail.json").read_text("utf-8"))["lastError"], "")
        self.srv.box = {1: letter(mid="<1@x>"), 2: letter(subject="Good", mid="<2@x>")}
        real = tm.take
        with mock.patch.object(tm, "take", lambda d, s, raw: 1 / 0 if b"<1@x>" in raw else real(d, s, raw)):
            self.assertEqual(self.check(), {"ok": True, "tickets": 1, "notes": 0, "skipped": 1})
        self.srv.shutdown()
        self.srv.server_close()
        self.assertEqual(self.check()["error_key"], "commonWrFailed")
        self.settings["ticketMail"]["imapHost"] = ""
        self.assertEqual(self.check()["error_key"], "tktMailErrImap")


class ServiceTests(Case):
    """Gmail and Microsoft 365: the answers have the form of their documentation."""

    def setUp(self) -> None:
        super().setUp()
        self.box: list[tuple[str, bytes]] = []
        self.asked: list[str] = []

        def answer(req, *a, **k):
            u = urllib.parse.urlsplit(req.full_url)
            self.asked.append(urllib.parse.unquote(req.full_url))
            if "token" in u.path:
                return io.BytesIO(b'{"access_token": "syn-access"}')
            self.assertEqual(req.get_header("Authorization"), "Bearer syn-access")
            mid = u.path.split("/messages/")[-1].split("/")[0] if "/messages/" in u.path else ""
            if u.hostname == "gmail.googleapis.com":
                if mid:
                    return io.BytesIO(json.dumps({"id": mid, "raw": base64.urlsafe_b64encode(dict(self.box)[mid]).decode().rstrip("=")}).encode())
                return io.BytesIO(json.dumps({"messages": [{"id": i} for i, _ in reversed(self.box)]} if self.box else {}).encode())
            if mid:
                if mid not in dict(self.box):
                    raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b"{}"))
                return io.BytesIO(dict(self.box)[mid])
            rows = [{"id": i} for i, _ in self.box]
            if "skip" not in u.query:
                return io.BytesIO(json.dumps({"value": rows[:1], "@odata.nextLink": "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages?$skip=1"}).encode())
            return io.BytesIO(json.dumps({"value": rows[1:] + [{"id": "gone"}]}).encode())
        self.patch(urllib.request, "urlopen", answer)

    def account(self, provider: str, scope: str) -> None:
        self.settings["mail"] = {"provider": provider, "tokenProvider": provider, "refreshToken": "r", "clientId": "c", "clientSecret": "s", "scope": scope, "from": "help@z9.example"}

    def test_both(self) -> None:
        for provider, scope in (("gmail", "https://www.googleapis.com/auth/gmail.send https://www.googleapis.com/auth/gmail.readonly"), ("m365", "Mail.Read Mail.Send")):
            with self.subTest(provider):
                self.account(provider, scope)
                self.box = []
                self.assertEqual(tm.check(self.dir, self.settings), {"ok": True, "tickets": 0, "notes": 0, "skipped": 0})
                n = len(self.tickets())
                self.box = [("a1", letter(subject=f"One {provider}", mid=f"<1@{provider}>")), ("a2", letter(subject="Two", mid=f"<2@{provider}>"))]
                self.assertEqual(tm.check(self.dir, self.settings)["tickets"], 2)
                self.assertEqual(tm.check(self.dir, self.settings)["tickets"], 0)
                self.assertEqual(len(self.tickets()), n + 2)
                start = json.loads((self.dir / "ticket_mail.json").read_text("utf-8"))["start"]
                asked = [x for x in self.asked if "after:" in x or "receivedDateTime ge" in x.replace("+", " ")]
                self.assertTrue(asked)
                if provider == "gmail":
                    self.assertIn(f"after:{int(datetime.datetime.fromisoformat(start).timestamp())}", asked[-1])

    def test_a_sign_in_that_may_only_send(self) -> None:
        self.account("gmail", "https://www.googleapis.com/auth/gmail.send")
        self.assertEqual(tm.check(self.dir, self.settings)["error_key"], "emlErrMayNotRead")
        self.assertEqual(self.asked, [])
        self.settings["mail"]["refreshToken"] = ""
        self.assertEqual(tm.check(self.dir, self.settings)["error_key"], "emlErrConnect")

    def test_what_is_asked_of_google_and_microsoft(self) -> None:
        import z9_mail_sender as ms
        for prov, word in (("gmail", "gmail.readonly"), ("m365", "Mail.Read")):
            for read in (False, True):
                self.assertEqual(word in urllib.parse.unquote(ms.get_oauth_url(prov, "c", "https://z9.example/x", read=read)), read)

    def test_microsoft_gets_the_headers_it_takes(self) -> None:
        import z9_mail_sender as ms
        self.account("m365", "Mail.Send")
        got = {}

        def post(req, *a, **k):
            if "token" in req.full_url:
                self.assertNotIn(b"Mail.Read", req.data)
                return io.BytesIO(b'{"access_token": "syn-access"}')
            got.update(json.loads(req.data))
            return io.BytesIO(b"")
        with mock.patch.object(urllib.request, "urlopen", post):
            res = ms.send_report_email({**self.settings["mail"], "to": "a@x.example"}, "s", "b", [], {"X-Z9-Auto": "1", "Message-ID": "<1@x>", "Reply-To": "help@z9.example"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(got["message"]["internetMessageHeaders"], [{"name": "X-Z9-Auto", "value": "1"}])
        self.assertEqual(got["message"]["replyTo"][0]["emailAddress"]["address"], "help@z9.example")


class SettingsTests(Case):
    def req(self, body=None):
        r = mock.Mock(data_dir=self.dir)
        r.body = lambda **k: body
        r.settings = lambda: self.settings
        r.update_settings = lambda fn: fn(self.settings)
        r.http._report_admin_ok = lambda: True
        return r

    def test_saved_and_shown_without_the_password(self) -> None:
        self.settings["ticketMail"] = {}
        body = {"enabled": True, "who": "known", "confirm": True, "tellDone": False, "notify": "a@z9.example; b@z9.example", "imapHost": "imap.z9.example", "imapPort": "993",
                "imapUser": "help", "imapPassword": "syn-secret"}
        tm._route_settings_save(self.req(body))
        r = self.req()
        tm._route_settings(r)
        shown = r.send.call_args[0][1]
        self.assertNotIn("syn-secret", json.dumps(shown))
        self.assertEqual((shown["tickets"]["hasPassword"], shown["tickets"]["notify"], shown["tickets"]["who"]), (True, "a@z9.example, b@z9.example", "known"))
        tm._route_settings_save(self.req({**body, "imapPassword": ""}))
        self.assertEqual(self.settings["ticketMail"]["imapPassword"], "syn-secret")
        with self.assertRaises(ValueError) as cm:  # a saved password goes only to the server it was saved for
            tm._route_settings_save(self.req({**body, "imapHost": "other.example", "imapPassword": ""}))
        self.assertEqual(cm.exception.key, "errSecretNewAddress")
        for bad in ({"notify": "nobody"}, {"imapPort": "x"}, {"imapPort": 70000}, {"imapHost": "", "imapPassword": ""}):
            with self.assertRaises(ValueError, msg=bad):
                tm._route_settings_save(self.req({**body, **bad}))


if __name__ == "__main__":
    unittest.main()
