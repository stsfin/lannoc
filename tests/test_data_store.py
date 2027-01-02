"""The records that Z9 keeps in a database instead of files: saving, files that come in, other databases, backups and the standby copy."""
import _paths  # noqa: F401
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import z9_data_store as store
from live_server import LiveServerCase
from mssql_client import _translate_pg_to_mssql
from mysql_client import _translate_pg_to_mysql
from z9_common import KeyedError

DOC = "cmdb_items.json"


def item(iid, **more):
    return {"id": iid, "type": "application", "name": f"Synthetic {iid}", "tag": "", **more}


class Records(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def names(self):
        return [x["id"] for x in store.read(self.d, DOC)["items"]]

    def add(self, *ids):
        store.change(self.d, DOC, lambda doc: doc["items"].extend(item(i) for i in ids))

    def test_only_what_changed_is_written(self):
        self.add("b", "a")
        self.assertEqual(self.names(), ["b", "a"], "in the order in which they were made")
        sent = []
        with mock.patch.object(store, "_run", lambda db, dsn, todo: sent.extend(todo)):
            store.change(self.d, DOC, lambda doc: doc["items"][0].update(name="New's"))
            store.change(self.d, DOC, lambda doc: None)
        self.assertEqual([s.split()[0] for s in sent], ["UPDATE"])
        self.assertIn("New''s", sent[0])

    def test_an_error_saves_nothing(self):
        self.add("a")

        def run(doc):
            doc["items"].clear()
            raise KeyedError("commonErrName", "Enter a name.")
        with self.assertRaises(KeyedError):
            store.change(self.d, DOC, run)
        self.assertEqual(self.names(), ["a"])

    def test_half_a_change_is_taken_back(self):
        self.add("a")
        dsn = store._local_dsn(self.d)
        with self.assertRaises(KeyedError) as got, store._database(dsn) as db:
            store._run(db, dsn, ["DELETE FROM z9_records;", "no sql at all;"])
        self.assertEqual(got.exception.refusal()["error_key"], "dataErrDown")
        self.assertEqual(self.names(), ["a"])

    def test_names_that_differ_only_in_case(self):
        store.change(self.d, DOC, lambda doc: doc["details"].update({"device:A": {"owner": "Mia"}, "device:a": {"owner": "Åke"}}))
        self.assertEqual({k: v["owner"] for k, v in store.read(self.d, DOC)["details"].items()}, {"device:A": "Mia", "device:a": "Åke"})

    def test_a_file_takes_the_place_of_the_records(self):
        self.add("old")
        path = self.d / DOC
        path.write_text(json.dumps({"types": [], "items": [item("new")], "details": {"item:new": {"owner": "Mia"}}}), "utf-8")
        self.assertEqual(self.names(), ["new"])
        self.assertEqual([p.name for p in self.d.glob("*.json*")], [], "taken in once")
        self.add("more")
        (self.d / (DOC + ".taking")).write_text(json.dumps({"items": [item("again")]}), "utf-8")  # stopped halfway the last time
        self.assertEqual(self.names(), ["again"])

    def test_a_damaged_file_changes_nothing(self):
        self.add("a")
        for bad in ("{", "[]"):
            (self.d / DOC).write_text(bad, "utf-8")
            self.assertEqual(self.names(), ["a"])
            self.assertEqual((self.d / (DOC + ".damaged")).read_text("utf-8"), bad)

    def test_the_records_go_along_with_business_mode(self):
        big = f"sqlite:///{(self.d / 'business.db').as_posix()}"
        self.add("a", "b")
        store.copy_records(self.d, "", big)
        with mock.patch.object(store, "business_dsn", lambda: big):
            self.assertEqual(self.names(), ["a", "b"])
            store.change(self.d, DOC, lambda doc: doc["items"].pop(0))
            self.add("c")
        self.assertEqual(self.names(), ["a", "b"])
        store.copy_records(self.d, "", big)  # what is there already stays, also as it was changed there
        with mock.patch.object(store, "business_dsn", lambda: big):
            self.assertEqual(sorted(self.names()), ["a", "b", "c"])
            store.change(self.d, DOC, lambda doc: doc["items"].clear())
            self.add("z")
        store.copy_records(self.d, big, "")
        self.assertEqual(self.names(), ["z"])

    def test_a_database_that_does_not_answer(self):
        with mock.patch.object(store, "business_dsn", lambda: "postgresql://u:p@127.0.0.1:9/none"):
            self.assertTrue(store.is_external())
            with self.assertRaises(KeyedError) as got:
                store.read(self.d, DOC)
        self.assertEqual(got.exception.refusal()["error_key"], "dataErrDown")
        self.assertFalse(store.is_external())

    def test_other_kinds_of_database_get_a_key_that_they_can_index(self):
        self.assertIn("rec NVARCHAR(191) UNIQUE NOT NULL", _translate_pg_to_mssql(store._TABLE))
        self.assertIn("rec VARCHAR(191) UNIQUE NOT NULL", _translate_pg_to_mysql(store._TABLE)[0])
        sent = []
        store._run(mock.Mock(query=sent.append), "mssql://u:p@h/d", ["DELETE FROM a;", "DELETE FROM b;"])
        self.assertEqual(len(sent), 1, "all in one, because every question can use another connection")


class Copies(LiveServerCase):
    def setUp(self):
        store.replace(self.d, DOC, {"items": [item("a")]})

    def names(self):
        return [x["id"] for x in store.read(self.d, DOC)["items"]]

    def test_the_zip_of_the_cloud_backup(self):
        from z9_cloud_backup import build_backup_bundle_zip
        with zipfile.ZipFile(io.BytesIO(build_backup_bundle_zip(self.d)[1])) as zf:
            packed = zf.read(DOC)
            self.assertIn(DOC, json.loads(zf.read("manifest.json"))["files"])
        store.replace(self.d, DOC, {})
        (self.d / DOC).write_bytes(packed)  # put back by hand
        self.assertEqual(self.names(), ["a"])

    def test_the_standby_copy(self):
        from z9_ha_snapshot import check_ha_sync_snapshot, export_ha_sync_snapshot
        copy = export_ha_sync_snapshot(self.d, {"nodes": [], "links": []})
        self.assertIsNone(check_ha_sync_snapshot(copy))
        self.assertEqual([x["id"] for x in copy["records"][DOC]["items"]], ["a"])
        self.assertEqual(check_ha_sync_snapshot({**copy, "records": {DOC: {}}})["error_key"], "standbyErrSum")
        self.assertEqual(check_ha_sync_snapshot({**copy, "records": {DOC: []}})["error_key"], "standbyErrHaFile")

    def test_the_cmdb_with_the_top_bar(self):
        st, r = self.call("GET", "/api/v57/ui-visibility")
        self.assertEqual((st, r.get("with_top_bar"), r.get("external_database")), (200, [], False), r)
        self.call("POST", "/api/v57/ui-visibility", {"hidden_tabs": ["ipam"], "with_top_bar": ["cmdb", "nothing"]})
        self.call("POST", "/api/v57/ui-visibility", {"hidden_tabs": []})  # an older page does not send it
        r = self.call("GET", "/api/v57/ui-visibility")[1]
        self.assertEqual((r["hidden_tabs"], r["with_top_bar"]), ([], ["cmdb"]))
        self.assertTrue(self.call("GET", "/api/cmdb/items")[1]["adviseDatabase"])


class BusinessMode(LiveServerCase):
    """Apart from the others: once there is an account, everything asks for a sign-in."""
    def setUp(self):
        store.replace(self.d, DOC, {"items": [item("a")]})

    def names(self):
        return [x["id"] for x in store.read(self.d, DOC)["items"]]

    def test_business_mode_takes_the_records_along(self):
        dsn = f"sqlite:///{(self.d / 'team.db').as_posix()}"
        st, made = self.call("POST", "/api/v34/business/migrate", {"dsn": dsn})
        self.assertEqual(st, 200, made)
        groups = [g["id"] for g in self.call("GET", "/api/v34/business/users")[1]["groups"] if g["name"] == "Administrators"]
        self.call("POST", "/api/v34/business/users", {"username": "syn-boss", "password": "synthetic-pw-1", "groupIds": groups})
        st, r = self.call("POST", "/api/v34/business/config", {"enabled": True, "dsn": dsn})
        self.assertEqual(st, 200, r)
        was, self.token = self.token, self.call("POST", "/api/v34/business/login", {"username": "syn-boss", "password": "synthetic-pw-1"}, token=False)[1]["token"]
        try:
            self.assertEqual(self.names(), ["a"])
            self.assertEqual(Path(store.business_dsn().removeprefix("sqlite:///")).name, "team.db")
            store.replace(self.d, DOC, {"items": [item("team")]})
        finally:
            st, r = self.call("POST", "/api/v34/business/config", {"enabled": False})
            self.token = was
        self.assertEqual((st, r.get("dataLeft")), (200, None), r)
        self.assertEqual((store.business_dsn(), self.names()), ("", ["team"]))


if __name__ == "__main__":
    unittest.main()
