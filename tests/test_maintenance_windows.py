"""One maintenance-window store for the NOC card and the RMM calendar (synthetic windows, both directions)."""
import _paths  # noqa: F401
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import lannoc_maintenance as noc
import lannoc_maintenance as mw

RMM_WEEKLY = {"id": "mw_patch", "name": "Patch night", "scope_type": "customer", "scope_id": "cust1", "recurrence": "weekly",
              "start_iso": "", "end_iso": "", "start_time": "02:00", "duration_min": 120, "weekdays": [6], "day_of_month": 1,
              "mute_alerts": True, "show_status_banner": True, "banner_message": "", "enabled": True}
NOC_DAILY = {"id": "a1b2", "name": "Nightly reboot", "target": "192.168.50.0/24", "mode": "daily", "start": "02:00", "end": "02:30", "enabled": True}
NOC_ONCE = {"id": "c3d4", "name": "Switch swap", "target": "sw-core", "mode": "once", "start": "2026-12-22T22:00:00", "end": "2026-12-22T23:00:00", "enabled": True}


def _local(h, m, day=None):
    base = datetime.now().astimezone()
    d = base.date() if day is None else day
    return datetime(d.year, d.month, d.day, h, m, tzinfo=base.tzinfo)


class MaintenanceStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_mw_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def _write_old_file(self):
        (self.d / "maintenance_windows.json").write_text(json.dumps([RMM_WEEKLY, NOC_DAILY, NOC_ONCE]), encoding="utf-8")

    def test_old_mixed_file_is_converted_once(self):
        self._write_old_file()
        rows = {w["id"]: w for w in mw.list_windows(self.d)["windows"]}
        self.assertEqual(rows["mw_patch"]["scope_type"], "customer")  # RMM window untouched
        self.assertEqual(rows["mw_patch"]["recurrence"], "weekly")
        daily = rows["mw_a1b2"]
        self.assertEqual((daily["scope_type"], daily["scope_id"], daily["recurrence"]), ("device", "192.168.50.0/24", "daily"))
        self.assertEqual((daily["start_time"], daily["duration_min"], daily["time_zone"]), ("02:00", 30, "local"))
        self.assertFalse(daily["show_status_banner"])  # NOC windows never put up a status-page banner
        once = rows["mw_c3d4"]
        self.assertEqual((once["recurrence"], once["start_iso"], once["end_iso"]), ("once", "2026-12-22T22:00:00Z", "2026-12-22T23:00:00Z"))
        saved = json.loads((self.d / "maintenance_windows.json").read_text(encoding="utf-8"))
        self.assertTrue(all("recurrence" in w for w in saved))

    def test_converted_windows_mute_the_same_devices_as_before(self):
        self._write_old_file()
        self.assertTrue(mw.is_device_in_maintenance(self.d, ip="192.168.50.7", now=_local(2, 15)))
        self.assertFalse(mw.is_device_in_maintenance(self.d, ip="192.168.50.7", now=_local(3, 15)))
        self.assertFalse(mw.is_device_in_maintenance(self.d, ip="10.0.0.7", now=_local(2, 15)))
        in_once = datetime(2026, 12, 22, 22, 30, tzinfo=timezone.utc)
        self.assertTrue(mw.is_device_in_maintenance(self.d, node_id="sw-core", now=in_once))
        self.assertFalse(mw.is_device_in_maintenance(self.d, node_id="ap-attic", now=in_once))
        # the customer-scoped RMM window is about RMM endpoints, not map devices
        sunday = datetime(2026, 12, 27, 2, 30, tzinfo=timezone.utc)  # a Sunday, inside "Patch night"
        self.assertTrue(mw.is_window_active(RMM_WEEKLY, sunday))
        self.assertFalse(mw.is_device_in_maintenance(self.d, ip="10.0.0.7", now=sunday))

    def test_noc_api_save_keeps_rmm_windows(self):
        """The old bug: a save from the NOC card wiped the RMM windows' scope and schedule."""
        self._write_old_file()
        current = noc.get_maintenance_windows(self.d)
        noc_rows = [w for w in current if w.get("converted_from") == "noc" and w["id"] != "mw_c3d4"]  # card drops one
        noc.save_maintenance_windows(self.d, noc_rows + [{"name": "New", "target": "all", "mode": "once", "start": "2026-12-24T01:00:00", "end": "2026-12-24T02:00:00"}])
        rows = {w["id"]: w for w in mw.list_windows(self.d)["windows"]}
        self.assertEqual((rows["mw_patch"]["scope_type"], rows["mw_patch"]["scope_id"], rows["mw_patch"]["recurrence"]), ("customer", "cust1", "weekly"))
        self.assertNotIn("mw_c3d4", rows)
        self.assertIn("mw_a1b2", rows)
        self.assertEqual(len(rows), 3)

    def test_noc_view_fields_for_old_readers(self):
        self._write_old_file()
        view = {w["id"]: w for w in noc.get_maintenance_windows(self.d)}
        self.assertEqual({k: view["mw_a1b2"][k] for k in ("target", "mode", "start", "end")},
                         {"target": "192.168.50.0/24", "mode": "daily", "start": "02:00", "end": "02:30"})
        self.assertEqual(view["mw_patch"]["target"], "customer")

    def test_window_saved_on_one_card_shows_and_mutes_on_the_other(self):
        res = mw.save_window(self.d, {"name": "Firmware", "scope_type": "device", "scope_id": "10.1.1.0/24", "recurrence": "daily",
                                      "time_zone": "local", "start_time": "23:30", "duration_min": 60, "show_status_banner": False})
        self.assertTrue(res["ok"])
        self.assertEqual(noc.get_maintenance_windows(self.d)[0]["target"], "10.1.1.0/24")
        self.assertTrue(noc.is_in_maintenance(self.d, ip="10.1.1.9") == mw.is_device_in_maintenance(self.d, ip="10.1.1.9"))
        self.assertTrue(mw.is_device_in_maintenance(self.d, ip="10.1.1.9", now=_local(0, 10) + timedelta(days=1)))  # past midnight
        self.assertFalse(mw.save_window(self.d, {"name": "x", "scope_type": "device", "recurrence": "daily"})["ok"])

    def test_all_scope_rmm_window_now_mutes_map_alerts(self):
        mw.save_window(self.d, {"name": "Everything", "scope_type": "all", "recurrence": "daily", "start_time": "04:00", "duration_min": 30})
        at = datetime.now(timezone.utc).replace(hour=4, minute=10, second=0, microsecond=0)
        self.assertTrue(mw.is_device_in_maintenance(self.d, ip="192.168.50.20", now=at))


if __name__ == "__main__":
    unittest.main()
