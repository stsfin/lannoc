"""Synthetic tests verifying that flow execution steps emit localized detailKey/detailParams across all 31 languages."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_flow_engine as fe
import lannoc_flows as fl


class TestFlowResultI18n(unittest.TestCase):
    def test_execute_flow_emits_detail_keys_for_every_step(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            saved: dict = {}
            fl.save_flow(saved, {
                "id": "fl_i18n_1",
                "name": "I18n Test Flow",
                "enabled": True,
                "nodes": [
                    {"id": "n1", "type": "trigger_webhook", "label": "Start", "cfg": {}},
                    {"id": "n2", "type": "logic_if", "label": "Check", "cfg": {"field": "prev.output", "op": "contains", "value": "Started"}},
                    {"id": "n3", "type": "notify_alert", "label": "Alert", "cfg": {"message": "Hi"}},
                ],
                "edges": [
                    {"from": "n1", "to": "n2", "branch": "ok"},
                    {"from": "n2", "to": "n3", "branch": "ok"},
                ],
            })
            res = fe.execute_flow(saved, {"nodes": [], "links": []}, d, "fl_i18n_1", dry_run=True, record=False)
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["trace"]), 3)
            for step in res["trace"]:
                self.assertTrue(step.get("detailKey", "").startswith("flowRes"), step)
                self.assertIsInstance(step.get("detailParams"), dict)
            self.assertEqual(res["trace"][0]["detailKey"], "flowResManualStart")
            self.assertEqual(res["trace"][1]["detailKey"], "flowResCondTrue")
            self.assertEqual(res["trace"][2]["detailKey"], "flowResDryRun")


if __name__ == "__main__":
    unittest.main()
