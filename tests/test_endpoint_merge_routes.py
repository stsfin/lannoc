"""Merging a duplicate endpoint into the one to keep, and undoing it (/api/v63/rmm/merge*)."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase

TECH_A = "ugrp_syn_merge_a"


class EndpointMergeTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "rmm_merges.json").unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a.upper(), "customer_id": c, "mac": mac, "tags": [tag]} for a, c, mac, tag in (
                ("keep-a", "syn-a", "02:00:00:00:00:01", "prod"), ("dup-a", "syn-a", "02:00:00:00:00:02", "legacy"),
                ("keep-b", "syn-b", "02:00:00:00:00:03", "prod"), ("dup-b", "syn-b", "02:00:00:00:00:04", "legacy"))}
            st["agents"]["dup-a"]["serial_number"] = "SYN-1"
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})

    def go(self, method: str, path: str, body: dict | None = None, group: str = "ugrp_admins") -> tuple[int, dict]:
        st, raw, _ = self.raw(method, "/api/v63/rmm/" + path, body, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def agent(self, aid: str) -> dict:
        return self.rmm._load_state(self.d)["agents"][aid]

    def merge(self, keep: str, dup: str) -> str:
        st, res = self.go("POST", "merge", {"primary_agent_id": keep, "duplicate_agent_id": dup, "topology_node_id": "n1", "topology_node_label": "Node 1"})
        self.assertEqual(st, 200, res)
        return res["merge"]["merge_id"]

    def test_merge_takes_over_and_undo_puts_everything_back(self) -> None:
        before = {a: self.agent(a) for a in ("keep-a", "dup-a")}
        mid = self.merge("keep-a", "dup-a")
        keep = self.agent("keep-a")
        self.assertEqual((keep["merged_macs"], keep["tags"], keep["serial_number"], keep["linked_topology_node_id"]),
                         (["02:00:00:00:00:02"], ["prod", "legacy"], "SYN-1", "n1"))
        self.assertTrue(self.agent("dup-a")["revoked"])
        self.assertEqual(self.go("POST", "unmerge", {"merge_id": mid})[0], 200)
        after = self.agent("keep-a")
        # Its MAC, tag and serial number stayed on the endpoint that was kept.
        self.assertEqual((after.get("merged_macs") or [], after["tags"], after.get("serial_number")), ([], before["keep-a"]["tags"], None))
        self.assertNotIn("linked_topology_node_id", after)
        self.assertFalse(self.agent("dup-a").get("revoked"))

    def test_undo_keeps_what_was_changed_after_the_merge(self) -> None:
        mid = self.merge("keep-a", "dup-a")
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["keep-a"].update(tags=["prod", "legacy", "later"], serial_number="SYN-2")
            self.rmm._save_state(self.d, st)
        self.go("POST", "unmerge", {"merge_id": mid})
        self.assertEqual((self.agent("keep-a")["tags"], self.agent("keep-a")["serial_number"]), (["prod", "later"], "SYN-2"))

    def test_a_role_sees_and_undoes_only_its_customers(self) -> None:
        a, b = self.merge("keep-a", "dup-a"), self.merge("keep-b", "dup-b")
        self.assertEqual([m["merge_id"] for m in self.go("GET", "merges", group=TECH_A)[1]["merges"]], [a])
        self.assertEqual(self.go("POST", "unmerge", {"merge_id": b}, group=TECH_A)[0], 403)
        self.assertTrue(self.agent("dup-b")["revoked"])
        self.assertEqual(self.go("POST", "unmerge", {"merge_id": a}, group=TECH_A)[0], 200)

    def test_merging_twice_is_refused(self) -> None:
        self.merge("keep-a", "dup-a")
        st, res = self.go("POST", "merge", {"primary_agent_id": "keep-b", "duplicate_agent_id": "dup-a"})
        self.assertEqual(st, 400, res)
        self.assertTrue(res.get("error_key"))
        st, res = self.go("POST", "merge", {"primary_agent_id": "dup-a", "topology_node_id": "n1"})
        self.assertEqual(st, 400, res)  # it was retired itself

    def test_the_audit_log_names_who_did_it(self) -> None:
        self.merge("keep-a", "dup-a")
        last = [json.loads(x) for x in (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8").splitlines()][-1]
        self.assertEqual(last["action"], "rmm_records_merged")
        self.assertTrue(last.get("actor"))

    def test_the_record_that_checks_in_is_not_retired(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["dup-a"]["last_seen_ts"] = time.time()
            self.rmm._save_state(self.d, st)
        st, res = self.go("POST", "merge", {"primary_agent_id": "keep-a", "duplicate_agent_id": "dup-a"})
        self.assertEqual((st, res.get("error_key"), res.get("error_params")), (400, "mrgErrLive", {"dup": "DUP-A", "keep": "KEEP-A"}))
        self.assertFalse(self.agent("dup-a").get("revoked"))
        self.assertEqual(self.go("POST", "merge", {"primary_agent_id": "dup-a", "duplicate_agent_id": "keep-a"})[0], 200)

if __name__ == "__main__":
    unittest.main()
