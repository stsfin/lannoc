"""The VPN lines on the map: only what is measured is shown as measured."""
import tempfile
import unittest
from pathlib import Path

import live_server
import lannoc_mesh_overlay as mesh

TOPO = {"nodes": [{"id": "gw", "label": "Router", "category": "router", "ips": ["192.0.2.1"], "online": True},
                  {"id": "nas", "label": "Branch", "category": "server", "ips": ["192.0.2.9"], "online": True, "pingMs": 14.5}], "links": []}


class TunnelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        mesh.save_mesh_peer(self.d, {"label": "Branch", "mesh_ip": "10.99.0.2", "mesh_type": "wireguard", "node_id": "nas", "peer_node_id": "gw",
                                     "latency_ms": 1, "handshake_age_sec": 1})

    def tunnel(self, live=None):
        return mesh.get_mesh_overlay(self.d, TOPO, live)["tunnels"][0]

    def test_a_typed_in_value_is_not_a_measurement(self):
        tun = self.tunnel()
        self.assertEqual((tun["latency_ms"], tun["handshake_age_sec"], tun["online"]), (14.5, None, True))

    def test_the_handshake_comes_from_wireguard(self):
        tun = self.tunnel([{"allowedIps": "10.99.0.2/32, 198.18.5.0/24", "online": False, "handshakeAgeSec": 900}])
        self.assertEqual((tun["handshake_age_sec"], tun["online"]), (900, False), "the map's answer does not hide a dead tunnel")
        self.assertIsNone(self.tunnel([{"allowedIps": "10.99.0.3/32", "online": True, "handshakeAgeSec": 5}])["handshake_age_sec"])


class LiveTests(live_server.LiveServerCase):
    def test_save_list_delete(self):
        ids = [n["id"] for n in self.call("GET", "/api/topology")[1]["nodes"]][:2]
        st, res = self.call("POST", "/api/v63/mesh/peer/save", {"label": "Branch", "mesh_ip": "10.99.0.2", "mesh_type": "ipsec", "node_id": ids[-1], "peer_node_id": ids[0]})
        self.assertEqual((st, res["peer"]["mesh_type"]), (200, "ipsec"))
        self.assertIn("10.99.0.2", [t["mesh_ip"] for t in self.call("GET", "/api/v63/mesh/overlay")[1]["peers"] if (t["mesh_ip"])])
        self.assertEqual(self.call("POST", "/api/v63/mesh/peer/delete", {"id": res["peer"]["id"]})[0], 200)
        self.assertNotIn("10.99.0.2", str(self.call("GET", "/api/v63/mesh/overlay")[1]))


if __name__ == "__main__":
    unittest.main()
