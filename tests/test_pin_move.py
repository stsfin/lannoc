"""A server with an Admin PIN moves to accounts: once with the PIN, safely when it stops halfway, and never without a backup."""
from __future__ import annotations

import io
import json
import sqlite3
import unittest
import zipfile
from unittest import mock

import _paths  # noqa: F401
import business_mode as bm
import z9_android_companion as companion
import z9_pin_move as move
import z9_stepup_policy as passkeys
import z9_webpush as browsers
from live_server import LiveServerCase
from z9_break_glass import issue_break_glass_token
from z9_common import write_json

OLD, NAME, PW, PIN = "live-test-pin-1", "ada", "Synthetic-pass-1", "synthetic-pin-1"
FIRST = {"username": NAME, "password": PW, "pin": PIN}
SETUP, LOGIN, UNLOCK = "/api/auth/setup", "/api/v34/business/login", "/api/auth/unlock"


class MoveTests(LiveServerCase):
    def setUp(self) -> None:
        """An older server just after its update: a PIN, and no accounts."""
        self.sm._auth_throttle._state.clear()
        bm.forget_all_accounts(mock.Mock(settings=lambda: {}, data_dir=self.d))
        self.sm._update_settings_and_apply(lambda cur: cur.update(security={**(cur.get("security") or {}), "pinHash": self.sm._auth.hash_pin(OLD)}))
        self.sm._reopen_setup()
        for old in (self.d / "backups").glob("before-accounts-*"):
            old.unlink()
        self.token = self.sm._auth.issue_token()  # somebody is still signed in with the PIN

    def open_(self, method: str, path: str, body=None) -> tuple[int, dict]:
        return self.call(method, path, body, token=False)

    def pin_left(self) -> bool:
        return "pinHash" in (json.loads((self.d / "settings.json").read_text(encoding="utf-8")).get("security") or {})

    def backups(self) -> list[zipfile.ZipFile]:
        return [zipfile.ZipFile(io.BytesIO(p.read_bytes())) for p in sorted((self.d / "backups").glob("before-accounts-*.zip"))]

    def test_the_old_pin_makes_the_first_account_and_is_gone(self) -> None:
        (self.d / "z9.log").write_text("synthetic", encoding="utf-8")
        db = sqlite3.connect(self.d / "synthetic.db")
        db.execute("CREATE TABLE IF NOT EXISTS t (a)")
        db.commit()
        db.close()
        other = self.d / "workspaces" / "syn-client" / "settings.json"
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text(json.dumps({"security": {"pinHash": "old", "requireLogin": True}, "asus": {"host": "192.0.2.1"}}), encoding="utf-8")

        self.assertTrue(self.open_("GET", "/api/auth/status")[1]["moveRequired"])
        self.assertTrue(self.open_("GET", "/api/v37/security/require-login")[1]["moveRequired"])
        st, res = self.open_("POST", UNLOCK, {"pin": OLD})
        self.assertEqual((st, res["error_key"], "token" in res), (409, "authMoveNeeded", False))
        for body, want, key in (({**FIRST}, 401, "invalidPin"), ({**FIRST, "currentPin": "wrong-pin"}, 401, "invalidPin"), ({**FIRST, "currentPin": [OLD]}, 401, "invalidPin"),
                                ({**FIRST, "currentPin": OLD, "password": "short"}, 400, "acctPasswordShort"), ({**FIRST, "currentPin": OLD, "username": ""}, 400, "bmErrNeedName")):
            st, res = self.open_("POST", SETUP, body)
            self.assertEqual((st, res["error_key"]), (want, key), body)
        self.assertEqual((self.backups(), self.pin_left(), bm.has_administrator({})), ([], True, False), "a refusal changes nothing")

        st, res = self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})
        self.assertEqual((st, res["user"]["username"], res["user"]["groups"]), (200, NAME, ["Administrators"]))
        self.assertFalse(self.pin_left())
        self.assertEqual(json.loads(other.read_text(encoding="utf-8")), {"security": {"requireLogin": True}, "asus": {"host": "192.0.2.1"}})
        self.assertEqual(self.call("GET", "/api/settings", token=False, headers={"X-Z9-Token": self.token})[0], 401, "sessions of the PIN end")
        self.assertEqual(self.call("GET", "/api/settings", token=False, headers={"X-Z9-Token": res["token"]})[0], 200)
        self.assertEqual(self.open_("POST", UNLOCK, {"pin": OLD})[1]["error_key"], "authNoPin")
        now = self.open_("GET", "/api/auth/status")[1]
        self.assertEqual((now["moveRequired"], now["setupRequired"], now["pinEnabled"]), (False, False, False))
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "username": "eve", "currentPin": OLD})[0], 409)

        [saved] = self.backups()
        names = set(saved.namelist())
        self.assertIn("pinHash", json.loads(saved.read("settings.json"))["security"], "the older version works with it again")
        self.assertLessEqual({"settings.json", "synthetic.db", "workspaces/syn-client/settings.json"}, names)
        self.assertFalse(names & {"auth_sessions.json", "z9.log", "setup-token.txt"} or [n for n in names if n.startswith("backups")])
        self.assertTrue(saved.read("synthetic.db").startswith(b"SQLite format 3"))

    def test_phones_browsers_and_passkeys_go_to_the_new_account(self) -> None:
        cur = self.sm._read_settings_file()
        for actor in ("Admin PIN", "eve"):
            companion.complete_pairing(self.d, cur, companion.start_pairing(self.d, cur, actor=actor, base_url=self.base, confirms=True)["code"], f"Phone of {actor}")
        self.addCleanup(lambda: [companion.revoke_device(self.d, d["id"]) for d in companion.list_devices(self.d)])
        write_json(browsers._subs_path(self.d), [{"id": a, "actor": a, "confirms": True, "endpoint": "https://push.example.com/" + a[:3]} for a in ("Admin PIN", "eve")])
        policy = passkeys.get_stepup_policy(self.d)["policy"]
        write_json(passkeys._stepup_path(self.d), {**policy, "passkeys": [{"id": "syn-key", "user": "Admin PIN", "name": "Synthetic key"}]})
        self.assertTrue(companion._still_administrator(self.sm._read_settings_file(), "Admin PIN"))
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})[0], 200)
        want = [(NAME, False), ("eve", True)]
        self.assertEqual([(d["actor"], d["confirms"]) for d in companion._load_devices(self.d)], want, "the old ones only get alerts until they are paired again")
        self.assertEqual([(s["actor"], s["confirms"]) for s in browsers._load_subs(self.d)], want)
        self.assertEqual([p["user"] for p in passkeys.get_stepup_policy(self.d)["policy"]["passkeys"]], [NAME])
        self.assertFalse(companion._still_administrator(self.sm._read_settings_file(), "Admin PIN"))

    def test_without_a_backup_nothing_changes(self) -> None:
        with mock.patch.object(move.zipfile, "ZipFile", side_effect=OSError("synthetic: disk full")):
            st, res = self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})
        self.assertEqual((st, res["error_key"], res["error_params"]), (400, "pinMoveErrBackup", {"reason": "synthetic: disk full"}))
        self.assertEqual((self.pin_left(), bm.has_administrator({}), list((self.d / "backups").glob("before-*"))), (True, False, []))
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})[0], 200)

    def _stops_at(self, step: str) -> None:
        with mock.patch(step, side_effect=OSError("synthetic: the server stopped")):
            self.assertEqual(self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})[0], 500)
        self.assertTrue(self.pin_left())
        self.assertFalse(self.open_("GET", "/api/auth/status")[1]["moveRequired"], "the account is there")
        self.assertEqual(self.open_("POST", LOGIN, {"username": NAME, "password": PW})[0], 200)
        self.assertFalse(self.pin_left())

    def test_a_stop_before_the_new_pin_is_saved(self) -> None:
        self._stops_at("z9_admin_pin_routes.save_pin")

    def test_a_stop_before_the_old_pin_is_deleted(self) -> None:
        self._stops_at("z9_pin_move.delete_pin")

    def test_a_forgotten_pin_is_replaced_by_an_emergency_code(self) -> None:
        code = issue_break_glass_token(self.d)["token"]
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "pin": "1", "currentPin": code})[1]["error_key"], "pinErrShort")
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "currentPin": code})[0], 200, "a typing mistake before did not use up the code")
        self.assertFalse(self.pin_left())

    def test_with_accounts_the_pin_works_until_an_administrator_signs_in(self) -> None:
        bm.add_first_administrator({}, NAME, PW)
        viewers = [int(g["id"]) for g in bm.list_users_and_groups({})["groups"] if g["name"] == "Viewers"]
        bm.upsert_user({}, {"username": "vic", "password": PW, "isActive": True, "groupIds": viewers})
        self.assertFalse(self.open_("GET", "/api/auth/status")[1]["moveRequired"])
        self.assertEqual(self.open_("POST", UNLOCK, {"pin": OLD})[0], 200)
        self.assertEqual(self.open_("POST", LOGIN, {"username": "vic", "password": PW})[0], 200)
        self.assertTrue(self.pin_left(), "a viewer does not end it")
        with mock.patch.object(move, "back_up", side_effect=OSError("synthetic: disk full")):
            st, res = self.open_("POST", LOGIN, {"username": NAME, "password": PW})
        self.assertEqual((st, self.pin_left()), (200, True), "the sign-in is good, the PIN waits for the next one")
        st, res = self.open_("POST", LOGIN, {"username": NAME, "password": PW})
        self.assertEqual((st, self.pin_left(), len(self.backups())), (200, False, 1))
        ways = self.call("GET", "/api/v37/security/require-login", token=False, headers={"X-Z9-Token": res["token"]})[1]
        self.assertEqual((ways["choosePin"], ways["pinEnabled"]), (True, False), "everybody is asked for a PIN of their own")
        self.assertFalse(self.open_("GET", "/api/v37/security/require-login")[1]["choosePin"])

    def test_viewers_alone_cannot_manage_the_server(self) -> None:
        viewers = [int(g["id"]) for g in bm.list_users_and_groups({})["groups"] if g["name"] == "Viewers"]
        bm.upsert_user({}, {"username": NAME, "password": "Synthetic-old-1", "isActive": True, "groupIds": viewers})
        self.assertTrue(self.open_("GET", "/api/auth/status")[1]["moveRequired"])
        st, res = self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})
        self.assertEqual((st, res["user"]["groups"]), (200, ["Administrators"]), "the same name becomes the administrator")

    def test_until_the_move_the_rest_goes_on(self) -> None:
        st, res = self.call("POST", "/api/v37/security/require-login", {"requireLogin": False})
        self.assertEqual(st, 200, res)
        self.addCleanup(self.sm._set_require_login, True)
        self.assertEqual(self.open_("GET", "/api/topology")[0], 200, "an open map stays open")
        self.assertEqual(self.open_("POST", "/api/settings", {})[0] in (401, 403), True)

    def test_a_guessed_pin_is_slowed_down(self) -> None:
        got = [self.open_("POST", SETUP, {**FIRST, "currentPin": f"guess-{i}"})[0] for i in range(12)]
        self.assertIn(429, got)
        self.assertEqual(self.open_("POST", SETUP, {**FIRST, "currentPin": OLD})[0], 429)


if __name__ == "__main__":
    unittest.main()
