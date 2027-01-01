"""Files of tickets: from e-mails of customers, and with answers and notes of technicians. All synthetic."""
from __future__ import annotations

import base64
import email.message
import json
import unittest
import urllib.error
import urllib.request
from unittest import mock

from live_server import LiveServerCase
from test_ticket_mail import Case
import z9_mail_sender as sender
import z9_ticket_files as files
import z9_ticket_mail as tm
import z9_tickets
from z9_common import KeyedError
from z9_ticket_links import merge_tickets, split_ticket


def with_files(*some: tuple[str, bytes], subject: str = "Invoice", mid: str = "<f1@customer.example>") -> bytes:
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = "anna@customer.example", "help@z9.example", subject, mid
    m.set_content("See the files.")
    for name, raw in some:
        m.add_attachment(raw, maintype="application", subtype="octet-stream", filename=name)
    return m.as_bytes()


def typed(name: str, raw: bytes) -> dict[str, str]:
    return {"name": name, "data": base64.b64encode(raw).decode()}


class FileTests(Case):
    def folder(self) -> list[bytes]:
        return sorted(p.read_bytes() for p in (self.dir / "ticket_files").glob("*"))

    def test_files_of_an_email_are_kept_also_behind_a_large_one(self) -> None:
        large = b"L" * 4_000_000
        self.assertEqual(tm.take(self.dir, self.settings, with_files(("lasku äö.pdf", b"one"), ("large.bin", large), ("after.pdf", b"two"))), "ticket")
        t = self.tickets()[0]
        self.assertEqual([(x["name"], x["size"]) for x in t["files"]], [("lasku äö.pdf", 3), ("large.bin", 4_000_000), ("after.pdf", 3)])
        self.assertEqual(t["description"], "See the files.")
        self.assertEqual(self.folder(), [large, b"one", b"two"])
        tm.take(self.dir, self.settings, with_files(("more.txt", b"three"), subject=f"Re: [{t['id']}]", mid="<f2@customer.example>"))
        self.assertEqual([x["name"] for x in self.tickets()[0]["notes"][-1]["files"]], ["more.txt"])

    def test_an_attached_email_is_one_file(self) -> None:
        inner = email.message_from_bytes(with_files(("inner.pdf", b"x")), policy=email.policy.default)
        m = email.message_from_bytes(with_files(), policy=email.policy.default)
        m.add_attachment(inner)
        tm.take(self.dir, self.settings, m.as_bytes())
        self.assertEqual([x["name"] for x in self.tickets()[0]["files"]], ["message.eml"])
        self.assertIn(b"inner.pdf", self.folder()[0])

    def test_a_full_folder_leaves_files_in_the_mailbox_and_says_so(self) -> None:
        with mock.patch.object(files, "_MAX_FOLDER", 4):
            tm.take(self.dir, self.settings, with_files(("a.txt", b"123"), ("b.txt", b"456")))
        t = self.tickets()[0]
        self.assertEqual([x["name"] for x in t["files"]], ["a.txt"])
        self.assertTrue(t["description"].endswith("Attachments (in the mailbox): b.txt"))

    def test_names_cannot_leave_the_folder_or_hide_their_kind(self) -> None:
        for given, name in (("C:\\x\\y.txt", "y.txt"), ("a/b/c.pdf", "c.pdf"), ("\u202efdp.exe", "fdp.exe"), ("", "file"), ("...", "file"), ("a\r\nb.txt", "ab.txt"), ("x" * 300 + ".pdf", "x" * 110 + ".pdf")):
            self.assertEqual(files._name(given), name)

    def test_an_answer_goes_out_with_its_files(self) -> None:
        tid = z9_tickets.create_ticket(self.dir, {"title": "P", "requester_email": "a@x.example"})["ticket"]["id"]
        res = tm.reply(self.dir, self.settings, tid, "Here", "vera", files=[typed("guide.pdf", b"%PDF syn")])
        self.assertTrue(res["ok"])
        self.assertEqual(self.files, [("guide.pdf", "application/pdf", b"%PDF syn")])
        self.assertEqual([x["name"] for x in res["ticket"]["notes"][-1]["files"]], ["guide.pdf"])
        self.assertTrue(tm.reply(self.dir, self.settings, tid, "", "vera", files=[typed("only.txt", b"x")])["ok"])  # a file is an answer, too
        self.assertFalse(tm.reply(self.dir, self.settings, tid, "", "vera")["ok"])

    def test_a_ticket_that_begins_with_our_email_sends_its_files(self) -> None:
        tid = z9_tickets.create_ticket(self.dir, {"title": "P", "description": "Hi", "requester_email": "a@x.example", "files": [typed("offer.pdf", b"syn")]})["ticket"]["id"]
        self.assertTrue(tm.reply(self.dir, self.settings, tid, "", "vera", first=True)["ok"])
        self.assertEqual([x[0] for x in self.files], ["offer.pdf"])

    def test_limits(self) -> None:
        tid = z9_tickets.create_ticket(self.dir, {"title": "P"})["ticket"]["id"]
        for some in ([typed("big", bytes(files.MAX_MESSAGE + 1))], [typed("s", b"x")] * 21):
            with self.assertRaises(KeyedError):
                z9_tickets.update_ticket(self.dir, {"id": tid, "note": "x", "files": some})
        with self.assertRaises(ValueError):
            z9_tickets.update_ticket(self.dir, {"id": tid, "note": "x", "files": [{"name": "x", "data": "***"}]})
        self.assertEqual(self.tickets()[0]["notes"], [])

    def test_merging_splitting_and_deleting(self) -> None:
        one, two = (z9_tickets.create_ticket(self.dir, {"title": n, "files": [typed("same.txt", b"same")]})["ticket"]["id"] for n in "ab")
        merge_tickets(self.dir, one, two, "vera")
        note = next(t for t in self.tickets() if t["id"] == two)["notes"][0]
        new = split_ticket(self.dir, two, note["id"], "c", "vera")["ticket"]
        self.assertEqual(new["files"], note["files"])
        for tid, left in ((one, 1), (two, 1), (new["id"], 0)):
            z9_tickets.delete_ticket(self.dir, tid)
            self.assertEqual(len(self.folder()), left)


class SendingTests(unittest.TestCase):
    def test_large_files_with_google_and_microsoft(self) -> None:
        asked: list = []
        big = [("a.bin", "application/octet-stream", bytes(3_500_000))]
        with mock.patch.object(sender, "ask_json", lambda _s, req, _t: asked.append(req) or {}):
            cfg = {"accessToken": "syn", "to": "a@x.example", "from": "b@x.example"}
            self.assertEqual(sender.send_report_email({**cfg, "provider": "m365"}, "s", "Hi", big)["error_key"], "emlErrM365Size")
            self.assertTrue(sender.send_report_email({**cfg, "provider": "gmail"}, "s", "Hi", big)["ok"])
            self.assertTrue(sender.send_report_email({**cfg, "provider": "gmail"}, "s", "Hi", [])["ok"])
        self.assertIn("/upload/", asked[0].full_url)
        self.assertEqual(asked[0].get_header("Content-type"), "message/rfc822")
        self.assertIn("raw", json.loads(asked[1].data))


class RouteTests(LiveServerCase):
    def send(self, method: str, path: str, body: dict | None = None, token: str | None = None) -> tuple[int, bytes, dict]:
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Z9-Token": self.token if token is None else token})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, r.read(), dict(r.headers)
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read(), {}

    def test_a_file_comes_back_as_a_download_and_only_with_its_ticket(self) -> None:
        page = b"<script>alert(1)</script>"
        big = bytes(13_000_000)  # more than other requests may have
        status, raw, _ = self.send("POST", "/api/v57/tickets/create", {"title": "T", "files": [typed("päge.html", page), typed("big.bin", big)]})
        self.assertEqual(status, 200)
        t = json.loads(raw)["ticket"]
        path = f"/api/v57/tickets/file?id={t['id']}&file={t['files'][0]['id']}"
        status, raw, headers = self.send("GET", path)
        self.assertEqual((status, raw, headers["Content-Type"]), (200, page, "application/octet-stream"))
        self.assertEqual(headers["Content-Disposition"], "attachment; filename*=UTF-8''p%C3%A4ge.html")
        self.assertEqual(self.send("GET", path, token="wrong")[0], 401)
        other = json.loads(self.send("POST", "/api/v57/tickets/create", {"title": "O", "kept_files": t["files"]})[1])["ticket"]
        self.assertNotIn("files", other)  # nobody can claim a file of another ticket
        for query in (f"id={other['id']}&file={t['files'][0]['id']}", f"id={t['id']}&file=settings.json"):
            self.assertEqual(self.send("GET", "/api/v57/tickets/file?" + query)[0], 404)


if __name__ == "__main__":
    unittest.main()
