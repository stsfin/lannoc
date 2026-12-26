"""Tests for Configuration Rules real device type resolution and failure alerting."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_config_rules  # noqa: E402
from lannoc_common import KeyedError  # noqa: E402
from live_server import LiveServerCase  # noqa: E402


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
            lannoc_config_rules.upsert_compliance_rule(d, {
                "id": "fw-no-telnet",
                "name": "Firewall No Telnet",
                "device_types": ["firewall"],
                "required_lines": ["hostname EdgeFW"],
                "forbidden_lines": ["telnet enable"],
            })
            # Force due check
            alerts_sent: list = []
            res = lannoc_config_rules.run_scheduled_config_compliance(d, now_epoch=9_999_999_999.0, alert_fn=lambda *a: alerts_sent.append(a))

            self.assertTrue(res["ok"])
            self.assertEqual(res["checked"], 1)
            self.assertGreaterEqual(res["drift_count"], 1)
            self.assertEqual([(a[0], "EdgeFW" in a[3]) for a in alerts_sent], [("config_compliance_drift", True)])

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        (self.d / "config_backups").mkdir()

    def config(self, text: str, name: str = "sw-1") -> None:
        (self.d / "config_backups" / f"{name}.cfg").write_text(text, encoding="utf-8")

    def check(self, **kw) -> tuple[dict, list]:
        said: list = []
        return lannoc_config_rules.run_scheduled_config_compliance(self.d, alert_fn=lambda *a: said.append(a), **kw), said

    def test_saving_from_the_page_keeps_what_the_page_does_not_show(self) -> None:
        rule = lannoc_config_rules.get_config_compliance_state(self.d)["rules"][0]
        lannoc_config_rules.upsert_compliance_rule(self.d, {"id": "second", "name": "Second", "enabled": False, "schedule": "weekly", "alert_on_drift": False})
        lannoc_config_rules.upsert_compliance_rule(self.d, {"id": rule["id"], "name": "New name", "device_types": ["switch"], "required_lines": [], "forbidden_lines": ["telnet"]})
        lannoc_config_rules.upsert_compliance_rule(self.d, {"id": "second", "name": "Second", "device_types": ["switch"]})
        first, second = lannoc_config_rules.get_config_compliance_state(self.d)["rules"]
        self.assertEqual((first["name"], first["required_lines"], first["regex_forbidden"]), ("New name", [], rule["regex_forbidden"]))
        self.assertEqual((second["enabled"], second["schedule"], second["alert_on_drift"]), (False, "weekly", False))

    def test_a_pattern_that_cannot_be_used_is_refused(self) -> None:
        for pattern, key in (("(", "v90ErrRegex"), ("(a+)+$", "epErrRegexSlow")):
            with self.assertRaises(KeyedError) as e:
                lannoc_config_rules.upsert_compliance_rule(self.d, {"name": "x", "regex_forbidden": [pattern]})
            self.assertEqual(e.exception.refusal()["error_key"], key)

    def test_the_button_checks_now_and_the_list_shows_each_device_once(self) -> None:
        self.config("ip ssh version 2\ntelnet server enable\n")
        self.assertEqual(self.check()[0]["checked"], 1)
        self.assertEqual(self.check()[0]["checked"], 0, "not due yet")
        self.assertEqual(self.check(force=True)[0]["checked"], 1)
        rows = lannoc_config_rules.get_config_compliance_state(self.d)["drift_alerts"]
        self.assertEqual([(r["device_id"], r["violation_count"]) for r in rows], [("sw-1", 1)])
        lannoc_config_rules.upsert_compliance_rule(self.d, {"id": "cmp-ssh-no-telnet", "name": "x", "forbidden_lines": []})
        self.check(force=True)
        self.assertEqual(lannoc_config_rules.get_config_compliance_state(self.d)["drift_alerts"], [], "in order again")

    def test_a_rule_can_be_quiet(self) -> None:
        self.config("ip ssh version 2\ntelnet server enable\n")
        self.assertEqual(len(self.check()[1]), 1)
        lannoc_config_rules.upsert_compliance_rule(self.d, {"id": "cmp-ssh-no-telnet", "name": "x", "alert_on_drift": False})
        res, said = self.check(force=True)
        self.assertEqual((res["drift_count"], said), (1, []))


class ConfigRulesPageTests(LiveServerCase):
    def test_the_page_gets_the_rules(self) -> None:
        page = (Path(__file__).resolve().parents[1] / "modules" / "rmm" / "lannoc-config-rules.js").read_text(encoding="utf-8")
        self.assertIn('fetchJson("/api/v82/config-compliance")', page)
        st, data = self.call("GET", "/api/v82/config-compliance")
        self.assertEqual((st, data["config_compliance"]["rules"][0]["id"]), (200, "cmp-ssh-no-telnet"))
        self.assertNotIn("golden_baselines", data["config_compliance"]["rules"][0])


if __name__ == "__main__":
    unittest.main()
