#!/usr/bin/env python3
"""Synthetic unit tests for Phase 25.3 RMM Services, Daemons & Scheduled Tasks Manager."""

from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path

import lannoc_rmm_agent as rmm
import lannoc_rmm_services as rmm_svc


class TestRmmServices(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._td.name)
        st = {
            "agents": {
                "agt_win1": {
                    "agent_id": "agt_win1",
                    "hostname": "WinServer2025",
                    "os": "windows",
                    "device_role": "server",
                    "capabilities": {"remote_exec": True},
                    "revoked": False,
                    "signing_key": "0" * 64,
                },
                "agt_lin1": {
                    "agent_id": "agt_lin1",
                    "hostname": "orangepi-node",
                    "os": "linux",
                    "device_role": "server",
                    "capabilities": {"remote_exec": True},
                    "revoked": False,
                    "signing_key": "1" * 64,
                },
            },
            "commands": {},
            "audit": [],
        }
        rmm._save_state(self.data_dir, st)

    def tearDown(self):
        self._td.cleanup()

    def test_service_name_validation(self):
        for good in ("Spooler", "W32Time", "nginx.service", "postgresql@16-main", "com.stsfin.lannoc-agent"):
            self.assertEqual(rmm_svc.validate_service_name(good), good)
        for bad in ("", "   ", "Spooler; rm -rf /", "nginx | id", "svc$(whoami)", "bad`cmd`", "../etc/passwd"):
            with self.assertRaises(ValueError):
                rmm_svc.validate_service_name(bad)

    def test_watchlist_save_and_group_inheritance(self):
        # Groups are made with the page's own function: a made-up shape hid that no real group could have a watchlist.
        self.assertTrue(rmm.save_asset_group(self.data_dir, {"id": "grp_srv", "name": "All Servers", "role_filter": "server"})["ok"])
        r1 = rmm_svc.save_service_watchlist(self.data_dir, "group", "grp_srv", ["W32Time", "nginx.service"], ["PrintNotify"], actor="tester")
        self.assertTrue(r1["ok"])
        r2 = rmm_svc.save_service_watchlist(self.data_dir, "agent", "agt_win1", "Spooler\nDNS", "Fax", actor="tester")
        self.assertTrue(r2["ok"])
        self.assertIn("Spooler", r2["effective_watched"])
        self.assertIn("W32Time", r2["effective_watched"])
        self.assertIn("PrintNotify", r2["effective_ignored"])
        self.assertIn("Fax", r2["effective_ignored"])
        self.assertFalse(rmm_svc.save_service_watchlist(self.data_dir, "group", "grp_none", ["X"], [])["ok"])

    def test_a_group_keeps_its_watchlist_and_can_be_saved_after_its_file_paths_were_reset(self):
        rmm.save_asset_group(self.data_dir, {"id": "grp_srv", "name": "Servers", "os_filter": "windows"})
        rmm_svc.save_service_watchlist(self.data_dir, "group", "grp_srv", ["W32Time"], [])
        rmm.save_fim_paths(self.data_dir, group_id="grp_srv", paths=[])
        self.assertTrue(rmm.save_asset_group(self.data_dir, {"id": "grp_srv", "name": "Renamed", "os_filter": "windows"})["ok"])
        st = rmm._load_state(self.data_dir)
        self.assertIn("W32Time", rmm_svc.get_effective_service_watchlist(st, "agt_win1")["effective_watched"])
        self.assertNotIn("W32Time", rmm_svc.get_effective_service_watchlist(st, "agt_lin1")["effective_watched"])

    def test_ingest_inventory_and_flow_trigger(self):
        rmm_svc.save_service_watchlist(self.data_dir, "agent", "agt_win1", ["Spooler", "W32Time"], ["Fax"])
        (self.data_dir / "flows.json").write_text(json.dumps({
            "flows": [
                {"id": "fl_1", "name": "Auto-Restart Spooler", "enabled": True, "trigger": "service_down", "service_name": "Spooler", "agent_id": "agt_win1"}
            ]
        }), encoding="utf-8")
        res = rmm_svc.ingest_service_inventory(self.data_dir, "agt_win1", {
            "services": [
                {"name": "Spooler", "display": "Print Spooler", "status": "stopped", "startup": "auto", "pid": 0},
                {"name": "W32Time", "display": "Windows Time", "status": "running", "startup": "auto", "pid": 1234},
            ],
            "tasks": [
                {"name": "NightlyBackup", "path": "\\Custom\\", "status": "ready", "next_run": "2026-12-20T02:00:00Z", "last_run": "2026-12-19T02:00:00Z"}
            ],
        })
        self.assertTrue(res["ok"])
        self.assertEqual(res["services"], 2)
        self.assertEqual(res["tasks"], 1)
        self.assertEqual(res["watched_down"], 1)
        st = rmm._load_state(self.data_dir)
        ag = st["agents"]["agt_win1"]
        self.assertEqual(len(ag["watched_services_down"]), 1)
        self.assertEqual(ag["watched_services_down"][0]["service"], "Spooler")
        self.assertTrue(any(a.get("kind") == "service_down_flow" for a in (ag.get("alerts") or [])))

    def test_queue_service_operations_and_injection_block(self):
        r_list = rmm_svc.queue_service_operation(self.data_dir, "agt_win1", "list", actor="tester")
        self.assertTrue(r_list["ok"])
        r_rst = rmm_svc.queue_service_operation(self.data_dir, "agt_lin1", "restart", service_name="nginx.service", actor="tester")
        self.assertTrue(r_rst["ok"])
        r_bad = rmm_svc.queue_service_operation(self.data_dir, "agt_win1", "restart", service_name="Spooler; calc.exe", actor="tester")
        self.assertFalse(r_bad["ok"])
        r_bad_act = rmm_svc.queue_service_operation(self.data_dir, "agt_win1", "nuke", service_name="Spooler", actor="tester")
        self.assertFalse(r_bad_act["ok"])


if __name__ == "__main__":
    unittest.main()
