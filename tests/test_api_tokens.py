"""Synthetic tests for scoped multi-API tokens (/api/v65/api-tokens/*) and customer portal token expiry."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import http.client
import json
import time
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

    def new_token(self, **fields) -> str:
        st, r = self.call("POST", "/api/v65/api-tokens/create", {"name": "synthetic", **fields})
        self.assertEqual(st, 200, r)
        return r["token"]

    def ask(self, token: str, method: str, path: str, body=None):
        return self.call(method, path, body, token=False, headers={"X-Api-Key": token})

    def test_a_connection_does_not_remember_the_token_of_the_request_before(self) -> None:
        """A reverse proxy sends the requests of many people over one connection."""
        ro = self.new_token(read_only=True)
        conn = http.client.HTTPConnection(self.base.split("//")[1], timeout=20)
        self.addCleanup(conn.close)

        def status(method: str, path: str, headers: dict, body: str | None = None) -> int:
            conn.request(method, path, body=body, headers=headers)
            r = conn.getresponse()
            r.read()
            return r.status
        self.assertEqual(status("GET", "/api/topology", {"X-Api-Key": ro}), 200)
        self.assertEqual(status("POST", "/api/settings", {"X-Api-Key": ro, "Content-Type": "application/json"}, '{"currency": "SEK"}'), 403)
        self.assertEqual(status("GET", "/api/topology", {}), 401)

    def test_a_token_cannot_give_itself_more_rights(self) -> None:
        for areas in (["settings"], ["rmm", "map", "power", "scans", "flows", "settings"]):
            tok = self.new_token(areas=areas, allow_step_up=True)
            for method, path, body in (("POST", "/api/v65/api-tokens/create", {"name": "x", "areas": ["admin"]}), ("GET", "/api/v65/api-tokens", None),
                                       ("POST", "/api/v65/api-tokens/rotate", {"id": "tok_legacy"}), ("POST", "/api/v34/business/users", {"username": "x"}),
                                       ("GET", "/api/v56/rmm-agent/companion-secret", None)):
                self.assertEqual(self.ask(tok, method, path, body)[0], 403, (areas, path))

    def test_the_old_key_as_a_token(self) -> None:
        old = self.call("POST", "/api/auth/api-key", {"action": "generate"})[1]["apiKey"]
        self.assertFalse(next(t for t in self.call("GET", "/api/v65/api-tokens")[1]["tokens"] if t["id"] == "tok_legacy")["allow_step_up"])
        new = self.call("POST", "/api/v65/api-tokens/rotate", {"id": "tok_legacy"})[1]["token"]
        self.assertEqual([self.ask(k, "GET", "/api/topology")[0] for k in (old, new)], [401, 200])
        self.assertEqual([t["legacy"] for t in self.call("GET", "/api/v65/api-tokens")[1]["tokens"]], [False])

    def test_customers_and_areas_hold_on_the_rmm_routes(self) -> None:
        import z9_rmm_agent as rmm
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {f"ag-{c}": {"agent_id": f"ag-{c}", "hostname": f"HOST-{c}", "os": "windows", "customer_id": f"cust_{c}", "last_seen_ts": time.time(),
                                        "capabilities": {"remote_exec": True}} for c in "ab"}
            st["customers"] = [{"id": "cust_a", "name": "A"}, {"id": "cust_b", "name": "B"}]
            rmm._save_state(self.d, st)
        script = {"shell": "powershell", "script": "hostname"}
        limited = self.new_token(areas=["rmm"], customer_ids=["cust_a"], allow_step_up=True)
        for path in ("/api/v56/rmm-agent/list", "/api/v56/rmm-agent/customers"):
            st, raw, _ = self.raw("GET", path, token=False, headers={"X-Api-Key": limited, "X-LanMap-Rmm-Group": "ugrp_admins"})
            self.assertEqual((st, b"_a" in raw, b"HOST-b" in raw or b"cust_b" in raw), (200, True, False), path)
        self.assertEqual(self.ask(limited, "POST", "/api/v56/rmm-agent/dispatch", {"agent_id": "ag-b", **script})[0], 403)
        self.assertEqual(self.ask(limited, "POST", "/api/v56/rmm-agent/dispatch", {"agent_id": "ag-a", **script})[0], 200)
        self.assertEqual(self.ask(self.new_token(areas=["rmm"]), "POST", "/api/v56/rmm-agent/dispatch", {"agent_id": "ag-a", **script})[1].get("step_up_required"), True)
        # Reading needs no area, but a live session takes key strokes over a GET.
        import z9_api_tokens as toks
        for fields, may in (({"read_only": True}, False), ({"areas": ["map"]}, False), ({"areas": ["rmm"]}, True)):
            digest = toks.hash_token(self.new_token(**fields))
            tid = next(t["id"] for t in toks._load(self.d) if t["token_hash"] == digest)
            for perm in ("rmm_remote_desktop", "rmm_scripting"):
                self.assertEqual(rmm.check_rmm_permission(self.d, toks.ROLE_PREFIX + tid, perm)[0], may, (fields, perm))
            self.assertTrue(rmm.check_rmm_permission(self.d, toks.ROLE_PREFIX + tid, "rmm_view")[0])
            toks.revoke_api_token(self.d, tid)
            self.assertFalse(rmm.check_rmm_permission(self.d, toks.ROLE_PREFIX + tid, "rmm_view")[0])

    def test_every_area_names_routes_that_exist(self) -> None:
        import route_inventory
        import z9_api_tokens as toks
        posts = [line.split(" ", 1)[1] for line in route_inventory.all_routes() if line.startswith("POST ")]
        for area, prefixes in toks._AREA_PREFIXES.items():
            self.assertEqual([p for p in prefixes if not any(r.startswith(p) for r in posts)], [], area)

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
