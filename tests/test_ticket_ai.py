"""The local AI in the ticket desk, against a synthetic Ollama server."""
from __future__ import annotations

import http.server
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for d in sorted({p.parent for p in (ROOT / "modules").rglob("*.py")}):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

import z9_ticket_ai as ai  # noqa: E402
import z9_ticket_ai_own as own  # noqa: E402
import z9_ticket_ai_wiki as wiki  # noqa: E402
from live_server import LiveServerCase  # noqa: E402
from z9_common import KeyedError  # noqa: E402
from z9_local_ai import STANDARD_STYLE, get_ai_config, save_ai_config, save_v51_ai_options  # noqa: E402
from z9_runbook_wiki import list_runbook_wiki, save_runbook_wiki  # noqa: E402
from z9_tickets import create_ticket, update_ticket  # noqa: E402

GOOD = {"intent": "Anna wants a working printer.", "conversation": "She wrote, we answered.", "questions": ["Which model?"], "events": ["Visit on 2027-01-04"], "mood": "Dissatisfied"}


class TicketAiTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_tkai_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.asked: list[dict] = []
        self.answer = json.dumps(GOOD)
        case = self

        class Ollama(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                case.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                body = json.dumps({"message": {"content": case.answer}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a) -> None:
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = f"http://127.0.0.1:{srv.server_address[1]}"
        save_ai_config(self.dir, {"enabled": True, "baseUrl": self.url, "model": "syn"})
        self.tid = create_ticket(self.dir, {"title": "Printer", "description": "It does not print.", "requester_email": "anna@customer.example"}, actor="mail:anna@customer.example")["ticket"]["id"]

    def test_summary_is_kept_until_the_ticket_changes(self) -> None:
        got = ai.summary(self.dir, self.tid, "fi")["summary"]
        self.assertEqual((got["intent"], got["questions"], got["events"], got["mood"]), (GOOD["intent"], GOOD["questions"], GOOD["events"], "dissatisfied"))
        system, user = (m["content"] for m in self.asked[0]["messages"])
        self.assertIn("Finnish", system)
        self.assertIn("It does not print.", user)
        ai.summary(self.dir, self.tid, "fi")
        self.assertEqual(len(self.asked), 1)
        ai.summary(self.dir, self.tid, "fi", fresh=True)
        update_ticket(self.dir, {"id": self.tid, "note": "Toner ordered.", "mailed_to": "anna@customer.example"}, actor="tech1")
        update_ticket(self.dir, {"id": self.tid, "note": "She is angry."}, actor="tech1")
        ai.summary(self.dir, self.tid, "fi")
        self.assertEqual(len(self.asked), 3)
        last = self.asked[2]["messages"][1]["content"]
        self.assertIn("Technician, sent to the customer:\nToner ordered.", last)
        self.assertIn("Technician, internal note:\nShe is angry.", last)
        self.assertNotIn("anna@customer.example", last)

    def test_odd_answers(self) -> None:
        self.answer = 'Here it is:\n```json\n{"intent": ["a", "b"], "conversation": null, "questions": "None", "events": [{"what": "Visit", "when": "Monday"}], "mood": "furious"}\n```'
        got = ai.summary(self.dir, self.tid)["summary"]
        self.assertEqual((got["intent"], got["conversation"], got["questions"], got["events"], got["mood"]), ("a b", "", [], ["Visit: Monday"], ""))
        for bad in ("I cannot do that.", "{broken}", "{}", "[1]"):
            self.answer = bad
            self.assertEqual(ai.summary(self.dir, self.tid, fresh=True)["error_key"], "tktAiOdd", bad)
        self.assertFalse(ai.summary(self.dir, "TKT-000000")["ok"])

    def test_a_long_ticket_keeps_its_newest_notes(self) -> None:
        for i in range(12):
            update_ticket(self.dir, {"id": self.tid, "note": f"note{i} " + "x" * 1900}, actor="tech1")
        ai.summary(self.dir, self.tid)
        text = self.asked[0]["messages"][1]["content"]
        self.assertLess(len(text), 12200)
        self.assertTrue("note11 " in text and "note0 " not in text and "older notes are left out" in text)

    def test_writing(self) -> None:
        self.answer = "Hei, tulostin on korjattu."
        for how in ("expand", "fix", "simple", "short"):
            self.assertEqual(ai.write(self.dir, how, "tulostin korjatu"), {"ok": True, "text": "Hei, tulostin on korjattu."})
        self.assertNotIn("LANGUAGE RULE", self.asked[0]["messages"][0]["content"])
        self.assertEqual([ai.write(self.dir, *x)["error_key"] for x in (("fix", " "), ("hack", "x"))], ["errFillFields"] * 2)

    def test_how_the_team_writes_to_customers(self) -> None:
        mine = {"syn-own": "Translate it into English."}
        ai.write(self.dir, "expand", "x")
        standard = self.asked[0]["messages"][0]["content"]
        self.assertEqual(standard.count(STANDARD_STYLE), 1)
        save_ai_config(self.dir, {"customerStyle": "  We are {Synthetic} IT. Say computer, not endpoint. "})
        for how in ("expand", "simple", "short", "syn-own", "fix"):
            self.assertTrue(ai.write(self.dir, how, "x", mine)["ok"])
        said = [a["messages"][1]["content"] for a in self.asked[1:]]
        self.assertTrue(all(s.startswith("x\n") for s in said))
        self.assertEqual(["names another language" in s for s in said], [False, False, False, True, False], "a tool of the team may be there to translate")
        ai.better_title(self.dir, self.tid)
        ai.summary(self.dir, self.tid)
        got = [a["messages"][0]["content"] for a in self.asked[1:]]
        self.assertEqual(got[0], standard.replace(STANDARD_STYLE, "We are {Synthetic} IT. Say computer, not endpoint."))
        self.assertEqual(["{Synthetic}" in s for s in got], [True] * 4 + [False] * 3, "not where the wording stays, nor for texts of the team itself")
        save_ai_config(self.dir, {"model": "syn"})
        self.assertIn("{Synthetic}", get_ai_config(self.dir)["config"]["customerStyle"], "another save leaves it")
        for back in ("", STANDARD_STYLE):
            save_ai_config(self.dir, {"customerStyle": "other"})
            self.assertEqual(save_ai_config(self.dir, {"customerStyle": back})["config"]["customerStyle"], STANDARD_STYLE)
            self.assertEqual(json.loads((self.dir / "v45_ai_copilot.json").read_text("utf-8"))["customerStyle"], "", "a new standard text of a later version counts")
        with self.assertRaises(KeyedError) as e:
            save_ai_config(self.dir, {"customerStyle": "x" * 2001})
        self.assertEqual(e.exception.refusal()["error_key"], "aiStyleLong")

    def test_a_better_title(self) -> None:
        for said, want in (('"Printer in the office does not print."\n\nI chose this because', "Printer in the office does not print"), ("Title: **Toner empty**", "Toner empty"), ('""', "Printer")):
            self.answer = said
            self.assertEqual(ai.better_title(self.dir, self.tid), {"ok": True, "title": want})
        self.assertEqual(ai.list_tickets(self.dir)["tickets"][0]["title"], "Printer", "a suggestion changes nothing")
        self.assertFalse(ai.better_title(self.dir, "TKT-000000")["ok"])

    def test_each_tool_has_a_switch(self) -> None:
        saved: dict = {}
        self.assertEqual(set(ai.tools(self.dir, saved).values()), {True})
        save_v51_ai_options(saved, {"tickets": {"write": False, "mood": False, "other": True}})
        save_v51_ai_options(saved, {"enableFlowTriage": True})
        self.assertEqual({k for k, v in ai.tools(self.dir, saved).items() if not v}, {"write", "mood"})
        self.assertNotIn("other", saved["v51AiOpts"]["tickets"])

    def test_switched_off(self) -> None:
        save_ai_config(self.dir, {"enabled": False})
        self.assertEqual(set(ai.tools(self.dir, {}).values()), {False})
        self.assertEqual([ai.summary(self.dir, self.tid)["error_key"], ai.write(self.dir, "fix", "x")["error_key"]], ["aiOff", "aiOff"])
        self.assertEqual(self.asked, [])

    def page(self, title: str, **kw) -> str:
        return save_runbook_wiki(self.dir, {"title": title, "body_md": "Synthetic steps", "secret_snippet": "syn-secret", **kw})["article"]["id"]

    def test_wiki_pages_that_fit(self) -> None:
        self.assertEqual((wiki.fitting_pages(self.dir, self.tid)["pages"], self.asked), ([], []), "without a page nobody is asked")
        update_ticket(self.dir, {"id": self.tid, "customer_id": "c1"})
        other, mine, all_of_us = self.page("Printer of another", customer_id="c2"), self.page("Printer of this one", customer_id="c1"), self.page("VPN")
        self.answer = 'Sure: {"pages": [2, "1", 2, 9, 0]}'
        self.assertEqual([p["id"] for p in wiki.fitting_pages(self.dir, self.tid)["pages"]], [all_of_us, mine], "the page with more of the words comes first in the list")
        sent = json.dumps(self.asked)
        self.assertFalse("syn-secret" in sent or "another" in sent or other in sent)
        self.assertEqual([p["id"] for p in wiki.fitting_pages(self.dir, self.tid, scope=["c2"])["pages"]], [all_of_us], "a role that does not include the customer")
        for bad in ("none", '{"pages": "x"}', "[1]", '{"other": []}'):
            self.answer = bad
            with self.assertRaises(KeyedError):
                wiki.fitting_pages(self.dir, self.tid)
        for i in range(40):
            self.page(f"Filler {i}")
        self.answer = '{"pages": [1]}'
        got = wiki.fitting_pages(self.dir, self.tid)
        self.assertEqual((got["asked"], got["pages"][0]["id"]), (30, mine))

    def test_a_draft_is_only_a_draft(self) -> None:
        for said in ("# Printer does not print\n\n1. Fill the toner.", "```markdown\nTitle: **Printer does not print**\n1. Fill the toner.\n```"):
            self.answer = said
            self.assertEqual(wiki.draft_page(self.dir, self.tid, "fi"), {"ok": True, "title": "Printer does not print", "body": "1. Fill the toner.", "body_html": "<ol><li>Fill the toner.</li></ol>"})
        self.assertIn("Finnish", self.asked[0]["messages"][0]["content"])
        self.assertNotIn("anna@customer.example", json.dumps(self.asked))
        self.assertEqual(list_runbook_wiki(self.dir)["articles"], [])
        self.answer = "Only one line"
        with self.assertRaises(KeyedError):
            wiki.draft_page(self.dir, self.tid)

    def test_own_writing_tools(self) -> None:
        rows = own.checked([{"name": " To  English ", "do": "Translate it into English. {task}"}, {"name": "", "do": " "}])
        self.assertEqual([(x["name"], x["do"]) for x in rows], [("To English", "Translate it into English. {task}")])
        self.assertEqual(own.checked(rows), rows, "it keeps its id")
        self.answer = "The printer works."
        self.assertEqual(ai.write(self.dir, rows[0]["id"], "Tulostin toimii.", {rows[0]["id"]: rows[0]["do"]})["text"], "The printer works.")
        self.assertIn("Translate it into English. {task}", self.asked[0]["messages"][0]["content"])
        for bad in ([{"name": "x"}], [{"do": "x"}], [{"name": "x", "do": "y"}] * 11):
            with self.assertRaises(KeyedError):
                own.checked(bad)
        self.assertEqual(own.own_tools({"ticketWriting": "odd"}), [])
        self.assertEqual([own.own_tools({}), own.own_tools({"ticketWriting": []})], [[own.EXAMPLE], []], "the example is there until the list is saved")
        self.assertNotEqual(own.checked([own.EXAMPLE])[0]["id"], "example", "saved, it is a tool like the others")


class RouteTests(LiveServerCase):
    def test_only_an_administrator_writes_the_tools(self) -> None:
        path = "/api/v51/ai/ticket-writing"
        self.assertEqual([self.call(m, path, b, token=False)[0] for m, b in (("GET", None), ("POST", {"tools": []}))], [401, 401])
        status, res = self.call("POST", path, {"tools": [{"name": "Shorter", "do": "One sentence."}]})
        self.assertEqual((status, self.call("GET", path)[1]["tools"]), (200, res["tools"]))
        shown = self.call("GET", "/api/v57/tickets")[1]["ai"]["own"]
        self.assertEqual(shown, [{"id": res["tools"][0]["id"], "name": "Shorter"}])
        self.assertEqual([self.call("POST", f"/api/v57/tickets/ai-{x}", {"id": "TKT-0"})[1]["error_key"] for x in ("wiki", "draft")], ["aiOff"] * 2)


if __name__ == "__main__":
    unittest.main()
