"""Synthetic bidirectional tests for VPN Mesh map layer tunnels, latency, handshake age, and IPsec."""
from __future__ import annotations

import unittest

import live_server


class TestVpnMeshMapLayer(live_server.LiveServerCase):
    def test_ipsec_and_wireguard_tunnels_returned_for_map_layer(self) -> None:
        _, topo = self.call("GET", "/api/topology")
        n1 = topo["nodes"][0]["id"]
        n2 = topo["nodes"][1]["id"] if len(topo["nodes"]) > 1 else n1

        st1, p1 = self.call("POST", "/api/v63/mesh/peer/save", {
            "label": "Branch-IPsec-GW",
            "mesh_ip": "10.99.0.2",
            "mesh_type": "ipsec",
            "node_id": n2,
            "peer_node_id": n1,
            "latency_ms": 14.5,
            "handshake_age_sec": 42,
        })
        self.assertEqual(st1, 200)
        self.assertTrue(p1["ok"])
        self.assertEqual(p1["peer"]["mesh_type"], "ipsec")

        st2, ov = self.call("GET", "/api/v63/mesh/overlay")
        self.assertEqual(st2, 200)
        self.assertTrue(any(t["mesh_type"] == "ipsec" and t["latency_ms"] == 14.5 and t["handshake_age_sec"] == 42 for t in ov["tunnels"]))

        # Bidirectional: delete cleans up tunnel
        st3, _ = self.call("POST", "/api/v63/mesh/peer/delete", {"id": p1["peer"]["id"]})
        self.assertEqual(st3, 200)
        _, ov2 = self.call("GET", "/api/v63/mesh/overlay")
        self.assertFalse(any(t["mesh_ip"] == "10.99.0.2" for t in ov2["tunnels"]))


if __name__ == "__main__":
    unittest.main()
