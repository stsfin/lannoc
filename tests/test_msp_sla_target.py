"""Tests for comparing MSP contract SLA targets against real 30-day measured customer uptime."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "rmm", "map", "automation", "security", "integrations", "iot"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_msp_contracts as contracts  # noqa: E402
import lannoc_rmm_agent as rmm  # noqa: E402


class TestMspContractSlaComparison(unittest.TestCase):
    def test_compares_measured_30d_uptime_and_flags_breach(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            c_ok = rmm.save_customer(dd, {"name": "Acme Corp"})["customer"]["id"]
            c_bad = rmm.save_customer(dd, {"name": "Globex Ltd"})["customer"]["id"]
            c_none = rmm.save_customer(dd, {"name": "NoData Inc"})["customer"]["id"]

            contracts.save_msp_customer_contract(dd, {"customer_id": c_ok, "sla_target_pct": 99.0})
            contracts.save_msp_customer_contract(dd, {"customer_id": c_bad, "sla_target_pct": 99.5})
            contracts.save_msp_customer_contract(dd, {"customer_id": c_none, "sla_target_pct": 99.0})

            now = int(time.time())
            # Topology assigns n1 to c_ok and n2 to c_bad
            (dd / "topology.json").write_text(json.dumps({
                "nodes": [
                    {"id": "n1", "label": "Acme Router", "ips": ["192.168.50.10"], "customerId": c_ok},
                    {"id": "n2", "label": "Globex Switch", "ips": ["192.168.50.20"], "customerId": c_bad},
                    {"id": "n3", "label": "NoData Host", "ips": ["192.168.50.30"], "customerId": c_none},
                ],
                "links": [],
            }), encoding="utf-8")

            # n1: 100% up over last 10 days; n2: up 9 days, down 1 day -> 90.0% (< 99.5% breach!); n3: no events -> None
            (dd / "node_state_events.json").write_text(json.dumps({
                "states": {"n1": "up", "n2": "down"},
                "events": [
                    {"ts": now - 10 * 86400, "nodeId": "n1", "status": "up"},
                    {"ts": now - 10 * 86400, "nodeId": "n2", "status": "up"},
                    {"ts": now - 1 * 86400, "nodeId": "n2", "status": "down"},
                ],
            }), encoding="utf-8")

            summ = contracts.get_msp_expanded_summary(dd)
            by_id = {row["customer_id"]: row for row in summ["sla_status"]}
            self.assertEqual(by_id[c_ok]["measured_uptime_pct"], 100.0)
            self.assertTrue(by_id[c_ok]["sla_met"])
            self.assertAlmostEqual(by_id[c_bad]["measured_uptime_pct"], 90.0, places=0)
            self.assertFalse(by_id[c_bad]["sla_met"])
            self.assertIsNone(by_id[c_none]["measured_uptime_pct"])
            self.assertIsNone(by_id[c_none]["sla_met"])
            self.assertEqual([b["customer_id"] for b in summ["sla_breaches"]], [c_bad])

    def test_what_counts_for_a_customer(self):
        """A PC that is off at night is no outage, and an address that two customers use belongs to neither."""
        with tempfile.TemporaryDirectory() as td:
            dd, now = pathlib.Path(td), int(time.time())
            ids = [rmm.save_customer(dd, {"name": n})["customer"]["id"] for n in ("Acme", "Globex")]
            for cid in ids:
                contracts.save_msp_customer_contract(dd, {"customer_id": cid, "sla_target_pct": 99.0})
            nodes = [("srv", "server", "192.0.2.1"), ("pc", "pc", "192.0.2.2"), ("both", "server", "192.0.2.3")]
            (dd / "topology.json").write_text(json.dumps({"nodes": [{"id": i, "category": c, "ips": [ip]} for i, c, ip in nodes], "links": []}), encoding="utf-8")
            (dd / "node_state_events.json").write_text(json.dumps({"states": {}, "events": [
                {"ts": now - 86400, "nodeId": i, "status": st} for i, st in (("srv", "up"), ("pc", "down"), ("both", "down"))]}), encoding="utf-8")
            ends = [{"customer_id": ids[0], "ip": "192.0.2.1"}, {"customer_id": ids[0], "ip": "192.0.2.2"},
                    {"customer_id": ids[0], "ip": "192.0.2.3"}, {"customer_id": ids[1], "ip": "192.0.2.3"}]
            with mock.patch.object(contracts, "fleet_agents", lambda d, scope=None: [
                    {**e, "updates_known": False} for e in ends if scope is None or e["customer_id"] in scope]):
                for scope in (None, ids[:1]):
                    row = next(r for r in contracts.get_msp_expanded_summary(dd, scope)["sla_status"] if r["customer_id"] == ids[0])
                    self.assertEqual((row["measured_uptime_pct"], row["measured_devices"], row["sla_met"]), (100.0, 1, True))


if __name__ == "__main__":
    unittest.main()
