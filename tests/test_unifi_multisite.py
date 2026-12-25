"""Tests for multi-site UniFi console support (API key, local admin, sites() listing, and network-devices storage)."""
from __future__ import annotations

import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "integrations", "map", "automation", "security", "iot", "rmm"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_network_devices as nd  # noqa: E402
import lannoc_unifi as unifi  # noqa: E402


class TestUnifiMultiSite(unittest.TestCase):
    def test_clean_site_defaults_and_strips_unsafe_chars(self):
        self.assertEqual(unifi.clean_site(""), "default")
        self.assertEqual(unifi.clean_site(None), "default")
        self.assertEqual(unifi.clean_site("branch-2"), "branch-2")
        self.assertEqual(unifi.clean_site("../../etc/passwd"), "....etcpasswd")
        self.assertEqual(unifi.clean_site("///"), "default")

    def test_api_key_uses_configured_site_and_lists_sites(self):
        seen_urls: list[str] = []

        def _fake_ask_json(_brand, req, _timeout, **_kw):
            seen_urls.append(req.full_url)
            if req.full_url.endswith("/proxy/network/api/self/sites"):
                return {"data": [{"name": "default", "desc": "HQ"}, {"name": "branch-eu", "desc": "Helsinki"}]}
            return {"data": [{"mac": "aa:bb:cc:dd:ee:01", "ip": "192.168.50.10", "hostname": "ap-branch"}]}

        with mock.patch.object(unifi, "ask_device_json", side_effect=_fake_ask_json):
            c = unifi.UnifiConsole("192.168.50.1", 443, True, False, unifi.API_KEY_USER, "key123", site="branch-eu")
            sites = c.sites()
            rows = c.rows("sta")

        self.assertEqual(sites, [{"name": "default", "desc": "HQ"}, {"name": "branch-eu", "desc": "Helsinki"}])
        self.assertEqual(len(rows), 1)
        self.assertIn("https://192.168.50.1:443/proxy/network/api/self/sites", seen_urls)
        self.assertIn("https://192.168.50.1:443/proxy/network/api/s/branch-eu/stat/sta", seen_urls)

    def test_network_devices_persists_unifi_site_in_home_and_extra_rows(self):
        settings: dict = {}
        row1 = nd._clean({"type": "unifi", "host": "192.168.50.1", "port": 443, "user": "", "password": "k1", "site": "hq-site"}, None)
        rid1 = nd._place(settings, row1)
        self.assertEqual(rid1, "asus:main")
        self.assertEqual(settings["asus"]["site"], "hq-site")

        row2 = nd._clean({"type": "unifi", "host": "192.168.50.2", "port": 443, "user": "", "password": "k2", "site": "branch-2"}, None)
        rid2 = nd._place(settings, row2)
        self.assertTrue(rid2.startswith("x:"))

        all_devs = nd.devices(settings)
        sites_by_host = {d["host"]: d["site"] for d in all_devs}
        self.assertEqual(sites_by_host["192.168.50.1"], "hq-site")
        self.assertEqual(sites_by_host["192.168.50.2"], "branch-2")


if __name__ == "__main__":
    unittest.main()
