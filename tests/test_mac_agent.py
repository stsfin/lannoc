"""What the server sends a Mac: nothing in it writes to a name in /tmp that another user can guess, the file manager uses
the agent that runs, Remote Desktop gets the certificate pin, and log times say which time zone they are in."""
import _paths  # noqa: F401
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import z9_file_relay as fr
import z9_host_isolation as iso
import z9_rmm_agent as rmm
import z9_endpoint_logs as fleet

GUESSABLE = re.compile(r"/tmp/(?!\.com\.apple\.)[\w.-]+(?<!X)(?=[\s\"';)}]|$)")


class MacScriptTests(unittest.TestCase):
    def test_the_pattern_finds_a_fixed_name(self):
        self.assertTrue(GUESSABLE.search("brew list > /tmp/.syn-list; true"))
        self.assertFalse(GUESSABLE.search('LOG="$(mktemp /tmp/syn.XXXXXX)" || exit 1'))

    def test_root_writes_to_no_guessable_name(self):
        scripts = {
            "inventory": rmm._inventory_command("macos")[1],
            "updates": rmm._update_scan_command("macos")[1],
            "patches": rmm._build_scheduled_patch_script("macos", {}, [])[1],
            "apps": rmm.build_app_patch_script("macos", [{"brew": "git"}])[1],
            "installer": rmm.generate_macos_installer_sh("https://z9.example", "syn"),
        }
        for name, script in scripts.items():
            self.assertEqual(GUESSABLE.findall(script), [], name)

    def test_the_installer_locks_the_file_with_the_token(self):
        script = rmm.generate_macos_installer_sh("https://z9.example", "syn")
        self.assertIn('sudo chmod 0600 "$CONFIG_DIR/agent.json"', script)
        self.assertLess(script.index(" enroll "), script.index("chmod 0600"))

    def test_a_new_copy_of_the_app_is_allowed_anew(self):
        # macOS shows the permission of the old copy as on, and it does not count.
        script = rmm.generate_macos_installer_sh("https://z9.example", "syn")
        self.assertLess(script.index("codesign --force"), script.index("tccutil reset"))
        self.assertIn("for what in ScreenCapture Accessibility", script)

    def test_remote_desktop_gets_the_pin(self):
        # Its helper runs as the signed-in user, who may not read the agent's config.
        script = rmm._build_macos_rd_relay_script("rd_syn", "syn", "syn", True)
        self.assertEqual(script.count("rd-helper --server"), 2)
        self.assertEqual(script.count('--pin-sha256 "$PIN"'), 2)

    def test_the_file_manager_uses_the_agent_that_runs(self):
        with tempfile.TemporaryDirectory(prefix="z9_mac_") as tmp:
            d = Path(tmp)
            tok = rmm.create_enrollment_token(d, label="syn", allow_remote_exec=True)["token"]
            aid = rmm.register_rmm_agent(d, {"enroll_token": tok, "hostname": "syn-mac", "os": "macos", "agent_version": "5.28.0",
                                             "allow_remote_exec": True})["agent_id"]
            rmm.ingest_agent_telemetry(d, aid, {"features": ["fs-helper"]})
            sid = fr.start_session(d, aid, "syn", "ugrp_admins")["session_id"]
            self.addCleanup(fr._SESS.pop, sid, None)
            script = [c["script"] for c in rmm._load_state(d)["commands"].values() if sid in c["script"]][0]
            self.assertLess(script.index('-p "$PPID"'), script.index("LAN NOC Agent.app"))

    def test_log_times_are_kept_in_utc(self):
        self.assertIn("date +%z", fleet.build_log_tail_script("macos")[1])
        with tempfile.TemporaryDirectory(prefix="z9_mac_") as tmp:
            res = fleet.store_log_snapshot(Path(tmp), "syn", "macOS", [
                {"ts": "2026-12-23T01:30:00+02:00", "message": "a"}, {"ts": "2026-12-23T10:00:00Z", "message": "b"}, {"ts": "odd", "message": "c"}])
            self.assertEqual([e["ts"] for e in res["snapshot"]["entries"]], ["2026-12-22T23:30:00Z", "2026-12-23T10:00:00Z", "odd"])

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "needs bash")
    def test_restore_network_fails_when_the_firewall_does(self):
        # A made-up pfctl: works, refuses the rules but is off, refuses everything.
        for body, ok in (("exit 0", True), ('[ "$1" = -s ] && { echo "Status: Disabled"; exit 0; }; exit 1', True), ("exit 1", False)):
            with tempfile.TemporaryDirectory(prefix="z9_pf_") as tmp:
                pf = Path(tmp) / "pfctl"
                pf.write_text("#!/bin/sh\n" + body + "\n")
                pf.chmod(0o755)
                shell, script = iso.build_isolate_host_script("macos", False)
                r = subprocess.run([shell, "-c", script.replace("/etc/pf.z9", tmp + "/pf.z9")], capture_output=True, text=True, timeout=30,
                                   env={**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"]})
                self.assertEqual((r.returncode == 0, "OK:unisolated" in r.stdout), (ok, ok), (body, r))

    def test_an_update_replaces_the_program_and_not_the_link_to_it(self):
        from _rust_src import find_rust_file_containing
        upd_src = find_rust_file_containing("fn apply_signed_self_update")
        update = upd_src[upd_src.index("fn apply_signed_self_update"):]
        self.assertIn("let exe = program_file()", update[:update.index("\nfn ")])
        run_src = find_rust_file_containing("fn run_agent(")
        self.assertIn("renew_app_copy();", run_src[run_src.index("fn run_agent("):])

    def test_a_check_in_does_not_wait_for_a_search_for_updates(self):
        # Without a network the package tools hang, and an isolated endpoint could not be restored.
        from _rust_src import all_rust_source
        src = all_rust_source()
        parts = re.split(r"(?m)^(?=(?:pub(?:\([^)]*\))? )?fn )", src)
        for part in parts:
            if re.search(r'run_capture\("(?:softwareupdate|apt|checkupdates|pacman|zypper|apk|flatpak|snap|sudo)"|WU_SCAN_PS\]', part):
                self.assertRegex(part, r"^(?:pub(?:\([^)]*\))? )?fn scan_updates\(", part[:80])
        self.assertEqual(len(re.findall(r"(?<!fn )\bscan_updates\(\)", src)), 1)  # only the thread calls it

    def test_the_guide_names_the_app_that_asks_for_the_permissions(self):
        # macOS lists the app bundle; a switch for the old program has no effect.
        root = Path(__file__).resolve().parents[1]
        app = "/Library/Application Support/LAN-NOC/LAN NOC Agent.app"
        guide = (root / "modules" / "rmm" / "z9-remote-desktop-no-picture.js").read_text(encoding="utf-8")
        self.assertIn('1: sos ? "Z9 Support" : "LAN NOC Agent"', guide)
        for pack in sorted((root / "lang").glob("z9-i18n-??.js")):
            texts = dict(re.findall(r'"(rdNoPicGuide\w+)": "(.*)",', pack.read_text(encoding="utf-8")))
            self.assertIn("{1}", texts["rdNoPicGuide2"], pack.name)
            self.assertIn(app, texts["rdNoPicGuide3"], pack.name)
            self.assertIn("lannoc-agent", texts["rdNoPicGuideOld"], pack.name)

    def test_the_settings_window_does_not_cover_the_question(self):
        from _rust_src import all_rust_source, find_rust_file_containing
        src = find_rust_file_containing("fn missing_permissions(")
        ask = src[src.index("fn missing_permissions("):src.index("fn open_screen_recording_settings(")]
        self.assertNotIn("Privacy_ScreenCapture", ask)
        self.assertRegex(all_rust_source(), r'any\(\|x\| x == "screen"\) && !last\.iter\(\)\.any\(\|x\| x == "accessibility"\) \{\s+open_screen_recording_settings\(\);')


if __name__ == "__main__":
    unittest.main()
