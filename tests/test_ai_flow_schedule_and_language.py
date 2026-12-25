"""AI helpers (/api/v51/ai/*): schedules in AI-built automation flows actually fire, and answers come in the right
language (a fixed AI Response Language wins; on Auto the language the request sent, then the saved display language).
The model is a fake Ollama server on 127.0.0.1 that records what it is sent and answers with synthetic text."""
import _paths  # noqa: F401
import datetime as dt
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import lannoc_ai_flow_builder
import lannoc_ai_reports
import lannoc_flow_scheduler
import lannoc_local_ai


class CronScheduleTests(unittest.TestCase):
    MON_0730 = dt.datetime(2027, 1, 4, 7, 30)   # a Monday
    SAT_0730 = dt.datetime(2027, 1, 9, 7, 30)
    SUN_0000 = dt.datetime(2027, 1, 10, 0, 0)

    def test_normalize(self):
        self.assertEqual(lannoc_flow_scheduler.normalize_cron("0 0 7 * * *"), "0 7 * * *")
        self.assertEqual(lannoc_flow_scheduler.normalize_cron("0 30 7 ? * MON-FRI 2027"), "30 7 * * MON-FRI")
        self.assertEqual(lannoc_flow_scheduler.normalize_cron(" 5 4 * * 0 "), "5 4 * * 0")
        for bad in ("", "every day", "* * *", "0 7 * * * * * *", "0; 7 * * *"):
            self.assertEqual(lannoc_flow_scheduler.normalize_cron(bad), "", bad)

    def test_matches_ranges_lists_names_and_steps(self):
        m = lannoc_flow_scheduler._cron_matches_now
        self.assertTrue(m("30 7 * * 1-5", self.MON_0730))
        self.assertFalse(m("30 7 * * 1-5", self.SAT_0730))
        self.assertTrue(m("30 7 * * MON,SAT", self.SAT_0730))
        self.assertTrue(m("0 0 * * 7", self.SUN_0000))
        self.assertTrue(m("0 0 * * 5-7", self.SUN_0000))
        self.assertTrue(m("*/15 7 * * *", self.MON_0730))
        self.assertFalse(m("*/20 7 * * *", self.MON_0730))
        self.assertTrue(m("0,30 6-8 4 JAN *", self.MON_0730))
        self.assertTrue(m("0 30 7 * * *", self.MON_0730), "the seconds field of a 6-field cron is dropped")
        self.assertFalse(m("0 8 * * *", self.MON_0730))
        for bad in ("70-x 7 * * *", "*/0 * * * *", "0 7 * * FUNDAY", "garbage"):
            self.assertFalse(m(bad, self.MON_0730), bad)

    def test_existing_flow_with_schedule_key_runs(self):
        self.assertEqual(lannoc_flow_scheduler._cron_expr({"schedule": "0 30 7 * * *"}), "30 7 * * *")
        self.assertEqual(lannoc_flow_scheduler._cron_expr({"cron": "15 6 * * *", "schedule": "x"}), "15 6 * * *")
        self.assertEqual(lannoc_flow_scheduler._cron_expr({}), "")

    def test_time_of_day_from_prompt(self):
        f = lannoc_ai_flow_builder._cron_from_prompt
        self.assertEqual(f("every morning at 7 wake the NAS"), "0 7 * * *")
        self.assertEqual(f("daily backup 7:30pm"), "30 19 * * *")
        self.assertEqual(f("joka päivä klo 6.15"), "15 6 * * *")
        self.assertEqual(f("nightly at 12am"), "0 0 * * *")
        self.assertEqual(f("every day"), "0 8 * * *")
        self.assertEqual(f("at 25:00"), "0 8 * * *")

    def _model_flow(self, cfg):
        answer = json.dumps({"name": "Wake NAS", "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "07:00", "cfg": cfg},
            {"id": "n2", "type": "act_wol", "label": "Wake", "cfg": {"target": "nas"}}], "edges": [{"from": "n1", "to": "n2"}]})
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=(answer, "ollama:synthetic")) as llm:
            res = lannoc_ai_flow_builder.generate_flow_from_prompt({}, "every morning at 7 wake the NAS", lang="fi")
        self.assertIn("standard 5-field cron syntax", llm.call_args.args[1], "the model is told the schedule format")
        self.assertIn("never convert time zones", llm.call_args.args[1])
        return next(n for n in res["flow"]["nodes"] if n["type"] == "trigger_cron")["cfg"]

    def test_model_schedule_is_corrected(self):
        self.assertEqual(self._model_flow({"schedule": "0 0 7 * * *"}), {"cron": "0 7 * * *"})
        self.assertEqual(self._model_flow({"cron": "0 7 * * 1-5", "tz": "UTC"}), {"cron": "0 7 * * 1-5", "tz": "UTC"})
        self.assertEqual(self._model_flow({"schedule": "every day at seven"}), {"cron": "0 7 * * *"}, "unusable answer: time from the prompt")
        self.assertEqual(self._model_flow("bad"), {"cron": "0 7 * * *"})

    def test_prompt_time_wins_over_a_wrong_model_time(self):
        def build(prompt, model_cron):
            answer = json.dumps({"name": "x", "nodes": [{"id": "n1", "type": "trigger_cron", "cfg": {"cron": model_cron}}], "edges": []})
            with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=(answer, "ollama:synthetic")):
                return lannoc_ai_flow_builder.generate_flow_from_prompt({}, prompt)["flow"]["nodes"][0]["cfg"]["cron"]
        self.assertEqual(build("on weekdays at 18:30 run the backup playbook", "30 17 * * 1-5"), "30 18 * * 1-5")
        self.assertEqual(build("every monday at 6pm", "0 6 * * 1"), "0 18 * * 1")
        self.assertEqual(build("on weekdays at 18:30", "30 18 * * 1-5"), "30 18 * * 1-5", "a right answer is left alone")
        self.assertEqual(build("every 15 minutes check the NAS", "*/15 * * * *"), "*/15 * * * *", "no time in the prompt: model kept")
        self.assertEqual(build("at 9 every two hours", "0 */2 * * *"), "0 */2 * * *", "a stepped hour is not a plain time")
        self.assertIsNone(lannoc_ai_flow_builder._prompt_time("on the 3rd of each month"))

    def test_built_in_builder_reads_days_and_intervals(self):
        f = lannoc_ai_flow_builder._cron_from_prompt
        self.assertEqual(f("on weekdays at 18:30 run the backup playbook"), "30 18 * * 1-5")
        self.assertEqual(f("weekends at 9am turn on the plug"), "0 9 * * 6,0")
        self.assertEqual(f("every sunday at 23:45 restart docker"), "45 23 * * 0")
        self.assertEqual(f("arkipäivisin klo 7 herätä NAS"), "0 7 * * 1-5")
        self.assertEqual(f("monthly uptime report at 6:15"), "15 6 1 * *")
        self.assertEqual(f("weekly backup"), "0 8 * * 1")
        self.assertEqual(f("every 15 minutes ping the NAS"), "*/15 * * * *")
        self.assertEqual(f("hourly check"), "0 * * * *")
        self.assertFalse(lannoc_ai_flow_builder._prompt_has_schedule("when the NAS goes offline open a ticket"))

    def test_broken_model_answer_is_reported_and_the_schedule_kept(self):
        broken = '{"name":"x","nodes":[{"id":"n1","type":"trigger_cron","cfg":{"cron":"30 18 * * 1-5"}},"edges":[]},{"id":"n2"}]}'
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=(broken, "ollama:synthetic")):
            res = lannoc_ai_flow_builder.generate_flow_from_prompt({}, "on weekdays at 18:30 run the backup playbook")
        self.assertEqual(res["source"], "fallback_invalid_answer")
        self.assertEqual((res["flow"]["nodes"][0]["type"], res["flow"]["nodes"][0]["cfg"]), ("trigger_cron", {"cron": "30 18 * * 1-5"}))
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=("", "fallback_unreachable")):
            self.assertEqual(lannoc_ai_flow_builder.generate_flow_from_prompt({}, "at 7 wake the NAS")["source"], "fallback_unreachable")

    def test_built_in_fallback_uses_the_time(self):
        with mock.patch.object(lannoc_ai_flow_builder, "_call_local_llm", return_value=("", "fallback_disabled")):
            res = lannoc_ai_flow_builder.generate_flow_from_prompt({}, "every morning at 7 wake the NAS")
        self.assertEqual(res["flow"]["nodes"][0]["cfg"], {"cron": "0 7 * * *"})


class _FakeOllama(BaseHTTPRequestHandler):
    seen: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOllama.seen.append(body)
        out = json.dumps({"message": {"content": "Synteettinen vastaus"}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


class AiLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _FakeOllama)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_ailang_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        prev = lannoc_local_ai._V51_DATA_DIR
        self.addCleanup(setattr, lannoc_local_ai, "_V51_DATA_DIR", prev)
        lannoc_local_ai.set_v51_data_dir(self.d)
        _FakeOllama.seen.clear()

    def configure(self, response_language):
        lannoc_local_ai.save_ai_config(self.d, {"enabled": True, "provider": "ollama", "model": "synthetic",
                                                  "baseUrl": f"http://127.0.0.1:{self.srv.server_address[1]}",
                                                  "responseLanguage": response_language})

    def system_prompt(self):
        return next(m["content"] for m in _FakeOllama.seen[-1]["messages"] if m["role"] == "system")

    def test_auto_follows_the_request_language(self):
        self.configure("auto")
        res = lannoc_ai_reports.generate_ai_exec_summary({"uiPreferences": {"lang": "en"}}, {"nodes": []}, self.d, lang="fi")
        self.assertEqual((res["source"], res["lang"], res["narrative"]), ("ollama:synthetic", "fi", "Synteettinen vastaus"))
        sp = self.system_prompt()
        self.assertIn("language 'fi'", sp)
        self.assertIn("Finnish", sp)
        self.assertNotIn("Always write all responses, labels, titles, and summaries in English", sp,
                         "the saved display language no longer overrides the request")

    def test_auto_without_request_language_uses_the_saved_one(self):
        self.configure("auto")
        res = lannoc_ai_reports.ai_explain_diff_or_cve({"uiPreferences": {"lang": "sv"}}, "+ permit tcp any any eq 22")
        self.assertIn("Swedish", self.system_prompt())
        self.assertIn("writing in 'sv'", self.system_prompt())
        self.assertEqual(res["source"], "ollama:synthetic")

    def test_fixed_response_language_wins(self):
        self.configure("en")
        lannoc_ai_reports.draft_ai_incident_report({}, {"nodes": []}, self.d, {"title": "Synthetic outage", "device": "syn-gw", "lang": "fi"})
        sp = self.system_prompt()
        self.assertIn("in English", sp)
        self.assertIn("language 'en'", sp)
        self.assertNotIn("'fi'", sp)

    def test_flow_builder_language(self):
        self.configure("auto")
        lannoc_ai_flow_builder.generate_flow_from_prompt({"uiPreferences": {"lang": "en"}}, "wake the NAS at 7", lang="de")
        self.assertIn("German", self.system_prompt())
        self.configure("fi")
        lannoc_ai_flow_builder.generate_flow_from_prompt({}, "wake the NAS at 7", lang="de")
        self.assertIn("Finnish", self.system_prompt())
        self.assertNotIn("German", self.system_prompt())


if __name__ == "__main__":
    unittest.main()
