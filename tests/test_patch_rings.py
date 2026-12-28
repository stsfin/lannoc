"""End-to-end synthetic tests for Canary Patch Rings (real pilot dispatch, command/health gating, halt alerts, and production promotion)."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import time
import unittest

from live_server import LiveServerCase


class CanaryPatchRingsTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "rmm_patch_rings.json").unlink(missing_ok=True)
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {
                "pilot-1": {
                    "agent_id": "pilot-1", "hostname": "PILOT-WIN-1", "os": "windows",
                    "last_seen_ts": now - 5, "capabilities": {"remote_exec": True},
                    "telemetry": {"available_updates": [{"id": "KB5001", "title": "Security Update"}]},
                },
                "prod-1": {
                    "agent_id": "prod-1", "hostname": "PROD-WIN-1", "os": "windows",
                    "last_seen_ts": now - 5, "capabilities": {"remote_exec": True},
                    "telemetry": {"available_updates": [{"id": "KB5001", "title": "Security Update"}]},
                },
                "prod-off": {
                    "agent_id": "prod-off", "hostname": "PROD-OFF", "os": "windows",
                    "last_seen_ts": now - 86400, "capabilities": {"remote_exec": True},
                },
            }
            st["asset_groups"] = [
                {"id": "grp_pilot", "name": "Pilot Ring", "agent_ids": ["pilot-1"]},
                {"id": "grp_prod", "name": "Prod Ring", "agent_ids": ["prod-1", "prod-off"]},
            ]
            rmm._save_state(self.d, st)
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def _hdrs(self, step: bool = True) -> dict[str, str]:
        return {"X-LanMap-StepUp-Token": self.step} if step else {}

    def test_pilot_dispatch_clean_soak_auto_promotes_and_patches_production(self) -> None:
        import z9_patch_rings as pr

        # Step-up required to start a rollout
        st_no, raw_no, _ = self.raw("POST", "/api/v56/rmm-agent/patch-rings/save", {
            "name": "Monthly OS", "pilot_group_id": "grp_pilot", "prod_group_id": "grp_prod", "patch_type": "os", "soak_hours": 1,
        })
        self.assertEqual(st_no, 403, raw_no)
        self.assertTrue(json.loads(raw_no).get("step_up_required"))

        # Start rollout with step-up: pilot-1 receives OS update command, prod-1 does NOT yet
        st, raw, _ = self.raw("POST", "/api/v56/rmm-agent/patch-rings/save", {
            "name": "Monthly OS", "pilot_group_id": "grp_pilot", "prod_group_id": "grp_prod", "patch_type": "os", "soak_hours": 1,
        }, headers=self._hdrs())
        self.assertEqual(st, 200, raw)
        roll = json.loads(raw)["rollout"]
        self.assertEqual(roll["pilot_dispatch"]["sent_agents"], ["pilot-1"])
        self.assertEqual(len(roll["pilot_dispatch"]["command_ids"]), 1)
        self.assertEqual(roll["prod_dispatch"]["sent_agents"], [])

        # While pilot command is still running, even after soak_until, it must NOT auto-promote yet
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
        ev_wait = pr.evaluate_due_patch_rings(self.d, now=future)
        self.assertEqual(ev_wait, [])

        # Mark pilot command succeeded (exit_code=0)
        cid = roll["pilot_dispatch"]["command_ids"][0]
        with self.rmm._STATE_LOCK:
            st_db = self.rmm._load_state(self.d)
            st_db["commands"][cid]["status"] = "completed"
            st_db["commands"][cid]["exit_code"] = 0
            self.rmm._save_state(self.d, st_db)

        # Evaluate after soak window: auto-promotes AND dispatches to prod-1 (skipping offline prod-off)
        alerts_fired = []
        changed = pr.evaluate_due_patch_rings(self.d, notify_fn=lambda *a: alerts_fired.append(a), now=future)
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["status"], "promoted")
        self.assertEqual(changed[0]["prod_dispatch"]["sent_agents"], ["prod-1"])
        self.assertEqual(changed[0]["prod_dispatch"]["skipped"], 1)
        self.assertEqual(alerts_fired, [])

    def test_failed_pilot_command_halts_rollout_and_fires_alert(self) -> None:
        import z9_patch_rings as pr

        st, raw, _ = self.raw("POST", "/api/v56/rmm-agent/patch-rings/save", {
            "name": "Bad Patch", "pilot_group_id": "grp_pilot", "prod_group_id": "grp_prod", "patch_type": "os", "soak_hours": 1,
        }, headers=self._hdrs())
        self.assertEqual(st, 200, raw)
        roll = json.loads(raw)["rollout"]
        cid = roll["pilot_dispatch"]["command_ids"][0]

        # Simulate pilot update command failing with exit_code=1
        with self.rmm._STATE_LOCK:
            st_db = self.rmm._load_state(self.d)
            st_db["commands"][cid]["status"] = "failed"
            st_db["commands"][cid]["exit_code"] = 1
            self.rmm._save_state(self.d, st_db)

        alerts_fired = []
        changed = pr.evaluate_due_patch_rings(self.d, notify_fn=lambda *a: alerts_fired.append(a))
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["status"], "halted")
        self.assertEqual(changed[0]["prod_dispatch"]["sent_agents"], [], "Production must NOT be patched on pilot failure")
        self.assertEqual(len(alerts_fired), 1)
        self.assertEqual(alerts_fired[0][0], "patch_ring_halted")


if __name__ == "__main__":
    unittest.main()
