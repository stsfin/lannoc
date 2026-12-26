"""Switch-port actions in the change log, and the AI note in post-mortems.

Both used to import functions that never existed (add_change_request, query_ollama_copilot) inside
a try/except, so nothing was logged and the AI note always said the AI was unavailable.
Synthetic topology only; no switch or AI server is contacted.
"""
import _paths  # noqa: F401

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_switch_port_notes
import lannoc_change_log
import lannoc_local_ai
import lannoc_postmortems

TOPOLOGY = {
    "nodes": [
        {"id": "sw1", "label": "Core-SW1", "category": "switch", "ip": "192.168.50.2", "ips": ["192.168.50.2"]},
        {"id": "pc1", "label": "Desk-PC", "category": "pc", "ip": "192.168.50.20", "ips": ["192.168.50.20"]},
    ],
    "links": [{"source": "sw1", "target": "pc1", "port": "3"}],
}


class SwitchPortChangeLogTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_chg_")
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)

    def test_port_action_is_written_to_the_change_log_and_reads_back(self):
        topo = json.loads(json.dumps(TOPOLOGY))
        res = lannoc_switch_port_notes.execute_switch_port_action(
            self.data, {}, topo, {"switchId": "sw1", "switchName": "Core-SW1", "port": "3", "action": "set_label", "label": "Desk PC"})
        self.assertTrue(res.get("ok"), res)
        changes = lannoc_change_log.list_change_requests(self.data)["changes"]
        self.assertEqual(len(changes), 1)
        c = changes[0]
        self.assertIn("Core-SW1", c["title"])
        self.assertEqual(c["device"], "Core-SW1")
        self.assertEqual(c["category"], "Switch port")
        self.assertIn(c["status"], ("Completed", "Planned"))  # the two values the change-log card offers
        self.assertIn("on the map only", c["note"])
        self.assertEqual(c["snapshotNodes"], 2)

    def test_unknown_switch_bad_vlan_and_a_failed_save_are_refused(self):
        topo = json.loads(json.dumps(TOPOLOGY))
        go = lambda save=None, **b: lannoc_switch_port_notes.execute_switch_port_action(
            self.data, {}, topo, {"switchId": "sw1", "port": "3", "action": "set_vlan", "vlan": "20", **b}, save_topology_fn=save)
        self.assertEqual(go(switchId="gone")["error_key"], "spErrSwitch")
        for bad in ("", "0", "4095", "ten"):
            self.assertEqual(go(vlan=bad)["error_key"], "spErrVlan")
        self.assertFalse(go(action="poe_bounce")["ok"])

        def broken(_topo):
            raise OSError("disk full")
        self.assertEqual(go(broken)["error_key"], "spErrSave")
        self.assertEqual(lannoc_change_log.list_change_requests(self.data)["changes"], [])
        self.assertTrue(go(lambda t: None)["ok"])

    def test_snapshot_hash_matches_a_manual_entry_for_the_same_map(self):
        topo_path = self.data / "topology.json"
        topo_path.write_text(json.dumps(TOPOLOGY), encoding="utf-8")
        lannoc_change_log.save_change_request(self.data, topo_path, {"title": "Manual entry"})
        lannoc_change_log.add_change_request(self.data, {"title": "Feature entry"}, TOPOLOGY)
        a, b = lannoc_change_log.list_change_requests(self.data)["changes"][:2]
        self.assertEqual(a["snapshotHash"], b["snapshotHash"])
        self.assertEqual(a["snapshotNodes"], b["snapshotNodes"])

    def test_add_change_request_without_topology_and_without_title(self):
        self.assertTrue(lannoc_change_log.add_change_request(self.data, {"title": "No map"})["ok"])
        self.assertEqual(lannoc_change_log.list_change_requests(self.data)["changes"][0]["snapshotNodes"], 0)
        self.assertFalse(lannoc_change_log.add_change_request(self.data, {"title": "  "})["ok"])


class PostmortemAiNoteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_pm_")
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)
        self.body = {"title": "Core switch outage", "nodeId": "sw1", "durationMin": 20, "useOllama": True}

    def _note(self, res):
        return json.dumps(res, ensure_ascii=False)

    def test_ai_reply_lands_in_the_postmortem(self):
        lannoc_local_ai.save_ai_config(self.data, {"enabled": True, "provider": "ollama", "model": "test-model"})
        seen = {}

        def fake_ai(cfg, msgs, timeout=180):
            seen["msgs"] = msgs
            return "1. Root cause: synthetic test reply"

        with mock.patch.object(lannoc_local_ai, "ask_model", fake_ai):
            res = lannoc_postmortems.generate_postmortem({}, TOPOLOGY, self.data, self.body)
        self.assertTrue(res["ok"])
        self.assertIn("synthetic test reply", self._note(res))
        self.assertNotIn("unavailable", self._note(res))
        # the question the post-mortem asks reaches the model; no NOC context is built without paths
        self.assertIn("20 minutes", seen["msgs"][-1]["content"])

    def test_disabled_ai_says_why(self):
        lannoc_local_ai.save_ai_config(self.data, {"enabled": False})
        res = lannoc_postmortems.generate_postmortem({}, TOPOLOGY, self.data, self.body)
        self.assertIn("AI unavailable", self._note(res))
        self.assertIn("switched off", self._note(res))

    def test_ai_errors_are_reported_not_raised(self):
        lannoc_local_ai.save_ai_config(self.data, {"enabled": True})
        with mock.patch.object(lannoc_local_ai, "ask_model", side_effect=OSError("connection refused")):
            res = lannoc_postmortems.generate_postmortem({}, TOPOLOGY, self.data, self.body)
        self.assertTrue(res["ok"])
        self.assertIn("connection refused", self._note(res))

    def test_the_device_is_found_by_id_name_or_address(self):
        for typed in ("sw1", "core-sw1", "192.168.50.2"):
            res = lannoc_postmortems.generate_postmortem({}, TOPOLOGY, self.data, {"title": "x", "nodeId": typed, "durationMin": 5})
            self.assertIn("Core-SW1", res["postmortem"]["device"], typed)

    def test_no_ai_note_when_not_asked(self):
        with mock.patch.object(lannoc_local_ai, "ask_model") as ai:
            res = lannoc_postmortems.generate_postmortem({}, TOPOLOGY, self.data, dict(self.body, useOllama=False))
        ai.assert_not_called()
        self.assertNotIn("Local AI Root-Cause Analysis", self._note(res))


if __name__ == "__main__":
    unittest.main()
