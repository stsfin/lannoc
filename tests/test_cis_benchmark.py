"""The CIS checks: the script an endpoint gets, what it reports back, and which fixes may be sent."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_server
import z9_cis_benchmark as cis
import z9_rmm_agent as rmm

BASH = next((b for b in ("C:/Program Files/Git/bin/bash.exe", shutil.which("bash") if os.name != "nt" else "") if b and Path(b).exists()), "")
WIN = {"agent_id": "w1", "hostname": "WIN-1", "os": "windows", "online": True, "bitlocker_active": False,
       "cis_audit": {"firewall": True, "smbv1_disabled": False, "rdp_nla": False, "uac_enabled": True}}
LIN = {"agent_id": "l1", "hostname": "LIN-1", "os": "linux", "online": True,
       "cis_audit": {"firewall": False, "ssh_root_login": False, "unattended_upgrades": False}}


class FixTests(unittest.TestCase):
    def fix(self, agent, **kw):
        sent = []
        with tempfile.TemporaryDirectory() as td, mock.patch.object(cis, "fleet_agents", return_value=[agent]):
            res = cis.fix_safe_cis_items(Path(td), agent["agent_id"], dispatch_fn=lambda aid, sh, scr, lbl: sent.append(scr) or {"ok": True}, **kw)
        return res, "".join(sent)

    def test_score(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(cis, "fleet_agents", return_value=[WIN]):
            row = cis.evaluate_fleet_cis(Path(td))["endpoints"][0]
        self.assertEqual((row["passed"], row["failed"], row["score_pct"]), (2, 3, 40.0))
        self.assertEqual(set(row["safe_fixable"]), {"smbv1_disabled", "rdp_nla", "disk_encryption"})

    def test_windows_bitlocker_escrows_key_before_enabling_and_macos_filevault_stays_manual(self):
        res, script = self.fix(WIN, check_ids=["smbv1_disabled", "rdp_nla", "disk_encryption"])
        self.assertEqual((set(res["dispatched_checks"]), res["skipped_unsafe"]), ({"smbv1_disabled", "rdp_nla", "disk_encryption"}, []))
        self.assertIn("TpmReady", script)
        self.assertIn("RecoveryPasswordProtector", script)
        # Recovery key must be escrowed to Z9 BEFORE Enable-BitLocker runs
        self.assertLess(script.index("recovery_key="), script.index("Enable-BitLocker"))
        # The callback does nothing, without an error, when the agent has no settings: then the key would be lost
        self.assertLess(script.index("if (-not $script:_lmCfg) { throw"), script.index("recovery_key="))
        self.assertIn("report_cis", script, "the check runs again after the fix")

        mac = {"agent_id": "m1", "hostname": "MAC-1", "os": "macos", "online": True, "cis_audit": {"firewall": True, "disk_encryption": False}}
        mres, _ = self.fix(mac, check_ids=["disk_encryption"])
        self.assertEqual((mres["dispatched_checks"], mres["skipped_unsafe"]), ([], ["disk_encryption"]))

    def test_linux_fixes_are_lockout_safe(self):
        res, script = self.fix(LIN)
        self.assertEqual(res["dispatched_checks"], ["firewall", "ssh_root_login", "unattended_upgrades"])
        # Firewall fix must allow SSH port BEFORE enabling ufw
        self.assertIn("ufw allow", script)
        self.assertLess(script.index("ufw allow"), script.index("ufw --force enable"))
        self.assertIn("firewall-cmd --permanent --add-service=ssh", script)
        # SSH root fix must verify another sudo/wheel admin user exists and validate sshd -t
        self.assertIn("getent group", script)
        self.assertIn("sshd -t", script)
        self.assertIn("PermitRootLogin no", script)
        # sshd takes the first value it reads: 50-cloud-init.conf would win over a file that sorts after it
        self.assertIn("> /etc/ssh/sshd_config.d/00-z9-cis-root.conf", script)
        # The ports of a Z9 server on this computer stay open, and are allowed before the firewall starts
        self.assertLess(script.index("serve_map"), script.index("ufw allow"))
        if BASH:
            chk = subprocess.run([BASH, "-n"], input=script, text=True, capture_output=True, timeout=15)
            self.assertEqual(chk.returncode, 0, chk.stderr)


class ReportTests(live_server.LiveServerCase):
    def test_from_the_script_to_the_card(self):
        st = rmm._load_state(self.d)
        st["agents"]["syn"] = {"agent_id": "syn", "hostname": "syn-host", "os": "linux", "customer_id": "", "signing_key": "00" * 32, "capabilities": {"remote_exec": True}}
        rmm._save_state(self.d, st)
        report = {"action": "report_cis", "checks": {"firewall": True, "ssh_root_login": False, "unattended_upgrades": None, "rdp_nla": "yes", "made_up": True}}
        self.assertTrue(rmm.handle_script_callback(self.d, "syn", report)["ok"])
        row = next(e for e in self.call("GET", "/api/security/cis-benchmark")[1]["endpoints"] if e["agent_id"] == "syn")
        self.assertEqual((row["passed"], row["failed"], bool(row["scanned_at"])), (1, 1, True))
        states = {c["id"]: c["status"] for c in row["checks"]}
        self.assertEqual(states["unattended_upgrades"], "unknown", "what it could not tell is not a failure")
        self.assertNotIn("made_up", str(rmm._load_state(self.d)["agents"]["syn"]))

    def test_a_scan_needs_a_fresh_confirmation(self):
        st, res = self.call("POST", "/api/security/cis-benchmark/scan", {"agent_id": "syn"})
        self.assertEqual((st, res.get("step_up_required")), (403, True), res)

    @unittest.skipUnless(BASH, "no bash here")
    def test_what_the_shell_scripts_send_is_json(self):
        for kind in ("linux", "macos"):
            shell, script = cis.build_cis_audit_script(kind)
            out = subprocess.run([BASH, "-c", "_lannoc_cb() { printf '\\nCB%s\\n' \"$1\"; }\n" + script], capture_output=True, text=True, timeout=60).stdout
            sent = json.loads(next(ln[2:] for ln in out.splitlines() if ln.startswith("CB")))
            self.assertEqual((shell, sent["action"]), ("bash", "report_cis"))
            self.assertTrue(all(isinstance(v, bool) for v in sent["checks"].values()), sent)


if __name__ == "__main__":
    unittest.main()
