"""Synthetic tests for extended golden templates: service start, key-escrow-gated disk encryption, and scheduled alerts."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import lannoc_golden_templates as gt


class TestGoldenTemplatesExtended(unittest.TestCase):
    def test_start_service_and_encryption_escrow_gate_and_scheduled_alerts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            tpl = gt.save_golden_template(dd, {
                "name": "Secure Workstations",
                "required_services": ["Spooler"],
                "bitlocker_required": True,
                "usb_storage_blocked": False,
                "max_pending_updates": 5,
            })["template"]

            # Agent 1: Spooler stopped, BitLocker off, NO escrowed recovery key
            ag_no_key = {
                "agent_id": "agt_1",
                "hostname": "PC-NOKEY",
                "os": "windows",
                "online": True,
                "bitlocker_active": False,
                "updates_known": True,
                "pending_updates": 0,
                "service_inventory": {"services": [{"name": "Spooler", "status": "stopped"}]},
            }
            # Agent 2: Spooler stopped, BitLocker off, HAS escrowed recovery key
            ag_with_key = {
                **ag_no_key,
                "agent_id": "agt_2",
                "hostname": "PC-WITHKEY",
                "bitlocker_recovery_key": "enc:v1:abc",
            }

            sent = []
            with mock.patch.object(gt, "fleet_agents", return_value=[ag_no_key, ag_with_key]):
                res = gt.remediate_golden_drift(
                    dd,
                    tpl["id"],
                    dispatch_fn=lambda aid, sh, scr, lbl: (sent.append((aid, sh, scr, lbl)) or {"ok": True}),
                )
                self.assertTrue(res["ok"])
                # agt_1: service:Spooler queued, encryption FAILED due to missing recovery key
                self.assertTrue(any(f["agent_id"] == "agt_1" and f["field"] == "encryption" and "escrowed" in f["error"] for f in res["failed"]))
                # agt_2: both service:Spooler and encryption queued!
                q2 = next(q for q in res["queued"] if q["agent_id"] == "agt_2")
                self.assertEqual(set(q2["actions"]), {"service:Spooler", "encryption"})
                self.assertTrue(any("Start-Service -Name 'Spooler'" in s[2] for s in sent if s[0] == "agt_2"))
                self.assertTrue(any("Enable-BitLocker" in s[2] for s in sent if s[0] == "agt_2"))

                # Scheduled check fires alert when drift exists
                alerts = []
                sched = gt.run_scheduled_golden_checks(dd, alert_fn=lambda k, tid, name, msg: alerts.append((k, name, msg)))
                self.assertEqual(sched["alerted"], 1)
                self.assertIn("PC-NOKEY", alerts[0][2])

    def test_invalid_service_name_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = gt._start_required_service(Path(td), {"agent_id": "a1", "os": "windows"}, "Spooler; calc.exe", "admin")
            self.assertFalse(res["ok"])
            self.assertIn("Invalid service name", res["error"])


if __name__ == "__main__":
    unittest.main()
