"""Synthetic tests for RFC 2131 DHCP Discover/Offer probing, parsing, and rogue DHCP server detection."""
from __future__ import annotations

import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import lannoc_dhcp_arp_guard as dg


def _make_offer(xid: bytes, server_ip: str, offered_ip: str = "192.168.50.150") -> bytes:
    hdr = struct.pack(
        "!BBBB4sHH4s4s4s4s",
        2, 1, 6, 0, xid, 0, 0,
        b"\x00" * 4,
        socket.inet_aton(offered_ip),
        socket.inet_aton(server_ip),
        b"\x00" * 4,
    )
    opts = (
        bytes([53, 1, 2])
        + bytes([54, 4]) + socket.inet_aton(server_ip)
        + bytes([1, 4]) + socket.inet_aton("255.255.255.0")
        + bytes([3, 4]) + socket.inet_aton(server_ip)
        + bytes([51, 4]) + struct.pack("!I", 3600)
        + bytes([255])
    )
    return hdr + b"\x00" * (16 + 64 + 128) + dg._DHCP_MAGIC + opts


class TestDhcpRogueProbe(unittest.TestCase):
    def test_discover_and_offer_parse_and_reject_malformed(self) -> None:
        xid, pkt = dg.build_dhcp_discover()
        self.assertGreaterEqual(len(pkt), 300)
        self.assertEqual(pkt[0], 1)
        self.assertEqual(pkt[236:240], dg._DHCP_MAGIC)

        offer = _make_offer(xid, "192.168.50.99")
        parsed = dg.parse_dhcp_offer(offer, expected_xid=xid)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["server_ip"], "192.168.50.99")
        self.assertEqual(parsed["offered_ip"], "192.168.50.150")
        self.assertEqual(parsed["lease_sec"], 3600)

        # Wrong xid rejected
        self.assertIsNone(dg.parse_dhcp_offer(offer, expected_xid=b"\x00\x00\x00\x00"))
        # Malformed/truncated rejected
        self.assertIsNone(dg.parse_dhcp_offer(b"short"))

    def test_loopback_udp_probe_and_rogue_alert(self) -> None:
        # Spin up a mock DHCP responder on an ephemeral localhost UDP port
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        srv_port = srv.getsockname()[1]
        srv.settimeout(3.0)

        def _responder() -> None:
            try:
                data, addr = srv.recvfrom(2048)
                xid = data[4:8]
                srv.sendto(_make_offer(xid, "192.168.50.1"), addr)
                srv.sendto(_make_offer(xid, "192.168.50.99"), addr)
            finally:
                srv.close()

        t = threading.Thread(target=_responder, daemon=True)
        t.start()

        probe = dg.probe_dhcp_servers(timeout=0.6, bind_ip="127.0.0.1", client_port=0, target_addr="127.0.0.1", server_port=srv_port)
        t.join(timeout=2.0)
        self.assertTrue(probe["ok"])
        self.assertEqual(probe["servers"], ["192.168.50.1", "192.168.50.99"])

        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            dg.save_dhcp_arp_config(dd, {"authorized_dhcp_servers": ["192.168.50.1"]})
            ev = dg.evaluate_dhcp_and_arp_guard(dd, {"nodes": []}, observed_dhcp_servers=probe["servers"])
            rogues = [a for a in ev["alerts"] if a["type"] == "rogue_dhcp"]
            self.assertEqual(len(rogues), 1)
            self.assertIn("192.168.50.99", rogues[0]["detail"])


    def run_check(self, dd, probe):
        told = []
        with mock.patch.object(dg, "probe_dhcp_servers", return_value=probe), mock.patch.object(dg, "_LAST_DHCP_PROBE_TS", 0.0):
            dg.maybe_probe_rogue_dhcp(dd, lambda: {"nodes": []}, lambda *a: told.append(a))
        return told

    def test_the_check_tells_and_says_when_it_cannot_ask(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            dg.save_dhcp_arp_config(dd, {"authorized_dhcp_servers": ["192.0.2.1"], "active_probe_enabled": True})
            self.assertEqual([a[:2] for a in self.run_check(dd, {"ok": True, "servers": ["192.0.2.1", "192.0.2.99"], "offers": []})], [("rogue_dhcp", "192.0.2.99")])
            busy = {"ok": False, "error": "port 68 is in use", "servers": [], "offers": []}
            with self.assertRaisesRegex(RuntimeError, "port 68"):
                self.run_check(dd, busy)
            self.assertEqual(self.run_check(dd, busy), [], "said once, not every time")


if __name__ == "__main__":
    unittest.main()
