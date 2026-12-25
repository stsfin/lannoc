"""Tests for multi-site UniFi console support (API key, local admin, sites() listing, and network-devices storage)."""
from __future__ import annotations

import json
import pathlib
import sys
import unittest
import urllib.parse
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "integrations", "map", "automation", "security", "iot", "rmm"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_asus_sync as sync  # noqa: E402
import lannoc_guest_password as guest  # noqa: E402
import lannoc_network_devices as nd  # noqa: E402
import lannoc_unifi as unifi  # noqa: E402
from lannoc_common import KeyedError  # noqa: E402


class TestUnifiMultiSite(unittest.TestCase):
    def _console(self, site, sites=({"name": "default", "desc": "HQ"}, {"name": "a1b2c3d4", "desc": "Helsinki Office"})):
        self.asked = []

        def answer(_brand, req, _timeout, **_kw):
            self.asked.append(urllib.parse.urlsplit(req.full_url).path)
            return {"data": list(sites) if req.full_url.endswith("/self/sites") else []}

        with mock.patch.object(unifi, "ask_device_json", side_effect=answer):
            c = unifi.UnifiConsole("192.0.2.1", 443, True, False, unifi.API_KEY_USER, "key", site=site)
            c.rows("sta")
        return self.asked[-1]

    def test_a_site_is_found_by_either_name(self):
        for typed in ("a1b2c3d4", "Helsinki Office", " helsinki office "):
            self.assertEqual(self._console(typed), "/proxy/network/api/s/a1b2c3d4/stat/sta", typed)
        for typed in ("", None, "default", "HQ"):
            self.assertEqual(self._console(typed), "/proxy/network/api/s/default/stat/sta", typed)
        self._console("default")
        self.assertEqual(len(self.asked), 1, "a console with one site is not asked for its sites")

    def test_an_unknown_site_is_refused_with_the_ones_there_are(self):
        for typed in ("Tampere", "../../self", "x" * 64):
            with self.assertRaises(KeyedError) as err:
                self._console(typed)
            self.assertEqual((err.exception.key, err.exception.params["sites"]), ("unifiErrSite", "HQ (default), Helsinki Office (a1b2c3d4)"))
        with self.assertRaises(KeyedError):  # two sites with one name: the user has to say which
            self._console("Shop", ({"name": "a", "desc": "Shop"}, {"name": "b", "desc": "Shop"}))

    def test_the_scan_and_the_sync_button_read_the_chosen_site(self):
        import serve_map as sm
        saved = {"asus": {"routerType": "unifi", "host": "192.0.2.1", "site": "Helsinki Office"}}
        client = mock.Mock(is_configured=True, cfg=mock.Mock(host="192.0.2.1", port=443, https=True, verify_ssl=False, user=unifi.API_KEY_USER, password="k"))
        with mock.patch.object(sm, "_read_settings_file", lambda: saved), mock.patch.object(sm, "_asus", client):
            rt = sm.ROUTER._services["home_router"]()
        with mock.patch.object(sync, "fetch_alt_router_sync", return_value={"clients": [], "leases": [], "aps": [], "wan": {}}) as read:
            sync.read_router(rt, "unifi", "2026-01-01T00:00:00Z")
        self.assertEqual(read.call_args.kwargs["site"], "Helsinki Office")
        self.assertEqual(sync.home_site({}), "default")

    def test_the_guest_wifi_password_goes_to_the_chosen_site(self):
        settings = {}
        nd._place(settings, nd._clean({"type": "unifi", "host": "192.0.2.1", "user": "", "password": "k", "site": "a1b2c3d4"}, None))
        with mock.patch.object(guest, "UnifiConsole") as console:
            guest._Unifi(guest._login("unifi", {}, settings))
        self.assertEqual(console.call_args.kwargs["site"], "a1b2c3d4")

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
