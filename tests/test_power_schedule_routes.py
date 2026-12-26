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

    def test_live_run_requires_stepup_and_executes_with_exceptions(self) -> None:
        import datetime as _dt
        import lannoc_power_schedule as ps
        import lannoc_rmm_agent as rmm
        from unittest import mock

        s = self.save(shutdown_time="21:00", wake_time="07:00", days=["mon"], exempt_targets=["syn-pc"])
        # Preview (dry_run) simulates without touching anything
        self.assertEqual(self.call("POST", G + "/run", {"id": s["id"], "action": "wake"})[1]["results"][0]["status"], "simulated")

        # Live run without Step-Up confirmation is refused (403)
        st, res = self.call("POST", G + "/run", {"id": s["id"], "action": "shutdown", "dry_run": False})
        self.assertEqual((st, res.get("step_up_required")), (403, True), res)

        # Arming auto_switch without Step-Up is also refused (403)
        st_arm, res_arm = self.call("POST", G + "/save", {"id": s["id"], "auto_switch": True})
        self.assertEqual((st_arm, res_arm.get("step_up_required")), (403, True), res_arm)

        # With Step-Up confirmation, arming auto_switch succeeds
        step = {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}
        st_arm2, res_arm2 = self.call("POST", G + "/save", {"id": s["id"], "auto_switch": True}, headers=step)
        self.assertEqual(st_arm2, 200, res_arm2)
        self.assertTrue(res_arm2["schedule"]["auto_switch"])

        # Live wake with Step-Up sends WoL packet for MAC target
        sent_macs: list[str] = []
        with mock.patch.object(ps, "_default_wake", side_effect=lambda m: (sent_macs.append(m) or True, "sent")):
            st_w, res_w = self.call("POST", G + "/run", {"id": s["id"], "action": "wake", "dry_run": False}, headers=step)
        self.assertEqual(st_w, 200, res_w)
        self.assertEqual(sent_macs, ["02:00:00:00:00:01"])
        by_t = {r["target"]: r["status"] for r in res_w["results"]}
        self.assertEqual(by_t["02:00:00:00:00:01"], "ok")
        self.assertEqual(by_t["syn-pc"], "skipped_no_mac")

        # Scheduler fires once at exact shutdown_time on matching day and skips exempt target
        ps._LAST_FIRED.clear()
        shut_calls: list[str] = []
        mon_21 = _dt.datetime(2026, 12, 28, 21, 0)  # Monday 21:00
        fired = ps.check_power_schedules(self.d, {"nodes": []}, now_dt=mon_21, shutdown_fn=lambda d, t, n: (shut_calls.append(t) or True, "queued"))
        self.assertEqual(len(fired), 1)
        self.assertEqual(shut_calls, ["02:00:00:00:00:01"])
        self.assertEqual(fired[0]["results"][1]["status"], "skipped_exempt")
        # Same minute does not double-fire
        self.assertEqual(ps.check_power_schedules(self.d, {"nodes": []}, now_dt=mon_21, shutdown_fn=lambda d, t, n: (True, "ok")), [])


if __name__ == "__main__":
    unittest.main()
