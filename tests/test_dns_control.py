"""Synthetic & HTTP API tests for 31.2 Domain & DNS Zone Management (DNSControl) + ACME DNS-01."""
import _paths  # noqa: F401
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_dns_certificates as certs
import z9_dns_control as dc
import z9_modules as mods


class DnsControlUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_dns_ctrl_")
        self.d = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_module_flag_defaults_per_profile(self) -> None:
        self.assertIn("dns_zones", mods.MODULE_KEYS)
        self.assertFalse(mods.PROFILES["home_lite"]["dns_zones"])
        self.assertTrue(mods.PROFILES["smb_it"]["dns_zones"])
        self.assertTrue(mods.PROFILES["enterprise_msp"]["dns_zones"])

    def test_provider_crud_redaction_and_keep_secret(self) -> None:
        res = dc.save_provider(self.d, {
            "id": "cf_main",
            "name": "Cloudflare Prod",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "cf_live_super_secret_token_12345", "accountid": "acct_999"},
        })
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["provider"]["creds"]["apitoken"], "********")
        self.assertTrue(res["provider"]["has_secret"])
        self.assertEqual(res["provider"]["creds"]["accountid"], "acct_999")

        # State API must never leak the raw secret
        st = dc.get_dns_control_state(self.d)
        self.assertNotIn("cf_live_super_secret_token_12345", json.dumps(st))

        # Partial update with __KEEP__ preserves existing secret
        res2 = dc.save_provider(self.d, {
            "id": "cf_main",
            "name": "Cloudflare Renamed",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "__KEEP__", "accountid": "acct_888"},
        })
        self.assertTrue(res2["ok"], res2)
        dc.generate_dnscontrol_files(self.d)  # written right before each dnscontrol run
        creds_disk = json.loads((self.d / "dnscontrol" / "creds.json").read_text(encoding="utf-8"))
        self.assertEqual(creds_disk["cf_main"]["apitoken"], "cf_live_super_secret_token_12345")
        self.assertEqual(creds_disk["cf_main"]["accountid"], "acct_888")

    def test_zone_crud_idempotency_and_dnsconfig_generation(self) -> None:
        dc.save_provider(self.d, {
            "id": "cf_main",
            "name": "Cloudflare",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "tok_secret_987654"},
        })
        records = [
            {"type": "A", "name": "@", "value": "192.0.2.10", "ttl": 300, "proxied": True},
            {"type": "A", "name": "@", "value": "192.0.2.10", "ttl": 300, "proxied": True},  # duplicate
            {"type": "AAAA", "name": "www", "value": "2001:db8::10", "ttl": 600},
            {"type": "MX", "name": "@", "priority": 10, "value": "mail.example.com.", "ttl": 300},
            {"type": "SRV", "name": "_sip._tcp", "priority": 10, "weight": 5, "port": 5060, "value": "sip.example.com.", "ttl": 300},
            {"type": "CAA", "name": "@", "tag": "issue", "value": "letsencrypt.org", "ttl": 300},
            {"type": "TXT", "name": "_dmarc", "value": "v=DMARC1; p=reject", "ttl": 300},
        ]
        res = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf_main", "records": records})
        self.assertTrue(res["ok"], res)
        # Duplicate A record was deduplicated
        self.assertEqual(len(res["zone"]["records"]), 6)

        cfg = res["dnsconfig_js"]
        self.assertIn('NewDnsProvider("cf_main")', cfg)
        self.assertIn('A("@", "192.0.2.10", CF_PROXY_ON)', cfg)
        self.assertIn('AAAA("www", "2001:db8::10", TTL(600))', cfg)
        self.assertIn('MX("@", 10, "mail.example.com.")', cfg)
        self.assertIn('SRV("_sip._tcp", 10, 5, 5060, "sip.example.com.")', cfg)
        self.assertIn('CAA("@", "issue", "letsencrypt.org")', cfg)

        # Provider cannot be deleted while referenced by zone
        del_p = dc.delete_provider(self.d, "cf_main")
        self.assertFalse(del_p["ok"])

        # Re-saving same zone is idempotent
        res2 = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf_main", "records": records})
        self.assertTrue(res2["ok"])
        self.assertEqual(len(dc.get_dns_control_state(self.d)["zones"]), 1)

    def test_import_zone_from_js_and_bind_text(self) -> None:
        dc.save_provider(self.d, {
            "id": "hetz",
            "name": "Hetzner",
            "type": "HETZNER",
            "creds": {"api_key": "hetz_secret_abc123"},
        })
        js_sample = '''
        D("example.org", REG_NONE, DnsProvider(DSP_HETZ),
          A("@", "198.51.100.5"),
          CNAME("vpn", "gw.example.org.", TTL(600)),
          MX("@", 20, "mx1.example.org.")
        );
        '''
        r1 = dc.import_zone(self.d, "hetz", "example.org", zone_text=js_sample)
        self.assertTrue(r1["ok"], r1)
        self.assertEqual(r1["imported_count"], 3)

        bind_sample = """
        $TTL 300
        @   300 IN A     203.0.113.7
        www 600 IN CNAME example.net.
        @   300 IN MX    10 mail.example.net.
        """
        r2 = dc.import_zone(self.d, "hetz", "example.net", zone_text=bind_sample)
        self.assertTrue(r2["ok"], r2)
        self.assertEqual(r2["imported_count"], 3)

    def test_preview_push_missing_binary_and_mocked_subprocess(self) -> None:
        dc.save_provider(self.d, {
            "id": "cf_main",
            "name": "Cloudflare",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "cf_secret_scrub_me_999"},
        })
        dc.save_zone(self.d, {
            "domain": "example.com",
            "provider_id": "cf_main",
            "records": [{"type": "A", "name": "@", "value": "192.0.2.20", "ttl": 300}],
        })

        # Missing binary fallback
        with mock.patch.object(dc, "_find_binary", return_value=""):
            prev = dc.preview_changes(self.d, domain="example.com")
            self.assertTrue(prev["ok"])
            self.assertTrue(prev["binary_missing"])
            self.assertIn("example.com", prev["dnsconfig_js"])

            push = dc.push_changes(self.d, domain="example.com")
            self.assertFalse(push["ok"])
            self.assertTrue(push["binary_missing"])

        # Mocked binary execution + secret scrubbing
        fake_proc = subprocess.CompletedProcess(
            args=["dnscontrol", "push"],
            returncode=0,
            stdout="1 correction (cf_main) token=cf_secret_scrub_me_999\nDone. 1 corrections.",
            stderr="",
        )
        with mock.patch.object(dc, "_find_binary", return_value="/usr/local/bin/dnscontrol"), \
             mock.patch.object(dc.subprocess, "run", return_value=fake_proc) as m_run:
            push_ok = dc.push_changes(self.d, domain="example.com", actor="admin")
            self.assertTrue(push_ok["ok"], push_ok)
            self.assertNotIn("cf_secret_scrub_me_999", push_ok["output"])
            self.assertIn("********", push_ok["output"])
            # subprocess.run is patched for the whole process: a background thread of another test may call it too
            called_args = next(c.args[0] for c in m_run.call_args_list if c.args[0][1:2] == ["push"])
            self.assertIn("--domains", called_args)
            self.assertIn("example.com", called_args)

    def test_acme_dns01_dry_run_and_mocked_lego_renew(self) -> None:
        dc.save_provider(self.d, {
            "id": "cf_main",
            "name": "Cloudflare",
            "type": "CLOUDFLAREAPI",
            "creds": {"apitoken": "cf_acme_secret_token_777"},
        })
        saved = certs.save_acme_cert(self.d, {
            "id": "z9_wild",
            "domains": ["z9.example.com", "*.internal.example.com"],
            "email": "noc@example.com",
            "provider_id": "cf_main",
            "staging": True,
            "auto_renew": True,
            "renew_before_days": 30,
            "accept_tos": True,
        })
        self.assertTrue(saved["ok"], saved)
        # Never issued: auto-renew leaves the first issuance to the admin
        self.assertNotIn("z9_wild", certs.list_due_acme_renewals(self.d))

        # Dry-run never leaks secret in command preview, lists env keys
        dry = certs.run_acme_renew(self.d, "z9_wild", dry_run=True)
        self.assertTrue(dry["ok"], dry)
        self.assertEqual(dry["lego_code"], "cloudflare")
        self.assertEqual(dry["env_keys"], ["CF_DNS_API_TOKEN"])
        self.assertNotIn("cf_acme_secret_token_777", dry["command_preview"])
        self.assertIn("acme-staging-v02", dry["command_preview"])

        # Mocked lego run passes credential ONLY via env
        fake_lego = subprocess.CompletedProcess(args=["lego"], returncode=0, stdout="Certificate obtained for z9.example.com", stderr="")
        with mock.patch.object(certs, "_find_binary", return_value="/usr/local/bin/lego"), \
             mock.patch.object(dc.subprocess, "run", return_value=fake_lego) as m_run:
            live = certs.run_acme_renew(self.d, "z9_wild", dry_run=False, actor="admin")
            self.assertTrue(live["ok"], live)
            lego = [c for c in m_run.call_args_list if c.args[0][0] == "/usr/local/bin/lego"][-1]  # not the ping of another test's thread
            env_passed = lego.kwargs["env"]
            self.assertEqual(env_passed["CF_DNS_API_TOKEN"], "cf_acme_secret_token_777")
            self.assertNotIn("cf_acme_secret_token_777", " ".join(lego.args[0]))

        # After successful renewal, cert is no longer due
        self.assertNotIn("z9_wild", certs.list_due_acme_renewals(self.d))

    def test_validation_rejects_malformed_inputs(self) -> None:
        self.assertFalse(dc.save_provider(self.d, {"id": "../bad", "type": "CLOUDFLAREAPI", "creds": {"apitoken": "x"}})["ok"])
        self.assertFalse(dc.save_provider(self.d, {"id": "p1", "type": "UNKNOWN_VENDOR", "creds": {}})["ok"])
        self.assertFalse(dc.save_provider(self.d, {"id": "p1", "type": "CLOUDFLAREAPI", "creds": {}})["ok"])

        dc.save_provider(self.d, {"id": "p1", "type": "CLOUDFLAREAPI", "creds": {"apitoken": "tok123456"}})
        self.assertFalse(dc.save_zone(self.d, {"domain": "not a domain", "provider_id": "p1", "records": []})["ok"])
        self.assertFalse(dc.save_zone(self.d, {"domain": "example.com", "provider_id": "p1", "records": [{"type": "BOGUS", "name": "@", "value": "1.2.3.4"}]})["ok"])
        self.assertFalse(dc.save_zone(self.d, {"domain": "example.com", "provider_id": "p1", "records": [{"type": "A", "name": "bad;eval()", "value": "192.0.2.1"}]})["ok"])
        self.assertFalse(certs.save_acme_cert(self.d, {"domains": ["not_valid"], "email": "noc@example.com", "provider_id": "p1"})["ok"])
        self.assertFalse(certs.save_acme_cert(self.d, {"domains": ["ok.example.com"], "email": "not-an-email", "provider_id": "p1"})["ok"])


if __name__ == "__main__":
    unittest.main()
