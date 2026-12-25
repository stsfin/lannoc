#!/usr/bin/env python3
"""MSP hub: policy folders, PSA timers/contracts/invoices, customer portal, registry editor,
custom fields, alert dedup and M365/EDR integrations (synthetic data)."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_policies as pol
import lannoc_alert_tickets
import lannoc_custom_fields
import lannoc_psa_billing
import lannoc_m365_edr
import lannoc_msp_store
import lannoc_portal_access
import lannoc_registry_editor


class TestPhase27SyncroParity(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_271_policy_inheritance_and_cycle_guard(self):
        base = pol.save_policy_folder(self.data_dir, {
            "name": "Base Policy",
            "overrides": {
                "watched_services": ["wuauserv"],
                "alert_thresholds": {"cpu_pct": 90, "disk_pct": 85},
                "tray_brand_name": "Z9 Global",
            },
        })
        self.assertTrue(base["ok"])
        bid = base["folder"]["id"]
        child = pol.save_policy_folder(self.data_dir, {
            "name": "Acme Servers",
            "parent_id": bid,
            "overrides": {
                "watched_services": ["MSSQLSERVER"],
                "alert_thresholds": {"disk_pct": 92},
            },
        })
        self.assertTrue(child["ok"])
        cid = child["folder"]["id"]
        eff = child["folder"]["effective"]
        # Additive merge on watched_services, override on disk_pct, inherit on cpu_pct & tray_brand_name
        self.assertEqual(eff["watched_services"], ["wuauserv", "MSSQLSERVER"])
        self.assertEqual(eff["alert_thresholds"]["cpu_pct"], 90)
        self.assertEqual(eff["alert_thresholds"]["disk_pct"], 92)
        self.assertEqual(eff["tray_brand_name"], "Z9 Global")
        # Cycle rejection: base cannot parent under child
        cyc = pol.save_policy_folder(self.data_dir, {"id": bid, "name": "Base Policy", "parent_id": cid})
        self.assertFalse(cyc["ok"])
        # Agent assignment & effective resolution
        pol.assign_agent_policy(self.data_dir, "ag1", cid)
        ag_eff = pol.get_effective_policy_for_agent(self.data_dir, "ag1")
        self.assertEqual(ag_eff["effective"]["alert_thresholds"]["disk_pct"], 92)

    def test_272_psa_timers_contracts_and_invoicing(self):
        lannoc_psa_billing.save_contract(self.data_dir, {
            "name": "Managed Care", "customer_id": "acme", "base_monthly_fee": 250.0, "rate_per_endpoint": 15.0,
        })
        lannoc_psa_billing.log_time_entry(self.data_dir, {
            "ticket_id": "101", "customer_id": "acme", "minutes": 90, "billable": True, "hourly_rate": 100.0, "note": "Exchange fix",
        })
        inv = lannoc_psa_billing.generate_invoice(self.data_dir, "acme", [
            {"agent_id": "a1", "customer_id": "acme"},
            {"agent_id": "a2", "customer_id": "acme"},
            {"agent_id": "a3", "customer_id": "other"},
        ])
        self.assertTrue(inv["ok"])
        # 250 base + (2 * 15) endpoints + 150 billable time = 430.0
        self.assertEqual(inv["invoice"]["subtotal"], 430.0)
        self.assertEqual(inv["invoice"]["endpoint_count"], 2)

    def test_273_customer_portal_isolation(self):
        tok = lannoc_portal_access.create_portal_token(self.data_dir, "acme", "Jane Doe")
        self.assertTrue(tok["ok"])
        auth = lannoc_portal_access.authenticate_portal_token(self.data_dir, tok["token"])
        self.assertEqual(auth["customer_id"], "acme")
        tkt = lannoc_portal_access.portal_create_ticket(self.data_dir, "acme", "Jane Doe", "Printer offline", "3rd floor printer")
        self.assertTrue(tkt["ok"])
        lannoc_portal_access.portal_reply_ticket(self.data_dir, "acme", tkt["ticket"]["id"], "Jane Doe", "Still blinking red")
        view = lannoc_portal_access.get_portal_view(self.data_dir, "acme", [
            {"agent_id": "a1", "hostname": "acme-pc1", "customer_id": "acme", "online": True},
            {"agent_id": "a2", "hostname": "other-pc", "customer_id": "other", "online": True},
        ], [])
        self.assertEqual(len(view["assets"]), 1)
        self.assertEqual(view["assets"][0]["hostname"], "acme-pc1")
        self.assertEqual(len(view["tickets"][0]["messages"]), 2)

    def test_274_registry_editor_validation(self):
        interp, ps = lannoc_registry_editor.build_registry_op_script("list", "HKLM", r"SOFTWARE\LAN-NOC\Agent")
        self.assertEqual(interp, "powershell")
        self.assertIn("GetSubKeyNames()", ps)
        bad_i, _ = lannoc_registry_editor.build_registry_op_script("list", "INVALID_HIVE", "Test")
        self.assertIsNone(bad_i)
        bad_i2, _ = lannoc_registry_editor.build_registry_op_script("set", "HKLM", "Test\ncalc.exe", "Val", "1")
        self.assertIsNone(bad_i2)
        _, quoted = lannoc_registry_editor.build_registry_op_script("set", "HKLM", "Test'; calc.exe; '", "Val", "1")
        self.assertIn("$sub = 'Test''; calc.exe;", quoted)

    def test_275_custom_fields_and_script_vars(self):
        lannoc_custom_fields.save_custom_field_def(self.data_dir, {"key": "bitlocker_key", "label": "BitLocker", "scope": "asset", "field_type": "secret"})
        lannoc_custom_fields.save_custom_field_def(self.data_dir, {"key": "isp_circuit", "label": "ISP Circuit", "scope": "customer", "field_type": "text"})
        lannoc_custom_fields.set_custom_field_values(self.data_dir, "asset", "ag1", {"bitlocker_key": "123456-789012"})
        # Redacted on read
        red = lannoc_custom_fields.get_custom_field_values(self.data_dir, "asset", "ag1", redact_secrets=True)
        self.assertEqual(red["values"]["bitlocker_key"], "••••••••")
        # __KEEP__ preserves secret
        lannoc_custom_fields.set_custom_field_values(self.data_dir, "asset", "ag1", {"bitlocker_key": "__KEEP__"})
        raw = lannoc_custom_fields.get_custom_field_values(self.data_dir, "asset", "ag1", redact_secrets=False)
        self.assertEqual(raw["values"]["bitlocker_key"], "123456-789012")
        sub = lannoc_custom_fields.substitute_script_variables("echo {{msg}} {{asset.host}} {{customer.isp}}", {"msg": "hi"}, {"host": "srv1"}, {"isp": "Elisa"})
        self.assertEqual(sub, "echo hi srv1 Elisa")

    def test_276_alert_dedup_and_autoclose(self):
        r1 = lannoc_alert_tickets.ingest_alert_dedup(self.data_dir, "disk:ag1:C", "C: disk full", priority="critical", agent_id="ag1")
        self.assertEqual(r1["action"], "created")
        r2 = lannoc_alert_tickets.ingest_alert_dedup(self.data_dir, "disk:ag1:C", "C: disk full", priority="critical", agent_id="ag1")
        self.assertEqual(r2["action"], "grouped")
        self.assertEqual(r2["ticket"]["occurrences"], 2)
        c = lannoc_alert_tickets.resolve_alert_autoclose(self.data_dir, "disk:ag1:C", "Disk back under 80%")
        self.assertTrue(c["closed"])
        self.assertEqual(c["ticket"]["status"], "closed")

    def test_277_m365_and_edr_secret_redaction(self):
        r1 = lannoc_m365_edr.save_m365_tenant(self.data_dir, {"customer_id": "acme", "tenant_id": "t-123", "client_id": "c-123", "client_secret": "supersecret"})
        self.assertEqual(r1["tenant"]["client_secret"], "••••••••")
        r2 = lannoc_m365_edr.save_edr_connector(self.data_dir, {"vendor": "huntress", "api_url": "https://api.huntress.io", "api_key": "hk_secret"})
        self.assertEqual(r2["connector"]["api_key"], "••••••••")
        # __KEEP__ preserves secret
        lannoc_m365_edr.save_edr_connector(self.data_dir, {"vendor": "huntress", "api_key": "__KEEP__"})
        raw_st = lannoc_msp_store._load(self.data_dir)
        self.assertEqual(raw_st["edr_connectors"]["huntress"]["api_key"], "hk_secret")


if __name__ == "__main__":
    unittest.main()
