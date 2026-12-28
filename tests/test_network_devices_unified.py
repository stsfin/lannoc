"""Tests for unified Network devices (Nokia SR OS timetra, Aruba Central refresh token, autoSyncOnScan) and retired legacy card removal."""
from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import unittest

import z9_network_devices as nd

ROOT = pathlib.Path(__file__).resolve().parent.parent


class UnifiedNetworkDevicesTests(unittest.TestCase):
    def test_nokia_timetra_and_aruba_central_refresh_token_roundtrip(self) -> None:
        settings: dict = {}
        # Nokia SR OS with timetra + autoSyncOnScan
        nk = nd._clean({"type": "nokia", "host": "192.0.2.50", "mode": "sros", "snmpCommunity": "pub", "timetra": False, "autoSyncOnScan": False}, None)
        nd._put_home(settings, "nokia", nk)
        row_nk = nd._home_row(settings, "nokia")
        self.assertIsNotNone(row_nk)
        self.assertFalse(row_nk["timetra"])
        self.assertFalse(row_nk["autoSyncOnScan"])

        # Aruba Central with clientSecret + refreshToken preserved across blank update
        ac = nd._clean({
            "type": "aruba_central",
            "host": "apigw-prod2.central.arubanetworking.com",
            "user": "cid-1",
            "password": "tok-1",
            "clientSecret": "sec-1",
            "refreshToken": "rtok-1",
            "autoSyncOnScan": True,
        }, None)
        nd._put_home(settings, "aruba_central", ac)
        row_ac = nd._home_row(settings, "aruba_central")
        self.assertEqual((row_ac["clientSecret"], row_ac["refreshToken"], row_ac["autoSyncOnScan"]), ("sec-1", "rtok-1", True))
        ac2 = nd._clean({"type": "aruba_central", "host": "apigw-prod2.central.arubanetworking.com", "user": "cid-1"}, row_ac)
        self.assertEqual((ac2["clientSecret"], ac2["refreshToken"]), ("sec-1", "rtok-1"))

    def test_scan_homes_include_nebula_and_aruba_central(self) -> None:
        self.assertIn("nebula", nd._SCAN_HOMES)
        self.assertIn("aruba_central", nd._SCAN_HOMES)

    def test_retired_legacy_cards_removed_from_html(self) -> None:
        html = (ROOT / "network-map.html").read_text(encoding="utf-8")
        for cid in ("settings-asus-card", "settings-nebula-card", "settings-aruba-central-card"):
            self.assertNotIn(f'id="{cid}"', html)


if __name__ == "__main__":
    unittest.main()
