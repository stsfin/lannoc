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

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from lannoc_backup import BackupManager  # noqa: E402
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
    def test_prunes_only_unreferenced_old_images(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            images = ImageStore(root / "images")
            bm = BackupManager(root / "backups", max_keep=5, daily_keep=5)

            images.put("in-map.png", _PNG_1X1)
            images.put("in-backup.png", _PNG_1X1)
            images.put("in-settings.png", _PNG_1X1)
            images.put("orphan-old.png", _PNG_1X1)
            images.put("orphan-fresh.png", _PNG_1X1)
            (root / "images" / "notes.txt").write_text("keep non-image", encoding="utf-8")

            # Make all files except orphan-fresh.png older than 2 hours
            old_ts = time.time() - 7200
            for fname in ("in-map.png", "in-backup.png", "in-settings.png", "orphan-old.png"):
                os.utime(root / "images" / fname, (old_ts, old_ts))

            # Backup references in-backup.png
            bm.create_backup(_make_topo(1, photo="/api/images/in-backup.png"))
            # Current map references only in-map.png
            cur_topo = _make_topo(2, photo="/api/images/in-map.png")
            # Settings references in-settings.png
            settings = {"branding": {"logoUrl": "/api/images/in-settings.png"}}

            removed = images.prune_unused(cur_topo, bm.backups_dir, settings=settings, min_age_seconds=3600)
            self.assertEqual(removed, ["orphan-old.png"])
            self.assertFalse((root / "images" / "orphan-old.png").exists())
            for kept in ("in-map.png", "in-backup.png", "in-settings.png", "orphan-fresh.png", "notes.txt"):
                self.assertTrue((root / "images" / kept).exists(), f"{kept} should have been kept")

            # With min_age_seconds=0, orphan-fresh.png is also cleaned up
            removed2 = images.prune_unused(cur_topo, bm.backups_dir, settings=settings, min_age_seconds=0)
            self.assertEqual(removed2, ["orphan-fresh.png"])


if __name__ == "__main__":
    unittest.main()
