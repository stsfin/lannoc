"""Rack sensors: readings in both Shelly formats, limits, and alerts when a value crosses one."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401

import lannoc_rack_env_power as env


class RackSensorTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_rack_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.alerts: list[tuple] = []

    def poll(self, answer) -> dict:
        with mock.patch.object(env, "_get_json", side_effect=answer if isinstance(answer, Exception) else None, return_value=answer):
            return env.poll_rack_env_sensors(self.d, {}, lambda *a: self.alerts.append(a))

    def test_shelly_formats(self) -> None:
        old = {"tmp": {"value": 24.0, "tC": 23.5}, "hum": {"value": 41}, "flood": True, "sensor": {"state": "open"}}
        new = {"temperature:0": {"tC": 0.0}, "humidity:0": {"rh": 55.2}, "flood:0": {"alarm": False}}
        self.assertEqual([env.shelly_reading(old, k) for k in ("temp", "humidity", "leak", "door")], [23.5, 41, "on", "open"])
        self.assertEqual([env.shelly_reading(new, k) for k in ("temp", "humidity", "leak", "door")], [0.0, 55.2, "off", None])

    def test_limits(self) -> None:
        st = lambda **s: env._evaluate_sensor_status(s)
        self.assertEqual((st(type="temp", value=""), st(type="temp", value=24), st(type="temp", value=35), st(type="temp", value=38)), ("unknown", "ok", "warn", "critical"))
        self.assertEqual(st(type="temp", value=5, minThreshold=0), "ok")  # a limit of zero counts
        self.assertEqual(st(type="temp", value=1, minThreshold=-20, maxThreshold=0), "critical")
        self.assertEqual((st(type="leak", value="on"), st(type="leak", value="dry"), st(type="leak", value="")), ("critical", "ok", "unknown"))
        self.assertEqual((st(type="door", value="open"), st(type="door", value="close")), ("warn", "ok"))

    def test_alerts_once_on_each_change(self) -> None:
        env.save_rack_env_sensor(self.d, {"name": "Top", "type": "temp", "source": "shelly", "entityId": "192.0.2.30"})
        for t in (24, 24, 40, 41, 24):
            self.poll({"temperature:0": {"tC": t}})
        self.assertEqual([a[0] for a in self.alerts], ["rack_sensor_critical", "rack_sensor_ok"])
        self.assertIn("Top (Main Rack): 40", self.alerts[0][3])

    def test_a_failed_reading_keeps_the_old_one_and_says_so(self) -> None:
        env.save_rack_env_sensor(self.d, {"name": "Top", "type": "temp", "source": "shelly", "entityId": "192.0.2.30"})
        self.assertEqual(env.get_rack_env_sensors(self.d)["sensors"][0]["updatedAt"], "")
        self.poll({"temperature:0": {"tC": 25}})
        stamp = env.get_rack_env_sensors(self.d)["sensors"][0]["updatedAt"]
        res = self.poll(OSError("timed out"))
        s = res["sensors"][0]
        self.assertEqual((s["value"], s["updatedAt"], s["lastError"], res["pulled"]), (25, stamp, "timed out", 0))
        self.assertEqual(self.alerts, [])
        self.assertEqual(self.poll({"other": 1})["sensors"][0]["lastError"], "No reading in the answer")


if __name__ == "__main__":
    unittest.main()
