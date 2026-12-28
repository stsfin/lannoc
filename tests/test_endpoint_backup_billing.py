"""End-to-end synthetic tests for endpoint backup state detection/overrides and MSP billing Backups column."""
from __future__ import annotations

import _paths  # noqa: F401
import csv
import io
import json
import time
import unittest

from live_server import LiveServerCase


class EndpointBackupBillingTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        import z9_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "v61_billing_rates.json").unlink(missing_ok=True)
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["customers"] = [
                {"id": "cust-a", "name": "Alpha Co"},
                {"id": "cust-b", "name": "Beta Co"},
            ]
            st["agents"] = {
                "ag-veeam": {
                    "agent_id": "ag-veeam", "hostname": "ALPHA-SRV-1", "os": "windows", "device_role": "server",
                    "customer_id": "cust-a", "last_seen_ts": now - 10,
                    "inventory": {"software": [{"name": "Veeam Agent for Microsoft Windows", "version": "6.1.0"}]},
                },
                "ag-plain": {
                    "agent_id": "ag-plain", "hostname": "ALPHA-PC-1", "os": "windows", "device_role": "workstation",
                    "customer_id": "cust-a", "last_seen_ts": now - 10,
                    "inventory": {"software": [{"name": "Mozilla Firefox", "version": "132.0"}]},
                },
                "ag-beta": {
                    "agent_id": "ag-beta", "hostname": "BETA-SRV-1", "os": "linux", "device_role": "server",
                    "customer_id": "cust-b", "last_seen_ts": now - 10,
                    "inventory": {"software": []},
                },
            }
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {
            "id": "ugrp_alpha_only", "name": "Alpha Only",
            "customer_ids": ["cust-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True, "psa_billing": True},
        })

    def test_auto_detection_manual_override_and_msp_billing_csv(self) -> None:
        # Save custom rates including backup_agent = 6.0
        st, raw, _ = self.raw("POST", "/api/v61/msp-billing/rates", {
            "currency": "EUR", "server": 25, "workstation": 8, "network_gear": 12, "mdm_device": 4, "backup_agent": 6,
        })
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["rates"]["backup_agent"], 6.0)

        # Auto-detection: ag-veeam detected as backed up, ag-plain not
        st, raw, _ = self.raw("GET", "/api/v61/msp-billing/summary")
        self.assertEqual(st, 200, raw)
        by_c = {c["customer_id"]: c for c in json.loads(raw)["customers"]}
        self.assertEqual(by_c["cust-a"]["backups"], 1)
        self.assertEqual(by_c["cust-a"]["monthly_total"], 25 + 8 + 6)
        self.assertEqual(by_c["cust-b"]["backups"], 0)

        # Manual override ON for ag-plain -> cust-a now has 2 backups
        st, raw, _ = self.raw("POST", "/api/v56/rmm-agent/backup-state", {
            "agent_id": "ag-plain", "backup_enabled": True, "backup_provider": "Proxmox Backup Client",
        })
        self.assertEqual(st, 200, raw)
        bs = json.loads(raw)["backup_state"]
        self.assertTrue(bs["backed_up"])
        self.assertEqual(bs["provider"], "Proxmox Backup Client")

        # Manual override OFF for ag-veeam -> suppresses Veeam auto-detection (cust-a back to 1 backup)
        st, raw, _ = self.raw("POST", "/api/v56/rmm-agent/backup-state", {
            "agent_id": "ag-veeam", "backup_enabled": False,
        })
        self.assertEqual(st, 200, raw)
        self.assertFalse(json.loads(raw)["backup_state"]["backed_up"])

        # CSV export includes Backups column with count 1 for cust-a
        st, raw, _ = self.raw("GET", "/api/v61/msp-billing/export.csv")
        self.assertEqual(st, 200)
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertIn("Backups", rows[0])
        bak_idx = rows[0].index("Backups")
        alpha_row = next(r for r in rows[1:] if r[1] == "cust-a")
        self.assertEqual(alpha_row[bak_idx], "1")

        # Reset ag-veeam back to auto -> auto-detection kicks back in (2 backups for cust-a)
        st, raw, _ = self.raw("POST", "/api/v56/rmm-agent/backup-state", {
            "agent_id": "ag-veeam", "backup_enabled": None,
        })
        self.assertEqual(st, 200, raw)
        self.assertTrue(json.loads(raw)["backup_state"]["backed_up"])
        self.assertEqual(json.loads(raw)["backup_state"]["mode"], "auto")

        # Scoped role (cust-a only) cannot change backup state on cust-b endpoint
        st, raw, _ = self.raw(
            "POST", "/api/v56/rmm-agent/backup-state",
            {"agent_id": "ag-beta", "backup_enabled": True},
            headers={"X-LanMap-Rmm-Group": "ugrp_alpha_only"},
        )
        self.assertEqual(st, 403, raw)

    def test_the_backup_service_every_windows_has_is_no_backup(self) -> None:
        from z9_rmm_endpoint_settings import endpoint_backup_state
        stock = {"name": "wbengine", "display_name": "Block Level Backup Engine Service", "status": "stopped", "start_type": "manual"}
        self.assertFalse(endpoint_backup_state({"service_inventory": {"services": [stock]}})["backed_up"])


if __name__ == "__main__":
    unittest.main()
