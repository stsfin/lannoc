"""Synthetic live-HTTP tests for quarantine preview, UniFi/RouterOS blocking, verification, Step-Up gate, and rollback."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from unittest import mock

import lannoc_quarantine_list as ql
from live_server import LiveServerCase


class TestQuarantineEnforcement(LiveServerCase):
    def test_preview_block_verify_and_rollback_end_to_end(self) -> None:
        ros_list: list[dict] = []

        def fake_ros_http(cfg, method, path, body=None):
            if method == "PUT" and path == "/rest/ip/firewall/address-list":
                ros_list.append({".id": "*99", "list": body["list"], "address": body["address"]})
                return ros_list[-1]
            if method == "GET" and path.startswith("/rest/ip/firewall/address-list"):
                return list(ros_list)
            if method == "DELETE" and path.endswith("*99"):
                ros_list.clear()
                return {}
            raise AssertionError(f"Unexpected RouterOS call: {method} {path}")

        self.sm._update_settings_and_apply(lambda s: s.update({
            "routeros": {"enabled": True, "devices": [{"id": "ros-1", "host": "192.0.2.1", "port": 443, "https": True, "user": "admin", "password": "pw"}]},
        }))

        # 1. Preview without touching the router
        st, prev = self.call("POST", "/api/v50/quarantine/preview", {"target": "192.0.2.77"})
        self.assertEqual(st, 200, prev)
        self.assertTrue(prev["willBlock"])
        self.assertEqual(prev["plan"][0]["kind"], "routeros")
        self.assertEqual(ros_list, [])

        # 2. Enforcing without Step-Up confirmation is refused (403)
        st_no, _ = self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "reason": "Malware", "enforce": True})
        self.assertEqual(st_no, 403)

        # 3. Enforcing with Step-Up blocks on RouterOS and verifies
        _, stp = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        tok = stp["step_up_token"]
        with mock.patch.object(ql, "_ros_http", side_effect=fake_ros_http):
            st_ok, res = self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "reason": "Malware", "enforce": True, "step_up_token": tok})
            self.assertEqual(st_ok, 200, res)
            self.assertTrue(res["blocked"])
            self.assertEqual(len(ros_list), 1)

            # 4. Rollback / Unblock removes entry from RouterOS and verifies removal
            st_rel, rel = self.call("POST", "/api/v50/quarantine", {"target": "192.0.2.77", "release": True, "enforce": True, "step_up_token": tok})
            self.assertEqual(st_rel, 200, rel)
            self.assertTrue(rel["unblocked"])
            self.assertEqual(ros_list, [])


if __name__ == "__main__":
    unittest.main()
