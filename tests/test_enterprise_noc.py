"""Enterprise NOC: endpoint automation blocks, patch policies, config compliance, scorecards, ComStore and the
compliance audit chain (synthetic data)."""

from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_compliance_log
import lannoc_comstore
import lannoc_config_rules
import lannoc_endpoint_blocks
import lannoc_fleet_scorecard
import lannoc_patch_approval


class TestPhase29EnterpriseAndScale(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    # 29.1 Visual Drag-and-Drop Endpoint Automation Blocks
    def test_29_1_endpoint_blocks_and_simulation(self):
        blocks = lannoc_endpoint_blocks.get_endpoint_flow_blocks()
        types = {b["type"] for b in blocks}
        self.assertTrue({"rmm_check_disk", "rmm_clear_temp", "rmm_restart_service", "rmm_branch", "rmm_open_ticket"}.issubset(types))

        win_cmd = lannoc_endpoint_blocks.compile_endpoint_block_script("rmm_check_disk", {"drive": "D:", "min_free_pct": 20}, "windows")
        self.assertEqual(win_cmd["shell"], "powershell")
        self.assertIn("Get-PSDrive -Name 'D'", win_cmd["script"])

        lin_cmd = lannoc_endpoint_blocks.compile_endpoint_block_script("rmm_restart_service", {"service_name": "nginx"}, "linux")
        self.assertEqual(lin_cmd["shell"], "bash")
        self.assertIn("systemctl restart 'nginx'", lin_cmd["script"])

        sim = lannoc_endpoint_blocks.simulate_endpoint_chain(
            [
                {"type": "rmm_check_disk", "cfg": {"min_free_pct": 15}},
                {"type": "rmm_clear_temp", "cfg": {"older_than_days": 7}},
                {"type": "rmm_check_disk", "cfg": {"min_free_pct": 15}},
                {"type": "rmm_open_ticket", "cfg": {"subject": "Disk low"}},
            ],
            context={"disk_free_pct": 8.0},
        )
        self.assertTrue(sim["ok"])
        self.assertFalse(sim["trace"][0]["ok"])
        self.assertTrue(sim["trace"][2]["ok"])
        self.assertTrue(sim["ticket_opened"])

    # 29.3 Enterprise Patch Approval Policies
    def test_29_3_patch_policies(self):
        lannoc_patch_approval.upsert_patch_policy(
            self.data_dir,
            {
                "id": "pol-sec-3d",
                "name": "Security 3d delay",
                "categories": ["security"],
                "action": "approve",
                "delay_days": 3,
                "kb_exclude": ["KB5034441"],
                "kb_force": ["KB9999999"],
            },
        )
        # Default policy pol-security-auto has delay_days=1; delete default to test custom cleanly
        lannoc_patch_approval.delete_patch_policy(self.data_dir, "pol-security-auto")

        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB5034441", "category": "security", "age_days": 10})["decision"], "decline")
        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB9999999", "category": "other", "age_days": 0})["decision"], "approve")
        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB5000001", "category": "security", "age_days": 1})["decision"], "defer")
        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.data_dir, {"kb": "KB5000001", "category": "security", "age_days": 5})["decision"], "approve")

    # 29.4 Scheduled Config Compliance & Drift Alerts
    def test_29_4_config_compliance_and_drift(self):
        golden = "hostname core-sw1\nip ssh version 2\n"
        r1 = lannoc_config_rules.evaluate_config_compliance(self.data_dir, "sw-1", "Core-SW1", "switch", golden, set_as_golden=True)
        self.assertTrue(r1["compliant"])

        drifted = "hostname core-sw1\nip ssh version 2\ntelnet server enable\npassword 0 secret123\n"
        r2 = lannoc_config_rules.evaluate_config_compliance(self.data_dir, "sw-1", "Core-SW1", "switch", drifted)
        self.assertFalse(r2["compliant"])
        self.assertGreaterEqual(len(r2["violations"]), 2)
        self.assertEqual(len(r2["drifts"]), 1)

    # 29.5 Executive Health Scorecards
    def test_29_5_executive_scorecard(self):
        now = time.time()
        agents = [
            {"agent_id": "a1", "hostname": "SRV-01", "customer_id": "Acme", "online": True, "last_seen": now, "pending_updates": 0, "bitlocker_enabled": True, "disk_pct": 45},
            {"agent_id": "a2", "hostname": "WS-02", "customer_id": "Acme", "online": True, "last_seen": now, "pending_updates": 2, "bitlocker_enabled": False, "disk_pct": 92, "hardware_age_years": 5.2},
        ]
        sc = lannoc_fleet_scorecard.compute_executive_scorecard(agents)
        self.assertEqual(sc["total_endpoints"], 2)
        self.assertEqual(sc["patch_compliance_pct"], 50.0)
        self.assertEqual(sc["encryption_pct"], 50.0)
        self.assertEqual(len(sc["lifecycle_flags"]), 1)
        html_out = lannoc_fleet_scorecard.render_scorecard_html(sc)
        self.assertIn("Executive Health Scorecard", html_out)
        self.assertIn("Acme", html_out)

    # 29.6 ComStore & Policy-Driven Third-Party Software Catalog
    def test_29_6_comstore_catalog_and_policies(self):
        st = lannoc_comstore.get_comstore_state(self.data_dir)
        self.assertGreaterEqual(len(st["catalog"]), 10)
        pol = lannoc_comstore.upsert_comstore_policy(self.data_dir, {"name": "Workstations Standard", "policy_folder_id": "ws", "app_ids": ["app-7zip", "app-chrome", "invalid-id"]})
        self.assertEqual(pol["app_ids"], ["app-7zip", "app-chrome"])
        dep = lannoc_comstore.record_comstore_deployment(self.data_dir, "app-7zip", ["a1", "a2"], actor="admin")
        self.assertEqual(dep["item_name"], "7-Zip")

    # 29.7 Immutable Compliance Audit Chain
    def test_29_7_immutable_audit_chain_tamper_detection(self):
        lannoc_compliance_log.append_compliance_audit(self.data_dir, "admin", "rd.start", "SRV-01")
        lannoc_compliance_log.append_compliance_audit(self.data_dir, "admin", "patch.approve", "KB5001")
        res = lannoc_compliance_log.query_compliance_audit(self.data_dir)
        self.assertTrue(res["chain_valid"])
        self.assertEqual(res["total_records"], 2)

        # Tamper with record #1 and confirm SHA-256 chain verification catches it
        p = self.data_dir / "compliance_audit_chain.jsonl"
        lines = p.read_text(encoding="utf-8").splitlines()
        rec0 = json.loads(lines[0])
        rec0["actor"] = "attacker"
        lines[0] = json.dumps(rec0)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        res_tampered = lannoc_compliance_log.query_compliance_audit(self.data_dir)
        self.assertFalse(res_tampered["chain_valid"])
        self.assertEqual(res_tampered["broken_at_line"], 1)


if __name__ == "__main__":
    unittest.main()
