"""The routes of the endpoint tools window (/api/v59/*): probe mode, files, registry and config editor, app catalog, USB
guard, FileVault. Synthetic endpoints of two customers; commands are queued in the test's own data folder and never run,
except the registry script, which runs on Windows against a made-up key."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path

from live_server import LiveServerCase

V = "/api/v59/"
AGENTS = {  # agent id -> (os, customer, role)
    "syn-win-a": ("Windows Server 2025", "syn-a", "server"),
    "syn-lin-a": ("Ubuntu 24.04", "syn-a", "workstation"),
    "syn-mac-a": ("macOS 15", "syn-a", "workstation"),
    "syn-lin-b": ("Debian 12", "syn-b", "server"),
}
ADMIN, VIEWER, TECH_A = "ugrp_admins", "ugrp_viewer", "ugrp_syn_tools_a"
CFG = {"agent_id": "syn-lin-a", "target_kind": "etc_file", "key_or_path": "/etc/syn.conf", "new_value": "b=2\n", "old_value": "a=1\n"}


class EndpointToolsTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        for f in ("rmm_config_snapshots.json", "rmm_app_deployments.json", "server_probe_discoveries.json",
                  "rmm_filevault_escrow.json", "rmm_audit.jsonl", "rmm_usb_events.json"):
            (self.d / f).unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {aid: {"agent_id": aid, "hostname": aid.upper(), "os": os_, "customer_id": cust, "device_role": role,
                                  "capabilities": {"remote_exec": True}} for aid, (os_, cust, role) in AGENTS.items()}
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A techs", "customer_ids": ["syn-a"], "permissions": {
            "rmm_view": True, "rmm_scripting": True, "rmm_agent_admin": True, "rmm_updates": True}})
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def go(self, method: str, path: str, body: dict | None = None, group: str = ADMIN, step: bool = True) -> tuple[int, dict]:
        hdr = {"X-LanMap-Rmm-Group": group, **({"X-LanMap-StepUp-Token": self.step} if step else {})}
        st, raw, _ = self.raw(method, V + path, body, headers=hdr)
        return st, json.loads(raw.decode("utf-8") or "{}")

    def commands(self) -> list[dict]:
        return list((self.rmm._load_state(self.d).get("commands") or {}).values())

    def audit(self, action: str) -> dict:
        rows = [json.loads(x) for x in (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8").splitlines()]
        return [r for r in rows if r.get("action") == action][-1]

    # --- who may do what ----------------------------------------------------------------------------------------

    def test_a_role_without_the_permission_is_refused(self) -> None:
        posts = {
            "agent-probe/toggle": {"agent_id": "syn-win-a", "enabled": True},
            "agent-probe/ingest": {"agent_id": "syn-win-a", "hosts": []},
            "files/list": {"agent_id": "syn-lin-a", "path": "/etc"},
            "files/download": {"agent_id": "syn-lin-a", "path": "/etc/shadow"},
            "files/upload": {"agent_id": "syn-lin-a", "dest_path": "/tmp/x", "content_b64": "eA=="},
            "config/read": CFG, "config/write": CFG, "config/rollback": {"snapshot_id": "cfg_x"},
            "software/save": {"name": "Syn"}, "software/deploy": {"app_id": "app_git", "agent_ids": ["syn-lin-a"]},
            "agent/role": {"agent_id": "syn-lin-a", "role": "server"},
            "usb/policy": {"agent_id": "syn-lin-a", "action": "disable_removable"}, "usb/event": {"agent_id": "syn-lin-a"},
            "macos/filevault/escrow": {"agent_id": "syn-mac-a", "recovery_key": "SYNT-HETI-CKEY"},
            "macos/filevault/reveal": {"agent_id": "syn-mac-a"},
        }
        for path, body in posts.items():
            with self.subTest(path):
                st, res = self.go("POST", path, body, group=VIEWER)
                self.assertEqual((st, res.get("error_key")), (403, "rmmErrNoPermission"), res)
        self.assertEqual(self.commands(), [])
        for path in ("/api/v63/rmm/merge", "/api/v63/rmm/unmerge"):  # they shared the check that never refused
            st, raw, _ = self.raw("POST", path, {"primary_agent_id": "syn-lin-a", "duplicate_agent_id": "syn-win-a"}, headers={"X-LanMap-Rmm-Group": VIEWER})
            self.assertEqual((st, json.loads(raw).get("error_key")), (403, "rmmErrNoPermission"), path)
        for path in ("probe-discoveries", "config-snapshots", "macos/posture", "software-catalog", "usb/policy?agent_id=syn-lin-a"):
            with self.subTest(path):
                self.assertEqual(self.go("GET", path, group="ugrp_syn_missing")[0], 403)
                self.assertEqual(self.go("GET", path, group=VIEWER)[0], 200)

    def test_what_reaches_an_endpoint_needs_step_up(self) -> None:
        for path, body in {"files/list": {"agent_id": "syn-lin-a", "path": "/etc"},
                           "files/download": {"agent_id": "syn-lin-a", "path": "/etc/hosts"},
                           "files/upload": {"agent_id": "syn-lin-a", "dest_path": "/tmp/x", "content_b64": "eA=="},
                           "config/read": CFG, "config/write": CFG,
                           "software/deploy": {"app_id": "app_git", "agent_ids": ["syn-lin-a"]},
                           "usb/policy": {"agent_id": "syn-lin-a", "action": "disable_removable"},
                           "macos/filevault/reveal": {"agent_id": "syn-mac-a"}}.items():
            with self.subTest(path):
                st, res = self.go("POST", path, body, step=False)
                self.assertEqual((st, res.get("step_up_required"), res.get("error_key")), (403, True, "v87StepUpNeeded"), res)
        self.assertEqual(self.commands(), [])

    def test_a_role_stays_inside_its_customers(self) -> None:
        # Another customer's endpoint named, and everything at once.
        self.assertEqual(self.go("POST", "software/deploy", {"app_id": "app_git", "agent_ids": ["syn-lin-b"]}, group=TECH_A)[0], 403)
        for target in ({}, {"os_filter": "linux"}, {"customer_id": "syn-b"}):
            self.go("POST", "software/deploy", {"app_id": "app_git", **target}, group=TECH_A)
        self.assertNotIn("syn-lin-b", {c["agent_id"] for c in self.commands()})
        # What was done and found at another customer: listing it, and rolling it back.
        st, res = self.go("POST", "config/write", {**CFG, "agent_id": "syn-lin-b"})
        self.assertEqual(st, 200, res)
        self.go("POST", "software/deploy", {"app_id": "app_git", "agent_ids": ["syn-lin-a", "syn-lin-b"]})
        self.go("POST", "agent-probe/toggle", {"agent_id": "syn-lin-b", "enabled": True})
        self.go("POST", "agent-probe/ingest", {"agent_id": "syn-lin-b", "hosts": [{"ip": "192.0.2.9"}]})
        self.go("POST", "macos/filevault/escrow", {"agent_id": "syn-lin-b", "recovery_key": "SYNT-HETI-CKEY"})
        n = len(self.commands())
        self.assertEqual(self.go("POST", "config/rollback", {"snapshot_id": res["snapshot"]["id"]}, group=TECH_A)[0], 403)
        self.assertEqual(len(self.commands()), n)
        self.assertEqual(self.go("GET", "config-snapshots", group=TECH_A)[1]["snapshots"], [])
        self.assertEqual(self.go("GET", "probe-discoveries", group=TECH_A)[1]["hosts"], [])
        self.assertEqual(self.go("GET", "macos/posture", group=TECH_A)[1]["items"], [])
        deps = self.go("GET", "software-catalog", group=TECH_A)[1]["deployments"]
        self.assertNotIn("syn-lin-b", json.dumps(deps))
        self.assertIn("syn-lin-a", json.dumps(deps))
        # The administrator sees all of it.
        self.assertEqual([len(self.go("GET", p)[1][k]) for p, k in (("config-snapshots", "snapshots"), ("probe-discoveries", "hosts"), ("macos/posture", "items"))], [1, 1, 1])

    def test_a_view_only_role_does_not_see_the_values_of_a_config_change(self) -> None:
        self.go("POST", "config/write", {**CFG, "new_value": "password=synthetic\n"})
        self.assertNotIn("synthetic", json.dumps(self.go("GET", "config-snapshots", group=VIEWER)[1]))
        self.assertIn("synthetic", json.dumps(self.go("GET", "config-snapshots")[1]))

    def test_the_audit_log_names_who_did_it(self) -> None:
        self.go("POST", "files/download", {"agent_id": "syn-lin-a", "path": "/etc/hosts"})
        self.go("POST", "macos/filevault/escrow", {"agent_id": "syn-mac-a", "recovery_key": "SYNT-HETI-CKEY"})
        st, res = self.go("POST", "macos/filevault/reveal", {"agent_id": "syn-mac-a", "reason": "synthetic"})
        self.assertEqual((st, res.get("recovery_key")), (200, "SYNT-HETI-CKEY"))
        for action in ("rmm_file_download", "rmm_filevault_reveal"):
            self.assertEqual(self.audit(action)["actor"], "Admin PIN")
        self.assertEqual(self.commands()[0]["actor"], "Admin PIN")

    # --- app catalog --------------------------------------------------------------------------------------------

    def test_an_empty_selection_is_not_the_whole_fleet(self) -> None:
        st, res = self.go("POST", "software/deploy", {"app_id": "app_git", "action": "uninstall", "agent_ids": []})
        self.assertEqual((st, res.get("error_key")), (400, "epErrNoTargets"), res)
        self.assertEqual(self.commands(), [])
        # no agent_ids at all is what the window sends for "all endpoints"
        self.assertEqual(self.go("POST", "software/deploy", {"app_id": "app_git"})[0], 200)
        self.assertEqual(len(self.commands()), 4)

    def test_a_deployment_that_reached_nobody_is_not_a_success(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-lin-a"]["capabilities"] = {}
            self.rmm._save_state(self.d, st)
        st, res = self.go("POST", "software/deploy", {"app_id": "app_git", "agent_ids": ["syn-lin-a"]})
        self.assertEqual((st, res["ok"], res.get("error_key")), (400, False, "v84ErrRemoteExecDisabled"), res)
        st, res = self.go("POST", "software/deploy", {"app_id": "app_notepadpp", "agent_ids": ["syn-lin-b"]})
        self.assertEqual((st, res["ok"], res.get("error_key")), (400, False, "epErrNoPackage"), res)

    # --- registry and config editor -----------------------------------------------------------------------------

    def test_rollback(self) -> None:
        snap = self.go("POST", "config/write", CFG)[1]["snapshot"]
        st, res = self.go("POST", "config/rollback", {"snapshot_id": snap["id"]})
        self.assertEqual(st, 200, res)
        self.assertIn(base64.b64encode(b"a=1\n").decode(), self.commands()[-1]["script"])
        # The value before was never filled in: rolling back would write an empty file.
        snap = self.go("POST", "config/write", {**CFG, "old_value": ""})[1]["snapshot"]
        n = len(self.commands())
        st, res = self.go("POST", "config/rollback", {"snapshot_id": snap["id"]})
        self.assertEqual((st, res.get("error_key")), (400, "epErrNoOldValue"), res)
        self.assertEqual(len(self.commands()), n)

    def test_a_change_that_was_not_sent_is_not_recorded(self) -> None:
        snap = self.go("POST", "config/write", CFG)[1]["snapshot"]
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-lin-a"]["capabilities"] = {}
            self.rmm._save_state(self.d, st)
        self.assertEqual(self.go("POST", "config/rollback", {"snapshot_id": snap["id"]})[0], 400)
        self.assertEqual(self.go("POST", "config/write", CFG)[0], 400)
        self.go("POST", "usb/policy", {"agent_id": "syn-lin-a", "action": "disable_removable"})
        rows = self.go("GET", "config-snapshots")[1]["snapshots"]
        self.assertEqual([(r["id"], r["rolled_back"]) for r in rows], [(snap["id"], False)])
        self.assertEqual(self.go("GET", "usb/policy?agent_id=syn-lin-a")[1]["policy"]["mode"], "allow")

    @unittest.skipUnless(sys.platform == "win32", "runs the script in Windows PowerShell")
    def test_a_registry_write_keeps_the_rest_of_the_key(self) -> None:
        key = "HKCU:\\Software\\Z9SyntheticRegTest"
        self.go("POST", "config/write", {"agent_id": "syn-win-a", "target_kind": "registry", "key_or_path": key, "value_name": "Num", "new_value": "0"})
        script = self.commands()[-1]["script"]
        ps = (f"New-Item -Path '{key}\\Sub' -Force | Out-Null; Set-ItemProperty -LiteralPath '{key}' -Name Keep -Value other; "
              f"New-ItemProperty -LiteralPath '{key}' -Name Num -PropertyType DWord -Value 1 | Out-Null; try {{ {script}; "
              f"$k=Get-Item '{key}'; \"$($k.GetValue('Keep'))|$($k.GetValue('Num'))|$($k.GetValueKind('Num'))|$(Test-Path '{key}\\Sub')\" }} "
              f"finally {{ Remove-Item '{key}' -Recurse -Force -Confirm:$false }}")
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "other|0|DWord|True", out.stderr)

    # --- files --------------------------------------------------------------------------------------------------

    def test_file_sizes_match_what_the_channel_carries(self) -> None:
        small = base64.b64encode(b"x" * 9000).decode()
        st, res = self.go("POST", "files/upload", {"agent_id": "syn-lin-a", "dest_path": "/tmp/x", "content_b64": small})
        self.assertEqual((st, res["bytes"]), (200, 9000))
        big = base64.b64encode(b"x" * 40000).decode()
        st, res = self.go("POST", "files/upload", {"agent_id": "syn-lin-a", "dest_path": "/tmp/x", "content_b64": big})
        self.assertEqual((st, res.get("error_key")), (400, "epErrUploadSize"), res)
        # The server keeps 32,000 characters of a command's output: more than about 23 KB would arrive cut off.
        for aid in ("syn-lin-a", "syn-win-a"):
            self.go("POST", "files/download", {"agent_id": aid, "path": "/tmp/x"})
            self.assertIn("23000", self.commands()[-1]["script"])
            self.assertNotIn("10485760", self.commands()[-1]["script"])

    # --- USB guard ----------------------------------------------------------------------------------------------

    def test_usb_guard(self) -> None:
        st, res = self.go("POST", "usb/policy", {"agent_id": "syn-mac-a", "action": "disable_removable"})
        self.assertEqual((st, res.get("error_key")), (400, "epErrUsbMac"), res)
        self.assertEqual(self.commands(), [])
        # Turning USB back on also undoes "all ports off".
        self.go("POST", "usb/policy", {"agent_id": "syn-win-a", "action": "enable_removable"})
        self.assertIn("Enable-PnpDevice", self.commands()[-1]["script"])
        self.go("POST", "usb/policy", {"agent_id": "syn-lin-b", "action": "enable_removable"})
        self.assertIn("authorized_default", self.commands()[-1]["script"])
        # A time of day alone means today: after 23:30 the block would never have come back.
        self.go("POST", "usb/policy", {"agent_id": "syn-win-a", "action": "grant_temp_30m"})
        script = self.commands()[-1]["script"]
        self.assertNotIn("HH:mm", script)
        self.assertIn("AddMinutes(30)", script)

    def test_a_past_usb_grant_shows_as_blocked_again(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-lin-a"]["usb_policy"] = {"mode": "temp_30m_grant", "temp_grant_expires_at": "2020-01-01T00:00:00Z"}
            self.rmm._save_state(self.d, st)
        self.assertEqual(self.go("GET", "usb/policy?agent_id=syn-lin-a")[1]["policy"]["mode"], "removable_blocked")

    # --- the endpoint store is shared with the check-ins --------------------------------------------------------

    def test_changes_wait_for_a_check_in_that_is_being_saved(self) -> None:
        done = threading.Event()

        def change() -> None:
            self.go("POST", "agent/role", {"agent_id": "syn-lin-a", "role": "server"})
            done.set()

        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            t = threading.Thread(target=change)
            t.start()
            early = done.wait(1.0)
            st["agents"]["syn-lin-a"]["last_seen"] = "synthetic"
            self.rmm._save_state(self.d, st)
        t.join(20)
        self.assertFalse(early, "written without the lock")
        ag = self.rmm._load_state(self.d)["agents"]["syn-lin-a"]
        self.assertEqual((ag["last_seen"], ag["device_role"]), ("synthetic", "server"))


class PermissionNameTests(unittest.TestCase):
    def test_every_checked_permission_is_one_a_role_can_have(self) -> None:
        """A name that is not in the list shuts everyone but the Admins out."""
        import re
        from lannoc_rmm_agent import RMM_PERMISSIONS
        root = Path(__file__).resolve().parents[1]
        for f in [root / "serve_map.py", *(root / "modules").rglob("*.py")]:
            src = f.read_text(encoding="utf-8")
            for name in re.findall(r'"(rmm_(?:view|scripting|updates?|remote|agent_admin|unattended|exec)\w*)"', src if "check_rmm_permission" in src or "allowed(" in src else ""):
                self.assertIn(name, RMM_PERMISSIONS, f.name)


if __name__ == "__main__":
    unittest.main()
