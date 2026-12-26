"""Live HTTP tests for ComStore software policies (save, overview read, enforce, delete, Step-Up gate)."""
from __future__ import annotations

import unittest

import lannoc_rmm_agent as rmm
from live_server import LiveServerCase


class TestComStorePoliciesHttp(LiveServerCase):
    def _step_up(self) -> dict[str, str]:
        tok = rmm.issue_step_up_token(self.d)["step_up_token"]
        return {"X-LanMap-StepUp-Token": tok}

    def test_save_read_enforce_and_delete_policy_roundtrip(self) -> None:
        # Without Step-Up token, save must be refused (403)
        st_no, _ = self.call("POST", "/api/v82/comstore/policies/save", {
            "name": "Base Apps",
            "policy_folder_id": "root",
            "app_ids": ["app-7zip"],
        })
        self.assertEqual(st_no, 403)

        # Save with Step-Up
        st_save, res_save = self.call(
            "POST",
            "/api/v82/comstore/policies/save",
            {
                "name": "Base Apps",
                "policy_folder_id": "root",
                "app_ids": ["app-7zip"],
                "auto_install": True,
                "auto_update": True,
                "scheduled": True,
            },
            headers=self._step_up(),
        )
        self.assertEqual(st_save, 200, res_save)
        pid = res_save["policy"]["id"]
        self.assertTrue(res_save["policy"]["scheduled"])

        # Read back in /api/v82/overview
        st_ov, res_ov = self.call("GET", "/api/v82/overview")
        self.assertEqual(st_ov, 200, res_ov)
        pol_ids = [p["id"] for p in (res_ov.get("comstore", {}).get("policies") or [])]
        self.assertIn(pid, pol_ids)

        # Enforce now with Step-Up
        st_enf, res_enf = self.call(
            "POST",
            "/api/v82/comstore/policies/enforce",
            {"policy_id": pid},
            headers=self._step_up(),
        )
        self.assertEqual(st_enf, 200, res_enf)
        self.assertTrue(res_enf.get("ok"))

        # Delete with Step-Up
        st_del, res_del = self.call(
            "POST",
            "/api/v82/comstore/policies/delete",
            {"id": pid},
            headers=self._step_up(),
        )
        self.assertEqual(st_del, 200, res_del)
        self.assertEqual(res_del.get("deleted"), pid)

        # Verify gone from overview
        st_ov2, res_ov2 = self.call("GET", "/api/v82/overview")
        self.assertEqual(st_ov2, 200)
        pol_ids2 = [p["id"] for p in (res_ov2.get("comstore", {}).get("policies") or [])]
        self.assertNotIn(pid, pol_ids2)


if __name__ == "__main__":
    unittest.main()
