"""Customers, rules for new endpoints and the Linux installer: who may save a script, which endpoints a rule is for, and how
long it may run. The endpoints are made up; a real sh runs the start of the installer."""
import _paths  # noqa: F401
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import z9_rmm_admin_routes as routes
import z9_rmm_agent as rmm
import z9_rmm_onboarding as onboarding

SH = shutil.which("sh" if sys.platform == "win32" else "bash")


class NewEndpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_new_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.now = "2026-01-01T00:00:00Z"
        for module in ("z9_rmm_registration", "z9_rmm_onboarding"):
            p = mock.patch(f"{module}._now_iso", lambda: self.now)
            p.start()
            self.addCleanup(p.stop)

    def day(self, n):
        self.now = f"2026-01-{n:02}T00:00:00Z"

    def enroll(self, **token):
        tok = rmm.create_enrollment_token(self.d, allow_remote_exec=True, **token)["enroll_token"]
        return rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": "syn", "os": "linux", "allow_remote_exec": True})["agent_id"]

    def rule(self, **more):
        return rmm.save_onboarding_rule(self.d, {"name": "syn", "run_type": "script", "script": "true", **more})["rule"]

    def sent(self, aid):
        return [c for c in rmm._load_state(self.d)["commands"].values() if c["agent_id"] == aid and c["script_name"] == "[Onboarding] syn"]

    def check_in(self, aid):
        onboarding._ONBOARD_RETRY_AT.clear()
        rmm.retry_pending_onboarding(self.d, aid)
        return len(self.sent(aid))

    def test_a_resumed_or_widened_rule_is_not_for_endpoints_that_are_there(self):
        paused, narrow = self.rule(enabled=False), self.rule(customer_id="other")
        self.day(2)
        old = self.enroll()
        self.day(3)
        self.rule(**{**paused, "enabled": True})
        self.rule(**{**narrow, "customer_id": ""})
        self.assertEqual(self.check_in(old), 0)
        self.day(4)
        self.assertEqual(len(self.sent(self.enroll())), 2)

    def test_a_rule_still_waits_for_an_endpoint_that_could_not_run_it(self):
        rule = self.rule(customer_id="syn-a")
        self.day(2)
        aid = self.enroll()
        self.day(3)
        self.rule(**{**rule, "script": "echo better"})
        self.rule(**{**rule, "script": "echo better", "enabled": True})
        self.assertEqual(self.check_in(aid), 0)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"][aid]["customer_id"] = "syn-a"
            rmm._save_state(self.d, st)
        self.assertEqual((self.check_in(aid), self.check_in(aid)), (1, 1))

    def test_updates_and_apps_get_the_time_they_need(self):
        for run_type, more, seconds in (("patch", {}, 3600), ("apps", {"pkg_manager": "apt", "packages": "syn"}, 1800), ("script", {}, 600)):
            rid = self.rule(run_type=run_type, **more)["id"]
            self.day(2)
            self.assertEqual([c["timeout_sec"] for c in self.sent(self.enroll())], [seconds], run_type)
            rmm.delete_onboarding_rule(self.d, rid)

    def test_a_script_needs_a_fresh_confirmation(self):
        def save(body, token=None):
            req, got = mock.Mock(data_dir=self.d), []
            req.body.return_value = body
            req.actor.side_effect = lambda stp=None: (stp or {}).get("actor", "admin")
            req.send_result.side_effect = lambda res: got.append(200 if res["ok"] else 400)
            req.require_step_up.side_effect = lambda *a: (True, token) if token else (got.append(403), (False, None))[1]
            next(r[2] for r in routes.ROUTES if r[1].endswith("onboarding/save"))(req)
            return got[0]
        new = {"name": "syn", "run_type": "script", "script": "true"}
        self.assertEqual((save(new), save({**new, "run_type": None}), rmm.list_onboarding_rules(self.d)["rules"]), (403, 403, []))
        self.assertEqual(save(new, {"actor": "syn"}), 200)
        row = rmm.list_onboarding_rules(self.d)["rules"][0]
        self.assertEqual(save({**row, "enabled": False, "script": "false"}), 403)
        self.assertEqual(save({**row, "enabled": False}), 200, "only paused")
        self.assertEqual(save({**row, "enabled": True}), 403, "resumed")
        self.assertEqual(save({"name": "syn", "run_type": "patch"}), 200)

    def test_a_renamed_customer_gets_new_endpoints_under_the_new_name(self):
        cid = rmm.save_customer(self.d, {"name": "Old"})["customer"]["id"]
        tok = rmm.create_enrollment_token(self.d, customer_id=cid, multi_use=True)["enroll_token"]
        rmm.save_customer(self.d, {"id": cid, "name": "New"})
        aid = rmm.register_rmm_agent(self.d, {"enroll_token": tok, "hostname": "syn"})["agent_id"]
        self.assertEqual(rmm._load_state(self.d)["agents"][aid]["customer_name"], "New")

    def test_a_linux_agent_without_remote_exec_can_update_itself(self):
        unit = rmm.generate_linux_installer_sh("http://192.0.2.1", "t").split("<<'UNIT'")[1].split("\nUNIT")[0].splitlines()
        self.assertIn("ReadWritePaths=/usr/local/bin /etc/lannoc-agent", unit)
        self.assertIn("ProtectSystem=full", unit)
        # The settings of the update cache: whole folders, since a file is moved to its place from the one above.
        more = [line for line in unit if line.startswith("ReadWritePaths=-")][0].split("=", 1)[1].split()
        self.assertTrue({"-/etc/apt", "-/etc/dnf", "-/etc/yum.repos.d", "-/etc/zypp", "-/etc/pacman.d"} <= set(more))
        self.assertTrue(all(p.startswith("-/") for p in more), "a folder that is not there must not stop the service")

    @unittest.skipUnless(SH, "needs sh")
    def test_the_linux_installer_stops_before_the_token_is_used(self):
        start = rmm.generate_linux_installer_sh("http://192.0.2.1", "t").split('ARCH="$(uname -m)"')[0] + "echo GOES ON\n"
        for uid, systemctl, says in ((1000, True, "Run as root"), (0, False, "needs systemd"), (0, True, "GOES ON")):
            fakes = f"id() {{ echo {uid}; }}; command() {{ {'true' if systemctl else 'false'}; }}\n"
            out = subprocess.run([SH, "-c", fakes + start], capture_output=True, text=True, timeout=30)
            self.assertIn(says, out.stdout)
            self.assertEqual(out.returncode, 0 if says == "GOES ON" else 1)


if __name__ == "__main__":
    unittest.main()
