"""The NetFlow collector's switch is one setting whichever card is used, and only sent flows are counted."""
from __future__ import annotations

import socket
import unittest

from live_server import LiveServerCase

import lannoc_netflow as nf


def free_udp() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("0.0.0.0", 0))
        return s.getsockname()[1]


class NetflowSwitchTests(LiveServerCase):
    def setUp(self) -> None:
        nf.reset_for_tests()
        self.addCleanup(nf.reset_for_tests)

    def kept(self) -> dict:
        return self.sm._read_settings_file().get("netflow") or {}

    def test_start_and_stop_are_remembered(self) -> None:
        a, b = free_udp(), free_udp()
        self.assertEqual(self.call("POST", "/api/v52/netflow/start", {"netflowPort": a, "sflowPort": b})[0], 200)
        self.assertEqual(self.kept(), {"enabled": True, "port": a})
        self.call("POST", "/api/v59/netflow/control", {"action": "stop"})
        self.assertEqual(self.kept(), {"enabled": False, "port": a})
        self.call("POST", "/api/v59/netflow/control", {"action": "start", "port": a})
        self.assertTrue(self.kept()["enabled"])
        self.call("POST", "/api/v52/netflow/stop", {})
        self.assertFalse(self.kept()["enabled"])

    def test_no_example_flows(self) -> None:
        self.assertEqual(self.call("POST", "/api/v52/netflow/ingest", {})[0], 400)
        res = self.call("POST", "/api/v52/netflow/ingest", {"flows": [{"src": "192.0.2.1", "dst": "192.0.2.2", "bytes": 700}, {"src": "192.0.2.1"}]})[1]
        self.assertEqual(res["flowsIngested"], 1)


if __name__ == "__main__":
    unittest.main()
