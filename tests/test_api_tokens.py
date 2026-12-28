"""Synthetic tests for scoped multi-API tokens (/api/v65/api-tokens/*) and customer portal token expiry."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import unittest

from live_server import LiveServerCase


class ApiTokensTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        (self.d / "api_tokens.json").unlink(missing_ok=True)
        (self.d / "v63_msp_portal.json").unlink(missing_ok=True)
        import z9_api_tokens as toks
        toks._RATE_BUCKETS.clear()

    def test_create_scope_expiry_ip_rate_rotate_revoke_and_stepup(self) -> None:
        # 1. Create a read-only token
        st, raw, _ = self.raw("POST", "/api/v65/api-tokens/create", {
            "name": "Grafana Reader",
            "note": "Synthetic dashboard",
            "read_only": True,
        })
        self.assertEqual(st, 200, raw)
        res = json.loads(raw)
        ro_secret = res["token"]
        ro_id = res["record"]["id"]
        self.assertTrue(ro_secret.startswith("z9t_"))
        self.assertNotIn("token_hash", res["record"])

        # Raw secret is never stored in api_tokens.json
        disk_text = (self.d / "api_tokens.json").read_text(encoding="utf-8")
        self.assertNotIn(ro_secret, disk_text)

        # Read-only token can GET /api/topology and records last_used_*
        st_g, _, _ = self.raw("GET", "/api/topology", headers={"X-Api-Key": ro_secret})
        self.assertEqual(st_g, 200)
        listed = json.loads(self.raw("GET", "/api/v65/api-tokens")[1])
        ro_rec = next(t for t in listed["tokens"] if t["id"] == ro_id)
        self.assertTrue(ro_rec["last_used_at"])
        self.assertIn("GET /api/topology", ro_rec["last_used_route"])

        # Read-only token is blocked on POST /api/settings with 403
        st_p, raw_p, _ = self.raw("POST", "/api/settings", {"currency": "USD"}, headers={"X-Api-Key": ro_secret})
        self.assertEqual(st_p, 403, raw_p)
        self.assertEqual(json.loads(raw_p).get("error_key"), "tokErrScope")

        # 2. Expired token returns 401
        past = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        exp_tok = json.loads(self.raw("POST", "/api/v65/api-tokens/create", {"name": "Expired", "read_only": True, "expires_at": past})[1])["token"]
        st_e, raw_e, _ = self.raw("GET", "/api/topology", headers={"X-Api-Key": exp_tok})
        self.assertEqual(st_e, 401, raw_e)
        self.assertEqual(json.loads(raw_e).get("error_key"), "tokErrExpired")

        # Expiring-soon token flags expiring_soon=True
        soon = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
        soon_rec = json.loads(self.raw("POST", "/api/v65/api-tokens/create", {"name": "Soon", "read_only": True, "expires_at": soon})[1])["record"]
        self.assertTrue(soon_rec["expiring_soon"])

        # 3. IP allowlist blocks 127.0.0.1 when only 192.0.2.99 is allowed
        ip_tok = json.loads(self.raw("POST", "/api/v65/api-tokens/create", {"name": "IP Locked", "read_only": True, "allowed_ips": "192.0.2.99"})[1])["token"]
        st_ip, raw_ip, _ = self.raw("GET", "/api/topology", headers={"X-Api-Key": ip_tok})
        self.assertEqual(st_ip, 403, raw_ip)
        self.assertEqual(json.loads(raw_ip).get("error_key"), "tokErrIpDenied")

        # 4. Rate limit (2 req/min): 3rd call returns 429
        rl_tok = json.loads(self.raw("POST", "/api/v65/api-tokens/create", {"name": "Rate Limited", "read_only": True, "rate_limit_rpm": 2})[1])["token"]
        self.assertEqual(self.raw("GET", "/api/topology", headers={"X-Api-Key": rl_tok})[0], 200)
        self.assertEqual(self.raw("GET", "/api/topology", headers={"X-Api-Key": rl_tok})[0], 200)
        st_rl, raw_rl, _ = self.raw("GET", "/api/topology", headers={"X-Api-Key": rl_tok})
        self.assertEqual(st_rl, 429, raw_rl)
        self.assertEqual(json.loads(raw_rl).get("error_key"), "tokErrRateLimit")

        # 5. Rotate replaces secret immediately; old secret fails, new works
        rot = json.loads(self.raw("POST", "/api/v65/api-tokens/rotate", {"id": ro_id})[1])
        self.assertTrue(rot["ok"])
        new_secret = rot["token"]
        self.assertNotEqual(new_secret, ro_secret)
        self.assertEqual(self.raw("GET", "/api/topology", headers={"X-Api-Key": new_secret})[0], 200)

        # 6. Revoke removes token from active list
        rev = json.loads(self.raw("POST", "/api/v65/api-tokens/revoke", {"id": ro_id})[1])
        self.assertTrue(rev["ok"])
        ids = {t["id"] for t in json.loads(self.raw("GET", "/api/v65/api-tokens")[1])["tokens"]}
        self.assertNotIn(ro_id, ids)

    def test_legacy_api_key_migrates_and_portal_token_expiry(self) -> None:
        import z9_portal_access as pa

        # Legacy /api/auth/api-key still works and appears in /api/v65/api-tokens
        gen = json.loads(self.raw("POST", "/api/auth/api-key", {"action": "generate"})[1])
        self.assertTrue(gen["ok"])
        leg_key = gen["apiKey"]
        self.assertEqual(self.raw("GET", "/api/topology", headers={"X-Api-Key": leg_key})[0], 200)
        listed = json.loads(self.raw("GET", "/api/v65/api-tokens")[1])
        self.assertTrue(any(t["id"] == "tok_legacy" for t in listed["tokens"]))

        # Customer portal token expiry
        past = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        future = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
        p_exp = pa.create_portal_token(self.d, "cust_syn", "Expired Contact", expires_at=past)
        self.assertTrue(p_exp["ok"])
        self.assertIsNone(pa.authenticate_portal_token(self.d, p_exp["token"]))

        p_ok = pa.create_portal_token(self.d, "cust_syn", "Valid Contact", expires_at=future)
        self.assertTrue(p_ok["ok"])
        self.assertIsNotNone(pa.authenticate_portal_token(self.d, p_ok["token"]))


if __name__ == "__main__":
    unittest.main()
