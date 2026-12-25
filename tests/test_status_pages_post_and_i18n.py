"""Tests for customer status page POST password auth, Accept-Language localization, and PSA config."""
from __future__ import annotations

import unittest
import urllib.parse

from live_server import LiveServerCase


class StatusPagesPostAndI18nTests(LiveServerCase):
    def test_password_uses_post_not_get_and_honors_accept_language(self) -> None:
        st, res = self.call("POST", "/api/v57/status-pages/save", {
            "slug": "acme-post",
            "title": "Acme Status",
            "password": "top-secret-status-pw",
            "show_maintenance": True,
        })
        self.assertEqual(st, 200, res)

        # GET without password shows a POST form (never method="GET") in visitor's language
        st_get, raw_get, _ = self.raw("GET", "/status/acme-post", headers={"Accept-Language": "fi-FI,fi;q=0.9"})
        self.assertEqual(st_get, 401)
        html_locked = raw_get.decode("utf-8")
        self.assertIn('method="POST"', html_locked)
        self.assertNotIn('method="GET"', html_locked)
        self.assertIn("Avaa tilasivu", html_locked)

        # POST with password in form body unlocks status page in Finnish without putting password in URL
        body = urllib.parse.urlencode({"pw": "top-secret-status-pw"}).encode("utf-8")
        st_post, raw_post, _ = self.raw(
            "POST", "/status/acme-post", body,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept-Language": "fi"},
        )
        self.assertEqual(st_post, 200)
        html_open = raw_post.decode("utf-8")
        self.assertIn("Kaikki järjestelmät toiminnassa", html_open)
        self.assertIn("Valvotut laitteet", html_open)
        self.assertNotIn("top-secret-status-pw", html_open)


if __name__ == "__main__":
    unittest.main()
