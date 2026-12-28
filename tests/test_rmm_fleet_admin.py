"""RMM settings and fleet admin (/api/v56/rmm-agent/*): what groups, schedules, rolling runs, updates, log alert rules and
links to the map do, with made-up endpoints. Nothing leaves this computer."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import time
from pathlib import Path
from unittest import mock

import z9_rmm_agent as rmm
import z9_rmm_patch_policy as patch_policy
from test_rmm_admin_routes import RmmAdminRouteTests as _Routes


class FleetAdminTests(_Routes):
    """Inherits only the router set-up and call(): the inherited tests run in their own file."""

    def setUp(self) -> None:
        super().setUp()
        now = time.time()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {
                "syn-a": self.agent("syn-a", "SYN-A", now, telemetry={"cpu_pct": 12.0, "mem_pct": 40.0, "reboot_pending": True, "uptime_sec": 90000,
                                                                      "available_updates": [{"id": "vim"}, {"id": "curl"}]},
                                    warranty={"warranty_end": "2030-01-01", "status": "active"}, ip="192.0.2.10"),
                "syn-b": self.agent("syn-b", "SYN-B", now, telemetry={"uptime_sec": 90000}, mac="02:00:00:00:00:0B"),
                "syn-off": self.agent("syn-off", "SYN-OFF", now - 9999, mac="02:00:00:00:00:0F"),
            }
            rmm._save_state(self.d, st)

    def agent(self, aid: str, name: str, seen: float, **more: object) -> dict:
        return {"agent_id": aid, "hostname": name, "os": "linux", "last_seen_ts": seen, "signing_key": "00" * 32,
                "capabilities": {"remote_exec": True}, "registered_at": "2026-01-01T00:00:00Z", **more}

    def state(self) -> dict:
        with rmm._STATE_LOCK:
            return rmm._load_state(self.d)

    def change(self, fn: object) -> None:
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            fn(st)
            rmm._save_state(self.d, st)

    def queued(self, aid: str) -> list[dict]:
        return [c for c in self.state()["commands"].values() if c["agent_id"] == aid and c["status"] == "queued"]

    def finish(self, aid: str, code: int = 0) -> None:
        for c in self.queued(aid):
            rmm.submit_command_result(self.d, aid, {"cmd_id": c["cmd_id"], "exit_code": code})

    def refused(self, path: str, body: dict, key: str) -> None:
        st, res = self.call("POST", path, body)
        self.assertEqual((st, res.get("error_key")), (400, key), (path, res))

    # --- schedules -------------------------------------------------------------------------------------------

    def schedule(self, **more: object) -> dict:
        st, res = self.call("POST", "schedules/save", {"name": "Synthetic", "target_type": "agent", "target_id": "syn-a", "run_type": "script",
                                                       "script": "uptime", "shell": "bash", "interval_min": 60, **more})
        self.assertEqual(st, 200, res)
        return res["schedule"]

    def test_a_schedule_with_nothing_to_run_is_refused(self) -> None:
        base = {"name": "Synthetic", "target_type": "agent", "target_id": "syn-a"}
        self.refused("schedules/save", {**base, "run_type": "script", "script": " "}, "commonErrScriptReq")
        self.refused("schedules/save", {**base, "run_type": "flow"}, "rmmSchedErrFlow")
        self.refused("schedules/save", {**base, "name": "", "script": "x"}, "commonErrName")
        self.refused("schedules/save", {**base, "target_id": "", "script": "x"}, "epErrNoTargets")

    def test_run_now_tells_when_the_target_is_gone(self) -> None:
        sid = self.schedule(target_type="group", target_id="grp_gone")["id"]
        st, res = self.call("POST", "schedules/run-now", {"id": sid})
        self.assertEqual((st, res["ok"], res["error_key"]), (400, False, "rmmGrpSchedGone"), res)
        row = self.call("GET", "schedules")[1]["schedules"][0]
        self.assertEqual(row["last_run_key"], "rmmGrpSchedGone")

    def test_run_now_says_what_was_sent(self) -> None:
        sid = self.schedule()["id"]
        st, res = self.call("POST", "schedules/run-now", {"id": sid})
        self.assertEqual((st, res["summary_key"], res["summary_params"]), (200, "commonSchedSent", {"n": 1, "s": 0}), res)
        self.assertEqual(len(self.queued("syn-a")), 1)

    def test_deleting_a_group_pauses_its_schedules(self) -> None:
        gid = self.call("POST", "groups/save", {"name": "Synthetic", "agent_ids": ["syn-a"]})[1]["group"]["id"]
        self.schedule(target_type="group", target_id=gid)
        self.call("POST", "groups/delete", {"id": gid})
        self.assertFalse(self.call("GET", "schedules")[1]["schedules"][0]["enabled"])

    def test_a_resumed_schedule_does_not_run_at_once(self) -> None:
        s = self.schedule()
        self.change(lambda st: st["schedules"][0].update(enabled=False, next_run_ts=time.time() - 5000))
        s = self.schedule(id=s["id"], enabled=True)
        self.assertGreater(s["next_run_ts"], time.time())

    # --- saved scripts ---------------------------------------------------------------------------------------

    def test_a_long_script_is_refused_instead_of_cut(self) -> None:
        long = "echo hello\n" * 3000
        for path, body in (("scripts/save", {"name": "s"}), ("onboarding/save", {"name": "s", "run_type": "script"}),
                           ("schedules/save", {"name": "s", "target_type": "agent", "target_id": "syn-a", "run_type": "script"})):
            self.refused(path, {**body, "script": long}, "scriptLibErrTooLong")
        fits = ("echo hello\n" * 1700).strip()  # over the old limit of 16,000
        res = self.call("POST", "scripts/save", {"name": "s", "script": fits})[1]
        self.assertEqual(res["script"]["script"], fits)

    # --- onboarding ------------------------------------------------------------------------------------------

    def test_an_odd_package_id_is_named_not_dropped(self) -> None:
        self.refused("onboarding/save", {"name": "s", "run_type": "apps", "packages": "7zip.7zip, two words"}, "rmmOnboardErrPackage")
        self.refused("onboarding/save", {"name": "s", "run_type": "apps"}, "rmmOnboardErrNoApps")

    def test_a_failed_app_install_fails_the_command(self) -> None:
        for mgr in ("winget", "choco"):
            script = rmm._build_onboarding_apps_script(self.d, "windows", {"pkg_manager": mgr, "packages": ["Syn.App"]})[1]
            self.assertIn("$LASTEXITCODE", script)
            self.assertTrue(script.rstrip().endswith("exit $rc"), script[-80:])

    # --- rolling runs ----------------------------------------------------------------------------------------

    def rolling(self, action: str = "reboot", **more: object) -> dict:
        res = rmm.start_rolling_run(self.d, action, ["syn-a", "syn-b"], **more)
        self.assertTrue(res["ok"], res)
        return res["run"]

    def run_now(self) -> dict:
        return self.call("GET", "rolling-runs")[1]["runs"][0]

    def seen(self, aid: str, at: float, uptime: float) -> None:
        self.change(lambda st: (st["agents"][aid].update(last_seen_ts=at), st["agents"][aid].setdefault("telemetry", {}).update(uptime_sec=uptime)))

    def age(self, **changes: float) -> None:
        """Moves the current step's times back."""
        def fn(st: dict) -> None:
            run = st["rolling_runs"][0]
            step = run["steps"][run["current_idx"]]
            step["dispatched_ts"] -= changes.get("sent", 0)
            cmd = st["commands"][step["command_id"]]
            if cmd.get("finished_ts"):
                cmd["finished_ts"] -= changes.get("done", 0)
        self.change(fn)

    def test_the_next_one_waits_for_a_real_restart(self) -> None:
        self.rolling()
        self.finish("syn-a")  # "shutdown -r +1" answers at once; the machine goes down a minute later
        self.age(sent=20, done=20)
        self.seen("syn-a", time.time(), 90020)  # still the old start
        self.assertEqual(self.run_now()["steps"][0]["status"], "waiting_online")
        self.assertEqual(self.queued("syn-b"), [])
        self.age(sent=100, done=100)
        self.seen("syn-a", time.time(), 30)  # started again
        self.assertEqual([s["status"] for s in self.run_now()["steps"]], ["done", "running"])

    def test_an_endpoint_that_never_restarts_stops_the_run(self) -> None:
        self.rolling()
        self.finish("syn-a")
        self.age(sent=900, done=900)
        run = self.run_now()
        self.assertEqual((run["state"], run["steps"][0]["note_key"], run["steps"][1]["status"]), ("aborted", "rollingRollNoReturn", "aborted"))

    def test_patching_that_needed_no_restart_goes_on(self) -> None:
        self.rolling("patch", patch_policy={"linux_auto_reboot": True})
        self.finish("syn-a")
        self.age(sent=200, done=200)
        self.change(lambda st: st["agents"]["syn-a"]["telemetry"].update(reboot_pending=False))
        self.seen("syn-a", time.time(), 90200)
        self.assertEqual(self.run_now()["steps"][0]["status"], "done")

    def test_a_long_update_is_not_cut_off_while_it_runs(self) -> None:
        self.rolling("updates")
        self.change(lambda st: [c.update(status="dispatched", dispatched_at=rmm._now_iso()) for c in st["commands"].values()])
        self.age(sent=900)
        self.assertEqual(self.run_now()["state"], "running")

    def test_an_answer_that_came_in_time_counts(self) -> None:
        self.rolling("script", script="uptime")
        with mock.patch("z9_rmm_rolling_runs.tick_rolling_runs"):  # the server was busy or off when it came
            self.finish("syn-a")
        self.age(sent=900)
        self.assertEqual([s["status"] for s in self.run_now()["steps"]], ["done", "running"])

    def test_a_run_that_gives_up_takes_its_command_back(self) -> None:
        for stop in (lambda rid: self.age(sent=900), lambda rid: self.call("POST", "rolling-runs/abort", {"run_id": rid})):
            stop(self.rolling()["id"])
            self.assertEqual(self.run_now()["state"], "aborted")
            self.assertEqual(self.queued("syn-a"), [])

    # --- updates ---------------------------------------------------------------------------------------------

    def test_nothing_is_installed_when_everything_is_blocked(self) -> None:
        for u in ("vim", "curl"):
            self.call("POST", "updates/block", {"agent_id": "syn-a", "update_id": u})
        self.refused("updates/install", {"agent_id": "syn-a", "install_all_unblocked": True}, "epPatchErrAllBlocked")
        self.refused("updates/install", {"agent_id": "syn-a", "update_ids": ["vim"]}, "epPatchErrAllBlocked")
        self.assertEqual(self.queued("syn-a"), [])

    def test_blocked_updates_without_a_list_are_not_installed(self) -> None:
        self.change(lambda st: st["agents"]["syn-b"].update(blocked_updates=["snap:syn", "flatpak:org.syn.App", "nginx"]))
        self.assertEqual(self.call("POST", "updates/install", {"agent_id": "syn-b", "install_all_unblocked": True})[0], 200)
        script = self.queued("syn-b")[0]["script"]
        for loose in ("\nif command -v snap >/dev/null 2>&1; then snap refresh ||", "flatpak update -y || true", "  zypper --non-interactive update\n", "apk update && apk upgrade\n"):
            self.assertNotIn(loose, script)

    def test_scheduled_patching_leaves_blocked_updates_alone(self) -> None:
        sh = rmm._build_scheduled_patch_script("linux", {"linux_exclude_packages": "nginx"}, ["snap:syn", "flatpak:org.syn.App"])[1]
        for loose in ("then snap refresh ||", "flatpak update -y || true", "  zypper --non-interactive update\n", "  apk update && apk upgrade\n", "  pacman -Syu --noconfirm\n"):
            self.assertNotIn(loose, sh)
        plain = rmm._build_scheduled_patch_script("linux", {}, [])[1]
        for whole in ("snap refresh", "flatpak update -y", "zypper --non-interactive update", "apk upgrade", "pacman -Syu"):
            self.assertIn(whole, plain)

    def test_a_blocked_update_stays_out_of_the_count(self) -> None:
        self.call("POST", "updates/block", {"agent_id": "syn-a", "update_id": "vim"})
        rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", "available_updates": [{"id": "vim", "severity": "security"}, {"id": "curl"}], "updates_scanned": True, "pending_updates": 2})
        tel = self.state()["agents"]["syn-a"]["telemetry"]
        self.assertEqual((tel["pending_updates"], tel["security_updates"]), (1, 0))

    def test_last_scanned_is_the_last_scan(self) -> None:
        self.change(lambda st: st["agents"]["syn-a"]["telemetry"].update(updates_scanned_at="2026-01-01T00:00:00Z"))
        rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux"})
        self.assertEqual(self.state()["agents"]["syn-a"]["telemetry"]["updates_scanned_at"], "2026-01-01T00:00:00Z")
        rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", "available_updates": [{"id": "nano"}], "updates_scanned": True})
        self.assertGreater(self.state()["agents"]["syn-a"]["telemetry"]["updates_scanned_at"], "2026-01-01T00:00:00Z")

    def test_the_date_of_a_search_that_is_sent_again(self) -> None:
        def sent(**more):
            rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", **more})
            tel = self.state()["agents"]["syn-a"]["telemetry"]
            age = time.time() - datetime.datetime.fromisoformat(tel["updates_scanned_at"]).timestamp()
            return round(age / 60), [u["id"] for u in tel["available_updates"]]
        old = {"available_updates": [{"id": "nano"}], "updates_scanned": True}
        self.assertEqual(sent(**old, updates_scan_age_sec=7200), (120, ["nano"]))
        self.assertEqual(sent(**old, updates_scan_age_sec=7210), (120, ["nano"]), "the same search again")
        rmm.handle_script_callback(self.d, "syn-a", {"action": "report_updates", "updates": [{"id": "vim"}]})
        self.assertEqual(sent(**old, updates_scan_age_sec=7260), (0, ["vim"]), "an older search does not replace a newer one")
        self.assertEqual(sent(available_updates=[], updates_scanned=True, updates_scan_age_sec=0)[0], 0)
        self.change(lambda st: st["agents"]["syn-a"]["telemetry"].update(updates_scanned_at="2026-01-01T00:00:00Z"))
        self.assertEqual(sent(available_updates=[{"id": "curl"}]), (0, ["curl"]), "an agent that searches at every check-in and does not say so")

    def test_the_github_check_keeps_the_saved_repository(self) -> None:
        self.call("POST", "update-policy", {"repo": "syn/fork"})
        with mock.patch.object(rmm, "fetch_github_agent_release", return_value={"ok": True}) as gh:
            self.call("POST", "update-check-github", {})
        self.assertEqual(gh.call_args.kwargs["repo"], "syn/fork")
        self.refused("update-policy", {"repo": "https://github.com/syn/fork"}, "agentUpdErrRepo")

    # --- waking and online -----------------------------------------------------------------------------------

    def test_only_offline_endpoints_are_woken_through_an_online_one(self) -> None:
        gid = self.call("POST", "groups/save", {"name": "s", "agent_ids": ["syn-b", "syn-off"]})[1]["group"]["id"]
        with mock.patch("socket.socket"), mock.patch.object(patch_policy, "relay_wol_via_agent", return_value={"ok": True}) as relay:
            res = rmm.dispatch_patch_policy_to_target(self.d, "group", gid, {"wake_before_patch": True})
        self.assertEqual(res["woke"], ["syn-off"])
        self.assertIn(relay.call_args.args[1], ("syn-a", "syn-b"))

    # --- log alert rules -------------------------------------------------------------------------------------

    def rule(self, **more: object) -> dict:
        st, res = self.call("POST", "log-alerts/save", {"name": "Synthetic", "source_type": "syslog", "pattern": "I/O error", **more})
        self.assertEqual(st, 200, res)
        return res["rule"]

    def test_the_same_event_raises_one_alert(self) -> None:
        rid = self.rule()["id"]
        old = {"time": "2026-01-01T00:00:00Z", "log": "syslog", "event_id": "", "message": "I/O error on sda"}

        def beat(*events: dict) -> list[dict]:
            self.change(lambda st: st["agents"]["syn-a"].setdefault("log_rule_last_fired", {}).update({rid: 0}))  # the pause is over
            rmm.ingest_agent_telemetry(self.d, "syn-a", {"os": "linux", "event_logs": list(events)})
            return self.state()["agents"]["syn-a"].get("alerts") or []
        first = beat(old)
        self.assertEqual(len(first), 1)
        self.call("POST", "alerts/clear", {"agent_id": "syn-a", "alert_id": first[0]["id"]})
        self.assertEqual(beat(old), [], "the same old event")
        self.assertEqual(len(beat({**old, "time": "2026-01-01T01:00:00Z"}, old)), 1, "a new event")

    def test_a_file_rule_needs_a_text_and_a_path(self) -> None:
        self.refused("log-alerts/save", {"name": "s", "source_type": "custom_file", "log_path": "/var/log/syn.log", "event_id": "41"}, "logAlertErrPattern")
        self.refused("log-alerts/save", {"name": "s", "source_type": "custom_file", "pattern": "x"}, "logAlertErrPath")
        self.refused("log-alerts/save", {"name": "s", "source_type": "syslog"}, "logAlertErrPattern")
        self.refused("log-alerts/save", {"name": "s", "source_type": "syslog", "pattern": "("}, "logAlertErrRegex")

    def test_a_log_scan_goes_to_online_endpoints(self) -> None:
        rid = self.rule(source_type="custom_file", log_path="/var/log/syn.log")["id"]
        st, res = self.call("POST", "log-alerts/scan", {"rule_id": rid})
        self.assertEqual((st, res["sent"]), (200, 2), res)
        self.assertEqual(self.queued("syn-off"), [])
        self.change(lambda s: [a.update(last_seen_ts=0) for a in s["agents"].values()])
        self.refused("log-alerts/scan", {"rule_id": rid}, "logAlertErrNoLogTargets")

    def test_a_scheduled_log_scan_reads_only_new_lines(self) -> None:
        self.rule(source_type="custom_file", log_path="/var/log/syn.log", pattern="-syn")
        self.assertEqual(rmm.evaluate_due_log_file_scans(self.d), 1)
        script = self.queued("syn-a")[0]["script"]
        self.assertIn("logscan-", script)
        self.assertIn("grep -i $G -e", script)

    # --- the map ---------------------------------------------------------------------------------------------

    def test_the_map_card_shows_real_numbers(self) -> None:
        (self.d / "topology.json").write_text('{"nodes": [{"id": "n1", "label": "Syn", "ips": ["192.0.2.10"]}]}', encoding="utf-8")
        self.assertEqual(self.call("GET", "topology-links")[1]["suggestions"][0]["node_id"], "n1")
        self.assertEqual(self.call("POST", "topology-links/confirm", {"links": [{"agent_id": "syn-a", "node_id": "n1"}]})[0], 200)
        s = self.call("GET", "topology-links")[1]["linked"]["n1"]
        self.assertEqual((s["cpu_pct"], s["mem_pct"], s["updates_count"], s["reboot_required"], s["warranty_end_date"]), (12.0, 40.0, 2, True, "2030-01-01"))

    def test_a_link_to_a_deleted_device_can_be_made_again(self) -> None:
        self.change(lambda st: st["agents"]["syn-a"].update(linked_topology_node_id="gone"))
        (self.d / "topology.json").write_text('{"nodes": [{"id": "n1", "label": "Syn", "ips": ["192.0.2.10"]}]}', encoding="utf-8")
        res = self.call("GET", "topology-links")[1]
        self.assertEqual((res["linked"], [s["node_id"] for s in res["suggestions"]]), ({}, ["n1"]))

    # --- history, rights, records ----------------------------------------------------------------------------

    def test_clearing_the_history_keeps_what_waits(self) -> None:
        rmm.dispatch_signed_command(self.d, "syn-a", "uptime")
        self.finish("syn-a")
        rmm.dispatch_signed_command(self.d, "syn-a", "date")
        self.assertEqual(self.call("POST", "commands/clear", {"agent_id": "syn-a"})[1]["removed"], 1)
        self.assertEqual(len(self.queued("syn-a")), 1)

    def test_turning_remote_control_off_cancels_what_waits(self) -> None:
        rmm.dispatch_signed_command(self.d, "syn-a", "date")
        self.call("POST", "capabilities", {"agent_id": "syn-a", "remote_exec": False})
        self.assertEqual(self.queued("syn-a"), [])

    def test_a_user_without_a_role_reads_nothing(self) -> None:
        for path in ("scripts", "log-alerts", "maintenance-windows", "update-policy", "db-stats", "commands/history"):
            self.assertEqual(self.call("GET", path, group=rmm.RMM_NO_ROLE)[0], 403, path)

    def test_a_role_sees_the_history_of_its_own_customers(self) -> None:
        self.change(lambda st: st["agents"]["syn-a"].update(customer_id="cust-a"))
        self.call("POST", "user-groups/save", {"id": "ugrp_syn", "name": "s", "customer_ids": ["cust-b"], "permissions": {}})
        self.assertEqual(self.call("GET", "commands/history", qs={"agent_id": ["syn-a"]}, group="ugrp_syn")[0], 403)

    def test_deletions_and_changes_are_in_the_audit_log_with_a_name(self) -> None:
        made = {
            "schedules": self.schedule()["id"], "log-alerts": self.rule()["id"],
            "groups": self.call("POST", "groups/save", {"name": "s"})[1]["group"]["id"],
            "customers": self.call("POST", "customers/save", {"name": "s"})[1]["customer"]["id"],
            "scripts": self.call("POST", "scripts/save", {"name": "s", "script": "x"})[1]["script"]["id"],
            "onboarding": self.call("POST", "onboarding/save", {"name": "s", "script": "x"})[1]["rule"]["id"],
            "user-groups": self.call("POST", "user-groups/save", {"name": "s"})[1]["group"]["id"],
        }
        for name, rid in made.items():
            before = len(rmm.read_rmm_audit(self.d))
            self.call("POST", f"{name}/delete", {"id": rid})
            rows = rmm.read_rmm_audit(self.d)
            self.assertEqual(len(rows), before + 1, name)
            self.assertIn("deleted", rows[0]["action"])
        self.assertEqual({r.get("actor") for r in rmm.read_rmm_audit(self.d)}, {"synthetic-tech"})

    def test_built_in_roles_stay(self) -> None:
        self.refused("user-groups/delete", {"id": "ugrp_tech"}, "rmmRoleErrBuiltinRole")

    # --- warranties ------------------------------------------------------------------------------------------

    def test_every_endpoint_gets_its_weekly_warranty_look(self) -> None:
        self.change(lambda st: st.update(agents={f"w{i}": self.agent(f"w{i}", f"W{i}", 0, manufacturer="Dell Inc.", serial_number=f"SYN{i:04}") for i in range(14)}))
        asked: list[str] = []
        with mock.patch("z9_hardware_warranty.lookup_hardware_warranty", lambda d, v, ser, **k: asked.append(ser) or {"ok": False}):
            for _ in range(4):
                rmm.tick_weekly_warranty_refresh(self.d)
        self.assertEqual((len(asked), len(set(asked))), (14, 14))

    def test_the_server_runs_the_weekly_look(self) -> None:
        self.assertIn("tick_weekly_warranty_refresh", (Path(rmm.__file__).resolve().parents[2] / "serve_map.py").read_text(encoding="utf-8"))


for _name in [n for n in dir(_Routes) if n.startswith("test_")]:
    setattr(FleetAdminTests, _name, None)
del _Routes

if __name__ == "__main__":
    import unittest
    unittest.main()
