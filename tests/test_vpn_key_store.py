"""One Tailscale API key for the VPN overlay card and the VPN Mesh card (synthetic settings, fake Tailscale API)."""
import _paths  # noqa: F401
import io
import json
import unittest
from unittest import mock

import lannoc_vpn_mesh as mesh
import lannoc_vpn_peers

DEVICES = {"devices": [{"id": "n1", "hostname": "nas", "addresses": ["100.64.0.5"], "os": "linux",
                        "lastSeen": "2026-12-21T12:00:00Z", "connectedToControl": True}]}


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class VpnKeyStoreTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def fake_urlopen(req, timeout=None, context=None):
            self.calls.append((req.full_url, req.get_header("Authorization")))
            return _Resp(json.dumps(DEVICES).encode())
        p = mock.patch("lannoc_common.open_url", side_effect=fake_urlopen)
        p.start()
        self.addCleanup(p.stop)

    def test_old_overlay_key_moves_into_vpn_mesh(self):
        saved = {"vpnOverlay": {"tailscaleApiKey": "tskey-old", "tailscaleTailnet": "example.org"}}
        self.assertTrue(mesh.migrate_vpn_overlay_key(saved))
        self.assertNotIn("vpnOverlay", saved)
        self.assertEqual(saved["vpnMesh"], {"enabled": True, "provider": "tailscale", "apiToken": "tskey-old", "tailnet": "example.org"})
        self.assertFalse(mesh.migrate_vpn_overlay_key(saved))  # once
        # both cards now ask Tailscale with the same key
        ov = lannoc_vpn_peers.get_vpn_overlay(saved)
        self.assertEqual((ov["config"]["tailscaleTailnet"], ov["config"]["hasTailscaleKey"]), ("example.org", True))
        self.assertEqual(ov["tailscale"]["total"], 1)
        lannoc_vpn_peers.fetch_vpn_mesh_peers(saved)
        self.assertEqual({c[1] for c in self.calls}, {"Bearer tskey-old"})
        self.assertTrue(all("/tailnet/example.org/devices" in c[0] for c in self.calls))

    def test_existing_vpn_mesh_key_wins(self):
        saved = {"vpnMesh": {"enabled": False, "provider": "tailscale", "apiToken": "tskey-mesh", "tailnet": "-"},
                 "vpnOverlay": {"tailscaleApiKey": "tskey-old"}}
        self.assertTrue(mesh.migrate_vpn_overlay_key(saved))
        self.assertEqual((saved["vpnMesh"]["apiToken"], saved["vpnMesh"]["enabled"]), ("tskey-mesh", False))
        self.assertNotIn("vpnOverlay", saved)

    def test_other_provider_keeps_the_old_key(self):
        saved = {"vpnMesh": {"enabled": True, "provider": "headscale", "apiToken": "hs-key", "baseUrl": "https://hs.example"},
                 "vpnOverlay": {"tailscaleApiKey": "tskey-old"}}
        self.assertFalse(mesh.migrate_vpn_overlay_key(saved))
        self.assertEqual(saved["vpnOverlay"]["tailscaleApiKey"], "tskey-old")
        lannoc_vpn_peers.get_vpn_overlay(saved)
        self.assertEqual(self.calls[-1][1], "Bearer tskey-old")  # overlay still has its Tailscale key
        mesh.save_vpn_overlay_config(saved, {"tailscaleApiKey": "tskey-new"})
        self.assertEqual((saved["vpnMesh"]["provider"], saved["vpnMesh"]["apiToken"]), ("headscale", "hs-key"))
        self.assertEqual(saved["vpnOverlay"]["tailscaleApiKey"], "tskey-new")

    def test_overlay_save_shows_on_vpn_mesh_card_and_back(self):
        saved = {}
        mesh.save_vpn_overlay_config(saved, {"tailscaleApiKey": "tskey-a", "tailscaleTailnet": "corp.example"})
        pub = mesh.get_vpn_mesh_public_config(saved)
        self.assertEqual((pub["enabled"], pub["provider"], pub["tailnet"], pub["hasToken"]), (True, "tailscale", "corp.example", True))
        self.assertNotIn("vpnOverlay", saved)
        mesh.save_vpn_mesh_config(saved, {"apiToken": "tskey-b"})
        lannoc_vpn_peers.get_vpn_overlay(saved)
        self.assertEqual(self.calls[-1][1], "Bearer tskey-b")
        # a save with no key keeps the stored one
        mesh.save_vpn_overlay_config(saved, {"tailscaleTailnet": "corp2.example"})
        self.assertEqual((saved["vpnMesh"]["apiToken"], saved["vpnMesh"]["tailnet"]), ("tskey-b", "corp2.example"))

    def test_public_config_never_returns_the_key(self):
        saved = {"vpnMesh": {"provider": "tailscale", "apiToken": "tskey-secret"}}
        self.assertNotIn("tskey-secret", json.dumps(lannoc_vpn_peers.get_vpn_overlay(saved)["config"]))
        self.assertNotIn("tskey-secret", json.dumps(mesh.get_vpn_mesh_public_config(saved)))


if __name__ == "__main__":
    unittest.main()
