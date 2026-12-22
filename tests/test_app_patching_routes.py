"""Third-party app updates (/api/v62/app-patching/*). Commands are queued in the test's own data folder and never run."""
from __future__ import annotations

import datetime
import json
import time
import unittest

from live_server import LiveServerCase

P = "/api/v62/app-patching/"
TECH_A = "ugrp_syn_patch_a"


class AppPatchingTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "v62_app_patching.json").unlink(missing_ok=True)
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {a: {"agent_id": a, "hostname": a.upper(), "os": "windows", "customer_id": c, "last_seen_ts": now - ago, "capabilities": {"remote_exec": True}}
                            for a, c, ago in (("on-a", "syn-a", 5), ("on-b", "syn-b", 5), ("off-a", "syn-a", 86400))}
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_updates": True, "rmm_update_scheduler": True}})
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def go(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins", step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, P + path, body, headers={"X-LanMap-Rmm-Group": group, **({"X-LanMap-StepUp-Token": self.step} if step else {})})
        return st, json.loads(raw)

    def sent(self) -> list[str]:
        return sorted(c["agent_id"] for c in (self.rmm._load_state(self.d).get("commands") or {}).values())

    def test_only_endpoints_that_are_online_get_the_update(self) -> None:
        st, res = self.go("POST", "run", {"dry_run": False})
        self.assertEqual((st, res["sent"], res["skipped"]), (200, 2, 1), res)
        self.assertEqual(self.sent(), ["on-a", "on-b"])

    def test_a_role_updates_only_its_customers(self) -> None:
        self.assertEqual(self.go("POST", "run", {"dry_run": False}, group=TECH_A)[0], 200)
        self.assertEqual(self.sent(), ["on-a"])
        self.assertEqual(self.go("POST", "policy", {"enabled": True}, group=TECH_A)[0], 403)

    def test_nothing_is_sent_unless_dry_run_is_really_false(self) -> None:
        for body in ({"dry_run": None}, {"dry_run": ""}, {"dry_run": 0}, {"dry_run": "false"}, {"os": "linux"}):
            st, res = self.go("POST", "run", body)
            self.assertEqual((st, res.get("dry_run")), (200, True), body)
        self.assertEqual(self.sent(), [])

    def test_a_live_run_needs_a_confirmation_and_a_preview_does_not(self) -> None:
        self.assertEqual(self.go("POST", "run", {"dry_run": False}, step=False)[1].get("step_up_required"), True)
        self.assertEqual(self.sent(), [])
        self.assertIn("Google.Chrome", self.go("POST", "run", {"dry_run": True}, step=False)[1]["scripts"]["windows"])

    def test_the_schedule_is_off_until_it_is_switched_on(self) -> None:
        self.assertFalse(self.go("GET", "policy")[1]["enabled"])
        self.go("POST", "run", {"dry_run": False})
        self.assertFalse(self.go("GET", "policy")[1]["enabled"])
        self.assertTrue(self.go("GET", "policy")[1]["last_run_at"])

    def test_a_window_that_cannot_be_read_is_refused(self) -> None:
        for bad in ("whenever", "Xyz 03:00", "Sun 25:00", "03:77"):
            st, res = self.go("POST", "policy", {"maintenance_window": bad})
            self.assertEqual((st, res.get("error_key")), (400, "apErrWindow"), bad)
        for good in ("Sun 03:00", "monday 22:30", "03:15"):
            self.assertEqual(self.go("POST", "policy", {"maintenance_window": good})[0], 200, good)

    def test_the_policy_is_kept_and_a_part_of_it_can_be_changed(self) -> None:
        self.go("POST", "policy", {"enabled": True, "cadence": "daily", "rules": {"vlc": "block"}})
        self.go("POST", "policy", {"maintenance_window": "04:00"})
        pol = self.go("GET", "policy")[1]
        self.assertEqual((pol["enabled"], pol["cadence"], pol["maintenance_window"]), (True, "daily", "04:00"))
        self.assertEqual([a["id"] for a in pol["apps"] if a["rule"] == "block"], ["vlc"])

    def test_the_schedule_runs_once_in_its_window(self) -> None:
        from lannoc_app_patching import evaluate_due_app_patching
        start = datetime.datetime.now() - datetime.timedelta(minutes=1)
        self.go("POST", "policy", {"enabled": True, "cadence": "daily", "maintenance_window": start.strftime("%H:%M")})
        self.assertEqual(evaluate_due_app_patching(self.d)["sent"], 2)
        self.assertIsNone(evaluate_due_app_patching(self.d))
        self.go("POST", "policy", {"enabled": False})
        self.assertIsNone(evaluate_due_app_patching(self.d))

    def test_no_made_up_vulnerability_rating(self) -> None:
        self.assertNotIn("cve", json.dumps(self.go("GET", "policy")[1]).lower())


if __name__ == "__main__":
    unittest.main()
