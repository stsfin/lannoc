"""Synthetic tests for outage root-cause suppression, flapping dedup, transparency, and escalation."""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_alert_correlation as corr


class TestAlertCorrelationSuppression(unittest.TestCase):
    def _topo(self) -> dict:
        return {
            "nodes": [
                {"id": "gw", "label": "Main Router", "category": "router", "online": True},
                {"id": "sw1", "label": "Core Switch", "category": "switch", "online": False, "critical": True},
                {"id": "ap1", "label": "Office AP", "category": "ap", "online": False},
                {"id": "srv1", "label": "File Server", "category": "server", "online": False},
            ],
            "links": [
                {"from": "gw", "to": "sw1"},
                {"from": "sw1", "to": "ap1"},
                {"from": "sw1", "to": "srv1"},
            ],
        }

    def test_downstream_suppressed_and_named_in_root_alert(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            topo = self._topo()
            # Downstream AP alert is held back and recorded transparently
            res_ap = corr.correlate_offline_alert(dd, topo, "ap1", "Office AP", "Office AP went offline", now_epoch=1000.0)
            self.assertFalse(res_ap["send"])
            self.assertTrue(res_ap["suppressed"])
            self.assertEqual(res_ap["root_node_id"], "sw1")

            # Root cause switch alert IS sent and names Office AP & File Server
            res_sw = corr.correlate_offline_alert(dd, topo, "sw1", "Core Switch", "Core Switch went offline", now_epoch=1001.0)
            self.assertTrue(res_sw["send"])
            self.assertIn("Office AP", res_sw["detail"])
            self.assertIn("File Server", res_sw["detail"])

            # Suppressed alert is visible in evaluate output
            ev = corr.evaluate_alert_correlation(dd, topo)
            self.assertEqual(len(ev["suppressed"]), 1)
            self.assertEqual(ev["suppressed"][0]["node_id"], "ap1")

    def test_nothing_is_held_back_behind_a_device_nobody_is_told_about(self) -> None:
        topo = self._topo()
        topo["nodes"][1].pop("critical")
        with tempfile.TemporaryDirectory() as td:
            self.assertTrue(corr.correlate_offline_alert(Path(td), topo, "ap1", "Office AP", "Office AP went offline", now_epoch=1000.0)["send"])

    def test_what_is_back_online_is_not_escalated(self) -> None:
        topo = self._topo()
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            corr.correlate_offline_alert(dd, topo, "sw1", "Core Switch", "down", now_epoch=1000.0)
            failed = corr.check_due_escalations(dd, lambda *a: False, topo, now_epoch=9000.0)
            self.assertEqual(failed, [], "an alert that did not go out is tried again")
            topo["nodes"][1]["online"] = True
            self.assertEqual(corr.check_due_escalations(dd, lambda *a: self.fail("told"), topo, now_epoch=9000.0), [])
            self.assertEqual(corr._load_state(dd)["pending"], {})

    def test_flapping_dedup_and_unacked_escalation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            topo = {"nodes": [{"id": "gw", "label": "Router", "category": "router", "online": True}, {"id": "nas", "label": "NAS", "category": "server", "online": False}], "links": [{"from": "gw", "to": "nas"}]}
            now = time.time()
            (dd / "node_state_events.json").write_text(
                json.dumps({"events": [{"nodeId": "nas", "ts": now - 60 * i} for i in range(5)]}),
                encoding="utf-8",
            )
            # First flapping alert goes through
            r1 = corr.correlate_offline_alert(dd, topo, "nas", "NAS", "NAS offline", now_epoch=now)
            self.assertTrue(r1["send"])
            self.assertIn("flapping", r1["detail"])
            # Second flapping alert in same window is suppressed and logged
            r2 = corr.correlate_offline_alert(dd, topo, "nas", "NAS", "NAS offline", now_epoch=now + 60)
            self.assertFalse(r2["send"])
            self.assertEqual(r2["reason"], "flapping")

            # Escalation fires after 30 min if unacked
            sent = []
            esc = corr.check_due_escalations(dd, lambda nid, lbl, msg, ts: sent.append((nid, msg)), topo, now_epoch=now + 31 * 60)
            self.assertEqual(len(esc), 1)
            self.assertEqual(sent[0][0], "nas")
            # Does not escalate twice
            esc2 = corr.check_due_escalations(dd, lambda nid, lbl, msg, ts: sent.append((nid, msg)), topo, now_epoch=now + 60 * 60)
            self.assertEqual(len(esc2), 0)

            # Acknowledge clears pending alert
            ack = corr.acknowledge_alert(dd, "nas")
            self.assertTrue(ack["ok"])
            ev = corr.evaluate_alert_correlation(dd, topo)
            self.assertEqual(ev["pending_escalations"], [])


if __name__ == "__main__":
    unittest.main()
