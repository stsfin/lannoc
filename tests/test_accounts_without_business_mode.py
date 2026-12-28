"""Accounts without Business Mode: kept in accounts.db of the data folder, beside the Admin PIN, with an email address to sign in
with, and moved when Business Mode goes on or off. On a real server, with made-up people."""
from __future__ import annotations

import json
import time
import unittest

import _paths  # noqa: F401
import business_mode as bm
from live_server import LiveServerCase

PW = "Synthetic-pass-1"


class LocalAccountTests(LiveServerCase):
    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()
        self.sm._update_settings_under_lock(lambda cur: cur.pop("businessMode", None))
        bm.forget_local_accounts()

    def as_user(self, tok: str, method: str, path: str, body=None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token=False, headers={"X-Z9-Token": tok} if tok else {})
        return st, json.loads(raw)

    def add(self, name: str, group: str = "Administrators", **more) -> tuple[int, dict]:
        groups = self.call("GET", "/api/v34/business/users")[1]["groups"]
        return self.call("POST", "/api/v34/business/users", {"username": name, "password": PW, "groupIds": [g["id"] for g in groups if g["name"] == group], **more})

    def login(self, name: str, pw: str = PW) -> tuple[int, dict]:
        return self.call("POST", "/api/v34/business/login", {"username": name, "password": pw}, token=False)

    def users(self) -> dict[str, dict]:
        return {u["username"]: u for u in self.call("GET", "/api/v34/business/users")[1]["users"]}

    def ways(self) -> dict:
        return self.call("GET", "/api/v37/security/require-login", token=False)[1]

    def database(self) -> str:
        return "sqlite://" + str(self.d / f"bm-{time.time_ns()}.db").replace("\\", "/")

    def business(self, dsn: str, on: bool = True) -> tuple[int, dict]:
        return self.call("POST", "/api/v34/business/config", {"dsn": dsn, "enabled": on})

    def test_nobody_has_an_account_at_first(self) -> None:
        (self.d / bm.LOCAL_FILE).unlink(missing_ok=True)
        self.assertEqual((self.ways()["accountsEnabled"], self.login("admin", "admin")[1]["error_key"]), (False, "signInErrWrong"))
        self.assertFalse((self.d / bm.LOCAL_FILE).exists(), "a stranger who tries a password makes no file")
        self.assertEqual(self.users(), {}, "no account named admin with a password that nobody knows")

    def test_an_account_signs_in_beside_the_pin(self) -> None:
        self.assertEqual(self.add("syn.ada", email="Ada@Example.com")[0], 200)
        ways = self.ways()
        self.assertEqual((ways["accountsEnabled"], ways["businessEnabled"], ways["pinEnabled"]), (True, False, True))
        self.assertTrue(self.call("GET", "/api/v34/business/config")[1]["config"]["accounts"])
        for typed in ("syn.ada", "ada@example.com", " ADA@example.com "):
            st, res = self.login(typed)
            self.assertEqual((st, res.get("user", {}).get("username")), (200, "syn.ada"), typed)
        tok = res["token"]
        me = self.as_user(tok, "GET", "/api/v90/account")[1]
        self.assertEqual((me["username"], me["email"], me["groups"]), ("syn.ada", "ada@example.com", ["Administrators"]))
        self.assertEqual(self.as_user(tok, "POST", "/api/v37/security/require-login", {"requireLogin": True})[0], 200)
        self.assertEqual(self.call("GET", "/api/settings")[0], 200, "the PIN goes on working")
        self.assertEqual(self.as_user(tok, "POST", "/api/v34/business/logout", {})[0], 200)
        self.assertEqual(self.as_user(tok, "GET", "/api/settings")[0], 401)

    def test_a_viewer_may_only_look(self) -> None:
        self.add("syn.boss")
        self.add("syn.guest", "Viewers")
        tok = self.login("syn.guest")[1]["token"]
        self.assertEqual(self.as_user(tok, "GET", "/topology.json")[0], 200)
        for path, body in (("/api/v37/security/require-login", {"requireLogin": False}), ("/api/v34/business/users", {"username": "syn.guest", "groupIds": [1]}),
                           ("/api/save-topology", {"nodes": [], "links": []}), ("/api/v34/business/config", {"enabled": True})):
            self.assertEqual(self.as_user(tok, "POST", path, body)[0], 403, path)
        self.assertEqual(self.as_user(tok, "GET", "/api/v34/business/users")[0], 403)
        self.assertEqual(self.as_user("lmb_made-up", "POST", "/api/v34/business/users", {"username": "syn.x"})[0], 401)

    def test_an_email_address_belongs_to_one_account(self) -> None:
        self.add("syn.ada", email="ada@example.com")
        self.assertEqual(self.add("syn.bo", email="ADA@example.com")[1]["error_key"], "bmErrEmailTaken")
        self.assertEqual(self.add("ada@example.com")[1]["error_key"], "bmErrNameTaken")
        self.assertEqual(self.add("syn.bo", email="not an address")[1]["error_key"], "bmErrEmailBad")
        self.assertEqual(self.add("syn.bo")[0], 200)
        self.assertEqual(self.add("syn.bo", email="syn.ada@example.com")[0], 200)
        self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": "syn.ada", "displayName": "Ada"})[0], 200)
        self.assertEqual(self.users()["syn.ada"]["email"], "ada@example.com", "what is not sent stays")

    def test_the_address_gives_no_second_row_of_tries(self) -> None:
        self.add("syn.ada", email="ada@example.com")
        answers = [self.login(("syn.ada", "ada@example.com")[i % 2], "wrong")[0] for i in range(12)]
        self.assertIn(429, answers[:7])

    def test_the_accounts_move_with_business_mode(self) -> None:
        self.add("syn.ada", email="ada@example.com")
        self.add("syn.bo", "Viewers")
        dsn = self.database()
        made = self.call("POST", "/api/v34/business/migrate", {"dsn": dsn})[1]
        self.assertNotIn("defaultPassword", made, "syn.ada is the administrator")
        st, res = self.business(dsn)
        self.assertEqual((st, res["otherPassword"]), (200, []), res)
        self.assertEqual({n: u["email"] for n, u in self.users().items()}, {"syn.ada": "ada@example.com", "syn.bo": ""})
        self.assertEqual(self.login("ada@example.com")[0], 200)
        with bm._open_accounts({}) as local:
            self.assertEqual(local.query("SELECT username FROM lanmap_users;"), [], "the old passwords are gone from the data folder")
        uid = self.users()["syn.bo"]["id"]
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": uid})[0], 200)
        self.assertEqual(self.business(dsn, on=False)[0], 200)
        self.assertEqual(list(self.users()), ["syn.ada"])
        self.assertIn("users:manage", self.login("syn.ada")[1]["user"]["permissions"])
        self.assertEqual(self.login("syn.bo")[0], 401)

    def test_an_account_of_the_database_is_not_replaced(self) -> None:
        dsn = self.database()
        first = self.call("POST", "/api/v34/business/migrate", {"dsn": dsn})[1]["defaultPassword"]
        self.add("admin")
        st, res = self.business(dsn)
        self.assertEqual((st, res["otherPassword"]), (200, ["admin"]))
        self.assertEqual((self.login("admin", first)[0], self.login("admin")[0]), (200, 401))

    def test_business_mode_can_be_turned_off_without_its_database(self) -> None:
        self.sm._update_settings_under_lock(lambda cur: cur.update(businessMode={"enabled": True, "dsn": "postgresql://syn@127.0.0.1:9/none"}))
        st, res = self.business("postgresql://syn@127.0.0.1:9/none", on=False)
        self.assertEqual((st, res["accountsLeft"], res["config"]["enabled"]), (200, True, False))
        self.assertEqual(self.users(), {})

    def test_a_damaged_file_leaves_the_pin(self) -> None:
        self.add("syn.ada")
        for f in self.d.glob(bm.LOCAL_FILE + "*"):
            f.unlink()
        (self.d / bm.LOCAL_FILE).write_bytes(b"not a database" * 100)
        try:
            self.assertEqual((self.ways()["pinEnabled"], self.login("syn.ada")[0]), (True, 500))
            self.assertEqual(self.call("POST", "/api/v37/security/require-login", {"requireLogin": True})[0], 200)
        finally:
            (self.d / bm.LOCAL_FILE).unlink()


if __name__ == "__main__":
    unittest.main()
