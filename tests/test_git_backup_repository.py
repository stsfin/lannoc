"""Git backup against a made-up Gitea, GitHub and GitLab: what is written, read and refused."""
import _paths  # noqa: F401
import base64
import copy
import hashlib
import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

import lannoc_git_backup as gb
from lannoc_common import KeyedError

TOPO = {"meta": {"version": 3}, "nodes": [{"id": "gw", "label": "Reititin ä", "ips": ["192.0.2.1"]}, {"id": "pc", "label": "PC"}], "links": []}


class FakeRepo:
    """Files per commit, behind the address layout of each service."""

    def __init__(self, provider, may_write=True):
        self.provider, self.may_write, self.commits, self.calls = provider, may_write, [{}], []

    def http(self, url, method="GET", headers=None, payload=None, verify_ssl=True, timeout=30):
        u = urllib.parse.urlsplit(url)
        self.calls.append((method, u.path))
        ref = urllib.parse.parse_qs(u.query).get("ref", ["main"])[0]
        files = self.commits[-1] if ref == "main" else self.commits[int(ref, 16)]
        if self.provider == "gitlab":
            if u.path.endswith("/repository/commits"):
                return self.save({a["file_path"]: base64.b64decode(a["content"]) for a in payload["actions"]}, {"id": True})
            path = urllib.parse.unquote(u.path.split("/repository/files/")[-1]) if "/files/" in u.path else None
        else:
            path = urllib.parse.unquote(u.path.split("/contents/")[1]) if "/contents/" in u.path else None
        if method == "DELETE":
            return (404 if self.may_write else 403), {"message": "token scope"}
        if path is None:
            return 200, {"full_name": "own/repo", "private": False, "default_branch": "main", "permissions": {"push": True}}
        if method != "GET":
            assert payload.get("sha", "") == (self.sha(files[path]) if path in files else ""), "an update names what it replaces"
            return self.save({path: base64.b64decode(payload["content"])}, {"commit": True})
        if path not in files:
            return 404, {"message": "not found"}
        if "raw" in (headers or {}).get("Accept", ""):
            return 200, json.loads(files[path])
        return 200, {"blob_id" if self.provider == "gitlab" else "sha": self.sha(files[path]), "content": base64.b64encode(files[path]).decode()}

    @staticmethod
    def sha(raw):
        return hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()

    def save(self, files, shape):
        self.commits.append({**self.commits[-1], **files})
        sha = f"{len(self.commits) - 1:040x}"
        return 201, {"id": sha} if "id" in shape else {"commit": {"sha": sha, "html_url": "http://git.example/c"}}


class GitBackupRepositoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_git_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def use(self, provider, **kw):
        repo = FakeRepo(provider, **kw)
        p = mock.patch.object(gb, "_http_json", repo.http)
        p.start()
        self.addCleanup(p.stop)
        saved = {}
        gb.save_git_backup_config(saved, {"provider": provider, "apiBase": "http://git.example", "repo": "own/repo", "token": "SYN", "pathPrefix": "z9"})
        return repo, saved

    def key(self, call, *args):
        with self.assertRaises(KeyedError) as e:
            call(*args)
        return e.exception.key

    def test_push_read_and_compare(self):
        for provider in ("gitea", "github", "gitlab"):
            with self.subTest(provider):
                repo, saved = self.use(provider)
                first = gb.push_git_backup(saved, TOPO, self.d)
                self.assertEqual(first["filesPushed"], ["z9/topology.json"])
                self.assertTrue(gb.push_git_backup(saved, TOPO, self.d)["unchanged"])
                self.assertEqual((len(repo.commits), len(saved["gitBackup"]["pushHistory"])), (2, 1), "no empty commit")
                now = copy.deepcopy(TOPO)
                now["nodes"][1]["label"] = "PC 2"
                now["nodes"].append({"id": "new", "label": "New"})
                gb.push_git_backup(saved, now, self.d)
                self.assertEqual(gb.fetch_git_topology_at_sha(saved, first["commitSha"]), TOPO)
                diff = gb.diff_git_backup_commit(saved, now, first["commitSha"])
                self.assertEqual((diff["addedSinceCommit"], diff["removedSinceCommit"], diff["changedNodes"]), (["New"], [], ["PC 2"]))

    def test_connection_test(self):
        _, saved = self.use("gitea")
        res = gb.test_git_backup(saved)
        self.assertEqual((res["private"], res["branchFound"]), (False, True))
        _, saved = self.use("gitea", may_write=False)
        self.assertEqual(self.key(gb.test_git_backup, saved), "gitErrReadOnly", "Gitea only tells the rights of the account")
        self.assertEqual(self.key(gb.test_git_backup, saved, {"apiBase": "http://other.example"}), "errSecretNewAddress")
        self.assertEqual(self.key(gb.test_git_backup, saved, {"repo": "just-a-name"}), "gitErrRepo")

    def test_refuses_what_is_no_map(self):
        repo, saved = self.use("gitea")
        repo.commits.append({"z9/topology.json": b'{"nodes": "all"}'})
        self.assertEqual(self.key(gb.fetch_git_topology_at_sha, saved, f"{1:040x}"), "gitErrNotMap")
        self.assertEqual(self.key(gb.fetch_git_topology_at_sha, saved, "main"), "gitErrCommit", "a commit, not a name")

    def test_failed_push_is_kept_for_the_card(self):
        _, saved = self.use("gitea")
        with mock.patch.object(gb, "_http_json", return_value=(500, {"message": "broken"})):
            self.assertEqual(self.key(gb.push_git_backup, saved, TOPO, self.d), "errServiceAnswer")
        self.assertEqual((saved["gitBackup"]["lastStatus"], saved["gitBackup"]["lastErrorKey"]), ("error", "errServiceAnswer"))


if __name__ == "__main__":
    unittest.main()
