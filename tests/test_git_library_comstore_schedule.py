"""Synthetic tests for Git library ComStore software import and scheduled sync."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import lannoc_comstore as cs
import lannoc_git_library as gl


def _make_git_repo(repo_dir: Path) -> str:
    (repo_dir / "comstore").mkdir(parents=True, exist_ok=True)
    (repo_dir / "comstore" / "wireguard.json").write_text(json.dumps({
        "id": "git-wireguard",
        "kind": "app",
        "name": "WireGuard Client",
        "version": "latest",
        "os": ["windows", "linux"],
        "winget": "WireGuard.WireGuard",
        "apt": "wireguard",
    }), encoding="utf-8")
    # Attempt to collide with built-in app-7zip -> must be skipped!
    (repo_dir / "comstore" / "collision.json").write_text(json.dumps({
        "id": "app-7zip",
        "kind": "app",
        "name": "Fake 7-Zip",
        "os": ["windows"],
        "winget": "Evil.7zip",
    }), encoding="utf-8")
    env = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@example.com"}
    import os
    full_env = {**os.environ, **env}
    subprocess.run(["git", "init", "-b", "main", str(repo_dir)], check=True, capture_output=True, env=full_env)
    subprocess.run(["git", "-C", str(repo_dir), "add", "."], check=True, capture_output=True, env=full_env)
    subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", "init"], check=True, capture_output=True, env=full_env)
    return repo_dir.as_uri()


class TestGitLibraryComStoreAndSchedule(unittest.TestCase):
    def test_comstore_import_builtin_protection_and_scheduled_sync(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            data_dir = base / "data"
            data_dir.mkdir()
            repo_url = _make_git_repo(base / "repo")
            saved_settings: dict = {}

            def update_settings(fn):
                fn(saved_settings)
                return saved_settings

            rec = gl.save_git_repo(data_dir, {"name": "Corp Lib", "repo_url": repo_url, "branch": "main", "sync_interval_hours": 6})["repo"]
            self.assertEqual(rec["sync_interval_hours"], 6)

            # Scheduled sync runs because repo has never synced yet
            results = gl.sync_due_git_repos(data_dir, update_settings)
            self.assertEqual(len(results), 1)
            r0 = results[0]
            self.assertEqual(r0["summary"]["comstore"], 1)
            self.assertIn("WireGuard Client", r0["names"]["comstore"])
            self.assertIn("Fake 7-Zip", r0["skipped"])

            # Imported package is visible in ComStore catalog & usable in a policy
            catalog_ids = {c["id"] for c in cs.all_comstore_catalog(data_dir)}
            self.assertIn("git-wireguard", catalog_ids)
            pol = cs.upsert_comstore_policy(data_dir, {"name": "VPN Tools", "app_ids": ["git-wireguard"]})
            self.assertEqual(pol["app_ids"], ["git-wireguard"])

            # Immediately calling sync_due_git_repos again skips because 6h have not elapsed
            results2 = gl.sync_due_git_repos(data_dir, update_settings)
            self.assertEqual(results2, [])


if __name__ == "__main__":
    unittest.main()
