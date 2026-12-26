"""Detection and planning cards: refusals come with a key, and the public address is not looked up at every visit."""
from __future__ import annotations

import unittest
from unittest import mock

import _paths  # noqa: F401
import lannoc_net_intel
from live_server import LiveServerCase


class DetectionCards(LiveServerCase):
    def test_refusals_can_be_translated(self) -> None:
        for path, body, key in (("/api/v46/cameras", {}, "errEnterName"), ("/api/v46/poe-planner", {}, "errEnterName"), ("/api/v46/changes", {}, "errEnterName"),
                                ("/api/v46/smart", {}, "hwErrHost"), ("/api/v46/federation/sites", {"name": "a"}, "fedErrNeed"),
                                ("/api/v37/quick-action", {"target": "docker", "action": "stop"}, "qaErrName")):
            _, j = self.call("POST", path, body)
            self.assertEqual((j.get("ok"), j.get("error_key")), (False, key), path)

    def test_public_address_is_kept_for_a_while(self) -> None:
        lannoc_net_intel._kept.clear()
        self.addCleanup(lannoc_net_intel._kept.clear)
        with mock.patch.object(lannoc_net_intel, "check_public_net_intel", side_effect=[{"ok": True, "ipv4": "192.0.2.1"}, {"ok": True, "ipv4": "192.0.2.2"}]) as ask:
            for path, ip in (("", "192.0.2.1"), ("", "192.0.2.1"), ("?fresh=1", "192.0.2.2"), ("", "192.0.2.2")):
                self.assertEqual(self.call("GET", "/api/v44/net-intel" + path)[1]["ipv4"], ip)
        self.assertEqual(ask.call_count, 2)


if __name__ == "__main__":
    unittest.main()
