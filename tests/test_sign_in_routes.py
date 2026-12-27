"""Signing in, on a real server: the Admin PIN and API key, Business Mode accounts with 2FA, single sign-on (against a made-up
provider, nothing leaves this computer), and the require-login switch."""
from __future__ import annotations

import base64
import http.client
import http.server
import json
import re
import socket
import ssl
import threading
import time
import unittest
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import _paths  # noqa: F401
import business_mode as bm
import lannoc_sso as sso
import lannoc_totp
from live_server import ROOT, LiveServerCase

PIN, PW = "live-test-pin-1", "Synthetic-pass-1"


class SignInRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.sm._auth_throttle._state.clear()

    def patch(self, target, name, value) -> None:
        p = mock.patch.object(target, name, value)
        p.start()
        self.addCleanup(p.stop)

    def settings(self, **values) -> None:
        before = {k: self.sm._read_settings_file().get(k) for k in values}
        self.sm._update_settings_under_lock(lambda cur: cur.update(values))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: [cur.pop(k, None) if v is None else cur.update({k: v}) for k, v in before.items()])

    def business(self, **users: str) -> dict:
        """Business Mode on a new database, with users given as name="Group"."""
        cfg = {"enabled": True, "dsn": "sqlite://" + str(self.d / f"bm-{time.time_ns()}.db").replace("\\", "/")}
        with bm.open_db_client(cfg["dsn"]) as db:
            bm.ensure_schema(db)
            for name, group in users.items():
                db.query(f"INSERT INTO lanmap_users (username, display_name, password_hash, is_active) VALUES ('{name}', '{name}', {bm.sql_lit(bm._hash_password(PW))}, TRUE);")
                uid = db.query(f"SELECT id FROM lanmap_users WHERE username = '{name}';")[0]["id"]
                for g in db.query(f"SELECT id FROM lanmap_security_groups WHERE name = '{group}';"):
                    db.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({uid}, {g['id']});")
        self.settings(businessMode=cfg)
        return cfg

    def login(self, name: str, pw: str = PW, code: str = "") -> tuple[int, dict]:
        return self.call("POST", "/api/v34/business/login", {"username": name, "password": pw, "totpCode": code}, token=False)

    def as_user(self, tok: str, method: str, path: str, body=None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token=False, headers={"X-LanMap-Token": tok} if tok else {})
        return st, json.loads(raw)

    def code(self, secret: str) -> str:
        left = 30 - time.time() % 30
        if left < 2:  # not one that ends before it arrives
            time.sleep(left)
        return lannoc_totp._totp_at(secret, int(time.time() // 30))

    def earlier(self, secret: str) -> str:
        """The code before the current one: still good, and leaves the current one for the next step."""
        self.code(secret)
        return lannoc_totp._totp_at(secret, int(time.time() // 30) - 1)

    def get(self, path: str, **headers: str) -> tuple[int, str, http.client.HTTPMessage]:
        """Without following redirects."""
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        try:
            c.request("GET", path, headers={k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.read().decode("utf-8"), r.headers
        finally:
            c.close()

    # --- Admin PIN and API key --------------------------------------------------------------------------------------
    def test_pin_sessions(self) -> None:
        st, res = self.call("GET", "/api/auth/status", token=False)
        self.assertEqual((st, res["pinEnabled"], res["setupRequired"], res["unlocked"]), (200, True, False, False))
        self.assertTrue(self.call("GET", "/api/auth/status")[1]["unlocked"])
        self.assertEqual(self.call("POST", "/api/auth/setup", {"setupToken": "x", "newPin": "another-pin-1"}, token=False)[0], 409)
        self.assertEqual(self.call("POST", "/api/auth/setup", {"setupToken": "x", "newPin": "1"}, token=False)[0], 400)
        self.assertEqual([self.call("POST", "/api/auth/unlock", {"pin": p}, token=False)[0] for p in ("wrong", None, True)], [401, 401, 401])
        st, res = self.call("POST", "/api/auth/unlock", {"pin": PIN}, token=False)
        tok = res["token"]
        self.assertEqual((st, self.as_user(tok, "GET", "/api/settings")[0]), (200, 200))
        self.assertEqual(self.as_user(tok, "POST", "/api/auth/lock", {}), (200, {"ok": True}))
        self.assertEqual(self.as_user(tok, "GET", "/api/settings")[0], 401)

    def test_changing_the_pin_ends_other_sessions(self) -> None:
        for body, tok, want in (({"newPin": "another-pin-1"}, "", 401), ({"currentPin": "wrong", "newPin": "another-pin-1"}, "", 401),
                                ({"currentPin": "wrong", "newPin": "another-pin-1"}, self.token, 401),
                                ({"newPin": "1"}, self.token, 400), ({"clearPin": True}, self.token, 400), ({"newPin": "x" * 5000}, self.token, 400)):
            self.assertEqual(self.as_user(tok, "POST", "/api/auth/set-pin", body)[0], want, str(body)[:60])
        old = self.token
        st, res = self.as_user("", "POST", "/api/auth/set-pin", {"currentPin": PIN, "newPin": PIN})
        type(self).token = res["token"]
        self.assertEqual((st, self.as_user(old, "GET", "/api/settings")[0], self.call("GET", "/api/settings")[0]), (200, 401, 200))

    def test_api_key(self) -> None:
        self.assertEqual(self.call("POST", "/api/auth/api-key", {}, token=False)[0], 401)
        key = self.call("POST", "/api/auth/api-key", {})[1]["apiKey"]
        self.assertEqual(self.raw("GET", "/api/settings", token=False, headers={"X-Api-Key": key})[0], 200)
        self.assertNotIn(key, json.dumps(self.sm._read_settings_file()))
        self.assertEqual(self.call("POST", "/api/auth/api-key", {"action": "revoke"})[1]["hasApiKey"], False)
        self.assertEqual(self.raw("GET", "/api/settings", token=False, headers={"X-Api-Key": key})[0], 401)

    def test_pin_guesses_are_limited_also_at_the_same_moment(self) -> None:
        tried = []
        self.patch(self.sm._auth, "verify_pin", lambda pin, h: tried.append(pin) or time.sleep(0.15) or False)
        with ThreadPoolExecutor(20) as pool:
            got = list(pool.map(lambda i: self.call("POST", "/api/auth/unlock", {"pin": f"guess-{i}"}, token=False)[0], range(20)))
        self.assertEqual(set(got), {401, 429})
        self.assertLessEqual(len(tried), 7)

    def test_many_visitors_at_the_same_moment(self) -> None:
        import lannoc_acme
        # Linux cuts off visitors when the queue is full; Windows makes them wait, so the size is checked too.
        self.assertGreaterEqual(self.server.request_queue_size, 128)
        self.assertGreaterEqual(lannoc_acme.OwnPortHTTPServer.request_queue_size, 128)
        with ThreadPoolExecutor(60) as pool:
            got = list(pool.map(lambda _: self.call("GET", "/api/auth/status", token=False)[0], range(240)))
        self.assertEqual(set(got), {200})

    def test_require_login_switch(self) -> None:
        self.addCleanup(self.call, "POST", "/api/v37/security/require-login", {"requireLogin": True})
        st, res = self.call("GET", "/api/v37/security/require-login", token=False)
        self.assertEqual((st, res["requireLogin"], res["authenticated"], res["canEnable"]), (200, True, False, True))
        self.assertEqual(self.call("POST", "/api/v37/security/require-login", {"requireLogin": False}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/v37/security/require-login", {"requireLogin": False})[1], {"ok": True, "requireLogin": False})
        self.assertEqual(self.call("GET", "/api/topology", token=False)[0], 200)  # at once, without a restart
        self.assertEqual(self.call("POST", "/api/v37/totp/setup", {}, token=False)[0], 401)  # still not for everyone

    # --- Business Mode accounts -------------------------------------------------------------------------------------
    def test_business_login_and_logout(self) -> None:
        self.business(ann="Viewers")
        self.assertEqual([self.login("ann", "wrong")[0], self.login("nobody")[0], self.login("")[0]], [401, 401, 401])
        st, res = self.login(" ann ")
        self.assertEqual((st, res["user"]["username"], self.as_user(res["token"], "GET", "/api/topology")[0]), (200, "ann", 200))
        self.assertEqual(self.as_user(res["token"], "POST", "/api/v34/business/logout", {})[0], 200)
        self.assertEqual(self.as_user(res["token"], "GET", "/api/topology")[0], 401)

    def test_who_may_edit(self) -> None:
        self.business(ann="Viewers", eve="Network Engineers", adam="Administrators", none="No such group")
        got = {n: self.as_user(self.login(n)[1]["token"], "GET", "/api/auth/status")[1]["unlocked"] for n in ("ann", "eve", "adam", "none")}
        # the jump to a linked server makes its user an administrator there: only administrators get a ticket (400: no such server)
        jump = {n: self.raw("GET", "/federation/sso-jump?id=x", token=False, headers={"Cookie": f"lanmap_session={self.login(n)[1]['token']}"})[0] for n in ("ann", "eve", "adam")}
        self.assertEqual(jump, {"ann": 403, "eve": 403, "adam": 400})
        self.assertEqual(got, {"ann": False, "eve": True, "adam": True, "none": False})

    def test_password_guesses_are_limited(self) -> None:
        self.business(ann="Viewers", bob="Viewers")
        got = [self.login("ann", f"guess-{i}")[0] for i in range(9)]
        self.assertEqual((got[:5], got[-1]), ([401] * 5, 429))
        self.assertEqual(self.login("ANN ")[0], 429)
        self.assertEqual(self.login("bob")[0], 200)  # a colleague behind the same proxy can still sign in

    def test_two_factor(self) -> None:
        self.business(ann="Viewers", bob="Viewers", uma="Administrators")
        ann, bob, uma = (self.login(n)[1]["token"] for n in ("ann", "bob", "uma"))
        st, res = self.as_user(ann, "POST", "/api/v37/totp/setup", {})  # everyone may protect their own account
        self.assertEqual((st, res.get("username")), (200, "ann"), res)
        self.assertEqual(self.as_user(ann, "POST", "/api/v37/totp/enable", {"code": "000"})[0], 400)
        self.assertEqual(self.as_user(ann, "POST", "/api/v37/totp/enable", {"code": self.earlier(res["secret"])})[0], 200)
        self.assertTrue(self.as_user(ann, "GET", "/api/v37/totp/status")[1]["enabled"])
        secret = res["secret"]
        for path in ("setup", "disable", "enable"):  # but not touch another one
            self.assertEqual(self.as_user(bob, "POST", f"/api/v37/totp/{path}", {"username": "ann", "code": "1"})[0], 403, path)
        self.assertEqual((self.login("ann")[1].get("requiresTotp"), self.login("ann", code="000000")[1].get("error_key")), (True, "signInErrCodeWrong"))
        with bm.open_db_client(self.sm._read_settings_file()["businessMode"]["dsn"]) as db:
            n = len(db.query("SELECT id FROM lanmap_audit_log WHERE action = 'auth.login' AND username = 'ann';"))
        self.assertEqual(n, 1)  # a missing or wrong code is not recorded as a sign-in
        self.assertEqual(self.login("ann", code=self.code(secret))[0], 200)
        for _ in range(9):  # knowing the password does not give new tries at the code
            self.login("ann")
            st = self.login("ann", code="000000")[0]
        self.assertEqual(st, 429)
        self.assertEqual(self.as_user(uma, "POST", "/api/v37/totp/disable", {"username": "ann"})[0], 200)  # a lost phone
        self.sm._auth_throttle._state.clear()
        self.assertEqual(self.login("ann")[0], 200)
        self.assertEqual(self.call("POST", "/api/v37/totp/setup", {"username": "bob"})[1]["username"], "bob")

    def test_a_name_the_database_takes_for_the_same_still_needs_the_code(self) -> None:
        self.business(ann="Viewers")
        secret = self.call("POST", "/api/v37/totp/setup", {"username": "ann"})[1]["secret"]
        self.assertEqual(self.call("POST", "/api/v37/totp/enable", {"username": "ann", "code": self.earlier(secret)})[0], 200)
        real = bm.SQLiteWireClient.query  # MySQL and SQL Server compare names without accents by default
        self.patch(bm.SQLiteWireClient, "query", lambda s, q, *a: real(s, q.replace("'änn'", "'ann'"), *a))
        self.assertEqual(self.login("änn")[1].get("requiresTotp"), True)

    def test_a_database_failure_says_nothing_about_the_database(self) -> None:
        self.business(ann="Viewers")

        def down(dsn):
            raise OSError("cannot reach db.internal.example:5432")
        with mock.patch.object(bm, "open_db_client", down):
            st, res = self.login("ann")
        self.assertTrue(st >= 400 and "db.internal" not in json.dumps(res), res)

    def test_the_sign_in_check_does_not_hold_the_settings_lock(self) -> None:
        held = []

        def slow_db(saved, tok):
            def probe():
                got = self.sm._settings_lock.acquire(timeout=0.3)
                held.append(not got)
                if got:
                    self.sm._settings_lock.release()
            t = threading.Thread(target=probe)
            t.start()
            t.join()
            return None
        self.patch(self.sm, "bm_get_session_user", slow_db)
        self.patch(bm, "get_session_user", slow_db)
        self.settings(businessMode={"enabled": True})
        self.as_user("lmb_syn", "GET", "/api/topology")
        self.as_user("lmb_syn", "POST", "/api/quick-scan", {})
        self.as_user("lmb_syn", "GET", "/api/auth/status")
        self.assertTrue(held and not any(held), held)

    # --- single sign-on ---------------------------------------------------------------------------------------------
    def provider(self, claims: dict, **oidc) -> list:
        asked = []

        def fake(url, *, method="GET", headers=None, body=None, timeout=10.0, verify_ssl=True):
            asked.append((url, verify_ssl))
            if url.endswith("/.well-known/openid-configuration"):
                return {"authorization_endpoint": "https://idp.example/auth", "token_endpoint": "https://idp.example/token", "userinfo_endpoint": "https://idp.example/me"}
            part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
            return {"id_token": f"h.{part}.s", "access_token": "a"} if url.endswith("/token") else {}
        self.patch(sso, "fetch_json", fake)
        self.settings(oidc={"enabled": True, "issuerUrl": "https://idp.example", "clientId": "syn", "clientSecret": "syn-secret", "adminEmails": "boss@example.com", **oidc})
        return asked

    def start(self) -> tuple[str, str]:
        """(state, the browser's cookies)"""
        st, _, hdr = self.get("/api/v35/oidc/login")
        self.assertEqual(st, 302)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(hdr["Location"]).query)
        self.assertTrue(q["redirect_uri"][0].endswith("/api/v35/oidc/callback"))
        return q["state"][0], "; ".join(c.split(";")[0] for c in hdr.get_all("Set-Cookie") or [])

    def test_single_sign_on(self) -> None:
        self.business()
        asked = self.provider({"preferred_username": "boss", "email": "boss@example.com", "name": "Boss"})
        state, cookies = self.start()
        st, page, hdr = self.get(f"/api/v35/oidc/callback?code=c&state={state}", Cookie=cookies)
        self.assertEqual((st, hdr["Location"]), (200, None))  # not in an address: those end up in proxy logs
        self.assertNotIn("bm_token", (ROOT / "modules/core/lannoc-sso.js").read_text(encoding="utf-8"))  # nor taken from a link
        tok = re.search(r'"(lmb_[^"]+)"', page).group(1)
        self.assertEqual(self.as_user(tok, "GET", "/api/v34/business/me")[1]["user"]["groups"], ["Administrators"])
        self.assertIn("HttpOnly", hdr["Set-Cookie"])
        self.assertEqual({v for _, v in asked}, {True})  # the provider's certificate is checked
        self.assertEqual(self.get(f"/api/v35/oidc/callback?code=c&state={state}", Cookie=cookies)[0], 302)  # once

    def test_single_sign_on_started_in_another_browser_is_refused(self) -> None:
        self.business()
        self.provider({"preferred_username": "mallory"})
        state, _ = self.start()
        self.assertEqual(self.get(f"/api/v35/oidc/callback?code=c&state={state}")[2]["Location"], "/#sign-in-error=signInErrSsoState")

    def test_return_address_with_built_in_https(self) -> None:
        self.business()
        self.provider({})
        self.patch(ssl, "SSLSocket", socket.socket)  # as if this connection were HTTPS
        _, _, hdr = self.get("/api/v35/oidc/login")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(hdr["Location"]).query)
        self.assertTrue(q["redirect_uri"][0].startswith("https://127.0.0.1"), q["redirect_uri"])
        self.assertIn("Secure", hdr["Set-Cookie"])

    def test_own_certificate_authority_can_be_allowed(self) -> None:
        self.business()
        asked = self.provider({}, verifySsl=False)
        self.start()
        self.assertEqual({v for _, v in asked}, {False})
        self.assertIs(self.call("GET", "/api/v35/oidc/config")[1]["config"].get("verifySsl"), False)
        self.assertIs(self.call("POST", "/api/v35/oidc/config", {"verifySsl": True})[1]["config"].get("verifySsl"), True)

    def test_single_sign_on_does_not_take_over_the_admin_account(self) -> None:
        cfg = self.business()
        self.provider({"preferred_username": "admin", "email": "someone@example.com"})
        state, cookies = self.start()
        self.assertEqual(self.get(f"/api/v35/oidc/callback?code=c&state={state}", Cookie=cookies)[2]["Location"], "/#sign-in-error=signInErrSsoAdmin")
        with bm.open_db_client(cfg["dsn"]) as db:
            got = db.query("SELECT g.name FROM lanmap_user_groups ug JOIN lanmap_security_groups g ON g.id = ug.group_id JOIN lanmap_users u ON u.id = ug.user_id WHERE u.username = 'admin';")
        self.assertEqual([r["name"] for r in got], ["Administrators"])

    def test_single_sign_on_settings_before_sign_in(self) -> None:
        self.provider({}, providerPreset="google")
        st, res = self.call("GET", "/api/v35/oidc/config", token=False)
        self.assertEqual((st, res["config"]["enabled"], res["config"]["providerPreset"]), (200, True, "google"))
        self.assertNotIn("boss@example.com", json.dumps(res))
        full = self.call("GET", "/api/v35/oidc/config")[1]["config"]
        self.assertEqual((full["adminEmails"], full["hasSecret"]), ("boss@example.com", True))
        self.assertNotIn("syn-secret", json.dumps(full))
        self.assertEqual(self.call("POST", "/api/v35/oidc/config", {"enabled": False}, token=False)[0], 401)

    # --- found when the sign-in was read again -----------------------------------------------------------------------
    def back(self, state: str, cookies: str, more: str = "&code=c") -> tuple[int, str, str]:
        """The provider sends the browser back: (status, page, Location)"""
        st, page, hdr = self.get(f"/api/v35/oidc/callback?state={state}{more}", Cookie=cookies)
        return st, page, str(hdr["Location"] or "")

    def with_code(self, name: str, tok: str) -> str:
        """Turns 2FA on for the account and gives its secret."""
        secret = self.as_user(tok, "POST", "/api/v37/totp/setup", {"username": name})[1]["secret"]
        self.assertEqual(self.as_user(tok, "POST", "/api/v37/totp/enable", {"username": name, "code": self.earlier(secret)})[0], 200)
        return secret

    def test_an_email_address_the_provider_has_not_checked_gives_no_rights(self) -> None:
        self.business()
        for said in (False, "false"):
            self.provider({"preferred_username": "mallory", "email": "boss@example.com", "email_verified": said})
            st, page, where = self.back(*self.start())
            self.assertEqual((st, where, "lmb_" in page), (302, "/#sign-in-error=signInErrSsoEmail", False), said)
        self.provider({"preferred_username": "boss", "email": "boss@example.com", "email_verified": True})
        self.assertIn("lmb_", self.back(*self.start())[1])
        # Keycloak and Authentik mark every address so by default: that must not lock out people whose rights come from groups.
        self.provider({"preferred_username": "eve", "email": "eve@example.com", "email_verified": False, "groups": ["Operators"]})
        self.assertIn("lmb_", self.back(*self.start())[1])

    def test_the_client_secret_does_not_follow_a_redirect(self) -> None:
        got = []

        class Provider(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                got.append(self.path)
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def do_GET(self) -> None:
                got.append((self.path, self.headers.get("Authorization")))
                self.send_response(302 if self.path != "/elsewhere" else 200)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *a) -> None:
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        for kw in ({"method": "POST", "body": b"client_secret=syn"}, {"headers": {"Authorization": "Bearer syn"}}):
            with self.assertRaises(ValueError):
                sso.fetch_json(base + "/token", **kw)
        self.assertEqual(got, ["/token", ("/token", "Bearer syn")])

    def test_a_code_works_once(self) -> None:
        self.business(ann="Viewers")
        secret = self.with_code("ann", self.login("ann")[1]["token"])
        code = self.code(secret)
        self.assertEqual(self.login("ann", code=code)[0], 200)
        st, res = self.login("ann", code=code)
        self.assertEqual((st, res.get("error_key")), (401, "signInErrCodeUsed"))

    def test_own_2fa_is_not_turned_off_or_replaced_without_a_code(self) -> None:
        self.business(ann="Viewers", uma="Administrators")
        ann, uma = (self.login(n)[1]["token"] for n in ("ann", "uma"))
        secret = self.with_code("ann", ann)
        for path in ("disable", "setup"):
            st, res = self.as_user(ann, "POST", f"/api/v37/totp/{path}", {})
            self.assertEqual((st, res.get("error_key")), (400, "signInErrCodeNeeded"), path)
            self.assertEqual(self.as_user(ann, "POST", f"/api/v37/totp/{path}", {"code": "000000"})[0], 400, path)
        self.assertTrue(self.as_user(ann, "GET", "/api/v37/totp/status")[1]["enabled"])
        self.assertEqual(self.as_user(ann, "POST", "/api/v37/totp/disable", {"code": self.code(secret)})[0], 200)
        self.with_code("uma", uma)  # may manage accounts, but this is their own
        self.assertEqual(self.as_user(uma, "POST", "/api/v37/totp/disable", {"username": "UMA"})[0], 400)

    def test_guesses_at_the_code_to_turn_2fa_off_are_limited(self) -> None:
        self.business(ann="Viewers")
        ann = self.login("ann")[1]["token"]
        self.with_code("ann", ann)
        got = [self.as_user(ann, "POST", "/api/v37/totp/disable", {"code": f"{i:06d}"})[0] for i in range(9)]
        self.assertEqual((got[0], got[-1]), (400, 429))

    def test_2fa_belongs_to_an_account_that_exists(self) -> None:
        st, res = self.call("POST", "/api/v37/totp/setup", {})  # only the Admin PIN: its sign-in never asks for a code
        self.assertEqual((st, res.get("error_key")), (400, "totpErrNeedsBm"))
        self.business(ann="Viewers")
        self.assertEqual(self.call("POST", "/api/v37/totp/setup", {"username": "nobody"})[1].get("error_key"), "bmErrNoUser")
        self.with_code("ann", self.login("ann")[1]["token"])
        rows = self.call("GET", "/api/v34/business/users")[1]["users"]
        self.assertEqual({u["username"]: u.get("twoFactor") for u in rows}, {"admin": False, "ann": True})
        uid = next(u["id"] for u in rows if u["username"] == "ann")
        self.assertEqual(self.call("POST", "/api/v34/business/users/delete", {"id": uid})[0], 200)
        self.call("POST", "/api/v34/business/users", {"username": "ann", "password": PW, "groupIds": []})
        self.assertEqual(self.login("ann")[0], 200)  # someone new with the same name does not get the old code

    def test_who_has_2fa_is_not_told_to_strangers(self) -> None:
        self.business(ann="Viewers")
        self.with_code("ann", self.login("ann")[1]["token"])
        self.addCleanup(self.call, "POST", "/api/v37/security/require-login", {"requireLogin": True})
        self.call("POST", "/api/v37/security/require-login", {"requireLogin": False})
        self.assertFalse(self.call("GET", "/api/v37/totp/status?username=ann", token=False)[1].get("enabled"))
        self.assertTrue(self.call("GET", "/api/v37/totp/status?username=ann")[1]["enabled"])

    def test_the_lock_button_ends_the_session_of_an_account(self) -> None:
        self.business(ann="Viewers")
        tok = self.login("ann")[1]["token"]
        self.assertEqual(self.as_user(tok, "POST", "/api/auth/lock", {})[0], 200)
        self.assertEqual(self.as_user(tok, "GET", "/api/topology")[0], 401)
        self.assertIn("/api/auth/lock", (ROOT / "modules" / "core" / "lannoc-mobile-auth.js").read_text(encoding="utf-8"))  # the phone only forgot its token

    def test_a_request_that_does_not_say_what_it_wants_changes_nothing(self) -> None:
        self.addCleanup(self.call, "POST", "/api/v37/security/require-login", {"requireLogin": True})
        for body in ({}, {"requireLogin": "false"}, {"requireLogin": None}):
            self.assertEqual(self.call("POST", "/api/v37/security/require-login", body)[0], 400, body)
        self.assertEqual(self.call("GET", "/api/topology", token=False)[0], 401)
        key = self.call("POST", "/api/auth/api-key", {})[1]["apiKey"]
        self.assertEqual(self.call("POST", "/api/auth/api-key", {"action": "status"})[0], 400)
        self.assertEqual(self.raw("GET", "/api/settings", token=False, headers={"X-Api-Key": key})[0], 200)
        self.call("POST", "/api/auth/api-key", {"action": "revoke"})

    def test_single_sign_on_needs_business_mode(self) -> None:
        self.provider({"preferred_username": "boss"})
        self.assertFalse(self.call("GET", "/api/v37/security/require-login", token=False)[1]["oidcEnabled"])
        self.assertEqual(self.get("/api/v35/oidc/login")[2]["Location"], "/#sign-in-error=signInErrSsoOff")
        self.assertTrue(self.call("POST", "/api/v35/oidc/config", {"enabled": True})[1]["config"]["needsBusinessMode"])

    def test_a_failed_single_sign_on_comes_back_to_the_page(self) -> None:
        self.business()
        self.provider({"preferred_username": "boss", "email": "boss@other.example"}, allowedDomain="example.com")
        self.assertEqual(self.back(*self.start())[2], "/#sign-in-error=signInErrSsoDomain")
        self.assertEqual(self.back(self.start()[0], "")[2], "/#sign-in-error=signInErrSsoState")
        self.assertEqual(self.back(*self.start(), more="&error=access_denied")[2], "/#sign-in-error=signInErrSsoCancelled")

        def down(url, **kw):
            raise RuntimeError("HTTP 500: internal detail of idp.example")
        with mock.patch.object(sso, "fetch_json", down):
            st, page, hdr = self.get("/api/v35/oidc/login")
        self.assertEqual((st, hdr["Location"], "internal detail" in page), (302, "/#sign-in-error=signInErrSsoProvider", False))

    def test_groups_are_not_lost_when_the_provider_does_not_answer(self) -> None:
        cfg = self.business(boss="Administrators")
        self.provider({"preferred_username": "boss"})
        real = sso.fetch_json

        def no_groups(url, **kw):
            if url.endswith("/me"):
                raise RuntimeError("HTTP 503")
            return real(url, **kw)
        self.patch(sso, "fetch_json", no_groups)
        self.assertEqual(self.back(*self.start())[2], "/#sign-in-error=signInErrSsoProvider")
        self.assertEqual(self.groups(cfg, "boss"), ["Administrators"])

    def groups(self, cfg: dict, name: str) -> list[str]:
        with bm.open_db_client(cfg["dsn"]) as db:
            return [r["name"] for r in db.query(f"SELECT g.name FROM lanmap_user_groups ug JOIN lanmap_security_groups g ON g.id = ug.group_id JOIN lanmap_users u ON u.id = ug.user_id WHERE u.username = '{name}';")]

    def test_single_sign_on_does_not_remove_the_last_administrator(self) -> None:
        cfg = self.business(boss="Administrators")
        with bm.open_db_client(cfg["dsn"]) as db:
            db.query("UPDATE lanmap_users SET is_active = FALSE WHERE username = 'admin';")
            db.query("UPDATE lanmap_users SET oidc_sub = 'https://idp.example|boss-1' WHERE username = 'boss';")
        self.provider({"preferred_username": "boss", "iss": "https://idp.example", "sub": "boss-1"})
        self.assertEqual(self.back(*self.start())[2], "/#sign-in-error=signInErrSsoLastAdmin")
        self.assertEqual(self.groups(cfg, "boss"), ["Administrators"])

    def test_single_sign_on_settings_that_cannot_work(self) -> None:
        self.provider({})
        for body in ({"issuerUrl": ""}, {"clientId": ""}, {"issuerUrl": "https://login.microsoftonline.com/<TENANT_ID>/v2.0"}, {"issuerUrl": "idp"}):
            st, res = self.call("POST", "/api/v35/oidc/config", {"enabled": True, **body})
            self.assertEqual((st, res.get("error_key")), (400, "oidcErrAddress"), body)
        self.assertTrue(self.call("POST", "/api/v35/oidc/config", {"issuerUrl": "https://idp.example/"})[1]["config"]["hasSecret"])
        self.assertFalse(self.call("POST", "/api/v35/oidc/config", {"issuerUrl": "https://other.example"})[1]["config"]["hasSecret"])  # not sent to a new address

    def test_a_step_up_that_fails_is_told_to_the_window_that_waits(self) -> None:
        self.business(boss="Administrators")
        self.provider({"preferred_username": "boss"})
        tok = self.login("boss")[1]["token"]
        st, res = self.as_user(tok, "POST", "/api/v56/rmm-agent/step-up/sso-start", {})
        self.assertEqual(st, 200, res)
        state = urllib.parse.parse_qs(urllib.parse.urlparse(res["url"]).query)["state"][0]
        self.back(state, "", "&error=access_denied")
        got = self.as_user(tok, "GET", f"/api/v56/rmm-agent/step-up/sso-result?ticket={res['ticket']}")[1]
        self.assertEqual((got["pending"], (got["result"] or {}).get("error_key")), (False, "signInErrSsoCancelled"))

    def test_started_sign_ins_do_not_pile_up(self) -> None:
        self.business()
        self.provider({})
        self.patch(sso, "_OIDC_STATES", {str(i): {"createdAt": time.time()} for i in range(3000)})
        self.start()
        self.assertLessEqual(len(sso._OIDC_STATES), 1000)

    def test_an_unknown_name_takes_as_long_as_a_wrong_password(self) -> None:
        self.business(ann="Viewers")
        checked = []
        real = bm._verify_password
        self.patch(bm, "_verify_password", lambda pw, stored: checked.append(stored) or real(pw, stored))
        self.login("ann", "wrong")
        self.login("nobody" + "x" * 5000)
        self.assertEqual(len(checked), 2)
        with bm.open_db_client(self.sm._read_settings_file()["businessMode"]["dsn"]) as db:
            names = [r["username"] for r in db.query("SELECT username FROM lanmap_audit_log WHERE action = 'auth.login_failed';")]
        self.assertLessEqual(max(map(len, names)), 120)

    def test_refusals_can_be_translated(self) -> None:
        got = {}
        for name, path, body, tok in (("wrong", "/api/auth/unlock", {"pin": "wrong"}, False), ("short", "/api/auth/set-pin", {"newPin": "1"}, None),
                                      ("space", "/api/auth/set-pin", {"newPin": " secret-pin-1"}, None), ("current", "/api/auth/set-pin", {"newPin": "another-pin-1"}, False),
                                      ("set", "/api/auth/setup", {"setupToken": "x", "newPin": "another-pin-1"}, False), ("key", "/api/auth/api-key", {}, False)):
            res = self.call("POST", path, body, token=False)[1] if tok is False else self.call("POST", path, body)[1]
            got[name] = res.get("error_key")
        self.assertEqual(got, {"wrong": "invalidPin", "short": "authPinTooShort", "space": "authPinSpaces", "current": "authErrCurrentPin",
                               "set": "authPinAlreadySet", "key": "apiKeyErrUnlock"})
        for i in range(8):
            res = self.call("POST", "/api/auth/unlock", {"pin": "wrong"}, token=False)[1]
        self.assertEqual((res["error_key"], res["error_params"]["s"]), ("authTooManyAttempts", res["retryAfterSec"]))
        self.business(ann="Viewers")
        for i in range(8):
            res = self.login("ann", "wrong")[1]
        self.assertEqual((res["error_key"], res["error_params"]["s"]), ("authTooManyAttempts", res["retryAfterSec"]))
        self.assertEqual(self.login("")[1].get("error_key"), "signInErrEmpty")


if __name__ == "__main__":
    unittest.main()
