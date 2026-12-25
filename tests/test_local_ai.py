"""The local AI: one way to ask the model for the chat, the flows, the reports and NetBrain, against made-up servers on 127.0.0.1."""
from __future__ import annotations

import _paths  # noqa: F401
import http.server
import json
import os
import threading
import time
import unittest
from typing import Any
from unittest import mock

from live_server import LiveServerCase

import lannoc_automation as auto
import lannoc_probe_netbrain as netbrain
import lannoc_visibility as vis

CONFIG, CHAT, MODELS = "/api/v45/ai/config", "/api/v45/ai/chat", "/api/v45/ai/models"


class Model:
    """Answers as Ollama (/api/...) and as an OpenAI-compatible server (/v1/...) do. seen: (path, key, body) of every request."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str, dict[str, Any]]] = []
        self.reply, self.knows_think, self.fails, self.redirect = "Synthetic answer", True, (0, {}), ""
        me = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self, status: int, data: Any) -> None:
                raw = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", me.redirect)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def handle_any(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
                me.seen.append((self.path, self.headers.get("Authorization") or "", body))
                if me.redirect:
                    return self.answer(302, {})
                if me.fails[0]:
                    return self.answer(*me.fails)
                if "think" in body and not me.knows_think:
                    return self.answer(400, {"error": "registry.example/syn does not support thinking"})
                known = {"/api/tags": {"models": [{"name": "syn:9b"}]}, "/v1/models": {"data": [{"id": "syn-openai"}]},
                         "/api/chat": {"message": {"content": me.reply}}, "/v1/chat/completions": {"choices": [{"message": {"content": me.reply}}]}}
                return self.answer(200, known[self.path]) if self.path in known else self.answer(404, {"error": {"message": "no such page"}})

            do_GET = do_POST = handle_any

            def log_message(self, *a: Any) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class LocalAiCase(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "v45_ai_copilot.json").unlink(missing_ok=True)
        self.addCleanup((self.d / "v45_ai_copilot.json").unlink, missing_ok=True)
        self.addCleanup(setattr, auto, "_V51_DATA_DIR", auto._V51_DATA_DIR)
        auto.set_v51_data_dir(self.d)
        self.model = self.new_model()

    def new_model(self) -> Model:
        m = Model()
        self.addCleanup(m.close)
        return m

    def set_up(self, **over: Any) -> dict[str, Any]:
        st, res = self.call("POST", CONFIG, {"enabled": True, "provider": "ollama", "baseUrl": self.model.url, "model": "syn:9b", **over})
        self.assertEqual(st, 200, res)
        return res["config"]

    def ask(self, prompt: str = "What is down?", **body: Any) -> tuple[int, dict[str, Any]]:
        return self.call("POST", CHAT, {"prompt": prompt, **body})

    def everyone(self) -> dict[str, tuple[str, str]]:
        """Every feature that asks the model: name -> (answer, error text)."""
        chat, done = self.ask()[1], vis.ai_complete(self.d, "s", "u")
        flow, source = auto._call_local_llm({}, "s", "u", timeout=5)
        return {"chat": (chat.get("reply", ""), chat.get("error", "")), "one task": (done.get("reply", ""), done.get("error", "")),
                "flows": (flow, str(getattr(source, "why", "") or ""))}


class OneWayToAskTests(LocalAiCase):
    def check_all_answer(self) -> None:
        self.assertEqual({k: v[0] for k, v in self.everyone().items()}, dict.fromkeys(("chat", "one task", "flows"), "Synthetic answer"))

    def test_a_key_kept_in_a_secret_store_reaches_the_server_from_everywhere(self) -> None:
        with mock.patch.dict(os.environ, {"LANNOC_SYN_AI": "syn-key-1"}):
            for provider in ("ollama", "openai"):
                self.set_up(provider=provider, apiKey="${ENV:LANNOC_SYN_AI}")
                self.check_all_answer()
        self.assertEqual({key for _, key, _ in self.model.seen}, {"Bearer syn-key-1"})

    def test_a_key_that_cannot_be_looked_up_is_not_sent_as_text(self) -> None:
        self.set_up(apiKey="${ENV:LANNOC_SYN_MISSING}")
        for name, (answer, error) in self.everyone().items():
            self.assertEqual(answer, "", name)
            self.assertTrue(error, name)
        self.assertEqual(self.model.seen, [])

    def test_an_address_ending_in_v1(self) -> None:
        for provider in ("openai", "ollama"):
            for tail in ("/v1", "/v1/", "/v1/chat/completions"):
                self.set_up(provider=provider, baseUrl=self.model.url + tail)
                self.check_all_answer()
                st, res = self.call("POST", MODELS, {})
                self.assertEqual((st, res.get("models")), (200, ["syn-openai"]), (provider, tail))

    def test_an_address_without_http(self) -> None:
        self.set_up(baseUrl=self.model.url.removeprefix("http://"))
        self.check_all_answer()

    def test_an_address_that_is_not_a_web_address_is_refused(self) -> None:
        for bad in ("file:///etc/passwd", "ftp://192.0.2.1/x", "http://"):
            st, res = self.call("POST", CONFIG, {"baseUrl": bad})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), bad)
            st, res = self.call("POST", MODELS, {"baseUrl": bad})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), bad)

    def test_a_model_without_the_thinking_switch(self) -> None:
        self.model.knows_think = False
        self.set_up()
        self.check_all_answer()

    def test_the_reason_reaches_everyone(self) -> None:
        self.set_up()
        self.model.fails = (404, {"error": "model 'syn:9b' not found"})
        for name, (answer, error) in self.everyone().items():
            self.assertEqual(answer, "", name)
            self.assertIn("model 'syn:9b' not found", error, name)
        self.model.fails = (200, b"<html>Sign in</html>")
        self.assertEqual([bool(v[1]) for v in self.everyone().values()], [True] * 3)
        self.model.fails, self.model.reply = (0, {}), "  "
        self.assertEqual(self.ask()[1].get("error_key"), "v64AiEmpty")

    def test_a_redirect_does_not_take_the_key_along(self) -> None:
        other = self.new_model()
        self.set_up(provider="openai", apiKey="syn-key-2")
        self.model.redirect = other.url + "/v1/models"
        self.assertEqual(self.call("POST", MODELS, {})[1].get("error_key"), "errRedirected")
        self.assertEqual(self.ask()[1].get("error_key"), "errRedirected")
        self.assertEqual(other.seen, [])

    def test_netbrain_asks_the_same_way(self) -> None:
        self.model.knows_think = False
        self.model.reply = json.dumps({"suggestions": [{"nodeId": "n1", "suggestedCategory": "server", "confidence": 80, "reasons": ["syn"]}]})
        with mock.patch.dict(os.environ, {"LANNOC_SYN_AI": "syn-key-3"}):
            res = netbrain.run_netbrain_analysis(
                {"ai": {"enabled": True, "provider": "ollama", "baseUrl": self.model.url, "model": "syn:9b", "apiKey": "${ENV:LANNOC_SYN_AI}"}},
                {"nodes": [{"id": "n1", "label": "Mystery", "category": "unknown", "ips": ["192.0.2.9"]}]})
        self.assertEqual([(s["nodeId"], s["suggestedCategory"]) for s in res["suggestions"]], [("n1", "server")])
        self.assertEqual({key for _, key, _ in self.model.seen}, {"Bearer syn-key-3"})
        self.assertEqual(self.model.seen[0][2]["format"], "json")


class SettingsTests(LocalAiCase):
    def test_two_saves_at_once_keep_both_changes(self) -> None:
        self.set_up()
        read = vis._load_json

        def slow(*a: Any) -> Any:
            data = read(*a)
            time.sleep(0.1)
            return data
        with mock.patch.object(vis, "_load_json", slow):
            jobs = [threading.Thread(target=vis.save_ai_config, args=(self.d, part)) for part in ({"summarizeTerminalSessions": True}, {"model": "syn:2b"})]
            [j.start() for j in jobs]
            [j.join() for j in jobs]
        cfg = vis.get_ai_config(self.d)["config"]
        self.assertEqual((cfg["summarizeTerminalSessions"], cfg["model"]), (True, "syn:2b"))

    def test_the_saved_key_stays_with_its_server(self) -> None:
        other = self.new_model()
        self.set_up(apiKey="syn-key-4")
        st, res = self.call("POST", MODELS, {"baseUrl": other.url})
        self.assertEqual((st, res.get("error_key")), (400, "errSecretNewAddress"))
        st, res = self.call("POST", CONFIG, {"baseUrl": other.url})
        self.assertEqual((st, res.get("error_key")), (400, "errSecretNewAddress"))
        self.assertEqual(other.seen, [])
        self.assertEqual(self.call("GET", CONFIG)[1]["config"]["baseUrl"], self.model.url)
        # The same server, a new key, or no key at all are all fine.
        self.assertTrue(self.set_up(baseUrl=self.model.url + "/v1")["hasApiKey"])
        self.assertTrue(self.set_up(baseUrl=other.url, apiKey="syn-key-5")["hasApiKey"])
        self.assertFalse(self.set_up(clearApiKey=True)["hasApiKey"])


class ChatTests(LocalAiCase):
    def test_the_question_is_asked_once(self) -> None:
        self.set_up()
        before = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
        for messages in (before, before + [{"role": "user", "content": "What is down?"}]):  # a page opened before the update sends it along
            self.model.seen.clear()
            self.ask(messages=messages)
            self.assertEqual([m["content"] for m in self.model.seen[0][2]["messages"][1:]], ["Hi", "Hello", "What is down?"])

    def test_devices_nobody_checked_are_not_online(self) -> None:
        self.set_up()
        self.save_map({"nodes": [{"id": "a", "label": "syn-up", "online": True, "ports": [{"port": 445, "service": "smb"}]}, {"id": "b", "label": "syn-down", "online": False},
                                 {"id": "c", "label": "syn-new"}, {"id": "d", "label": "syn-null", "online": None}], "links": []})
        self.ask()
        self.assertIn("Total devices: 4 (Online: 1, Offline: 1, Not checked: 2)", self.model.seen[0][2]["messages"][0]["content"])
        self.assertIn("syn-up[445]", self.model.seen[0][2]["messages"][0]["content"])  # the ports a scan found

    def test_the_map_comes_from_where_it_is_kept(self) -> None:
        """In Business Mode the map is in the database, not in topology.json."""
        self.set_up()
        with mock.patch.dict(self.sm.ROUTER._services, {"load_topology": lambda: {"nodes": [{"id": "x", "label": "syn-from-db", "online": False}], "links": []}}):
            self.ask()
        self.assertIn("syn-from-db", self.model.seen[0][2]["messages"][0]["content"])

    def test_refusals_have_a_text_key(self) -> None:
        self.set_up(enabled=False)
        self.assertEqual((self.ask()[0], self.ask()[1].get("error_key")), (400, "v64AiOff"))
        self.assertEqual(vis.ai_complete(self.d, "s", "u").get("error_key"), "v64AiOff")
        self.set_up()
        self.assertEqual(self.ask(" ")[1].get("error_key"), "errFillIn")


class ReasonTests(LocalAiCase):
    """What is written without the AI says why the AI did not write it."""

    def setUp(self) -> None:
        super().setUp()
        self.set_up()
        self.model.fails = (500, {"error": "syn out of memory"})

    def test_reports_and_flows_say_why(self) -> None:
        self.save_map({"nodes": [{"id": "a", "label": "syn-up", "online": True}], "links": []})
        for path, body in (("exec-summary", {}), ("incident-report", {"device": "syn-up", "title": "Syn", "durationMin": 5}), ("build-flow", {"prompt": "every day at 7 ping 192.0.2.1"})):
            st, res = self.call("POST", f"/api/v51/ai/{path}", body)
            self.assertEqual((st, res["source"]), (200, "fallback_unreachable"), path)
            self.assertEqual((res["aiError"]["error_key"], "syn out of memory" in res["aiError"]["error"]), ("errServiceAnswer", True), path)
        st, res = self.call("POST", "/api/v51/ai/explain", {"kind": "diff", "content": "+ no ip http server"})
        self.assertEqual((st, res["error_key"]), (400, "errServiceAnswer"))

    def test_the_ai_step_says_why(self) -> None:
        res = auto.ai_triage_for_flow({}, "syn log line")
        self.assertIn("syn out of memory", res["reason"])

    def test_an_answer_that_is_not_a_flow(self) -> None:
        self.model.fails, self.model.reply = (0, {}), "I would rather not."
        res = self.call("POST", "/api/v51/ai/build-flow", {"prompt": "every day at 7 ping 192.0.2.1"})[1]
        self.assertEqual((res["source"], res["aiError"]["error_key"]), ("fallback_invalid_answer", "aiErrBadFlow"))

    def test_the_summary_is_given_only_what_is_known(self) -> None:
        self.model.fails = (0, {})
        self.save_map({"nodes": [{"id": "a", "label": "syn-up", "online": True}, {"id": "b", "label": "syn-new"}], "links": []})
        self.call("POST", "/api/v51/ai/exec-summary", {})
        facts = self.model.seen[-1][2]["messages"][1]["content"]
        self.assertIn("Not checked: 1", facts)
        self.assertNotIn("Rack Load", facts)  # nothing was measured

    def test_switched_off_is_no_error(self) -> None:
        self.set_up(enabled=False)
        res = self.call("POST", "/api/v51/ai/exec-summary", {})[1]
        self.assertEqual((res["source"], res.get("aiError")), ("fallback_disabled", None))


if __name__ == "__main__":
    unittest.main()
