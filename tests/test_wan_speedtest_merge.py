"""Synthetic round-trip, migration, and HTTP route tests for the unified WAN speedtest store."""
import _paths  # noqa: F401
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_ops
import lannoc_speedtest_tracker
import lannoc_wan_speedtest as ws


def _fake_probe(down: float = 250.5, up: float = 95.2, idle: float = 11.4, loaded: float = 18.9):
    def _fn():
        return {
            "ok": True,
            "down_mbps": down,
            "up_mbps": up,
            "idle_ms": idle,
            "loaded_ms": loaded,
            "bloat_ms": round(loaded - idle, 1),
            "jitter_ms": 1.2,
            "bytes": 8_000_000,
            "method": "steady",
            "grade": ws.grade_bufferbloat(loaded - idle),
        }
    return _fn


class UnifiedSpeedtestStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_wan_st_")
        self.d = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_one_time_migration_from_isp_json_and_v42_settings(self) -> None:
        (self.d / "isp-speed.json").write_text(json.dumps([
            {"ts": "2026-01-01T10:00:00Z", "mbps": 120.5, "uploadMbps": 45.0, "latencyMs": 14, "bytes": 200000000},
        ]), encoding="utf-8")
        saved = {
            "v42SpeedHistory": [
                {"ts": "2026-01-02 12:00", "pingMs": 12.5, "downMbps": 180.0, "error": ""},
            ]
        }

        status = ws.get_status(self.d, saved_settings=saved)
        self.assertEqual(status["summary"]["count"], 2)
        self.assertFalse((self.d / "isp-speed.json").exists())
        self.assertTrue((self.d / "isp-speed.json.migrated").is_file())
        # Old v42SpeedHistory in settings dict is left untouched
        self.assertEqual(len(saved["v42SpeedHistory"]), 1)

        # Idempotent: reading again with the same settings does not duplicate
        status2 = ws.get_status(self.d, saved_settings=saved)
        self.assertEqual(status2["summary"]["count"], 2)

        # Both legacy views see all migrated samples
        v42 = ws.list_v42_history(self.d, saved_settings=saved)
        self.assertEqual(len(v42), 2)
        isp = ws.run_isp_compat(self.d, sample_only=True, saved_settings=saved)
        self.assertEqual(len(isp["history"]), 2)

    def test_all_three_apis_share_one_store(self) -> None:
        r_v56 = ws.run_speedtest(self.d, source="manual", probe_fn=_fake_probe(300.0, 100.0, 10.0, 14.0))
        self.assertTrue(r_v56["ok"])

        r_v42 = ws.run_v42_speedtest(self.d, probe_fn=_fake_probe(280.0, 90.0, 12.0, 16.0))
        self.assertTrue(r_v42["ok"])
        self.assertEqual(r_v42["latest"]["downMbps"], 280.0)
        self.assertEqual(len(r_v42["history"]), 2)

        r_isp = ws.run_isp_compat(self.d, probe_fn=_fake_probe(260.0, 85.0, 13.0, 18.0))
        self.assertTrue(r_isp["ok"])
        self.assertEqual(r_isp["mbps"], 260.0)
        self.assertEqual(r_isp["uploadMbps"], 85.0)
        self.assertEqual(len(r_isp["history"]), 3)

        # Legacy lannoc_ops.run_isp_speedtest delegates into the same unified store
        hist_via_ops = lannoc_ops.run_isp_speedtest(str(self.d / "isp-speed.json"), sample_only=True)
        self.assertEqual(len(hist_via_ops["history"]), 3)

        # Clear empties the unified store for every view
        self.assertTrue(ws.clear_history(self.d)["ok"])
        self.assertEqual(ws.get_status(self.d)["summary"]["count"], 0)
        self.assertEqual(ws.list_v42_history(self.d), [])

    def test_speedtest_tracker_sync_writes_into_unified_store(self) -> None:
        fake_tracker = {
            "ok": True,
            "count": 1,
            "latest": {"ts": "2026-02-01T08:00:00Z", "mbps": 450.0, "uploadMbps": 200.0, "latencyMs": 9.5, "server": "Helsinki", "source": "speedtest-tracker"},
            "history": [{"ts": "2026-02-01T08:00:00Z", "mbps": 450.0, "uploadMbps": 200.0, "latencyMs": 9.5, "server": "Helsinki", "source": "speedtest-tracker"}],
        }
        sent = []

        class _Req:
            data_dir = self.d
            def body(self, allow_empty=False):
                return {"host": "192.0.2.50", "port": 8080}
            def settings(self):
                return {}
            def send(self, st, payload):
                sent.append((st, payload))

        with mock.patch.object(lannoc_speedtest_tracker, "fetch_results", return_value=fake_tracker):
            ws.route_tracker_sync(_Req())
        self.assertEqual(sent[0][0], 200)
        st = ws.get_status(self.d)
        self.assertEqual(st["summary"]["count"], 1)
        self.assertEqual(st["history"][0]["down_mbps"], 450.0)
        self.assertEqual(st["history"][0]["source"], "speedtest-tracker")

    def test_unreadable_legacy_isp_file_is_left_alone(self) -> None:
        (self.d / "isp-speed.json").write_text("{broken json", encoding="utf-8")
        st = ws.get_status(self.d)
        self.assertEqual(st["summary"]["count"], 0)
        self.assertTrue((self.d / "isp-speed.json").is_file())

    def test_maybe_run_scheduled_respects_enabled_and_interval(self) -> None:
        # Disabled by default -> returns None
        self.assertIsNone(ws.maybe_run_scheduled(self.d, probe_fn=_fake_probe(100.0, 50.0)))
        # Enable -> runs immediately when never run before
        ws.save_config(self.d, {"enabled": True, "interval_hours": 6})
        r1 = ws.maybe_run_scheduled(self.d, probe_fn=_fake_probe(150.0, 60.0))
        self.assertIsNotNone(r1)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["result"]["source"], "scheduled")
        # Immediate second check -> skipped because interval hasn't elapsed
        self.assertIsNone(ws.maybe_run_scheduled(self.d, probe_fn=_fake_probe(150.0, 60.0)))



class SpeedtestHistoryOrderTests(unittest.TestCase):
    """Samples from the old stores and the Speedtest Tracker can be older than what the store holds.
    "latest" is the last entry, so history must stay in time order across all three time formats."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="z9_ws_order_")
        self.addCleanup(self._tmp.cleanup)
        self.data = Path(self._tmp.name)

    def test_migrated_older_samples_do_not_become_latest(self):
        (self.data / "wan_speedtest.json").write_text(json.dumps({"history": [
            {"ts": "2026-12-10T08:00:00Z", "down_mbps": 300.0, "source": "scheduled"}]}), encoding="utf-8")
        (self.data / "isp-speed.json").write_text(json.dumps([
            {"ts": "2026-12-01T08:00:00+00:00", "mbps": 90.0}]), encoding="utf-8")
        saved = {"v42SpeedHistory": [{"ts": "2026-12-05 10:00", "pingMs": 9.0, "downMbps": 120.0}]}
        st = ws.get_status(self.data, saved)
        self.assertEqual(st["summary"]["latest"]["down_mbps"], 300.0)
        self.assertEqual([h["down_mbps"] for h in st["history"]], [300.0, 120.0, 90.0])  # newest first

    def test_tracker_samples_are_placed_by_their_own_time(self):
        ws.run_speedtest(self.data, probe_fn=_fake_probe(down=400.0))
        ws.record_samples(self.data, [{"ts": "2020-01-01T00:00:00Z", "down_mbps": 50.0}], source="tracker")
        self.assertEqual(ws.get_status(self.data)["summary"]["latest"]["down_mbps"], 400.0)

    def test_an_out_of_order_store_is_repaired_once(self):
        (self.data / "wan_speedtest.json").write_text(json.dumps({"history": [
            {"ts": "2026-12-10T08:00:00Z", "down_mbps": 300.0}, {"ts": "2026-12-01T08:00:00Z", "down_mbps": 90.0}],
            "migrated_sources": ["isp-speed.json", "v42SpeedHistory"]}), encoding="utf-8")
        self.assertEqual(ws.get_status(self.data)["summary"]["latest"]["down_mbps"], 300.0)
        on_disk = json.loads((self.data / "wan_speedtest.json").read_text(encoding="utf-8"))["history"]
        self.assertEqual([h["down_mbps"] for h in on_disk], [90.0, 300.0])

    def test_unparseable_times_sort_first_and_do_not_crash(self):
        (self.data / "wan_speedtest.json").write_text(json.dumps({"history": [
            {"ts": "2026-12-10T08:00:00Z", "down_mbps": 300.0}, {"ts": "garbage", "down_mbps": 1.0}]}), encoding="utf-8")
        self.assertEqual(ws.get_status(self.data)["summary"]["latest"]["down_mbps"], 300.0)

if __name__ == "__main__":
    unittest.main()
