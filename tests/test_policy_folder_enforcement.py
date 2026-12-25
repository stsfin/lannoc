"""Synthetic bidirectional tests for Policy Folder alert thresholds, patch schedule, tray name, and single-endpoint assignment."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import live_server
import lannoc_policies as pol
import lannoc_rmm_agent as rmm


class TestPolicyFolderEnforcement(unittest.TestCase):
    def test_inherited_thresholds_tray_name_and_patch_schedule(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            # Parent folder sets tray name + patch schedule
            p1 = pol.save_policy_folder(dd, {
                "name": "Acme Base",
                "overrides": {
                    "tray_brand_name": "Acme IT Desk",
                    "patch_schedule": {"enabled": True, "day_of_week": "sat", "hour_utc": 2, "auto_reboot": True},
                    "alert_thresholds": {"cpu_pct": 85, "mem_pct": 90, "disk_pct": 80},
                },
            })
            self.assertTrue(p1["ok"])
            parent_id = p1["folder"]["id"]

            # Child folder overrides cpu_pct to 75, inherits tray_brand_name & patch_schedule
            p2 = pol.save_policy_folder(dd, {
                "name": "Acme Servers",
                "parent_id": parent_id,
                "overrides": {"alert_thresholds": {"cpu_pct": 75}},
            })
            self.assertTrue(p2["ok"])
            child_id = p2["folder"]["id"]

            # Assign single agent
            asg = pol.assign_agent_policy(dd, "agt_srv1", child_id)
            self.assertTrue(asg["ok"])
            self.assertEqual(asg["effective"]["tray_brand_name"], "Acme IT Desk")
            self.assertEqual(asg["effective"]["patch_schedule"]["day_of_week"], "sat")
            self.assertEqual(asg["effective"]["alert_thresholds"]["cpu_pct"], 75)
            self.assertEqual(asg["effective"]["alert_thresholds"]["disk_pct"], 80)

            # Evaluate breaches: high CPU + high disk triggers 2 breaches
            ev_bad = pol.evaluate_policy_thresholds(dd, {
                "agent_id": "agt_srv1",
                "telemetry": {"cpu_pct": 82.0, "mem_pct": 50.0, "disks": [{"mount": "/", "used_pct": 88.0}]},
            })
            metrics = {b["metric"] for b in ev_bad["breaches"]}
            self.assertEqual(metrics, {"cpu_pct", "disk_pct"})

            # Below threshold -> zero breaches
            ev_ok = pol.evaluate_policy_thresholds(dd, {
                "agent_id": "agt_srv1",
                "telemetry": {"cpu_pct": 40.0, "mem_pct": 50.0, "disks": [{"mount": "/", "used_pct": 50.0}]},
            })
            self.assertEqual(ev_ok["breaches"], [])

            # Bidirectional: unassign -> falls back to defaults (cpu_pct=95, no breach at 82%)
            un = pol.assign_agent_policy(dd, "agt_srv1", "")
            self.assertTrue(un["ok"])
            ev_def = pol.evaluate_policy_thresholds(dd, {
                "agent_id": "agt_srv1",
                "telemetry": {"cpu_pct": 82.0, "mem_pct": 50.0, "disks": []},
            })
            self.assertEqual(ev_def["breaches"], [])


class TestPolicyFolderHeartbeatLive(live_server.LiveServerCase):
    def test_heartbeat_delivers_folder_tray_name_and_thresholds(self) -> None:
        tok = rmm.create_enrollment_token(self.d)["token"]
        enr = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": "pol-host", "os": "windows"})
        self.assertTrue(enr["ok"])
        aid = enr["agent_id"]
        atoken = enr["agent_token"]

        st_f, pf = self.call("POST", "/api/v56/policies/save", {
            "name": "VIP Policy",
            "overrides": {
                "tray_brand_name": "VIP Support Tray",
                "patch_schedule": {"enabled": True, "day_of_week": "wed", "hour_utc": 4},
                "alert_thresholds": {"cpu_pct": 70},
            },
        })
        self.assertEqual(st_f, 200)
        fid = pf["folder"]["id"]

        st_a, _ = self.call("POST", "/api/v56/policies/assign", {"agent_id": aid, "folder_id": fid})
        self.assertEqual(st_a, 200)

        hb = rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": 85.0, "mem_pct": 40.0})
        self.assertTrue(hb["ok"])
        self.assertEqual(hb["windows_tray"].get("brand_name"), "VIP Support Tray")
        self.assertEqual(hb["policy"]["folder_id"], fid)
        self.assertEqual(hb["policy"]["patch_schedule"]["day_of_week"], "wed")
        self.assertEqual(hb["policy"]["alert_thresholds"]["cpu_pct"], 70)


if __name__ == "__main__":
    unittest.main()
