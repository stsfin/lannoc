"""Live HTTP tests for 31-language status pages & customer portal + HTML portal New Ticket form."""
from __future__ import annotations

import unittest
import urllib.parse
import urllib.request

from live_server import LiveServerCase


class TestStatusPortal31LangAndTicketForm(LiveServerCase):
    def _http(self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, str]:
        req = urllib.request.Request(self.base + path, method=method, data=body, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def test_status_page_and_portal_support_non_legacy_languages_and_ticket_form(self) -> None:
        # 1. Create a public status page
        st_sp, res_sp = self.call("POST", "/api/v57/status-pages/save", {
            "slug": "acme-status",
            "title": "Acme Status",
            "enabled": True,
        })
        self.assertEqual(st_sp, 200, res_sp)

        # Request status page in Czech (cs), Greek (el), and Serbian (sr) — none were in the old 12-lang table!
        for lang, expected_phrase in (
            ("cs", "Všechny systémy"),
            ("el", "Όλα τα συστήματα"),
            ("sr", "Svi sistemi"),
        ):
            code, html = self._http("GET", "/status/acme-status", headers={"Accept-Language": f"{lang},en;q=0.5"})
            self.assertEqual(code, 200)
            self.assertIn(f'lang="{lang}"', html)
            self.assertNotIn("All Systems Operational", html, f"Status page fell back to English for {lang}")

        # 2. Create a customer portal with ticket submission enabled
        st_cp, res_cp = self.call("POST", "/api/v60/portals/save", {
            "slug": "acme-portal",
            "customer_id": "cust_acme",
            "brand_name": "Acme Corp",
            "password": "portal-password-123",
            "enabled": True,
            "allow_ticket_submit": True,
        })
        self.assertEqual(st_cp, 200, res_cp)

        # Open portal in Hungarian (hu) via POST login
        form_login = urllib.parse.urlencode({"password": "portal-password-123"}).encode("utf-8")
        code_p, html_p = self._http(
            "POST",
            "/portal/acme-portal",
            body=form_login,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept-Language": "hu-HU,hu;q=0.9"},
        )
        self.assertEqual(code_p, 200)
        self.assertIn("lang='hu'", html_p)
        self.assertIn("name='action' value='new_ticket'", html_p)
        self.assertNotIn("Customer Portal", html_p)

        # Submit a new support ticket directly through the HTML portal form
        form_ticket = urllib.parse.urlencode({
            "action": "new_ticket",
            "password": "portal-password-123",
            "subject": "Office printer offline",
            "description": "3rd floor printer is not responding.",
            "priority": "high",
        }).encode("utf-8")
        code_t, html_t = self._http(
            "POST",
            "/portal/acme-portal",
            body=form_ticket,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept-Language": "fi-FI,fi;q=0.9"},
        )
        self.assertEqual(code_t, 200)
        self.assertIn("lang='fi'", html_t)
        self.assertIn("Office printer offline", html_t)
        # Ticket status must be translated (not raw English "open")
        self.assertNotIn("<td>open</td>", html_t)


if __name__ == "__main__":
    unittest.main()
