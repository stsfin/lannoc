"""End-to-end tests for CMDB flow blocks (cmdb_lookup, cmdb_create, cmdb_update)."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

from z9_flow_engine import execute_flow


class FlowCmdbBlocksTests(unittest.TestCase):
    def test_create_lookup_update_and_dependency_in_flow(self):
        with tempfile.TemporaryDirectory(prefix="z9_flow_cmdb_") as tmp:
            d = Path(tmp)
            topo = {
                "nodes": [{"id": "gw-1", "label": "Core-GW", "ip": "192.0.2.1", "type": "router"}],
                "links": [],
            }
            flow = {
                "id": "flow_cmdb_1",
                "name": "CMDB lifecycle",
                "nodes": [
                    {"id": "n1", "type": "trigger_webhook", "cfg": {}},
                    {"id": "n2", "type": "cmdb_create", "cfg": {
                        "name": "App-Server-01", "itemType": "application", "owner": "Alice Ops", "stage": "ordered", "notes": "Provisioned by flow",
                    }},
                    {"id": "n3", "type": "cmdb_update", "cfg": {
                        "key": "{{cmdb.key}}", "stage": "in_use", "team": "Platform",
                        "specName": "RAM", "specValue": "64 GB",
                        "configName": "OS", "configValue": "Debian 13",
                        "needKey": "192.0.2.1", "needRel": "runs_on",
                    }},
                    {"id": "n4", "type": "cmdb_lookup", "cfg": {"query": "App-Server-01"}},
                ],
                "edges": [
                    {"from": "n1", "to": "n2"},
                    {"from": "n2", "to": "n3"},
                    {"from": "n3", "to": "n4"},
                ],
            }

            miss_flow = {
                "id": "flow_cmdb_miss",
                "name": "CMDB miss",
                "nodes": [
                    {"id": "m1", "type": "trigger_webhook", "cfg": {}},
                    {"id": "m2", "type": "cmdb_lookup", "cfg": {"query": "does-not-exist-999"}},
                ],
                "edges": [{"from": "m1", "to": "m2"}],
            }
            saved = {"v41Flows": [flow, miss_flow]}

            # Dry-run creates nothing
            dry = execute_flow(saved, topo, d, "flow_cmdb_1", dry_run=True)
            self.assertTrue(dry["ok"], dry)

            # Real execution creates, updates, adds dependency, and looks up
            res = execute_flow(saved, topo, d, "flow_cmdb_1", dry_run=False)
            self.assertTrue(res["ok"], res)
            lookup_step = next(s for s in res["trace"] if s["nodeId"] == "n4")
            self.assertEqual(lookup_step["branch"], "ok")
            cmdb = lookup_step["cmdb"]
            self.assertEqual(cmdb["name"], "App-Server-01")
            self.assertEqual(cmdb["owner"], "Alice Ops")
            self.assertEqual(cmdb["stage"], "in_use")
            self.assertEqual(cmdb["team"], "Platform")
            self.assertTrue(any(r["name"] == "RAM" and r["value"] == "64 GB" for r in cmdb["specs"]))
            self.assertTrue(any(r["name"] == "OS" and r["value"] == "Debian 13" for r in cmdb["config"]))
            self.assertTrue(any(n["rel"] == "runs_on" for n in cmdb["needs"]))

            # A change needs the exact name; a lookup takes a piece of it
            part = {"id": "flow_part", "name": "Part", "nodes": [{"id": "p1", "type": "trigger_webhook", "cfg": {}}, {"id": "p2", "type": "cmdb_lookup", "cfg": {"query": "server-01"}},
                                                               {"id": "p3", "type": "cmdb_update", "cfg": {"key": "App-Server-0", "owner": "Nobody"}}], "edges": [{"from": "p1", "to": "p2"}, {"from": "p2", "to": "p3"}]}
            steps = {s["nodeId"]: s for s in execute_flow({"v41Flows": [part]}, topo, d, "flow_part", dry_run=False)["trace"]}
            self.assertEqual((steps["p2"]["branch"], steps["p2"]["cmdb"]["owner"]), ("ok", "Alice Ops"))
            self.assertEqual(steps["p3"]["branch"], "error")

            # Lookup of a non-existent item takes the "false" branch cleanly
            miss = execute_flow(saved, topo, d, "flow_cmdb_miss", dry_run=False)
            self.assertEqual(next(s for s in miss["trace"] if s["nodeId"] == "m2")["branch"], "fail")


if __name__ == "__main__":
    unittest.main()
