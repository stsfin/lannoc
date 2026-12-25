"""What endpoints report (apps, disks, processes, logs) and what Z9 makes of it: alerts, ending a process, removing an
app, and links to the map. Endpoints and disks are made up; a real sh or PowerShell runs the harmless parts."""
import _paths  # noqa: F401
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_rmm_agent as rmm
import lannoc_rmm_inventory as inventory
import lannoc_rmm_processes as processes

SH = shutil.which("sh" if sys.platform == "win32" else "bash")


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_inv_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.put(syn={"os": "linux"})

    def put(self, **agents):
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            for aid, more in agents.items():
                st["agents"][aid] = {"agent_id": aid, "hostname": aid, "last_seen_ts": time.time(), "signing_key": "00" * 32,
                                     "capabilities": {"remote_exec": True}, **more}
            rmm._save_state(self.d, st)

    def agent(self, aid="syn"):
        return rmm._load_state(self.d)["agents"][aid]

    def disks(self, *disks):
        rmm.handle_script_callback(self.d, "syn", {"action": "report_inventory", "hardware_health": {"disks": [{"model": m, "health": h} for m, h in disks]}})
        return [a["title"].split(": ")[1] for a in self.agent().get("alerts") or [] if a["id"].startswith("smart_")]

    def test_a_disk_alert_is_the_newest_and_not_the_first_to_go(self):
        self.disks(("Syn Disk", "Failed"))
        for i in range(35):
            rmm.handle_script_callback(self.d, "syn", {"action": "alert", "title": f"n{i}"})
        old = [a["title"] for a in self.agent()["alerts"]]
        self.disks(("Syn Two", "Failed"))
        now = [a["title"] for a in self.agent()["alerts"]]
        self.assertEqual((now[0], now[1:3]), ("S.M.A.R.T. Disk Warning: Syn Two", old[:2]))
        rmm.handle_support_request(self.d, {"agent_id": "syn", "user": "syn"})
        rmm.handle_script_callback(self.d, "syn", {"action": "alert", "title": "one more"})
        self.assertTrue([a for a in self.agent()["alerts"] if a["id"].startswith("sup_")], "a request for help was lost")

    def test_a_disk_alert_goes_when_the_disk_is_replaced(self):
        self.assertEqual(self.disks(("Old", "Failed"), ("Good", "Healthy")), ["Old"])
        self.assertEqual(self.disks(("Old", "Unknown"), ("Good", "Healthy")), ["Old"], "unknown is not healthy")
        self.assertEqual(self.disks(), ["Old"], "nothing could be read")
        self.assertEqual(self.disks(("New", "Healthy"), ("Good", "Healthy")), [])

    def rule(self, **more):
        return rmm.save_log_alert_rule(self.d, {"name": "syn", "source_type": "custom_file", "log_path": "/var/log/syn.log", "pattern": "boom", **more})["rule"]["id"]

    def test_repeated_log_scans_do_not_push_out_the_history(self):
        self.rule()
        self.rule(pattern="bang")  # the same name twice
        self.assertEqual(rmm.evaluate_due_log_file_scans(self.d), 2)
        cmds = [c for c in rmm._load_state(self.d)["commands"].values() if "Log Scan" in c["script_name"]]
        self.assertEqual([c.get("background") for c in cmds], [True, True])
        for c in cmds:
            rmm.submit_command_result(self.d, "syn", {"cmd_id": c["cmd_id"], "exit_code": 0})
        self.assertFalse([c for c in rmm._load_state(self.d)["commands"].values() if "Log Scan" in c["script_name"]])

    def test_a_windows_with_a_longer_name_has_an_event_log(self):
        rmm.save_log_alert_rule(self.d, {"name": "syn", "source_type": "windows_event", "pattern": "boom"})
        rid = self.rule(name="file", log_path="C:\\syn[1].log")
        self.put(win={"os": "Windows 11", "telemetry": {"critical_events": ["41: boom"]}})
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            self.assertEqual(rmm._evaluate_log_alerts_in_lock(self.d, st, "win", st["agents"]["win"]), 1)
        cmd = rmm.run_custom_log_scan_on_agent(self.d, "win", rid)["command"]
        self.assertEqual((cmd["shell"], "Test-Path $p" in cmd["script"]), ("powershell", False))

    @unittest.skipUnless(SH, "needs sh")
    def test_a_process_is_only_ended_while_it_is_the_same_one(self):
        def run(kind, name):
            fakes = "kill() { echo KILLED; }; ps() { echo '/Applications/Syn  One.app/syn-app '; }; cut() { if [ $# = 2 ]; then echo syn-app; else command cut \"$@\"; fi; }\n"
            return subprocess.run([SH, "-c", fakes + processes._end_process_script(kind, 4242, name)], capture_output=True, text=True, timeout=30)
        for kind in ("linux", "macos"):
            self.assertIn("KILLED", run(kind, "syn-app").stdout, kind)
            other = run(kind, "o'ther")
            self.assertEqual((other.returncode, "KILLED" in other.stdout, "syn-app" in other.stderr), (1, False, True), kind)

    @unittest.skipUnless(sys.platform == "win32", "needs PowerShell on Windows")
    def test_a_process_on_windows_is_only_ended_while_it_is_the_same_one(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(child.kill)
        ps = ["powershell", "-NoProfile", "-Command"]
        other = subprocess.run([*ps, processes._end_process_script("windows", child.pid, "o'ther")], capture_output=True, text=True, timeout=60)
        self.assertEqual((other.returncode, child.poll()), (1, None))
        name = subprocess.run([*ps, f"(Get-Process -Id {child.pid}).ProcessName"], capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertEqual(subprocess.run([*ps, processes._end_process_script("windows", child.pid, name)], capture_output=True, timeout=60).returncode, 0)
        child.wait(20)

    def test_the_name_comes_from_the_list(self):
        self.put(syn={"os": "linux", "live_processes": [{"pid": 4242, "name": "syn-app"}]})
        self.assertIn("syn-app", rmm.run_agent_service_or_kill(self.d, "syn", "kill_pid", "4242")["command"]["script"])
        self.assertEqual(rmm.run_agent_service_or_kill(self.d, "syn", "kill_pid", "77")["command"]["script"], "kill -9 77 && echo 'Ended PID 77'")

    def test_endpoints_with_nothing_to_look_up_do_not_take_the_places(self):
        long = {"warranty": {"warranty_end": "2099-01-01"}, "manufacturer": "Dell Inc.", "serial": "LONG"}
        self.put(**{f"a{i}": {"os": "linux", **(long if i % 2 else {})} for i in range(12)}, due={"os": "linux", "manufacturer": "Dell Inc.", "serial": "SYN1"})
        asked = []
        with mock.patch("lannoc_hardware_warranty.lookup_hardware_warranty", lambda d, v, ser, **k: asked.append(ser) or {"ok": False}):
            rmm.tick_weekly_warranty_refresh(self.d)
        self.assertEqual(asked, ["SYN1"])

    def test_a_rule_with_text_as_its_minutes_is_saved(self):
        self.assertTrue(self.rule(cooldown_min="soon"))

    def test_an_app_of_one_user_has_no_uninstall_button(self):
        apps = rmm._clean_software_list([{"name": "Syn", "uid": "regu:S-1-5-21-1:Syn", "source": "registry_user"}, {"name": "Syn", "uid": "reg64:Syn", "source": "registry"}])
        self.assertEqual([a["uninstallable"] for a in apps], [False, True])

    @unittest.skipUnless(SH, "needs sh")
    def test_the_id_of_a_mac_app_is_not_a_command(self):
        script = inventory.build_app_uninstall_script("macos", "app:/Applications/Syn.app", "Syn")[1].replace('[ -d "$APP" ]', "true").replace('rm -rf "$APP"', "true")
        for bid, asked in (("com.syn.app", True), ('x\\" to do shell script \\"id', False), ("", False)):
            fakes = f'plutil() {{ echo "{bid}"; }}\nosascript() {{ echo "ASKED $2" >&9; }}\nexec 9>&1\n'
            out = subprocess.run([SH, "-c", fakes + script], capture_output=True, text=True, timeout=30).stdout
            self.assertEqual("ASKED" in out, asked, (bid, out))

    def test_the_same_address_at_another_customer_is_another_device(self):
        def suggested(node):
            return [(s["node_id"], s["match_reason"]) for s in rmm.get_rmm_topology_links(self.d, [{"id": "n1", **node}])["suggestions"]]
        self.put(syn={"os": "linux", "ip": "192.0.2.10", "mac": "02:00:00:00:00:0A"})
        self.assertEqual(suggested({"ip": "192.0.2.10", "mac": "02:00:00:00:00:99"}), [])
        self.assertEqual(suggested({"ip": "192.0.2.10"}), [("n1", "IP")])
        self.assertEqual(suggested({"ip": "192.0.2.77", "macs": ["02:00:00:00:00:99", "02:00:00:00:00:0a"]}), [("n1", "MAC")])


if __name__ == "__main__":
    unittest.main()
