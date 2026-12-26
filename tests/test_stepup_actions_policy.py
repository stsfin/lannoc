"""Live HTTP tests for per-action-category Step-Up confirmation policy."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest

import lannoc_rmm_agent as rmm
from live_server import LiveServerCase


class TestStepUpActionsPolicy(LiveServerCase):
    def _step_up(self) -> dict[str, str]:
        return {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def test_toggle_action_category_enforces_and_relaxes_step_up(self) -> None:
        # 1. By default, ComStore policy save requires Step-Up (403)
        st0, _ = self.call("POST", "/api/v82/comstore/policies/save", {
            "name": "Test Policy",
            "policy_folder_id": "root",
            "app_ids": ["app-7zip"],
        })
        self.assertEqual(st0, 403)

        # 2. Disable Step-Up for rmm_commands (changing the Step-Up policy itself requires Step-Up!)
        st_pol_no, _ = self.call("POST", "/api/v60/stepup/policy", {"actions": {"rmm_commands": False}})
        self.assertEqual(st_pol_no, 403)

        st_pol, res_pol = self.call(
            "POST",
            "/api/v60/stepup/policy",
            {"actions": {"rmm_commands": False}},
            headers=self._step_up(),
        )
        self.assertEqual(st_pol, 200, res_pol)
        self.assertFalse(res_pol["policy"]["actions"]["rmm_commands"])
        self.assertTrue(res_pol["policy"]["actions"]["dns_and_certs"])

        # 3. Now ComStore policy save succeeds without Step-Up
        st1, res1 = self.call("POST", "/api/v82/comstore/policies/save", {
            "name": "Test Policy",
            "policy_folder_id": "root",
            "app_ids": ["app-7zip"],
        })
        self.assertEqual(st1, 200, res1)

        # 4. Changing Step-Up policy itself STILL requires Step-Up
        st_pol_still, _ = self.call("POST", "/api/v60/stepup/policy", {"actions": {"rmm_commands": True}})
        self.assertEqual(st_pol_still, 403)

        # 5. Re-enable rmm_commands -> 403 without Step-Up again
        st_re, res_re = self.call(
            "POST",
            "/api/v60/stepup/policy",
            {"actions": {"rmm_commands": True}},
            headers=self._step_up(),
        )
        self.assertEqual(st_re, 200, res_re)
        st2, _ = self.call("POST", "/api/v82/comstore/policies/save", {
            "name": "Test Policy 2",
            "policy_folder_id": "root",
            "app_ids": ["app-7zip"],
        })
        self.assertEqual(st2, 403)


if __name__ == "__main__":
    unittest.main()
