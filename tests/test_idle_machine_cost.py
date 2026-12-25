"""Tests for idle machine monthly cost from user-entered host rates or measured power (never a fixed guess)."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_idle_resources as idle  # noqa: E402


class IdleMachineCostTests(unittest.TestCase):
    def test_cost_uses_host_rate_or_measured_power_and_never_guesses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            (d / "vendor_live.json").write_text(json.dumps({
                "items": [{
                    "id": "pve1", "name": "PVE-1", "vendor": "proxmox", "ok": True, "polledAt": now_iso,
                    "guests": [
                        {"vmid": 101, "name": "vm-rated", "status": "running", "cpuPct": 0.4},
                        {"vmid": 102, "name": "vm-unknown", "status": "stopped", "cpuPct": 0.0},
                    ],
                }]
            }), encoding="utf-8")

            # Save per-host rate for pve1:101 only
            res_save = idle.save_idle_host_rates(d, {"host_rates": {"pve1:101": 18.5}, "currency": "EUR"})
            self.assertTrue(res_save["ok"])

            fake_agents = [
                {"agent_id": "ag-srv1", "hostname": "SRV-IDLE", "ip": "192.0.2.20", "device_role": "server"},
            ]
            fake_cpu = {"ag-srv1": {"cpu_pct": 0.8, "hours": 48.0}}
            topo = {"nodes": [{"id": "n-srv1", "label": "SRV-IDLE", "ip": "192.0.2.20", "ilo": {"powerWatts": 120}}]}
            settings = {"v41PowerRateEur": 0.15}

            with mock.patch("lannoc_rmm_db.average_cpu", return_value=fake_cpu), \
                 mock.patch.object(idle, "fleet_agents", return_value=fake_agents):
                res = idle.scan_finops_idle_resources(d, cpu_threshold_pct=2.0, topology=topo, settings=settings)

            by_id = {f["id"]: f for f in res["findings"]}
            # 1) User-entered host rate wins
            self.assertEqual(by_id["pve1:101"]["monthly_cost"], 18.5)
            self.assertEqual(by_id["pve1:101"]["cost_source"], "host_rate")
            # 2) Unknown stopped VM has None (never guessed!)
            self.assertIsNone(by_id["pve1:102"]["monthly_cost"])
            # 3) Running idle server uses measured iLO watts * configured €/kWh
            expected_srv = round((120.0 / 1000.0) * 24.0 * 30.4 * 0.15, 2)
            self.assertEqual(by_id["ag-srv1"]["monthly_cost"], expected_srv)
            self.assertEqual(by_id["ag-srv1"]["cost_source"], "measured_power")
            self.assertEqual(res["total_monthly_cost"], round(18.5 + expected_srv, 2))


if __name__ == "__main__":
    unittest.main()
