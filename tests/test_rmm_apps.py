#!/usr/bin/env python3
"""Installed apps (inventory + uninstall), third-party app patching and enrollment token listing."""

from __future__ import annotations

import _paths  # noqa: F401
import datetime
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_rmm_agent as R  # noqa: E402
import lannoc_app_patching  # noqa: E402


class CleanSoftwareListTests(unittest.TestCase):
    def test_keeps_valid_and_marks_uninstallable(self) -> None:
        out = R._clean_software_list([
            {"name": "7-Zip", "version": "24.08", "publisher": "Igor Pavlov", "uid": "reg64:7-Zip", "source": "registry"},
            {"name": "htop", "uid": "dpkg:htop", "source": "dpkg"},
        ])
        self.assertEqual([a["name"] for a in out], ["7-Zip", "htop"])
        self.assertTrue(all(a["uninstallable"] for a in out))

    def test_bad_uid_is_not_uninstallable(self) -> None:
        out = R._clean_software_list([{"name": "x", "uid": "evil:1", "source": "zzz"}])
        self.assertEqual(out[0]["uid"], "")
        self.assertFalse(out[0]["uninstallable"])

    def test_agent_itself_is_protected(self) -> None:
        out = R._clean_software_list([{"name": "LAN NOC RMM Agent", "uid": "reg64:LANNOCAgent", "source": "registry"}])
        self.assertFalse(out[0]["uninstallable"])

    def test_junk_entries_dropped(self) -> None:
        self.assertEqual(R._clean_software_list(["plain string", None, {"version": "1"}]), [])


class UninstallScriptTests(unittest.TestCase):
    def test_rejects_injection(self) -> None:
        for kind, uid in (("linux", "dpkg:a;rm -rf /"), ("linux", "rpm:$(id)"), ("macos", "app:/Applications/../etc/x.app"),
                          ("macos", "app:/tmp/x.app"), ("windows", "reg64:a\\b"), ("windows", "dpkg:x")):
            self.assertIsNone(R.build_app_uninstall_script(kind, uid, "x"), uid)

    def test_linux_dpkg(self) -> None:
        shell, script = R.build_app_uninstall_script("linux", "dpkg:cowsay", "cowsay")
        self.assertEqual(shell, "bash")
        self.assertIn("apt-get remove -y", script)
        self.assertIn("cowsay", script)

    def test_windows_registry(self) -> None:
        shell, script = R.build_app_uninstall_script("windows", "reg32:{6361B579-2795-4886-B2A8-53D5239B6452}", "VC++")
        self.assertEqual(shell, "powershell")
        self.assertIn("WOW6432Node", script)
        self.assertIn("NO_SILENT_UNINSTALL", script)

    def test_macos_apple_app_refused(self) -> None:
        res = R.build_app_uninstall_script("macos", "app:/Applications/Safari.app", "Safari")
        self.assertTrue(res is None or "com.apple" in res[1])


class AppPatchingTests(unittest.TestCase):
    def test_scripts_per_os(self) -> None:
        apps = lannoc_app_patching.DEFAULT_THIRD_PARTY_APPS
        self.assertIn("winget", R.build_app_patch_script("windows", apps)[1])
        self.assertIn("--only-upgrade", R.build_app_patch_script("linux", apps)[1])
        self.assertIn("upgrade", R.build_app_patch_script("macos", apps)[1])

    def test_bad_ids_dropped(self) -> None:
        self.assertIsNone(R.build_app_patch_script("windows", [{"winget": "x; rm -rf /"}]))
        self.assertIsNone(R.build_app_patch_script("linux", [{"apt": "$(id)"}]))

    def test_window_math(self) -> None:
        now = datetime.datetime(2026, 12, 17, 10, 0)  # a Thursday
        f = lannoc_app_patching._app_patch_last_window
        self.assertEqual(f("Sun 03:00", "weekly", now), datetime.datetime(2026, 12, 13, 3, 0))
        self.assertEqual(f("03:00", "daily", now), datetime.datetime(2026, 12, 17, 3, 0))
        self.assertEqual(f("Thu 11:00", "weekly", now), datetime.datetime(2026, 12, 10, 11, 0))
        self.assertIsNone(f("whenever", "weekly", now))

    def test_unconfigured_policy_never_runs(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(lannoc_app_patching.evaluate_due_app_patching(Path(d)))

    def test_dry_run_returns_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            r = lannoc_app_patching.run_app_patching_dry_or_live(Path(d), dry_run=True)
            self.assertTrue(r["ok"])
            self.assertTrue(r["scripts"]["windows"])


class EnrollTokenListTests(unittest.TestCase):
    def test_single_use_listed_and_revocable(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            made = R.create_enrollment_token(p, label="laptop-01")
            toks = R.list_mass_enrollment_tokens(p)["tokens"]
            self.assertEqual(len(toks), 1)
            self.assertFalse(toks[0]["multi_use"])
            self.assertEqual(toks[0]["token_hint"], made["enroll_token"][-4:])
            self.assertNotIn(made["enroll_token"], str(toks))
            self.assertTrue(R.revoke_mass_enrollment_token(p, toks[0]["token_id"])["ok"])
            self.assertEqual(R.list_mass_enrollment_tokens(p)["tokens"], [])


class CommandLifecycleTests(unittest.TestCase):
    def _state(self, d: Path, status: str, created: str) -> None:
        st = R._load_state(d)
        st.setdefault("agents", {})["agt_x"] = {"agent_id": "agt_x", "hostname": "x", "inventory": {"uninstalling": {"cmd_1": {"uid": "dpkg:a", "name": "a"}}}}
        st.setdefault("commands", {})["cmd_1"] = {"cmd_id": "cmd_1", "agent_id": "agt_x", "status": status, "timeout_sec": 180,
                                                  "created_at": created, "dispatched_at": created, "script_name": "t"}
        R._save_state(d, st)

    def test_fresh_dispatched_command_is_not_timed_out(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self._state(Path(d), "dispatched", R._now_iso())
            R.list_rmm_agents(Path(d))
            self.assertEqual(R._load_state(Path(d))["commands"]["cmd_1"]["status"], "dispatched")

    def test_stale_dispatched_command_times_out_and_clears_uninstalling(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)).isoformat()
            self._state(Path(d), "dispatched", old)
            R.list_rmm_agents(Path(d))
            st = R._load_state(Path(d))
            self.assertEqual(st["commands"]["cmd_1"]["status"], "timed_out")
            self.assertEqual(st["agents"]["agt_x"]["inventory"]["uninstalling"], {})

    def test_cancel_clears_uninstalling(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self._state(Path(d), "queued", R._now_iso())
            self.assertEqual(R.cancel_queued_command(Path(d), cmd_id="cmd_1")["cancelled"], 1)
            self.assertEqual(R._load_state(Path(d))["agents"]["agt_x"]["inventory"]["uninstalling"], {})


class UpcomingRunsTests(unittest.TestCase):
    def test_lists_direct_group_log_and_app_runs(self) -> None:
        import time as _t
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            st = R._load_state(p)
            st["agents"] = {
                "agt_a": {"agent_id": "agt_a", "hostname": "a", "os": "windows", "capabilities": {"remote_exec": True}},
                "agt_b": {"agent_id": "agt_b", "hostname": "b", "os": "linux", "capabilities": {"remote_exec": True}},
            }
            st["asset_groups"] = [{"id": "grp_win", "name": "All Windows", "os_filter": "windows"}]
            now = _t.time()
            st["schedules"] = [
                {"id": "s1", "name": "Direct", "enabled": True, "target_type": "agent", "target_id": "agt_a", "run_type": "script", "interval_min": 60, "next_run_ts": now + 600},
                {"id": "s2", "name": "Group", "enabled": True, "target_type": "group", "target_id": "grp_win", "run_type": "patch", "interval_min": 1440, "next_run_ts": now - 30},
                {"id": "s3", "name": "Other", "enabled": True, "target_type": "agent", "target_id": "agt_b", "run_type": "script", "interval_min": 60, "next_run_ts": now + 60},
                {"id": "s4", "name": "Off", "enabled": False, "target_type": "agent", "target_id": "agt_a", "run_type": "script", "interval_min": 60, "next_run_ts": now + 60},
            ]
            st["log_alert_rules"] = [{"id": "l1", "name": "App log", "enabled": True, "source_type": "custom_file", "cooldown_min": 30}]
            R._save_state(p, st)
            res = R.list_agent_upcoming_runs(p, "agt_a", app_patch_policy={"enabled": True, "cadence": "daily", "maintenance_window": "03:00"})
            names = [i["name"] for i in res["items"]]
            self.assertIn("Direct", names)
            self.assertIn("Group", names)
            self.assertNotIn("Other", names)
            self.assertNotIn("Off", names)
            self.assertIn("App log", names)
            self.assertIn("app_patch", [i["kind"] for i in res["items"]])
            grp = next(i for i in res["items"] if i["name"] == "Group")
            self.assertGreaterEqual(grp["next_ts"], now)
            self.assertEqual(grp["via"], "All Windows")
            self.assertEqual(res["items"], sorted(res["items"], key=lambda i: i["next_ts"]))
            st = R._load_state(p)
            st["agents"]["agt_a"]["app_patch_skip"] = True
            R._save_state(p, st)
            res2 = R.list_agent_upcoming_runs(p, "agt_a", app_patch_policy={"enabled": True, "cadence": "daily", "maintenance_window": "03:00"})
            self.assertNotIn("app_patch", [i["kind"] for i in res2["items"]])



class MacShellSdkTests(unittest.TestCase):
    """Macs have no working python3, so the shell SDK helpers there build JSON in shell and post with curl."""

    def test_mac_branch_has_no_python(self):
        pre = R.build_script_preamble("bash")
        mac = pre[pre.index('= Darwin ]; then'):pre.index("\nelse\n")]
        self.assertNotIn("python3", mac)
        for fn in ("rmm_alert()", "rmm_log()", "rmm_set_field()", "rmm_create_ticket()", "rmm_upload_artifact()"):
            self.assertIn(fn, mac)
        self.assertIn("--pinnedpubkey", mac)
        self.assertTrue(pre.rstrip().endswith("# --- User Script ---"))
        self.assertIn("\nfi\n", pre)

    def test_log_rules_include_macs(self):
        st = {"agents": {
            "mac": {"os": "macOS 15.2", "last_seen_ts": time.time(), "capabilities": {"remote_exec": True}},
            "lin": {"os": "Debian 12", "last_seen_ts": time.time(), "capabilities": {"remote_exec": True}},
            "off": {"os": "macOS 14", "last_seen_ts": 0, "capabilities": {"remote_exec": True}},
        }}
        self.assertEqual(sorted(R._log_rule_targets(st, {"id": "r"})), ["lin", "mac"])


if __name__ == "__main__":
    unittest.main()
