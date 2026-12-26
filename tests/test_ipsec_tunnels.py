"""Synthetic tests for IPsec tunnel discovery (RouterOS & OPNsense) and VPN mesh map layer integration."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path

import lannoc_ipsec_tunnels as ipsec
import lannoc_mesh_overlay as mo


class TestIpsecTunnels(unittest.TestCase):
    def test_routeros_and_opnsense_discovery_and_mesh_overlay(self) -> None:
        asked = []

        def mock_opener(req, timeout: float = 5.0):
            asked.append(req.full_url)
            if "/rest/ip/ipsec/active-peers" in req.full_url:
                return 200, json.dumps([
                    {"remote-address": "198.51.100.10", "local-address": "192.168.50.1", "state": "established", "uptime": "1h2m3s", "comment": "Branch Office"},
                    {"remote-address": "198.51.100.20", "local-address": "192.168.50.1", "state": "down", "uptime": "0s", "comment": "DR Site"},
                ]).encode("utf-8"), {}
            if "/api/ipsec/sessions/search_phase1" in req.full_url:
                return 200, json.dumps({
                    "rows": [
                        {"remote-host": "203.0.113.5", "local-host": "192.168.50.2", "connected": True, "install-time": 420, "description": "HQ Firewall Tunnel"},
                    ]
                }).encode("utf-8"), {}
            return 500, b"err", {}

        saved = {
            "routeros": {"enabled": True, "devices": [{"host": "192.168.50.1", "port": 443, "user": "admin", "password": "pw"}]},
            "routerFirewall": {"enabled": True, "platform": "opnsense", "host": "192.168.50.2", "port": 80, "https": False, "username": "k", "secret": "s"},
        }
        peers = ipsec.discover_ipsec_tunnels(saved, opener=mock_opener, use_cache=False)
        self.assertEqual(len(peers), 3)
        self.assertIn("http://192.168.50.2:80/api/ipsec/sessions/search_phase1", asked)
        saved["routerFirewall"]["enabled"] = False  # a paused device is not asked
        self.assertEqual(len(ipsec.discover_ipsec_tunnels(saved, opener=mock_opener, use_cache=False)), 2)
        by_ip = {p["ip"]: p for p in peers}
        self.assertEqual((by_ip["198.51.100.10"]["online"], by_ip["198.51.100.10"]["handshakeAgeSec"]), (True, 3723))
        self.assertEqual(by_ip["198.51.100.20"]["online"], False)
        self.assertEqual((by_ip["203.0.113.5"]["online"], by_ip["203.0.113.5"]["handshakeAgeSec"]), (True, 420))

        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            topo = {
                "nodes": [
                    {"id": "gw-1", "label": "Core Router", "category": "router", "ips": ["192.168.50.1"]},
                    {"id": "br-1", "label": "Branch GW", "category": "router", "ips": ["198.51.100.10"], "pingMs": 14},
                ],
                "links": [],
            }
            ov = mo.get_mesh_overlay(dd, topo, live=[], ipsec_peers=peers)
            ipsec_tuns = [t for t in ov["tunnels"] if t["mesh_type"] == "ipsec"]
            self.assertEqual(len(ipsec_tuns), 1)
            self.assertEqual(ipsec_tuns[0]["from_node_id"], "br-1")
            self.assertEqual(ipsec_tuns[0]["to_node_id"], "gw-1")
            self.assertTrue(ipsec_tuns[0]["online"])
            self.assertEqual(ipsec_tuns[0]["handshake_age_sec"], 3723)


if __name__ == "__main__":
    unittest.main()
