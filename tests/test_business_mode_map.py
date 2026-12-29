"""Business Mode keeps the map in a database: what the server itself changes (scans, syncs, restores) must get there too."""
import _paths  # noqa: F401
import copy
import time
import unittest
from unittest import mock

import business_mode as bm
from live_server import LiveServerCase

MAP = {"meta": {"version": 1}, "links": [], "nodes": [{"id": "nas", "label": "Synthetic NAS", "category": "nas", "ips": ["127.0.0.5"]}]}


class BusinessModeMapTests(LiveServerCase):
    def setUp(self) -> None:
        dsn = "sqlite://" + str(self.d / f"bm-{time.time_ns()}.db").replace("\\", "/")
        self.save_map(copy.deepcopy(MAP))
        bm.migrate_json_to_pg({}, copy.deepcopy(MAP), override_dsn=dsn)
        self.dsn = dsn
        self.use_emergency_session()
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True, "dsn": dsn}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("businessMode", None))

    def label(self) -> str:
        return self.sm.load_topology()["nodes"][0]["label"]

    def change(self, topo: dict, label: str) -> dict:
        topo["nodes"][0]["label"] = label
        return topo

    def test_a_change_of_the_server_is_kept_and_does_not_block_editors(self) -> None:
        editor = self.call("GET", "/api/topology")[1]
        self.save_map(self.change(self.sm.load_topology(), "Changed by a scan"))
        self.assertEqual(self.label(), "Changed by a scan")
        self.assertEqual(self.sm.load_topology()["meta"]["pgVersion"], editor["meta"]["pgVersion"])
        self.assertEqual(self.call("POST", "/api/save-topology", self.change(editor, "Edited"))[0], 200)
        self.assertEqual(self.label(), "Edited")

    def test_an_older_copy_does_not_overwrite_an_edit(self) -> None:
        old = self.sm.load_topology()
        self.assertEqual(self.call("POST", "/api/save-topology", self.change(self.call("GET", "/api/topology")[1], "Edited"))[0], 200)
        with self.assertRaises(bm.MapConflict):
            self.save_map(self.change(copy.deepcopy(old), "Old"))
        self.sm._save_scanned_map(self.change(old, "Old"))  # a scan goes on without its changes
        self.assertEqual(self.label(), "Edited")
        self.assertIn("Edited", self.sm.TOPOLOGY_PATH.read_text(encoding="utf-8"))

    def test_a_restored_map_becomes_a_new_version(self) -> None:
        editor = self.call("GET", "/api/topology")[1]
        self.save_map(self.change(copy.deepcopy(MAP), "Restored"))
        now = self.sm.load_topology()
        self.assertEqual((now["nodes"][0]["label"], now["meta"]["pgVersion"]), ("Restored", editor["meta"]["pgVersion"] + 1))
        st, res = self.call("POST", "/api/save-topology", editor)
        self.assertEqual((st, res["conflict"], res["error_key"]), (409, True, "bmErrConflict"))

    def test_backup_restore_reaches_the_database(self) -> None:
        st, res = self.call("POST", "/api/backups", {})
        self.assertEqual(st, 200, res)
        name = self.call("GET", "/api/backups")[1]["backups"][0]["name"]
        self.assertEqual(self.call("POST", "/api/save-topology", self.change(self.call("GET", "/api/topology")[1], "Edited"))[0], 200)
        st, res = self.call("POST", "/api/backups/restore", {"name": name})
        self.assertEqual(st, 200, res)
        self.assertEqual(self.label(), "Synthetic NAS")

    def test_a_scan_goes_on_without_the_database(self) -> None:
        topo = self.change(self.sm.load_topology(), "Only in the file")
        with mock.patch.object(self.sm, "pg_store_server_map", side_effect=OSError("synthetic: no connection")):
            self.sm._save_scanned_map(topo)
        self.assertIn("Only in the file", self.sm.TOPOLOGY_PATH.read_text(encoding="utf-8"))

    def test_old_revisions_are_removed(self) -> None:
        with mock.patch.object(bm, "_KEEP_REVISIONS", 3):
            for i in range(6):
                self.save_map(self.change(copy.deepcopy(MAP), f"Map {i}"))
        with bm.open_db_client(self.dsn) as db:
            self.assertEqual(len(db.query("SELECT version FROM lanmap_topology_revisions;")), 3)


if __name__ == "__main__":
    unittest.main()
