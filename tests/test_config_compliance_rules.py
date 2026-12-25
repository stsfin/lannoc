"""Tests for Configuration Rules real device type resolution and failure alerting."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_enterprise_ops as eops  # noqa: E402


class ConfigComplianceRulesTests(unittest.TestCase):
    def test_uses_real_topology_device_type_and_fires_alert_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "topology.json").write_text(json.dumps({
                "nodes": [{"id": "fw-1", "label": "EdgeFW", "category": "firewall"}],
                "links": [],
            }), encoding="utf-8")
            bdir = d / "config_backups"
            bdir.mkdir()
            (bdir / "EdgeFW.cfg").write_text("hostname EdgeFW\ntelnet enable\n", encoding="utf-8")

            # Add a firewall-only rule forbidding telnet
            eops.upsert_compliance_rule(d, {
                "id": "fw-no-telnet",
                "name": "Firewall No Telnet",
                "device_types": ["firewall"],
                "required_lines": ["hostname EdgeFW"],
                "forbidden_lines": ["telnet enable"],
            })
            # Force due check
            alerts_sent: list = []
            res = eops.run_scheduled_config_compliance(d, now_epoch=9_999_999_999.0, alert_fn=lambda *a: alerts_sent.append(a))

            self.assertTrue(res["ok"])
            self.assertEqual(res["checked"], 1)
            self.assertGreaterEqual(res["drift_count"], 1)
            self.assertEqual([(a[0], "EdgeFW" in a[3]) for a in alerts_sent], [("config_compliance_drift", True)])


if __name__ == "__main__":
    unittest.main()
