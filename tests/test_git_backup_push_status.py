"""A Git backup push (the button and the auto-push after a topology save) writes back only its own status, so settings
saved while the push runs are kept, and a failed push keeps its error. Pushes are stubbed: nothing leaves the machine."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_git_backup as gb
import lannoc_router


class FakeHttp:
    def __init__(self, body=None):
        self.sent = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        return self._body


def settings():
    return {"theme": "dark", "gitBackup": {"enabled": True, "provider": "gitea", "repo": "syn/backup", "branch": "main",
                                           "token": "SYN-GIT", "lastStatus": None}}


class PushStatusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_gitpush_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = settings()

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            return res
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "load_topology": lambda: {"nodes": []}})
        self.router.add(gb)

    def push(self):
        http = FakeHttp({})
        self.router.dispatch(http, "POST", "/api/v36/git-backup/push", {})
        return http.sent[-1]

    def edit_meanwhile(self):
        """Someone saves other settings while the push runs."""
        self.saved = {**self.saved, "theme": "light", "gitBackup": {**self.saved["gitBackup"], "branch": "backups", "token": "SYN-NEW"}}

    def test_settings_saved_during_the_push_are_kept(self):
        def fake_push(cur, topo, data_dir, reason=""):
            self.edit_meanwhile()
            cur["gitBackup"] = {**cur["gitBackup"], "lastStatus": "ok", "lastCommitSha": "abc123", "lastPushAt": "2027-01-01T00:00:00Z", "pushHistory": [{"sha": "abc123"}]}
            return {"ok": True, "sha": "abc123"}
        with mock.patch.object(gb, "push_git_backup", side_effect=fake_push):
            st, res = self.push()
        g = self.saved["gitBackup"]
        self.assertEqual(st, 200)
        self.assertEqual((self.saved["theme"], g["branch"], g["token"]), ("light", "backups", "SYN-NEW"), "the old copy no longer overwrites them")
        self.assertEqual((g["lastStatus"], g["lastCommitSha"], g["pushHistory"]), ("ok", "abc123", [{"sha": "abc123"}]))
        self.assertEqual(res["config"]["branch"], "backups", "the reply shows the settings as they are now")
        self.assertNotIn("SYN-NEW", str(res))

    def test_a_failed_push_keeps_its_error(self):
        def failing(cur, topo, data_dir, reason=""):
            self.edit_meanwhile()
            cur["gitBackup"] = {**cur["gitBackup"], "lastStatus": "error", "lastError": "401 Unauthorized"}
            raise RuntimeError("401 Unauthorized")
        with mock.patch.object(gb, "push_git_backup", side_effect=failing):
            st, res = self.push()
        self.assertEqual((st, res["error"]), (400, "401 Unauthorized"))
        g = self.saved["gitBackup"]
        self.assertEqual((g["lastStatus"], g["lastError"], g["branch"], self.saved["theme"]), ("error", "401 Unauthorized", "backups", "light"))

    def test_apply_push_status_copies_only_status(self):
        now = {"gitBackup": {"repo": "new/repo", "token": "T2"}}
        pushed = {"gitBackup": {"repo": "old/repo", "token": "T1", "lastStatus": "ok", "lastError": None}}
        self.assertEqual(gb.apply_push_status(now, pushed)["gitBackup"], {"repo": "new/repo", "token": "T2", "lastStatus": "ok", "lastError": None})
        self.assertEqual(gb.apply_push_status({}, {})["gitBackup"], {})


class AutoPushTests(unittest.TestCase):
    def setUp(self):
        self.saved = settings()
        self.saved["gitBackup"]["autoPushOnSave"] = True
        prev = gb._LAST_AUTO_PUSH_TS
        self.addCleanup(setattr, gb, "_LAST_AUTO_PUSH_TS", prev)
        gb._LAST_AUTO_PUSH_TS = 0.0
        self.saver = mock.Mock()

    def run_auto(self, push_side_effect):
        def update(mut):
            cur = dict(self.saved)
            mut(cur)
            self.saved = cur

        class Sync:
            def __init__(self, target, **kw):
                self.target = target

            def start(self):
                self.target()
        with mock.patch.object(gb, "push_git_backup", side_effect=push_side_effect), mock.patch.object(gb.threading, "Thread", Sync):
            gb.maybe_schedule_auto_push(lambda: dict(self.saved), self.saver, {"nodes": []}, Path("."), settings_updater=update)

    def test_auto_push_keeps_settings_saved_meanwhile(self):
        def fake_push(cur, topo, data_dir, reason=""):
            self.saved = {**self.saved, "theme": "light"}
            cur["gitBackup"] = {**cur["gitBackup"], "lastStatus": "ok", "lastCommitSha": "def456"}
            return {"ok": True}
        self.run_auto(fake_push)
        self.assertEqual((self.saved["theme"], self.saved["gitBackup"]["lastCommitSha"]), ("light", "def456"))
        self.saver.assert_not_called()

    def test_auto_push_error_is_saved(self):
        def failing(cur, topo, data_dir, reason=""):
            cur["gitBackup"] = {**cur["gitBackup"], "lastStatus": "error", "lastError": "timed out"}
            raise TimeoutError("timed out")
        self.run_auto(failing)
        self.assertEqual((self.saved["gitBackup"]["lastStatus"], self.saved["gitBackup"]["lastError"]), ("error", "timed out"))


if __name__ == "__main__":
    unittest.main()
