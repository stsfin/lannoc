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


if __name__ == "__main__":
    unittest.main()
