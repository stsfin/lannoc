"""Off-hours power schedules (/api/v61/green-energy): the savings, and switching devices once that is confirmed."""
from __future__ import annotations

import contextlib
import json
import unittest
from unittest import mock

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
        import lannoc_power_schedule as ps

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

        self.agents()
        with self.run_with() as (wol, queued):
            out = ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=_dt.datetime(2026, 12, 21, 21, 4))  # a Monday, four minutes late
            got = {r["target"]: (r["status"], r.get("detail")) for r in out[0]["results"]}
            self.assertEqual(got["busy-pc"], ("skipped_in_use", "in use: alice"))
            self.assertEqual(got["idle-pc"][0], "queued")
            self.assertEqual([q[0] for q in queued], ["agt-idle"])
            self.assertLessEqual(queued[0][2]["wait_sec"], 600)
            self.assertEqual(ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=_dt.datetime(2026, 12, 21, 21, 5)), [])  # once a day
            ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=_dt.datetime(2026, 12, 21, 7, 0))
            self.assertEqual(len(wol), 3)
            self.assertEqual(ps.tick_due_power_schedules(self.d, {"nodes": []}, now_dt=_dt.datetime(2026, 12, 28, 21, 30)), [])  # too late

        # changing one that switches asks again; one that only calculates does not
        self.assertEqual(self.call("POST", G + "/save", {"id": sid, "targets": "other-pc"})[0], 403)
        self.assertEqual(self.call("POST", G + "/save", {"id": sid, "enabled": False})[0], 200)

    def agents(self, **idle: object) -> None:
        import time
        base = {"last_seen": time.time(), "last_seen_ts": time.time(), "capabilities": {"remote_exec": True}}
        users = [{"name": "alice", "signed_in": True}, {"name": "bob", "signed_in": False}]
        (self.d / "rmm_agents.json").write_text(json.dumps({"agents": {
            "agt-busy": {**base, "hostname": "busy-pc", "os": "windows", "mac": "02:00:00:00:00:02", "telemetry": {"user_accounts": users, "logged_in_users": ["alice", "bob"], "cpu_pct": 5}},
            "agt-idle": {**base, "hostname": "idle-pc", "os": "darwin", "mac": "02:00:00:00:00:03", "telemetry": {"user_accounts": users[1:], "logged_in_users": ["bob"], "cpu_pct": 2}, **idle},
        }}), encoding="utf-8")

    @contextlib.contextmanager
    def run_with(self):
        import lannoc_rmm_command_queue as cq
        wol: list[str] = []
        queued: list[tuple] = []
        with mock.patch("lannoc_wake_on_lan.send_wol_magic_packet", side_effect=wol.append), \
             mock.patch.object(cq, "dispatch_signed_command", side_effect=lambda d, aid, script, **kw: (queued.append((aid, script, kw)) or {"ok": True})):
            yield wol, queued

    def test_offline_and_locked_computers_stay_on(self) -> None:
        import lannoc_power_schedule as ps
        import lannoc_warroom
        s = ps.save_green_energy_schedule(self.d, {"targets": ["idle-pc"], "execute_enabled": True})["schedule"]
        run = lambda dry=False: ps.run_green_energy_schedule(self.d, s["id"], "shutdown", dry, topology={"nodes": []})["results"][0]
        with self.run_with() as (_wol, queued):
            self.agents(last_seen=1000, last_seen_ts=1000)
            self.assertEqual((run()["status"], run()["detailKey"]), ("skipped", "repOfflineLbl"))
            self.agents(capabilities={"remote_exec": False})
            self.assertEqual(run()["detailKey"], "v84ErrRemoteExecDisabled")
            self.agents()
            self.assertEqual(run(True)["status"], "simulated")
            lannoc_warroom.acquire_device_lock(self.d, {"nodeId": "idle-pc"}, "alice")
            self.assertEqual((run()["detailKey"], run(True)["detailKey"]), ("wrLocked", "wrLocked"))
            self.assertEqual(queued, [])
            lannoc_warroom.release_device_lock(self.d, "idle-pc", "alice")
            self.assertEqual(run()["status"], "queued")
            self.assertIn("shutdown -h", queued[0][1])  # a Mac is not Windows, though "darwin" contains "win"


if __name__ == "__main__":
    unittest.main()
