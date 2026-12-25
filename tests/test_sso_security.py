"""Tests for SSO `sub` account binding and strict `auth_time` enforcement on SSO step-up."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
for _sub in ("core", "rmm"):
    _p = os.path.join(ROOT, "modules", _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import business_mode  # noqa: E402
import lannoc_sso  # noqa: E402


class TestSsoSubBinding(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.td.name, "bm_sso.sqlite3")
        self.saved = {
            "businessMode": {
                "enabled": True,
                "dsn": f"sqlite:///{self.db_path}",
                "sessionTtlHours": 24,
            }
        }
        # Initialize schema + default admin user
        with business_mode.open_db_client(self.saved["businessMode"]["dsn"]) as pg:
            business_mode.ensure_schema(pg)

    def tearDown(self):
        self.td.cleanup()

    def test_provisions_and_reuses_same_sub_even_after_rename(self):
        sub = "https://idp.example.com|user-1001"
        tok1 = business_mode.login_or_provision_oidc_user(
            self.saved, "alice", "Alice Example", "Operators", oidc_sub=sub
        )
        self.assertTrue(tok1)
        # Re-login with same sub, different username / display name -> matches existing user by sub
        tok2 = business_mode.login_or_provision_oidc_user(
            self.saved, "alice.new", "Alice Renamed", "Operators", oidc_sub=sub
        )
        self.assertTrue(tok2)
        with business_mode.open_db_client(self.saved["businessMode"]["dsn"]) as pg:
            rows = pg.query("SELECT username, display_name, oidc_sub FROM lanmap_users WHERE oidc_sub = 'https://idp.example.com|user-1001';")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["display_name"], "Alice Renamed")

    def test_refuses_different_sub_for_existing_sso_username(self):
        business_mode.login_or_provision_oidc_user(
            self.saved, "bob", "Bob One", "Operators", oidc_sub="https://idp.example.com|bob-1"
        )
        with self.assertRaises(business_mode.SignInError) as ctx:
            business_mode.login_or_provision_oidc_user(
                self.saved, "bob", "Bob Two", "Operators", oidc_sub="https://idp.example.com|bob-2"
            )
        self.assertEqual(ctx.exception.error_key, "signInErrSsoSubMismatch")

    def test_refuses_sso_takeover_of_local_account_and_builtin_admin(self):
        # Create a local account via upsert_user
        business_mode.upsert_user(
            self.saved,
            {"username": "carol", "displayName": "Carol Local", "password": "LocalPassword123!", "active": True},
        )
        with self.assertRaises(business_mode.SignInError) as ctx:
            business_mode.login_or_provision_oidc_user(
                self.saved, "carol", "Carol SSO", "Operators", oidc_sub="https://idp.example.com|carol-99"
            )
        self.assertEqual(ctx.exception.error_key, "signInErrSsoSubMismatch")

        # Built-in seeded admin is also tagged local -> refused even for Administrators group
        with self.assertRaises(business_mode.SignInError) as ctx2:
            business_mode.login_or_provision_oidc_user(
                self.saved, "admin", "Fake Admin", "Administrators", oidc_sub="https://idp.example.com|admin-99"
            )
        self.assertEqual(ctx2.exception.error_key, "signInErrSsoSubMismatch")

    def test_legacy_unbound_sso_row_gets_bound_on_first_login(self):
        # Simulate pre-upgrade row with empty oidc_sub
        with business_mode.open_db_client(self.saved["businessMode"]["dsn"]) as pg:
            pg.query(
                "INSERT INTO lanmap_users (username, display_name, password_hash, is_active, oidc_sub) "
                "VALUES ('dave', 'Dave Legacy', 'x', TRUE, '');"
            )
        tok = business_mode.login_or_provision_oidc_user(
            self.saved, "dave", "Dave Legacy", "Operators", oidc_sub="https://idp.example.com|dave-7"
        )
        self.assertTrue(tok)
        # Subsequent login with a different sub must now be refused
        with self.assertRaises(business_mode.SignInError) as ctx:
            business_mode.login_or_provision_oidc_user(
                self.saved, "dave", "Dave Other", "Operators", oidc_sub="https://idp.example.com|dave-8"
            )
        self.assertEqual(ctx.exception.error_key, "signInErrSsoSubMismatch")


class TestSsoStepUpAuthTime(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.req = SimpleNamespace(data_dir=self.td.name)

    def tearDown(self):
        self.td.cleanup()

    def test_step_up_accepts_fresh_auth_time(self):
        now = time.time()
        res = lannoc_sso._step_up_result(
            self.req,
            {
                "username": "alice",
                "stepUpUser": "alice",
                "stepUpGroup": "ugrp_admins",
                "stepUpStartedAt": now - 5,
                "authTime": now - 2,
            },
        )
        self.assertTrue(res.get("ok"), res)
        self.assertTrue(res.get("step_up_token"))

    def test_step_up_refuses_stale_auth_time(self):
        now = time.time()
        res = lannoc_sso._step_up_result(
            self.req,
            {
                "username": "alice",
                "stepUpUser": "alice",
                "stepUpStartedAt": now,
                "authTime": now - 600,
            },
        )
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("error_key"), "stepUpErrNotFresh")

    def test_step_up_refuses_missing_auth_time(self):
        now = time.time()
        res = lannoc_sso._step_up_result(
            self.req,
            {
                "username": "alice",
                "stepUpUser": "alice",
                "stepUpStartedAt": now,
                "authTime": None,
            },
        )
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("error_key"), "stepUpErrNoAuthTime")


if __name__ == "__main__":
    unittest.main()
