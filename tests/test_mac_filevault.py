"""Macs: the state their inventory scan reports, turning FileVault on, and how its new recovery key reaches Z9. The scripts
run here with made-up macOS commands; nothing is encrypted."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import z9_rmm_agent as rmm
import z9_rmm_filevault as fv
from z9_common import KeyedError

KEY = "SYNT-HETI-CKEY-0000-1111-2222"


class Case(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_fv_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.mac, self.win = self.agent("syn-mac", "macos"), self.agent("syn-win", "windows")

    def agent(self, name: str, os_: str) -> str:
        tok = rmm.create_enrollment_token(self.d, label="syn", allow_remote_exec=True)["token"]
        return rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": name, "os": os_, "agent_version": "5.40.0", "allow_remote_exec": True})["agent_id"]

    def check_in(self, on: bool) -> None:
        rmm.ingest_agent_telemetry(self.d, self.mac, {"critical_events": ["FileVault: FileVault is " + ("On." if on else "Off.")]})

    def commands(self, name: str) -> list[dict]:
        return [c for c in rmm._load_state(self.d)["commands"].values() if name in c["script_name"]]

    def edit(self, change) -> None:
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            change(st)
            rmm._save_state(self.d, st)

    def finish(self, cmd_id: str, status: str = "completed", **more) -> None:
        self.edit(lambda st: st["commands"][cmd_id].update(status=status, **more))

    def row(self) -> dict:
        return next(i for i in fv.get_macos_posture_summary(self.d)["items"] if i["agent_id"] == self.mac)


class PostureTests(Case):
    def report(self, **posture) -> None:
        self.assertTrue(rmm.handle_script_callback(self.d, self.mac, {"action": "report_inventory", "encryption": {"status": "encrypted", "method": "FileVault"}, "posture": posture})["ok"])

    def test_the_scan_shows_the_state_and_keeps_the_key(self) -> None:
        fv.store_filevault_escrow(self.d, self.mac, recovery_key=KEY)
        self.report(sip_enabled=True, gatekeeper_enabled=False, firewall_enabled=None, mdm_enrolled=True, mdm_vendor="mdm.example.com")
        r = self.row()
        self.assertEqual([r[k] for k in ("sip_enabled", "gatekeeper_enabled", "firewall_enabled", "mdm_enrolled", "mdm_vendor", "has_escrow_key")],
                         [True, False, None, True, "mdm.example.com", True])
        self.report(mdm_enrolled=False)
        self.assertEqual((self.row()["mdm_vendor"], self.row()["sip_enabled"]), ("", True))

    def test_the_daily_scan_writes_no_line_when_nothing_changed(self) -> None:
        def lines() -> int:
            return sum('"rmm_filevault_escrow"' in x for x in (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8").splitlines())
        self.report(sip_enabled=True)
        self.report(sip_enabled=True)
        self.assertEqual(lines(), 1)
        self.report(sip_enabled=False)
        self.assertEqual(lines(), 2)

    def test_a_windows_key_still_goes_where_it_went(self) -> None:
        res = rmm.handle_script_callback(self.d, self.win, {"action": "report_inventory", "encryption": {"status": "encrypted", "recovery_key": "111111-222222"}})
        self.assertNotIn("key_saved", res)
        self.assertTrue(rmm._load_state(self.d)["agents"][self.win]["escrow_recovery_key"])
        self.assertFalse((self.d / "rmm_filevault_escrow.json").exists())


class TurnOnTests(Case):
    def plan(self, on: bool = True) -> str:
        return fv.plan_filevault(self.d, self.mac, on, actor="syn-tech")["command_id"]

    def test_from_the_button_to_the_key(self) -> None:
        self.check_in(False)
        cid = self.plan()
        self.assertEqual(self.row()["plan"], {"state": "sent"})
        self.finish(cid)
        self.check_in(False)
        self.assertEqual((self.row()["plan"], self.commands("collect")), ({"state": "waiting"}, []))
        self.check_in(True)
        self.check_in(True)
        self.assertEqual((self.row()["plan"], len(self.commands("collect"))), ({"state": "collecting"}, 1))
        res = rmm.handle_script_callback(self.d, self.mac, {"action": "report_inventory", "encryption": {"status": "encrypted", "method": "FileVault", "recovery_key": KEY}})
        self.assertTrue(res["key_saved"])
        self.assertEqual((self.row()["plan"], self.row()["key_hint"]), ({}, "****-2222"))
        self.assertEqual(fv.reveal_filevault_key(self.d, self.mac)["recovery_key"], KEY)
        for f in self.d.rglob("*"):
            if f.is_file():
                self.assertNotIn(KEY.encode(), f.read_bytes(), f.name)
        self.edit(lambda st: st["agents"][self.mac].update(fv_key_try_ts=0))
        self.check_in(True)
        self.assertEqual(len(self.commands("collect")), 1, "asked again although the key is here")

    def test_it_gives_up_and_says_so(self) -> None:
        self.check_in(False)
        self.finish(self.plan())
        for _ in range(fv.PICKUP_TRIES + 3):
            self.edit(lambda st: st["agents"][self.mac].update(fv_key_try_ts=0))
            self.check_in(True)
        self.assertEqual((len(self.commands("collect")), self.row()["plan"]), (fv.PICKUP_TRIES, {"state": "missed"}))

    def test_failed_and_cancelled(self) -> None:
        self.check_in(False)
        self.finish(self.plan(), "failed", stderr="no authorization")
        self.assertEqual(self.row()["plan"], {"state": "failed", "error": "no authorization"})
        self.finish(self.plan())
        self.finish(self.plan(on=False))
        self.assertEqual(self.row()["plan"], {})

    def test_only_a_mac_without_filevault(self) -> None:
        self.check_in(True)
        for aid in (self.mac, self.win):
            with self.assertRaises(KeyedError) as e:
                fv.plan_filevault(self.d, aid, True)
            self.assertEqual(e.exception.key, "fvErrMac")
        self.assertEqual(self.commands("FileVault:"), [])


@unittest.skipUnless(shutil.which("sh"), "no sh on this computer")
class ScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_fvsh_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.sent, self.log = self.d / "sent.json", self.d / "calls.txt"
        self.fake("plutil", 'case "$*" in *agent_token*) echo tok ;; *"extract server"*) echo https://z9.example ;; *xml1*) cat "${5}" ;; esac')
        self.curl('{"ok": true, "action": "report_inventory", "key_saved": true}')

    def fake(self, name: str, body: str) -> None:
        f = self.d / name
        f.write_bytes(f"#!/bin/sh\n{body}\n".encode())
        f.chmod(0o755)

    def curl(self, answer: str) -> None:
        self.fake("curl", f"cat >'{self.sent.as_posix()}'; echo '{answer}'")

    def run_sh(self, script: str) -> subprocess.CompletedProcess:
        script = script.replace("/usr/libexec/ApplicationFirewall/", "").replace("/Library/Application Support/LAN-NOC", (self.d / "app support").as_posix())
        return subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=60, env={**os.environ, "PATH": str(self.d) + os.pathsep + os.environ["PATH"]})

    def test_what_the_scan_makes_of_the_answers_of_macos(self) -> None:
        cases = (
            (("System Integrity Protection status: enabled.", "assessments enabled", "Firewall is enabled. (State = 1)", "Enrolled via DEP: No\nMDM enrollment: Yes (User Approved)\nMDM server: https://mdm.example.com:443/checkin"),
             {"sip_enabled": True, "gatekeeper_enabled": True, "firewall_enabled": True, "mdm_enrolled": True, "mdm_vendor": "mdm.example.com"}),
            (("System Integrity Protection status: disabled.", "assessments disabled", "Firewall is disabled. (State = 0)", "Enrolled via DEP: No\nMDM enrollment: No"),
             {"sip_enabled": False, "gatekeeper_enabled": False, "firewall_enabled": False, "mdm_enrolled": False, "mdm_vendor": ""}),
            (("System Integrity Protection status: unknown (Custom Configuration).", "", "Firewall is blocking all non-essential incoming connections. (State = 2)", ""),
             {"sip_enabled": None, "gatekeeper_enabled": None, "firewall_enabled": True, "mdm_enrolled": None, "mdm_vendor": ""}),
        )
        for (sip, gk, fw, mdm), want in cases:
            for name, said in (("csrutil", sip), ("spctl", gk), ("socketfilterfw", fw), ("profiles", mdm), ("fdesetup", "FileVault is On."), ("sw_vers", "15"), ("pmset", ""), ("dscl", "")):
                self.fake(name, f"cat <<'EOT'\n{said}\nEOT")
            r = self.run_sh(rmm._inventory_command("macos")[1])
            self.assertEqual(r.returncode, 0, r.stderr)
            sent = json.loads(self.sent.read_text(encoding="utf-8"))
            self.assertEqual((sent["posture"], sent["encryption"]["status"]), (want, "encrypted"))

    def key_file(self, key: str = KEY) -> Path:
        f = self.d / "app support" / "filevault.plist"
        f.parent.mkdir(exist_ok=True)
        f.write_text(f"<dict>\n<key>HardwareUUID</key>\n<string>00000000-0000-0000-0000-000000000000</string>\n<key>RecoveryKey</key>\n<string>{key}</string>\n</dict>\n", encoding="utf-8")
        return f

    def test_the_key_file_goes_only_when_z9_has_the_key(self) -> None:
        f = self.key_file()
        for answer, gone in (('{"ok": false, "error": "x"}', False), ("", False), ('{"ok": true, "key_saved": true}', True)):
            self.curl(answer)
            r = self.run_sh(fv._pickup_script())
            self.assertEqual((r.returncode == 0, f.exists()), (gone, not gone), r)
            self.assertEqual(json.loads(self.sent.read_text(encoding="utf-8"))["encryption"]["recovery_key"], KEY)
            self.assertNotIn(KEY, r.stdout + r.stderr)
        self.assertEqual(self.run_sh(fv._pickup_script()).returncode, 1)

    def test_a_file_without_a_key_stays(self) -> None:
        f = self.key_file("none")
        self.assertEqual(self.run_sh(fv._pickup_script()).returncode, 1)
        self.assertTrue(f.exists())
        self.assertFalse(self.sent.exists())

    def test_nothing_is_done_to_a_mac_with_filevault_on(self) -> None:
        """"fdesetup disable" would turn it off."""
        for state, runs in (("On", False), ("Off", True)):
            for script, verb in ((fv._ENABLE_SH, "enable -defer"), (fv._CANCEL_SH, "disable")):
                self.log.unlink(missing_ok=True)
                self.fake("fdesetup", f"""[ "$1" = status ] && {{ echo 'FileVault is {state}.'; exit 0; }}; echo "$*" >>'{self.log.as_posix()}'""")
                r = self.run_sh(script)
                self.assertEqual((r.returncode == 0, self.log.exists() and verb in self.log.read_text(encoding="utf-8")), (runs, runs), r)
        self.fake("fdesetup", "[ \"$1\" = status ] && { echo 'FileVault is Off.'; exit 0; }; echo refused >&2; exit 20")
        self.assertEqual(self.run_sh(fv._ENABLE_SH).returncode, 20)


if __name__ == "__main__":
    unittest.main()
