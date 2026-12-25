"""Scheduled updates: the endpoint is woken first, gets enough time, leaves out what the rules say, and shuts down or
sleeps afterwards. The endpoints are made up. A real PowerShell or sh runs the end of the script with stand-ins, so
nothing is installed, shut down or put to sleep."""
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
import lannoc_rmm_patch_policy as pp


# The agent runs these scripts with bash. On Windows that name can be the starter of WSL, so there the sh of Git.
BASH = shutil.which("sh" if sys.platform == "win32" else "bash")


class PatchPolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_patch_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def agent(self, name, os_name="linux", customer="", online=True):
        tok = rmm.create_enrollment_token(self.d, label="syn", allow_remote_exec=True)["token"]
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": name, "os": os_name, "arch": "x86_64", "allow_remote_exec": True})["agent_id"]
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"][aid].update(customer_id=customer, mac="02:00:00:00:00:01", last_seen_ts=time.time() if online else 1.0)
            rmm._save_state(self.d, st)
        return aid

    def end_of_script(self, os_name, code, needs_restart=False, **policy):
        """What the end of the script does after the updates ended with the code: the lines after the scan."""
        shell, script = pp._build_scheduled_patch_script(os_name, policy, [])
        if shell == "powershell":
            tail = script.split("available update(s).\")", 1)[1]
            restart = "$true" if needs_restart else "$false"
            auto = script.split("$autoReboot = ", 1)[1].split("\n", 1)[0]
            script = (f"function shutdown.exe {{ Write-Output \"DID off $args\" }}\nfunction Start-Process {{ Write-Output \"DID $args\" }}\n"
                      f"$rc = {code}; $ir = @{{RebootRequired={restart}}}; $autoReboot = {auto}\n{tail}")
            return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=60)
        tail = script.rsplit("available update(s)", 1)[1].split("\n", 1)[1].replace("PYSCAN\n", "", 1)
        fakes = "shutdown() { echo \"DID off $*\"; }; sleep() { :; }; systemctl() { echo \"DID sleep\" >&9; }; pmset() { echo \"DID sleep\" >&9; }\n"
        restart = "needs-restarting() { return %d; }; command() { [ \"$2\" = needs-restarting ]; }\n" % (1 if needs_restart else 0)
        return subprocess.run([BASH, "-c", f"exec 9>&1\n{fakes}{restart}rc={code}\n{tail}\nwait"], capture_output=True, text=True, timeout=60)

    def check_ends(self, os_name):
        for after, word in (("shutdown", "DID off"), ("sleep", "DID")):
            self.assertIn(word, self.end_of_script(os_name, 0, shutdown_after_patch=after).stdout, (os_name, after))
        self.assertNotIn("DID", self.end_of_script(os_name, 0).stdout)

    @unittest.skipUnless(sys.platform == "win32" and shutil.which("powershell"), "needs PowerShell on Windows")
    def test_windows_shuts_down_or_sleeps_after_the_updates(self):
        self.check_ends("windows")
        failed = self.end_of_script("windows", 1, shutdown_after_patch="shutdown")
        self.assertEqual((failed.returncode, "DID" in failed.stdout), (1, False))
        waits = self.end_of_script("windows", 0, needs_restart=True, shutdown_after_patch="sleep", win_auto_reboot=True)
        self.assertNotIn("DID", waits.stdout, "it restarts, so it does not sleep")

    @unittest.skipUnless(BASH, "needs bash")
    def test_a_mac_and_linux_shut_down_or_sleep_after_the_updates(self):
        self.check_ends("macos")
        self.check_ends("linux")
        failed = self.end_of_script("macos", 1, shutdown_after_patch="shutdown")
        self.assertEqual((failed.returncode, "DID" in failed.stdout), (1, False))
        waits = self.end_of_script("linux", 0, needs_restart=True, shutdown_after_patch="sleep", linux_auto_reboot=True)
        self.assertIn("off -r", waits.stdout)
        self.assertNotIn("sleep", waits.stdout)

    def test_a_shutdown_is_not_mixed_with_a_restart(self):
        both = {"shutdown_after_patch": "shutdown", "win_auto_reboot": True, "linux_auto_reboot": True}
        self.assertIn("$autoReboot = $false", pp._build_scheduled_patch_script("windows", both, [])[1])
        self.assertNotIn("shutdown -r", pp._build_scheduled_patch_script("linux", both, [])[1])
        self.assertNotIn("--restart", pp._build_scheduled_patch_script("macos", both, [])[1])

    def test_scheduled_updates_get_as_long_as_the_same_by_hand(self):
        ids = [self.agent("syn-1"), self.agent("syn-2")]
        gid = rmm.save_asset_group(self.d, {"name": "syn", "agent_ids": ids})["group"]["id"]
        rmm.dispatch_patch_policy_to_target(self.d, "agent", ids[0], {})
        rmm.dispatch_patch_policy_to_target(self.d, "group", gid, {"rolling": True})
        cmds = [c for c in rmm._load_state(self.d)["commands"].values() if "Patch" in c["script_name"]]
        self.assertEqual([c["timeout_sec"] for c in cmds], [rmm.UPDATE_INSTALL_TIMEOUT_SEC] * 2)

    def test_one_by_one_also_wakes_first_and_only_through_its_own_customer(self):
        off, on = self.agent("syn-off", customer="cust-a", online=False), self.agent("syn-on", customer="cust-a")
        gid = rmm.save_asset_group(self.d, {"name": "syn", "agent_ids": [off, on]})["group"]["id"]
        with mock.patch("socket.socket"), mock.patch.object(pp, "relay_wol_via_agent", return_value={"ok": True}) as relay:
            res = rmm.dispatch_patch_policy_to_target(self.d, "group", gid, {"wake_before_patch": True, "rolling": True})
        self.assertEqual((res["woke"], relay.call_args.args[1]), ([off], on))
        other = self.agent("syn-other", customer="cust-b", online=False)
        with mock.patch("socket.socket"), mock.patch.object(pp, "relay_wol_via_agent", return_value={"ok": True}) as relay:
            rmm.dispatch_patch_policy_to_target(self.d, "agent", other, {"wake_before_patch": True})
        self.assertFalse(relay.called, "sent through an endpoint of another customer")

    def test_the_kernel_is_left_out_on_every_linux(self):
        script = pp._build_scheduled_patch_script("linux", {"linux_exclude_kernel": True}, [])[1]
        for manager, name in (("pacman -Syu", "linux-zen"), ("pacman -Syu", "linux,"), ("K=''", "linux-virt"), ("addlock", "kernel-default*")):
            line = next(x for x in script.splitlines() if manager in x)
            self.assertIn(name, line)

    def test_windows_is_known_by_its_longer_name_too(self):
        self.assertEqual(rmm.build_reboot_script("Windows 11", "syn")[0], "powershell")
        self.assertEqual(pp._build_scheduled_patch_script("Windows Server 2025", {}, [])[0], "powershell")
        aid = self.agent("syn-win", "windows")
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"][aid]["os"] = "Windows 11"
            rmm._save_state(self.d, st)
        self.assertEqual(rmm.install_agent_updates(self.d, aid, update_ids=["KB1"])["command"]["shell"], "powershell")


if __name__ == "__main__":
    unittest.main()
