"""Tests for duplicate enrollment detection and customer/notes/custom_fields carryover on merge & undo."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _paths  # noqa: E402, F401
import lannoc_endpoint_merge as em  # noqa: E402
import lannoc_rmm_agent as rmm  # noqa: E402


class DuplicateEnrollmentMergeTests(unittest.TestCase):
    def test_detects_duplicates_carries_over_customer_and_notes_and_reverses_on_undo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with rmm._STATE_LOCK:
                st = rmm._load_state(d)
                st["agents"] = {
                    "ag-old": {
                        "agent_id": "ag-old", "hostname": "FIN-WS-01", "mac": "aa:bb:cc:dd:ee:01",
                        "customer_id": "cust-acme", "customer": "Acme Oy", "site": "Helsinki",
                        "notes": "CEO laptop", "custom_fields": {"asset_tag": "ACME-42"},
                        "last_seen": "2026-01-01T00:00:00Z",
                    },
                    "ag-new": {
                        "agent_id": "ag-new", "hostname": "FIN-WS-01", "mac": "aa:bb:cc:dd:ee:01",
                        "last_seen": "2026-12-25T19:00:00Z",
                    },
                }
                rmm._save_state(d, st)

            pairs = em.find_duplicate_endpoint_pairs(d)
            self.assertEqual(len(pairs), 1)
            self.assertEqual(pairs[0]["primary_agent_id"], "ag-new")
            self.assertEqual(pairs[0]["duplicate_agent_id"], "ag-old")

            merged = em.merge_rmm_or_device_records(d, "ag-new", "ag-old", actor="admin")
            self.assertTrue(merged["ok"], merged)
            st2 = rmm._load_state(d)
            prim = st2["agents"]["ag-new"]
            self.assertEqual(prim["customer_id"], "cust-acme")
            self.assertEqual(prim["notes"], "CEO laptop")
            self.assertEqual(prim["custom_fields"]["asset_tag"], "ACME-42")
            self.assertTrue(st2["agents"]["ag-old"]["revoked"])
            self.assertEqual(em.find_duplicate_endpoint_pairs(d), [])

            # Undo reverses carried-over fields cleanly
            undone = em.unmerge_rmm_record(d, merged["merge"]["merge_id"], actor="admin")
            self.assertTrue(undone["ok"])
            st3 = rmm._load_state(d)
            self.assertNotIn("customer_id", st3["agents"]["ag-new"])
            self.assertNotIn("notes", st3["agents"]["ag-new"])
            self.assertNotIn("asset_tag", st3["agents"]["ag-new"].get("custom_fields", {}))
            self.assertFalse(st3["agents"]["ag-old"]["revoked"])


if __name__ == "__main__":
    unittest.main()
