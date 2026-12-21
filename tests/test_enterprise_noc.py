"""Enterprise NOC: endpoint automation blocks, multi-tier tenancy, patch policies, config compliance,
scorecards, ComStore, the compliance audit chain and the bundle plan (synthetic data)."""

from __future__ import annotations

import _paths  # noqa: F401
import json
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_comstore_scale as csc
import lannoc_enterprise_ops as eops


class TestPhase29EnterpriseAndScale(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    # 29.1 Visual Drag-and-Drop Endpoint Automation Blocks
    def test_29_1_endpoint_blocks_and_simulation(self):
        blocks = csc.get_endpoint_flow_blocks()
        types = {b["type"] for b in blocks}
        self.assertTrue({"rmm_check_disk", "rmm_clear_temp", "rmm_restart_service", "rmm_branch", "rmm_open_ticket"}.issubset(types))

        win_cmd = csc.compile_endpoint_block_script("rmm_check_disk", {"drive": "D:", "min_free_pct": 20}, "windows")
        self.assertEqual(win_cmd["shell"], "powershell")
        self.assertIn("Get-PSDrive -Name 'D'", win_cmd["script"])

        lin_cmd = csc.compile_endpoint_block_script("rmm_restart_service", {"service_name": "nginx"}, "linux")
        self.assertEqual(lin_cmd["shell"], "bash")
        self.assertIn("systemctl restart 'nginx'", lin_cmd["script"])

        sim = csc.simulate_endpoint_chain(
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

    # 29.2 Multi-Tier Tenancy & Co-Managed IT Scoped RBAC
    def test_29_2_tenancy_and_comanaged_isolation(self):
        eops.update_service_org(self.data_dir, {"name": "Nordic MSP SO", "enforce_isolation": True})
        sc = eops.upsert_comanaged_scope(
            self.data_dir,
            {
                "principal": "alice@acme.fi",
                "customer_ids": ["cust-acme"],
                "site_ids": ["Helsinki"],
                "allowed_actions": ["view", "patching"],
                "read_only": False,
            },
        )
        self.assertEqual(sc["principal"], "alice@acme.fi")

        # Allowed inside customer + site + action
        r_ok = eops.check_tenant_access(self.data_dir, "alice@acme.fi", customer_id="cust-acme", site_id="Helsinki", action="patching")
        self.assertTrue(r_ok["allowed"])

        # Blocked for another customer or unauthorized action
        r_other = eops.check_tenant_access(self.data_dir, "alice@acme.fi", customer_id="cust-beta", site_id="Helsinki", action="view")
        self.assertFalse(r_other["allowed"])
        r_act = eops.check_tenant_access(self.data_dir, "alice@acme.fi", customer_id="cust-acme", site_id="Helsinki", action="remote_desktop")
        self.assertFalse(r_act["allowed"])

        agents = [
            {"agent_id": "a1", "customer_id": "cust-acme", "site": "Helsinki"},
            {"agent_id": "a2", "customer_id": "cust-beta", "site": "Oulu"},
        ]
        filtered = eops.filter_agents_for_scope(self.data_dir, agents, "alice@acme.fi")
        self.assertEqual([a["agent_id"] for a in filtered], ["a1"])

    # 29.3 Enterprise Patch Approval Policies & LAN Probe Patch Caching
    def test_29_3_patch_policies_and_cache(self):
        eops.upsert_patch_policy(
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
        eops.delete_patch_policy(self.data_dir, "pol-security-auto")

        self.assertEqual(eops.evaluate_patch_item(self.data_dir, {"kb": "KB5034441", "category": "security", "age_days": 10})["decision"], "decline")
        self.assertEqual(eops.evaluate_patch_item(self.data_dir, {"kb": "KB9999999", "category": "other", "age_days": 0})["decision"], "approve")
        self.assertEqual(eops.evaluate_patch_item(self.data_dir, {"kb": "KB5000001", "category": "security", "age_days": 1})["decision"], "defer")
        self.assertEqual(eops.evaluate_patch_item(self.data_dir, {"kb": "KB5000001", "category": "security", "age_days": 5})["decision"], "approve")

        node = eops.upsert_patch_cache_node(self.data_dir, {"probe_id": "probe-hq", "subnet": "192.168.50.0/24", "saved_mb": 420, "hit_count": 14})
        self.assertEqual(node["saved_mb"], 420)

    # 29.4 Scheduled Config Compliance & Drift Alerts
    def test_29_4_config_compliance_and_drift(self):
        golden = "hostname core-sw1\nip ssh version 2\n"
        r1 = eops.evaluate_config_compliance(self.data_dir, "sw-1", "Core-SW1", "switch", golden, set_as_golden=True)
        self.assertTrue(r1["compliant"])

        drifted = "hostname core-sw1\nip ssh version 2\ntelnet server enable\npassword 0 secret123\n"
        r2 = eops.evaluate_config_compliance(self.data_dir, "sw-1", "Core-SW1", "switch", drifted)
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
        sc = eops.compute_executive_scorecard(agents)
        self.assertEqual(sc["total_endpoints"], 2)
        self.assertEqual(sc["patch_compliance_pct"], 50.0)
        self.assertEqual(sc["encryption_pct"], 50.0)
        self.assertEqual(len(sc["lifecycle_flags"]), 1)
        html_out = eops.render_scorecard_html(sc)
        self.assertIn("Executive Health Scorecard", html_out)
        self.assertIn("Acme", html_out)

    # 29.6 ComStore & Policy-Driven Third-Party Software Catalog
    def test_29_6_comstore_catalog_and_policies(self):
        st = csc.get_comstore_state(self.data_dir)
        self.assertGreaterEqual(len(st["catalog"]), 10)
        pol = csc.upsert_comstore_policy(self.data_dir, {"name": "Workstations Standard", "policy_folder_id": "ws", "app_ids": ["app-7zip", "app-chrome", "invalid-id"]})
        self.assertEqual(pol["app_ids"], ["app-7zip", "app-chrome"])
        dep = csc.record_comstore_deployment(self.data_dir, "app-7zip", ["a1", "a2"], actor="admin")
        self.assertEqual(dep["item_name"], "7-Zip")

    # 29.7 Immutable Compliance Audit Chain & RD Recording
    def test_29_7_immutable_audit_chain_tamper_detection(self):
        csc.append_compliance_audit(self.data_dir, "admin", "rd.start", "SRV-01")
        csc.append_compliance_audit(self.data_dir, "admin", "patch.approve", "KB5001")
        res = csc.query_compliance_audit(self.data_dir)
        self.assertTrue(res["chain_valid"])
        self.assertEqual(res["total_records"], 2)

        # Tamper with record #1 and confirm SHA-256 chain verification catches it
        p = self.data_dir / "compliance_audit_chain.jsonl"
        lines = p.read_text(encoding="utf-8").splitlines()
        rec0 = json.loads(lines[0])
        rec0["actor"] = "attacker"
        lines[0] = json.dumps(rec0)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        res_tampered = csc.query_compliance_audit(self.data_dir)
        self.assertFalse(res_tampered["chain_valid"])
        self.assertEqual(res_tampered["broken_at_line"], 1)

        rd = csc.update_rd_recording_config(self.data_dir, {"enabled": True, "retention_days": 90})
        self.assertTrue(rd["enabled"])
        self.assertEqual(rd["retention_days"], 90)

    # 29.8 Lazy-Loaded Bundles & PostgreSQL Horizontal Scaling
    def test_29_8_lazy_bundles_and_scaling(self):
        lite_plan = csc.get_lazy_bundle_plan({"rmm": False, "flows": False, "psa_billing": False, "integrations": False})
        self.assertGreater(lite_plan["deferred_count"], 5)
        self.assertGreater(lite_plan["estimated_saved_kb"], 500)

        cfg = csc.update_scale_config(
            self.data_dir,
            {
                "db_backend": "postgresql",
                "pg_pool_size": 64,
                "target_fleet_tier": "enterprise_1k",
                "add_relay": {"id": "relay-eu1", "name": "EU North Relay", "max_agents": 500},
            },
        )
        self.assertEqual(cfg["db_backend"], "postgresql")
        self.assertEqual(cfg["pg_pool_size"], 64)
        self.assertEqual(len(cfg["probe_relays"]), 1)


if __name__ == "__main__":
    unittest.main()
