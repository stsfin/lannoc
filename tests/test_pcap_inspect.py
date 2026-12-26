"""Synthetic & live HTTP tests for the pure-Python PCAP/PCAPNG HTTP/DNS/TLS inspector."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import socket
import struct
import unittest

import lannoc_pcap_inspect as pi
from live_server import LiveServerCase


def _eth_ipv4(src_ip: str, dst_ip: str, proto: int, l4: bytes) -> bytes:
    eth = b"\x00\x11\x22\x33\x44\x55\x66\x77\x88\x99\xaa\xbb\x08\x00"
    total_len = 20 + len(l4)
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, total_len, 1, 0, 64, proto, 0,
                     socket.inet_aton(src_ip), socket.inet_aton(dst_ip))
    return eth + ip + l4


def _tcp_frame(src_ip: str, dst_ip: str, sport: int, dport: int, payload: bytes) -> bytes:
    tcp = struct.pack("!HHIIBBHHH", sport, dport, 1, 1, 0x50, 0x18, 65535, 0, 0) + payload
    return _eth_ipv4(src_ip, dst_ip, 6, tcp)


def _udp_frame(src_ip: str, dst_ip: str, sport: int, dport: int, payload: bytes) -> bytes:
    udp = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
    return _eth_ipv4(src_ip, dst_ip, 17, udp)


def _dns_query(name: str, qtype: int = 1) -> bytes:
    hdr = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    q = b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.split(".")) + b"\x00"
    return hdr + q + struct.pack("!HH", qtype, 1)


def _tls_client_hello(sni: str) -> bytes:
    sni_b = sni.encode("ascii")
    sni_list = struct.pack("!BH", 0, len(sni_b)) + sni_b
    sni_ext_body = struct.pack("!H", len(sni_list)) + sni_list
    exts = struct.pack("!HH", 0x0000, len(sni_ext_body)) + sni_ext_body
    body = (
        struct.pack("!H", 0x0303)  # TLS 1.2
        + b"\x00" * 32             # random
        + b"\x00"                  # session id len
        + struct.pack("!HH", 2, 0x1301)  # 1 cipher suite
        + b"\x01\x00"              # 1 compression method
        + struct.pack("!H", len(exts)) + exts
    )
    hs = struct.pack("!B", 0x01) + len(body).to_bytes(3, "big") + body
    return struct.pack("!BHH", 0x16, 0x0301, len(hs)) + hs


def _build_pcap(frames: list[bytes]) -> bytes:
    hdr = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    out = [hdr]
    for i, f in enumerate(frames):
        out.append(struct.pack("<IIII", 1700000000 + i, 500000, len(f), len(f)))
        out.append(f)
    return b"".join(out)


def _build_pcapng(frames: list[bytes]) -> bytes:
    # SHB (type 0x0a0d0d0a, len 28)
    shb = struct.pack("<IIIHHqI", 0x0A0D0D0A, 28, 0x1A2B3C4D, 1, 0, -1, 28)
    # IDB (type 1, len 20, linktype 1)
    idb = struct.pack("<IIHHII", 1, 20, 1, 0, 65535, 20)
    out = [shb, idb]
    for i, f in enumerate(frames):
        pad = (-len(f)) % 4
        blen = 32 + len(f) + pad
        epb = struct.pack("<IIIIIII", 6, blen, 0, 0, 1000000 * (i + 1), len(f), len(f)) + f + (b"\x00" * pad) + struct.pack("<I", blen)
        out.append(epb)
    return b"".join(out)


class TestPcapInspectorUnit(unittest.TestCase):
    def _sample_frames(self) -> list[bytes]:
        return [
            _tcp_frame("192.0.2.10", "198.51.100.5", 51234, 80, b"GET /health HTTP/1.1\r\nHost: api.example.com\r\n\r\n"),
            _udp_frame("192.0.2.10", "192.0.2.1", 53000, 53, _dns_query("db.internal.lan", 28)),
            _tcp_frame("192.0.2.10", "203.0.113.9", 54321, 443, _tls_client_hello("secure.example.org")),
        ]

    def test_parses_pcap_and_pcapng_http_dns_tls(self) -> None:
        frames = self._sample_frames()
        for fmt, raw in (("pcap", _build_pcap(frames)), ("pcapng", _build_pcapng(frames))):
            res = pi.inspect_pcap_bytes(raw)
            self.assertTrue(res["ok"])
            self.assertEqual(res["format"], fmt)
            self.assertEqual(res["total_packets"], 3)
            self.assertEqual(len(res["http"]), 1)
            self.assertEqual(res["http"][0]["host"], "api.example.com")
            self.assertEqual(res["http"][0]["path"], "/health")
            self.assertEqual(len(res["dns"]), 1)
            self.assertEqual(res["dns"][0]["name"], "db.internal.lan")
            self.assertEqual(res["dns"][0]["qtype"], "AAAA")
            self.assertEqual(len(res["tls"]), 1)
            self.assertEqual(res["tls"][0]["sni"], "secure.example.org")

    def test_rejects_corrupt_or_empty_data(self) -> None:
        with self.assertRaises(ValueError):
            pi.inspect_pcap_bytes(b"")
        with self.assertRaises(ValueError):
            pi.inspect_pcap_bytes(b"NOT_A_PCAP_FILE_AT_ALL_1234567890")


class TestPcapInspectorHttp(LiveServerCase):
    def test_post_pcap_inspect_roundtrip(self) -> None:
        raw = _build_pcap([
            _tcp_frame("192.0.2.10", "198.51.100.5", 51234, 80, b"GET /status HTTP/1.1\r\nHost: noc.example.com\r\n\r\n"),
            _tcp_frame("192.0.2.10", "203.0.113.9", 54321, 443, _tls_client_hello("vault.example.org")),
        ])
        st, res = self.call("POST", "/api/v62/pcap/inspect", {
            "pcap_b64": base64.b64encode(raw).decode("ascii"),
        })
        self.assertEqual(st, 200, res)
        self.assertEqual(res["total_packets"], 2)
        self.assertEqual(res["http"][0]["host"], "noc.example.com")
        self.assertEqual(res["tls"][0]["sni"], "vault.example.org")


if __name__ == "__main__":
    unittest.main()
