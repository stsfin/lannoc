"""Tests for Business Mode account sign-in on /mobile."""
from __future__ import annotations

import unittest

from live_server import LiveServerCase


class MobileAccountSignInTests(LiveServerCase):
    def test_mobile_page_exposes_account_and_pin_signin(self) -> None:
        st, raw, _ = self.raw("GET", "/mobile")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        self.assertIn("/api/v34/business/login", html)
        self.assertIn("/api/v34/business/logout", html)
        self.assertIn("/api/v35/oidc/login?next=/mobile", html)
        self.assertIn('id="m-sso-btn"', html)
        self.assertIn('id="m-form-acct"', html)
        self.assertIn('id="m-acct-user"', html)
        self.assertIn('id="m-acct-pass"', html)
        self.assertIn('id="m-acct-totp"', html)
        self.assertIn('id="m-form-pin"', html)


if __name__ == "__main__":
    unittest.main()
