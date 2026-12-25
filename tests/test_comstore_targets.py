"""Tests for ComStore target resolution by explicit endpoint IDs, customer_id, and group_id."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_comstore  # noqa: E402
import lannoc_rmm_agent as rmm  # noqa: E402


class ComstoreTargetResolutionTests(unittest.TestCase):
    def test_resolves_explicit_customer_and_group_targets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with rmm._STATE_LOCK:
                st = rmm._load_state(d)
                st["agents"] = {
                    "ag-a1": {"agent_id": "ag-a1", "customer_id": "cust-a"},
                    "ag-a2": {"agent_id": "ag-a2", "customer_id": "cust-a", "revoked": True},
                    "ag-b1": {"agent_id": "ag-b1", "customer_id": "cust-b"},
                }
                st["asset_groups"] = [{"id": "grp-1", "name": "Pilot", "agent_ids": ["ag-a1", "ag-b1", "ag-a2"]}]
                rmm._save_state(d, st)

            self.assertEqual(lannoc_comstore.resolve_comstore_targets(d, target_agent_ids=["ag-b1", "ag-b1"]), ["ag-b1"])
            self.assertEqual(lannoc_comstore.resolve_comstore_targets(d, customer_id="cust-a"), ["ag-a1"])
            self.assertEqual(lannoc_comstore.resolve_comstore_targets(d, group_id="grp-1"), ["ag-a1", "ag-b1"])
            self.assertEqual(lannoc_comstore.resolve_comstore_targets(d), [])


if __name__ == "__main__":
    unittest.main()
