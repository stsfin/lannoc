"""Text with formatting in tickets: what gets through, pictures, HTML e-mails in and out, and the signature of the company. All synthetic."""
from __future__ import annotations

import base64
import email
import email.policy
import json
import unittest
import urllib.error
import urllib.request
from unittest import mock

from msp_fleet_case import LiveServerCase
from test_ticket_mail import Case
import z9_mail_sender as sender
import z9_ticket_mail as tm
import z9_ticket_pictures as pictures
import z9_ticket_signature as sign
import z9_tickets
from z9_common import KeyedError
from z9_ticket_format import MAX_CHARS, from_text, shape
from z9_ticket_links import merge_tickets, split_ticket

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
OTHER = PNG + b"synthetic"
DATA = "data:image/png;base64," + base64.b64encode(PNG).decode()


def html_mail(html: str, text: str = "", inline: dict[str, bytes] | None = None, subject: str = "Printer is broken", mid: str = "<h1@customer.example>") -> bytes:
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = "Synthetic Anna <anna@customer.example>", "help@z9.example", subject, mid
    m.set_content(text or "It does not print.")
    m.add_alternative(html, subtype="html")
    for cid, raw in (inline or {}).items():
        m.get_payload()[1].add_related(raw, "image", "png", cid=f"<{cid}>", filename=f"{cid}.png")
    return m.as_bytes()


class ShapeTests(unittest.TestCase):
    def test_scripts_styles_and_forms_never_get_through(self) -> None:
        for bad in ("<script>alert(1)</script>", "<style>*{display:none}</style>", '<img src=x onerror="alert(1)">', "<svg onload=alert(1)><a href=x>t</a></svg>",
                    '<iframe src="https://x.example">in</iframe>', '<a href="javascript:alert(1)">x</a>', '<a href="java\nscript:alert(1)">x</a>',
                    '<a href="&#106;avascript:alert(1)">x</a>', '<a href=" data:text/html,x">x</a>', '<form action="https://x.example"><input name=pw></form>',
                    '<div onclick="alert(1)" style="position:fixed">x</div>', "<math><mtext><style><img src=x onerror=alert(1)></style>",
                    "<!--><script>alert(1)</script>-->", '<base href="https://x.example">', '<meta http-equiv="refresh" content="0;url=https://x.example">',
                    "<table><td><script>alert(1)</script>", '<object data="https://x.example">o</object>', "<noscript><p title='</noscript><img src=x onerror=alert(1)>'>"):
            out = shape(bad).html.lower()
            self.assertNotRegex(out, r"<(script|style|svg|iframe|form|input|math|base|meta|object|noscript)|javascript:|data:text|position", bad)
            self.assertNotRegex(out, r"<[^>]*\son\w+=", bad)
        quoted = shape('<img src="https://x.example/a.png&quot; onerror=&quot;alert(1)">').html
        self.assertNotIn('" onerror', quoted)
        self.assertEqual(shape("&lt;script&gt;alert(1)&lt;/script&gt;").html, "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_formatting_stays_and_tags_are_always_closed(self) -> None:
        got = shape('<p>Hello <strong>you</strong></p><ul><li>one<li>two</ul><ol start="3"><li>three</ol><a href="https://x.example/a?b=1&amp;c=2">here</a><div><b>open')
        self.assertEqual(got.html, '<p>Hello <b>you</b></p><ul><li>one</li><li>two</li></ul><ol start="3"><li>three</li></ol>'
                         '<a href="https://x.example/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer nofollow">here</a><div><b>open</b></div>')
        self.assertEqual(got.text, "Hello you\n- one\n- two\n3. three\nhere (https://x.example/a?b=1&c=2)\nopen")
        self.assertTrue(got.rich)
        self.assertEqual(shape(got.html).html, got.html)
        self.assertEqual(shape("</div></b>x</table>").html, "x")

    def test_lines_alone_are_no_formatting(self) -> None:
        got = shape("<div>one</div><div><br></div><div>two<br>three</div>")
        self.assertEqual((got.text, got.rich), ("one\n\ntwo\nthree", False))

    def test_colors_only_for_the_signature(self) -> None:
        red = ('<font color="#FF0000">a</font><span style="background:url(https://x.example);color: rgb(1, 2, 300)">b</span>'
               '<span style="color:expression(1)">c</span>')
        self.assertEqual(shape(red).html, "abc")
        self.assertEqual(shape(red, colors=True).html, '<span style="color:#ff0000">a</span><span style="color:#0102ff">b</span>c')

    def test_pictures_from_the_internet_wait_and_trackers_go(self) -> None:
        got = shape('<img src="https://x.example/logo.png" alt="Logo" width="80"><img src="https://x.example/t.gif" width="1" height="1"><img src="file:///c:/x.png">').html
        self.assertEqual(got, '<img data-remote="https://x.example/logo.png" alt="Logo" width="80">')

    def test_an_endless_text_ends(self) -> None:
        self.assertLessEqual(len(shape("<b>" * 9000 + "x" * 90_000).text), MAX_CHARS + 1)
        self.assertEqual(from_text("a <b>\nsee https://x.example/a."), 'a &lt;b&gt;<br>see <a href="https://x.example/a">https://x.example/a</a>.')


class TicketHtmlTests(Case):
    def folder(self) -> list[str]:
        return sorted(p.name for p in (self.dir / "ticket_pictures").glob("*"))

    def ticket(self, **more) -> str:
        return z9_tickets.create_ticket(self.dir, {"title": "Printer", "requester_email": "anna@customer.example", **more})["ticket"]["id"]

    def test_an_email_keeps_its_formatting_and_its_pictures(self) -> None:
        raw = html_mail('<p>It <b>does not</b> print.</p><img src="cid:shot1" alt="Screen"><img src="https://x.example/l.png"><script>alert(1)</script>',
                        inline={"shot1": PNG, "never": OTHER})
        self.assertEqual(tm.take(self.dir, self.settings, raw), "ticket")
        t = self.tickets()[0]
        self.assertIn("<p>It <b>does not</b> print.</p>", t["html"])
        self.assertIn(f'data-pic="{self.folder()[0]}"', t["html"])
        self.assertIn('data-remote="https://x.example/l.png"', t["html"])
        self.assertNotIn("script", t["html"])
        self.assertTrue(t["description"].startswith("It does not print."))
        self.assertEqual([x["name"] for x in t["files"]], ["never.png"])  # not shown in the text, so it is a file

    def test_an_answer_is_kept_without_the_older_mail(self) -> None:
        tid = self.ticket()
        older = ('<div class="gmail_quote"><div>On Fri, 1 Jan 2027 at 10:00 help wrote:</div><blockquote>##- Write your reply above this line -##'
                 "<p>OLD <b>text</b></p></blockquote></div>")
        plain = "Now it *works*.\n\nOn Fri, 1 Jan 2027 at 10:00 help wrote:\n> ##- Write your reply above this line -##\n> OLD text"
        for n, quote in enumerate((older, older.replace("gmail_quote", "other"))):
            raw = html_mail(f"<div>Now it <b>works</b>.</div>{quote}", plain, subject=f"Re: [{tid}] Printer", mid=f"<a{n}@customer.example>")
            self.assertEqual(tm.take(self.dir, self.settings, raw), "note")
            note = self.tickets()[0]["notes"][-1]
            self.assertEqual(note["text"], "Now it *works*.")
            self.assertIn("<b>works</b>", note["html"])
            self.assertNotRegex(note["html"], "OLD|wrote")

    def test_an_answer_below_the_older_mail_is_not_lost(self) -> None:
        html = '<blockquote type="cite">Which <b>printer</b>?</blockquote><p>The big one on the second floor.</p>'
        tm.take(self.dir, self.settings, html_mail(html, "> Which printer?\n\nThe big one on the second floor.", subject=f"Re: [{self.ticket()}] x"))
        note = self.tickets()[0]["notes"][-1]
        self.assertIn("The big one", note["text"])
        self.assertIn("The big one", note.get("html") or note["text"])

    def test_plain_mail_has_no_html(self) -> None:
        tm.take(self.dir, self.settings, html_mail("<div>It does not print.</div>"))
        self.assertNotIn("html", self.tickets()[0])

    def test_a_reply_goes_out_as_text_and_html_with_its_picture_inside(self) -> None:
        html = f'<div>Press <b>reset</b></div><ul><li>wait</li></ul><img src="{DATA}" alt="reset.png"><a href="https://x.example/help">help</a>'
        res = tm.reply(self.dir, self.settings, self.ticket(), "Press reset\n- wait\n[reset.png]help", "vera", rich=html)
        self.assertTrue(res["ok"])
        to, _, body, _ = self.sent[-1]
        page, pics = self.pages[-1]
        self.assertEqual(to, "anna@customer.example")
        self.assertIn("##- Write your reply above this line -##\n\nPress reset\n- wait\n[reset.png]help (https://x.example/help)", body)
        self.assertIn("##-", page)
        self.assertEqual([(m, raw) for _, m, raw in pics], [("image/png", PNG)])
        self.assertIn(f'src="cid:{pics[0][0]}"', page)
        self.assertNotIn("data-pic", page)
        note = res["ticket"]["notes"][-1]
        self.assertEqual((note["mailed_to"], note["text"]), ("anna@customer.example", "Press reset\n- wait\n[reset.png]help"))
        self.assertIn("data-pic", note["html"])

    def test_a_picture_that_is_none_is_refused_and_nothing_is_sent(self) -> None:
        bad = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
        with self.assertRaises(KeyedError) as e:
            tm.reply(self.dir, self.settings, self.ticket(), "x", "vera", rich=f'<img src="{bad}">')
        self.assertEqual(e.exception.refusal()["error_key"], "tktErrPicture")
        self.assertEqual(self.sent, [])

    def test_the_first_text_goes_out_with_its_formatting(self) -> None:
        tid = self.ticket(description="Good day", html="<b>Good</b> day")
        self.assertTrue(tm.reply(self.dir, self.settings, tid, "", "vera", first=True)["ok"])
        self.assertIn("<b>Good</b> day", self.pages[-1][0])

    def test_merging_splitting_and_deleting(self) -> None:
        one, two = (self.ticket(html=f'<b>{n}</b><img src="{DATA}" alt="p">') for n in ("one", "two"))
        self.assertEqual(len(self.folder()), 1)
        merge_tickets(self.dir, one, two, "vera")
        note = next(t for t in self.tickets() if t["id"] == two)["notes"][0]
        self.assertIn("<b>one</b>", note["html"])
        new = split_ticket(self.dir, two, note["id"], "three", "vera")["ticket"]
        self.assertEqual(new["html"], note["html"])
        z9_tickets.delete_ticket(self.dir, one)
        z9_tickets.delete_ticket(self.dir, two)
        self.assertEqual(len(self.folder()), 1)  # the third still shows it
        z9_tickets.delete_ticket(self.dir, new["id"])
        self.assertEqual(self.folder(), [])


class SignatureTests(Case):
    def company(self, html: str) -> None:
        (self.dir / "ticket_signature.json").write_text(json.dumps({"html": sign._clean(html).html}), "utf-8")
        (self.dir / "profiles.json").write_text('{"": {"displayName": "Vera & Co", "phone": "+358 0000", "signature": "my own"}}', "utf-8")

    def test_the_company_one_replaces_the_own_one(self) -> None:
        self.company(f'<div><b>{{name}}</b></div><div>Phone: {{phone}}</div><div><span style="color:#ff0000">Synthetic Oy</span></div><img src="{DATA}" alt="Logo">')
        tid = z9_tickets.create_ticket(self.dir, {"title": "P", "requester_email": "a@x.example"})["ticket"]["id"]
        tm.reply(self.dir, self.settings, tid, "Hello", "Admin PIN")
        body, (page, pics) = self.sent[-1][2], self.pages[-1]
        self.assertTrue(body.endswith("Hello\n\n-- \nVera & Co\nPhone: +358 0000\nSynthetic Oy"), body)
        for x in ("<b>Vera &amp; Co</b>", "Phone: +358 0000", '<span style="color:#ff0000">Synthetic Oy</span>', f'src="cid:{pics[0][0]}"'):
            self.assertIn(x, page)
        self.assertNotIn("my own", page + body)

    def test_lines_without_a_value_go(self) -> None:
        self.company("{name}<br>Phone: {phone}<br><b>Synthetic Oy</b><br>x.example")
        self.assertEqual(sign.below(self.dir, self.settings)[0], "<b>Synthetic Oy</b><br>x.example")
        tm.take(self.dir, self.settings, html_mail("<p>x</p>"))  # the confirmation is from Z9 itself
        self.assertIn("-- \nSynthetic Oy\nx.example", self.sent[-1][2])
        self.assertNotIn("{", self.sent[-1][2])

    def test_without_one_each_has_their_own(self) -> None:
        (self.dir / "profiles.json").write_text('{"": {"signature": "my <own>"}}', "utf-8")
        self.assertEqual(sign.below(self.dir, self.settings, "Admin PIN"), ("my &lt;own&gt;", "my <own>"))
        self.assertEqual(sign.below(self.dir, self.settings), ("", ""))

    def test_a_logo_has_a_limit(self) -> None:
        with self.assertRaises(KeyedError):
            sign._clean(f'<img src="data:image/png;base64,{base64.b64encode(PNG + bytes(sign.MAX_LOGO)).decode()}">')


class SendingTests(unittest.TestCase):
    PAGE, PICS = '<p>Hi</p><img src="cid:abc@z9">', [("abc@z9", "image/png", PNG)]

    def test_smtp_has_text_html_and_the_picture(self) -> None:
        sent: list = []
        with mock.patch.object(sender, "_send_smtp", lambda *a: sent.append(a[-1]) or []):
            self.assertTrue(sender.send_report_email({"smtpHost": "m.example", "to": "a@x.example", "from": "b@x.example"}, "s", "Hi",
                                                     [("r.pdf", "application/pdf", b"x")], {}, html=self.PAGE, pictures=self.PICS)["ok"])
        m = email.message_from_bytes(sent[0].as_bytes(), policy=email.policy.default)
        self.assertEqual([p.get_content_type() for p in m.walk()],
                         ["multipart/mixed", "multipart/alternative", "text/plain", "multipart/related", "text/html", "image/png", "application/pdf"])
        pic = next(p for p in m.walk() if p.get_content_type() == "image/png")
        self.assertEqual((pic["Content-ID"], pic.get_content_disposition(), pic.get_content()), ("<abc@z9>", "inline", PNG))

    def test_microsoft_gets_html_and_an_inline_picture(self) -> None:
        asked: list = []
        with mock.patch.object(sender, "ask_json", lambda _s, req, _t: asked.append(json.loads(req.data)) or {}):
            cfg = {"provider": "m365", "accessToken": "syn", "to": "a@x.example"}
            self.assertTrue(sender.send_report_email(cfg, "s", "Hi", [], {}, html=self.PAGE, pictures=self.PICS)["ok"])
            sender.send_report_email(cfg, "s", "Hi", [])
        m = asked[0]["message"]
        self.assertEqual(m["body"], {"contentType": "HTML", "content": self.PAGE})
        self.assertEqual([(a["isInline"], a["contentId"], base64.b64decode(a["contentBytes"])) for a in m["attachments"]], [(True, "abc@z9", PNG)])
        self.assertEqual(asked[1]["message"]["body"], {"contentType": "Text", "content": "Hi"})


class RouteTests(LiveServerCase):
    def fetch(self, path: str) -> tuple[int, bytes]:
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + path, headers={"X-Z9-Token": self.token}), timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, b""

    def test_pictures_only_with_their_ticket(self) -> None:
        status, res = self.call("POST", "/api/v57/tickets/create", {"title": "T", "description": "see", "html": f'<b>see</b><img src="{DATA}" alt="p">'})[:2]
        self.assertEqual(status, 200)
        t = res["ticket"]
        name = pictures.names_in(t).pop()
        self.assertEqual(self.fetch(f"/api/v57/tickets/picture?id={t['id']}&name={name}"), (200, PNG))
        for query in (f"id=TKT-000000&name={name}", f"id={t['id']}&name=settings.json", f"id={t['id']}&name={'0' * 32}.png"):
            self.assertEqual(self.fetch("/api/v57/tickets/picture?" + query)[0], 404, query)

    def test_the_company_signature_and_its_preview(self) -> None:
        html = f'<div>{{name}}</div><div>Synthetic Oy</div><img src="{DATA}" alt="Logo"><script>x</script>'
        status, res = self.call("POST", "/api/mail/tickets/signature", {"html": html})[:2]
        self.assertEqual(status, 200)
        self.assertNotIn("script", res["html"])
        self.assertEqual(self.call("GET", "/api/mail/tickets/signature", None)[1]["html"], res["html"])
        seen = self.call("POST", "/api/mail/tickets/preview", {"text": "Hi <b>", "auto": True})[1]["html"]
        for x in ("Hi &lt;b&gt;", "Synthetic Oy", DATA):
            self.assertIn(x, seen)
        self.assertNotIn("{name}", seen)
        self.assertEqual(self.call("POST", "/api/mail/tickets/signature", {"html": "<div><br></div>"})[1]["html"], "")


if __name__ == "__main__":
    unittest.main()
