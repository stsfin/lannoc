"""Tests that outside lookup switches block all outbound requests when disabled."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map", "security", "iot", "integrations"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_external_lookups as ext  # noqa: E402
import lannoc_net_intel as ni  # noqa: E402
import lannoc_public_ip as pubip  # noqa: E402
import lannoc_spot_price as sp  # noqa: E402


class TestExternalLookupSwitches(unittest.TestCase):
    def test_save_and_read_switches(self):
        saved: dict = {}
        self.assertTrue(ext.lookup_allowed(saved, "publicIp"))
        ext.save_external_lookups(saved, {"publicIp": False, "spotPrice": False, "dnsbl": True})
        self.assertFalse(ext.lookup_allowed(saved, "publicIp"))
        self.assertFalse(ext.lookup_allowed(saved, "spotPrice"))
        self.assertTrue(ext.lookup_allowed(saved, "dnsbl"))

    def test_zero_outbound_requests_when_switches_are_off(self):
        saved = {"externalLookups": {"publicIp": False, "spotPrice": False, "dnsbl": False}}
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            with mock.patch.object(pubip, "_http_req", side_effect=AssertionError("publicIp should not be called")):
                r_ip = pubip.check_public_ip(dd, settings=saved)
                self.assertTrue(r_ip.get("disabled"))
                self.assertFalse(r_ip.get("ok"))

            with mock.patch.object(ni, "_http_get_text", side_effect=AssertionError("net-intel should not be called")):
                r_ni = ni.check_public_net_intel(settings=saved)
                self.assertTrue(r_ni.get("disabled"))
                self.assertEqual(r_ni.get("ipv4"), "")

            with mock.patch.object(sp, "_fetch_spot_hinta_hours", side_effect=AssertionError("spot-hinta should not be called")):
                r_sp = sp.get_spot_price_summary(saved, {"nodes": []}, dd)
                self.assertEqual(r_sp.get("source"), "disabled")

            import cert_domain_tracker as cdt
            import lannoc_self_update as su
            from lannoc_common import KeyedError

            saved_all_off = {"externalLookups": {"updateCheck": False, "macLookup": False, "rdap": False}}
            with mock.patch("urllib.request.urlopen", side_effect=AssertionError("GitHub should not be called")):
                r_upd = su.check_latest_release("5.32.0", dd, saved_all_off, force=True)
                self.assertTrue(r_upd.get("disabled"))
                self.assertFalse(r_upd.get("updateAvailable"))

            with mock.patch("urllib.request.urlopen", side_effect=AssertionError("RDAP should not be called")):
                with self.assertRaises(KeyedError) as ctx:
                    cdt.check_domain_rdap("example.com", settings=saved_all_off)
                self.assertEqual(ctx.exception.key, "extLkDisabled")

            s_ml: dict = {}
            ext.save_external_lookups(s_ml, {"macLookup": False})
            self.assertFalse(s_ml["maclookup"]["enabled"])  # the setting that the lookup itself reads

    def test_the_blocklist_audit_obeys_the_switches(self):
        import lannoc_dnsbl_audit as audit
        from lannoc_common import KeyedError
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            audit.save_dnsbl_audit_config(dd, {"domains": ["mail.example.com"], "schedule_hours": 1})
            asked: list = []
            with mock.patch.object(audit, "lookup_dnsbl", side_effect=lambda ip, zone: asked.append(zone) or (False, "")), \
                    mock.patch.object(audit, "mail_servers", side_effect=lambda _d: asked.append("mx") or []), \
                    mock.patch.object(audit.socket, "gethostbyname", return_value="192.0.2.5"), \
                    mock.patch.object(ni, "_http_get_text", side_effect=lambda url, **_k: asked.append(url) or "{}"):
                off = {"externalLookups": {"publicIp": True, "dnsbl": False}}
                self.assertIsNone(audit.maybe_run_scheduled_dnsbl_audit(dd, settings_getter=lambda: off))
                with self.assertRaises(KeyedError) as ctx:
                    audit.run_dnsbl_and_domain_audit(dd, settings=off)
                self.assertEqual(ctx.exception.refusal()["error_key"], "cliErrOff")
                self.assertEqual(asked, [])
                # only the public address is off: the domains are still checked, and nobody is asked for the address
                res = audit.maybe_run_scheduled_dnsbl_audit(dd, settings_getter=lambda: {"externalLookups": {"publicIp": False}})
                self.assertEqual([row["target"] for row in res["results"]], ["mail.example.com"])
                self.assertFalse([a for a in asked if a.startswith("http")])

    def test_a_flow_does_not_take_the_fixed_rate_for_a_market_price(self):
        saved = {"v41PowerRateEur": 0.90, "externalLookups": {"spotPrice": False}}
        res = sp.get_spot_price_summary(saved, {"nodes": []}, pathlib.Path("."))
        self.assertEqual((res["source"], res["currentTotalCents"], res["isSpike"]), ("disabled", 90.0, False))

    def test_only_a_real_choice_is_saved(self):
        saved: dict = {}
        ext.save_external_lookups(saved, {"lookups": {"publicIp": False, "dnsbl": "false", "other": False}})
        self.assertEqual(saved["externalLookups"], {
            "publicIp": False, "spotPrice": True, "dnsbl": True,
            "updateCheck": True, "rdap": True, "cveFeed": True, "threatFeed": False,
        })

    def test_the_mac_switch_and_its_own_card_are_one_setting(self):
        from lannoc_mac_lookup import MacLookupClient
        saved: dict = {"maclookup": {"enabled": True, "apiKey": "synthetic"}}
        ext.save_external_lookups(saved, {"macLookup": False, "rdap": True})
        self.assertEqual(saved["maclookup"], {"enabled": False, "apiKey": "synthetic"})
        with tempfile.TemporaryDirectory() as td, mock.patch("urllib.request.urlopen", side_effect=AssertionError("asked")):
            client = MacLookupClient(pathlib.Path(td) / "c.json", lambda: saved["maclookup"], {})
            client.lookup("00:11:22:33:44:55", force_refresh=True)
            self.assertFalse(client._lookup_internal("00:11:22:33:44:55", force_refresh=True)[2]["api_called"])
        saved["maclookup"]["enabled"] = True  # switched on again on the MAC card
        self.assertTrue(ext.get_external_lookups(saved)["macLookup"])

    def test_domains_are_checked_and_a_switched_off_check_keeps_the_date(self):
        import datetime
        import cert_domain_tracker as cdt
        soon = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=5, hours=1)).isoformat()
        item = {"type": "domain", "target": "example.com", "expiresAt": soon, "warnDays": 30}
        with mock.patch.object(cdt, "check_domain_rdap", side_effect=lambda name, settings=None: {"ok": True, "expiresAt": soon, "daysLeft": 5}):
            self.assertEqual(cdt.check_tracked_items([item], {})["items"][0]["ok"], True)
        off = {"externalLookups": {"rdap": False}, "trackedDomainsCerts": [item]}
        told: list = []
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("asked")):
            self.assertEqual(cdt.check_due(off, lambda mut: mut(off), lambda *a: told.append(a[1])), 1)
            row = off["trackedDomainsCerts"][0]
            self.assertEqual((row["error_key"], row["daysLeft"], told), ("extLkDisabled", 5, ["example.com"]))
            self.assertEqual(cdt.check_due(off, lambda mut: mut(off), lambda *a: told.append(a[1])), 0)  # not every hour

    def test_cve_feed_switch_blocks_outbound_osv_request(self):
        import lannoc_cve_radar as cve
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("should not contact api.osv.dev")):
            res = cve.query_osv_advisories("openssl", "3.0.1", settings={"externalLookups": {"cveFeed": False}})
        self.assertFalse(res["ok"])
        self.assertTrue(res["disabled"])
        self.assertEqual(res["error_key"], "extLkDisabled")

    def test_the_windows_update_says_that_the_check_is_off(self):
        import lannoc_self_update as su
        from lannoc_common import KeyedError
        with mock.patch.object(su, "detect_runtime_mode", return_value="windows_exe"), mock.patch("urllib.request.urlopen", side_effect=AssertionError("asked")):
            with self.assertRaises(KeyedError) as ctx:
                su._run_self_update({"externalLookups": {"updateCheck": False}}, pathlib.Path("."), "5.32.0", lambda: self.fail("backup"))
            self.assertEqual(ctx.exception.key, "extLkDisabled")


if __name__ == "__main__":
    unittest.main()
