"""DNS Zones (DNSControl) + ACME: safe pushes, zone-file import, credential handling, audit,
auto-renew and translatable errors. Synthetic data only; dnscontrol and lego are mocked."""
import _paths  # noqa: F401
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import z9_dns_certificates as certs
import z9_dns_control as dc

ROOT = Path(__file__).resolve().parent.parent


def _en_ui() -> dict:
    raw = (ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8")
    return {k: json.loads(f'"{v}"') for k, v in re.findall(r'^\s*"?(\w+)"?:\s*"((?:[^"\\]|\\.)*)",?\s*$', raw, re.M)}


class DnsControlSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_dns_safe_")
        self.d = Path(self._tmp.name)
        dc._BIN_CACHE.update(at=0.0, key="", val={})
        dc.save_provider(self.d, {"id": "cf", "type": "CLOUDFLAREAPI", "creds": {"apitoken": "cf_fake_token_123456"}})

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ── zone file import ────────────────────────────────────────────────────
    def test_bind_import_relativizes_fqdn_owners_and_skips_out_of_zone(self) -> None:
        zone = """$ORIGIN example.com.
$TTL 600
example.com.        300 IN A     192.0.2.10
www.example.com.    300 IN CNAME example.com.
mail                IN  300 A    192.0.2.20   ; class before TTL
                        IN  AAAA 2001:db8::20
_sip._tcp.example.com. 300 IN SRV 10 5 5060 sip.example.com.
example.com.        300 IN CAA 0 issue "letsencrypt.org"
example.com.        300 IN TXT "v=spf1 " "-all"
example.com.        300 IN MX  10 mail.example.com.
other.example.net.  300 IN A   198.51.100.1
"""
        res = dc.import_zone(self.d, "cf", "example.com", zone_text=zone)
        self.assertTrue(res["ok"], res)
        recs = {(r["type"], r["name"]): r for r in res["zone"]["records"]}
        self.assertEqual(recs[("A", "@")]["value"], "192.0.2.10")
        self.assertIn(("CNAME", "www"), recs)
        self.assertEqual(recs[("A", "mail")]["ttl"], 300)
        self.assertEqual(recs[("AAAA", "mail")]["ttl"], 600)  # continuation line uses $TTL and the last owner
        self.assertEqual((recs[("SRV", "_sip._tcp")]["weight"], recs[("SRV", "_sip._tcp")]["port"]), (5, 5060))
        self.assertEqual(recs[("CAA", "@")]["value"], "letsencrypt.org")
        self.assertEqual(recs[("TXT", "@")]["value"], "v=spf1 -all")
        self.assertEqual(recs[("MX", "@")]["priority"], 10)
        self.assertFalse(any("example.net" in r["name"] for r in res["zone"]["records"]))
        self.assertFalse(any(r["name"].endswith("example.com") for r in res["zone"]["records"]))

    def test_generated_config_parses_back_to_the_same_records(self) -> None:
        records = [
            {"type": "A", "name": "@", "value": "192.0.2.10", "ttl": 300},
            {"type": "CNAME", "name": "www", "value": "example.com.", "ttl": 600},
            {"type": "MX", "name": "@", "priority": 20, "value": "mx.example.com.", "ttl": 300},
            {"type": "SRV", "name": "_sip._tcp", "priority": 10, "weight": 5, "port": 5060, "value": "sip.example.com.", "ttl": 300},
            {"type": "CAA", "name": "@", "tag": "issuewild", "value": "letsencrypt.org", "ttl": 300},
            {"type": "TXT", "name": "_dmarc", "value": 'v=DMARC1; p=reject; rua="mailto:a@example.com"', "ttl": 300},
        ]
        saved = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "records": records})
        self.assertTrue(saved["ok"], saved)
        back = dc.parse_zone_records_text(saved["dnsconfig_js"], "example.com")
        key = lambda r: (r["type"], r["name"], r["value"], r.get("priority"), r.get("port"), r.get("tag"), r["ttl"])
        self.assertEqual(sorted(map(key, back)), sorted(map(key, saved["zone"]["records"])))

    # ── push safety ─────────────────────────────────────────────────────────
    def test_push_keeps_unlisted_records_unless_full_sync(self) -> None:
        dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "records": [{"type": "A", "name": "@", "value": "192.0.2.1"}]})
        js = dc.get_dns_control_state(self.d)["dnsconfig_js"]
        self.assertIn("NO_PURGE", js)
        res = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "purge": True, "records": [{"type": "A", "name": "@", "value": "192.0.2.1"}]})
        self.assertTrue(res["zone"]["purge"])
        self.assertNotIn("NO_PURGE", res["dnsconfig_js"])
        # Saving without the flag keeps the zone's choice
        res = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "records": []})
        self.assertTrue(res["zone"]["purge"])

    def test_push_is_audited_in_the_hash_chain(self) -> None:
        dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "records": [{"type": "A", "name": "@", "value": "192.0.2.1"}]})
        fake = subprocess.CompletedProcess(args=["dnscontrol"], returncode=1, stdout="", stderr="auth failed cf_fake_token_123456")
        with mock.patch.object(dc, "_find_binary", return_value="/usr/bin/dnscontrol"), mock.patch.object(dc.subprocess, "run", return_value=fake):
            res = dc.push_changes(self.d, domain="example.com", actor="alice")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "dnsCtlErrToolFailed")
        self.assertNotIn("cf_fake_token_123456", json.dumps(res))
        chain = [json.loads(x) for x in (self.d / "compliance_audit_chain.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()] \
            if (self.d / "compliance_audit_chain.jsonl").exists() else []
        if not chain:  # path is owned by z9_compliance_log; find it rather than assume
            import z9_compliance_log
            p = z9_compliance_log._audit_chain_path(self.d)
            chain = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        last = chain[-1]
        self.assertEqual((last["action"], last["actor"], last["target"], last["outcome"]), ("dns_control_push", "alice", "example.com", "failed"))

    def test_preview_of_unknown_zone_is_refused(self) -> None:
        res = dc.preview_changes(self.d, domain="nope.example.com")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "dnsCtlErrZoneNotFound")

    # ── credentials ─────────────────────────────────────────────────────────
    def test_resaving_redacted_values_keeps_real_credentials(self) -> None:
        dc.save_provider(self.d, {"id": "aws", "type": "ROUTE53", "creds": {"KeyId": "AKIAFAKE00000001", "SecretKey": "fake_secret_abcdef"}})
        shown = [p for p in dc.get_dns_control_state(self.d)["providers"] if p["id"] == "aws"][0]["creds"]
        self.assertEqual(shown["KeyId"], "AKIAFAKE00000001")  # not a secret: shown so it can be edited
        self.assertEqual(shown["SecretKey"], "********")
        self.assertTrue(dc.save_provider(self.d, {"id": "aws", "type": "ROUTE53", "creds": shown})["ok"])
        creds = json.loads(dc.generate_dnscontrol_files(self.d)["creds_path"] and (self.d / "dnscontrol" / "creds.json").read_text())
        self.assertEqual(creds["aws"]["KeyId"], "AKIAFAKE00000001")
        self.assertEqual(creds["aws"]["SecretKey"], "fake_secret_abcdef")

    def test_credentials_cannot_override_provider_type(self) -> None:
        dc.save_provider(self.d, {"id": "h", "type": "HETZNER", "creds": {"api_key": "hz_fake_123456", "TYPE": "BIND", "extra": "x"}})
        dc.save_provider(self.d, {"id": "c", "type": "CUSTOM", "creds": {"custom_type": "gandi_v5", "creds_json": json.dumps({"TYPE": "BIND", "token": "gd_fake_998877"})}})
        dc.generate_dnscontrol_files(self.d)
        creds = json.loads((self.d / "dnscontrol" / "creds.json").read_text())
        self.assertEqual(creds["h"], {"api_key": "hz_fake_123456", "TYPE": "HETZNER"})
        self.assertEqual(creds["c"]["TYPE"], "GANDI_V5")
        self.assertEqual(creds["c"]["token"], "gd_fake_998877")
        self.assertEqual(dc._scrub_secrets("token gd_fake_998877 leaked", dc._load_state(self.d)), "token ******** leaked")

    def test_state_read_writes_no_credential_files(self) -> None:
        creds_path = self.d / "dnscontrol" / "creds.json"
        if creds_path.exists():
            creds_path.unlink()
        st = dc.get_dns_control_state(self.d)
        self.assertTrue(st["ok"])
        self.assertFalse(creds_path.exists())

    @unittest.skipIf(os.name == "nt", "POSIX file modes")
    def test_secret_files_are_private(self) -> None:
        gen = dc.generate_dnscontrol_files(self.d)
        self.assertEqual(os.stat(gen["creds_path"]).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.d / "z9_dns_control.json").st_mode & 0o777, 0o600)

    # ── ACME ────────────────────────────────────────────────────────────────
    def test_acme_requires_terms_acceptance(self) -> None:
        res = certs.save_acme_cert(self.d, {"id": "c1", "domains": "z9.example.com", "email": "noc@example.com", "provider_id": "cf"})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "dnsCertErrAcmeTos")
        self.assertTrue(certs.save_acme_cert(self.d, {"id": "c1", "domains": "z9.example.com", "email": "noc@example.com", "provider_id": "cf", "accept_tos": True})["ok"])
        # A later edit keeps the recorded acceptance
        res = certs.save_acme_cert(self.d, {"id": "c1", "domains": "z9.example.com", "email": "ops@example.com", "provider_id": "cf"})
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["cert"]["tos_accepted_at"])

    def test_successful_issue_registers_tls_radar_and_audits(self) -> None:
        certs.save_acme_cert(self.d, {"id": "c1", "domains": ["z9.example.com", "*.lab.example.com"], "email": "noc@example.com", "provider_id": "cf", "accept_tos": True})
        ok = subprocess.CompletedProcess(args=["lego"], returncode=0, stdout="ok", stderr="")
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), mock.patch.object(dc.subprocess, "run", return_value=ok):
            self.assertTrue(certs.run_acme_renew(self.d, "c1", actor="bob")["ok"])
        import z9_tls_radar as tr
        hosts = [t["host"] for t in tr.list_targets_and_results(self.d).get("targets", [])]
        self.assertIn("z9.example.com", hosts)
        self.assertNotIn("*.lab.example.com", hosts)
        import z9_compliance_log
        last = json.loads(z9_compliance_log._audit_chain_path(self.d).read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((last["action"], last["actor"], last["outcome"]), ("acme_dns01_run", "bob", "ok"))

    def test_auto_renew_runs_due_certificates_with_days_flag(self) -> None:
        for cid, auto in (("due", True), ("manual", False), ("fresh", True), ("never", True)):
            certs.save_acme_cert(self.d, {"id": cid, "domains": f"{cid}.example.com", "email": "noc@example.com", "provider_id": "cf",
                                       "accept_tos": True, "auto_renew": auto, "renew_before_days": 30})
        st = dc._load_state(self.d)
        old = (datetime.now(timezone.utc) - timedelta(days=70)).isoformat().replace("+00:00", "Z")
        new = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat().replace("+00:00", "Z")
        st["acme_certs"]["due"]["last_renewed_at"] = old
        st["acme_certs"]["manual"]["last_renewed_at"] = old
        st["acme_certs"]["fresh"]["last_renewed_at"] = new
        dc._save_state(self.d, st)
        self.assertEqual(certs.list_due_acme_renewals(self.d), ["due"])

        crt = self.d / "acme" / "certificates"
        crt.mkdir(parents=True, exist_ok=True)
        (crt / "due.example.com.crt").write_text("x")
        ok = subprocess.CompletedProcess(args=["lego"], returncode=0, stdout="renewed", stderr="")
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), mock.patch.object(dc.subprocess, "run", return_value=ok) as m:
            results = certs.run_due_renewals(self.d)
        self.assertEqual([r["cert_id"] for r in results], ["due"])
        argv = [c.args[0] for c in m.call_args_list if c.args[0][0] == "/usr/bin/lego"][-1]  # not the ping of another test's thread
        self.assertEqual(argv[argv.index("renew"):], ["renew", "--days", "30", "--no-random-sleep"])
        self.assertEqual(certs.list_due_acme_renewals(self.d), [])

    def test_auto_renew_loop_honours_module_switch_and_stops(self) -> None:
        stop = threading.Event()
        calls = []
        with mock.patch.object(certs, "run_due_renewals", side_effect=lambda d, notify_fn=None: calls.append(d) or []):
            th = certs.start_auto_renew_loop(self.d, stop, enabled=lambda: len(calls) < 1, interval=0.05, first_delay=0.01)
            time.sleep(0.4)
            stop.set()
            th.join(2)
        self.assertFalse(th.is_alive())
        self.assertEqual(len(calls), 1)  # ran once, then the module "turned off"

    # ── what the tools expect ───────────────────────────────────────────────
    def test_import_keeps_proxy_ttl_and_special_letters(self) -> None:
        js = """D("example.com", REG_NONE, DnsProvider(DSP_CF),
  DefaultTTL(1),
  //NAMESERVER("a.ns.example.net."),
  A("@", "192.0.2.10", CF_PROXY_ON),
  A("direct", "192.0.2.11", TTL(600)),
  TXT("note", "a \\u0026 b (c), TTL(5)"),
  MX("@", 10, "mail.example.com.", TTL(900))
);
"""
        recs = {(r["type"], r["name"]): r for r in dc.import_zone(self.d, "cf", "example.com", zone_text=js)["zone"]["records"]}
        self.assertEqual((recs[("A", "@")]["proxied"], recs[("A", "@")]["ttl"]), (True, 1))
        self.assertEqual((recs[("A", "direct")].get("proxied"), recs[("A", "direct")]["ttl"]), (None, 600))
        self.assertEqual((recs[("TXT", "note")]["value"], recs[("TXT", "note")]["ttl"]), ("a & b (c), TTL(5)", 1))
        self.assertEqual((recs[("MX", "@")]["ttl"], len(recs)), (900, 4))
        self.assertIn('A("@", "192.0.2.10", TTL(1), CF_PROXY_ON)', dc.get_dns_control_state(self.d)["dnsconfig_js"])

    def test_zone_file_with_brackets_units_and_origin(self) -> None:
        zone = """$TTL 1h
@ IN SOA ns1.example.com. admin.example.com. (
        2026122501 ; serial
        7200 3600 1209600 3600 )
@ IN NS ns1.example.com.
www 1d12h IN A 192.0.2.1
key._domainkey IN TXT ( "v=DKIM1; k=rsa; "   ; first half
        "p=MIIB\\"x" )
$ORIGIN lab.example.com.
db IN CNAME host
"""
        got = {(r["type"], r["name"]): (r["value"], r["ttl"]) for r in dc.parse_zone_records_text(zone, "example.com")}
        self.assertEqual(got, {("A", "www"): ("192.0.2.1", 129600), ("TXT", "key._domainkey"): ('v=DKIM1; k=rsa; p=MIIB"x', 3600),
                               ("CNAME", "db.lab"): ("host.lab.example.com.", 3600)})

    def test_each_provider_gets_the_names_its_tool_knows(self) -> None:
        pem = "-----BEGIN PRIVATE KEY-----\n" + "A" * 64 + "\nBBBB\n-----END PRIVATE KEY-----\n"
        file = json.dumps({"type": "service_account", "project_id": "p1", "private_key": pem, "client_email": "z9@p1.example"})
        for pid, ptype, creds in (
                ("pdns", "POWERDNS", {"apiUrl": "https://pdns.example.com", "apiKey": "pd_fake_123"}),
                ("bind", "BIND", {"server": "ns1.example.com:53", "tsig_name": "z9.", "tsig_secret": "c2VjcmV0MTIz"}),
                ("g_file", "GCLOUD", {"project_id": "p1", "client_email": "z9@p1.example", "private_key": file}),
                ("g-pem", "GCLOUD", {"project_id": "p1", "client_email": "z9@p1.example", "private_key": pem.replace("\n", "")}),
                ("g_pem", "HETZNER_V2", {"api_token": "hz_fake_123"}),
                ("own", "CUSTOM", {"custom_type": "GANDI_V5", "lego_code": "gandiv5", "creds_json": json.dumps(
                    {"token": "gd_fake_1", "GANDIV5_PERSONAL_ACCESS_TOKEN": "gd_fake_1", "LD_PRELOAD": "x", "EXEC_PATH": "x", "PATH": "x"})})):
            self.assertTrue(dc.save_provider(self.d, {"id": pid, "type": ptype, "creds": creds})["ok"], pid)
        js, creds, _n = dc._build_dnscontrol(dc._load_state(self.d))
        self.assertEqual(creds["pdns"]["serverName"], "localhost")
        self.assertEqual(creds["bind"], {"TYPE": "AXFRDDNS", "master": "ns1.example.com:53", "transfer-key": "hmac-sha256:z9:c2VjcmV0MTIz",
                                         "update-key": "hmac-sha256:z9:c2VjcmV0MTIz"})
        self.assertEqual((creds["g_file"]["private_key"], creds["g-pem"]["private_key"]), (pem, pem))
        self.assertEqual(creds["g_pem"], {"TYPE": "HETZNER_V2", "api_token": "hz_fake_123"})
        names = re.findall(r"var (DSP_\w+)", js)
        self.assertEqual(len(names), len(set(names)))
        prov = dc._load_state(self.d)["providers"]
        env = {pid: certs._build_lego_env(prov[pid])[1] for pid in prov}
        self.assertEqual(env["bind"]["RFC2136_TSIG_ALGORITHM"], "hmac-sha256.")
        for pid in ("g_file", "g-pem"):
            self.assertEqual(json.loads(env[pid]["GCE_SERVICE_ACCOUNT"])["private_key"], pem, pid)
        self.assertEqual(env["own"], {"GANDIV5_PERSONAL_ACCESS_TOKEN": "gd_fake_1"})
        self.assertNotIn(pem, dc._scrub_secrets("x" + pem, dc._load_state(self.d)))

    def test_name_servers_of_the_zone_itself(self) -> None:
        res = dc.save_zone(self.d, {"domain": "example.com", "provider_id": "cf", "records": [{"type": "NS", "name": "@", "value": "ns1.example.net."},
                                                                                              {"type": "NS", "name": "lab", "value": "ns1.example.net."}]})
        self.assertIn('NAMESERVER("ns1.example.net.")', res["dnsconfig_js"])
        self.assertIn('NS("lab", "ns1.example.net.")', res["dnsconfig_js"])

    def _cert(self, **over) -> str:
        return certs.save_acme_cert(self.d, {"domains": "z9.example.com, *.lab.example.com", "email": "noc@example.com", "provider_id": "cf",
                                          "accept_tos": True, **over})["cert"]["id"]

    def test_a_test_certificate_is_replaced_by_a_real_one(self) -> None:
        cid = self._cert(staging=True)
        calls: list = []

        def lego(argv, **kw):
            if argv[0] == "/usr/bin/lego":  # a thread of another test may still ping something
                calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, stdout="   run\n   renew\n" if "--help" in argv else "ok", stderr="")

        now = time.time()
        have = {"domains": ["*.lab.example.com", "z9.example.com"], "from": now - 86400, "to": now + 89 * 86400, "staging": True}
        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), mock.patch.object(dc.subprocess, "run", side_effect=lego), \
                mock.patch.object(certs, "_issued", return_value=have):
            certs.run_acme_renew(self.d, cid)
            self.assertEqual(calls[-1][-4:], ["renew", "--days", "30", "--no-random-sleep"])
            st = dc._load_state(self.d)
            self.assertEqual(st["acme_certs"][cid]["last_renewed_at"], "", "lego did nothing, so nothing was renewed")
            self.assertEqual(self._cert(staging=False), cid, "the same certificate, not a second one")
            self.assertEqual(dc._load_state(self.d)["acme_certs"][cid]["last_status"], "pending")
            certs.run_acme_renew(self.d, cid)
            self.assertEqual(calls[-1][-1], "run")
            self.assertNotIn("--server", calls[-1])

    def test_new_lego(self) -> None:
        cid = self._cert()
        calls: list = []

        def lego(argv, **kw):
            if argv[0] == "/usr/bin/lego":  # a thread of another test may still ping something
                calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, stdout="Commands:\n  run\n  migrate\n  certificates\n" if "--help" in argv else "ok", stderr="")

        with mock.patch.object(certs, "_find_binary", return_value="/usr/bin/lego"), mock.patch.object(dc.subprocess, "run", side_effect=lego):
            self.assertTrue(certs.run_acme_renew(self.d, cid)["ok"])
        self.assertEqual(calls[-1][1], "run")
        self.assertNotIn("renew", calls[-1])
        self.assertEqual(calls[-1][-4:], ["--renew-days", "30", "--force-cert-domains", "--no-random-sleep"])

    def test_due_comes_from_the_certificate_itself(self) -> None:
        cid = self._cert()
        st = dc._load_state(self.d)
        st["acme_certs"][cid]["last_renewed_at"] = dc._now_iso()  # pressed yesterday, but lego did not renew then
        dc._save_state(self.d, st)
        now, names = time.time(), ["*.lab.example.com", "z9.example.com"]
        for left, life, staging, due in ((20, 90, False, True), (40, 90, False, False), (20, 90, True, False), (14, 45, False, True), (3, 6, False, True), (5, 6, False, False)):
            have = {"domains": names, "from": now - (life - left) * 86400, "to": now + left * 86400, "staging": staging}
            with mock.patch.object(certs, "_issued", return_value=have):
                self.assertEqual(certs.list_due_acme_renewals(self.d), [cid] if due else [], (left, life, staging))

    def test_reads_the_saved_certificate(self) -> None:
        from z9_p256_certs import generate_self_signed_p256_cert
        folder = self.d / "acme" / "certificates"
        folder.mkdir(parents=True)
        self.assertIsNone(certs._issued(self.d, ["*.example.com"]))
        cert_pem = next(p for p in generate_self_signed_p256_cert(["*.example.com"]) if "BEGIN CERTIFICATE" in str(p))
        (folder / "_.example.com.crt").write_text(cert_pem)
        have = certs._issued(self.d, ["*.example.com"])
        self.assertEqual((have["domains"], have["staging"]), (["*.example.com"], False))
        self.assertGreater(have["to"], have["from"])
        (folder / "_.example.com.crt").write_text("x")
        self.assertEqual(certs._issued(self.d, ["*.example.com"]), {})

    # ── translations ────────────────────────────────────────────────────────
    def test_every_error_key_exists_in_english_with_matching_params(self) -> None:
        en = _en_ui()
        src = "".join((ROOT / "modules" / "security" / f"z9_dns_{n}.py").read_text(encoding="utf-8") for n in ("control", "certificates"))
        found = re.findall(r'_err\("([a-z]\w+)",\s*"((?:[^"\\]|\\.)*)"', src)
        self.assertGreater(len(found), 15)
        for key, english in found:
            self.assertIn(key, en, key)
            self.assertEqual(sorted(re.findall(r"\{\w+\}", english)), sorted(re.findall(r"\{\w+\}", en[key])), key)
        for f in (fld for spec in dc.DNS_PROVIDERS.values() for fld in spec["fields"]):
            self.assertIn(f["label_key"], en)
            self.assertEqual(en[f["label_key"]], f["label"])
        js = (ROOT / "modules" / "security" / "z9-dns-control.js").read_text(encoding="utf-8")
        for key, fb in re.findall(r'(?<![\w.])tf?\("([a-z]\w+)",\s*"((?:[^"\\]|\\.)*)"', js):
            self.assertIn(key, en, key)
            self.assertEqual(en[key], json.loads(f'"{fb}"').replace("{RENEW}", en.get("dnsCtlAcmeRenew", "")), key)


class DnsControlHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_dns_http_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        cls.sm = serve_map
        serve_map.DATA_DIR = Path(cls._tmp.name)
        # SETTINGS_PATH is fixed when serve_map is first imported; point it here so this test's
        # Admin PIN does not leak into later server tests, and restore it afterwards.
        cls._old_settings = serve_map.SETTINGS_PATH
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(cls.base + "/api/auth/setup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"setupToken": setup_tok, "username": "admin", "password": "dns-test-pin-1", "pin": "dns-test-pin-1"}).encode())
        with urllib.request.urlopen(req, timeout=10) as r:
            cls.token = json.loads(r.read())["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.SETTINGS_PATH = cls._old_settings
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(self.base + path, method="POST", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Z9-Token": self.token})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_push_needs_explicit_confirmation_and_errors_are_translatable(self) -> None:
        st, res = self._post("/api/v87/dns/provider/save", {"id": "cf", "type": "CLOUDFLAREAPI", "creds": {"apitoken": "cf_http_fake_123456"}})
        self.assertEqual(st, 200, res)
        st, res = self._post("/api/v87/dns/zone/save", {"domain": "example.com", "provider_id": "cf", "records": [{"type": "A", "name": "@", "value": "192.0.2.5"}]})
        self.assertEqual(st, 200, res)
        st, res = self._post("/api/v87/dns/push", {"domain": "example.com"})
        self.assertEqual(st, 400)
        self.assertTrue(res.get("confirm_required"))
        self.assertEqual(res["error_key"], "dnsCtlErrPushConfirm")
        st, res = self._post("/api/v87/dns/provider/save", {"id": "aws", "type": "ROUTE53", "creds": {}})
        self.assertEqual(st, 400)
        self.assertEqual(res["error_key"], "dnsCtlErrFieldReq")
        self.assertEqual(res["error_params"]["field_key"], "dnsCtlFAccessKeyId")
        req = urllib.request.Request(self.base + "/api/v87/dns/state", headers={"X-Z9-Token": self.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read().decode()
        self.assertNotIn("cf_http_fake_123456", body)
        self.assertIn("NO_PURGE", json.loads(body)["dnsconfig_js"])

    def test_switching_the_module_off_closes_the_api_and_on_opens_it_again(self) -> None:
        def state() -> tuple[int, dict]:
            req = urllib.request.Request(self.base + "/api/v87/dns/state", headers={"X-Z9-Token": self.token})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read() or b"{}")

        try:
            st, res = self._post("/api/v56/modules/save", {"profile": "home_lite"})  # DNS Zones is off in Home Lite
            self.assertEqual(st, 200, res)
            self.assertFalse(res["modules"]["dns_zones"])
            st, res = state()
            self.assertEqual(st, 403)
            self.assertEqual(res["error_key"], "moduleDisabled")
            st, res = self._post("/api/v87/dns/zone/save", {"domain": "off.example.com", "provider_id": "none", "records": []})
            self.assertEqual(st, 403)
            self.assertEqual(res["error_key"], "moduleDisabled")
        finally:
            st, res = self._post("/api/v56/modules/save", {"profile": "enterprise_msp"})
            self.assertEqual(st, 200, res)
        st, res = state()
        self.assertEqual(st, 200, res)
        self.assertNotIn("off.example.com", json.dumps(res))  # the refused save really wrote nothing


if __name__ == "__main__":
    unittest.main()
