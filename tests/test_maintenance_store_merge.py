"""The Ops Advisor's windows and the RMM agent's weekly windows live in the one maintenance store (synthetic data)."""
import _paths  # noqa: F401
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import lannoc_config_drift as drift
import lannoc_maintenance as noc
import lannoc_maintenance as mw
import lannoc_maintenance as advisor
import lannoc_rmm_agent as rmm


def _local_naive(dt: datetime) -> str:
    return dt.astimezone().strftime("%Y-%m-%dT%H:%M")


class OpsAdvisorWindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_mwmerge_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.now = datetime.now(timezone.utc)

    def _store(self):
        return json.loads((self.d / "maintenance_windows.json").read_text(encoding="utf-8"))

    def test_settings_rows_move_once_and_mute_alerts(self):
        saved = {"other": 1, "v40Maintenance": [
            {"id": "a1", "target": "NAS", "start": _local_naive(self.now - timedelta(hours=1)), "end": _local_naive(self.now + timedelta(hours=1)), "reason": "Disk swap", "suppressAlerts": True},
            {"id": "a2", "target": "Server Room", "start": "", "end": "", "reason": "Rewiring"},
            {"id": "a3", "target": "*", "start": "2020-01-01T00:00", "end": "2020-01-01T02:00", "reason": "Old"},
            {"id": "a4", "target": "10.0.0.9", "start": "", "end": _local_naive(self.now + timedelta(hours=2)), "reason": "No mute", "suppressAlerts": False},
            "junk",
        ]}
        self.assertEqual(mw.migrate_ops_advisor_windows(self.d, saved), 4)
        self.assertNotIn("v40Maintenance", saved)
        self.assertEqual(saved["other"], 1)
        rows = {r["id"]: r for r in self._store()}
        self.assertEqual(rows["mw_a1"]["scope_type"], "name")
        self.assertEqual(rows["mw_a3"]["scope_type"], "all")
        self.assertEqual((rows["mw_a2"]["start_iso"], rows["mw_a2"]["end_iso"]), (mw.OPEN_START, mw.OPEN_END))
        # nothing left to move: no settings write; ids already moved are not added twice
        self.assertIsNone(mw.migrate_ops_advisor_windows(self.d, saved))
        self.assertEqual(mw.migrate_ops_advisor_windows(self.d, {"v40Maintenance": [{"id": "a1", "target": "NAS"}]}), 0)
        self.assertEqual(len(self._store()), 4)
        # out: the name scope matches label, room or IP, case ignored; ended and non-muting windows do not mute
        self.assertTrue(noc.is_in_maintenance(self.d, node_id="n1", label="nas"))
        self.assertTrue(noc.is_in_maintenance(self.d, node_id="n2", label="Rack switch", room="server room"))
        self.assertFalse(noc.is_in_maintenance(self.d, node_id="n3", label="Printer", room="Office"))
        self.assertFalse(noc.is_in_maintenance(self.d, ip="10.0.0.9"), "suppressAlerts false is kept")
        self.assertIsNotNone(mw.active_window_for_device(self.d, ip="10.0.0.9"), "but flows and drift still see it")

    def test_card_api_round_trip_both_ways(self):
        # in: the Ops Advisor card adds a window
        item = advisor.add_maintenance_window(self.d, {"target": "Core Switch", "reason": "Firmware",
                                                        "start": _local_naive(self.now - timedelta(minutes=5)), "end": _local_naive(self.now + timedelta(minutes=55))})
        self.assertTrue(item["active"])
        self.assertEqual(item["target"], "Core Switch")
        self.assertEqual(item["start"], _local_naive(self.now - timedelta(minutes=5)), "local time comes back as entered")
        # out: the RMM calendar sees it, and it mutes alerts
        cal = mw.list_windows(self.d)["windows"]
        self.assertEqual([w["name"] for w in cal], ["Firmware"])
        self.assertTrue(mw.is_device_in_maintenance(self.d, label="core switch"))
        # in: the RMM calendar adds a one-off device window; out: the card lists it
        mw.save_window(self.d, {"name": "Calendar", "scope_type": "device", "scope_id": "10.1.1.0/24", "recurrence": "once",
                                "start_iso": (self.now + timedelta(days=1)).isoformat(), "end_iso": (self.now + timedelta(days=1, hours=1)).isoformat()})
        mw.save_window(self.d, {"name": "Weekly", "scope_type": "customer", "scope_id": "acme", "recurrence": "weekly"})
        view = advisor.list_maintenance_windows(self.d)
        self.assertEqual(sorted(w["target"] for w in view), ["10.1.1.0/24", "Core Switch"], "customer schedules are not map windows")
        # delete from the card removes it from the store
        left = advisor.delete_maintenance_window(self.d, item["id"])
        self.assertEqual([w["target"] for w in left], ["10.1.1.0/24"])
        self.assertFalse(mw.is_device_in_maintenance(self.d, label="core switch"))
        with self.assertRaises(ValueError):
            advisor.add_maintenance_window(self.d, {"target": ""})
        with self.assertRaises(ValueError):
            advisor.add_maintenance_window(self.d, {"target": "x", "start": "2026-01-02T00:00", "end": "2026-01-01T00:00"})

    def test_config_drift_only_counts_running_windows(self):
        topo = {"nodes": [{"id": "sw1", "label": "Core Switch", "category": "switch", "ips": ["10.0.0.2"], "firmware": "2.0", "room": "Rack"}]}
        saved = {"v44ConfigBaseline": {"sw1": {"parts": {"firmware": "1.0"}}}}  # the switch has drifted from its baseline
        mw.migrate_ops_advisor_windows(self.d, {"v40Maintenance": [{"id": "old", "target": "Core Switch", "start": "2020-01-01T00:00", "end": "2020-01-01T01:00"}]})
        item = drift.get_config_drift_status(saved, topo, self.d)["items"][0]
        self.assertEqual((item["status"], item["suppressed"]), ("drifted", False), "an ended window used to hide drift for good")
        mw.migrate_ops_advisor_windows(self.d, {"v40Maintenance": [{"id": "now", "target": "Rack", "start": "", "end": ""}]})
        self.assertTrue(drift.get_config_drift_status(saved, topo, self.d)["items"][0]["suppressed"], "room match")


class AgentWindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_mwagent_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_state_rows_move_once_and_api_keeps_its_shape(self):
        st = rmm._load_state(self.d)
        st["agents"] = {"agt_a": {"agent_id": "agt_a", "hostname": "a", "customer_id": "acme"},
                        "agt_b": {"agent_id": "agt_b", "hostname": "b", "customer_id": "other"}}
        st["maintenance_windows"] = [
            {"id": "mw_old1", "name": "Acme patch night", "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "start_hour": 22, "end_hour": 2, "customer_id": "acme", "enabled": True},
            {"id": "mw_old2", "name": "Everyone Sunday", "days": ["Sun"], "start_hour": 2, "end_hour": 5, "customer_id": "", "enabled": False},
        ]
        rmm._save_state(self.d, st)
        self.assertEqual(rmm.migrate_agent_maintenance_windows(self.d), 2)
        self.assertNotIn("maintenance_windows", rmm._load_state(self.d))
        self.assertIsNone(rmm.migrate_agent_maintenance_windows(self.d))
        store = {w["id"]: w for w in mw.list_windows(self.d)["windows"]}
        self.assertEqual((store["mw_old1"]["scope_type"], store["mw_old1"]["scope_id"], store["mw_old1"]["duration_min"]), ("customer", "acme", 240))
        self.assertFalse(store["mw_old1"]["mute_alerts"], "they never muted alerts")
        # out: the old API answers in its old shape
        api = {w["id"]: w for w in rmm.list_maintenance_windows(self.d)["windows"]}
        self.assertEqual((api["mw_old1"]["start_hour"], api["mw_old1"]["end_hour"], api["mw_old1"]["customer_id"]), (22, 2, "acme"))
        self.assertEqual(api["mw_old2"]["days"], ["Sun"])
        # in: save through the old API, with its old defaults
        res = rmm.save_maintenance_window(self.d, {"name": "New", "days": ["sat"]})
        self.assertEqual((res["window"]["start_hour"], res["window"]["end_hour"], res["window"]["days"]), (2, 5, ["Sat"]))
        self.assertFalse(rmm.save_maintenance_window(self.d, {"name": ""})["ok"])
        self.assertTrue(rmm.delete_maintenance_window(self.d, res["window"]["id"])["deleted"])
        self.assertFalse(rmm.delete_maintenance_window(self.d, "nope")["deleted"])
        # out: the agent schedule shows the window for its own customer only
        a = [i for i in rmm.list_agent_upcoming_runs(self.d, "agt_a")["items"] if i["kind"] == "maintenance"]
        b = [i for i in rmm.list_agent_upcoming_runs(self.d, "agt_b")["items"] if i["kind"] == "maintenance"]
        self.assertEqual([i["name"] for i in a], ["Acme patch night"])
        self.assertEqual(b, [], "disabled and other customers' windows are left out")
        # out: status pages get it with its customer and next start
        sp = mw.status_page_windows(self.d)
        self.assertEqual([(w["name"], w["customer_id"]) for w in sp], [("Acme patch night", "acme")])
        self.assertTrue(sp[0]["start_iso"].endswith("Z"))


if __name__ == "__main__":
    unittest.main()
