"""The PIN of an account: only in a browser where the account has signed in fully, or after its phone said yes. On a real server,
with made-up people."""
from __future__ import annotations

import json
import re
import unittest
from unittest import mock

import _paths  # noqa: F401
import business_mode as bm
import z9_account_pin as ap
import z9_android_companion as ac
from live_server import LiveServerCase

PW, PIN, BAD = "Synthetic-pass-1", "482913", "000000"
BIZ = "/api/v34/business/"


class Browser:
    """Keeps the cookie that remembers it, like a real one."""

    def __init__(self, case: "AccountPinTests") -> None:
        self.case, self.cookie, self.tok = case, "", ""

    def ask(self, method: str, path: str, body=None, **headers) -> tuple[int, dict]:
        head = {"Cookie": f"{ap.COOKIE}={self.cookie}"} if self.cookie else {}
        if self.tok:
            head["X-Z9-Token"] = self.tok
        st, raw, got = self.case.raw(method, path, body, token=False, headers={**head, **headers})
        for v in got.get_all("Set-Cookie") or []:
            m = re.match(ap.COOKIE + r"=([^;]*);(.*)", v)
            if m:
                self.cookie = m[1]
                self.case.assertIn("HttpOnly; SameSite=Strict", m[2])
        return st, json.loads(raw)

    def login(self, name: str = "syn.ada", pw: str = PW) -> int:
        self.case.sm._auth_throttle._state.clear()
        self.tok = ""
        st, res = self.ask("POST", BIZ + "login", {"username": name, "password": pw})
        self.tok = res.get("token", "")
        return st

    def open(self, pin: str = PIN, **more) -> tuple[int, dict]:
        self.tok = ""
        st, res = self.ask("POST", BIZ + "login/pin", {"pin": pin, **more})
        self.tok = res.get("token", "")
        return st, res

    def set_pin(self, pin: str = PIN, pw: str = PW) -> tuple[int, dict]:
        return self.ask("POST", "/api/v90/account/pin", {"newPin": pin, "currentPassword": pw})

    def known(self) -> str:
        return (self.ask("GET", "/api/v37/security/require-login")[1]["pinFor"] or {}).get("username", "")


class AccountPinTests(LiveServerCase):
    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()
        self.sm._update_settings_under_lock(lambda cur: cur.pop("businessMode", None))
        for f in (ap.FILE, "android_companion_devices.json"):
            (self.d / f).unlink(missing_ok=True)
        for store in (ac._SIGN_IN_ASKED, ac._SIGN_IN_PAUSED, ac._SIGN_IN_CHALLENGES):
            store.clear()
        bm.forget_local_accounts()
        self.use_emergency_session()
        groups = self.call("GET", BIZ + "users")[1]["groups"]
        self.admins = [g["id"] for g in groups if g["name"] == "Administrators"]
        for name in ("syn.ada", "syn.bo"):
            self.assertEqual(self.save(name, password=PW, groupIds=self.admins), 200)
        self.b = Browser(self)
        self.b.login()

    def save(self, name: str, **body) -> int:
        return self.call("POST", BIZ + "users", {"username": name, **body})[0]

    def ready(self) -> Browser:
        self.assertEqual(self.b.set_pin()[0], 200)
        return self.b

    def test_the_pin_opens_a_locked_page(self) -> None:
        b = self.ready()
        old = b.tok
        self.assertEqual(b.ask("POST", "/api/v90/account/lock", {})[0], 200)
        self.assertEqual(b.ask("GET", "/api/v90/account")[0], 401, "the session has ended on the server")
        self.assertEqual(b.known(), "syn.ada")
        st, res = b.open()
        self.assertEqual((st, res["user"]["username"], res["token"] != old), (200, "syn.ada", True), res)
        pin = b.ask("GET", "/api/v90/account")[1]["pin"]
        self.assertEqual((pin["set"], pin["here"]), (True, True))
        self.assertNotIn(PIN, (self.d / ap.FILE).read_text(encoding="utf-8"))
        self.assertNotIn(b.cookie, (self.d / ap.FILE).read_text(encoding="utf-8"))

    def test_it_is_useless_in_another_browser(self) -> None:
        self.ready()
        other = Browser(self)
        self.assertEqual((other.known(), other.open()[1]["error_key"]), ("", "pinErrUnknown"))
        other.cookie = "made-up"
        self.assertEqual(other.open()[0], 400)
        other.login()
        self.assertEqual((other.known(), other.open()[0]), ("syn.ada", 200), "after a full sign-in it works there too")

    def test_five_wrong_ones_are_the_end(self) -> None:
        b = self.ready()
        self.assertEqual([b.open(BAD)[1].get("error_params", {}).get("n") for _ in range(2)], [4, 3])
        self.assertEqual(b.open()[0], 200)
        self.assertEqual([b.open(BAD)[1]["error_key"] for _ in range(5)], ["pinErrWrong"] * 4 + ["pinErrUsedUp"])
        self.assertEqual((b.open()[1]["error_key"], b.known()), ("pinErrUnknown", ""))
        b.login()
        self.assertEqual(b.open()[0], 200)

    def test_after_30_days_the_password_is_needed(self) -> None:
        b = self.ready()
        now = ap.time.time()
        for days, want in ((29, 200), (31, 400)):
            with mock.patch.object(ap.time, "time", lambda d=days: now + d * 86400):
                self.assertEqual(b.open()[0], want, "using the PIN does not make it last longer")

    def test_a_new_password_ends_it_elsewhere(self) -> None:
        b, other = self.ready(), Browser(self)
        other.login()
        self.assertEqual(b.ask("POST", "/api/v90/account/password", {"currentPassword": PW, "newPassword": "Synthetic-pass-2"})[0], 200)
        self.assertEqual((b.open()[0], other.open()[0]), (200, 400))
        self.save("syn.ada", password=PW)  # an administrator does it
        self.assertEqual(b.open()[0], 400)

    def test_signing_out_ends_it(self) -> None:
        b, other = self.ready(), Browser(self)
        other.login()
        self.assertEqual(b.ask("POST", "/api/v90/account/sign-out-others", {})[0], 200)
        self.assertEqual((b.known(), other.known()), ("syn.ada", ""))
        b.ask("POST", BIZ + "logout", {})
        self.assertEqual((b.known(), b.cookie), ("", ""))

    def test_an_administrator_can_end_it(self) -> None:
        b = self.ready()
        b.open()
        mine = next(s for s in self.call("GET", BIZ + "sessions")[1]["sessions"] if s["token_prefix"] == ap._sha(b.tok)[:12])
        self.call("POST", BIZ + "sessions/revoke", {"tokenPrefix": mine["token_prefix"]})
        self.assertEqual(b.open()[0], 400)
        b.login()
        self.save("syn.ada", isActive=False)
        self.assertEqual((b.known(), b.open()[0]), ("", 400))
        self.save("syn.ada", isActive=True)
        uid = next(u["id"] for u in self.call("GET", BIZ + "users")[1]["users"] if u["username"] == "syn.ada")
        self.call("POST", BIZ + "users/delete", {"id": uid})
        self.assertNotIn("syn.ada", (self.d / ap.FILE).read_text(encoding="utf-8"))

    def test_a_browser_belongs_to_who_signed_in_last(self) -> None:
        b = self.ready()
        b.login("syn.bo")
        self.assertEqual(b.known(), "", "the next person is not offered the account of the one before")
        b.set_pin("135790")
        self.assertEqual((b.known(), b.open()[0], b.open("135790")[1]["user"]["username"]), ("syn.bo", 400, "syn.bo"))

    def test_setting_it_needs_the_password(self) -> None:
        self.assertEqual(self.b.set_pin(pw="wrong")[1]["error_key"], "acctWrongPassword")
        self.assertEqual(self.b.set_pin("1")[1]["error_key"], "pinErrShort")
        self.assertEqual(self.b.set_pin(" 482913")[1]["error_key"], "pinErrBad")
        self.assertEqual(self.call("POST", "/api/v90/account/pin", {"newPin": PIN})[1]["error_key"], "acctUsePin")
        self.assertEqual(Browser(self).set_pin()[0], 401)
        self.ready()
        self.assertEqual(self.b.ask("POST", "/api/v90/account/pin", {"remove": True})[0], 200)
        self.assertEqual((self.b.known(), self.b.ask("GET", "/api/v90/account")[1]["pin"]["set"]), ("", False))

    def test_it_confirms_risky_actions(self) -> None:
        up = "/api/v56/rmm-agent/step-up"
        self.assertFalse(self.b.ask("GET", up + "/methods")[1]["own_pin"])
        self.assertEqual(self.b.ask("POST", up, {"pin": PW})[0], 200, "without a PIN, the password")
        b = self.ready()
        self.assertTrue(b.ask("GET", up + "/methods")[1]["own_pin"])
        st, res = b.ask("POST", up, {"pin": PIN})
        self.assertEqual((st, self.sm.verify_step_up_token(res["step_up_token"], "syn.ada")["operator"]), (200, "syn.ada"))
        self.assertEqual(b.ask("POST", up, {"pin": BAD})[1]["error_key"], "pinErrWrong")
        other = Browser(self)
        other.login("syn.bo")
        other.cookie = b.cookie
        self.assertFalse(other.ask("GET", up + "/methods")[1]["own_pin"], "it belongs to somebody else")
        self.assertNotEqual(other.ask("POST", up, {"pin": PIN})[0], 200)

    def phone(self, actor: str = "syn.ada") -> dict:
        cur = self.sm._read_settings_file()
        code = ac.start_pairing(self.d, cur, actor=actor, base_url=self.base, confirms=True)["code"]
        return {"Authorization": "Bearer " + ac.complete_pairing(self.d, cur, code, "Synthetic phone")["token"]}

    def ask_phone(self, b: Browser, name: str) -> dict:
        self.sm._auth_throttle._state.clear()
        st, res = b.ask("POST", BIZ + "login/phone", {"username": name})
        self.assertEqual(st, 200, res)
        return res["signInApproval"]

    def test_the_phone_and_the_pin_open_a_new_browser(self) -> None:
        self.ready()
        self.save("syn.ada", email="ada@example.com")
        phone, new = self.phone(), Browser(self)
        self.assertTrue(new.ask("GET", "/api/v37/security/require-login")[1]["phoneSignIn"])
        q = self.ask_phone(new, "ada@example.com")
        with_it = {"approvalId": q["id"], "approvalSecret": q["secret"]}
        self.assertEqual(new.open(**with_it)[1]["error_key"], "signInErrApprovalInvalid", "not before the phone said yes")
        st = Browser(self).ask("POST", "/api/v64/android-companion/action", {"id": q["id"], "decision": "approve", "number": q["number"]}, **phone)[0]
        self.assertEqual(st, 200)
        self.assertEqual(new.open(BAD, **with_it)[1]["error_params"], {"n": 4})
        st, res = new.open(**with_it)
        self.assertEqual((st, res["user"]["username"], new.known()), (200, "syn.ada", "syn.ada"), "and then the browser is known")
        self.assertEqual(Browser(self).open(**with_it)[0], 400, "a yes is good for one sign-in")

    def test_a_yes_is_good_for_five_pins(self) -> None:
        self.ready()
        phone, new = self.phone(), Browser(self)
        q = self.ask_phone(new, "syn.ada")
        new.ask("POST", "/api/v64/android-companion/action", {"id": q["id"], "decision": "approve", "number": q["number"]}, **phone)
        with_it = {"approvalId": q["id"], "approvalSecret": q["secret"]}
        self.assertEqual([new.open(BAD, **with_it)[1]["error_key"] for _ in range(5)], ["pinErrWrong"] * 4 + ["pinErrUsedUp"])
        self.assertEqual(new.open(**with_it)[0], 400)

    def page(self, phone: dict) -> Browser:
        """The page inside the app, after the app has asked for its cookie."""
        page = Browser(self)
        st, res = page.ask("POST", "/api/v64/android-companion/page", {}, **phone)
        self.assertEqual(st, 200)
        self.assertNotIn(";", page.cookie)
        m = re.match(ap.COOKIE + r"=([^;]+); Path=/; Max-Age=\d+; HttpOnly; SameSite=Strict", res["cookie"])
        page.cookie = m[1] if m else ""
        return page

    def test_in_the_app_the_pin_is_enough(self) -> None:
        phone = self.phone()
        self.assertEqual(self.page(phone).cookie, "", "the account has no PIN yet")
        self.ready()
        page = self.page(phone)
        self.assertEqual(page.known(), "syn.ada")
        st, res = page.open()
        self.assertEqual((st, res["user"]["username"]), (200, "syn.ada"), res)
        self.assertEqual(Browser(self).ask("POST", "/api/v64/android-companion/page", {}, Authorization="Bearer z9m_made-up")[0], 401)

    def test_asking_again_in_the_app_gives_no_new_tries(self) -> None:
        self.ready()
        phone = self.phone()
        left = [self.page(phone).open(BAD)[1] for _ in range(5)]
        self.assertEqual([r["error_key"] for r in left], ["pinErrWrong"] * 4 + ["pinErrUsedUp"])
        self.assertEqual(self.page(phone).cookie, "", "now the password is needed")

    def test_a_removed_phone_takes_its_page_along(self) -> None:
        self.ready()
        page = self.page(self.phone())
        ac.revoke_devices_of(self.d, "syn.ada")
        self.assertEqual(page.known(), "")
        self.assertEqual(page.open()[1]["error_key"], "pinErrUnknown")
        self.assertEqual(self.b.known(), "syn.ada", "other browsers stay")

    def test_nobody_learns_who_has_an_account(self) -> None:
        self.ready()
        self.phone()
        answers = []
        for name in ("syn.ada", "syn.bo", "syn.nobody"):
            q = self.ask_phone(Browser(self), name)
            st, res = self.call("POST", BIZ + "login/approval-status", {"id": q["id"], "secret": q["secret"]}, token=False)
            answers.append((sorted(q), len(q["id"]), len(q["number"]), q["expiresInSec"], st, res))
        self.assertEqual(answers[1:], answers[:1] * 2)

    def test_a_stranger_cannot_use_up_the_questions(self) -> None:
        self.ready()
        self.phone()
        for _ in range(ac._SIGN_IN_MAX + 2):
            self.ask_phone(Browser(self), "syn.ada")
        self.assertEqual(len(ac._SIGN_IN_ASKED["no-password:syn.ada"]), ac._SIGN_IN_MAX)
        self.assertIsNotNone(ac.create_sign_in_approval(self.d, self.sm._read_settings_file(), "syn.ada"))
        self.sm._auth_throttle._state.clear()
        got = [Browser(self).ask("POST", BIZ + "login/phone", {"username": "syn.ada"})[1].get("error_key") for _ in range(7)]
        self.assertEqual(got[-1], "authTooManyAttempts")

    def test_single_sign_on_lasts_only_as_long_as_a_session(self) -> None:
        user = {"oidc_sub": "https://id.example.com|1"}
        self.assertEqual(ap._until({}, user, {"since": 0}), 24 * 3600)
        self.assertEqual(ap._until({}, {"oidc_sub": "local"}, {"since": 0}), ap.KNOWN_SEC)

    def test_a_damaged_file_stops_no_sign_in(self) -> None:
        (self.d / ap.FILE).write_text("{broken", encoding="utf-8")
        self.b.cookie = "made-up"
        self.assertEqual((self.b.login(), self.b.known()), (200, ""))


if __name__ == "__main__":
    unittest.main()
