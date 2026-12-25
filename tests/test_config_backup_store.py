"""One config backup store behind the NOC backups, the Infra-tab snapshot panel and the MSP API.

Synthetic configs only; device fetches are faked, nothing reaches a real device.
Each test gets a fresh data folder, so the one-time migrations run fresh too.
"""
import _paths  # noqa: F401

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import lannoc_config_backup as store
import lannoc_core_features
import lannoc_git_backup  # noqa: F401  (git export is checked through the store)
import lannoc_config_backup
import lannoc_enterprise_store
import lannoc_config_capture
import lannoc_ops_features
from lannoc_common import KeyedError

CFG_A = "/system identity set name=core-sw1\n/ip address add address=192.168.50.2/24\n"
CFG_B = CFG_A + "/interface vlan add name=guest vlan-id=30\n"


def _fake_rest(content):
    """urlopen stand-in for the RouterOS REST export."""
    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    return mock.patch.object(lannoc_config_capture, "open_url", lambda *a, **k: Resp(content.encode()))


class StoreCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_cfgstore_")
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)
        quiet = redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)


class NocBackupTests(StoreCase):
    def test_pulled_backup_lists_and_diffs(self):
        with _fake_rest(CFG_A):
            r1 = lannoc_config_capture.backup_device_config(self.data, "core-sw1", "192.168.50.2", "routeros_rest", "admin", "x")
        with _fake_rest(CFG_B):
            r2 = lannoc_config_capture.backup_device_config(self.data, "core-sw1", "192.168.50.2", "routeros_rest", "admin", "x")
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertNotEqual(r1["file"], r2["file"])  # same second no longer overwrites
        files = lannoc_config_backup.list_backup_files(self.data, "core-sw1")["files"]
        self.assertEqual(files, [r2["file"], r1["file"]])  # newest first
        d = lannoc_config_backup.diff_config_backups(self.data, "core-sw1", r1["file"], r2["file"])
        self.assertIn("+/interface vlan add name=guest vlan-id=30", d["diff"])
        bad = lannoc_config_backup.diff_config_backups(self.data, "core-sw1", "../../settings.cfg", r2["file"])
        self.assertFalse(bad["ok"])

    def pull(self, ssh, kind="routeros_rest", password="syn-pw"):
        """A device without REST over https. ssh: what SSH answers. Returns the result, the addresses tried and the SSH calls."""
        urls, calls = [], []

        def closed(req, *a, **k):
            urls.append(req.full_url)
            raise OSError("closed")

        def over_ssh(*a):
            calls.append(a)
            if isinstance(ssh, Exception):
                raise ssh
            return ssh
        with mock.patch.object(lannoc_config_capture, "open_url", closed), \
             mock.patch.object(lannoc_config_capture, "run_with_password", over_ssh):
            return lannoc_config_capture.backup_device_config(self.data, "sw", "192.0.2.7", kind, "admin", password, 2222), urls, calls

    def test_the_password_never_goes_over_http(self):
        res, urls, calls = self.pull(CFG_A)
        self.assertTrue(res["ok"], res)
        self.assertEqual(urls, ["https://192.0.2.7/rest/export"])
        self.assertEqual(calls[0][:5], ("192.0.2.7", 2222, "admin", "syn-pw", "/export terse"))
        self.assertEqual(self.pull(CFG_A, kind="cisco")[2][0][4], "show running-config")

    def test_a_refused_or_empty_answer_saves_nothing(self):
        refused = KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")
        self.assertEqual(self.pull(refused)[0]["error_key"], "vndErrLogin")
        self.assertFalse(self.pull("  \n")[0]["ok"])
        self.assertEqual(lannoc_config_backup.list_backup_files(self.data, "sw")["files"], [])

    def test_scheduled_backup_alerts_on_drift_for_ids_with_dots(self):
        # The scheduler used to look in "192.168.50.2/" while the file went to "192_168_50_2/".
        (self.data / "config_schedules.json").write_text(json.dumps([{
            "id": "s1", "nodeId": "192.168.50.2", "ip": "192.168.50.2", "kind": "routeros_rest",
            "username": "admin", "password": "x", "enabled": True, "intervalHours": 24, "alertOnDrift": True,
        }]), encoding="utf-8")
        alerts = []
        with _fake_rest(CFG_A):
            lannoc_core_features.run_due_config_backups(self.data, lambda *a: alerts.append(a))
        rows = json.loads((self.data / "config_schedules.json").read_text(encoding="utf-8"))
        self.assertTrue(rows[0].get("lastFile"), "first run must record the file")
        rows[0]["lastRunTs"] = 0
        (self.data / "config_schedules.json").write_text(json.dumps(rows), encoding="utf-8")
        with _fake_rest(CFG_B):
            res = lannoc_core_features.run_due_config_backups(self.data, lambda *a: alerts.append(a))
        self.assertEqual(res["drifts"], 1)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0][0], "config_changed")


class SharedHistoryTests(StoreCase):
    def test_pasted_and_pulled_snapshots_share_one_history(self):
        with _fake_rest(CFG_A):
            lannoc_config_capture.backup_device_config(self.data, "core-sw1", "192.168.50.2", "routeros_rest", "admin", "x")
        lannoc_ops_features.save_manual_config_snapshot(self.data, "core-sw1", CFG_B)
        v39 = lannoc_ops_features.list_and_diff_configs(self.data, "core-sw1")
        self.assertEqual(v39["devices"], [{"id": "core-sw1", "count": 2}])
        self.assertIn("+/interface vlan add name=guest vlan-id=30", v39["diff"])
        self.assertEqual(len(lannoc_config_backup.list_backup_files(self.data, "core-sw1")["files"]), 2)
        msp = lannoc_config_backup.list_config_backups(self.data)["devices"][0]
        self.assertEqual(msp["snapshot_count"], 2)
        self.assertTrue(msp["drifted"])  # no baseline accepted: oldest is the baseline

    def test_v39_rejects_empty_and_nameless(self):
        with self.assertRaises(ValueError):
            lannoc_ops_features.save_manual_config_snapshot(self.data, "core-sw1", "  ")
        with self.assertRaises(ValueError):
            lannoc_ops_features.save_manual_config_snapshot(self.data, "../..", CFG_A)


class MspApiTests(StoreCase):
    def test_save_drift_accept_and_diff(self):
        r1 = lannoc_config_backup.save_config_snapshot(self.data, {"device_id": "edge-fw", "config_text": CFG_A, "device_label": "Edge FW", "vendor": "mikrotik", "ip": "192.168.50.1"})
        self.assertTrue(r1["ok"])
        self.assertFalse(r1["drifted"])
        r2 = lannoc_config_backup.save_config_snapshot(self.data, {"device_id": "edge-fw", "config_text": CFG_B.replace("\n", "\r\n"), "note": "added guest vlan"})
        self.assertTrue(r2["drifted"])
        self.assertIn("+/interface vlan add name=guest vlan-id=30", r2["diff"])
        dev = lannoc_config_backup.list_config_backups(self.data)["devices"][0]
        self.assertEqual((dev["device_label"], dev["vendor"], dev["ip"]), ("Edge FW", "mikrotik", "192.168.50.1"))
        self.assertEqual(dev["baseline_id"], r1["snapshot"]["id"])
        self.assertEqual(dev["snapshots"][-1]["note"], "added guest vlan")
        self.assertTrue(dev["drifted"])
        acc = lannoc_config_backup.accept_config_baseline(self.data, "edge-fw", r2["snapshot"]["id"])
        self.assertEqual(acc["baseline_id"], r2["snapshot"]["id"])
        self.assertFalse(lannoc_config_backup.list_config_backups(self.data)["devices"][0]["drifted"])
        d = lannoc_config_backup.get_config_diff(self.data, "edge-fw", r1["snapshot"]["id"], r2["snapshot"]["id"])
        self.assertEqual((d["added_lines"], d["removed_lines"]), (1, 0))  # CRLF normalized, as before
        self.assertFalse(lannoc_config_backup.get_config_diff(self.data, "nope")["ok"])
        self.assertFalse(lannoc_config_backup.accept_config_baseline(self.data, "nope")["ok"])


class MigrationTests(StoreCase):
    def _seed_old_stores(self):
        (self.data / "config_backups.json").write_text(json.dumps({
            "core-sw1": [  # newest first, as the old panel stored them
                {"ts": "2026-12-02T10:00:00Z", "config": CFG_B},
                {"ts": "2026-12-01T10:00:00Z", "config": CFG_A},
            ],
        }), encoding="utf-8")
        st = lannoc_enterprise_store._load_state(self.data)
        st["config_backups"] = {"edge-fw": {
            "device_label": "Edge FW", "vendor": "mikrotik", "ip": "192.168.50.1", "baseline_id": "cfg_second",
            "snapshots": [
                {"id": "cfg_first", "sha256": "", "captured_at": "2026-11-30T08:00:00Z", "actor": "admin", "note": "", "config_text": CFG_A},
                {"id": "cfg_second", "sha256": "", "captured_at": "2026-11-30T09:00:00Z", "actor": "admin", "note": "change 42", "config_text": CFG_B},
            ],
        }}
        lannoc_enterprise_store._save_state(self.data, st)

    def test_old_stores_move_in_once_and_are_kept(self):
        self._seed_old_stores()
        v39 = lannoc_ops_features.list_and_diff_configs(self.data, "core-sw1")
        self.assertEqual([s["ts"] for s in v39["snapshots"]], ["2026-12-02T10:00:00Z", "2026-12-01T10:00:00Z"])
        self.assertFalse((self.data / "config_backups.json").exists())
        self.assertTrue((self.data / "config_backups.json.migrated").exists())
        msp = {d["device_id"]: d for d in lannoc_config_backup.list_config_backups(self.data)["devices"]}
        edge = msp["edge-fw"]
        self.assertEqual(edge["snapshot_count"], 2)
        self.assertEqual(edge["device_label"], "Edge FW")
        self.assertEqual(edge["baseline_id"], edge["snapshots"][-1]["id"])  # baseline follows its snapshot
        self.assertFalse(edge["drifted"])
        self.assertEqual(edge["snapshots"][-1]["note"], "change 42")
        d = lannoc_config_backup.get_config_diff(self.data, "edge-fw", "cfg_first", "cfg_second")  # old ids still work
        self.assertEqual(d["added_lines"], 1)
        st = lannoc_enterprise_store._load_state(self.data)
        self.assertTrue(st["config_backups_moved"])
        self.assertIn("edge-fw", st["config_backups"])  # old data kept
        # running the migrations again adds nothing
        store._MIGRATED_FNS.clear()
        self.assertEqual(lannoc_config_backup.list_config_backups(self.data)["devices"][0]["snapshot_count"], 2)
        self.assertEqual(sum(d["count"] for d in store.list_devices(self.data)), 4)

    def test_unreadable_old_file_is_left_alone(self):
        (self.data / "config_backups.json").write_text("{not json", encoding="utf-8")
        self.assertEqual(lannoc_ops_features.list_and_diff_configs(self.data)["devices"], [])
        self.assertTrue((self.data / "config_backups.json").exists())


class GitExportAndSafetyTests(StoreCase):
    def test_git_export_keeps_the_old_shape_for_all_devices(self):
        lannoc_ops_features.save_manual_config_snapshot(self.data, "core-sw1", CFG_A)
        lannoc_config_backup.save_config_snapshot(self.data, {"device_id": "edge-fw", "config_text": CFG_B})
        out = store.export_for_git(self.data)
        self.assertEqual(sorted(out), ["core-sw1", "edge-fw"])
        self.assertEqual(out["core-sw1"][0]["config"], CFG_A)
        self.assertTrue(out["edge-fw"][0]["ts"].endswith("Z"))

    def test_paths_cannot_leave_the_store(self):
        (self.data / "secret.cfg").write_text("nope", encoding="utf-8")
        self.assertIsNone(store.read_snapshot(self.data, "core-sw1", "../secret.cfg"))
        self.assertIsNone(store.read_snapshot(self.data, "..", "secret.cfg"))
        res = store.save_snapshot(self.data, "../../outside", CFG_A)
        self.assertTrue(res["ok"])
        self.assertTrue((self.data / "config_backups" / "outside").is_dir())
        self.assertFalse(store.save_snapshot(self.data, "../..", CFG_A)["ok"])

    def test_read_snapshot_and_update_device_trigger_migration(self):
        (self.data / "config_backups.json").write_text(json.dumps({
            "sw-mig": [{"ts": "2026-01-01T00:00:00Z", "config": CFG_A}],
        }), encoding="utf-8")
        store._MIGRATED_FNS.clear()
        self.assertEqual(store.read_snapshot(self.data, "sw-mig", "20260101-000000.cfg"), CFG_A)
        self.assertTrue((self.data / "config_backups.json.migrated").is_file())

        (self.data / "config_backups.json").write_text(json.dumps({
            "sw-mig2": [{"ts": "2026-01-02T00:00:00Z", "config": CFG_B}],
        }), encoding="utf-8")
        store._MIGRATED_FNS.clear()
        store.update_device(self.data, "sw-mig2", label="Switch 2")
        self.assertEqual(store.get_device(self.data, "sw-mig2")["label"], "Switch 2")
        self.assertEqual(len(store.list_snapshots(self.data, "sw-mig2")), 1)

    def test_route_panel_diff_handles_non_numeric_indices(self):
        lannoc_ops_features.save_manual_config_snapshot(self.data, "core-sw1", CFG_A)
        sent = []
        class _Req:
            def is_admin(self):
                return True

            data_dir = self.data
            def query(self, k, default=""):
                return {"device": "core-sw1", "a": "abc", "b": "xyz"}.get(k, default)
            def send(self, status, payload):
                sent.append((status, payload))
        store.route_panel_diff(_Req())
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], 200)
        self.assertTrue(sent[0][1]["ok"])


if __name__ == "__main__":
    unittest.main()
