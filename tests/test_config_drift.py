"""Config drift: what counts as a change, and one alert per change (made-up devices and configurations)."""
import _paths  # noqa: F401
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_config_backup
import lannoc_config_drift as drift

CONFIG = "# 2027-01-0{day} 03:00:0{day} by RouterOS 7.20\n/ip address\nadd address=192.0.2.1/24 interface=bridge{more}\n"


class ConfigDriftTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_drift_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.topo = {"nodes": [{"id": "gw", "label": "Gateway", "category": "router", "ips": ["192.0.2.1"], "firmware": "7.20", "ports": [22, 443]},
                               {"id": "pc", "label": "PC", "category": "pc", "ips": ["192.0.2.9"]}]}
        self.saved = {}

    def config(self, day, more=""):
        lannoc_config_backup.save_snapshot(self.d, "gw", CONFIG.format(day=day, more=more))

    def check(self):
        return drift.run_config_drift_check(self.saved, self.topo, self.d)

    def alerts(self):
        return [(a["titleKey"], a["params"]["name"]) for a in (self.saved.get("v43Push") or {}).get("inbox", [])]

    def test_changed_configuration_alerts_once(self):
        self.config(1)
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        self.config(2)
        self.assertEqual(self.check()["driftedCount"], 0, "only the time of the export differs")
        self.config(3, " disabled=yes")
        for _ in range(3):
            res = self.check()
        self.assertEqual((res["driftedCount"], res["items"][0]["changed"]), (1, ["config"]))
        self.assertEqual((self.alerts(), len(self.saved["v44DriftLog"])), ([("v43EvDrift", "Gateway")], 1))
        self.config(4, " disabled=yes comment=new")
        self.check()
        self.assertEqual(len(self.alerts()), 2, "another change is news again")
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        self.assertEqual(self.check()["driftedCount"], 0)

    def test_open_ports_are_no_change_but_firmware_is(self):
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        node = self.topo["nodes"][0]
        node["ports"] = [22]
        self.assertEqual(self.check()["driftedCount"], 0)
        node["firmware"] = "7.21"
        res = self.check()
        self.assertEqual([(i["id"], i["changed"]) for i in res["items"]], [("gw", ["firmware"])])

    def test_first_saved_configuration_becomes_the_approved_one(self):
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        self.config(1)
        self.assertEqual(self.check()["driftedCount"], 0)
        self.config(2, " disabled=yes")
        self.assertEqual(self.check()["items"][0]["changed"], ["config"])

    def test_maintenance_holds_the_alert_back(self):
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        self.topo["nodes"][0]["firmware"] = "7.21"
        with mock.patch.object(drift.lannoc_maintenance, "active_window_for_device", return_value={"id": "w"}):
            self.assertTrue(self.check()["items"][0]["suppressed"])
        self.assertEqual(self.alerts(), [])
        self.check()
        self.check()
        self.assertEqual(self.alerts(), [("v43EvDrift", "Gateway")], "still changed after the window")

    def test_background_check_writes_only_news(self):
        writes = []

        def update(mut):
            writes.append(1)
            return mut(self.saved)

        def run():
            drift._last_run = 0.0
            drift.check_if_due(self.d, lambda: copy.deepcopy(self.saved), update, lambda: self.topo)
        self.addCleanup(setattr, drift, "_last_run", 0.0)
        run()
        self.assertEqual((writes, self.saved), ([], {}), "nothing approved, nothing done")
        drift.approve_config_baseline(self.saved, self.topo, self.d)
        run()
        self.assertEqual(writes, [])
        self.topo["nodes"][0]["firmware"] = "7.21"
        run()
        run()
        self.assertEqual((len(writes), len(self.alerts())), (1, 1))
        self.topo["nodes"][0]["firmware"] = "7.22"
        drift.check_if_due(self.d, lambda: copy.deepcopy(self.saved), update, lambda: self.topo)
        self.assertEqual(len(writes), 1, "not again within 15 minutes")


if __name__ == "__main__":
    unittest.main()
