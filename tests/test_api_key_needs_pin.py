"""Only a signed-in administrator can make an API key, and nobody can before the setup."""
from __future__ import annotations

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


class NotSetUpTests(LiveServerCase):
    first = None

    def test_no_key_before_the_setup(self) -> None:
        st, res = self.call("POST", ROUTE, {"action": "generate"}, token=False)
        self.assertEqual((st, res.get("setupRequired"), res.get("apiKey")), (401, True, None))


if __name__ == "__main__":
    unittest.main()
