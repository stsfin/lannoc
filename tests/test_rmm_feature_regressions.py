#!/usr/bin/env python3
"""Regression tests for the 5.20.3 fixes to features added in 5.16–5.20:
executive scorecard with real agents, agent callbacks of the log tail / container / registry tools,
registry hive paths, Quick Job status tracking and ransomware canary detection.

Boots serve_map.py on an ephemeral localhost port with a temporary DATA_DIR and enrolls synthetic agents.
"""

from __future__ import annotations

import _paths  # noqa: F401
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PIN = "fixes-test-pin-5203"


class FeatureFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="lannoc_fix5203_", ignore_cleanup_errors=True)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        serve_map.DATA_DIR = Path(cls._tmp.name)
        # Its own settings file, so the Admin PIN of this test and of others stay apart.
        cls._old_settings = serve_map.SETTINGS_PATH
        serve_map.SETTINGS_PATH = Path(cls._tmp.name) / "settings.json"
        cls.sm = serve_map
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        setup_tok = (Path(cls._tmp.name) / "setup-token.txt").read_text(encoding="utf-8").strip()
        cls.token = ""
        cls.token = cls._call("POST", "/api/auth/setup", {"setupToken": setup_tok, "username": "admin", "password": PIN, "pin": PIN}, auth=False)[1]["token"]
        st, et = cls._call("POST", "/api/v56/rmm-agent/enroll-token", {"label": "fixes", "allow_remote_exec": True, "multi_use": True, "max_uses": 10})
        enroll = et.get("token") or et.get("enroll_token")
        cls.agents: dict[str, dict[str, str]] = {}
        for os_name, hn in (("windows", "WIN-FIX-01"), ("linux", "lnx-fix-02"), ("macos", "mac-fix-03")):
            st, r = cls._call("POST", "/api/v56/rmm-agent/register", {
                "enroll_token": enroll, "hostname": hn, "os": os_name, "os_version": "test", "arch": "x86_64",
                "agent_version": "5.20.3", "allow_remote_exec": True,
            }, auth=False)
            assert r.get("ok"), r
            cls.agents[os_name] = {"id": r["agent_id"], "tok": r["agent_token"]}
            cls._agent(os_name, "/api/v56/rmm-agent/telemetry", {"hostname": hn, "os": os_name, "mem_total_mb": 8192})

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.SETTINGS_PATH = cls._old_settings
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    @classmethod
    def _call(cls, method: str, path: str, body: dict | None = None, auth: bool = True, headers: dict | None = None) -> tuple[int, dict]:
        h = {"Content-Type": "application/json"}
        if auth:
            h["X-Z9-Token"] = cls.token
        h.update(headers or {})
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(cls.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    @classmethod
    def _agent(cls, os_name: str, path: str, body: dict) -> tuple[int, dict]:
        return cls._call("POST", path, body, auth=False, headers={"Authorization": "Bearer " + cls.agents[os_name]["tok"]})

    def _last_command(self, agent_id: str) -> dict:
        data = json.loads((Path(self._tmp.name) / "rmm_agents.json").read_text(encoding="utf-8"))
        cmds = [c for c in (data.get("commands") or {}).values() if c.get("agent_id") == agent_id]
        cmds.sort(key=lambda c: c.get("created_at") or "")
        self.assertTrue(cmds, "no command was queued")
        return cmds[-1]

    # ── 29.5 Executive scorecard ────────────────────────────────────────────
    def test_scorecard_and_overview_work_with_enrolled_agents(self) -> None:
        """Agent last_seen is an ISO string: the scorecard used float() on it and dropped the connection."""
        for path in ("/api/v82/overview", "/api/v82/scorecard"):
            st, r = self._call("GET", path)
            self.assertEqual(st, 200, f"{path}: {r}")
            sc = r.get("scorecard") or {}
            self.assertEqual(sc.get("total_endpoints"), 3)
            self.assertEqual(sc.get("online_endpoints"), 3)
        import z9_fleet_scorecard
        self.assertGreater(z9_fleet_scorecard._epoch_seconds("2026-12-20T17:08:49.619921+00:00"), 1.7e9)
        self.assertGreater(z9_fleet_scorecard._epoch_seconds("2026-12-20T17:08:49Z"), 1.7e9)
        self.assertEqual(z9_fleet_scorecard._epoch_seconds("not a date"), 0.0)
        self.assertEqual(z9_fleet_scorecard._epoch_seconds(1797786602.5), 1797786602.5)

    # ── 25.11 / 25.14 / 27.4 agent callbacks ────────────────────────────────
    def test_callback_scripts_use_the_sdk_and_the_server_key(self) -> None:
        """The scripts read cfg.server_url, which no agent writes, from one hard-coded path."""
        cases = [
            ("windows", "/api/v56/rmm-agent/ops/logs", {"channel": "System"}, "/api/v56/rmm-agent/logs/callback"),
            ("linux", "/api/v56/rmm-agent/ops/logs", {"unit": "sshd.service"}, "/api/v56/rmm-agent/logs/callback"),
            ("macos", "/api/v56/rmm-agent/ops/logs", {}, "/api/v56/rmm-agent/logs/callback"),
            ("windows", "/api/v56/rmm-agent/ops/containers", {"action": "list"}, "/api/v56/rmm-agent/containers/callback"),
            ("linux", "/api/v56/rmm-agent/ops/containers", {"action": "list"}, "/api/v56/rmm-agent/containers/callback"),
            ("macos", "/api/v56/rmm-agent/ops/containers", {"action": "list"}, "/api/v56/rmm-agent/containers/callback"),
            ("windows", "/api/v56/rmm-agent/ops/registry", {"action": "list", "hive": "HKLM", "subkey": "Software"}, "/api/v56/rmm-agent/registry/callback"),
        ]
        for os_name, route, extra, cb in cases:
            with self.subTest(os=os_name, route=route):
                st, r = self._call("POST", route, {"agent_id": self.agents[os_name]["id"], **extra})
                self.assertEqual(st, 200, r)
                script = self._last_command(self.agents[os_name]["id"])["script"]
                self.assertNotIn("server_url", script)
                self.assertNotIn("/etc/lannoc-agent/config.json'))", script)
                self.assertIn(cb, script)
                # the injected SDK finds every agent's config and reads its `server` key
                self.assertIn("RMM Scripting SDK", script)
                if os_name == "windows":
                    self.assertIn("Invoke-RmmCallback @{", script)
                    self.assertIn("C:\\ProgramData\\LAN-NOC\\agent.json", script)
                else:
                    self.assertIn("_z9_cb -", script)
                    self.assertIn("/Library/Application Support/LAN-NOC/agent.json", script)
                    self.assertIn("/etc/lannoc-rmm/config.json", script)
                if os_name == "macos":
                    user_part = script.split("# --- User Script ---", 1)[1]
                    self.assertNotIn("python3", user_part, "a stock Mac has no working python3")

    def test_linux_log_tail_does_not_pass_journal_output_as_an_argument(self) -> None:
        """Up to 200 JSON journal lines passed as one argv entry exceed Linux's 128 KiB per-argument limit."""
        import z9_endpoint_logs as flt
        _, sh = flt.build_log_tail_script("linux", unit="nginx.service", level="error", lines=200)
        self.assertNotIn('"$OUT"', sh)
        self.assertIn('"journalctl", "--no-pager", "-o", "json", "-n", "200", "-u", "nginx.service", "-p", "err"', sh)

    def test_sdk_callback_path_is_configurable_and_defaults_to_script_callback(self) -> None:
        import z9_rmm_agent as ra
        ps = ra.build_script_preamble("powershell")
        self.assertIn("[string]$Path = '/api/v56/rmm-agent/script-callback'", ps)
        sh = ra.build_script_preamble("bash")
        self.assertIn('${Z9_CB_PATH:-/api/v56/rmm-agent/script-callback}', sh)
        self.assertIn('os.environ.get("Z9_CB_PATH") or "/api/v56/rmm-agent/script-callback"', sh)
        self.assertIn("callback HTTP %d", sh)

    def test_container_callback_accepts_raw_docker_json(self) -> None:
        """Linux/macOS now send `docker ps --format '{{json .}}'` rows unchanged (no python3 on a Mac)."""
        st, r = self._agent("macos", "/api/v56/rmm-agent/containers/callback", {
            "runtime": "docker",
            "containers": [
                {"ID": "abc123def4567", "Names": "web", "Image": "nginx:1.25", "Status": "Restarting (1) 3 seconds ago", "State": "restarting"},
                {"ID": "fff000111222", "Names": ["db"], "Image": "postgres:16", "Status": "Up 3 days", "State": "running"},
            ],
            "stats": [{"ID": "fff000111222", "CPUPerc": "1.5%", "MemUsage": "120MiB / 2GiB"}],
        })
        self.assertEqual(st, 200, r)
        st, fleet = self._call("GET", "/api/v56/rmm-agent/fleet/containers")
        rows = {c["name"]: c for c in fleet.get("containers") or fleet.get("rows") or []}
        self.assertEqual(rows["web"]["image"], "nginx:1.25")
        self.assertTrue(rows["web"]["restart_loop"])
        self.assertEqual(rows["db"]["cpu"], "1.5%")
        self.assertEqual(rows["db"]["state"], "running")

    # ── 27.4 Registry hives ─────────────────────────────────────────────────
    def test_registry_scripts_reach_every_hive(self) -> None:
        """HKU:, HKCR: and HKCC: are not PowerShell drives by default, so the scripts use .NET's registry classes."""
        import z9_registry_editor as rp
        for hive, root in (("HKLM", "LocalMachine"), ("HKCU", "CurrentUser"), ("HKU", "Users"),
                           ("HKCR", "ClassesRoot"), ("HKCC", "CurrentConfig")):
            with self.subTest(hive=hive):
                _, ps = rp.build_registry_op_script("list", hive, "Software\\Z9")
                self.assertIn(f"[Microsoft.Win32.Registry]::{root}; $sub = 'Software\\Z9'", ps)
                self.assertNotIn(f"'{hive}:\\", ps)

    def test_registry_set_does_not_recreate_an_existing_key(self) -> None:
        """New-Item -Force on an existing registry key wipes its other values."""
        import z9_registry_editor as rp
        _, ps = rp.build_registry_op_script("set", "HKLM", "Software\\Z9", "Flag", "1", "DWord")
        self.assertIn("$root.CreateSubKey($sub)", ps, "opens the key when it is there")
        self.assertNotIn("New-Item", ps)

    # ── 28.5 Quick Jobs ─────────────────────────────────────────────────────
    def _run_quick_job(self, name: str, exit_code: int) -> dict:
        aid = self.agents["linux"]["id"]
        body = {"name": name, "script": "uptime", "shell": "bash", "target_agent_ids": [aid]}
        st, r = self._call("POST", "/api/v56/noc/quick-jobs/create", body)
        self.assertEqual((st, r.get("step_up_required")), (403, True), "a script on an endpoint needs a confirmation")
        tok = self._call("POST", "/api/v56/rmm-agent/step-up", {"pin": PIN})[1]["step_up_token"]
        st, r = self._call("POST", "/api/v56/noc/quick-jobs/create", body, headers={"X-Z9-StepUp-Token": tok})
        self.assertEqual(st, 200, r)
        tgt = r["job"]["targets"][aid]
        self.assertEqual(tgt["status"], "running")
        self.assertTrue(tgt["command_id"].startswith("cmd_"), tgt)
        self.assertEqual(tgt["command_id"], self._last_command(aid)["cmd_id"])
        self._agent("linux", "/api/v56/rmm-agent/command-result", {"cmd_id": tgt["command_id"], "exit_code": exit_code, "stdout": "x", "stderr": "", "duration_ms": 5})
        st, summ = self._call("GET", "/api/v56/noc/pro-summary")
        return next(j for j in summ["quick_jobs"] if j["name"] == name)

    def test_quick_job_tracks_the_command_and_reports_success(self) -> None:
        job = self._run_quick_job("qj-ok", 0)
        self.assertEqual(job["counts"]["succeeded"], 1, job)
        self.assertEqual(job["counts"]["running"], 0, job)

    def test_quick_job_reports_failure(self) -> None:
        job = self._run_quick_job("qj-fail", 3)
        self.assertEqual(job["counts"]["failed"], 1, job)
        self.assertEqual(next(iter(job["targets"].values()))["exit_code"], 3)

    # ── 28.2 Ransomware canary ──────────────────────────────────────────────
    def test_canary_is_checked_and_a_trip_raises_a_critical_alert(self) -> None:
        import z9_security_ops as sec
        aid = self.agents["windows"]["id"]
        st, r = self._call("POST", "/api/v56/rmm-agent/ops/canary-deploy", {"agent_id": aid})
        self.assertEqual(st, 200, r)
        self.assertEqual(self.sm.run_due_canary_checks(), 0, "not before the endpoint has deployed it")
        self._agent("windows", "/api/v56/rmm-agent/command-result", {"cmd_id": self._last_command(aid)["cmd_id"], "exit_code": 0})
        # the background loop sends the check to online agents with a deployed canary
        self.sm.run_due_canary_checks()  # the loop of the server may have been faster; the check is queued either way
        check = self._last_command(aid)
        self.assertEqual(check["script_name"], "[Security] Ransomware Canary Check")
        self.assertIn("action='report_canary'", check["script"])
        self.assertEqual(self.sm.run_due_canary_checks(), 0, "not due again within 5 minutes")

        cb = "/api/v56/rmm-agent/script-callback"
        intact = {"action": "report_canary", "path": sec.CANARY_WIN_PATH, "present": True, "content": sec.CANARY_MARKER + "\r\n"}
        st, r = self._agent("windows", cb, intact)
        self.assertEqual(st, 200, r)
        st, so = self._call("GET", f"/api/v56/rmm-agent/ops/security-ops?agent_id={aid}")
        self.assertEqual(so["canary_events"], [])

        st, r = self._agent("windows", cb, {**intact, "content": "\u00e2\u0080\u0099x8f!encrypted"})
        self.assertEqual(st, 200, r)
        st, so = self._call("GET", f"/api/v56/rmm-agent/ops/security-ops?agent_id={aid}")
        self.assertEqual(len(so["canary_events"]), 1)
        self.assertIn("modified", so["canary_events"][0]["file_path"])
        self.assertTrue(so["canary"]["tripped_at"])
        # a repeat report of the same trip adds no second event, and a tripped canary is not polled further
        self._agent("windows", cb, {**intact, "present": False})
        st, so = self._call("GET", f"/api/v56/rmm-agent/ops/security-ops?agent_id={aid}")
        self.assertEqual(len(so["canary_events"]), 1)
        self.assertEqual(sec.due_canary_checks(Path(self._tmp.name), {aid}, now=4.0e9), [])
        alerts = next(a for a in self._call("GET", "/api/v56/rmm-agent/list")[1]["agents"] if a["agent_id"] == aid)["alerts"]
        self.assertTrue(any(a.get("severity") == "critical" and "canary" in a.get("title", "").lower() for a in alerts), alerts)
        # the console translates the alert: English text stays for e-mail / API, plus a key and params
        canary_alert = next(a for a in alerts if a.get("title_key") == "rmmAlertCanaryTitle")
        self.assertEqual(canary_alert["message_key"], "rmmAlertCanaryModified")
        self.assertEqual(canary_alert["message_params"], {"path": sec.CANARY_WIN_PATH})

    def test_canary_missing_file_counts_as_a_trip(self) -> None:
        import z9_security_ops as sec
        aid = self.agents["linux"]["id"]
        self._call("POST", "/api/v56/rmm-agent/ops/canary-deploy", {"agent_id": aid})
        self._agent("linux", "/api/v56/rmm-agent/command-result", {"cmd_id": self._last_command(aid)["cmd_id"], "exit_code": 0})
        _, sh = sec.build_canary_check_script("linux")
        self.assertNotIn("python3", sh)
        self._agent("linux", "/api/v56/rmm-agent/script-callback", {"action": "report_canary", "path": sec.CANARY_POSIX_PATH, "present": False, "content": ""})
        st, so = self._call("GET", f"/api/v56/rmm-agent/ops/security-ops?agent_id={aid}")
        self.assertEqual(len(so["canary_events"]), 1)
        self.assertIn("deleted or renamed", so["canary_events"][0]["file_path"])


if __name__ == "__main__":
    unittest.main()
