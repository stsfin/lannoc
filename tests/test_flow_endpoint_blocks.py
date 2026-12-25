"""Flow blocks that work on an RMM endpoint, against a made-up endpoint that receives the command and answers it."""
from __future__ import annotations

import tempfile
import threading
import time
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_flow_engine
import lannoc_flow_endpoint_blocks as blocks
import lannoc_rmm_agent as rmm


class FlowEndpointBlocksTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            for aid, osn, seen in (("a-lin", "linux", time.time()), ("a-win", "windows", time.time()), ("a-mac", "darwin", time.time()), ("a-off", "linux", 1.0)):
                st["agents"][aid] = {"agent_id": aid, "hostname": aid.upper(), "os": osn, "capabilities": {"remote_exec": True},
                                     "signing_key": "ab" * 32, "last_seen_ts": seen}
            rmm._save_state(self.d, st)

    def answer(self, exit_code, stdout):
        """Play the endpoint: take the next queued command and send its result back."""
        self.sent = []

        def work():
            for _ in range(100):
                with rmm._STATE_LOCK:
                    cmds = list((rmm._load_state(self.d).get("commands") or {}).values())
                todo = [c for c in cmds if c.get("status") == "queued"]
                if todo:
                    self.sent.append(todo[0])
                    rmm.submit_command_result(self.d, todo[0]["agent_id"], {"cmd_id": todo[0]["cmd_id"], "exit_code": exit_code, "stdout": stdout, "stderr": ""})
                    return
                time.sleep(0.05)
        t = threading.Thread(target=work, daemon=True)
        t.start()
        self.addCleanup(t.join, 6)

    def test_disk_check_reports_the_real_result(self):
        self.answer(1, "FREE_PCT=8,5")
        ctx = {}
        branch, detail = blocks.run(self.d, "rmm_check_disk", {"agentId": "a-win", "drive": "D:", "min_free_pct": 20}, ctx, False, wait_sec=5)
        self.assertEqual(branch, "fail")
        self.assertIn("FREE_PCT=8,5", detail)
        self.assertEqual((ctx["prev.exit_code"], ctx["disk_free_pct"]), ("1", "8.5"))
        self.assertIn("Get-PSDrive -Name 'D'", self.sent[0]["script"])

    def test_endpoint_comes_from_the_trigger_and_by_name(self):
        for cfg, ctx in (({}, {"agent.id": "a-lin"}), ({"agentId": "A-LIN"}, {})):
            self.answer(0, "SERVICE_STATUS=Running")
            branch, _ = blocks.run(self.d, "rmm_restart_service", {**cfg, "service_name": "nginx"}, ctx, False, wait_sec=5)
            self.assertEqual(branch, "ok")
            self.assertIn("systemctl restart 'nginx'", self.sent[0]["script"])

    def test_nothing_is_sent_when_it_cannot_work(self):
        for cfg, word in (({}, "No endpoint"), ({"agentId": "nobody"}, "not found"), ({"agentId": "a-off"}, "offline"), ({"agentId": "a-mac"}, "systemd")):
            branch, detail = blocks.run(self.d, "rmm_restart_service", cfg, {}, False, wait_sec=1)
            self.assertEqual(branch, "fail")
            self.assertIn(word, detail)
        self.assertFalse(rmm._load_state(self.d).get("commands"))

    def test_no_answer_is_a_failure(self):
        branch, detail = blocks.run(self.d, "rmm_clear_temp", {"agentId": "a-lin"}, {}, False, wait_sec=0.2)
        self.assertEqual(branch, "fail")
        self.assertIn("No answer", detail)

    def test_whole_flow_branches_and_opens_a_ticket(self):
        nodes = [("n1", "trigger_manual", {}), ("n2", "rmm_check_disk", {"agentId": "a-lin", "min_free_pct": 15}),
                 ("n3", "rmm_branch", {"field": "exit_code", "op": "==", "value": "1"}), ("n4", "rmm_open_ticket", {"subject": "Disk low"})]
        flow = {"id": "f1", "name": "Disk", "enabled": True, "nodes": [{"id": i, "type": t, "cfg": c} for i, t, c in nodes],
                "edges": [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3", "branch": "any"}, {"from": "n3", "to": "n4", "branch": "ok"}]}
        saved = {}
        orig = lannoc_flow_engine.list_flows
        lannoc_flow_engine.list_flows = lambda s: [flow]
        self.addCleanup(setattr, lannoc_flow_engine, "list_flows", orig)
        self.answer(1, "FREE_PCT=4")
        res = lannoc_flow_engine.execute_flow(saved, {"nodes": []}, self.d, "f1", dry_run=False)
        steps = {x["type"]: x for x in res["trace"]}
        self.assertEqual(steps["rmm_branch"]["branch"], "ok", steps)
        self.assertIn("rmm_open_ticket", steps)
        self.assertNotIn("Unknown block", steps["rmm_open_ticket"]["detail"])
        import lannoc_tickets
        self.assertIn("Disk low", str(lannoc_tickets.list_tickets(self.d)))

    def test_exit_code_condition_after_other_actions(self):
        flow = {"id": "f2", "nodes": [{"id": "a", "type": "act_wol", "cfg": {"mac": "bad"}}, {"id": "b", "type": "logic_if", "cfg": {"field": "exit_code", "op": "==", "value": "1"}}],
                "edges": [{"from": "a", "to": "b", "branch": "any"}]}
        orig = lannoc_flow_engine.list_flows
        lannoc_flow_engine.list_flows = lambda s: [flow]
        self.addCleanup(setattr, lannoc_flow_engine, "list_flows", orig)
        res = lannoc_flow_engine.execute_flow({}, {"nodes": []}, self.d, "f2", dry_run=False)
        self.assertEqual([x["branch"] for x in res["trace"]], ["fail", "ok"])


if __name__ == "__main__":
    unittest.main()
