"""What the server keeps of an endpoint's log, administrators and containers, with made-up endpoints."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_rmm_agent as rmm
import lannoc_endpoint_containers
import lannoc_endpoint_logs
import lannoc_local_admins


class FleetDataTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_containers_of_the_check_in_are_shown(self) -> None:
        ags = {"syn": {"hostname": "syn-pc", "telemetry": {"containers": ["web:Up 3 days (healthy)", "db:Restarting (1) 5 seconds ago", "junk", 7,
                                                                       {"id": "x1", "name": "old", "status": "Up 1 hour", "restart_count": "many"}]}}}
        res = lannoc_endpoint_containers.get_fleet_containers(self.d, ags)
        self.assertEqual([(c["name"], c["state"], c["restart_loop"]) for c in res["containers"]],
                         [("web", "running", False), ("db", "restarting", True), ("old", "running", False)])
        self.assertIsNotNone(lannoc_endpoint_containers.build_container_op_script("linux", "logs", res["containers"][0]["id"])[0], "its buttons have a name to work with")

    def test_a_deleted_endpoint_leaves_nothing_behind(self) -> None:
        for aid in ("syn-a", "syn-b"):
            lannoc_endpoint_logs.store_log_snapshot(self.d, aid, "System", [{"message": "made up"}])
            lannoc_endpoint_containers.store_container_snapshot(self.d, aid, "docker", [{"id": "c1", "name": "web"}])
            lannoc_local_admins.check_admin_drift(self.d, {"agent_id": aid, "local_admins": ["root"]})
            lannoc_local_admins.check_admin_drift(self.d, {"agent_id": aid, "local_admins": ["root", "eve"]})
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "os": "linux"} for a in ("syn-a", "syn-b")}
            rmm._save_state(self.d, st)
        self.assertTrue(rmm.revoke_rmm_agent(self.d, "syn-a", delete=True, force_delete=True)["deleted"])
        self.assertNotIn("syn-a", (self.d / "rmm_fleet_ops.json").read_text(encoding="utf-8"))
        self.assertEqual(len(lannoc_endpoint_logs.get_log_snapshot(self.d, "syn-b")["snapshot"]["entries"]), 1)
        self.assertEqual([c["agent_id"] for c in lannoc_endpoint_containers.get_fleet_containers(self.d, {"syn-b": {}})["containers"]], ["syn-b"])

    def test_only_administrators_that_were_shown_are_accepted(self) -> None:
        ag = {"agent_id": "syn", "local_admins": ["root"]}
        lannoc_local_admins.check_admin_drift(self.d, ag)
        ag["local_admins"] = ["eve", "root", "zed"]  # the page showed eve; zed came after
        lannoc_local_admins.check_admin_drift(self.d, ag)
        self.assertTrue(lannoc_local_admins.accept_admin_baseline(self.d, ag, ["eve", "root"])["drift"])
        st = lannoc_local_admins.get_admin_drift_status(self.d, ag)
        self.assertEqual((st["added"], len(st["alerts"])), (["zed"], 1))
        self.assertFalse(lannoc_local_admins.accept_admin_baseline(self.d, ag, ["eve", "root", "zed"])["drift"])
        self.assertEqual(lannoc_local_admins.get_admin_drift_status(self.d, ag)["alerts"], [])

    def test_a_log_line_gets_the_right_explanation(self) -> None:
        for text, key in (("dial tcp 192.0.2.1:443: i/o timeout", "v84LogExplainNetwork"), ("Zoom room started", "v84LogExplainGeneric"),
                          ("I/O error, dev sda, sector 1", "v84LogExplainDisk"), ("oom-killer: killed process 7", "v84LogExplainOom")):
            self.assertEqual(lannoc_endpoint_logs.explain_log_entry_ai({"message": text})["explanation_key"], key, text)

    def test_compose_on_windows_keeps_its_variables(self) -> None:
        self.assertIn("--env-file", lannoc_endpoint_containers.build_container_op_script("windows", "pull_update", "web")[1])


if __name__ == "__main__":
    unittest.main()
