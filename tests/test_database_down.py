"""Business Mode without its database, on a server without an Admin PIN: an emergency code is the way back in."""
from __future__ import annotations

import socket
import unittest

import _paths  # noqa: F401
import business_mode as bm
from live_server import LiveServerCase
from z9_break_glass import issue_break_glass_token

NAME, PW = "ada", "Synthetic-pass-1"
LOGIN, CONFIG, USERS = "/api/v34/business/login", "/api/v34/business/config", "/api/v34/business/users"


class DatabaseDownTests(LiveServerCase):
    first = {"username": NAME, "password": PW, "pin": "synthetic-pin-1"}

    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()
        self.sm._update_settings_and_apply(lambda cur: cur.update(businessMode={}))
        bm.upsert_user({}, {"username": NAME, "password": PW, "isActive": True,
                            "groupIds": [int(g["id"]) for g in bm.list_users_and_groups({})["groups"] if g["name"] == "Administrators"]})
        # The accounts move into a database, and then nothing listens at its address any more.
        self.db = f"sqlite:///{(self.d / 'business.db').as_posix()}"
        self.token = self.call("POST", LOGIN, {"username": NAME, "password": PW}, token=False)[1]["token"]
        self.assertEqual(self.call("POST", "/api/v34/business/migrate", {"dsn": self.db})[0], 200)
        st, res = self.call("POST", CONFIG, {"enabled": True, "dsn": self.db})
        self.assertEqual(st, 200, res)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.dead = f"postgresql://z9:synthetic@127.0.0.1:{s.getsockname()[1]}/z9"
        self.sm._update_settings_and_apply(lambda cur: cur.update(businessMode={"enabled": True, "dsn": self.dead}))

    def code(self) -> dict:
        st, res = self.call("POST", "/api/auth/break-glass", {"token": issue_break_glass_token(self.d)["token"]}, token=False)
        self.assertEqual(st, 200, res)
        self.token = res["token"]
        return res

    def test_the_sign_in_says_what_to_do(self) -> None:
        st, res = self.call("POST", LOGIN, {"username": NAME, "password": PW}, token=False)
        self.assertEqual((st, res["error_key"]), (503, "signInErrDatabase"))
        self.assertNotIn("127.0.0.1", res["error"], "the address of the database is nobody's business")
        self.assertFalse(self.call("GET", "/api/auth/status", token=False)[1]["setupRequired"], "a database that is down opens no setup")

    def test_a_code_opens_the_settings_and_a_new_address_helps(self) -> None:
        self.assertTrue(self.code()["databaseDown"])
        st, res = self.call("GET", CONFIG)
        self.assertEqual((st, res["config"]["enabled"], "synthetic" in res["config"]["dsnMasked"]), (200, True, False))
        self.assertEqual(self.call("POST", CONFIG, {"dsn": self.dead})[0], 200, "the same address is no change")
        self.assertEqual(self.call("POST", CONFIG, {"dsn": self.dead + "2"})[0], 400, "another one that does not answer is refused")
        self.assertEqual(self.call("POST", CONFIG, {"dsn": self.db})[0], 200)
        self.assertEqual(self.call("POST", LOGIN, {"username": NAME, "password": PW}, token=False)[0], 200)
        self.assertFalse(self.code()["databaseDown"])

    def test_without_business_mode_a_new_account_is_made(self) -> None:
        self.code()
        st, res = self.call("POST", CONFIG, {"enabled": False})
        self.assertEqual((st, res["accountsLeft"]), (200, True))
        groups = self.call("GET", USERS)[1]["groups"]
        admins = [g["id"] for g in groups if g["name"] == "Administrators"]
        self.assertEqual(self.call("POST", USERS, {"username": "bea", "password": PW, "isActive": True, "groupIds": admins})[0], 200)
        st, res = self.call("POST", LOGIN, {"username": "bea", "password": PW}, token=False)
        self.assertEqual((st, res["user"]["groups"]), (200, ["Administrators"]))

    def test_whoever_signs_out_first_starts_with_the_setup_token(self) -> None:
        self.code()
        self.assertEqual(self.call("POST", CONFIG, {"enabled": False})[0], 200)
        self.sm._reopen_setup()  # as after a restart
        self.assertTrue(self.call("GET", "/api/auth/status", token=False)[1]["setupRequired"])
        tok = (self.d / "setup-token.txt").read_text(encoding="utf-8").strip()
        self.assertEqual(self.call("POST", "/api/auth/setup", {"setupToken": tok, **self.first}, token=False)[0], 200)


if __name__ == "__main__":
    unittest.main()
