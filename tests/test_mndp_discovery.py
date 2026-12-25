"""Tests for MikroTik Neighbor Discovery Protocol (MNDP, UDP 5678) packet decoding."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_mndp as mndp  # noqa: E402


class MndpDiscoveryTests(unittest.TestCase):
    def test_roundtrip_swos_and_routeros_mndp_packets(self) -> None:
        pkt = mndp.build_mndp_packet(
            mac="48:a9:8a:11:22:33",
            identity="CSS326-Rack1",
            version="SwOS 2.17",
            platform="MikroTik",
            board="CSS326-24G-2S+",
            interface="sfp-sfpplus1",
            ipv4="192.0.2.15",
            uptime_sec=86400,
        )
        parsed = mndp.parse_mndp_packet(pkt, source_ip="192.0.2.15")
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["mac"], "48:a9:8a:11:22:33")
        self.assertEqual(parsed["identity"], "CSS326-Rack1")
        self.assertEqual(parsed["version"], "SwOS 2.17")
        self.assertEqual(parsed["board"], "CSS326-24G-2S+")
        self.assertEqual(parsed["interface"], "sfp-sfpplus1")
        self.assertEqual(parsed["ip"], "192.0.2.15")
        self.assertEqual(parsed["uptimeSec"], 86400)

    def test_rejects_short_or_empty_mndp_packets(self) -> None:
        self.assertIsNone(mndp.parse_mndp_packet(b""))
        self.assertIsNone(mndp.parse_mndp_packet(b"\x00\x00\x00\x00"))
        self.assertIsNone(mndp.parse_mndp_packet(b"\x00\x01"))


if __name__ == "__main__":
    unittest.main()
