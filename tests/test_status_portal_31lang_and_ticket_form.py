"""Live HTTP tests for 31-language status pages & customer portal + HTML portal New Ticket form."""
from __future__ import annotations

import re
import unittest
import urllib.error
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

        # Delete portal via API and verify it is removed
        st_del, res_del = self.call("POST", "/api/v60/portals/delete", {"slug": "acme-portal"})
        self.assertEqual(st_del, 200, res_del)
        self.assertEqual(res_del.get("deleted"), "acme-portal")
        st_ls, res_ls = self.call("GET", "/api/v60/portals")
        self.assertEqual(st_ls, 200)
        self.assertNotIn("acme-portal", [p.get("slug") for p in (res_ls.get("portals") or [])])

    def test_portal_form_signs_in_without_the_password_and_sends_once(self) -> None:
        def save(**more):
            st, res = self.call("POST", "/api/v60/portals/save", {"slug": "form-portal", "customer_id": "cust_form", "brand_name": "Form", "enabled": True, "allow_ticket_submit": True, **more})
            self.assertEqual(st, 200, res)

        def post(**fields):
            return self._http("POST", "/portal/form-portal", body=urllib.parse.urlencode(fields).encode("utf-8"))

        def count():
            return sum(1 for t in self.call("GET", "/api/v57/tickets")[1]["tickets"] if t.get("customer_id") == "cust_form")
        save(password="first-password-1")
        code, page = post(password="first-password-1")
        self.assertEqual(code, 200)
        self.assertNotIn("first-password-1", page)
        hidden = {k: re.search(f"name='{k}' value='([^']+)'", page)[1] for k in ("session", "once")}
        form = {"action": "new_ticket", "subject": "Syn ticket", "priority": "low", **hidden}
        for _ in range(2):  # the second is a reload of the page
            code, page = post(**form)
            self.assertEqual((code, "Ticket submitted." in page), (200, True))
        self.assertEqual(count(), 1)
        self.assertNotIn("ticket_failed", page)
        code, page = post(**{**form, "once": "another", "subject": " "})
        self.assertEqual((code, "could not be sent" in page), (200, True))
        self.assertEqual(count(), 1)
        self.assertEqual(post(**{**form, "session": "guess"})[0], 401)
        save(password="second-password-2")
        self.assertEqual(post(**form)[0], 401, "a new password ends the open pages")
        self.assertEqual(count(), 1)

    def test_norwegian_browsers_and_pending_tickets(self) -> None:
        import lannoc_customer_portal as portal
        from lannoc_page_text import pick_lang
        self.assertEqual([pick_lang(x) for x in ("no", "nn-NO,en;q=0.5", "nb-NO", "xx,fi;q=0.8", "")], ["nb", "nb", "nb", "fi", "en"])
        self.assertEqual(portal._portal_state_label(portal._portal_labels("fi"), "state_", "pending"), "Odottaa")


if __name__ == "__main__":
    unittest.main()
