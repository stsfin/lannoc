"""Synthetic bidirectional tests for Policy Folder alert thresholds, patch schedule, tray name, and single-endpoint assignment."""
from __future__ import annotations

import tempfile
import unittest
from unittest import mock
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
        self.assertEqual(hb["windows_tray"]["theme"]["brand_name"], "VIP Support Tray")  # where the tray looks for it
        self.assertEqual(hb["policy"]["folder_id"], fid)
        self.assertEqual(hb["policy"]["patch_schedule"]["day_of_week"], "wed")
        self.assertEqual(hb["policy"]["alert_thresholds"]["cpu_pct"], 70)

    def test_a_crossed_limit_is_one_alert_until_it_is_over(self) -> None:
        tok = rmm.create_enrollment_token(self.d)["token"]
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": "syn-limits", "os": "linux"})["agent_id"]
        t = [1_800_000_000.0]

        def check_in(cpu: float, disk: float, later: float = 30) -> list[str]:
            t[0] += later
            with mock.patch("time.time", lambda: t[0]):
                rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": cpu, "disks": [{"mount": "/", "used_pct": disk}]})
            ag = rmm._load_state(self.d)["agents"][aid]
            return sorted(a["title_params"]["what"] for a in ag["alerts"] if a.get("title_key") == "polLimitTitle")

        self.assertEqual(check_in(99, 99), [])  # no folder: nobody has set a limit
        self.assertEqual(check_in(99, 99, 600), [])
        _, pf = self.call("POST", "/api/v56/policies/save", {"name": "Syn", "overrides": {"alert_thresholds": {"cpu_pct": 70, "disk_pct": 80}}})
        self.call("POST", "/api/v56/policies/assign", {"agent_id": aid, "folder_id": pf["folder"]["id"]})
        self.assertEqual(check_in(85, 50), [])  # busy for a moment
        self.assertEqual(check_in(20, 50), [])
        self.assertEqual(check_in(85, 81), ["/"])
        self.assertEqual(check_in(85, 81, 299), ["/"])
        self.assertEqual(check_in(85, 81), ["/", "CPU"])
        ids = {a["id"] for a in rmm._load_state(self.d)["agents"][aid]["alerts"]}
        events = [e for e in rmm.wait_rmm_events(0, 0) if e.get("kind") == "policy_threshold" or e.get("type") == "policy_threshold"]
        self.assertEqual(check_in(90, 79), ["/", "CPU"])  # just under the limit: still the same alerts
        self.assertEqual({a["id"] for a in rmm._load_state(self.d)["agents"][aid]["alerts"]}, ids)
        self.assertEqual(len(events), 2)
        rmm.clear_agent_alert(self.d, aid)  # cleared by hand: does not come back while it stays over
        self.assertEqual(check_in(90, 85), [])
        self.assertEqual(check_in(20, 50), [])
        self.assertEqual(check_in(20, 85), ["/"])  # over it once more
        self.assertEqual(check_in(20, 77.9), [])

    def test_a_broken_policy_file_does_not_stop_the_check_in(self) -> None:
        tok = rmm.create_enrollment_token(self.d)["token"]
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": "syn-broken", "os": "linux"})["agent_id"]
        with mock.patch("lannoc_policies.evaluate_policy_thresholds", side_effect=ValueError("syn")):
            self.assertTrue(rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": 5})["ok"])


if __name__ == "__main__":
    unittest.main()
