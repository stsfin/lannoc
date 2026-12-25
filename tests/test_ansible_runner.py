"""Playbook runs on this server and the inventory they get, with made-up devices and a stand-in for Ansible."""
from __future__ import annotations

import _paths  # noqa: F401
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_ansible as ansible
import ssh_host_keys


class InventoryTests(unittest.TestCase):
    def test_a_map_editor_gets_no_command_into_a_run(self) -> None:
        trick = "{{ lookup('pipe', 'id') }}"
        nodes = [{"id": "a", "label": "a", "ips": ["192.0.2.2"], "ansible": {"user": trick}},
                 {"id": "b", "label": "b", "ips": ["192.0.2.3 ansible_connection=local"]},
                 {"id": "c", "label": "c", "ips": ["-oProxyCommand=id"]},
                 {"id": "d", "label": "d", "ips": [trick]},
                 {"id": "e", "label": "e", "ips": ["2001:db8::5"], "ansible": {"user": "LAB\\ops"}},
                 {"id": "f", "label": "f", "ips": ["nas.example.test"]}]
        ini = ansible.build_ansible_ini({"nodes": nodes})
        for bad in ("lookup", "ProxyCommand", "ansible_connection"):
            self.assertNotIn(bad, ini)
        hosts = ansible.build_ansible_inventory({"nodes": nodes})["_meta"]["hostvars"]
        self.assertEqual(sorted(hosts), ["a", "e", "f"])
        self.assertNotIn("ansible_user", hosts["a"])
        self.assertEqual(hosts["e"]["ansible_user"], "LAB\\ops")


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        for p in (mock.patch.object(ssh_host_keys, "data_dir", lambda: self.d / "with space"), mock.patch.object(ansible, "_jobs", {})):
            p.start()
            self.addCleanup(p.stop)

    def test_ansible_checks_who_the_device_is(self) -> None:
        with mock.patch.object(ansible.shutil, "which", return_value="ansible"), mock.patch.object(ansible, "_run_subprocess_into_job") as run, \
                mock.patch.dict(os.environ, {"ANSIBLE_SSH_COMMON_ARGS": "-J jump.example.test", "ANSIBLE_HOST_KEY_CHECKING": "False"}):
            ansible.run_playbook_async(self.d, {"nodes": []}, "ping-all.yml")
            ansible.run_adhoc_action("192.0.2.2", "ping")
            for _ in range(100):
                if run.call_count == 2:
                    break
                ansible.time.sleep(0.02)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            env = call.args[2]
            self.assertEqual(env["ANSIBLE_HOST_KEY_CHECKING"], "True")
            self.assertEqual(shlex.split(env["ANSIBLE_SSH_COMMON_ARGS"]), ["-J", "jump.example.test", *ssh_host_keys.options()])

    def test_a_running_job_stays_in_the_list(self) -> None:
        first = ansible._create_job("playbook", "all", "long")["id"]
        for i in range(60):
            ansible._create_job("adhoc", "x", str(i))["status"] = "success"
        self.assertEqual(ansible.get_job(first)["status"], "running")
        self.assertLessEqual(len(ansible._jobs), 45)

    def test_a_job_that_takes_too_long_ends_with_all_it_started(self) -> None:
        mark = self.d / "child-went-on"
        child = f"import time, pathlib; time.sleep(3); pathlib.Path({str(mark)!r}).write_text('x')"
        parent = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {child!r}]); print('started', flush=True); time.sleep(20)"
        job = ansible._create_job("playbook", "all", "slow")
        ansible._run_subprocess_into_job(job["id"], [sys.executable, "-c", parent], timeout=2)
        got = ansible.get_job(job["id"])
        self.assertEqual(got["status"], "failed")
        self.assertIn("timed out", got["output"])
        if os.name == "posix":
            ansible.time.sleep(2.5)
            self.assertFalse(mark.exists())


if __name__ == "__main__":
    unittest.main()
