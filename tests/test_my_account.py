"""The user menu: own name, picture, password, sessions and phone, for accounts of Business Mode."""
import _paths  # noqa: F401

import base64
import time
import unittest

import business_mode as bm
import z9_android_companion as ac
import z9_my_account as my
import z9_totp as totp
from live_server import LiveServerCase

PW = "StrongPass!2026"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 40).decode()


class MyAccountTests(LiveServerCase):
    def setUp(self) -> None:
        dsn = f"sqlite:///{(self.d / 'bm_account.sqlite3').as_posix()}"
        saved = self.sm._read_settings_file()
        saved["businessMode"] = {"enabled": True, "dsn": dsn, "sessionTtlHours": 24, "totpUsers": {}}
        with bm.open_db_client(dsn) as db:
            bm.ensure_schema(db)
            db.query("DELETE FROM lanmap_users WHERE username IN ('vera', 'tom');")
            db.query("DELETE FROM lanmap_sessions;")
        groups = {g["name"]: g["id"] for g in bm.list_users_and_groups(saved)["groups"]}
        self.viewers = next(i for n, i in groups.items() if n != "Administrators")
        for name, gid in (("vera", self.viewers), ("tom", groups["Administrators"])):
            bm.upsert_user(saved, {"username": name, "displayName": name.title(), "password": PW, "groupIds": [gid]})
        self.sm._write_settings_file(saved)
        self.sm.load_runtime_settings()
        (self.d / "profiles.json").unlink(missing_ok=True)
        self.saved = saved
        self.use_emergency_session()
        self.sm._auth_throttle._state.clear()

    def tearDown(self) -> None:
        for d in ac.list_devices(self.sm.DATA_DIR):
            ac.revoke_device(self.sm.DATA_DIR, d["id"])
        saved = self.sm._read_settings_file()
        saved["businessMode"] = {"enabled": False}
        self.sm._write_settings_file(saved)
        self.sm.load_runtime_settings()

    def sign_in(self, name: str, password: str = PW) -> str:
        return bm.login_user(self.sm._read_settings_file(), name, password)["token"]

    def as_user(self, token: str, path: str, body=None, method: str = ""):
        return self.call(method or ("GET" if body is None else "POST"), "/api/v90/" + path, body, token=False, headers={"X-Z9-Token": token})

    def test_nobody_gets_nothing(self):
        for path, body in (("account", None), ("people", None), ("account/profile", {"displayName": "X"}), ("account/password", {}),
                           ("account/sign-out-others", {})):
            self.assertEqual(self.call("GET" if body is None else "POST", "/api/v90/" + path, body, token=False)[0], 401, path)
        for path in ("pair-start", "revoke"):
            self.assertIn(self.call("POST", "/api/v64/android-companion/" + path, {"id": "x"}, token=False)[0], (401, 403), path)

    def test_name_and_picture_are_shown_to_the_others(self):
        vera = self.sign_in("vera")
        self.assertEqual(self.as_user(vera, "account/profile", {"displayName": "  Vera \n Example ", "picture": PNG})[0], 200)
        st, me = self.as_user(vera, "account")
        self.assertEqual((st, me["kind"], me["displayName"], me["picture"], me["admin"], me["sso"]), (200, "user", "Vera Example", PNG, False, False))
        self.assertEqual(self.call("POST", "/api/v90/account/profile", {"displayName": "Nobody"})[1]["error_key"], "acctUsePin", "an emergency code is no person")
        seen = {p["username"]: p for p in self.as_user(self.sign_in("tom"), "people")[1]["people"]}
        self.assertEqual((seen["vera"]["displayName"], seen["vera"]["picture"]), ("Vera Example", PNG))
        self.assertFalse(seen["Admin PIN"]["active"], "only for the older entries of the logs")
        self.assertNotIn("password_hash", str(seen))
        groups = next(u for u in bm.list_users_and_groups(self.saved)["users"] if u["username"] == "vera")["groupIds"]
        self.assertEqual(groups, [self.viewers], "a new name changes no rights")
        self.as_user(vera, "account/profile", {"picture": ""})
        self.assertEqual(self.as_user(vera, "account")[1]["picture"], "")

    def test_everybody_has_their_own_signature(self):
        vera, tom = self.sign_in("vera"), self.sign_in("tom")
        self.assertEqual(self.as_user(vera, "account/profile", {"signature": "  Vera  \r\n+358 0000\n\n"})[0], 200)
        self.assertEqual([self.as_user(x, "account")[1]["signature"] for x in (vera, tom)], ["Vera\n+358 0000", ""])
        self.as_user(vera, "account/profile", {"signature": "x" * 5000})
        self.assertEqual(len(self.as_user(vera, "account")[1]["signature"]), my.MAX_SIGNATURE)
        self.as_user(vera, "account/profile", {"signature": ""})
        self.assertEqual(self.as_user(vera, "account")[1]["signature"], "")

    def test_only_small_real_pictures(self):
        tom = self.sign_in("tom")
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload='x()'/>").decode()
        fake = "data:image/png;base64," + base64.b64encode(b"<html>").decode()
        big = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * my.MAX_PICTURE * 2).decode()
        for bad, key in ((svg, "acctPictureBad"), (fake, "acctPictureBad"), ("https://example.test/a.png", "acctPictureBad"), (big, "acctPictureTooBig")):
            st, res = self.as_user(tom, "account/profile", {"picture": bad})
            self.assertEqual((st, res["error_key"]), (400, key))

    def test_a_deleted_account_leaves_no_picture(self):
        self.as_user(self.sign_in("vera"), "account/profile", {"picture": PNG})
        uid = next(u["id"] for u in bm.list_users_and_groups(self.saved)["users"] if u["username"] == "vera")
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": uid})[0], 200)
        self.assertNotIn(PNG, (self.d / "profiles.json").read_text(encoding="utf-8"))

    def test_own_password(self):
        here, there = self.sign_in("vera"), self.sign_in("vera")
        for body, key in (({"currentPassword": "wrong", "newPassword": "Another!2026"}, "acctWrongPassword"),
                          ({"currentPassword": PW, "newPassword": "short"}, "acctPasswordShort")):
            st, res = self.as_user(here, "account/password", body)
            self.assertEqual((st, res["error_key"]), (400, key))
        self.assertEqual(self.as_user(here, "account/password", {"currentPassword": PW, "newPassword": "Another!2026"})[0], 200)
        self.assertEqual(self.as_user(here, "account")[1]["sessions"], 1)
        self.assertEqual(self.as_user(there, "account")[0], 401, "the other browser has to sign in again")
        self.assertTrue(self.sign_in("vera", "Another!2026"))
        self.assertEqual(self.call("POST", "/api/v90/account/password", {"newPassword": "Another!2026"})[1]["error_key"], "acctUsePin")

    def test_guessing_the_password_takes_longer_each_time(self):
        vera = self.sign_in("vera")
        keys = [self.as_user(vera, "account/password", {"currentPassword": "no", "newPassword": "Another!2026"})[1]["error_key"] for _ in range(8)]
        self.assertEqual((keys[0], keys[-1]), ("acctWrongPassword", "authTooManyAttempts"))

    def test_single_sign_on_keeps_name_and_password(self):
        with bm.open_db_client(self.saved["businessMode"]["dsn"]) as db:
            bm._ensure_columns(db)
            db.query("UPDATE lanmap_users SET oidc_sub = 'sub-1' WHERE username = 'vera';")
        vera = self.sign_in("vera")
        self.assertTrue(self.as_user(vera, "account")[1]["sso"])
        self.assertEqual(self.as_user(vera, "account/profile", {"displayName": "Other"})[1]["error_key"], "acctNameFromSso")
        self.assertEqual(self.as_user(vera, "account/profile", {"displayName": "Vera", "picture": PNG})[0], 200)
        self.assertEqual(self.as_user(vera, "account/password", {"currentPassword": PW, "newPassword": "Another!2026"})[1]["error_key"], "acctSsoOnly")

    def test_sign_out_everywhere_else(self):
        here, there, tom = self.sign_in("vera"), self.sign_in("vera"), self.sign_in("tom")
        self.assertEqual(self.as_user(here, "account/sign-out-others", {})[1]["ended"], 1)
        self.assertEqual([self.as_user(x, "account")[0] for x in (here, there, tom)], [200, 401, 200])
        other = self.sm._auth.issue_token()
        self.assertGreaterEqual(self.call("POST", "/api/v90/account/sign-out-others", {})[1]["ended"], 1)
        self.assertFalse(self.sm._auth.is_valid_token(other))
        self.assertEqual(self.call("GET", "/api/v90/account")[1]["kind"], "emergency")

    def pair(self, token: str, **body):
        return self.call("POST", "/api/v64/android-companion/pair-start", {"url": self.base, **body}, token=False, headers={"X-Z9-Token": token})

    def test_every_account_can_confirm_its_own_sign_ins_with_a_phone(self):
        vera = self.sign_in("vera")
        self.assertEqual(self.pair(vera, currentPassword="wrong")[1]["error_key"], "acctWrongPassword")
        self.assertEqual(self.pair(vera, currentPassword=PW)[1]["error_key"], "acctPhoneNeedsCode")
        saved = self.sm._read_settings_file()
        secret = totp.setup_user_totp(saved, "vera")["secret"]
        step = int(time.time()) // 30
        totp.enable_user_totp(saved, "vera", totp._totp_at(secret, step - 1))
        self.sm._write_settings_file(saved)
        self.assertNotEqual(self.pair(vera, currentPassword=PW)[0], 200, "the password alone is not enough")
        st, start = self.pair(vera, currentPassword=PW, code=totp._totp_at(secret, step))
        self.assertEqual(st, 200, start)
        phone = self.call("POST", "/api/v64/android-companion/pair", {"code": start["code"], "deviceName": "Vera's phone"}, token=False)[1]
        self.assertFalse(phone["confirms"], "it may not confirm what administrators do")
        self.assertFalse(ac.has_android_companions(self.d) or ac.can_confirm_companion(self.d, "vera"))

        ask = self.call("POST", "/api/v34/business/login", {"username": "vera", "password": PW}, token=False)[1]["signInApproval"]
        bearer = {"Authorization": f"Bearer {phone['token']}"}
        for kind in ("step_up", "flow_approval"):
            self.assertEqual(self.call("POST", "/api/v64/android-companion/action", {"id": "x", "kind": kind, "decision": "approve"}, token=False, headers=bearer)[0], 403)
        self.assertEqual(self.call("POST", "/api/v64/android-companion/action",
                                   {"id": ask["id"], "kind": "sign_in", "decision": "approve", "number": ask["number"]}, token=False, headers=bearer)[0], 200)
        done = self.call("POST", "/api/v34/business/login", {"username": "vera", "password": PW, "approvalId": ask["id"], "approvalSecret": ask["secret"]}, token=False)
        self.assertEqual(done[0], 200)

        dev = ac._load_devices(self.d)[0]
        told = [k for k in ("alert", "flow_approval", "step_up", "sign_in") if ac._is_for({"kind": k, "forActor": "vera"}, dev)]
        self.assertEqual(told, ["alert", "sign_in"])
        self.assertFalse(ac._is_for({"kind": "sign_in", "forActor": "tom"}, dev))
        self.assertEqual([ac._is_for({"kind": "alert", **more}, dev) for more in ({}, {"_for": {"tom"}}, {"_for": {"vera"}})], [False, False, True], "never what is for everybody")

        bm.upsert_user(saved, {"username": "vera", "isActive": False})
        self.assertIsNone(ac.authenticate_device(self.d, saved, phone["token"]), "the account is switched off")

    def test_everyone_sees_and_removes_only_their_own_phones(self):
        for actor in ("tom", "vera"):
            code = ac.start_pairing(self.d, self.saved, actor=actor, base_url=self.base, sign_in_only=actor == "vera")["code"]
            ac.complete_pairing(self.d, self.saved, code, actor)
        ids = {d["actor"]: d["id"] for d in ac.list_devices(self.d)}
        ask = lambda who, path, body=None: self.call("GET" if body is None else "POST", "/api/v64/android-companion/" + path, body, token=False,
                                                     headers={"X-Z9-Token": who})
        vera, tom = self.sign_in("vera"), self.sign_in("tom")
        self.assertEqual([(d["actor"], d["mine"]) for d in ask(vera, "devices")[1]["devices"]], [("vera", True)])
        self.assertEqual({d["actor"]: d["mine"] for d in ask(tom, "devices")[1]["devices"]}, {"tom": True, "vera": False})
        self.assertEqual(ask(vera, "revoke", {"id": ids["tom"]})[0], 403)
        self.assertEqual(ask(vera, "revoke", {"id": ids["vera"]})[0], 200)
        self.assertEqual(ask(tom, "revoke", {"id": ids["tom"]})[0], 200)


if __name__ == "__main__":
    unittest.main()
