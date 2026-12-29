"""Accounts without Business Mode in the backups and in the copy for a standby server. On a real server, with made-up people."""
from __future__ import annotations

import base64
import copy
import io
import json
import sqlite3
import unittest
import zipfile

import _paths  # noqa: F401
import business_mode as bm
import z9_backup_offsite as offsite
import z9_cloud_backup as cloud
from live_server import LiveServerCase

PW, NEW = "Synthetic-pass-1", "Synthetic-pass-2"


class AccountCopyTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
        self.sm._auth_throttle._state.clear()
        self.sm._update_settings_under_lock(lambda cur: cur.pop("businessMode", None))
        bm.forget_local_accounts()
        self.use_emergency_session()
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]
        self.save_map({"meta": {"version": 3}, "nodes": [{"id": "n1", "label": "Synthetic"}], "links": []})

    def add(self, name: str, group: str = "Administrators", pw: str = PW, **more) -> int:
        groups = self.call("GET", "/api/v34/business/users")[1]["groups"]
        return self.call("POST", "/api/v34/business/users", {"username": name, "password": pw, "groupIds": [g["id"] for g in groups if g["name"] == group], **more})[0]

    def login(self, name: str, pw: str = PW) -> tuple[int, str]:
        self.sm._auth_throttle._state.clear()
        st, res = self.call("POST", "/api/v34/business/login", {"username": name, "password": pw}, token=False)
        return st, res.get("token", "")

    def signed_in(self, tok: str) -> bool:
        return bm.get_session_user(self.sm._read_settings_file(), tok) is not None

    def names(self) -> list[str]:
        return [u["username"] for u in self.call("GET", "/api/v34/business/users")[1]["users"]]

    def ha(self, method: str, body: object = None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, "/api/v63/ha/sync-snapshot", body, headers={"X-Z9-StepUp-Token": self.step})
        return st, json.loads(raw)

    def test_the_standby_gets_the_accounts(self) -> None:
        self.add("syn.ada", email="ada@example.com")
        self.add("syn.bo", "Viewers")
        two = {"syn.ada": {"enabled": True, "secret": "SYNTHETICSECRET"}}
        self.sm._update_settings_under_lock(lambda cur: cur.update(businessMode={"totpUsers": two}))
        st, snap = self.ha("GET")
        self.assertEqual((st, sorted(u["username"] for u in snap["accounts"]["users"])), (200, ["syn.ada", "syn.bo"]))
        self.assertNotIn("accounts", snap["files"], "an older standby refuses files that it does not know")
        # what the standby had before
        self.sm._update_settings_under_lock(lambda cur: cur.pop("businessMode"))
        stays, bo = self.login("syn.ada")[1], self.login("syn.bo")[1]
        self.add("syn.bo", "Administrators", NEW)
        bo = self.login("syn.bo", NEW)[1]
        self.add("syn.old")
        old = self.login("syn.old")[1]
        st, res = self.ha("POST", snap)
        self.assertEqual((st, "accounts" in res["applied_files"]), (200, True), res)
        self.assertEqual([self.signed_in(t) for t in (stays, bo, old)], [True, False, False])
        self.assertEqual(sorted(self.names()), ["syn.ada", "syn.bo"])
        self.assertEqual((self.login("syn.bo")[0], self.login("syn.bo", NEW)[0]), (200, 401))
        self.assertNotIn("users:manage", bm.get_session_user({}, self.login("syn.bo")[1])["permissions"])
        self.assertEqual(self.sm._read_settings_file()["businessMode"]["totpUsers"], two)

    def test_a_changed_or_useless_copy_is_refused(self) -> None:
        self.add("syn.ada")
        snap = self.ha("GET")[1]
        changed, broken, nobody = (copy.deepcopy(snap) for _ in range(3))
        changed["accounts"]["users"][0]["groups"] = []
        broken["accounts"] = {"users": [{"username": "x"}]}
        nobody["accounts"]["users"][0]["is_active"] = False
        nobody["accounts_sha256"] = __import__("z9_airgap_bundle")._checksum(nobody["accounts"])
        for bad in (changed, broken, nobody):
            self.assertEqual(self.ha("POST", bad)[0], 400)
        self.assertEqual(self.login("syn.ada")[0], 200)

    def test_a_main_server_without_an_administrator_changes_nothing(self) -> None:
        self.assertNotIn("accounts", self.ha("GET")[1])
        self.add("syn.bo", "Viewers")
        self.assertNotIn("accounts", self.ha("GET")[1])

    def test_the_encrypted_offsite_backup(self) -> None:
        self.add("syn.ada")
        topo = self.sm.load_topology()
        self.assertNotIn("accounts", offsite.open_snapshot_archive(offsite.build_snapshot_archive(self.d, topo)[1], ""))
        blob = offsite.build_snapshot_archive(self.d, topo, "syn-phrase")[1]
        bm.forget_local_accounts()
        self.use_emergency_session()
        body = {"data": base64.b64encode(blob).decode(), "passphrase": "syn-phrase"}
        for want, more in (([], {}), (["syn.ada"], {"settings": True})):
            st, raw, _ = self.raw("POST", "/api/backups/offsite-restore", {**body, **more}, headers={"X-Z9-StepUp-Token": self.step})
            self.assertEqual((st, self.names()), (200, want), raw)
        self.assertEqual(self.login("syn.ada")[0], 200)

    def test_the_cloud_backup_has_the_file_without_sessions(self) -> None:
        self.assertEqual(bm.local_accounts_file(self.d / "nowhere"), b"")
        self.add("syn.ada")
        tok = self.login("syn.ada")[1]
        with zipfile.ZipFile(io.BytesIO(cloud.build_backup_bundle_zip(self.d)[1])) as zf:
            self.assertIn(bm.LOCAL_FILE, json.loads(zf.read("manifest.json"))["files"])
            out = self.d / "out.db"
            out.write_bytes(zf.read(bm.LOCAL_FILE))
        self.addCleanup(out.unlink)
        db = sqlite3.connect(out)
        try:
            self.assertEqual(db.execute("SELECT username FROM lanmap_users").fetchall(), [("syn.ada",)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lanmap_sessions").fetchone()[0], 0)
        finally:
            db.close()
        self.assertTrue(self.signed_in(tok), "the server itself forgets nobody")


if __name__ == "__main__":
    unittest.main()
