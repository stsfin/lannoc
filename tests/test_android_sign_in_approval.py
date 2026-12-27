import _paths  # noqa: F401

import unittest
from unittest import mock

import business_mode as bm
import z9_android_companion as ac
import z9_totp as totp
from live_server import LiveServerCase


class AndroidSignInApprovalTests(LiveServerCase):
    def setUp(self) -> None:
        # Enable Business Mode with SQLite in this test's temporary data folder and create 2FA user "alice" and "bob".
        dsn = f"sqlite:///{(self.d / 'bm_signin.sqlite3').as_posix()}"
        st_cur = self.sm._read_settings_file()
        st_cur["businessMode"] = {
            "enabled": True,
            "dsn": dsn,
            "sessionTtlHours": 24,
            "totpUsers": {},
        }
        with bm.open_db_client(dsn) as db:
            bm.ensure_schema(db)
            adm_gid = db.query("SELECT id FROM lanmap_security_groups WHERE name = 'Administrators';")[0]["id"]
            for name in ("alice", "bob"):
                if not db.query(f"SELECT id FROM lanmap_users WHERE username = '{name}';"):
                    db.query(
                        f"INSERT INTO lanmap_users (username, display_name, password_hash, is_active) "
                        f"VALUES ('{name}', '{name.title()}', {bm.sql_lit(bm._hash_password('StrongPass!2026'))}, TRUE);"
                    )
                    uid = db.query(f"SELECT id FROM lanmap_users WHERE username = '{name}';")[0]["id"]
                    db.query(f"INSERT INTO lanmap_user_groups (user_id, group_id) VALUES ({int(uid)}, {int(adm_gid)});")
        setup_res = totp.setup_user_totp(st_cur, "alice")
        self.alice_secret = setup_res["secret"]
        code_now = totp._totp_at(self.alice_secret, int(__import__("time").time()) // 30)
        totp.enable_user_totp(st_cur, "alice", code_now)
        self.sm._write_settings_file(st_cur)
        self.sm.load_runtime_settings()

        # Pair a confirming Android Companion phone for alice and another for bob.
        p1 = ac.start_pairing(self.d, st_cur, actor="alice", base_url=self.base, confirms=True)
        c1 = ac.complete_pairing(self.d, st_cur, p1["code"], "Alice Pixel")
        self.alice_phone_tok = c1["token"]

        p2 = ac.start_pairing(self.d, st_cur, actor="bob", base_url=self.base, confirms=True)
        c2 = ac.complete_pairing(self.d, st_cur, p2["code"], "Bob Pixel")
        self.bob_phone_tok = c2["token"]

    def test_sign_in_approval_happy_path_mismatch_wrong_user_and_replay(self):
        # 1. Password-only login triggers number-matching sign-in approval push.
        st, r1 = self.call("POST", "/api/v34/business/login", {"username": "alice", "password": "StrongPass!2026"}, token=False)
        self.assertEqual(st, 401)
        self.assertTrue(r1.get("requiresTotp"))
        ap = r1.get("signInApproval")
        self.assertIsInstance(ap, dict)
        self.assertTrue(ap["id"].startswith("sin_"))
        self.assertEqual(len(ap["number"]), 2)

        # Verify SSE replay buffer carries 3 options and NEVER exposes the secret correct number directly.
        ev = next((e for e in reversed(ac._RECENT_EVENTS) if e.get("approvalId") == ap["id"]), None)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["kind"], "sign_in")
        self.assertEqual(len(ev["options"]), 3)
        self.assertIn(ap["number"], ev["options"])
        self.assertNotIn("number", ev)

        # 2. Polling status with wrong secret returns 404; right secret returns pending.
        st, _ = self.call("POST", "/api/v34/business/login/approval-status", {"id": ap["id"], "secret": "wrong"}, token=False)
        self.assertEqual(st, 404)
        st, ps = self.call("POST", "/api/v34/business/login/approval-status", {"id": ap["id"], "secret": ap["secret"]}, token=False)
        self.assertEqual(st, 200)
        self.assertEqual(ps["status"], "pending")

        # 3. Bob's phone cannot approve Alice's sign-in (403).
        st, _ = self.call(
            "POST",
            "/api/v64/android-companion/action",
            {"id": ap["id"], "kind": "sign_in", "decision": "approve", "number": ap["number"]},
            token=False,
            headers={"Authorization": f"Bearer {self.bob_phone_tok}"},
        )
        self.assertEqual(st, 403)

        # 4. Alice's phone approves with the matching number -> 200 approved.
        st, act = self.call(
            "POST",
            "/api/v64/android-companion/action",
            {"id": ap["id"], "kind": "sign_in", "decision": "approve", "number": ap["number"]},
            token=False,
            headers={"Authorization": f"Bearer {self.alice_phone_tok}"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(act["status"], "approved")

        st, ps2 = self.call("POST", "/api/v34/business/login/approval-status", {"id": ap["id"], "secret": ap["secret"]}, token=False)
        self.assertEqual(st, 200)
        self.assertEqual(ps2["status"], "approved")

        # 5. Browser completes login with approvalId + approvalSecret -> receives Business Mode session token.
        st, ok_login = self.call(
            "POST",
            "/api/v34/business/login",
            {"username": "alice", "password": "StrongPass!2026", "approvalId": ap["id"], "approvalSecret": ap["secret"]},
            token=False,
        )
        self.assertEqual(st, 200)
        self.assertTrue(ok_login["ok"])
        self.assertTrue(str(ok_login.get("token") or "").startswith("lmb_"))

        # 6. Replaying the same approvalId fails (single-use).
        st, _ = self.call(
            "POST",
            "/api/v34/business/login",
            {"username": "alice", "password": "StrongPass!2026", "approvalId": ap["id"], "approvalSecret": ap["secret"]},
            token=False,
        )
        self.assertEqual(st, 401)

    def test_wrong_number_denies_and_totp_fallback_still_works(self):
        st, r1 = self.call("POST", "/api/v34/business/login", {"username": "alice", "password": "StrongPass!2026"}, token=False)
        self.assertEqual(st, 401)
        ap = r1["signInApproval"]
        wrong_num = "00" if ap["number"] != "00" else "99"

        # Wrong number from Alice's phone -> 400 and challenge marked denied.
        st, _ = self.call(
            "POST",
            "/api/v64/android-companion/action",
            {"id": ap["id"], "kind": "sign_in", "decision": "approve", "number": wrong_num},
            token=False,
            headers={"Authorization": f"Bearer {self.alice_phone_tok}"},
        )
        self.assertEqual(st, 400)

        st, ps = self.call("POST", "/api/v34/business/login/approval-status", {"id": ap["id"], "secret": ap["secret"]}, token=False)
        self.assertEqual(st, 200)
        self.assertEqual(ps["status"], "denied")

        # Authenticator TOTP code still works as fallback even when phone is paired (use +1 step in window).
        code_next = totp._totp_at(self.alice_secret, int(__import__("time").time()) // 30 + 1)
        st, ok_totp = self.call(
            "POST",
            "/api/v34/business/login",
            {"username": "alice", "password": "StrongPass!2026", "totpCode": code_next},
            token=False,
        )
        self.assertEqual(st, 200)
        self.assertTrue(ok_totp["ok"])


if __name__ == "__main__":
    unittest.main()
