"""Executive scorecard from the fields the agents really send, and the device config rules behind the same card."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_config_backup as store
import lannoc_compliance_log
import lannoc_config_rules
import lannoc_fleet_scorecard
import lannoc_patch_approval
import lannoc_rmm_agent as rmm


class ScorecardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)

    def test_values_come_from_reported_telemetry(self):
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            for aid in ("bad", "good", "quiet"):
                st["agents"][aid] = {"agent_id": aid, "hostname": aid, "os": "windows", "customer_id": "syn-a", "capabilities": {}, "signing_key": "ab" * 32}
            rmm._save_state(self.d, st)
        upd = [{"id": "KB1", "title": "x", "severity": "security"}]
        rmm.ingest_agent_telemetry(self.d, "bad", {"available_updates": upd, "bitlocker_active": False, "disks": [{"mount": "C:", "used_pct": 97, "total_gb": 100}]})
        rmm.ingest_agent_telemetry(self.d, "good", {"available_updates": [], "updates_scanned": True, "bitlocker_active": True, "disks": [{"mount": "C:", "used_pct": 30, "total_gb": 100}]})
        sc = lannoc_fleet_scorecard.compute_executive_scorecard(rmm.list_rmm_agents(self.d)["agents"])
        self.assertEqual((sc["patch_compliance_pct"], sc["encryption_pct"], sc["hardware_health_pct"]), (50.0, 50.0, 50.0))
        self.assertEqual([f["agent_id"] for f in sc["lifecycle_flags"]], ["bad"])

    def test_inventory_encryption_and_disk_health(self):
        def ag(status, health="Healthy"):
            return {"agent_id": status, "online": True, "inventory": {"encryption": {"status": status}, "hardware_health": {"disks": [{"health": health}]}}}
        sc = lannoc_fleet_scorecard.compute_executive_scorecard([ag("On"), ag("encrypted"), ag("Off"), ag("unencrypted", "Warning"), ag("unknown")])
        self.assertEqual(sc["encryption_pct"], 50.0)
        self.assertEqual(sc["hardware_health_pct"], 80.0)

    def test_unknown_is_not_perfect(self):
        for agents in ([], [{"agent_id": "x", "revoked": True, "online": True}]):
            sc = lannoc_fleet_scorecard.compute_executive_scorecard(agents)
            self.assertIsNone(sc["composite_score"])
            self.assertEqual(sc["grade"], "—")
        sc = lannoc_fleet_scorecard.compute_executive_scorecard([{"agent_id": "new", "online": True}])
        self.assertIsNone(sc["patch_compliance_pct"])
        page = lannoc_fleet_scorecard.render_scorecard_html(sc)
        self.assertNotIn("None", page)
        self.assertNotIn("SLA", page)

    def test_linux_patch_policy_matches_a_distribution(self):
        lannoc_patch_approval.upsert_patch_policy(self.d, {"name": "Linux", "os_filter": "linux", "categories": ["other"], "action": "decline"})
        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.d, {"id": "x", "category": "other", "os": "Ubuntu 24.04"})["decision"], "decline")
        self.assertEqual(lannoc_patch_approval.evaluate_patch_item(self.d, {"id": "x", "category": "other", "os": "darwin"})["decision"], "manual")


class ConfigRulesTests(unittest.TestCase):
    setUp = ScorecardTests.setUp

    def test_saved_backups_are_checked_against_rules_and_baseline(self):
        first = store.save_snapshot(self.d, "sw-1", "hostname sw1\nip ssh version 2\n")
        store.update_device(self.d, "sw-1", label="Core switch", baseline=first["file"])
        store.save_snapshot(self.d, "sw-2", "hostname sw2\nip ssh version 2\n")
        self.assertEqual(lannoc_config_rules.run_scheduled_config_compliance(self.d, now_epoch=2e9)["drift_count"], 0)
        store.save_snapshot(self.d, "sw-1", "hostname sw1\nip ssh version 2\nsecret-community\n", ts="2033-01-01T00:00:00Z")
        store.save_snapshot(self.d, "sw-2", "hostname sw2\nip ssh version 2\ntelnet server enable\n", ts="2033-01-01T00:00:00Z")
        res = lannoc_config_rules.run_scheduled_config_compliance(self.d, now_epoch=2e9 + 90000)
        self.assertEqual((res["checked"], res["drift_count"]), (2, 2))
        by_id = {r["device_id"]: r for r in res["results"]}
        self.assertEqual((len(by_id["sw-1"]["drifts"]), len(by_id["sw-1"]["violations"])), (1, 0))
        self.assertEqual((len(by_id["sw-2"]["drifts"]), len(by_id["sw-2"]["violations"])), (0, 1))
        self.assertIn("Core switch", lannoc_compliance_log.query_compliance_audit(self.d)["records"][0]["target"])
        self.assertNotIn("secret-community", json.dumps(lannoc_config_rules.public_config_compliance_state(self.d)))

    def test_overview_holds_no_device_config(self):
        lannoc_config_rules.evaluate_config_compliance(self.d, "sw-9", "", "switch", "snmp community hush-hush", set_as_golden=True)
        lannoc_config_rules.evaluate_config_compliance(self.d, "sw-9", "", "switch", "snmp community hush-hush2")
        pub = lannoc_config_rules.public_config_compliance_state(self.d)
        self.assertNotIn("hush-hush", json.dumps(pub))
        self.assertEqual(pub["rules"][0]["baseline_count"], 1)


if __name__ == "__main__":
    unittest.main()
