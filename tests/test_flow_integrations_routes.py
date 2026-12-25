"""Which blocks the flow builder offers (/api/v61/integrations/status): from the settings the integrations really use."""
from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from msp_fleet_case import FleetCase

U = "/api/v61/integrations/status"
KEYS = ("proxmox", "homeAssistant", "ansibleBridge", "v48ItGlue", "v49Cmdb", "v50JsmAssets", "reports")


class FlowIntegrationTests(FleetCase):
    def status(self) -> dict[str, bool]:
        return self.call("GET", U)[1]["integrations"]

    def setUp(self) -> None:
        super().setUp()
        self.set_settings(**{k: None for k in KEYS})
        (self.d / "v45_ai_copilot.json").unlink(missing_ok=True)

    def test_nothing_is_set_up(self) -> None:
        with mock.patch("shutil.which", return_value=None):
            s = self.status()
        self.assertEqual({k for k in ("proxmox", "ansible", "semaphore", "itglue", "cmdb", "jsm", "ai_triage", "email_relay") if s[k]}, set())
        self.assertTrue(s["rmm"])

    def test_each_one_shows_up_once_it_is_set_up(self) -> None:
        self.set_settings(
            proxmox={"host": "192.0.2.10", "tokenId": "syn@pve!t", "tokenSecret": "syn"},
            ansibleBridge={"provider": "semaphore", "url": "https://semaphore.example", "token": "syn"},
            v48ItGlue={"enabled": True, "apiKey": "syn"}, v49Cmdb={"enabled": True, "baseUrl": "https://netbox.example", "apiToken": "syn"},
            v50JsmAssets={"enabled": True, "workspaceId": "syn", "apiToken": "syn"}, reports={"provider": "smtp", "smtpHost": "mail.example"})
        self.assertEqual(self.call("POST", "/api/v45/ai/config", {"enabled": True, "provider": "ollama", "baseUrl": "http://127.0.0.1:9"})[0], 200)
        s = self.status()
        self.assertEqual([k for k in ("proxmox", "semaphore", "itglue", "cmdb", "jsm", "ai_triage", "email_relay") if not s[k]], [])
        self.assertNotIn("syn@pve", json.dumps(self.call("GET", U)[1]))

    def test_email_counts_only_when_a_mail_can_be_sent(self) -> None:
        for cfg, ready in (({"smtpHost": "mail.example"}, True),  # no provider saved: SMTP, as the mailer takes it
                           ({"provider": "gmail", "refreshToken": "syn", "tokenProvider": "gmail"}, True),
                           ({"provider": "m365", "refreshToken": "syn", "tokenProvider": "gmail"}, False),
                           ({"provider": "gmail", "smtpHost": "mail.example"}, False)):
            self.set_settings(reports=cfg)
            self.assertEqual(self.status()["email_relay"], ready, cfg)

    def test_the_ai_settings_are_found_without_the_data_dir_variable(self) -> None:
        """As after a restart of a server started without DATA_DIR, before anyone opened an AI page."""
        self.assertEqual(self.call("POST", "/api/v45/ai/config", {"enabled": True, "provider": "ollama", "baseUrl": "http://127.0.0.1:9"})[0], 200)
        with mock.patch.dict(os.environ):
            os.environ.pop("DATA_DIR", None)
            self.assertTrue(self.status()["ai_triage"])


class ExplainLogEntryTests(FleetCase):
    def test_it_asks_the_ai_model_from_the_settings(self) -> None:
        self.call("POST", "/api/v45/ai/config", {"enabled": True, "provider": "ollama", "baseUrl": "http://127.0.0.1:9", "model": "syn-model"})
        self.addCleanup((self.d / "v45_ai_copilot.json").unlink, missing_ok=True)
        asked: list[str] = []

        def answer(req, timeout=0):  # noqa: ANN001, ANN202
            import io
            asked.append(req.full_url)
            return io.BytesIO(json.dumps({"message": {"content": "Synthetic explanation"}, "response": "Synthetic explanation"}).encode())
        with mock.patch("lannoc_local_ai.open_url", answer):
            st, res = self.call("POST", "/api/v56/rmm-agent/ops/logs/explain", {"entry": {"message": "Synthetic disk warning"}})
        self.assertEqual((st, res["explanation"], len(asked)), (200, "Synthetic explanation", 1))


if __name__ == "__main__":
    unittest.main()
