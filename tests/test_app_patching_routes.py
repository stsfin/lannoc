"""Third-party app updates (/api/v62/app-patching/*). Commands are queued in the test's own data folder and never run."""
from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from live_server import LiveServerCase

P = "/api/v62/app-patching/"
TECH_A = "ugrp_syn_patch_a"


class AppPatchingTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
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
        for bad in ("whenever", "Xyz 03:00", "Sun 25:00", "03:77", "03:15"):
            st, res = self.go("POST", "policy", {"maintenance_window": bad})
            self.assertEqual((st, res.get("error_key")), (400, "apErrWindow"), bad)
        for good in ("Sun 03:00", "monday 22:30"):
            self.assertEqual(self.go("POST", "policy", {"maintenance_window": good})[0], 200, good)

    def test_the_policy_is_kept_and_a_part_of_it_can_be_changed(self) -> None:
        self.go("POST", "policy", {"enabled": True, "cadence": "daily", "rules": {"vlc": "block"}})
        self.go("POST", "policy", {"maintenance_window": "04:00"})
        pol = self.go("GET", "policy")[1]
        self.assertEqual((pol["enabled"], pol["cadence"], pol["maintenance_window"]), (True, "daily", "04:00"))
        self.assertEqual([a["id"] for a in pol["apps"] if a["rule"] == "block"], ["vlc"])

    def test_the_schedule_runs_once_in_its_window(self) -> None:
        from z9_app_patching import evaluate_due_app_patching
        start = datetime.datetime.now() - datetime.timedelta(minutes=1)
        self.go("POST", "policy", {"enabled": True, "cadence": "daily", "maintenance_window": start.strftime("%H:%M")})
        self.assertEqual(evaluate_due_app_patching(self.d)["sent"], 2)
        self.assertIsNone(evaluate_due_app_patching(self.d))
        self.go("POST", "policy", {"enabled": False})
        self.assertIsNone(evaluate_due_app_patching(self.d))

    def test_a_run_follows_the_ticks_on_the_screen(self) -> None:
        self.go("POST", "run", {"dry_run": False, "rules": {"google-chrome": "block"}})
        for c in self.rmm._load_state(self.d)["commands"].values():
            self.assertNotIn("Google.Chrome", c["script"])
        self.assertNotIn("Google.Chrome", self.go("POST", "run", {"rules": {"google-chrome": "block"}})[1]["scripts"]["windows"])
        self.assertIn("Google.Chrome", self.go("POST", "run", {})[1]["scripts"]["windows"])

    def test_text_does_not_switch_the_schedule_on(self) -> None:
        self.go("POST", "policy", {"enabled": "false"})
        self.assertFalse(self.go("GET", "policy")[1]["enabled"])

    @unittest.skipUnless(shutil.which("sh"), "no sh on this computer")
    def test_the_linux_script_updates_only_what_is_installed(self) -> None:
        """With made-up package programs. apt-get updates nothing when it doesn't know one of the names."""
        apps = [{"apt": "git", "dnf": "git"}, {"apt": "zoom", "dnf": "zoom"}]
        script = self.rmm.build_app_patch_script("linux", apps)[1]
        query = {"apt-get": ("dpkg-query", 'case "$*" in *git*) echo "install ok installed";; *) exit 1;; esac'), "dnf": ("rpm", '[ "$2" = git ]')}
        for tool, (ask, body) in query.items():
            for code in (0, 100):
                with self.subTest(tool, code=code), tempfile.TemporaryDirectory() as td:
                    log = (Path(td) / "log").as_posix()
                    progs = {ask: body, tool: f'echo "$*" >>"{log}"; case "$*" in *update*-qq|*zoom*) ;; *) exit {code};; esac'}
                    for name, text in progs.items():
                        (Path(td) / name).write_bytes(f"#!/bin/sh\n{text}\n".encode())
                        (Path(td) / name).chmod(0o755)
                    if tool == "dnf" and shutil.which("apt-get"):
                        self.skipTest("a real apt-get is here")
                    p = subprocess.run(["sh", "-c", script], capture_output=True, text=True, env={**os.environ, "PATH": td + os.pathsep + os.environ["PATH"]}, timeout=30)
                    asked = Path(log).read_text()
                    self.assertIn("git", asked)
                    self.assertNotIn("zoom", asked)
                    self.assertEqual(p.returncode, 1 if code else 0, p.stdout + p.stderr)

    def test_no_made_up_vulnerability_rating(self) -> None:
        self.assertNotIn("cve", json.dumps(self.go("GET", "policy")[1]).lower())

    def test_custom_app_save_read_delete_and_validation(self) -> None:
        pol = self.go("GET", "policy")[1]
        custom = {
            "name": "Tailscale",
            "custom": True,
            "rule": "allow",
            "action": "install",
            "winget": "Tailscale.Tailscale",
            "apt": "tailscale",
            "dnf": "tailscale",
            "zypper": "tailscale",
            "brew": "tailscale",
            "targets": {"oses": ["windows", "linux"], "roles": ["server"], "group_ids": []},
        }
        st, saved = self.go("POST", "policy", {"apps": [*pol["apps"], custom]})
        self.assertEqual(st, 200, saved)
        reloaded = self.go("GET", "policy")[1]
        ts = next((a for a in reloaded["apps"] if a["name"] == "Tailscale"), None)
        self.assertIsNotNone(ts)
        self.assertEqual(ts["action"], "install")
        self.assertEqual(ts["targets"]["oses"], ["windows", "linux"])
        self.assertEqual(ts["targets"]["roles"], ["server"])
        self.assertTrue(ts["custom"])

        # Preview generates install commands for Windows and Linux, and omits macOS (not in targets.oses)
        st_p, prev = self.go("POST", "run", {"dry_run": True, "apps": [ts]})
        self.assertEqual(st_p, 200, prev)
        self.assertIn("winget install", prev["scripts"]["windows"])
        self.assertIn("Tailscale.Tailscale", prev["scripts"]["windows"])
        self.assertIn("apt-get install -y -qq tailscale", prev["scripts"]["linux"])
        self.assertEqual(prev["scripts"]["macos"], "")

        # Unsafe package IDs and empty custom apps are rejected with 400
        st_bad, bad = self.go("POST", "policy", {"apps": [{"name": "Evil", "apt": "git; rm -rf /"}]})
        self.assertEqual((st_bad, bad.get("error_key")), (400, "apErrPkg"))
        st_empty, empty = self.go("POST", "policy", {"apps": [{"name": "NoPkg"}]})
        self.assertEqual((st_empty, empty.get("error_key")), (400, "apErrPkg"))

        # Removing custom app persists
        st_del, _ = self.go("POST", "policy", {"apps": [a for a in reloaded["apps"] if a["id"] != ts["id"]]})
        self.assertEqual(st_del, 200)
        self.assertFalse(any(a["name"] == "Tailscale" for a in self.go("GET", "policy")[1]["apps"]))

    def test_targeting_by_os_role_and_asset_group(self) -> None:
        now = time.time()
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {
                "win-ws": {"agent_id": "win-ws", "hostname": "WIN-WS", "os": "windows", "device_role": "workstation", "customer_id": "syn-a", "last_seen_ts": now - 5, "capabilities": {"remote_exec": True}},
                "lin-srv": {"agent_id": "lin-srv", "hostname": "LIN-SRV", "os": "linux", "device_role": "server", "customer_id": "syn-a", "last_seen_ts": now - 5, "capabilities": {"remote_exec": True}},
                "mac-ws": {"agent_id": "mac-ws", "hostname": "MAC-WS", "os": "macos", "device_role": "workstation", "customer_id": "syn-a", "last_seen_ts": now - 5, "capabilities": {"remote_exec": True}},
            }
            st["asset_groups"] = [{"id": "grp_lab", "name": "Lab Linux", "agent_ids": ["lin-srv"]}]
            self.rmm._save_state(self.d, st)

        pol = self.go("GET", "policy")[1]
        self.assertEqual(pol["available_groups"], [{"id": "grp_lab", "name": "Lab Linux"}])

        # App 1: install on Linux servers in grp_lab only; App 2: update on macOS workstations only
        targeted_apps = [
            {"id": "htop-srv", "name": "htop", "apt": "htop", "rule": "allow", "action": "install", "targets": {"oses": ["linux"], "roles": ["server"], "group_ids": ["grp_lab"]}},
            {"id": "git-mac", "name": "Git", "brew": "git", "rule": "allow", "action": "update", "targets": {"oses": ["macos"], "roles": ["workstation"], "group_ids": []}},
        ]
        st_r, res = self.go("POST", "run", {"dry_run": False, "apps": targeted_apps})
        self.assertEqual((st_r, res["sent"], res["skipped"]), (200, 2, 1), res)
        cmds = {c["agent_id"]: c["script"] for c in self.rmm._load_state(self.d)["commands"].values()}
        self.assertEqual(set(cmds.keys()), {"lin-srv", "mac-ws"})
        self.assertIn("apt-get install -y -qq htop", cmds["lin-srv"])
        self.assertNotIn("brew", cmds["lin-srv"])
        self.assertIn("brew", cmds["mac-ws"])
        self.assertNotIn("htop", cmds["mac-ws"])


if __name__ == "__main__":
    unittest.main()
