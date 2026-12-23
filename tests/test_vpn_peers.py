"""One VPN peer lookup and one online rule for every VPN card (synthetic `wg`, `tailscale` and API answers)."""
import _paths  # noqa: F401
import json
import subprocess
import time
import unittest
from unittest import mock

import lannoc_mesh_actions as mesh
import lannoc_net_audit as audit
import lannoc_ops as ops
import lannoc_vpn_peers as vpn

NOW = int(time.time())
WG_DUMP = "\n".join([
    "wg0\tPRIVATEKEYxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx=\tPUBLICKEYwg0xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx=\t51820\toff",
    f"wg0\tAAAAfreshpeerkeyxxxxxxxxxxxxxxxxxxxxxxxxxx=\t(none)\t198.51.100.7:51820\t10.8.0.2/32,fd00::2/128\t{NOW - 30}\t1000\t2000\t25",
    f"wg0\tBBBBstalepeerkeyxxxxxxxxxxxxxxxxxxxxxxxxxx=\t(none)\t(none)\t10.8.0.3/32\t{NOW - 600}\t5\t6\toff",
    "wg0\tCCCCneverpeerkeyxxxxxxxxxxxxxxxxxxxxxxxxxx=\t(none)\t(none)\t10.8.0.4/32\t0\t0\t0\toff",
])
TS_STATUS = {"Peer": {
    "nodekey:aaaa1111": {"HostName": "laptop", "TailscaleIPs": ["100.64.0.2"], "OS": "windows", "Online": True, "CurAddr": "203.0.113.9:41641", "RxBytes": 10, "TxBytes": 20},
    "nodekey:bbbb2222": {"HostName": "", "DNSName": "phone.tailnet.ts.net.", "TailscaleIPs": ["100.64.0.3"], "Online": False},
    "junk": "x",
}}
TS_API = {"devices": [
    # seen 10 s ago but not connected to the control server: offline (the overlay used to say online)
    {"id": "d1", "hostname": "nas", "addresses": ["100.64.0.10"], "os": "linux", "connectedToControl": False,
     "lastSeen": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 10)), "clientVersion": "1.80.0"},
    # connected, last seen long ago: online (the overlay used to say offline)
    {"id": "d2", "hostname": "router", "addresses": ["100.64.0.11"], "connectedToControl": True, "lastSeen": "2026-01-01T00:00:00Z", "isExitNode": True},
]}


def _run(outputs):
    def fake(cmd, **_kw):
        out = outputs.get(cmd[0])
        if out is None:
            raise FileNotFoundError(cmd[0])
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
    return fake


class WireGuardRuleTests(unittest.TestCase):
    def test_handshake_age_decides_online(self):
        peers = vpn.parse_wg_dump(WG_DUMP, now=NOW)
        self.assertEqual([p["online"] for p in peers], [True, False, False], "the interface line is skipped")
        self.assertEqual(peers[0]["handshakeAgeSec"], 30)
        self.assertIsNone(peers[2]["handshakeAgeSec"])
        self.assertEqual(peers[1]["endpoint"], "")

    def test_every_view_agrees_on_wireguard(self):
        with mock.patch("subprocess.run", _run({"wg": WG_DUMP})), mock.patch("time.time", lambda: NOW):  # the suite may run for minutes before this
            overlay = audit.get_vpn_overlay({})
            local = ops.fetch_vpn_peers()
        self.assertEqual((overlay["wireguard"]["online"], overlay["wireguard"]["total"]), (1, 3))
        self.assertEqual(local["source"], "wireguard")
        # the map sync used to mark every WireGuard peer online (it had no online field)
        self.assertEqual([p["online"] for p in local["peers"]], [True, False, False])
        self.assertEqual(local["peers"][0]["name"], "WG wg0 (AAAAfr…)", "map nodes keep their old names")
        self.assertEqual(local["peers"][0]["ip"], "10.8.0.2")
        self.assertNotIn("ip", overlay["wireguard"]["peers"][0], "the overlay card still shows all allowed IPs")


class TailscaleRuleTests(unittest.TestCase):
    def test_cli_uses_tailscales_online_flag(self):
        with mock.patch("subprocess.run", _run({"tailscale": json.dumps(TS_STATUS)})):
            overlay = audit.get_vpn_overlay({})
            local = ops.fetch_vpn_peers()
        ts = overlay["tailscale"]
        self.assertEqual((ts["source"], ts["online"], ts["total"]), ("tailscale-cli", 1, 2))
        self.assertEqual([p["name"] for p in ts["peers"]], ["laptop", "phone.tailnet.ts.net"])
        self.assertEqual(local["source"], "tailscale")
        self.assertEqual([(p["name"], p["online"]) for p in local["peers"]], [(p["name"], p["online"]) for p in ts["peers"]])

    def test_api_uses_connected_to_control_on_both_cards(self):
        saved = {"vpnMesh": {"enabled": True, "provider": "tailscale", "apiToken": "tskey-test", "tailnet": "example.com"}}
        calls = []

        def fake_http(url, **kw):
            calls.append((url, kw["headers"]["Authorization"]))
            return TS_API
        with mock.patch("lannoc_sso_totp._http_json", fake_http), mock.patch("subprocess.run", _run({})):
            overlay = audit.get_vpn_overlay(saved)
            mesh_res = mesh.fetch_vpn_mesh_peers(saved)
        self.assertEqual(calls[0], ("https://api.tailscale.com/api/v2/tailnet/example.com/devices", "Bearer tskey-test"))
        ov = {p["name"]: p["online"] for p in overlay["tailscale"]["peers"]}
        me = {p["name"]: p["online"] for p in mesh_res["peers"]}
        self.assertEqual(ov, {"nas": False, "router": True})
        self.assertEqual(ov, me, "the two cards used to disagree")
        self.assertEqual((overlay["onlinePeers"], mesh_res["onlineCount"]), (1, 1))
        self.assertTrue(mesh_res["peers"][1]["exitNode"])
        self.assertEqual(overlay["wireguard"]["error"], "wg CLI not installed")

    def test_api_failure_is_reported_not_raised_on_the_overlay(self):
        def boom(url, **kw):
            raise OSError("HTTP 401")
        with mock.patch("lannoc_sso_totp._http_json", boom):
            res = vpn.discover_tailscale_peers({"tailscaleApiKey": "k"})
            self.assertFalse(res["ok"])
            self.assertIn("Tailscale API: HTTP 401", res["error"])
            with self.assertRaises(OSError):  # the VPN Mesh route turns this into {"ok": False, "error": …}
                vpn.fetch_vpn_mesh_peers({"vpnMesh": {"enabled": True, "provider": "tailscale", "apiToken": "k"}})


class OtherProviderTests(unittest.TestCase):
    def test_headscale_and_netbird_flags(self):
        hs = {"nodes": [{"id": "1", "givenName": "edge", "ipAddresses": ["100.64.1.1"], "online": True},
                        {"id": "2", "name": "old", "ipAddresses": [], "online": False}]}
        with mock.patch("lannoc_sso_totp._http_json", lambda url, **kw: hs):
            res = vpn.fetch_vpn_mesh_peers({"vpnMesh": {"enabled": True, "provider": "headscale", "apiToken": "t", "baseUrl": "https://hs.test/"}})
        self.assertEqual([(p["name"], p["online"]) for p in res["peers"]], [("edge", True), ("old", False)])

        class Resp:
            def __init__(self, body):
                self.body = body
            def read(self):
                return self.body
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
        nb = json.dumps([{"id": "p1", "name": "office", "ip": "100.70.0.1", "connected": True}, {"id": "p2", "hostname": "home", "connected": False}]).encode()
        with mock.patch("urllib.request.urlopen", lambda req, **kw: Resp(nb)):
            res = vpn.fetch_vpn_mesh_peers({"vpnMesh": {"enabled": True, "provider": "netbird", "apiToken": "t"}})
        self.assertEqual([(p["name"], p["online"]) for p in res["peers"]], [("office", True), ("home", False)])
        self.assertEqual(res["onlineCount"], 1)
        self.assertEqual(vpn.fetch_vpn_mesh_peers({}), {"enabled": False, "configured": False})
        self.assertFalse(vpn.fetch_vpn_mesh_peers({"vpnMesh": {"enabled": True}})["configured"])

    def test_nothing_installed(self):
        with mock.patch("subprocess.run", _run({})):
            self.assertEqual(ops.fetch_vpn_peers(), {"ok": True, "source": "none", "peers": []})


if __name__ == "__main__":
    unittest.main()
