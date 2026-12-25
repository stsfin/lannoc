"""Tests for chunked subnet scanning larger than /24 in serve_map.py."""
from __future__ import annotations

import ipaddress
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import _paths  # noqa: E402, F401
import serve_map as sm  # noqa: E402


class LargeSubnetScanTests(unittest.TestCase):
    def test_slash_24_is_single_chunk(self) -> None:
        chunks = sm._iter_scan_chunks(ipaddress.IPv4Network("192.168.50.0/24"))
        self.assertEqual(len(chunks), 1)
        self.assertEqual(len(chunks[0]), 254)
        self.assertEqual(chunks[0][0], "192.168.50.1")
        self.assertEqual(chunks[0][-1], "192.168.50.254")

    def test_slash_22_splits_into_four_chunks_and_covers_all_1022_hosts(self) -> None:
        chunks = sm._iter_scan_chunks(ipaddress.IPv4Network("192.168.48.0/22"))
        flat = [ip for c in chunks for ip in c]
        self.assertEqual(len(flat), 1022)
        self.assertEqual(len(chunks), 5)  # 254*4 + 6 = 1022
        self.assertEqual(flat[0], "192.168.48.1")
        self.assertEqual(flat[-1], "192.168.51.254")
        self.assertIn("192.168.50.42", flat)

    def test_slash_8_is_safely_bounded_to_max_hosts(self) -> None:
        chunks = sm._iter_scan_chunks(ipaddress.IPv4Network("10.0.0.0/8"))
        flat = [ip for c in chunks for ip in c]
        self.assertEqual(len(flat), sm._SCAN_MAX_HOSTS)
        self.assertTrue(all(len(c) <= sm._SCAN_CHUNK_SIZE for c in chunks))


if __name__ == "__main__":
    unittest.main()
