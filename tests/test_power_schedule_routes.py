"""Off-hours power schedules (/api/v61/green-energy): Z9 stores them and works out the savings; nothing is switched."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase

G = "/api/v61/green-energy"


class PowerScheduleTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "v61_green_energy.json").unlink(missing_ok=True)

    def save(self, **f: object) -> dict:
        st, res = self.call("POST", G + "/save", {"name": "Synthetic lab", "targets": "02:00:00:00:00:01, syn-pc", **f})
        self.assertEqual(st, 200, res)
        return res["schedule"]

    def test_the_savings(self) -> None:
        s = self.save(shutdown_time="20:00", wake_time="06:00", watts_per_device=100, kwh_rate=0.2)
        self.assertEqual((s["targets"], s["savings"]["off_hours_per_day"], s["savings"]["monthly_kwh_saved"], s["savings"]["monthly_cost_saved"]),
                         (["02:00:00:00:00:01", "syn-pc"], 10.0, 43.3, 8.66))
        r = self.call("GET", G + "/schedules")[1]
        self.assertEqual((len(r["schedules"]), r["totals"]["monthly_kwh_saved"]), (1, 43.3))
        self.assertEqual(self.call("POST", G + "/delete", {"id": s["id"]})[1]["deleted"], True)

    def test_no_devices_is_refused(self) -> None:
        for bad in ("", " , "):
            st, res = self.call("POST", G + "/save", {"name": "x", "targets": bad})
            self.assertEqual((st, res.get("error_key")), (400, "v61GreenNoDev"))

    def test_an_edit_keeps_the_rest(self) -> None:
        s = self.save(watts_per_device=100, days=["sat"], kwh_rate=0.3)
        t = self.call("POST", G + "/save", {"id": s["id"], "enabled": False})[1]["schedule"]
        self.assertEqual((t["name"], t["targets"], t["days"], t["watts_per_device"], t["enabled"]), ("Synthetic lab", s["targets"], ["sat"], 100.0, False))

    def test_a_number_that_is_none(self) -> None:
        self.raw("POST", G + "/save", b'{"name": "x", "targets": "a", "watts_per_device": NaN, "kwh_rate": Infinity}')
        raw = self.raw("GET", G + "/schedules")[1]
        self.assertFalse(b"NaN" in raw or b"Infinity" in raw)

    def price(self, value: float) -> None:
        with self.sm._settings_lock:
            p = self.d / "settings.json"
            p.write_text(json.dumps({**(json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}), "v41PowerRateEur": value}), encoding="utf-8")

    def test_the_price_follows_the_power_settings(self) -> None:
        self.price(0.5)
        self.assertEqual(self.save()["kwh_rate"], 0.5)
        self.save(name="own price", kwh_rate=0.3)
        self.price(0.1)
        r = self.call("GET", G + "/schedules")[1]
        self.assertEqual([s["kwh_rate"] for s in r["schedules"]], [0.1, 0.3])
        s = r["schedules"][0]
        self.assertAlmostEqual(s["savings"]["monthly_cost_saved"], s["savings"]["monthly_kwh_saved"] * 0.1, places=1)

    def test_a_live_run_does_not_claim_anything(self) -> None:
        s = self.save()
        self.assertEqual(self.call("POST", G + "/run", {"id": s["id"], "action": "wake"})[1]["results"][0]["status"], "simulated")
        st, res = self.call("POST", G + "/run", {"id": s["id"], "action": "shutdown", "dry_run": False})
        self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)


if __name__ == "__main__":
    unittest.main()
