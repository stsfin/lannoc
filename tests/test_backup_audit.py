"""The 3-2-1 backup check and the restore drill, against made-up data folders."""
import _paths  # noqa: F401
import datetime as dt
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import z9_backup_audit as audit
import z9_backup_offsite as offsite


def ago(hours):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)).isoformat()


class BackupAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_audit_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def fill(self):
        (self.d / "backups").mkdir()
        for name in ("topology.json", "settings.json", "backups/topology-v1.json"):
            (self.d / name).write_text(json.dumps({"nodes": [{"id": "a"}, {"id": "b"}]}))

    def rows(self, saved=None):
        r = audit.build_backup_audit(saved or {}, self.d)
        return r, {c["nameKey"]: (c["status"], c["detailKey"]) for c in r["checks"]}

    def test_an_empty_folder_has_no_backup(self):
        r, rows = self.rows({"truenas": {"host": "nas.example"}})
        self.assertEqual((r["score"], r["grade"]), (0, "C"))
        self.assertEqual(rows["backupAuditLive"], ("missing", "backupAuditDamaged"))
        self.assertEqual(rows["backupAuditGit"], ("warn", "caNotSet"))

    def test_switched_on_is_not_the_same_as_saved(self):
        self.fill()
        _, rows = self.rows({"gitBackup": {"enabled": True}, "googleDrive": {"refreshToken": "x"}})
        self.assertEqual(rows["backupAuditGit"], ("warn", "backupAuditNever"))
        self.assertEqual(rows["backupAuditGdrive"], ("warn", "backupAuditManual"))
        _, rows = self.rows({"gitBackup": {"enabled": True, "lastStatus": "error", "lastError": "synthetic"}})
        self.assertEqual(rows["backupAuditGit"], ("warn", "backupAuditFailed"))

    def test_three_copies_with_one_away_is_full_marks(self):
        self.fill()
        r, _ = self.rows({"gitBackup": {"enabled": True, "lastStatus": "ok", "lastPushAt": ago(700)}})
        self.assertEqual((r["score"], r["grade"], r["rules"]), (100, "A+", {"copies": True, "places": True, "offsite": True}))

    def test_a_folder_on_a_nas_is_another_place_but_not_off_site(self):
        self.fill()
        cfg = {**offsite.load_offsite_config(self.d), "enabled": True, "target_type": "local_folder", "last_sync_ok": True, "last_sync_at": ago(5)}
        (self.d / "backup_offsite.json").write_text(json.dumps(cfg))
        r, rows = self.rows()
        self.assertEqual(rows["backupAuditOffsite"], ("ok", "backupAuditLast"))
        self.assertEqual(r["rules"], {"copies": True, "places": True, "offsite": False})

    def test_the_drill_opens_the_files_and_creates_none(self):
        self.fill()
        with sqlite3.connect(self.d / "good.db") as c:
            c.execute("create table t(x)")
        c.close()
        before = sorted(p.name for p in self.d.iterdir())
        r = audit.run_dr_backup_drill({}, self.d)
        self.assertEqual((r["ok"], r["score"]), (True, 100), r)
        self.assertEqual(r["checks"][0]["detailParams"]["count"], 2)
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), before)

        (self.d / "broken.db").write_bytes(b"SQLite format 3\0" + b"x" * 4000)
        (self.d / "topology.json").write_text("{half")
        r = audit.run_dr_backup_drill({}, self.d)
        self.assertEqual({c["name"] for c in r["checks"] if not c["ok"]}, {"broken.db", "topology.json"})


if __name__ == "__main__":
    unittest.main()
