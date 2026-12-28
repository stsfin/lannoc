"""Live HTTP tests for per-action-category Step-Up confirmation policy."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from pathlib import Path

import z9_rmm_agent as rmm
from z9_stepup_policy import STEPUP_ACTIONS, routes_without_stepup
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

    def _switch(self, **groups: bool) -> None:
        st, res = self.call("POST", "/api/v60/stepup/policy", {"actions": groups}, headers=self._step_up())
        self.assertEqual(st, 200, res)

    def _asks(self, path: str, body: dict) -> bool:
        return bool(self.call("POST", path, body)[1].get("step_up_required"))

    def test_each_switch_reaches_its_routes_and_nothing_else(self) -> None:
        bodies = {
            "/api/v56/rmm-agent/bulk-action": {"action": "script", "agent_ids": ["none"]},
            "/api/v56/rmm-agent/schedules/run-now": None,  # asks only for a schedule that exists
            "/api/v52/switch/port-action": None,  # asks only for a switch with a saved sign-in
            "/api/backups/offsite-restore": None,  # opens the file first
            "/api/v87/dns/push": {"domain": "none.test", "confirm": True},
        }
        for group, paths in STEPUP_ACTIONS.items():
            for path in sorted(paths):
                body = bodies.get(path, {"enabled": True, "dry_run": False, "agent_id": "none"})
                if body is None or path in ("/api/v62/app-patching/run",):
                    continue
                with self.subTest(path=path):
                    self.assertTrue(self._asks(path, body), "asks while the group is on")
            self._switch(**{group: False})
            self.assertEqual(routes_without_stepup(self.d), sorted(paths))
            st, methods = self.call("GET", "/api/v56/rmm-agent/step-up/methods")
            self.assertEqual(methods["not_asked"], sorted(paths))
            for path in sorted(paths):
                body = bodies.get(path, {"agent_id": "none"})
                if body is not None and path not in ("/api/v62/ca/init", "/api/v82/patch-enterprise/evaluate-now"):
                    with self.subTest(path=path):
                        self.assertFalse(self._asks(path, body), "asks although the group is off")
            self._switch(**{group: True})

    def test_what_is_not_named_on_the_card_always_asks(self) -> None:
        self._switch(**{group: False for group in STEPUP_ACTIONS})
        for path, body in (
            ("/api/v56/rmm-agent/rd/start", {}), ("/api/v56/rmm-agent/pty/start", {}), ("/api/v56/rmm-agent/fs/start", {}),
            ("/api/v56/rmm-agent/reboot", {"agent_id": "none"}), ("/api/v56/rmm-agent/bulk-action", {"action": "reboot", "agent_ids": ["none"]}),
            ("/api/v56/rmm-agent/ops/escrow-key", {"agent_id": "none"}), ("/api/v56/rmm-agent/ops/safe-mode", {"action": "enter"}),
            ("/api/v56/rmm-agent/ops/isolate", {"agent_id": "none"}), ("/api/v59/macos/filevault/reveal", {"agent_id": "none"}),
            ("/api/v59/macos/filevault/enable", {"agent_id": "none"}),
            ("/api/v60/stepup/policy", {"actions": {"rmm_commands": True}}), ("/api/v60/stepup/passkeys/delete", {"id": "x"}),
        ):
            with self.subTest(path=path):
                self.assertTrue(self._asks(path, body))

    def test_every_listed_route_exists(self) -> None:
        listed = {line.split()[1] for line in (Path(__file__).parent / "route_inventory.txt").read_text(encoding="utf-8").splitlines() if line.startswith("POST ")}
        self.assertEqual(set().union(*STEPUP_ACTIONS.values()) - listed, set())


if __name__ == "__main__":
    unittest.main()
