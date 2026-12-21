#!/usr/bin/env python3
"""Deployment profiles and module switches, Isolate Host & Canary, auto-assign rules, custom probes,
Quick Jobs and the device change timeline (synthetic data)."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_modules as mods
import lannoc_noc_pro as np_mod
import lannoc_policies as pol
import lannoc_security_ops as sec


class TestPhase28ModularAndNocPro(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_281_deployment_profiles_and_flags(self):
        r1 = mods.save_modules_config(self.data_dir, {"profile": "home_lite"})
        self.assertEqual(r1["profile"], "home_lite")
        self.assertTrue(mods.is_module_enabled(self.data_dir, "map"))
        self.assertFalse(mods.is_module_enabled(self.data_dir, "psa_billing"))
        # Custom toggle switches profile to custom while map remains always True
        r2 = mods.save_modules_config(self.data_dir, {"modules": {"rmm": True, "map": False}})
        self.assertEqual(r2["profile"], "custom")
        self.assertTrue(r2["modules"]["rmm"])
        self.assertTrue(r2["modules"]["map"])

    def test_282_isolate_host_and_canary_trip(self):
        i_win, ps = sec.build_isolate_host_script("windows", True, "192.168.50.5", 8080)
        self.assertEqual(i_win, "powershell")
        self.assertIn("Z9_Isolate_AllowServer", ps)
        i_lin, sh = sec.build_isolate_host_script("linux", True, "192.168.50.5", 8080)
        self.assertEqual(i_lin, "bash")
        self.assertIn("Z9_ISOLATE", sh)
        bad_i, _ = sec.build_isolate_host_script("linux", True, "bad;rm -rf /", 8080)
        self.assertIsNone(bad_i)
        ev = sec.record_canary_trip(self.data_dir, "ag1", "pc-01", "C:\\Users\\Public\\Documents\\.z9_canary\\00.docx", auto_isolated=True)
        self.assertTrue(ev["ok"])
        st = sec.get_security_ops_status(self.data_dir, "ag1")
        self.assertTrue(st["isolation"]["isolated"])

    def test_283_rule_based_auto_assignment(self):
        pf = pol.save_policy_folder(self.data_dir, {"name": "SQL Servers", "overrides": {"watched_services": ["MSSQLSERVER"]}})
        pf_id = pf["folder"]["id"]
        np_mod.save_auto_rule(self.data_dir, {
            "name": "Auto-Tag SQL Windows Servers",
            "conditions": [{"field": "os", "op": "contains", "value": "Windows"}, {"field": "service", "op": "contains", "value": "mssql"}],
            "target_policy_folder_id": pf_id,
        })
        res = np_mod.evaluate_auto_rules_for_agent(self.data_dir, {
            "agent_id": "srv1", "os": "Windows Server 2025", "last_telemetry": {"services": [{"name": "MSSQLSERVER"}]},
        })
        self.assertEqual(len(res["matched_rules"]), 1)
        self.assertEqual(res["assigned_policy"], pf_id)
        self.assertEqual(pol.get_effective_policy_for_agent(self.data_dir, "srv1")["folder_id"], pf_id)

    def test_284_sustained_duration_probe_anti_flapping(self):
        p = np_mod.save_custom_probe(self.data_dir, {
            "name": "UPS Load", "host": "192.168.50.2", "oid": "1.3.6.1.2.1.33.1.4.4.1.5",
            "warn_threshold": 80, "crit_threshold": 95, "sustained_min": 5,
        })
        pid = p["probe"]["id"]
        # Spike at t=1000 -> pending_breach (not yet flapping!)
        e1 = np_mod.evaluate_sustained_probe(self.data_dir, pid, 98.0, now_epoch=1000.0)
        self.assertEqual(e1["probe"]["state"], "pending_breach")
        # Still high at t=1000 + 360s (6 min >= 5 min) -> critical!
        e2 = np_mod.evaluate_sustained_probe(self.data_dir, pid, 98.0, now_epoch=1360.0)
        self.assertEqual(e2["probe"]["state"], "critical")
        # Drops back to 40 -> ok & resets breach timer
        e3 = np_mod.evaluate_sustained_probe(self.data_dir, pid, 40.0, now_epoch=1420.0)
        self.assertEqual(e3["probe"]["state"], "ok")

    def test_285_quick_jobs_offline_queue_and_flush(self):
        dispatched = []
        j = np_mod.create_quick_job(
            self.data_dir, "Flush DNS", "ipconfig /flushdns", "powershell",
            ["online1", "laptop_off"],
            {"online1": {"hostname": "pc-on", "online": True}, "laptop_off": {"hostname": "lap-off", "online": False}},
            queue_offline=True,
            dispatch_fn=lambda a, s, sh: (dispatched.append(a) or {"ok": True, "command_id": f"c_{a}"}),
        )
        self.assertTrue(j["ok"])
        self.assertEqual(j["job"]["counts"]["running"], 1)
        self.assertEqual(j["job"]["counts"]["queued_offline"], 1)
        # Offline laptop wakes up and checks in -> auto-flushed!
        flushed = np_mod.flush_offline_quick_jobs(
            self.data_dir, "laptop_off",
            dispatch_fn=lambda a, s, sh: (dispatched.append(a) or {"ok": True, "command_id": f"c_{a}"}),
        )
        self.assertEqual(flushed, 1)
        self.assertEqual(dispatched, ["online1", "laptop_off"])

    def test_286_device_audit_diff_history(self):
        d0 = sec.record_device_snapshot_and_diff(self.data_dir, "ag1", "ws-01", {"ram_gb": 16, "av_status": "Protected", "ip": "192.168.50.10"})
        self.assertEqual(d0, [])  # Initial baseline creates no diff noise
        d1 = sec.record_device_snapshot_and_diff(self.data_dir, "ag1", "ws-01", {"ram_gb": 16, "av_status": "Protected", "ip": "192.168.50.10"})
        self.assertEqual(d1, [])  # Unchanged check-in creates zero noise
        d2 = sec.record_device_snapshot_and_diff(self.data_dir, "ag1", "ws-01", {"ram_gb": 32, "av_status": "Disabled", "ip": "192.168.50.10"})
        self.assertEqual(len(d2), 2)
        fields = {x["field"] for x in d2}
        self.assertEqual(fields, {"ram_gb", "av_status"})


if __name__ == "__main__":
    unittest.main()
