"""Tests for local-only break-glass emergency sign-in."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase
import lannoc_break_glass as bg


class BreakGlassSignInTests(LiveServerCase):
    def test_issue_redeem_once_and_reject_reuse_or_expired(self) -> None:
        issued = bg.issue_break_glass_token(self.d, ttl_minutes=10)
        tok = issued["token"]
        self.assertTrue(tok.startswith("bg_"))

        # Raw token must NEVER be stored on disk (only its SHA-256 hash)
        raw_disk = (self.d / ".break_glass.json").read_text(encoding="utf-8")
        self.assertNotIn(tok, raw_disk)

        # Wrong token returns 401 and does not consume valid token
        st_bad, _ = self.call("POST", "/api/auth/break-glass", {"token": "bg_wrong"})
        self.assertEqual(st_bad, 401)
        self.assertTrue((self.d / ".break_glass.json").is_file())

        told: list = []
        services = self.sm.ROUTER._services
        real = services["notify_alert"]
        services["notify_alert"] = lambda *a: told.append(a)
        self.addCleanup(services.__setitem__, "notify_alert", real)

        # Valid token returns 200 with a working admin session token and deletes .break_glass.json
        st_ok, res = self.call("POST", "/api/auth/break-glass", {"token": tok})
        self.assertEqual(st_ok, 200, res)
        self.assertTrue(res.get("breakGlass"))
        self.assertTrue(res.get("token"))
        self.assertFalse((self.d / ".break_glass.json").exists())

        self.assertIn("break_glass_used", [a[0] for a in told], "somebody hears about it")

        # Reusing the same token must fail
        st_again, _ = self.call("POST", "/api/auth/break-glass", {"token": tok})
        self.assertEqual(st_again, 401)

        # Expired token must fail
        issued2 = bg.issue_break_glass_token(self.d, ttl_minutes=5)
        rec = json.loads((self.d / ".break_glass.json").read_text(encoding="utf-8"))
        rec["expires_at"] = time.time() - 10
        (self.d / ".break_glass.json").write_text(json.dumps(rec), encoding="utf-8")
        st_exp, _ = self.call("POST", "/api/auth/break-glass", {"token": issued2["token"]})
        self.assertEqual(st_exp, 401)


if __name__ == "__main__":
    unittest.main()
