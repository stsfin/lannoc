#!/usr/bin/env python3
"""Fleet operations: tray theme, RD privacy, maintenance windows, canary patch rings, log tail,
admin drift, TLS radar and Docker/Podman fleet (synthetic data)."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import z9_maintenance as mw
import z9_patch_rings as pr
import z9_rmm_agent as rmm
import z9_endpoint_containers
import z9_endpoint_logs
import z9_local_admins
import z9_tls_radar as tls
import z9_wan_speedtest as wan


class TestPhase25Wave2(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    # 25.7 — White-Label Windows Tray Theme
    def test_257_tray_theme_sanitize_and_save(self):
        res = rmm.save_update_policy(self.data_dir, {
            "win_tray_theme": {
                "brand_name": "Acme MSP Support",
                "subtitle": "24/7 Helpdesk",
                "palette": "emerald",
                "bg_color": "#06201a",
                "accent_color": "not-a-color",
                "logo_url": "javascript:alert(1)",
                "custom_links": [
                    {"label": "Portal", "url": "https://support.example.com"},
                    {"label": "Bad", "url": "javascript:void(0)"},
                ],
            }
        })
        self.assertTrue(res["ok"])
        pol = rmm.get_update_policy(self.data_dir)["policy"]
        th = pol["win_tray_theme"]
        self.assertEqual(th["brand_name"], "Acme MSP Support")
        self.assertEqual(th["accent_color"], "#10b981")  # invalid color fell back to emerald palette
        self.assertEqual(th["logo_url"], "")  # XSS protocol stripped
        self.assertEqual(len(th["custom_links"]), 1)
        self.assertEqual(th["custom_links"][0]["url"], "https://support.example.com")

    # 25.8 — RD Privacy Curtain & WTS Multi-Session
    def test_258_rd_privacy_and_wts_sessions(self):
        sid = "rd_test_258"
        with rmm._RD_LOCK:
            rmm._RD_SESSIONS[sid] = {
                "session_id": sid, "agent_id": "ag1", "status": "active",
                "require_consent": False, "width": 1920, "height": 1080,
                "frame_seq": 0, "frame_b64": "", "inputs": [], "stop": False,
                "created_ts": 1000.0, "updated_ts": 1000.0,
            }
        try:
            r1 = rmm.rd_operator_input(sid, {"type": "privacy", "enabled": True})
            self.assertTrue(r1["ok"])
            r2 = rmm.rd_operator_input(sid, {"type": "session", "wts_session_id": 2})
            self.assertTrue(r2["ok"])
            sync = rmm.rd_agent_sync(self.data_dir, "ag1", {
                "session_id": sid,
                "privacy_curtain": True,
                "active_wts_session": 2,
                "wts_sessions": [
                    {"id": 1, "user": "alice", "state": "Active", "active": True},
                    {"id": 2, "user": "bob", "state": "Disconnected", "active": False},
                ],
            })
            self.assertTrue(sync["ok"])
            self.assertEqual([i["type"] for i in sync["inputs"]], ["privacy", "session"])
            poll = rmm.rd_operator_poll(sid)
            self.assertTrue(poll["privacy_curtain"])
            self.assertEqual(poll["active_wts_session"], 2)
            self.assertEqual(len(poll["wts_sessions"]), 2)
        finally:
            with rmm._RD_LOCK:
                rmm._RD_SESSIONS.pop(sid, None)

    # 25.9 — Maintenance Windows & Alert Silencing
    def test_259_maintenance_windows(self):
        now = datetime(2026, 6, 7, 2, 30, tzinfo=timezone.utc)  # Sunday 02:30 UTC (weekday=6)
        r = mw.save_window(self.data_dir, {
            "name": "Sunday Patching",
            "scope_type": "customer",
            "scope_id": "acme",
            "recurrence": "weekly",
            "weekdays": [6],
            "start_time": "02:00",
            "duration_min": 120,
            "mute_alerts": True,
            "show_status_banner": True,
            "banner_message": "Routine server maintenance",
        })
        self.assertTrue(r["ok"])
        self.assertTrue(mw.is_window_active(r["window"], now=now))
        self.assertIsNotNone(mw.is_endpoint_in_maintenance(self.data_dir, {"customer": "acme"}, now=now))
        self.assertIsNone(mw.is_endpoint_in_maintenance(self.data_dir, {"customer": "other"}, now=now))
        # Outside window
        later = datetime(2026, 6, 7, 5, 0, tzinfo=timezone.utc)
        self.assertIsNone(mw.is_endpoint_in_maintenance(self.data_dir, {"customer": "acme"}, now=later))

    # 25.10 — Canary / Patch-Ring Rollouts
    def test_2510_canary_patch_rings(self):
        t0 = datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)
        c = pr.create_rollout(self.data_dir, {
            "name": "June Security Rollout",
            "pilot_group_id": "pilot",
            "prod_group_id": "prod",
            "soak_hours": 24,
            "auto_promote": True,
        }, now=t0)
        self.assertTrue(c["ok"])
        rid = c["rollout"]["id"]
        # Unhealthy pilot -> auto-halts
        bad_agents = [{"agent_id": "a1", "hostname": "pilot-1", "groups": ["pilot"], "watched_services_down": [{"service": "spooler", "status": "stopped"}]}]
        ev1 = pr.evaluate_rollout_health(self.data_dir, rid, bad_agents, now=t0 + timedelta(hours=2))
        self.assertEqual(ev1["rollout"]["status"], "halted")
        # A pilot that got no update has tested nothing: it waits for a person (test_patch_rings.py has the one that did)
        c2 = pr.create_rollout(self.data_dir, {"name": "Clean Rollout", "pilot_group_id": "pilot", "prod_group_id": "prod", "soak_hours": 24}, now=t0)
        good_agents = [{"agent_id": "a1", "hostname": "pilot-1", "groups": ["pilot"], "online": True, "telemetry": {}}]
        ev2 = pr.evaluate_rollout_health(self.data_dir, c2["rollout"]["id"], good_agents, now=t0 + timedelta(hours=25))
        self.assertEqual((ev2["rollout"]["status"], ev2["rollout"]["halted_reason_key"]), ("halted", "ringHaltNoPilot"))
        self.assertEqual(pr.promote_rollout(self.data_dir, c2["rollout"]["id"])["rollout"]["status"], "promoted")

    # 25.11 — Live Event Viewer & journalctl + Ollama AI Explain
    def test_2511_logs_and_ai_explain(self):
        interp, script = z9_endpoint_logs.build_log_tail_script("windows", channel="System", level="error", lines=30)
        self.assertEqual(interp, "powershell")
        self.assertIn("Get-WinEvent", script)
        interp2, script2 = z9_endpoint_logs.build_log_tail_script("linux", unit="nginx.service", level="warning", lines=40)
        self.assertEqual(interp2, "bash")
        self.assertIn("journalctl", script2)
        z9_endpoint_logs.store_log_snapshot(self.data_dir, "ag1", "System", [{"ts": "2026-06-01T00:00:00Z", "level": "Error", "source": "NTFS", "id": 55, "message": "Disk bad block detected"}])
        snap = z9_endpoint_logs.get_log_snapshot(self.data_dir, "ag1")["snapshot"]
        self.assertEqual(len(snap["entries"]), 1)
        ex = z9_endpoint_logs.explain_log_entry_ai(snap["entries"][0])
        self.assertTrue(ex["ok"])
        self.assertIn("S.M.A.R.T.", ex["explanation"])

    # 25.12 — Local Admin / sudo Drift & Account Actions
    def test_2512_admin_drift_and_actions(self):
        ag_base = {"agent_id": "ag1", "hostname": "srv-01", "local_admins": ["Administrator"]}
        r1 = z9_local_admins.check_admin_drift(self.data_dir, ag_base)
        self.assertFalse(r1["drift"])
        ag_drift = {"agent_id": "ag1", "hostname": "srv-01", "local_admins": ["Administrator", "rogue_admin"]}
        r2 = z9_local_admins.check_admin_drift(self.data_dir, ag_drift)
        self.assertTrue(r2["drift"])
        self.assertEqual(r2["added"], ["rogue_admin"])
        z9_local_admins.accept_admin_baseline(self.data_dir, ag_drift)
        r3 = z9_local_admins.get_admin_drift_status(self.data_dir, ag_drift)
        self.assertFalse(r3["drift"])
        # Account action validation
        interp, _ = z9_local_admins.build_account_action_script("windows", "disable", "rogue_admin")
        self.assertEqual(interp, "powershell")
        bad_interp, _ = z9_local_admins.build_account_action_script("linux", "disable", "bad;rm -rf /")
        self.assertIsNone(bad_interp)

    # 25.13 — TLS Certificate Expiry Radar
    def test_2513_tls_radar(self):
        self.assertEqual(tls.classify_expiry(-2), "expired")
        self.assertEqual(tls.classify_expiry(5), "critical")
        self.assertEqual(tls.classify_expiry(12), "urgent")
        self.assertEqual(tls.classify_expiry(25), "warning")
        self.assertEqual(tls.classify_expiry(90), "ok")
        (self.data_dir / "topology.json").write_text(json.dumps({
            "nodes": [{"ip": "192.168.50.10", "label": "Proxmox", "open_ports": [8006, 22]}]
        }), encoding="utf-8")
        tls.add_target(self.data_dir, "example.com", 443, "Public Site")
        res = tls.scan_all_targets(self.data_dir, probe_fn=lambda h, p: {
            "ok": True, "host": h, "port": p, "subject_cn": h, "issuer_cn": "Let's Encrypt",
            "days_left": 10 if p == 443 else 180, "severity": tls.classify_expiry(10 if p == 443 else 180),
            "sha256": "abc123",
        })
        self.assertEqual(len(res["targets"]), 2)
        self.assertEqual(res["expiring_count"], 1)

    # 25.14 — Unified Docker / Podman Fleet View
    def test_2514_docker_podman_fleet(self):
        z9_endpoint_containers.store_container_snapshot(self.data_dir, "ag1", "docker", [
            {"id": "c1", "name": "nginx", "image": "nginx:1.27", "status": "Up 3 days", "state": "running", "cpu": "0.5%", "mem": "32MiB"},
            {"id": "c2", "name": "worker", "image": "app:latest", "status": "Restarting (1) 5s ago", "state": "restarting", "restart_count": 5},
        ])
        fleet = z9_endpoint_containers.get_fleet_containers(self.data_dir, {"ag1": {"hostname": "docker-01"}})
        self.assertEqual(fleet["total"], 2)
        self.assertEqual(fleet["running"], 1)
        self.assertEqual(fleet["restart_loops"], 1)
        interp, cmd = z9_endpoint_containers.build_container_op_script("linux", "pull_update", "c1")
        self.assertEqual(interp, "bash")
        self.assertIn('pull "$IMG"', cmd)

    # 25.16 — Technician <-> End-User Live Support Chat
    def test_2516_live_support_chat(self):
        sid = "rd_chat_2516"
        with rmm._RD_LOCK:
            rmm._RD_SESSIONS[sid] = {
                "session_id": sid, "agent_id": "ag1", "status": "active",
                "require_consent": False, "width": 1280, "height": 720,
                "frame_seq": 0, "frame_b64": "", "inputs": [], "stop": False,
                "created_ts": 1000.0, "updated_ts": 1000.0,
            }
        try:
            r1 = rmm.rd_send_chat(self.data_dir, sid, "tech", "Jonne", "Hello! Restarting print spooler now.")
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["chat_seq"], 1)
            # Endpoint sync receives the chat trigger input to pop up native window
            sync = rmm.rd_agent_sync(self.data_dir, "ag1", {"session_id": sid})
            self.assertEqual([i["type"] for i in sync["inputs"]], ["chat"])
            # User replies from endpoint popup
            r2 = rmm.rd_send_chat(self.data_dir, sid, "user", "Alice", "Thanks, go ahead!", agent_id="ag1")
            self.assertTrue(r2["ok"])
            self.assertEqual(r2["chat_seq"], 2)
            # Wrong agent cannot post to another agent's session
            bad = rmm.rd_send_chat(self.data_dir, sid, "user", "Eve", "Spoof", agent_id="ag_other")
            self.assertFalse(bad["ok"])
            # Incremental poll works & operator poll includes messages
            inc = rmm.rd_get_chat(sid, since_seq=1, agent_id="ag1")
            self.assertEqual(len(inc["messages"]), 1)
            self.assertEqual(inc["messages"][0]["text"], "Thanks, go ahead!")
            poll = rmm.rd_operator_poll(sid)
            self.assertEqual(poll["chat_seq"], 2)
            self.assertEqual(len(poll["chat_messages"]), 2)
        finally:
            with rmm._RD_LOCK:
                rmm._RD_SESSIONS.pop(sid, None)

    # 25.17 — Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker
    def test_2517_wan_speedtest_and_sla(self):
        self.assertEqual(wan.grade_bufferbloat(3.0), "A+")
        self.assertEqual(wan.grade_bufferbloat(12.0), "A")
        self.assertEqual(wan.grade_bufferbloat(25.0), "B")
        self.assertEqual(wan.grade_bufferbloat(55.0), "C")
        self.assertEqual(wan.grade_bufferbloat(120.0), "D")
        self.assertEqual(wan.grade_bufferbloat(220.0), "F")
        wan.save_config(self.data_dir, {
            "enabled": True, "interval_hours": 6, "isp_name": "Fiber 1G",
            "contracted_down_mbps": 1000.0, "contracted_up_mbps": 500.0, "sla_min_pct": 80.0,
        })
        r1 = wan.run_speedtest(self.data_dir, probe_fn=lambda: {
            "ok": True, "down_mbps": 920.0, "up_mbps": 460.0, "idle_ms": 8.0, "loaded_ms": 14.0, "jitter_ms": 1.2,
        })
        self.assertTrue(r1["ok"])
        self.assertTrue(r1["result"]["sla_ok"])
        self.assertEqual(r1["result"]["grade"], "A")
        r2 = wan.run_speedtest(self.data_dir, probe_fn=lambda: {
            "ok": True, "down_mbps": 400.0, "up_mbps": 120.0, "idle_ms": 10.0, "loaded_ms": 95.0, "jitter_ms": 9.5,
        })
        self.assertFalse(r2["result"]["sla_ok"])
        self.assertEqual(r2["result"]["grade"], "D")
        st = wan.get_status(self.data_dir)
        self.assertEqual(st["summary"]["count"], 2)
        self.assertEqual(st["summary"]["sla_compliance_pct"], 50.0)


if __name__ == "__main__":
    unittest.main()
