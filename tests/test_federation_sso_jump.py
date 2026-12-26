"""Live HTTP tests for mutual-trust Federation SSO jump between linked Z9 Control Center servers."""
from __future__ import annotations

import _paths  # noqa: F401
import re
import urllib.parse
import unittest

import lannoc_rmm_agent as rmm
import live_server


class TestFederationSsoJump(live_server.LiveServerCase):
    def setUp(self) -> None:
        for f in ("v46_federation.json", "v46_fed_sso.json"):
            (self.d / f).unlink(missing_ok=True)
        self.step = {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def test_mutual_trust_sso_jump_single_use_and_api_key_isolation(self) -> None:
        # 1. Step-Up gate enforced on enabling incoming SSO trust
        st_no, res_no = self.call("POST", "/api/v46/federation/sso-trust", {"acceptEnabled": True, "generate": True})
        self.assertEqual((st_no, res_no.get("step_up_required")), (403, True))

        # 2. Generate trust secret with Step-Up confirmation (shown once, redacted on GET)
        st_ok, res_ok = self.call("POST", "/api/v46/federation/sso-trust", {"acceptEnabled": True, "generate": True}, headers=self.step)
        self.assertEqual(st_ok, 200)
        secret = res_ok.get("generatedSecret")
        self.assertTrue(secret and len(secret) >= 32)
        st_g, cfg = self.call("GET", "/api/v46/federation/sso-trust")
        self.assertEqual((st_g, cfg["acceptEnabled"], cfg["hasSecret"]), (200, True, True))
        self.assertNotIn("generatedSecret", cfg)

        # 3. Link site WITH apiKey only (no ssoSecret) -> SSO jump is refused (API key never becomes a sign-in!)
        self.call("POST", "/api/v46/federation/sites", {"id": "site-poll-only", "name": "Poll Only", "url": self.base, "apiKey": "only-poll-key"})
        st_ref, _ = self.call("POST", "/api/v46/federation/sso-jump", {"id": "site-poll-only"})
        self.assertEqual(st_ref, 400)

        # 4. Link site WITH mutual SSO trust secret -> issue 60s jump ticket
        self.call("POST", "/api/v46/federation/sites", {"id": "site-trusted", "name": "Trusted Site", "url": self.base, "ssoSecret": secret})
        st_j, jmp = self.call("POST", "/api/v46/federation/sso-jump", {"id": "site-trusted"})
        self.assertEqual(st_j, 200, jmp)
        jump_path = urllib.parse.urlsplit(jmp["jumpUrl"]).path + "?" + urllib.parse.urlsplit(jmp["jumpUrl"]).query

        # 5. Redeem ticket at /federation/sso-accept WITHOUT any auth header -> sets real session cookie!
        st_acc, raw_acc, hdrs = self.raw("GET", jump_path, token=False)
        self.assertEqual(st_acc, 200)
        page = raw_acc.decode("utf-8")
        self.assertIn("lanmap_admin_token_v1", page)
        token = re.search(r"lanmap_admin_token_v1',\"([^\"]+)\"", page)[1]
        st_save, _ = self.call("POST", "/api/v46/federation/sites", {"id": "site-new", "name": "New", "url": self.base}, token=False, headers={"X-LanMap-Token": token})
        self.assertEqual(st_save, 200, "the session of the jump can save")
        cookie_hdr = hdrs.get("Set-Cookie") or ""
        self.assertIn("HttpOnly", cookie_hdr)

        # 6. Strict single-use: replaying the exact same ticket returns 403!
        st_rep, _, _ = self.raw("GET", jump_path, token=False)
        self.assertEqual(st_rep, 403)

        # 7. Tampered ticket returns 403!
        for bad in ("abc.invalid", "%C3%A4.%C3%B6", ""):
            st_bad, body, _ = self.raw("GET", f"/federation/sso-accept?ticket={bad}", token=False)
            self.assertEqual(st_bad, 403, bad)
        self.assertIn("fedSsoDenied", body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
