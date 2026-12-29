"""The routes of the endpoint tools window (/api/v59/*): probe mode, files, registry and config editor, app catalog, USB
guard, FileVault. Synthetic endpoints of two customers; commands are queued in the test's own data folder and never run,
except the registry script, which runs on Windows against a made-up key."""
from __future__ import annotations

import tempfile
import shutil
import base64
import json
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

from live_server import LiveServerCase
import z9_rmm_usb_guard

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
        import z9_rmm_agent as rmm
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
        hdr = {"X-Z9-Rmm-Group": group, **({"X-Z9-StepUp-Token": self.step} if step else {})}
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
            "files/list": {"agent_id": "syn-lin-a", "path": "/etc"},
            "files/download": {"agent_id": "syn-lin-a", "path": "/etc/shadow"},
            "files/upload": {"agent_id": "syn-lin-a", "dest_path": "/tmp/x", "content_b64": "eA=="},
            "config/read": CFG, "config/write": CFG, "config/rollback": {"snapshot_id": "cfg_x"},
            "software/save": {"name": "Syn"}, "software/deploy": {"app_id": "app_git", "agent_ids": ["syn-lin-a"]},
            "agent/role": {"agent_id": "syn-lin-a", "role": "server"},
            "usb/policy": {"agent_id": "syn-lin-a", "action": "disable_removable"}, "usb/event": {"agent_id": "syn-lin-a"}, "usb/log": {"agent_id": "syn-lin-a", "on": True},
            "macos/filevault/escrow": {"agent_id": "syn-mac-a", "recovery_key": "SYNT-HETI-CKEY"},
            "macos/filevault/reveal": {"agent_id": "syn-mac-a"}, "macos/filevault/enable": {"agent_id": "syn-mac-a"},
        }
        for path, body in posts.items():
            with self.subTest(path):
                st, res = self.go("POST", path, body, group=VIEWER)
                self.assertEqual((st, res.get("error_key")), (403, "rmmErrNoPermission"), res)
        self.assertEqual(self.commands(), [])
        for path in ("/api/v63/rmm/merge", "/api/v63/rmm/unmerge"):  # they shared the check that never refused
            st, raw, _ = self.raw("POST", path, {"primary_agent_id": "syn-lin-a", "duplicate_agent_id": "syn-win-a"}, headers={"X-Z9-Rmm-Group": VIEWER})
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
                           "macos/filevault/enable": {"agent_id": "syn-mac-a"},
                           "macos/filevault/reveal": {"agent_id": "syn-mac-a"}}.items():
            with self.subTest(path):
                st, res = self.go("POST", path, body, step=False)
                self.assertEqual((st, res.get("step_up_required"), res.get("error_key")), (403, True, "commonStepUpNeeded"), res)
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
        self.assertEqual(self.go("POST", "agent-probe/toggle", {"agent_id": "syn-lin-b", "enabled": True}, group=TECH_A)[0], 403)
        self.go("POST", "macos/filevault/escrow", {"agent_id": "syn-lin-b", "recovery_key": "SYNT-HETI-CKEY"})
        n = len(self.commands())
        self.assertEqual(self.go("POST", "config/rollback", {"snapshot_id": res["snapshot"]["id"]}, group=TECH_A)[0], 403)
        self.assertEqual(len(self.commands()), n)
        self.assertEqual(self.go("GET", "config-snapshots", group=TECH_A)[1]["snapshots"], [])
        self.assertNotIn("syn-lin-b", json.dumps(self.go("GET", "probe-discoveries", group=TECH_A)[1]))
        self.assertEqual([m["agent_id"] for m in self.go("GET", "macos/posture", group=TECH_A)[1]["items"]], ["syn-mac-a"])
        deps = self.go("GET", "software-catalog", group=TECH_A)[1]["deployments"]
        self.assertNotIn("syn-lin-b", json.dumps(deps))
        self.assertIn("syn-lin-a", json.dumps(deps))
        # The administrator sees all of it.
        self.assertEqual([len(self.go("GET", p)[1][k]) for p, k in (("config-snapshots", "snapshots"), ("macos/posture", "items"))], [1, 2])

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
            self.assertEqual(self.audit(action)["actor"], "Emergency code")
        self.assertEqual(self.commands()[0]["actor"], "Emergency code")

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
        self.assertEqual((st, res["ok"], res.get("error_key")), (400, False, "commonErrRemoteExecDisabled"), res)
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
        # Switched off for Macs, whatever their agent says; the code stays and is still checked.
        self.set_agent("syn-mac-a", features=["usb-guard"], device_role="server")
        for action in z9_rmm_usb_guard.MODES:
            st, res = self.go("POST", "usb/policy", {"agent_id": "syn-mac-a", "action": action, "confirm_hid_lockout": True})
            self.assertEqual((st, res.get("error_key")), (400, "epErrUsbMac"), res)
        self.assertEqual(self.commands(), [])
        on = mock.patch.object(z9_rmm_usb_guard, "MAC_BLOCK", True)
        on.start()
        self.addCleanup(on.stop)
        self.set_agent("syn-mac-a", features=[])
        st, res = self.go("POST", "usb/policy", {"agent_id": "syn-mac-a", "action": "disable_removable"})
        self.assertEqual((st, res.get("error_key")), (400, "updCacheErrOld"), res)
        self.set_agent("syn-mac-a", features=["usb-guard"], device_role="server")
        st, res = self.go("POST", "usb/policy", {"agent_id": "syn-mac-a", "action": "disable_all_usb_server", "confirm_hid_lockout": True})
        self.assertEqual((st, res.get("error_key")), (400, "epErrUsbMacAll"), res)
        self.assertEqual(self.commands(), [])
        self.assertEqual(self.go("POST", "usb/policy", {"agent_id": "syn-mac-a", "action": "disable_removable"})[0], 200)
        self.assertIn("LAN-NOC/usb-block", self.commands()[-1]["script"])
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

    @unittest.skipUnless(shutil.which("sh"), "needs sh")
    def test_allow_wakes_what_was_plugged_in_while_all_ports_were_off(self) -> None:
        """Seen on a real server: the device stayed refused until it was unplugged and plugged in again."""
        import z9_rmm_usb_guard as guard
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            port, stick, part = root / "usb1", root / "1-2", root / "1-2_part"
            for d in (port, stick, part):
                d.mkdir()
            # No real drive, network connection or service of the computer that runs the test is touched.
            stubs = f"systemctl() {{ echo \"$*\" >> {root.as_posix()}/systemctl.log; }}; lsblk() {{ :; }}\n"

            def run(action: str) -> None:
                script = guard._usb_script(action, "linux")[1]
                for old, new in (("/sys/bus/usb/devices", root.as_posix()), ("/run/", root.as_posix() + "/"), ("/etc/modprobe.d/", root.as_posix() + "/"),
                                 ("modprobe ", ": "), ("sleep 2", ":"), ("/sys/class/net", root.as_posix() + "/net"), ("/sys/block", root.as_posix() + "/block"),
                                 ("/usr/local/lib/", root.as_posix() + "/"), ("/etc/systemd/system/", root.as_posix() + "/"), ("sh " + root.as_posix(), ". " + root.as_posix()),
                                 ("ExecStart=/bin/. ", "ExecStart=/bin/sh ")):
                    script = script.replace(old, new)
                p = subprocess.run(["sh", "-c", stubs + script], capture_output=True, timeout=60)
                self.assertEqual(p.returncode, 0, p.stderr)

            def auth() -> str:
                return (stick / "authorized").read_text().strip()

            (port / "authorized_default").write_text("1\n")
            (stick / "authorized").write_text("0\n")
            run("enable_removable")
            self.assertEqual(auth(), "0", "refused by another program: not ours to wake")
            (stick / "authorized").write_text("1\n")
            run("disable_all_usb_server")
            self.assertEqual((auth(), (port / "authorized_default").read_text().strip()), ("0", "0"), "also what is plugged in already")
            self.assertIn("ExecStart=/bin/sh", (root / "z9-usb-off.service").read_text(), "and again after a restart")
            self.assertIn("authorized_default", (root / "z9-usb-off.sh").read_text())
            run("enable_removable")
            self.assertFalse((root / "z9-usb-off.service").exists())
            self.assertIn("disable z9-usb-off.service", (root / "systemctl.log").read_text())
            self.assertEqual((auth(), (port / "authorized_default").read_text().strip()), ("1", "1"))
            (stick / "authorized").write_text("0\n")
            run("enable_removable")
            self.assertEqual(auth(), "0", "the mark is gone after it was used once")

    def set_agent(self, aid: str, **fields: object) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"][aid].update(fields)
            self.rmm._save_state(self.d, st)

    def test_the_usb_log(self) -> None:
        import z9_rmm_usb_guard as guard
        aid, stick, mouse = "syn-win-a", {"vid": "0781", "pid": "5581", "serial": "SYN1", "product": "Syn Stick", "storage": True}, {"vid": "046d", "pid": "c077"}
        self.set_agent(aid, features=[])
        self.assertEqual(self.go("POST", "usb/log", {"agent_id": aid, "on": True})[1]["error_key"], "updCacheErrOld")
        self.set_agent(aid, features=["usb-log"])

        def report(*devices: dict, refused: tuple = ()) -> list:
            ag = {**self.rmm._load_state(self.d)["agents"][aid], "agent_id": aid}
            guard.store_usb_report(self.d, ag, {"devices": list(devices), "refused": list(refused)})
            return [(e["action"], e["product"]) for e in self.usb(aid)["events"]]
        self.assertEqual(report(stick), [], "the log is off")
        self.assertEqual(self.usb(aid)["devices"], [])
        self.assertEqual(self.go("POST", "usb/log", {"agent_id": aid, "on": True})[0], 200)
        self.assertEqual(report(mouse), [], "what was there at first is no news")
        self.assertEqual(sorted(report(mouse, mouse, stick)), [("attached", "Syn Stick"), ("attached", "USB Device")], "a second one of the same kind counts")
        self.assertEqual(report(mouse, stick, refused=("Syn Drive",))[:2], [("detached", "USB Device"), ("blocked", "Syn Drive")])
        self.assertTrue(self.usb(aid)["devices"][1]["storage"])
        self.go("POST", "usb/log", {"agent_id": aid, "on": False})
        self.assertEqual((self.usb(aid)["devices"], self.usb(aid)["log"]["on"]), ([], False))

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

    # --- what a command really changed --------------------------------------------------------------------------

    def finish(self, aid: str, exit_code: int = 0, **out: str) -> None:
        """The endpoint answers its newest command."""
        cid = [c["cmd_id"] for c in self.commands() if c["agent_id"] == aid][-1]
        self.rmm.submit_command_result(self.d, aid, {"cmd_id": cid, "exit_code": exit_code, **out})

    def usb(self, aid: str) -> dict:
        return self.go("GET", f"usb/policy?agent_id={aid}")[1]

    def test_the_usb_state_follows_what_the_endpoint_did(self) -> None:
        aid = "syn-lin-a"
        self.go("POST", "usb/policy", {"agent_id": aid, "action": "disable_removable"})
        res = self.usb(aid)
        self.assertEqual((res["policy"]["mode"], res["pending"]), ("allow", "removable_blocked"), "only queued")
        self.finish(aid, 1, stderr="synthetic")
        self.assertEqual((self.usb(aid)["policy"]["mode"], self.usb(aid)["pending"]), ("allow", ""))
        self.go("POST", "usb/policy", {"agent_id": aid, "action": "disable_removable"})
        self.finish(aid)
        self.assertEqual(self.usb(aid)["policy"]["mode"], "removable_blocked")
        # The 30 minutes start when the endpoint opens USB, not when the command was queued.
        self.go("POST", "usb/policy", {"agent_id": aid, "action": "grant_temp_30m"})
        self.assertEqual(self.usb(aid)["policy"]["mode"], "removable_blocked")
        self.finish(aid)
        res = self.usb(aid)["policy"]
        self.assertEqual((res["mode"], bool(res["temp_grant_expires_at"])), ("temp_30m_grant", True))

    def test_usb_scripts(self) -> None:
        def script(aid: str, action: str) -> str:
            st, res = self.go("POST", "usb/policy", {"agent_id": aid, "action": action})
            self.assertEqual(st, 200, res)
            return self.commands()[-1]["script"]
        # Fast USB drives use another driver than USBSTOR.
        self.assertIn("UASPStor", script("syn-win-a", "disable_removable"))
        # Turned back on for good during the 30 minutes: nothing may block it afterwards.
        self.assertIn("Unregister-ScheduledTask", script("syn-win-a", "enable_removable"))
        self.assertIn("rm -f /run/lannoc-usb-grant", script("syn-lin-a", "enable_removable"))
        # A restart during the 30 minutes: the block is on disk all the time.
        sh = script("syn-lin-a", "grant_temp_30m")
        self.assertLess(sh.index("/etc/modprobe.d/lannoc-usb-block.conf"), sh.index("sleep 1800"))
        self.assertNotIn("rm -f /etc/modprobe.d", sh)
        # The uas driver holds usb-storage: it goes first.
        sh = script("syn-lin-a", "disable_removable")
        self.assertLess(sh.index("modprobe -r uas"), sh.index("modprobe -r usb-storage"))

    def test_a_role_is_found_from_what_agents_really_send(self) -> None:
        def role(**fields: str) -> str:
            with self.rmm._STATE_LOCK:
                st = self.rmm._load_state(self.d)
                st["agents"]["syn-win-a"].update({"os": "", "os_version": "", "form_factor": "", "device_role": "workstation", **fields})
                self.rmm._save_state(self.d, st)
            return self.go("POST", "agent/role", {"agent_id": "syn-win-a", "role": "auto"})[1]["device_role"]
        self.assertEqual(role(os="windows", os_version="Microsoft Windows Server 2025 Standard"), "server")
        self.assertEqual(role(os="linux", os_version="Debian GNU/Linux 12", form_factor="VM"), "server")
        self.assertEqual(role(os="windows", os_version="Windows 11 Pro"), "workstation")
        self.assertEqual(role(os="linux", os_version="Ubuntu 24.04 LTS", form_factor="Laptop"), "workstation")

    def test_config_values_arrive_as_written(self) -> None:
        reg = {"agent_id": "syn-win-a", "target_kind": "registry", "key_or_path": "HKLM:\\SOFTWARE\\Syn", "value_name": "V"}
        st, res = self.go("POST", "config/write", {**reg, "new_value": 0, "old_value": 1})
        self.assertEqual((st, res["snapshot"]["new_value"], res["snapshot"]["old_value"]), (200, "0", "1"))
        # PowerShell ends a string at a typographic quote too.
        self.go("POST", "config/write", {**reg, "new_value": "it\u2019s; Remove-Item x"})
        self.assertIn("it\u2019\u2019s", self.commands()[-1]["script"])
        # These two have no drive letter in PowerShell.
        self.go("POST", "config/read", {**reg, "key_or_path": "HKU:\\.DEFAULT\\Syn"})
        self.assertIn("Registry::HKEY_USERS", self.commands()[-1]["script"])

    def test_config_refusals(self) -> None:
        n = len(self.commands())
        for body, key in ({**CFG, "new_value": ""}, "epErrNoNewValue"), ({**CFG, "agent_id": "syn-win-a"}, "epErrKindOs"), \
                ({**CFG, "target_kind": "registry", "key_or_path": "HKLM:\\X", "value_name": "v"}, "epErrKindOs"), \
                ({**CFG, "key_or_path": "/home/x"}, "epErrEtcPath"), ({**CFG, "agent_id": "syn-gone"}, "commonErrAgentNotFound"), \
                ({**CFG, "target_kind": "sysctl", "key_or_path": "a b"}, "epErrSysctlKey"):
            with self.subTest(key):
                st, res = self.go("POST", "config/write", body)
                self.assertEqual((st, res.get("error_key")), (400, key), res)
        self.assertEqual(len(self.commands()), n)

    def test_a_rollback_counts_once_the_endpoint_did_it(self) -> None:
        def row(sid: str) -> dict:
            return next(r for r in self.go("GET", "config-snapshots")[1]["snapshots"] if r["id"] == sid)
        sid = self.go("POST", "config/write", CFG)[1]["snapshot"]["id"]
        self.finish("syn-lin-a")
        self.assertEqual(row(sid)["state"], "applied")
        back = self.go("POST", "config/rollback", {"snapshot_id": sid})[1]["snapshot"]["id"]
        self.finish("syn-lin-a", 1)
        self.assertEqual((row(sid)["rolled_back"], row(back)["state"]), (False, "failed"))
        self.go("POST", "config/rollback", {"snapshot_id": sid})
        self.finish("syn-lin-a")
        self.assertTrue(row(sid)["rolled_back"])

    def test_a_customer_with_older_changes_still_sees_them(self) -> None:
        rows = [{"id": "cfg_a", "agent_id": "syn-lin-a"}] + [{"id": f"cfg_{i}", "agent_id": "syn-lin-b"} for i in range(120)]
        (self.d / "rmm_config_snapshots.json").write_text(json.dumps(rows), encoding="utf-8")
        self.assertEqual([r["id"] for r in self.go("GET", "config-snapshots", group=TECH_A)[1]["snapshots"]], ["cfg_a"])

    def test_file_commands_fit_the_system(self) -> None:
        def sent(path: str, body: dict) -> str:
            st, res = self.go("POST", path, body)
            self.assertEqual(st, 200, res)
            return self.commands()[-1]["script"]
        self.assertIn("< '/tmp/x'", sent("files/download", {"agent_id": "syn-mac-a", "path": "/tmp/x"}).split("base64")[1], "a Mac's base64 takes no file name")
        self.assertIn("shasum -a 256", sent("files/upload", {"agent_id": "syn-mac-a", "dest_path": "/tmp/x", "content_b64": "eA=="}))
        self.assertIn("/$n", sent("files/upload", {"agent_id": "syn-lin-a", "dest_path": "/tmp", "content_b64": "eA==", "file_name": "syn.txt"}))
        self.assertIn("a\u2019\u2019b", sent("files/list", {"agent_id": "syn-win-a", "path": "C:\\a\u2019b"}))
        for path in "", "/x\ty":
            self.assertEqual(self.go("POST", "files/download", {"agent_id": "syn-lin-a", "path": path})[1].get("error_key"), "epErrPath")

    @unittest.skipUnless(sys.platform == "win32", "runs the scripts in Windows PowerShell")
    def test_file_scripts_on_windows(self) -> None:
        def run(path: str, body: dict) -> subprocess.CompletedProcess:
            self.go("POST", path, {"agent_id": "syn-win-a", **body})
            enc = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;\n" + self.commands()[-1]["script"]
            return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", enc], capture_output=True, text=True, encoding="utf-8", timeout=60)
        folder = self.d / "syn\u2019s files"
        (folder / "sub").mkdir(parents=True)
        out = run("files/upload", {"dest_path": str(folder), "file_name": "a.txt", "content_b64": base64.b64encode(b"synthetic").decode()})
        self.assertEqual((out.returncode, (folder / "a.txt").read_bytes()), (0, b"synthetic"), out.stderr)
        out = run("files/list", {"path": str(folder)})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertRegex(out.stdout, r"(?m)^d\S*  \d{4}-\d\d-\d\d \d\d:\d\d\s+sub\s*$")
        self.assertRegex(out.stdout, r"(?m) 9  a\.txt\s*$")
        out = run("files/download", {"path": str(folder / "a.txt")})
        self.assertEqual(base64.b64decode(out.stdout), b"synthetic")
        self.assertNotEqual(run("files/download", {"path": str(folder / "none")}).returncode, 0)

    # --- app installs: who gets them ----------------------------------------------------------------------------

    def test_an_app_never_goes_to_more_endpoints_than_asked(self) -> None:
        st, res = self.go("POST", "software/deploy", {"app_id": "app_git", "action": "uninstall", "agent_id": "syn-lin-a"})
        self.assertEqual((st, [c["agent_id"] for c in self.commands()]), (200, ["syn-lin-a"]), res)
        for body in ({"agent_ids": "syn-lin-a"}, {"agent_ids": None, "agent_id": ""}, {"action": "remove"}):
            with self.subTest(body):
                self.assertEqual(self.go("POST", "software/deploy", {"app_id": "app_git", **body})[0], 400)
        self.assertEqual(len(self.commands()), 1)

    def test_a_linux_app_tries_the_next_source(self) -> None:
        self.go("POST", "software/deploy", {"app_id": "app_vscode", "agent_ids": ["syn-lin-a"]})
        c = self.commands()[-1]
        self.assertIn("snap install --classic 'code'", c["script"])
        self.assertNotIn("elif command -v snap", c["script"], "only reached when apt was missing")
        self.assertGreaterEqual(c["timeout_sec"], 1800, "a large app needs more than five minutes")

    def test_own_apps_can_be_removed(self) -> None:
        self.assertEqual(self.go("POST", "software/save", {"name": "Syn"})[1].get("error_key"), "epErrPkgReq")
        app = self.go("POST", "software/save", {"name": "Syn", "apt": "syn"})[1]["app"]["id"]
        self.assertEqual(self.go("POST", "software/remove", {"id": app}, group=VIEWER)[0], 403)
        self.assertEqual(self.go("POST", "software/remove", {"id": app})[0], 200)
        self.assertNotIn(app, [a["id"] for a in self.go("GET", "software-catalog")[1]["catalog"]])
        self.assertEqual(self.go("POST", "software/remove", {"id": "app_git"})[1].get("error_key"), "epErrGone")

    # --- FileVault ----------------------------------------------------------------------------------------------

    def test_a_mac_shows_what_it_reported_and_nothing_else(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-mac-a"]["telemetry"] = {"bitlocker_active": False}
            self.rmm._save_state(self.d, st)
        row = self.go("GET", "macos/posture")[1]["items"][0]
        self.assertEqual((row["hostname"], row["filevault_enabled"], row["sip_enabled"], row["mdm_enrolled"]), ("SYN-MAC-A", False, None, None))
        self.go("POST", "macos/filevault/escrow", {"agent_id": "syn-mac-a", "recovery_key": "SYNT-HETI-CKEY-0000-1111-2222"})
        row = self.go("GET", "macos/posture", group=VIEWER)[1]["items"][0]
        self.assertEqual((row["gatekeeper_enabled"], row["has_escrow_key"], row["key_hint"]), (None, True, "****-2222"))


class PermissionNameTests(unittest.TestCase):
    def test_every_checked_permission_is_one_a_role_can_have(self) -> None:
        """A name that is not in the list shuts everyone but the Admins out."""
        import re
        from z9_rmm_agent import RMM_PERMISSIONS
        root = Path(__file__).resolve().parents[1]
        for f in [root / "serve_map.py", *(root / "modules").rglob("*.py")]:
            src = f.read_text(encoding="utf-8")
            for name in re.findall(r'"(rmm_(?:view|scripting|updates?|remote|agent_admin|unattended|exec)\w*)"', src if "check_rmm_permission" in src or "allowed(" in src else ""):
                self.assertIn(name, RMM_PERMISSIONS, f.name)


if __name__ == "__main__":
    unittest.main()
