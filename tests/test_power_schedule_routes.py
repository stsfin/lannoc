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
        # Live run without Step-Up confirmation is refused (403); with Step-Up but execute_enabled=False is refused (400)
        st_no_stp, _ = self.call("POST", G + "/run", {"id": s["id"], "action": "shutdown", "dry_run": False})
        self.assertEqual(st_no_stp, 403)
        _, stp = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        tok = stp["step_up_token"]
        st, res = self.call("POST", G + "/run", {"id": s["id"], "action": "shutdown", "dry_run": False, "step_up_token": tok})
        self.assertEqual((st, res.get("error_key")), (400, "v61GreenNotRun"), res)

    def test_execute_enabled_wakes_shuts_down_and_skips_in_use(self) -> None:
        import datetime as _dt
        from unittest import mock
        import lannoc_power_schedule as ps
        import lannoc_rmm_command_queue as rmm_cq

        # Enabling execute_enabled requires Step-Up confirmation
        st_no, _ = self.call("POST", G + "/save", {"name": "Auto Lab", "targets": "02:00:00:00:00:01, busy-pc, idle-pc", "execute_enabled": True})
        self.assertEqual(st_no, 403)

        _, stp = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        tok = stp["step_up_token"]
        st_ok, saved = self.call("POST", G + "/save", {
            "name": "Auto Lab",
            "targets": "02:00:00:00:00:01, busy-pc, idle-pc",
            "shutdown_time": "21:00",
            "wake_time": "07:00",
            "days": ["mon"],
            "execute_enabled": True,
            "skip_in_use": True,
            "step_up_token": tok,
        })
        self.assertEqual(st_ok, 200, saved)
        sid = saved["schedule"]["id"]

        # Seed two synthetic RMM agents: busy-pc (user logged in) and idle-pc (idle)
        (self.d / "rmm_agents.json").write_text(json.dumps({
            "agents": {
                "agt-busy": {"hostname": "busy-pc", "os": "windows", "mac": "02:00:00:00:00:02", "last_telemetry": {"logged_in_user": "alice", "cpu_pct": 5}},
                "agt-idle": {"hostname": "idle-pc", "os": "linux", "mac": "02:00:00:00:00:03", "last_telemetry": {"logged_in_user": "", "cpu_pct": 2}},
            }
        }), encoding="utf-8")

        wol_sent: list[str] = []
        queued: list[tuple[str, str]] = []
        with mock.patch("lannoc_wake_on_lan.send_wol_magic_packet", side_effect=lambda m: wol_sent.append(m)), \
             mock.patch.object(rmm_cq, "dispatch_signed_command", side_effect=lambda d, aid, script, **kw: (queued.append((aid, script)) or {"ok": True, "command_id": "cmd-1"})):
            # Scheduled tick at Monday 21:00 -> shuts down idle-pc, skips busy-pc as in-use!
            mon_off = _dt.datetime(2026, 12, 21, 21, 0)  # Monday
            out_off = ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=mon_off)
            self.assertEqual(len(out_off), 1)
            by_t = {r["target"]: r for r in out_off[0]["results"]}
            self.assertEqual(by_t["busy-pc"]["status"], "skipped_in_use")
            self.assertEqual(by_t["idle-pc"]["status"], "queued")
            self.assertEqual(queued[0][0], "agt-idle")

            # Scheduled tick at Monday 07:00 -> sends WoL magic packets to all 3 MACs
            mon_on = _dt.datetime(2026, 12, 21, 7, 0)
            out_on = ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=mon_on)
            self.assertEqual(len(out_on), 1)
            self.assertEqual(len(wol_sent), 3)


if __name__ == "__main__":
    unittest.main()
