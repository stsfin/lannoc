"""Synthetic tests for Ollama JSON mode in AI Build, model/setting-scaled AI timeout, and LLM-parsed Ask My Network."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_ai_chat as chat
import z9_ai_flow_builder as afb
import z9_ask_network as an
import z9_local_ai as lai


class TestAiHelpersUpgrade(unittest.TestCase):
    def test_timeout_scales_with_model_size_and_respects_explicit_setting(self) -> None:
        self.assertEqual(lai.resolve_ai_timeout({"model": "qwen2.5:3b", "timeoutSec": 0}, default=90), 60)
        self.assertEqual(lai.resolve_ai_timeout({"model": "qwen2.5:14b", "timeoutSec": 0}, default=90), 150)
        self.assertEqual(lai.resolve_ai_timeout({"model": "qwen2.5:32b", "timeoutSec": 0}, default=90), 240)
        self.assertEqual(lai.resolve_ai_timeout({"model": "qwen2.5:32b", "timeoutSec": 45}, default=90), 45)
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            res = lai.save_ai_config(d, {"enabled": True, "baseUrl": "http://127.0.0.1:11434", "model": "qwen2.5:14b", "timeoutSec": 180})
            self.assertEqual(res["config"]["timeoutSec"], 180)

    def test_the_seconds_to_wait_count_everywhere(self) -> None:
        waited: list[float] = []
        with tempfile.TemporaryDirectory() as td, mock.patch.object(lai, "ask_model", side_effect=lambda cfg, m, timeout=0, json_only=False: waited.append(timeout) or "ok"):
            d = Path(td)
            for seconds, saved in ((0, 0), (300, 300), (5, 10), (9999, 600)):
                res = lai.save_ai_config(d, {"enabled": True, "model": "syn:3b", "timeoutSec": seconds})
                self.assertEqual(res["config"]["timeoutSec"], saved)
                chat.chat_ai_copilot(d, None, None, "syn question")
                lai.ai_complete(d, "s", "u", timeout=120)
                lai.ai_complete(d, "s", "u")
        self.assertEqual(waited, [180, 120, 60, *[300] * 3, *[10] * 3, *[600] * 3])

    def test_ai_build_uses_ollama_json_mode(self) -> None:
        captured: list[dict] = []

        def fake_ask_model(cfg, messages, timeout=180, json_only=False):
            captured.append({"cfg": cfg, "timeout": timeout, "json_only": json_only})
            return json.dumps({
                "name": "Nightly Wake",
                "nodes": [
                    {"id": "n1", "type": "trigger_cron", "label": "Cron", "cfg": {"cron": "0 7 * * 1-5"}},
                    {"id": "n2", "type": "notify_alert", "label": "Notify", "cfg": {"message": "Done"}},
                ],
                "edges": [{"from": "n1", "to": "n2", "branch": "ok"}],
            })

        saved = {"v45Ai": {"enabled": True, "provider": "ollama", "baseUrl": "http://127.0.0.1:11434", "model": "qwen2.5:14b"}}
        with mock.patch.object(lai, "_resolve_v51_data_dir", return_value=None), mock.patch.object(lai, "ask_model", side_effect=fake_ask_model):
            out = afb.generate_flow_from_prompt(saved, "Every weekday at 07:00 send an alert")
        self.assertTrue(out["ok"])
        self.assertEqual(len(captured), 1)
        self.assertTrue(captured[0]["json_only"])
        self.assertEqual(captured[0]["timeout"], 150)

    def test_ask_my_network_uses_local_ai_when_enabled_and_falls_back(self) -> None:
        topo = {
            "nodes": [
                {"id": "sw-1", "label": "Core Switch", "category": "switch", "online": False},
                {"id": "rt-1", "label": "Main Router", "category": "router", "online": True},
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Local AI enabled -> LLM parses intent to JSON filters, code filters real topology
            saved_on = {"v45Ai": {"enabled": True, "provider": "ollama", "baseUrl": "http://127.0.0.1:11434", "model": "qwen2.5:14b"}}
            fake_reply = json.dumps({"scope": "nodes", "online": False, "keywords": ["switch"], "bitlocker_active": None, "av_active": None, "min_pending_updates": None})
            with mock.patch.object(lai, "_resolve_v51_data_dir", return_value=None), mock.patch.object(lai, "ask_model", return_value=fake_reply):
                res = an.ask_my_network(d, topo, "Which switches are currently unreachable?", saved=saved_on)
            self.assertEqual(res["parser_mode"], "local_ai")
            self.assertEqual([n["id"] for n in res["matched_nodes"]], ["sw-1"])

            # Local AI disabled -> falls back cleanly to heuristic_multilingual
            res_off = an.ask_my_network(d, topo, "offline switch", saved={"v45Ai": {"enabled": False}})
            self.assertEqual(res_off["parser_mode"], "heuristic_multilingual")
            self.assertEqual([n["id"] for n in res_off["matched_nodes"]], ["sw-1"])


if __name__ == "__main__":
    unittest.main()
