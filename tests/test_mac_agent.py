"""What the server sends a Mac: nothing in it writes to a name in /tmp that another user can guess, the file manager uses
the agent that runs, Remote Desktop gets the certificate pin, and log times say which time zone they are in."""
import _paths  # noqa: F401
import re
import tempfile
import unittest
from pathlib import Path

import lannoc_file_relay as fr
import lannoc_rmm_agent as rmm
import lannoc_rmm_fleet as fleet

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
            sid = fr.start_session(d, aid, "syn", "")["session_id"]
            self.addCleanup(fr._SESS.pop, sid, None)
            script = [c["script"] for c in rmm._load_state(d)["commands"].values() if sid in c["script"]][0]
            self.assertLess(script.index('-p "$PPID"'), script.index("LAN NOC Agent.app"))

    def test_log_times_are_kept_in_utc(self):
        self.assertIn("date +%z", fleet.build_log_tail_script("macos")[1])
        with tempfile.TemporaryDirectory(prefix="z9_mac_") as tmp:
            res = fleet.store_log_snapshot(Path(tmp), "syn", "macOS", [
                {"ts": "2026-12-23T01:30:00+02:00", "message": "a"}, {"ts": "2026-12-23T10:00:00Z", "message": "b"}, {"ts": "odd", "message": "c"}])
            self.assertEqual([e["ts"] for e in res["snapshot"]["entries"]], ["2026-12-22T23:30:00Z", "2026-12-23T10:00:00Z", "odd"])


if __name__ == "__main__":
    unittest.main()
