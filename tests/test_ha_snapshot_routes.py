"""The copy for a standby server (/api/v63/ha/*)."""
from __future__ import annotations

import copy
import hashlib
import json
import unittest
from unittest import mock

from live_server import LiveServerCase

TECH_A = "ugrp_syn_ha_a"
P = "/api/v63/ha/"


class HaSnapshotTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_enterprise_store as desk
        import lannoc_rmm_agent as rmm
        self.rmm, self.desk = rmm, desk
        self.save_map({"meta": {"version": 3}, "nodes": [{"id": "n1", "label": "Map one"}], "links": []})
        self.fill("one")
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def fill(self, name: str) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"] = {name: {"agent_id": name, "hostname": name, "signing_key": "syn-secret"}}
            self.rmm._save_state(self.d, st)
        with self.desk._STATE_LOCK:
            st = self.desk._load_state(self.d)
            st["tickets"] = [{"id": name, "title": name, "status": "open"}]
            self.desk._save_state(self.d, st)

    def go(self, method: str, path: str, body: object = None, group: str = "ugrp_admins", step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, P + path, body, headers={"X-LanMap-Rmm-Group": group, **({"X-LanMap-StepUp-Token": self.step} if step else {})})
        return st, json.loads(raw)

    def now(self) -> tuple[list, list, list]:
        return ([n["label"] for n in self.sm.load_topology()["nodes"]], list(self.rmm._load_state(self.d)["agents"]),
                [t["id"] for t in self.desk._load_state(self.d)["tickets"]])

    def test_the_copy_holds_secrets_so_it_needs_a_confirmation(self) -> None:
        st, res = self.go("GET", "sync-snapshot", step=False)
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        self.assertNotIn("syn-secret", json.dumps(res))
        self.assertEqual(self.go("GET", "sync-snapshot", group=TECH_A)[0], 403)
        self.assertEqual(self.go("POST", "sync-snapshot", {"files": {}}, step=False)[0], 403)
        self.assertEqual(self.go("POST", "sync-snapshot", {"files": {}}, group=TECH_A)[0], 403)

    def test_the_other_server_gets_the_same_map_endpoints_and_tickets(self) -> None:
        st, snap = self.go("GET", "sync-snapshot")
        self.assertEqual(st, 200)
        self.assertTrue({"topology.json", "rmm_agents.json", "v57_enterprise.json"} <= set(snap["files"]))
        self.fill("two")
        self.save_map({"meta": {"version": 9}, "nodes": [{"id": "n2", "label": "Map two"}], "links": []})
        self.assertEqual(self.now(), (["Map two"], ["two"], ["two"]))
        st, res = self.go("POST", "sync-snapshot", snap)
        self.assertEqual(st, 200, res)
        self.assertEqual(self.now(), (["Map one"], ["one"], ["one"]))
        self.assertTrue(self.sm._backups.list_backups())  # the map it replaced was kept

    def test_a_copy_without_or_with_a_wrong_checksum_is_refused(self) -> None:
        snap = self.go("GET", "sync-snapshot")[1]
        self.fill("two")
        before = self.now()
        changed = copy.deepcopy(snap)
        changed["files"]["rmm_agents.json"]["agents"] = {}
        for bad in (changed, {k: v for k, v in snap.items() if k != "sha256"}, {"files": []}, {"x": 1}):
            st, res = self.go("POST", "sync-snapshot", bad)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True))
        self.assertEqual(self.now(), before)

    def test_files_of_the_wrong_kind_change_nothing(self) -> None:
        before = self.now()
        for files in ({"rmm_agents.json": [], "topology.json": {"nodes": []}}, {"topology.json": {"nodes": "x"}}, {"rmm_agents.json": {"agents": []}}, {"settings.json": {}}):
            for sep in ((",", ":"), (", ", ": ")):
                sha = hashlib.sha256(json.dumps(files, sort_keys=True, separators=sep, ensure_ascii=False).encode()).hexdigest()
                self.assertEqual(self.go("POST", "sync-snapshot", {"files": files, "sha256": sha})[0], 400, files)
        self.assertEqual(self.now(), before)

    def test_it_does_not_claim_a_live_copy(self) -> None:
        p = self.d / "settings.json"
        p.write_text(json.dumps({**json.loads(p.read_text(encoding="utf-8")), "db_backend": "postgresql"}), encoding="utf-8")
        res = self.go("GET", "db-health")[1]
        self.assertEqual((res["backend"], res["realtime_sync_ready"], res["snapshot_sync_available"]), ("files", False, True))

    def test_the_map_is_the_live_one_also_when_a_database_holds_it(self) -> None:
        live = {"meta": {"version": 5}, "nodes": [{"id": "db", "label": "From the database"}], "links": []}
        with mock.patch.dict(self.sm.ROUTER._services, {"load_topology": lambda: live}):
            snap = self.go("GET", "sync-snapshot")[1]
        self.assertEqual([n["id"] for n in snap["files"]["topology.json"]["nodes"]], ["db"])

if __name__ == "__main__":
    unittest.main()
