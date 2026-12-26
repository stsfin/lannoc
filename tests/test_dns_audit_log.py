"""Live HTTP tests verifying DNS provider, zone, and ACME changes are logged in the audit log without credentials."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase


class TestDnsAuditLog(LiveServerCase):
    def _audit_entries(self) -> list[dict]:
        p = self.d / "compliance_audit_chain.jsonl"
        if not p.exists():
            return []
        return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]

    def test_provider_zone_import_and_acme_changes_logged_without_secrets(self) -> None:
        secret_tok = "cf-super-secret-token-never-log-me-999"
        # 1. Save provider
        st_p, res_p = self.call("POST", "/api/v87/dns/provider/save", {
            "id": "cf_audit_test",
            "name": "Cloudflare Test",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": secret_tok},
        })
        self.assertEqual(st_p, 200, res_p)

        # 2. Save zone
        st_z, res_z = self.call("POST", "/api/v87/dns/zone/save", {
            "domain": "audit-test.example",
            "provider_id": "cf_audit_test",
            "records": [{"type": "A", "name": "@", "value": "192.0.2.10", "ttl": 300}],
        })
        self.assertEqual(st_z, 200, res_z)

        # 3. Import zone
        st_i, res_i = self.call("POST", "/api/v87/dns/zone/import", {
            "domain": "import-test.example",
            "provider_id": "cf_audit_test",
            "zone_text": "@ 300 IN A 192.0.2.20\nwww 300 IN A 192.0.2.21\n",
        })
        self.assertEqual(st_i, 200, res_i)

        # 4. Save & delete ACME cert
        st_c, res_c = self.call("POST", "/api/v87/dns/acme/save", {
            "provider_id": "cf_audit_test",
            "email": "ops@audit-test.example",
            "domains": ["audit-test.example", "*.audit-test.example"],
            "accept_tos": True,
        })
        self.assertEqual(st_c, 200, res_c)
        cid = res_c["cert"]["id"]

        self.assertEqual(self.call("POST", "/api/v87/dns/acme/delete", {"id": cid})[0], 200)
        self.assertEqual(self.call("POST", "/api/v87/dns/zone/delete", {"domain": "audit-test.example"})[0], 200)
        self.assertEqual(self.call("POST", "/api/v87/dns/zone/delete", {"domain": "import-test.example"})[0], 200)
        self.assertEqual(self.call("POST", "/api/v87/dns/provider/delete", {"id": "cf_audit_test"})[0], 200)

        entries = self._audit_entries()
        actions = [e.get("action") for e in entries]
        for expected in (
            "dns_provider_save",
            "dns_zone_save",
            "dns_zone_import",
            "acme_cert_save",
            "acme_cert_delete",
            "dns_zone_delete",
            "dns_provider_delete",
        ):
            self.assertIn(expected, actions)

        self.assertIs(entries[actions.index("dns_provider_save")]["details"]["credentials_updated"], True)

        # Credentials must NEVER appear in the audit log
        raw_log = (self.d / "compliance_audit_chain.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret_tok, raw_log)

    def test_says_whether_the_credentials_were_changed(self) -> None:
        def save(name: str, token: str) -> bool:
            st, res = self.call("POST", "/api/v87/dns/provider/save", {"id": "cf_change", "name": name, "type": "CLOUDFLAREAPI",
                                                                       "creds": {"apitoken": token} if token else {}})
            self.assertEqual(st, 200, res)
            return [e for e in self._audit_entries() if e.get("action") == "dns_provider_save"][-1]["details"]["credentials_updated"]
        self.assertTrue(save("First", "made-up-token-1"))
        self.assertFalse(save("Renamed", ""))
        self.assertFalse(save("Renamed", "********"))
        self.assertTrue(save("Renamed", "made-up-token-2"))


if __name__ == "__main__":
    unittest.main()
