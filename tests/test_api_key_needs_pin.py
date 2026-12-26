"""Only a page unlocked with the Admin PIN can make an API key, and nobody can before a PIN exists."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase

ROUTE = "/api/auth/api-key"


class ApiKeyNeedsPinTests(LiveServerCase):
    def test_who_can_make_a_key(self) -> None:
        self.assertEqual(self.call("POST", ROUTE, {"action": "generate"}, token=False)[0], 401)
        st, res = self.call("POST", ROUTE, {"action": "generate"})
        self.assertEqual(st, 200)
        key = {"X-Api-Key": res["apiKey"]}
        self.assertEqual(self.call("GET", "/api/v1/summary", token=False, headers=key)[0], 200)
        for action in ("generate", "revoke"):
            self.assertEqual(self.call("POST", ROUTE, {"action": action}, token=False, headers=key)[0], 401, "a key makes no other key")

        saved = self.sm._read_settings_file()
        without_pin = {**saved, "security": {k: v for k, v in saved["security"].items() if k != "pinHash"}, "businessMode": {"enabled": True}}
        self.addCleanup(self.sm._consume_setup_token)  # a token left behind keeps the server of the next test from writing its own
        self.addCleanup(self.sm.load_runtime_settings)
        self.addCleanup(self.sm.SETTINGS_PATH.write_text, json.dumps(saved), encoding="utf-8")
        self.sm.SETTINGS_PATH.write_text(json.dumps(without_pin), encoding="utf-8")
        self.sm.load_runtime_settings()
        st, res = self.call("POST", ROUTE, {"action": "generate"}, token=False)
        self.assertEqual((st, res.get("setupRequired"), res.get("apiKey")), (401, True, None))


if __name__ == "__main__":
    unittest.main()
