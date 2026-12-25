"""Synthetic bidirectional tests for Federation Master Wallboard and signed SSO sign-in jump."""
from __future__ import annotations

import time
import unittest
import urllib.parse

import live_server
import lannoc_linked_sites as fed


class TestFederationWallboardAndSsoJump(live_server.LiveServerCase):
    def test_master_wallboard_and_signed_sso_jump_replay_protection(self) -> None:
        # 1. Add two linked sites (one with shared API key, one OIDC-only)
        st1, s1 = self.call("POST", "/api/v46/federation/sites", {
            "name": "Helsinki DC",
            "url": "https://hel.example.com",
            "apiKey": "shared-fed-secret-key-2026",
        })
        self.assertEqual(st1, 200)
        hel_id = next(s["id"] for s in s1["sites"] if s["name"] == "Helsinki DC")

        st2, s2 = self.call("POST", "/api/v46/federation/sites", {
            "name": "Berlin Branch",
            "url": "https://ber.example.com",
        })
        self.assertEqual(st2, 200)
        ber_id = next(s["id"] for s in s2["sites"] if s["name"] == "Berlin Branch")

        # 2. Master wallboard JSON & standalone HTML combine local + both linked sites
        st_wb, wb = self.call("GET", "/api/v46/federation/wallboard")
        self.assertEqual(st_wb, 200)
        self.assertEqual(wb["site_count"], 3)
        self.assertTrue(any(s["name"] == "Helsinki DC" for s in wb["sites"]))

        st_html, raw_html, _ = self.raw("GET", "/federation/wallboard")
        self.assertEqual(st_html, 200)
        self.assertIn(b"Z9 Federation Master Wallboard", raw_html)
        self.assertIn(b"Helsinki DC", raw_html)

        # 3. Signed SSO jump for Helsinki DC -> valid once, replay rejected, tamper rejected
        st_j1, j1 = self.call("POST", "/api/v46/federation/sso-jump", {"id": hel_id})
        self.assertEqual(st_j1, 200)
        self.assertEqual(j1["mode"], "signed")
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(j1["jump_url"]).query)
        ok, err = fed.verify_sso_jump_token(
            qs["site"][0], qs["actor"][0], int(qs["exp"][0]), qs["nonce"][0], qs["sig"][0], "shared-fed-secret-key-2026"
        )
        self.assertTrue(ok, err)
        # Replay rejected
        ok_rep, err_rep = fed.verify_sso_jump_token(
            qs["site"][0], qs["actor"][0], int(qs["exp"][0]), qs["nonce"][0], qs["sig"][0], "shared-fed-secret-key-2026"
        )
        self.assertFalse(ok_rep)
        self.assertIn("already used", err_rep)
        # Expired rejected
        ok_exp, _ = fed.verify_sso_jump_token(
            qs["site"][0], qs["actor"][0], int(time.time()) - 10, "new-nonce", qs["sig"][0], "shared-fed-secret-key-2026"
        )
        self.assertFalse(ok_exp)

        # 4. OIDC fallback when no API key is stored
        st_j2, j2 = self.call("POST", "/api/v46/federation/sso-jump", {"id": ber_id})
        self.assertEqual(st_j2, 200)
        self.assertEqual(j2["mode"], "oidc")
        self.assertIn("/api/v35/oidc/login", j2["jump_url"])


if __name__ == "__main__":
    unittest.main()
