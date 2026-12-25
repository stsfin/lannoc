"""Synthetic tests for CIS Level 1 & NIS2 hardening score and 'Fix all safe items' guardrails."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_server
import lannoc_cis_benchmark as cis


class TestCisBenchmark(unittest.TestCase):
    def test_windows_and_linux_scoring_and_safe_fix_only(self) -> None:
        win_ag = {
            "agent_id": "agt_w1",
            "hostname": "WIN-SRV1",
            "os": "windows",
            "online": True,
            "bitlocker_active": False,
            "cis_audit": {"firewall": True, "smbv1_disabled": False, "rdp_nla": False, "uac_enabled": True},
        }
        lin_ag = {
            "agent_id": "agt_l1",
            "hostname": "UBU-01",
            "os": "linux",
            "online": True,
            "cis_audit": {"firewall": False, "ssh_root_login": False, "unattended_upgrades": False},
        }
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            with mock.patch.object(cis, "fleet_agents", return_value=[win_ag, lin_ag]):
                fleet = cis.evaluate_fleet_cis(dd)
                self.assertEqual(fleet["endpoint_count"], 2)
                w_row = next(r for r in fleet["endpoints"] if r["agent_id"] == "agt_w1")
                self.assertEqual(w_row["passed"], 2)
                self.assertEqual(w_row["failed"], 3)
                self.assertEqual(w_row["score_pct"], 40.0)
                # BitLocker is NOT in safe_fixable!
                self.assertEqual(set(w_row["safe_fixable"]), {"smbv1_disabled", "rdp_nla"})

                # Fix all safe items on Windows: dispatches SMBv1 + RDP NLA, refuses disk_encryption
                sent = []
                res_w = cis.fix_safe_cis_items(
                    dd, "agt_w1", actor="admin",
                    check_ids=["smbv1_disabled", "rdp_nla", "disk_encryption"],
                    dispatch_fn=lambda aid, sh, scr, lbl: (sent.append((aid, sh, scr, lbl)) or {"ok": True}),
                )
                self.assertTrue(res_w["ok"])
                self.assertEqual(set(res_w["dispatched_checks"]), {"smbv1_disabled", "rdp_nla"})
                self.assertEqual(res_w["skipped_unsafe"], ["disk_encryption"])
                self.assertIn("EnableSMB1Protocol", sent[0][2])
                self.assertIn("UserAuthentication", sent[0][2])

                # Fix all safe items on Linux: dispatches firewall + unattended_upgrades, skips ssh_root_login
                sent.clear()
                res_l = cis.fix_safe_cis_items(
                    dd, "agt_l1", actor="admin",
                    dispatch_fn=lambda aid, sh, scr, lbl: (sent.append((aid, sh, scr, lbl)) or {"ok": True}),
                )
                self.assertEqual(set(res_l["dispatched_checks"]), {"firewall", "unattended_upgrades"})
                self.assertNotIn("ssh_root_login", res_l["dispatched_checks"])


class TestCisBenchmarkLive(live_server.LiveServerCase):
    def test_get_cis_benchmark_endpoint(self) -> None:
        st, data = self.call("GET", "/api/security/cis-benchmark")
        self.assertEqual(st, 200)
        self.assertTrue(data["ok"])
        self.assertIn("endpoints", data)


if __name__ == "__main__":
    unittest.main()
