"""Tests for per-line source IP / interface binding in Multi-WAN checks."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_multi_wan as mw  # noqa: E402


class MultiWanSourceBindTests(unittest.TestCase):
    def test_source_bind_saved_and_sanitized(self) -> None:
        saved: dict = {}
        with mock.patch.object(mw.os, "name", "posix"):  # Windows takes addresses only
            cfg = mw.save_multi_wan_config(saved, {
                "enabled": True,
                "isps": [
                    {"id": "wan1", "name": "Fiber", "probeHost": "1.1.1.1", "sourceBind": "192.0.2.10"},
                    {"id": "wan2", "name": "LTE", "probeHost": "1.1.1.1", "sourceBind": "eth1"},
                    {"id": "wan3", "name": "Bad", "probeHost": "1.1.1.1", "sourceBind": "eth1; rm -rf /"},
                ],
            })
        self.assertEqual([x["sourceBind"] for x in cfg["isps"]], ["192.0.2.10", "eth1", ""])

    def test_a_new_source_starts_the_results_anew(self) -> None:
        saved: dict = {}
        line = {"id": "wan1", "name": "Fiber", "probeHost": "1.1.1.1", "sourceBind": "192.0.2.10"}
        mw.save_multi_wan_config(saved, {"enabled": True, "isps": [line]})
        saved["multiWan"]["isps"][0].update(online=False, latencyMs=99.0)
        self.assertIs(mw.save_multi_wan_config(saved, {"isps": [{**line, "name": "Fibre"}]})["isps"][0]["online"], False)
        self.assertIsNone(mw.save_multi_wan_config(saved, {"isps": [{**line, "sourceBind": "192.0.2.11"}]})["isps"][0]["online"])

    def test_tcp_probe_binds_source_ip(self) -> None:
        calls: list = []

        class FakeSock:
            def close(self) -> None:
                pass

        def fake_create(addr, timeout=1.8, source_address=None):
            calls.append((addr, source_address))
            return FakeSock()

        with mock.patch.object(mw.socket, "create_connection", side_effect=fake_create):
            ms = mw._tcp_probe_once("1.1.1.1", 443, timeout=1.5, source_bind="192.0.2.10")
        self.assertIsNotNone(ms)
        self.assertEqual(calls, [(("1.1.1.1", 443), ("192.0.2.10", 0))])

    def test_ping_cmd_includes_source_bind_per_os(self) -> None:
        with mock.patch.object(mw.platform, "system", return_value="Linux"):
            self.assertEqual(mw._ping_cmd("1.1.1.1", "eth1"), ["ping", "-c", "3", "-W", "1", "-I", "eth1", "1.1.1.1"])
            self.assertEqual(mw._ping_cmd("1.1.1.1", "192.0.2.10"), ["ping", "-c", "3", "-W", "1", "-I", "192.0.2.10", "1.1.1.1"])
        with mock.patch.object(mw.platform, "system", return_value="Windows"):
            self.assertEqual(mw._ping_cmd("1.1.1.1", "192.0.2.10"), ["ping", "-n", "3", "-w", "1000", "-S", "192.0.2.10", "1.1.1.1"])


if __name__ == "__main__":
    unittest.main()
