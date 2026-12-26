"""Live HTTP tests for Git-backed library of flows, compliance and rules."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_git_library
import lannoc_rmm_agent as rmm
from lannoc_config_rules import delete_compliance_rule, get_config_compliance_state, upsert_compliance_rule
from live_server import LiveServerCase

SECRET = "ghp_synthetic_token_777"


@unittest.skipUnless(shutil.which("git"), "git binary is required")
class TestGitLibraryHttp(LiveServerCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_gitlib_src_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self._git("init", "-b", "main")
        self.flow = {"id": "flow_git_heal", "name": "Git Auto Heal", "enabled": True, "edges": [],
                     "nodes": [{"id": "n1", "type": "trigger_offline", "label": "Offline", "cfg": {}}]}
        self.rule = {"id": "cmp-git-ssh", "name": "Git SSH Policy", "required_lines": ["ssh"], "forbidden_lines": ["telnet"]}
        self._put("flows/auto_heal.json", self.flow)
        self._put("rules/ssh_only.json", self.rule)
        self._commit()
        st, res = self.call("POST", "/api/automation/git-library/save", {"name": "Team Library", "repo_url": self.root.resolve().as_uri(), "token": SECRET})
        self.assertEqual((st, res["repo"]["token"], res["repo"]["has_token"]), (200, "********", True), res)
        self.rid = res["repo"]["id"]
        self.addCleanup(self._clean)

    def _clean(self) -> None:
        self.call("POST", "/api/automation/git-library/delete", {"id": self.rid})
        self.call("POST", "/api/v41/flows/delete", {"id": "flow_git_heal"})
        delete_compliance_rule(self.d, "cmp-git-ssh")

    def _git(self, *args: str) -> None:
        subprocess.run(["git", "-c", "user.email=ci@example.com", "-c", "user.name=CI", *args], cwd=str(self.root), check=True, capture_output=True)

    def _put(self, name: str, obj: object) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding="utf-8")

    def _commit(self) -> None:
        self._git("add", ".")
        self._git("commit", "-m", "library")

    def _sync(self, dry: bool = False) -> dict:
        headers = None if dry else {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}
        st, res = self.call("POST", "/api/automation/git-library/sync", {"id": self.rid, "dry_run": dry}, headers=headers)
        self.assertEqual(st, 200, res)
        return res

    def _flow(self) -> dict | None:
        return next((f for f in self.call("GET", "/api/v41/flows")[1]["flows"] if f["id"] == "flow_git_heal"), None)

    def test_preview_changes_nothing_and_sync_asks_for_a_confirmation(self) -> None:
        res = self._sync(dry=True)
        self.assertEqual((res["summary"], res["names"]["flows"]), ({"flows": 1, "rules": 1}, ["Git Auto Heal"]))
        self.assertIsNone(self._flow())
        self.assertEqual(self.call("POST", "/api/automation/git-library/sync", {"id": self.rid})[0], 403)
        self.assertIsNone(self._flow())

    def test_new_and_changed_flows_are_off_until_seen(self) -> None:
        self._sync()
        flow = self._flow()
        self.assertFalse(flow["enabled"])
        self.call("POST", "/api/v41/flows", {**flow, "enabled": True})
        self.assertEqual(self._sync()["turned_off"], [])  # nothing new in the repository: it stays on
        self.assertTrue(self._flow()["enabled"])
        self.flow["nodes"][0]["cfg"] = {"script": "changed by somebody else"}
        self._put("flows/auto_heal.json", self.flow)
        self._commit()
        self.assertEqual(self._sync()["turned_off"], ["Git Auto Heal"])
        self.assertEqual((self._flow()["enabled"], self._flow()["nodes"][0]["cfg"]["script"]), (False, "changed by somebody else"))

    def test_own_flows_and_rules_stay(self) -> None:
        own = {**self.flow, "name": "My own", "nodes": [{"id": "x", "type": "trigger_manual", "cfg": {}}]}
        self.call("POST", "/api/v41/flows", own)
        upsert_compliance_rule(self.d, {**self.rule, "name": "My rule"})
        res = self._sync()
        self.assertEqual((sorted(res["skipped"]), res["summary"]), (["Git Auto Heal", "Git SSH Policy"], {"flows": 0, "rules": 0}))
        self.assertEqual((self._flow()["name"], self._flow()["enabled"]), ("My own", True))
        rules = {r["id"]: r["name"] for r in get_config_compliance_state(self.d)["rules"]}
        self.assertEqual(rules["cmp-git-ssh"], "My rule")

    def test_token_and_links_stay_inside(self) -> None:
        self.assertNotIn(SECRET, json.dumps(self.call("GET", "/api/automation/git-library")[1]))
        self.assertNotIn(SECRET, (self.d / "git_library_v1.json").read_text(encoding="utf-8"))
        seen: list = []
        real = subprocess.run

        def spy(cmd, **kw):  # noqa: ANN001, ANN202
            seen.append((cmd, kw.get("env") or {}))
            return subprocess.CompletedProcess(cmd, 128, "", f"fatal: {SECRET} refused")

        self.call("POST", "/api/automation/git-library/save", {"id": self.rid, "repo_url": "https://git.example/z9.git"})  # no token sent: the saved one stays
        with mock.patch.object(lannoc_git_library.subprocess, "run", spy):
            st, res = self.call("POST", "/api/automation/git-library/sync", {"id": self.rid, "dry_run": True})
        self.assertIs(subprocess.run, real)
        self.assertEqual((st, res["error_key"]), (400, "gitLibErrClone"))
        self.assertNotIn(SECRET, json.dumps(res))
        cmd, env = seen[0]
        basic = base64.b64encode(f"x-access-token:{SECRET}".encode()).decode()
        self.assertNotIn(basic, " ".join(cmd))
        self.assertIn(basic, env["GIT_CONFIG_VALUE_0"])
        # A link in the repository is checked out as a small text file
        self._git("update-index", "--add", "--cacheinfo", "120000," + real(["git", "hash-object", "-w", "--stdin"], input=str(self.d / "settings.json").encode(),
                  cwd=str(self.root), capture_output=True, check=True).stdout.decode().strip() + ",flows/link.json")
        self._git("commit", "-m", "link")
        self.call("POST", "/api/automation/git-library/save", {"id": self.rid, "repo_url": self.root.resolve().as_uri()})
        self.assertEqual(self._sync(dry=True)["summary"]["flows"], 1)

    def test_refusals_can_be_translated(self) -> None:
        for body, key in (({"repo_url": "ext::sh -c id"}, "gitLibErrUrl"), ({"repo_url": "https://me:pw@git.example/x.git"}, "gitLibErrUrl"),
                          ({"repo_url": "https://git.example/x.git", "branch": "--upload-pack=x"}, "gitLibErrBranch")):
            self.assertEqual(self.call("POST", "/api/automation/git-library/save", body)[1]["error_key"], key)
        self.assertEqual(self.call("POST", "/api/automation/git-library/sync", {"id": "gone", "dry_run": True})[1]["error_key"], "v63ErrGone")


if __name__ == "__main__":
    unittest.main()
