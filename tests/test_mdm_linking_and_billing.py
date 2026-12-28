"""End-to-end synthetic tests for linking MDM devices to RMM endpoints & customers and billing them per customer."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import time
import unittest

import z9_mdm_connectors as mdm
from live_server import LiveServerCase


class MdmLinkingAndBillingTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_rmm_agent as rmm
        for f in ("mdm_connectors.json", "mdm_devices.json", "mdm_sync_state.json", "v61_billing_rates.json"):
            (self.d / f).unlink(missing_ok=True)
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["customers"] = [
                {"id": "cust-a", "name": "Acme Corp"},
                {"id": "cust-b", "name": "Beta Ltd"},
            ]
            st["agents"] = {
                "ag-a1": {
                    "agent_id": "ag-a1", "hostname": "ACME-LT-01", "os": "windows",
                    "serial": "SN-ACME-001", "customer_id": "cust-a", "last_seen_ts": now - 10,
                },
            }
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {
            "id": "ugrp_acme_only", "name": "Acme Only",
            "customer_ids": ["cust-a"], "permissions": {"rmm_view": True, "psa_billing": True},
        })

    def test_auto_link_by_serial_and_bill_per_customer(self) -> None:
        # Sync 2 Intune devices: one matches ag-a1 by serial, one is a standalone iPhone
        mdm.sync_mdm_devices(self.d, "intune", raw_override=[
            {"id": "d1", "deviceName": "ACME-LT-01", "serialNumber": "sn-acme-001", "operatingSystem": "Windows", "complianceState": "compliant"},
            {"id": "d2", "deviceName": "BETA-IPHONE", "serialNumber": "SN-PHONE-99", "operatingSystem": "iOS", "complianceState": "compliant"},
        ])
        devs = {d["id"]: d for d in mdm.list_mdm_devices(self.d)["devices"]}
        self.assertEqual(devs["intune_d1"]["agent_id"], "ag-a1")
        self.assertEqual(devs["intune_d1"]["link_source"], "auto_serial")
        self.assertEqual(devs["intune_d1"]["customer_id"], "cust-a")
        self.assertEqual(devs["intune_d2"]["customer_id"], "")

        # Assign standalone iPhone to cust-b via HTTP
        st, raw, _ = self.raw("POST", "/api/v60/mdm/assign", {"device_id": "intune_d2", "customer_id": "cust-b"})
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["device"]["customer_id"], "cust-b")

        # Re-sync preserves manual customer assignment on intune_d2
        mdm.sync_mdm_devices(self.d, "intune", raw_override=[
            {"id": "d1", "deviceName": "ACME-LT-01", "serialNumber": "sn-acme-001", "operatingSystem": "Windows"},
            {"id": "d2", "deviceName": "BETA-IPHONE", "serialNumber": "SN-PHONE-99", "operatingSystem": "iOS"},
        ])
        devs2 = {d["id"]: d for d in mdm.list_mdm_devices(self.d)["devices"]}
        self.assertEqual(devs2["intune_d2"]["customer_id"], "cust-b")

        # MSP billing bills intune_d1 to cust-a and intune_d2 to cust-b
        st, raw, _ = self.raw("GET", "/api/v61/msp-billing/summary")
        self.assertEqual(st, 200, raw)
        by_cust = {c["customer_id"]: c for c in json.loads(raw)["customers"]}
        self.assertEqual(by_cust["cust-a"]["mdm_devices"], 1)
        self.assertEqual(by_cust["cust-b"]["mdm_devices"], 1)

        # Customer-scoped role (cust-a only) sees intune_d1, NOT intune_d2, and cannot assign to cust-b
        st, raw, _ = self.raw("GET", "/api/v60/mdm/devices", headers={"X-LanMap-Rmm-Group": "ugrp_acme_only"})
        self.assertEqual(st, 200, raw)
        scoped = json.loads(raw)
        self.assertEqual([d["id"] for d in scoped["devices"]], ["intune_d1"])

        st, raw, _ = self.raw(
            "POST", "/api/v60/mdm/assign",
            {"device_id": "intune_d1", "customer_id": "cust-b"},
            headers={"X-LanMap-Rmm-Group": "ugrp_acme_only"},
        )
        self.assertEqual(st, 403, raw)


if __name__ == "__main__":
    unittest.main()
