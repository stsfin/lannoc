"""Synthetic bidirectional tests for unified v56/v60 customer portal HTML page, POST auth, token access, and i18n."""
from __future__ import annotations

import unittest
import urllib.parse

import live_server


class TestUnifiedCustomerPortal(live_server.LiveServerCase):
    def test_portal_html_post_password_i18n_and_v56_token_unification(self) -> None:
        # 1. Create portal for customer cust-acme
        st, saved = self.call("POST", "/api/v60/portals/save", {
            "slug": "acme-corp",
            "customer_id": "cust-acme",
            "brand_name": "Acme Corp IT",
            "password": "portal-pass-2026",
            "enabled": True,
        })
        self.assertEqual(st, 200)
        self.assertTrue(saved["ok"])

        # 2. Unauthenticated GET /portal/acme-corp with Finnish Accept-Language returns 401 localized POST form
        st_g, body_g, _ = self.raw("GET", "/portal/acme-corp", token=False, headers={"Accept-Language": "fi-FI,fi;q=0.9"})
        self.assertEqual(st_g, 401)
        html_g = body_g.decode("utf-8")
        self.assertIn("Asiakasportaali", html_g)
        self.assertIn("method='POST'", html_g)

        # 3. POST /portal/acme-corp with valid password returns 200 localized portal page with endpoints/tickets/invoices
        form = urllib.parse.urlencode({"password": "portal-pass-2026"}).encode("utf-8")
        st_p, body_p, _ = self.raw(
            "POST",
            "/portal/acme-corp",
            body=form,
            token=False,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept-Language": "de-DE"},
        )
        self.assertEqual(st_p, 200)
        html_p = body_p.decode("utf-8")
        self.assertIn("Acme Corp IT", html_p)
        self.assertIn("Verwaltete Endpunkte", html_p)
        self.assertIn("Rechnungen", html_p)

        # 4. Unified v56 token unlocks v60 portal JSON & HTML without needing the portal password
        st_tk, tk = self.call("POST", "/api/v56/portal/tokens/create", {"customer_id": "cust-acme", "label": "CEO"})
        self.assertEqual(st_tk, 200)
        tok_val = tk["token"]
        st_v60, v60 = self.call(
            "GET",
            "/api/v60/portal/acme-corp",
            token=False,
            headers={"Authorization": f"Bearer {tok_val}", "Accept-Language": "sv-SE"},
        )
        self.assertEqual(st_v60, 200)
        self.assertTrue(v60["ok"])
        self.assertEqual(v60["lang"], "sv")
        self.assertIn("invoices", v60)


if __name__ == "__main__":
    unittest.main()
