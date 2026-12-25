"""Tests for daily map backup retention and unused uploaded image cleanup."""
from __future__ import annotations

import datetime
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from lannoc_backup import BackupManager  # noqa: E402
import lannoc_image_store as store  # noqa: E402
from lannoc_image_store import ImageStore  # noqa: E402

_PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?"
    b"\x00\x05\xfe\x02\xfeA\xe2&\x05\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _make_topo(ver: int, photo: str = "") -> dict:
    node = {"id": "n1", "label": f"Host v{ver}", "x": 100, "y": 100}
    if photo:
        node["photo"] = photo
    return {"meta": {"version": ver}, "nodes": [node], "links": []}


class TestBackupDailyRetention(unittest.TestCase):
    def test_same_day_saves_stay_capped_at_max_keep(self):
        with tempfile.TemporaryDirectory() as td:
            bm = BackupManager(pathlib.Path(td), max_keep=5, daily_keep=14)
            for i in range(1, 10):
                bm.create_backup(_make_topo(i))
            listed = bm.list_backups()
            self.assertEqual(len(listed), 5)

    def test_multi_day_keeps_newest_max_keep_plus_one_per_earlier_day(self):
        with tempfile.TemporaryDirectory() as td:
            bdir = pathlib.Path(td)
            bm = BackupManager(bdir, max_keep=3, daily_keep=5)

            now = datetime.datetime.now().astimezone()
            # Seed 2 backups per day for each of the past 8 days
            for days_ago in range(1, 9):
                day_dt = now - datetime.timedelta(days=days_ago)
                for hour, ver in ((9, days_ago * 10 + 1), (18, days_ago * 10 + 2)):
                    ts = day_dt.replace(hour=hour, minute=0, second=0, microsecond=0)
                    name = f"topology-v{ver}-{ts.strftime('%Y%m%dT%H%M%S')}.json"
                    p = bdir / name
                    p.write_text(json.dumps(_make_topo(ver)), encoding="utf-8")
                    epoch = ts.timestamp()
                    os.utime(p, (epoch, epoch))

            # Now make 5 rapid saves today
            for v in range(200, 205):
                bm.create_backup(_make_topo(v))

            listed = bm.list_backups()
            # Should keep 3 newest from today + 5 daily snapshots (days_ago 1..5, taking the 18:00 newer one each day)
            self.assertEqual(len(listed), 8)
            days_kept = [bm._backup_day(item) for item in listed]
            today_str = now.strftime("%Y-%m-%d")
            self.assertEqual(days_kept.count(today_str), 3)
            for d in range(1, 6):
                d_str = (now - datetime.timedelta(days=d)).strftime("%Y-%m-%d")
                self.assertEqual(days_kept.count(d_str), 1)
                # Ensure the newer (18:00 -> ver = d*10 + 2) was kept for that day
                day_entry = next(x for x in listed if bm._backup_day(x) == d_str)
                self.assertEqual(day_entry["version"], d * 10 + 2)
            # Days 6..8 should have been pruned
            for d in range(6, 9):
                d_str = (now - datetime.timedelta(days=d)).strftime("%Y-%m-%d")
                self.assertNotIn(d_str, days_kept)


class TestUnusedImageCleanup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_pictures_")
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.images = ImageStore(self.root / "images")
        self.backups = BackupManager(self.root / "backups", max_keep=5, daily_keep=5)
        self.now = time.time()
        p = mock.patch.object(store.time, "time", lambda: self.now)
        p.start()
        self.addCleanup(p.stop)

    def prune(self, used="", settings=None):
        return self.images.prune_unused(_make_topo(2, photo=f"/api/images/{used}" if used else ""), self.backups.backups_dir, settings)

    def there(self):
        return sorted(p.name for p in (self.root / "images").iterdir())

    def test_only_what_nothing_uses_for_a_month_is_deleted(self):
        for name in ("in-map.png", "in-backup.png", "in-settings.png", "orphan.png"):
            self.images.put(name, _PNG_1X1)
            os.utime(self.root / "images" / name, (self.now - 90 * 86400,) * 2)  # uploaded long ago
        (self.root / "images" / "notes.txt").write_text("not a picture", encoding="utf-8")
        self.backups.create_backup(_make_topo(1, photo="/api/images/in-backup.png"))
        settings = {"branding": {"logoUrl": "/api/images/in-settings.png"}}
        self.assertEqual(self.prune("in-map.png", settings), [], "removed only now: undo or a Git restore may bring it back")
        self.now += 29 * 86400
        self.assertEqual(self.prune("in-map.png", settings), [])
        self.now += 2 * 86400
        self.assertEqual(self.prune("in-map.png", settings), ["orphan.png"])
        self.assertEqual(self.there(), ["in-backup.png", "in-map.png", "in-settings.png", "notes.txt", "unused.json"])

    def test_the_month_starts_again_when_a_picture_was_used_or_stored_again(self):
        self.images.put("a.png", _PNG_1X1)
        self.prune()
        self.now += 20 * 86400
        self.prune("a.png")  # an undo brought it back
        self.now += 20 * 86400
        self.assertEqual(self.prune(), [])
        self.now += 20 * 86400
        self.images.put("a.png", _PNG_1X1)  # an imported bundle stores it under its own name
        os.utime(self.root / "images" / "a.png", (self.now,) * 2)
        self.now += 20 * 86400
        self.assertEqual(self.prune(), [])
        self.now += 11 * 86400
        self.assertEqual(self.prune(), ["a.png"])

    def test_a_backup_that_cannot_be_opened_stops_the_clean_up(self):
        self.images.put("a.png", _PNG_1X1)
        self.backups.create_backup(_make_topo(1, photo="/api/images/a.png"))
        self.prune()
        self.now += 60 * 86400
        with mock.patch.object(pathlib.Path, "read_text", side_effect=PermissionError("locked")):
            self.assertRaises(PermissionError, self.prune)
        self.assertIn("a.png", self.there())
        next((self.root / "backups").iterdir()).write_bytes(b'\xff{"photo": "/api/images/a.png"')  # damaged, but the name is still there
        self.assertEqual(self.prune(), [])

    def test_a_damaged_note_deletes_nothing(self):
        self.images.put("a.png", _PNG_1X1)
        for text in ("{", "[]", '{"a.png": "x"}', '{"a.png": 99999999999999}'):
            (self.root / "images" / "unused.json").write_text(text, encoding="utf-8")
            self.assertEqual(self.prune(), [], text)
        self.assertIn("a.png", self.there())


if __name__ == "__main__":
    unittest.main()
