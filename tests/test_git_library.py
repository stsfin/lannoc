"""Live HTTP tests for Git-backed library of flows, compliance rules, and ComStore components."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import lannoc_rmm_agent as rmm
from live_server import LiveServerCase


@unittest.skipUnless(shutil.which("git"), "git binary is required")
class TestGitLibraryHttp(LiveServerCase):
    def _step_up(self) -> dict[str, str]:
        return {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def _create_local_repo(self, root: Path) -> str:
        (root / "flows").mkdir(parents=True)
        (root / "rules").mkdir(parents=True)
        (root / "comstore").mkdir(parents=True)
        (root / "flows" / "auto_heal.json").write_text(json.dumps({
            "id": "flow_git_heal",
            "name": "Git Auto Heal",
            "enabled": True,  # must be imported as enabled=False by default!
            "nodes": [{"id": "n1", "type": "trigger_offline", "label": "Offline", "cfg": {}}],
            "edges": [],
        }), encoding="utf-8")
        (root / "rules" / "ssh_only.json").write_text(json.dumps({
            "id": "cmp-git-ssh",
            "name": "Git SSH Policy",
            "required_lines": ["ssh"],
            "forbidden_lines": ["telnet"],
        }), encoding="utf-8")
        (root / "comstore" / "custom_app.json").write_text(json.dumps({
            "id": "cs-git-demo",
            "name": "Git Demo Tool",
            "kind": "app",
            "os": ["linux"],
            "apt": "htop",
        }), encoding="utf-8")
        for cmd in (
            ["git", "init", "-b", "main"],
            ["git", "config", "user.email", "ci@example.com"],
            ["git", "config", "user.name", "CI"],
            ["git", "add", "."],
            ["git", "commit", "-m", "initial library"],
        ):
            subprocess.run(cmd, cwd=str(root), check=True, capture_output=True)
        return root.resolve().as_uri()

    def test_subscribe_preview_sync_idempotency_and_delete(self) -> None:
        with tempfile.TemporaryDirectory(prefix="z9_gitlib_src_") as src_tmp:
            repo_url = self._create_local_repo(Path(src_tmp))
            secret_tok = "ghp_super_secret_token_never_leak_777"

            # 1. Save subscription with secret token -> redacted on read
            st_s, res_s = self.call("POST", "/api/automation/git-library/save", {
                "name": "Team Library",
                "repo_url": repo_url,
                "branch": "main",
                "token": secret_tok,
            })
            self.assertEqual(st_s, 200, res_s)
            rid = res_s["repo"]["id"]
            self.assertEqual(res_s["repo"]["token"], "********")
            self.assertTrue(res_s["repo"]["has_token"])

            st_l, res_l = self.call("GET", "/api/automation/git-library")
            self.assertEqual(st_l, 200, res_l)
            self.assertNotIn(secret_tok, json.dumps(res_l))

            # 2. Preview (dry_run=True) works without Step-Up
            st_p, res_p = self.call("POST", "/api/automation/git-library/sync", {
                "id": rid,
                "dry_run": True,
            })
            self.assertEqual(st_p, 200, res_p)
            self.assertTrue(res_p["dry_run"])
            self.assertEqual(res_p["summary"]["flows"], 1)
            self.assertEqual(res_p["summary"]["rules"], 1)
            self.assertEqual(res_p["summary"]["comstore"], 1)

            # 3. Live sync without Step-Up -> 403
            st_no, _ = self.call("POST", "/api/automation/git-library/sync", {"id": rid, "dry_run": False})
            self.assertEqual(st_no, 403)

            # 4. Live sync with Step-Up -> imports flows (disabled!), rules, and comstore
            st_go, res_go = self.call(
                "POST",
                "/api/automation/git-library/sync",
                {"id": rid, "dry_run": False},
                headers=self._step_up(),
            )
            self.assertEqual(st_go, 200, res_go)
            self.assertTrue(res_go["commit"])

            # Verify imported flow exists and starts disabled
            st_fl, res_fl = self.call("GET", "/api/v41/flows")
            self.assertEqual(st_fl, 200)
            fl = next((f for f in res_fl["flows"] if f.get("id") == "flow_git_heal"), None)
            self.assertIsNotNone(fl)
            self.assertFalse(fl["enabled"])

            # 5. Re-sync is idempotent (no duplicate flows/comstore)
            st_go2, _ = self.call(
                "POST",
                "/api/automation/git-library/sync",
                {"id": rid, "dry_run": False},
                headers=self._step_up(),
            )
            self.assertEqual(st_go2, 200)
            st_fl2, res_fl2 = self.call("GET", "/api/v41/flows")
            self.assertEqual(sum(1 for f in res_fl2["flows"] if f.get("id") == "flow_git_heal"), 1)

            # 6. Delete subscription
            st_d, res_d = self.call("POST", "/api/automation/git-library/delete", {"id": rid})
            self.assertEqual(st_d, 200, res_d)
            self.assertEqual(res_d["deleted"], rid)


if __name__ == "__main__":
    unittest.main()
