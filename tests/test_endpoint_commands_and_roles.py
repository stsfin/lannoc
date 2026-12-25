"""Endpoints (lannoc_rmm_agent.py): how long commands wait, rolling runs, roles, recovery keys, uninstall, installers.
Made-up endpoints only; nothing leaves this computer."""
from __future__ import annotations

import _paths  # noqa: F401
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_rmm_agent as rmm
import lannoc_rmm_rolling_runs as rolling
from test_rmm_admin_routes import RmmAdminRouteTests as _Routes
from test_rmm_fleet_admin import FleetAdminTests as _Fleet

DAY = 86400


class _Base(_Fleet):
    """Inherits only the set-up and helpers: the inherited tests run in their own files."""

    def send(self, aid: str = "syn-a", **more: object) -> str:
        res = rmm.dispatch_signed_command(self.d, aid, "uptime", shell="bash", script_name="Synthetic", **more)
        self.assertTrue(res["ok"], res)
        return res["command"]["cmd_id"]

    def waited(self, seconds: float) -> None:
        """Every command was queued this long ago."""
        iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds))
        self.change(lambda st: [c.update(created_at=iso) for c in st["commands"].values()])

    def check_in(self, aid: str = "syn-a", **more: object) -> dict:
        now = time.time()  # its automatic scans ran just now: only what was queued by hand is sent
        self.change(lambda st: st["agents"][aid].update(last_auto_inventory_ts=now, last_auto_update_scan_ts=now, **more))
        res = rmm.ingest_agent_telemetry(self.d, aid, {"os": "linux", "hostname": aid})
        self.assertTrue(res["ok"], res)
        return res

    def sent(self, aid: str = "syn-a") -> list[str]:
        return [e["payload"]["cmd_id"] for e in self.check_in(aid)["commands"]]


class CommandWaitTests(_Base):
    def test_an_old_command_is_not_run_when_the_endpoint_comes_back(self) -> None:
        cid = self.send()
        self.waited(8 * DAY)
        self.assertEqual(self.sent(), [])
        cmd = self.state()["commands"][cid]
        self.assertEqual((cmd["status"], cmd["never_sent"]), ("timed_out", True))
        row = rmm.list_agent_command_history(self.d, "syn-a")["commands"][0]
        self.assertTrue(row["never_sent"])

    def test_a_command_waits_over_a_long_weekend(self) -> None:
        cid = self.send()
        self.waited(4 * DAY)
        self.assertIn("waits_until", rmm.list_agent_command_history(self.d, "syn-a")["commands"][0])
        self.assertEqual(self.sent(), [cid])

    def test_a_restart_waits_an_hour(self) -> None:
        for minutes, count in ((50, 1), (70, 0)):
            with self.subTest(minutes=minutes):
                self.assertTrue(rmm.queue_agent_reboot(self.d, "syn-a")["ok"])
                self.waited(minutes * 60)
                self.assertEqual(len(self.sent()), count)

    def test_safe_mode_waits_an_hour(self) -> None:
        self.change(lambda st: st["agents"]["syn-a"].update(os="windows"))
        self.assertTrue(rmm.queue_agent_safe_mode(self.d, "syn-a", "enter")["ok"])
        self.waited(2 * 3600)
        self.assertEqual(self.sent(), [])

    def test_isolation_waits_until_the_endpoint_is_back(self) -> None:
        for kind in ("isolate", "restore", "isolate_again", "usb"):
            with self.subTest(kind=kind):
                cid = self.send(effect={"kind": kind})
                self.waited(60 * DAY)
                self.assertEqual(self.sent(), [cid])

    def test_commands_end_without_anybody_looking(self) -> None:
        never, lost = self.send(), self.send("syn-b")
        self.assertEqual(self.sent("syn-b"), [lost])
        self.waited(8 * DAY)
        old = "2026-01-01T00:00:00Z"
        self.change(lambda st: st["commands"][lost].update(dispatched_at=old))
        self.assertEqual(rmm.end_overdue_commands(self.d), 2)
        cmds = self.state()["commands"]
        self.assertEqual([cmds[never]["status"], cmds[lost]["status"]], ["timed_out", "timed_out"])
        self.assertFalse(cmds[lost].get("never_sent"))
        self.assertEqual(rmm.end_overdue_commands(self.d), 0)

    def test_a_schedule_does_not_pile_up(self) -> None:
        sch = self.schedule(target_id="syn-off")
        for _ in range(3):
            rmm.run_rmm_schedule_now(self.d, sch["id"])
        self.assertEqual(len(self.queued("syn-off")), 1)
        other = self.schedule(target_id="syn-off", script="whoami")
        rmm.run_rmm_schedule_now(self.d, other["id"])
        self.assertEqual(len(self.queued("syn-off")), 2)

    def test_the_waiting_run_of_a_schedule_gets_the_new_script(self) -> None:
        sch = self.schedule(target_id="syn-off", script="echo old")
        rmm.run_rmm_schedule_now(self.d, sch["id"])
        self.waited(6 * DAY)
        self.schedule(id=sch["id"], target_id="syn-off", script="echo new")
        rmm.run_rmm_schedule_now(self.d, sch["id"])
        cmd, = self.queued("syn-off")
        self.assertIn("echo new", cmd["script"])
        self.assertLess(rmm._age_sec(cmd["created_at"], time.time()), 60)

    def test_a_patch_schedule_does_not_pile_up(self) -> None:
        for _ in range(2):
            sch = self.schedule(id="sch-patch", target_id="syn-off", run_type="patch", patch_policy={})
            rmm.run_rmm_schedule_now(self.d, sch["id"])
        self.assertEqual(len(self.queued("syn-off")), 1)

    def test_a_password_rotation_that_was_never_sent_is_dropped(self) -> None:
        import lannoc_cve_laps as laps
        cid = self.send()
        self.waited(8 * DAY)
        rmm.end_overdue_commands(self.d)
        st = {"escrow": {"syn-a": {"pending": {"cmd_id": cid, "queued_epoch": time.time()}}}}
        self.assertTrue(laps._laps_settle(self.d, st))
        self.assertGreater(st["escrow"]["syn-a"].pop("retry_epoch"), time.time())
        self.assertEqual(st["escrow"]["syn-a"], {"last_error": "rotation_not_confirmed"})


class RollingRunTests(_Base):
    def test_a_second_check_while_the_next_endpoint_is_started(self) -> None:
        run = rmm.start_rolling_run(self.d, "script", ["syn-a", "syn-b"], script="uptime")["run"]
        self.change(lambda st: st["rolling_runs"][0].update(started_ts=time.time() - 9999))
        real, seen = rolling._dispatch_rolling_step, []

        def slow(*args: object) -> dict:
            if not seen:
                seen.append(1)
                rmm.tick_rolling_runs(self.d)  # another check-in arrives right now
            return real(*args)

        with mock.patch.object(rolling, "_dispatch_rolling_step", slow):
            self.finish("syn-a")
        now = self.state()["rolling_runs"][0]
        self.assertEqual((now["id"], now["state"], now["steps"][1]["status"]), (run["id"], "running", "running"), now)

    def test_stopping_while_the_next_endpoint_is_started_takes_the_command_back(self) -> None:
        run = rmm.start_rolling_run(self.d, "script", ["syn-a", "syn-b"], script="uptime")["run"]
        real = rolling._dispatch_rolling_step

        def slow(*args: object) -> dict:
            rmm.abort_rolling_run(self.d, run["id"])
            return real(*args)

        with mock.patch.object(rolling, "_dispatch_rolling_step", slow):
            self.finish("syn-a")
        self.assertEqual(self.queued("syn-b"), [])
        self.assertEqual(self.state()["rolling_runs"][0]["state"], "aborted")


class RoleTests(_Base):
    def test_a_person_with_two_roles_gets_the_stronger_one(self) -> None:
        for order in (("ugrp_viewer", "ugrp_admins"), ("ugrp_admins", "ugrp_viewer")):
            for gid in order:  # saving used to move a role to the end of the list
                g = next(g for g in rmm.list_user_groups(self.d)["groups"] if g["id"] == gid)
                self.assertTrue(rmm.save_user_group(self.d, g)["ok"])
            self.assertEqual(rmm.resolve_rmm_group_for_user(self.d, ["Viewers", "Administrators"])[0], "ugrp_admins")
            self.assertEqual(rmm.resolve_rmm_group_for_user(self.d, ["Viewers", "Operators"])[0], "ugrp_support")
        self.assertEqual(rmm.resolve_rmm_group_for_user(self.d, ["Viewers", "Administrators"], "ugrp_viewer")[0], "ugrp_viewer")

    def test_saving_a_role_keeps_its_place(self) -> None:
        before = [g["id"] for g in rmm.list_user_groups(self.d)["groups"]]
        rmm.save_user_group(self.d, rmm.list_user_groups(self.d)["groups"][0])
        self.assertEqual([g["id"] for g in rmm.list_user_groups(self.d)["groups"]], before)

    def test_an_empty_role_may_do_nothing(self) -> None:
        for gid in ("", "  ", None):
            ok, err = rmm.check_rmm_permission(self.d, gid, "rmm_view")
            self.assertEqual((ok, rmm.rmm_permission_error(err).get("error_key")), (False, "rmmErrNoRole"))
            self.assertEqual(rmm.rmm_group_customer_scope(self.d, gid), [])


class RecoveryKeyTests(_Base):
    def windows(self, **more: object) -> str:
        self.change(lambda st: st["agents"]["syn-a"].update(os="windows", last_auto_inventory_ts=0, last_auto_update_scan_ts=time.time(), **more))
        res = rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "windows", "hostname": "syn-a"})
        script, = [e["payload"]["script"] for e in res["commands"]]
        return script

    def test_the_automatic_scan_does_not_collect_the_key(self) -> None:
        self.assertNotIn("RecoveryPassword", self.windows())

    def test_a_key_somebody_asked_for_is_kept_up_to_date(self) -> None:
        self.assertIn("RecoveryPassword", self.windows(escrow_recovery_key="SYNTHETIC"))

    def test_a_changed_script_cannot_collect_the_key_by_mistake(self) -> None:
        changed = rmm._WIN_INVENTORY_PS.replace("Select-Object -First 1\n  if ($kp)", "Select-Object -First 1;\n  if ($kp)")
        self.assertNotEqual(changed, rmm._WIN_INVENTORY_PS)
        with mock.patch("lannoc_rmm_inventory._WIN_INVENTORY_PS", changed), self.assertRaises(RuntimeError):
            rmm.builtin_report_script("windows", "inventory")


class UninstallTests(_Base):
    def test_a_second_uninstall_keeps_the_endpoint_until_it_got_the_order(self) -> None:
        for _ in range(2):
            res = rmm.revoke_rmm_agent(self.d, "syn-off", delete=True, uninstall=True)
            self.assertEqual((res["deleted"], res["pending_uninstall"]), (False, True))
        self.assertEqual(len(self.queued("syn-off")), 1)
        self.waited(90 * DAY)
        res = self.check_in("syn-off")
        self.assertTrue(res["uninstall"] and res["commands"])
        self.assertTrue(rmm.revoke_rmm_agent(self.d, "syn-off", delete=True, uninstall=True, force_delete=True)["deleted"])


class InstallerTests(_Base):
    def test_every_installer_checks_the_program_before_it_runs(self) -> None:
        for make, first_use in ((rmm.generate_linux_installer_sh, '"$NEW" enroll'), (rmm.generate_macos_installer_sh, "sudo install -m 0755"),
                                (rmm.generate_windows_installer_ps1, "& $NewExe enroll")):
            with self.subTest(make=make.__name__):
                txt = make("https://z9.example", "syn")
                self.assertIn("lannoc-agent-SHA256SUMS.txt", txt)
                self.assertLess(txt.index("SHA-256 mismatch"), txt.index(first_use))

    @unittest.skipUnless(all(shutil.which(x) for x in ("sh", "awk", "sha256sum")), "needs a Unix shell")
    def test_the_check_on_linux_and_mac(self) -> None:
        """The lines themselves, with a made-up curl that prints the list of the release."""
        with tempfile.TemporaryDirectory() as tmp:
            prog = Path(tmp) / "agent"
            prog.write_bytes(b"synthetic agent")
            good, other = hashlib.sha256(b"synthetic agent").hexdigest(), "0" * 64
            for sums, ok in ((f"{other}  z9-other\n{good}  z9-syn\n", True), (f"{good} *z9-syn\n", True), (f"{other}  z9-syn\n", False),
                             (f"{good}  z9-syn-2\n", False), ("", False), (None, False)):
                with self.subTest(sums=sums):
                    curl = "curl() { return 22; }" if sums is None else f"curl() {{ printf '%s' '{sums}'; }}"
                    script = f"set -eu\n{curl}\nBIN=z9-syn\n" + rmm._check_download_sh(prog.as_posix(), "sha256sum") + "\necho INSTALLED\n"
                    res = subprocess.run(["sh", "-c", script], capture_output=True, text=True, timeout=30)
                    self.assertEqual((res.returncode == 0, "INSTALLED" in res.stdout), (ok, ok), res)

    def test_check_github_does_not_show_the_uninstall_pin(self) -> None:
        import io
        self.change(lambda st: st.update(auto_update={"win_uninstall_pin_hash": "ab" * 32}))
        answers = [json.dumps({"tag_name": "v9.9.9", "assets": []}).encode()]
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: io.BytesIO(answers[0])):
            res = rmm.fetch_github_agent_release(self.d)
        self.assertNotIn("ab" * 32, json.dumps(res))
        self.assertTrue(res["policy"]["win_uninstall_pin_set"])
        self.assertEqual(self.state()["auto_update"]["win_uninstall_pin_hash"], "ab" * 32)


class SpareCopyTests(_Base):
    def test_a_copy_once_a_day_and_never_of_an_empty_file(self) -> None:
        spare = self.d / "rmm_agents.spare.json"
        self.assertTrue(rmm.keep_spare_copy(self.d))
        self.assertEqual(json.loads(spare.read_text(encoding="utf-8")), self.state())
        self.assertFalse(rmm.keep_spare_copy(self.d))
        os.utime(spare, (1, 1))
        kept = spare.read_bytes()
        self.change(lambda st: st.update(agents={}))
        self.assertFalse(rmm.keep_spare_copy(self.d))
        self.assertEqual(spare.read_bytes(), kept)


class IntakeTests(_Base):
    def rule(self, pattern: str) -> dict:
        return rmm.save_log_alert_rule(self.d, {"name": "Synthetic", "source_type": "syslog", "pattern": pattern})

    def test_a_search_text_that_could_take_for_ever_is_refused(self) -> None:
        for bad in ("(a+)+$", "(a*)*b", "(?:x+y?)+z", "(a|a)*b", ".*.*.*x", r"(\w+\s?)+:"):
            self.assertEqual(self.rule(bad).get("error_key"), "epErrRegexSlow", bad)
        for good in ("error", "fail(ed|ure)", r"disk\s+\d+.*full", "(foo|bar)baz", r".*error.*disk.*", r"\d{1,3}(\.\d{1,3}){3}", r"^\s*.*timeout"):
            self.assertTrue(self.rule(good).get("ok"), good)

    def test_a_slow_rule_saved_earlier_does_not_hold_up_the_server(self) -> None:
        self.rule("harmless")
        self.change(lambda st: st["log_alert_rules"][0].update(pattern="(a+)+$"))
        t0 = time.time()
        rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", "event_logs": [{"log": "syslog", "message": "a" * 26 + "!"}]})
        self.assertLess(time.time() - t0, 2)
        self.assertTrue(rmm.list_log_alert_rules(self.d)["rules"][0]["too_slow"])

    def test_huge_telemetry_is_cut(self) -> None:
        big = "x" * 200_000
        body = {"os": "linux", "services": [{"name": big, "more": [big] * 500}] * 64, "containers": [{big: big}] * 32,
                "arp_neighbors": [{"ip": "192.0.2.9", "mac": big}] * 128}
        rmm.ingest_agent_telemetry(self.d, "syn-a", body)
        self.assertLess(len(repr(self.state()["agents"]["syn-a"])), 2_000_000)
        small = {"services": [{"name": "sshd", "state": "running", "pid": 7, "ok": True, "x": None}], "containers": [{"names": ["web"], "ports": {"80": 8080}}]}
        rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", **small})
        tel = self.state()["agents"]["syn-a"]["telemetry"]
        self.assertEqual({k: tel[k] for k in small}, small)


for _cls in (CommandWaitTests, RollingRunTests, RoleTests, RecoveryKeyTests, UninstallTests, InstallerTests, SpareCopyTests, IntakeTests):
    for _name in {n for c in (_Fleet, _Routes) for n in vars(c) if n.startswith("test_")}:
        setattr(_cls, _name, None)
del _cls, _name, _Fleet, _Routes, _Base
