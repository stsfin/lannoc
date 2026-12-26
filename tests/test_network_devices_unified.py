"""Live HTTP tests for Nokia, Zyxel Nebula, local Zyxel, and Aruba Central inside /api/network-devices."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest

import live_server


class TestNetworkDevicesUnified(live_server.LiveServerCase):
    def test_nokia_nebula_zyxel_and_aruba_central_save_list_and_delete(self) -> None:
        cases = [
            ("nokia", "192.168.50.31", "admin", "secret", "nokia:main"),
            ("zyxel", "192.168.50.32", "admin", "secret", "zyxel:main"),
            ("nebula", "https://api.nebula.zyxel.com/v1/nebula", "org-1", "neb-key", "nebula:main"),
            ("aruba_central", "https://apigw-eucentral3.central.arubanetworks.com", "cid-1", "tok-1", "aruba_central:main"),
        ]
        for dtype, host, user, pw, expected_id in cases:
            st, res = self.call("POST", "/api/network-devices/save", {
                "type": dtype, "name": f"Test {dtype}", "host": host, "user": user, "password": pw, "enabled": True,
            })
            self.assertEqual(st, 200, (dtype, res))
            self.assertEqual(res["id"], expected_id)

        st_l, lst = self.call("GET", "/api/network-devices")
        self.assertEqual(st_l, 200)
        got_types = {d["type"] for d in lst["devices"]}
        for dtype, _, _, _, _ in cases:
            self.assertIn(dtype, got_types)
        saved = self.sm._read_settings_under_lock() if hasattr(self.sm, "_read_settings_under_lock") else {}
        self.assertEqual(saved["nebula"]["baseUrl"], "https://api.nebula.zyxel.com/v1/nebula")
        self.assertEqual(saved["nebula"].get("siteId") or "", "")
        self.assertEqual(saved["arubaCentral"]["baseUrl"], "https://apigw-eucentral3.central.arubanetworks.com")
        self.assertEqual(saved["nokia"]["mode"], "nsp")
        # Passwords/keys are never returned in plaintext
        for d in lst["devices"]:
            self.assertNotIn("secret", str(d))
            self.assertNotIn("neb-key", str(d))
            self.assertNotIn("tok-1", str(d))

        for _, _, _, _, rid in cases:
            st_d, _ = self.call("POST", "/api/network-devices/delete", {"id": rid})
            self.assertEqual(st_d, 200)


if __name__ == "__main__":
    unittest.main()
