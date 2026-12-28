"""The first setup of a server makes the account of its administrator, and a server without an Admin PIN is as closed as one with it."""
from __future__ import annotations

import json
import unittest

import _paths  # noqa: F401
import business_mode as bm
from live_server import LiveServerCase
from z9_break_glass import issue_break_glass_token

NAME, PW, PIN = "ada", "Synthetic-pass-1", "synthetic-pin-1"
FIRST = {"username": NAME, "password": PW, "pin": PIN}


class _Case(LiveServerCase):
    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()

    def as_(self, tok: str, method: str, path: str, body=None, cookie: str = "") -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token=False, headers={**({"X-Z9-Token": tok} if tok else {}), **({"Cookie": cookie} if cookie else {})})
        return st, json.loads(raw)

    def login(self, name: str = NAME, pw: str = PW) -> tuple[str, str]:
        """(session, the cookie of a browser that knows the account from now on)"""
        st, raw, hdr = self.raw("POST", "/api/v34/business/login", {"username": name, "password": pw}, token=False)
        self.assertEqual(st, 200, raw)
        return json.loads(raw)["token"], next((c.split(";")[0] for c in hdr.get_all("Set-Cookie") or [] if c.startswith("z9_browser=")), "")

    def setup_token(self) -> str:
        return (self.d / "setup-token.txt").read_text(encoding="utf-8").strip()


class NewServerTests(_Case):
    first = None

    def test_the_token_makes_one_administrator(self) -> None:
        self.assertEqual(self.as_("", "GET", "/api/auth/status")[1]["setupRequired"], True)
        for path in ("/api/topology", "/api/settings", "/api/v37/security/require-login"):
            self.assertEqual(self.as_("", "GET", path)[0], 401, path)
        tok = self.setup_token()
        for change, want, key in (({"setupToken": "wrong"}, 401, "authSetupTokenInvalid"), ({"username": " "}, 400, "bmErrNeedName"),
                                  ({"password": "short"}, 400, "acctPasswordShort"), ({"pin": "1"}, 400, "pinErrShort"), ({"pin": " 1234567"}, 400, "pinErrBad")):
            st, res = self.as_("", "POST", "/api/auth/setup", {"setupToken": tok, **FIRST, **change})
            self.assertEqual((st, res["error_key"]), (want, key), change)
        self.assertTrue(self.as_("", "GET", "/api/auth/status")[1]["setupRequired"], "a refused setup changes nothing")

        st, raw, hdr = self.raw("POST", "/api/auth/setup", {"setupToken": tok, **FIRST}, token=False)
        res = json.loads(raw)
        self.assertEqual((st, res["user"]["username"], res["user"]["groups"]), (200, NAME, ["Administrators"]))
        self.assertTrue(any(c.startswith("z9_browser=") for c in hdr.get_all("Set-Cookie") or []), "the PIN works in this browser")
        self.assertFalse((self.d / "setup-token.txt").exists())
        self.assertEqual(self.as_("", "POST", "/api/auth/setup", {"setupToken": tok, **FIRST, "username": "eve"})[0], 409)
        self.assertEqual(self.as_("", "POST", "/api/auth/setup", {"setupToken": tok, "newPin": "another-pin-1"})[0], 409)
        st, now = self.as_(res["token"], "GET", "/api/auth/status")
        self.assertEqual((now["setupRequired"], now["pinEnabled"], now["unlocked"]), (False, False, True))
        self.assertNotIn(PW, (self.d / "account_pins.json").read_text(encoding="utf-8"))
        self.assertEqual(bm.list_users_and_groups({})["users"][0]["username"], NAME)

        self.sm._reopen_setup()  # as after a restart
        self.assertFalse(self.sm._setup_required())


class ServerWithoutAdminPinTests(_Case):
    first = FIRST

    def viewer(self) -> str:
        groups = {g["name"]: g["id"] for g in self.call("GET", "/api/v34/business/users")[1]["groups"]}
        self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": "vera", "password": PW, "groupIds": [groups["Viewers"]]})[0], 200)
        return self.login("vera")[0]

    def test_nobody_gets_in_without_an_account(self) -> None:
        self.addCleanup(self.call, "POST", "/api/v37/security/require-login", {"requireLogin": True})
        self.assertEqual(self.call("POST", "/api/v37/security/require-login", {"requireLogin": False})[0], 200)
        viewer = self.viewer()
        for path, body in (("/api/settings", {"scanInterval": 60}), ("/api/save-topology", {"nodes": [], "links": []}), ("/api/auth/api-key", {})):
            self.assertIn(self.as_("", "POST", path, body)[0], (401, 403), path)
            self.assertIn(self.as_(viewer, "POST", path, body)[0], (401, 403), path)
        body = {"ip": "192.0.2.1", "mode": "ports", "savePorts": True}
        self.assertEqual((self.as_("", "POST", "/api/diagnostics", body)[0], self.as_(viewer, "POST", "/api/diagnostics", body)[0]), (401, 403))
        self.assertFalse(self.as_("", "GET", "/api/auth/status")[1]["unlocked"])
        st, res = self.call("POST", "/api/auth/api-key", {})
        self.assertEqual((st, res["hasApiKey"]), (200, True))

    def test_there_is_no_admin_pin(self) -> None:
        for path, body in (("/api/auth/unlock", {"pin": PIN}), ("/api/auth/set-pin", {"newPin": "another-pin-1"})):
            st, res = self.call("POST", path, body)
            self.assertEqual((st, res["error_key"]), (401, "authNoPin"), path)
        from z9_settings_bundle import put_settings_back
        cur = {"security": {"requireLogin": True}}
        put_settings_back(cur, {"security": {"pinHash": "of-another-server", "requireLogin": True}})
        self.assertNotIn("pinHash", cur["security"])

    def test_confirming_with_the_own_pin_or_the_password(self) -> None:
        way, ask = "/api/v56/rmm-agent/step-up/methods", "/api/v56/rmm-agent/step-up"
        token, browser = self.login()
        res = self.as_(token, "GET", way, cookie=browser)[1]
        self.assertEqual((res["required"], res["pin"], res["own_pin"], res["password"]), (True, True, True, False))
        self.assertEqual(self.as_(token, "POST", ask, {"pin": PIN}, cookie=browser)[0], 200)
        self.assertNotEqual(self.as_(token, "POST", ask, {"pin": PW}, cookie=browser)[0], 200)
        res = self.as_(token, "GET", way)[1]  # a browser that does not know the account
        self.assertEqual((res["pin"], res["own_pin"], res["password"]), (True, False, True))
        self.assertNotEqual(self.as_(token, "POST", ask, {"pin": PIN})[0], 200)
        self.assertEqual(self.as_(token, "POST", ask, {"pin": PW})[1]["ok"], True)
        guesses = [self.as_(token, "POST", ask, {"pin": f"guess-{i}"})[1].get("error_key") for i in range(9)]
        self.assertIn("authTooManyAttempts", guesses)

    def test_a_forgotten_password_of_the_only_administrator(self) -> None:
        code = issue_break_glass_token(self.d)["token"]
        st, res = self.as_("", "POST", "/api/auth/break-glass", {"token": code})
        self.assertEqual(st, 200)
        way = self.as_(res["token"], "GET", "/api/v56/rmm-agent/step-up/methods")[1]
        self.assertEqual((way["required"], way["pin"]), (True, False))
        self.assertEqual(self.as_(res["token"], "POST", "/api/v56/rmm-agent/step-up", {"pin": "x"})[1]["error_key"], "stepUpNoWay")
        st, _ = self.as_(res["token"], "POST", "/api/v34/business/users", {"username": NAME, "password": PW + "-new"})
        self.assertEqual(st, 200)
        type(self).token = self.login(pw=PW + "-new")[0]
        self.assertEqual(self.call("POST", "/api/v34/business/users", {"username": NAME, "password": PW})[0], 200)

    def test_accounts_that_cannot_be_read_do_not_open_the_setup(self) -> None:
        file = self.d / "accounts.db"
        self.addCleanup(self.sm._reopen_setup)
        self.sm._reopen_setup()
        real, bm._open_accounts = bm._open_accounts, lambda saved: (_ for _ in ()).throw(bm.sqlite3.DatabaseError("synthetic"))
        try:
            self.assertTrue(file.is_file())
            self.assertFalse(self.sm._setup_required())
        finally:
            bm._open_accounts = real


class FactoryResetTests(_Case):
    first = FIRST

    def test_the_reset_starts_with_the_token_again(self) -> None:
        token, browser = self.login()
        st, res = self.as_(token, "POST", "/api/onboarding/reset", {})
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        proof = self.as_(token, "POST", "/api/v56/rmm-agent/step-up", {"pin": PIN}, cookie=browser)[1]["step_up_token"]
        self.assertEqual(self.as_(token, "POST", "/api/onboarding/reset", {"step_up_token": proof})[0], 200)
        self.assertTrue(self.as_("", "GET", "/api/auth/status")[1]["setupRequired"])
        self.assertEqual(self.as_(token, "GET", "/api/settings")[0], 401)
        self.assertEqual(json.loads((self.d / "account_pins.json").read_text(encoding="utf-8")), {})
        st, _ = self.as_("", "POST", "/api/auth/setup", {"setupToken": self.setup_token(), **FIRST, "password": PW + "-2"})
        self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main()
