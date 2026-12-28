"""Work on a single endpoint, with made-up endpoints: what a command changes only once it has run, watched services,
administrators, file integrity, the registry, containers, accounts, logs and the checks that repeat by themselves."""
import _paths  # noqa: F401
import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

import z9_flow_scheduler
import z9_host_isolation as iso
import z9_registry_editor as reg
import z9_rmm_agent as rmm
import z9_rmm_endpoint_checks as checks
import z9_rmm_file_integrity as fim
import z9_agent_callbacks
import z9_endpoint_containers
import z9_local_admins
import z9_rmm_ops_routes
import z9_rmm_services as svc
import z9_router
import z9_security_ops as sec

A = "/api/v56/rmm-agent/"
BASH = next((b for b in ("C:/Program Files/Git/bin/bash.exe", shutil.which("bash") if os.name != "nt" else "") if b and Path(b).exists()), "")


class FakeHttp:
    def __init__(self, body=None):
        self.sent, self._body, self.headers = [], body, {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        return self._body

    def _rmm_actor(self, step_up=None):
        return "synthetic-tech"

    def _rmm_group(self):
        return "ugrp_admins"


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_ep_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        checks._LAST.clear()
        st = rmm._load_state(self.d)
        st["agents"] = {a: {"agent_id": a, "hostname": "syn-" + a, "os": o, "customer_id": "", "signing_key": "00" * 32, "revoked": False,
                            "capabilities": {"remote_exec": True}, "last_seen_ts": time.time()}
                        for a, o in (("win", "windows"), ("lin", "linux"), ("mac", "darwin"))}
        rmm._save_state(self.d, st)
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "step_up_available": lambda: False, "verify_step_up": lambda t, user: None, "verify_admin_pin": lambda p: False})
        self.router.add(z9_rmm_ops_routes)

    def call(self, method, path, body=None, **qs):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, A + path, {k: [v] for k, v in qs.items()}), path)
        return http.sent[-1]

    def post(self, path, **body):
        st, res = self.call("POST", path, body)
        self.assertEqual(st, 200, res)
        return res

    def security(self, aid):
        return self.call("GET", "ops/security-ops", agent_id=aid)[1]

    def agent(self, aid):
        return rmm._load_state(self.d)["agents"][aid]

    def commands(self, aid):
        return [c for c in rmm._load_state(self.d)["commands"].values() if c["agent_id"] == aid]

    def finish(self, aid, code=0, stderr=""):
        cmd = [c for c in self.commands(aid) if c["status"] == "queued"][-1]
        rmm.submit_command_result(self.d, aid, {"cmd_id": cmd["cmd_id"], "exit_code": code, "stderr": stderr})
        return cmd

    def report(self, aid, **body):
        res = rmm.handle_script_callback(self.d, aid, body)
        self.assertTrue(res["ok"], res)

    def alerts(self, aid):
        return [a["title_key"] for a in self.agent(aid).get("alerts") or []]


class EffectTests(Case):
    """A queued command is a wish: only its result changes what the console says about the endpoint."""

    def test_isolation_counts_only_when_the_endpoint_did_it(self):
        self.post("ops/isolate", agent_id="lin", reason="Syn")
        seen = self.security("lin")
        self.assertEqual((seen["isolation"], seen["pending"]), ({"isolated": False}, ["isolate"]))
        self.finish("lin", 1, "the server cannot be reached")
        seen = self.security("lin")
        self.assertEqual((seen["isolation"]["isolated"], seen["pending"], seen["isolation_error"]["detail"]), (False, [], "the server cannot be reached"))
        self.post("ops/isolate", agent_id="lin", reason="Syn")
        self.finish("lin")
        seen = self.security("lin")
        self.assertEqual((seen["isolation"]["isolated"], seen["isolation"]["reason"], seen["isolation_error"]), (True, "Syn", None))
        self.post("ops/isolate", agent_id="lin", isolate=False)
        self.assertTrue(self.security("lin")["isolation"]["isolated"], "still isolated until it is undone")
        self.finish("lin")
        self.assertFalse(self.security("lin")["isolation"]["isolated"])

    def test_isolation_scripts_fit_the_system(self):
        for os_name, shell in (("windows", "powershell"), ("linux", "bash"), ("darwin", "bash")):
            for on in (True, False):
                sh, script = iso.build_isolate_host_script(os_name, on)
                self.assertEqual(sh, shell, os_name)
                self.assertIn("OK:isolated" if on else "OK:unisolated", script)
        self.assertNotIn("[ -s /proc", iso.build_isolate_host_script("linux", True)[1], "a file in /proc has no size, so IPv6 stayed open")
        self.assertIn("pfctl", iso.build_isolate_host_script("darwin", True)[1], '"darwin" contains "win"')

    def test_isolation_is_set_again_after_a_linux_restart(self):
        sec.set_isolation_state(self.d, "lin", True)
        sec.set_isolation_state(self.d, "win", True)
        now = time.time() + 600
        ags = [{**self.agent(a), "last_seen_ts": now, "telemetry": {"uptime_sec": up}} for a, up in (("lin", 5000), ("win", 60))]
        self.assertEqual(sec.isolations_to_repeat(self.d, ags, now), [], "no restart since, and Windows keeps its rules")
        ags[0]["telemetry"]["uptime_sec"] = 60
        self.assertEqual([a["agent_id"] for a in sec.isolations_to_repeat(self.d, ags, now)], ["lin"])
        checks.queue_isolation(self.d, self.agent("lin"), True, again=True)
        self.finish("lin")
        self.assertTrue(sec.get_security_ops_status(self.d, "lin")["isolation"]["isolated"])

    def test_safe_mode_is_shown_once_the_endpoint_has_set_it(self):
        def shown():
            return (self.agent("win").get("telemetry") or {}).get("safe_mode") or ""

        rmm.queue_agent_safe_mode(self.d, "win", "enter")
        self.assertEqual(shown(), "")
        self.finish("win", 1, "bcdedit failed")
        self.assertEqual(shown(), "")
        rmm.queue_agent_safe_mode(self.d, "win", "enter")
        self.finish("win")
        self.assertEqual(shown(), "network")
        rmm.queue_agent_safe_mode(self.d, "win", "exit")
        self.finish("win")
        self.assertEqual(shown(), "")
        self.assertEqual(rmm.queue_agent_safe_mode(self.d, "mac", "enter")["error_key"], "rmmOpsErrWinOnly")

    def test_background_checks_leave_no_trace_but_a_failure(self):
        def go():
            return rmm.dispatch_signed_command(self.d, "lin", "true", script_name="Syn check", background=True)

        def history():
            return [c["status"] for c in rmm.list_agent_command_history(self.d, "lin")["commands"]]

        self.assertTrue(go()["ok"])
        self.assertTrue(go()["skipped"], "one at a time")
        self.assertEqual((len(self.commands("lin")), history()), (1, []))
        cid = self.commands("lin")[0]["cmd_id"]
        self.assertEqual(rmm.agent_command(self.d, "lin", cid)["command"]["status"], "queued")
        self.assertIsNone(rmm.agent_command(self.d, "win", cid)["command"], "another endpoint's command")
        self.finish("lin")
        self.assertEqual(self.commands("lin"), [])
        self.assertEqual(rmm.agent_command(self.d, "lin", cid), {"ok": True, "command": None}, "gone once it has worked")
        for _ in range(3):
            go()
            self.finish("lin", 1)
        self.assertEqual(history(), ["failed"], "only the last failure")
        self.assertEqual(rmm.list_rmm_agents(self.d)["commands"][0]["status"], "failed")
        go()
        self.finish("lin")
        self.assertEqual(history(), [], "and none once it works again")


class ServiceTests(Case):
    def watch(self, aid, *names):
        return svc.save_service_watchlist(self.d, "agent", aid, list(names), [])

    def inventory(self, aid, services):
        return svc.ingest_service_inventory(self.d, aid, {"services": [{"name": n, "status": s} for n, s in services.items()]})

    def test_names_with_a_dollar_sign_are_kept_and_refused_ones_are_told(self):
        res = self.watch("win", "MSSQL$SQLEXPRESS", "Spooler", "spooler", "bad;name")
        self.assertEqual((res["watched"], res["rejected"]), (["MSSQL$SQLEXPRESS", "Spooler"], ["bad;name"]))
        script = svc._action_script("windows", "start", "MSSQL$SQLEXPRESS", "")[1]
        self.assertIn("Start-Service -Name 'MSSQL$SQLEXPRESS'\n", script, "Start-Service has no -Force")
        self.assertIn("systemctl start -- 'a$(id)'", svc._action_script("linux", "start", "a$(id)", "")[1])

    def test_a_stopped_watched_service_alerts_once_and_recovers(self):
        self.watch("lin", "nginx", "redis", "backup", "gone")
        self.inventory("lin", {"nginx.service": "dead", "redis.service": "running", "backup.service": "exited"})
        self.assertEqual({d["service"]: d["status"] for d in self.agent("lin")["watched_services_down"]}, {"nginx": "dead", "gone": "missing"})
        self.assertEqual(self.alerts("lin"), ["epSvcAlertSvcTitle"] * 2)
        self.inventory("lin", {"nginx.service": "failed", "redis.service": "running"})
        self.assertEqual(len([a for a in self.agent("lin")["alerts"] if a["service_key"] == "nginx"]), 1, "no second alert")
        svc.ingest_service_inventory(self.d, "lin", {"watched": [{"name": "nginx", "status": "running"}]})
        self.assertEqual([a for a in self.agent("lin")["alerts"] if a["service_key"] == "nginx"], [])
        rows = {r["name"]: r["status"] for r in self.agent("lin")["service_inventory"]["services"]}
        self.assertEqual(rows["nginx.service"], "running", "the list on the page follows")
        self.watch("lin", "redis")
        self.assertEqual((self.agent("lin")["watched_services_down"], self.alerts("lin")), ([], []), "no longer watched, no longer down")

    def test_an_empty_scan_does_not_mark_everything_missing(self):
        self.watch("lin", "nginx")
        self.assertFalse(self.inventory("lin", {})["ok"])
        self.assertFalse(self.agent("lin").get("watched_services_down"))

    def test_a_read_only_endpoint_recovers_from_its_check_ins(self):
        self.watch("win", "Spooler")
        st = rmm._load_state(self.d)
        st["agents"]["win"]["capabilities"] = {}
        for listed, down in (([{"name": "Spooler", "status": "stopped"}], ["Spooler"]), ([], [])):
            st["agents"]["win"]["telemetry"] = {"services": listed}
            svc.note_telemetry_services(self.d, st, "win")
            self.assertEqual([d["service"] for d in st["agents"]["win"]["watched_services_down"]], down)

    def test_the_automation_trigger_sees_watched_services(self):
        self.watch("lin", "nginx")
        self.inventory("lin", {"nginx.service": "dead"})
        cfg = {"agentId": "lin", "condition": "service_down", "serviceName": "nginx.service"}
        reason, _ = z9_flow_scheduler._flow_trigger_reason({}, {}, self.d, "syn-flow", "n1", "trigger_rmm_endpoint", cfg, datetime.now(), False, {})
        self.assertIn("syn-lin", reason)
        cfg["serviceName"] = "redis"
        self.assertEqual(z9_flow_scheduler._flow_trigger_reason({}, {}, self.d, "syn-flow", "n1", "trigger_rmm_endpoint", cfg, datetime.now(), False, {})[0], "")

    def test_the_task_manager_uses_the_same_service_scripts(self):
        self.assertTrue(rmm.run_agent_service_or_kill(self.d, "win", "stop", "MSSQL$SQLEXPRESS")["ok"])
        self.assertEqual(self.commands("win")[-1]["script_name"], "[Services] stop MSSQL$SQLEXPRESS")
        for pid in ("1", "0", "x", "\u0664"):
            self.assertEqual(rmm.run_agent_service_or_kill(self.d, "win", "kill_pid", pid)["error_key"], "procErrPid", pid)


class AdminTests(Case):
    def scan(self, *admins):
        self.report("lin", action="report_inventory", local_admins=list(admins))

    def drift(self):
        return self.call("GET", "ops/admin-drift", agent_id="lin")[1]

    def test_a_new_administrator_is_an_alert_until_accepted_or_gone(self):
        self.assertEqual((self.drift()["scanned"], self.drift()["drift"]), (False, False))
        self.scan()
        self.scan("root", "eve")
        self.assertEqual((self.drift()["added"], self.alerts("lin")), (["eve", "root"], ["rmmAlertAdminTitle"]), "also when nobody was one before")
        self.scan("root", "eve")
        self.assertEqual(len(self.alerts("lin")), 1)
        self.post("ops/account-action", agent_id="lin", action="accept_baseline")
        self.assertEqual(self.alerts("lin"), [])
        self.scan("root", "eve", "mallory")
        self.assertEqual(self.alerts("lin"), ["rmmAlertAdminTitle"])
        self.scan("root", "eve")
        self.assertEqual((self.alerts("lin"), self.drift()["alerts"]), ([], []))

    def test_account_scripts_quote_the_name_and_hide_the_password(self):
        for name in ("J\u00e4rjest\u00e4lm\u00e4 K\u00e4ytt\u00e4j\u00e4", "o'brien"):
            self.assertEqual(z9_local_admins.build_account_action_script("windows", "disable", name)[0], "powershell", name)
        self.assertIn("'o''brien'", z9_local_admins.build_account_action_script("windows", "disable", "o'brien")[1])
        self.assertIn("'a\u2019\u2019b'", z9_local_admins.build_account_action_script("windows", "disable", "a\u2019b")[1], "PowerShell ends a string there too")
        for bad in ("", "-rf", "a/b", "a\nb", "a:b", "*"):
            self.assertEqual(z9_local_admins.build_account_action_script("linux", "disable", bad)[1]["error_key"], "localAdminErrUserName", bad)
        self.assertIn("pwpolicy", z9_local_admins.build_account_action_script("darwin", "disable", "syn")[1])
        for aid, pw in (("win", "Syn'Pass-4821"), ("lin", "Syn'Pass $x 4821")):
            res = self.post("ops/account-action", agent_id=aid, action="reset_password", username="syn", new_password=pw)
            self.assertNotIn("4821", str(res) + str(rmm.list_rmm_agents(self.d)["commands"]))
            self.assertIn("4821", self.commands(aid)[-1]["script"], "the endpoint gets it")
            self.finish(aid)
            self.assertNotIn("4821", str(self.commands(aid)))
        short = {"agent_id": "lin", "action": "reset_password", "username": "syn", "new_password": "short"}
        self.assertEqual(self.call("POST", "ops/account-action", short)[1]["error_key"], "localAdminErrPwShort")


class FileIntegrityTests(Case):
    P = "/etc/syn.conf"

    def fim(self, text=None):
        f = {"path": self.P, "state": "missing"} if text is None else {
            "path": self.P, "sha256": hashlib.sha256(text.encode()).hexdigest(), "content_b64": base64.b64encode(text.encode()).decode()}
        self.report("lin", action="report_fim", files=[f])
        return [e["kind"] for e in self.agent("lin")["fim_events"]]

    def test_change_delete_and_return(self):
        self.assertEqual(self.fim("a=1\n"), [])
        self.assertEqual(self.fim("a=2\n"), ["changed"])
        self.assertIn("+a=2", self.agent("lin")["fim_events"][0]["diff"])
        self.fim("a=2\n")
        self.assertEqual(self.alerts("lin"), ["fimAlertFimTitle"], "one alert for one change")
        self.assertEqual(self.fim(), ["missing"])
        self.assertEqual((self.fim("a=1\n"), self.alerts("lin")), ([], []), "back as it was")
        self.fim("a=3\n")
        listed = next(a for a in rmm.list_rmm_agents(self.d)["agents"] if a["agent_id"] == "lin")
        self.assertNotIn("new_content", listed["fim_events"][0])
        self.assertEqual(rmm.accept_fim_baseline(self.d, "lin")["accepted"], 1)
        self.assertEqual((self.fim("a=3\n"), self.alerts("lin")), ([], []))

    def test_a_file_that_appears_is_reported(self):
        self.assertEqual(self.fim(), [])
        self.assertEqual(self.fim("ssh-ed25519 syn"), ["created"])
        self.assertEqual(rmm.accept_fim_baseline(self.d, "lin", self.P)["accepted"], 1)
        self.assertEqual(self.fim("ssh-ed25519 syn"), [])

    def test_unreadable_files_are_named_and_secrets_stay_there(self):
        self.report("lin", action="report_fim", files=[{"path": self.P, "state": "unreadable"}])
        self.assertEqual((self.agent("lin")["fim_unreadable"], self.agent("lin")["fim_baseline"]), ([self.P], {}))
        for p, hidden in (("/etc/shadow", True), ("/root/.ssh/id_ed25519", True), ("C:\\app\\.env", True), ("/etc/passwd", False),
                          ("/root/.ssh/authorized_keys", False), ("/etc/sudoers", False)):
            self.assertEqual(fim.is_secret_file(p), hidden, p)
        self.report("lin", action="report_fim", files=[{"path": "/etc/shadow", "sha256": "ab" * 32, "content": "syn-hash"}])
        self.assertNotIn("syn-hash", str(self.agent("lin")))

    @unittest.skipUnless(os.name == "nt", "needs PowerShell")
    def test_the_powershell_script_takes_one_file_or_more(self):
        good = self.d / "syn \u00e4'file.txt"
        good.write_bytes(b"caf\xc3\xa9\n")
        for names, states in (([str(good)], [None]), ([str(good), str(self.d / "nothing")], [None, "missing"])):
            out = self.d / "out.json"
            stub = f"$script:_lmCfg=1\nfunction Invoke-RmmCallback($b,$p) {{ [IO.File]::WriteAllText('{out}', ($b | ConvertTo-Json -Depth 5)) }}\n"
            script = self.d / "fim.ps1"
            script.write_text(stub + fim.build_check_script("windows", names)[1], encoding="utf-8-sig")
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], check=True, capture_output=True, timeout=60)
            files = json.loads(out.read_text(encoding="utf-8"))["files"]
            self.assertEqual([(f["path"], f.get("state")) for f in files], list(zip(names, states)))
            self.assertEqual((files[0]["sha256"], files[0]["content"]), (hashlib.sha256(b"caf\xc3\xa9\n").hexdigest(), "caf\u00e9\n"))

    @unittest.skipUnless(BASH, "needs bash")
    def test_the_shell_script_reports_real_files(self):
        good = self.d / "syn \u00e4'file.txt"
        good.write_bytes(b"caf\xc3\xa9\n")
        names = [good.as_posix(), (self.d / "nothing").as_posix(), self.d.as_posix()]
        script = "_lannoc_cb() { cat; }\n" + fim.build_check_script("linux", names)[1]
        out = subprocess.run([BASH, "-s"], input=script.encode(), capture_output=True, timeout=60).stdout.decode()
        files = json.loads(out.rsplit("FIM checked", 1)[0])["files"]
        self.assertEqual([f["path"] for f in files], names)
        self.assertEqual(files[0]["sha256"], hashlib.sha256(b"caf\xc3\xa9\n").hexdigest())
        self.assertEqual(base64.b64decode(files[0]["content_b64"]), b"caf\xc3\xa9\n")
        self.assertEqual([f.get("state") for f in files[1:]], ["missing", "unreadable"])


class ToolTests(Case):
    def test_registry_is_for_windows_and_numbers_are_checked(self):
        st, res = self.call("POST", "ops/registry", {"agent_id": "lin", "action": "list"})
        self.assertEqual((st, res["error_key"]), (400, "rmmOpsErrWinOnly"))
        for typ, val, want in (("DWord", "4294967295", "[int](-1)"), ("DWord", "0x1F", "[int](31)"), ("QWord", "1", "[long](1)")):
            self.assertIn(want, reg.build_registry_op_script("set", "HKLM", "Software\\Syn", "v", val, typ)[1])
        for typ, val in (("DWord", "4294967296"), ("DWord", ""), ("QWord", "-1"), ("DWord", "one")):
            self.assertEqual(reg.build_registry_op_script("set", "HKLM", "Software\\Syn", "v", val, typ)[1]["error_key"], "regErrNumber", (typ, val))
        self.assertIn("'Software\\M\u00e4\u00e4r\u00e4 #1'", reg.build_registry_op_script("list", "HKLM", "Software\\M\u00e4\u00e4r\u00e4 #1")[1])
        self.assertEqual(reg.build_registry_op_script("set", "HKLM", "Software\\Syn", "v", "01", "Binary")[1]["error_key"], "regErrType")
        body = {"subkeys": ["a", "b"], "subkeys_total": 900, "values": [{"name": "z", "value": 0}]}
        snap = reg.store_registry_snapshot(self.d, "win", body)["snapshot"]
        self.assertEqual((snap["subkeys_total"], snap["values_total"], snap["values"][0]["value"]), (900, 1, "0"))

    def test_container_scripts(self):
        for bad in ("-v", "--rm", "a b", "a;b", ""):
            self.assertEqual(z9_endpoint_containers.build_container_op_script("linux", "stop", bad)[1]["error_key"], "epContErrContainer", bad)
        script = z9_endpoint_containers.build_container_op_script("linux", "pull_update", "web")[1]
        self.assertIn('up -d --no-deps "$SVC"', script)
        self.assertNotIn("restart", script, "a restart keeps the old image")
        self.assertIn(z9_agent_callbacks.CONTAINERS_CALLBACK_PATH, script, "the list on the page follows")
        self.post("ops/containers", agent_id="lin", action="pull_update", container_id="web")
        self.assertEqual(self.commands("lin")[-1]["timeout_sec"], 900)

    def test_bad_numbers_and_old_agents_get_an_answer(self):
        self.assertEqual(self.call("GET", "session-log", page="abc", per_page="x")[0], 200)
        self.post("ops/logs", agent_id="lin", lines="many")
        self.assertIn('"-n", "50"', self.commands("lin")[-1]["script"])
        self.assertEqual(self.call("POST", "ops/report-now", {"agent_id": "lin"})[1]["error_key"], "rmmInvErrAgentOld")

    def test_the_operator_is_in_the_log(self):
        self.post("ops/processes", agent_id="lin")
        self.post("ops/inventory", agent_id="lin")
        self.post("ops/wol", relay_agent_id="mac", mac="02:00:5e:00:00:01")
        for c in self.commands("lin") + self.commands("mac"):
            self.assertEqual(c["actor"], "synthetic-tech", c["script_name"])
        self.assertIn("perl", self.commands("mac")[-1]["script"])

    def test_mac_scripts_need_no_python(self):
        for script in (rmm._PROCS_MAC, svc._list_script("macos")[1], svc._state_script("macos", ["com.syn"])[1],
                       fim.build_check_script("macos", ["/etc/hosts"])[1], z9_endpoint_containers.build_container_op_script("darwin", "list")[1]):
            self.assertNotIn("python3", script)

    def test_what_changed_sees_antivirus_and_encryption(self):
        def seen(**tel):
            return [(d["field"], d["old"], d["new"]) for d in sec.record_device_snapshot_and_diff(self.d, "win", "syn-win", tel)]
        self.assertEqual(seen(ip="10.9.0.1"), [])
        self.assertEqual(seen(ip="10.9.0.1", antivirus_active=True, bitlocker_active=True), [], "known for the first time")
        self.assertEqual(seen(ip="10.9.0.1", antivirus_active=False, bitlocker_active=True), [("av_status", "on", "off")])
        self.assertEqual(seen(ip="10.9.0.2"), [("ip", "10.9.0.1", "10.9.0.2")])

    def test_repeating_checks_go_where_they_are_needed(self):
        none = {"services": 0, "files": 0, "isolation": 0}
        self.assertEqual(checks.run_due_checks(self.d), none)
        svc.save_service_watchlist(self.d, "agent", "lin", ["nginx"], [])
        self.report("win", action="report_fim", files=[{"path": "C:\\x", "sha256": "ab" * 32}])
        now = time.time()
        self.assertEqual(checks.run_due_checks(self.d, now), {"services": 1, "files": 1, "isolation": 0})
        self.assertEqual(checks.run_due_checks(self.d, now + 60), none, "not due yet")
        self.assertEqual(self.commands("mac"), [])


if __name__ == "__main__":
    unittest.main()
