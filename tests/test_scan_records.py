"""What a scan leaves behind: uptime, latency and known devices (made-up devices)."""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401

import lannoc_device_uptime as inc
import lannoc_latency as lat
import lannoc_rogue_mac as rogue
import scan_records

DAY = 86400
A = {"id": "a", "label": "Syn-A", "ip": "192.0.2.1", "mac": "02:00:00:00:00:0A", "online": True, "pingMs": 2.0}
B = {"id": "b", "label": "Syn-B", "ip": "192.0.2.1", "mac": "02:00:00:00:00:0B", "online": True}
C = {"id": "c", "label": "Syn-C", "ip": "192.0.2.3", "mac": "02:00:00:00:00:0C", "online": True}


class Case(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_scan_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.now = time.time()
        clock = mock.patch("time.time", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        lat._LATENCY_CACHE.clear()
        self.addCleanup(lat._LATENCY_CACHE.clear)
        self.log: list[str] = []

    def scan(self, *nodes: dict, after: float = 0) -> None:
        self.now += after
        (self.d / "topology.json").write_text(json.dumps({"nodes": nodes}), encoding="utf-8")
        scan_records.save(self.d, [dict(n) for n in nodes], self.log.append)

    def uptime(self) -> dict[str, tuple]:
        return {u["nodeId"]: (u["uptime7d"], u["uptime30d"], u["status"]) for u in inc.get_incidents_and_uptime(self.d)["uptime"]}


class UptimeTests(Case):
    def test_only_recorded_time_counts(self) -> None:
        self.scan(A)
        self.assertEqual(self.uptime(), {"a": (None, None, "up")})  # no time has passed yet
        self.scan({**A, "online": False}, after=3 * DAY)
        self.scan(A, after=DAY)
        self.assertEqual(self.uptime(), {"a": (75.0, 75.0, "up")})  # not 4 of 30 days
        self.now += 10 * DAY
        self.assertEqual(self.uptime()["a"], (100.0, round(13 / 14 * 100, 2), "up"))

    def test_a_device_that_never_changed(self) -> None:
        self.scan(A, {**C, "online": False})
        self.now += 2 * DAY
        self.assertEqual(self.uptime(), {"a": (100.0, 100.0, "up"), "c": (0.0, 0.0, "down")})

    def test_unknown_is_not_down(self) -> None:
        nobody = {"id": "u", "label": "Syn-Shelf"}
        self.scan(A, nobody)
        self.scan({**A, "online": None}, nobody, after=DAY)
        self.scan(A, nobody, after=5 * DAY)
        self.now += DAY
        self.assertEqual(self.uptime(), {"a": (100.0, 100.0, "up"), "u": (None, None, "unknown")})
        self.assertEqual({e["status"] for e in inc.get_incidents_and_uptime(self.d)["events"]}, {"up"})

    def test_an_older_version_said_down_for_a_device_nobody_checks(self) -> None:
        old = {"id": "x", "nodeId": "u", "name": "Syn-Shelf", "ip": "", "status": "down", "ts": int(self.now) - DAY, "iso": ""}
        (self.d / "node_state_events.json").write_text(json.dumps({"states": {"u": "down"}, "events": [old]}), encoding="utf-8")
        self.scan({"id": "u", "label": "Syn-Shelf"})
        self.assertEqual((self.uptime(), inc.get_incidents_and_uptime(self.d)["events"]), ({"u": (None, None, "unknown")}, []))

    def test_a_change_older_than_the_list(self) -> None:
        self.scan(A, C)
        for n in range(1100):
            self.scan(A, {**C, "online": bool(n % 2)}, after=60)
        self.assertEqual(len(json.loads((self.d / "node_state_events.json").read_text("utf-8"))["events"]), 1000)
        self.assertEqual(self.uptime()["a"], (100.0, 100.0, "up"))

    def test_a_removed_device_is_gone_and_the_file_is_read_once(self) -> None:
        self.scan(A, C)
        real, reads = inc._read_node_states, []
        with mock.patch.object(inc, "_read_node_states", lambda d: reads.append(1) or real(d)):
            self.scan(*[{**A, "id": f"n{i}"} for i in range(50)], after=60)
        self.assertEqual(len(reads), 1)
        self.assertNotIn("c", self.uptime())


class LatencyTests(Case):
    def test_an_unused_address_goes_after_a_week(self) -> None:
        self.scan(A, C)
        self.scan(A, after=6 * DAY)
        self.assertEqual(sorted(json.loads((self.d / "latency_history.json").read_text("utf-8"))), ["192.0.2.1", "192.0.2.3"])
        self.scan(A, after=2 * DAY)
        self.assertEqual(sorted(json.loads((self.d / "latency_history.json").read_text("utf-8"))), ["192.0.2.1"])

    def test_offline_devices_keep_theirs_and_unknown_ones_get_none(self) -> None:
        self.scan(A, C)
        self.scan(A, {**C, "online": False}, {"id": "u", "ip": "192.0.2.9"}, after=8 * DAY)
        got = lat.get_latency_history(self.d)["summaries"]
        self.assertEqual((sorted(got), got["192.0.2.3"]["lossPct"]), (["192.0.2.1", "192.0.2.3"], 50.0))


class EndOfScanTests(Case):
    def test_an_error_in_one_does_not_stop_the_others(self) -> None:
        def broken(*_a: object) -> None:
            raise RuntimeError("syn-broken")
        for name in ("flush_latency_history", "record_latency_sample"):
            with self.subTest(name), mock.patch.object(scan_records, name, broken):
                self.log.clear()
                (self.d / "rogue_macs.json").unlink(missing_ok=True)
                self.scan(A)
                self.assertEqual(self.log, ["Scan: the latency could not be saved: syn-broken"])
                self.assertEqual((self.uptime()["a"][2], (self.d / "rogue_macs.json").is_file()), ("up", True))


class KnownDeviceTests(Case):
    def found(self, *nodes: dict, after: float = 0) -> list[str]:
        self.now += after
        return [f["type"] for f in rogue.evaluate_rogue_devices(self.d, list(nodes))["newFindings"]]

    def test_a_conflict_that_comes_back_is_reported_again(self) -> None:
        self.found(A, C)
        self.assertEqual(self.found(A, C, B, after=60), ["new_mac", "mac_conflict"])
        rogue.update_rogue_mac(self.d, "", "ack_all")
        for _ in range(3):  # it goes on, and also when its devices are known
            self.assertEqual(self.found(A, C, B, after=2 * 3600), [])
        self.assertEqual(self.found(A, C, after=60), [])
        self.assertEqual(self.found(A, C, B, after=600), [])  # asleep for a moment
        self.assertEqual(self.found(A, C, after=60), [])
        self.assertEqual(self.found(A, C, B, after=4000), ["mac_conflict"])  # solved, and now it is back
        self.assertEqual(self.found(A, C, after=60) + self.found(A, C, after=4000), [])
        self.assertEqual(self.found(A, C, B, after=60), [])  # nobody has seen the last alert yet

    def test_conflicts_of_an_older_file(self) -> None:
        self.found(A, C)
        self.found(A, C, B, after=60)
        rogue.update_rogue_mac(self.d, "", "ack_all")
        path = self.d / "rogue_macs.json"
        state = json.loads(path.read_text("utf-8"))
        del state["conflicts"]
        path.write_text(json.dumps(state), encoding="utf-8")
        self.assertEqual(self.found(A, C, B, after=60), [])

    def test_marking_during_a_scan_is_kept(self) -> None:
        self.found(A)
        self.found(A, C)
        real, waiting = rogue._write_json, threading.Event()
        marker = threading.Thread(target=lambda: rogue.update_rogue_mac(self.d, C["mac"], "ack"))

        def slow(path: Path, data: object) -> None:
            if not waiting.is_set():
                waiting.set()
                marker.start()
                marker.join(0.3)
            real(path, data)
        with mock.patch.object(rogue, "_write_json", slow):
            self.found(A, C)
            marker.join(5)
        self.assertTrue(json.loads((self.d / "rogue_macs.json").read_text("utf-8"))["known"][C["mac"]]["acked"])


if __name__ == "__main__":
    unittest.main()