"""The AI script assistant (/api/v63/rmm/ai-script). The model is faked."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from live_server import LiveServerCase

VIEWER = "ugrp_syn_ai_view"
DRAFT = {"ok": True, "reply": "```powershell\nGet-Service Spooler\n```", "model": "syn-model"}


class RmmAiScriptTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        import lannoc_visibility as ai
        rmm.save_user_group(self.d, {"id": VIEWER, "name": "Synthetic viewer", "customer_ids": [], "permissions": {"rmm_view": True}})
        ai.save_ai_config(self.d, {"enabled": True, "baseUrl": "http://127.0.0.1:9", "model": "syn-model"})
        self.ai = ai

    def ask(self, reply: dict = DRAFT, group: str = "ugrp_admins", **body: object) -> tuple[int, dict]:
        with mock.patch.object(self.ai, "ai_complete", return_value=reply) as self.model:
            st, raw, _ = self.raw("POST", "/api/v63/rmm/ai-script", body, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def test_drafts_and_explains(self) -> None:
        st, res = self.ask(prompt="check the spooler", os="windows")
        self.assertEqual((st, res["shell"], res["script"]), (200, "powershell", "Get-Service Spooler"))
        self.assertNotIn("LAN NOC", str(self.model.call_args))
        st, res = self.ask({"ok": True, "reply": "- Shows disks", "model": "m"}, mode="explain", existing_script="df -h", os="darwin")
        self.assertEqual((st, res["shell"], res["explanation"]), (200, "bash", "- Shows disks"))

    def test_the_answer_is_in_the_language_of_the_screen(self) -> None:
        self.ask({"ok": True, "reply": "- x"}, mode="explain", existing_script="df -h", lang="fi")
        self.assertEqual(self.model.call_args.kwargs.get("ui_lang"), "fi")

    def test_only_a_role_that_may_run_scripts(self) -> None:
        self.assertEqual(self.ask(prompt="x", group=VIEWER)[0], 403)
        self.model.assert_not_called()

    def test_refusals_can_be_translated(self) -> None:
        for body in ({"prompt": ""}, {"mode": "explain"}):
            st, res = self.ask(**body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)
        st, res = self.ask({"ok": True, "reply": " "}, prompt="x")
        self.assertEqual((st, bool(res.get("error_key"))), (400, True))
        self.ai.save_ai_config(self.d, {"enabled": False})
        st, res = self.ask(prompt="x")
        self.assertEqual((st, res.get("ai_disabled"), bool(res.get("error_key"))), (400, True, True))


if __name__ == "__main__":
    unittest.main()
