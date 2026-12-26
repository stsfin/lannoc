"""Synthetic live-HTTP tests for phone Web Push Approve/Deny step-up confirmations."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from unittest import mock

import lannoc_rmm_step_up as su
import lannoc_webpush as wp
from live_server import LiveServerCase


class TestStepUpWebPush(LiveServerCase):
    def tearDown(self) -> None:
        for s in wp.list_subscriptions(self.sm.DATA_DIR):
            wp.delete_subscription(self.sm.DATA_DIR, s["id"])

    def _seed_sub(self, actor: str = "Admin PIN", confirmed: bool = True, n: int = 1) -> str:
        res = wp.save_subscription(self.sm.DATA_DIR, actor, {
            "endpoint": f"https://push.example.test/sub-stepup-{n}",
            "keys": {
                "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                "auth": "BTBZMqHH6r4Tts7J_aSIgg",
            },
            "label": "Test Phone",
        }, confirmed=confirmed)
        self.assertTrue(res["ok"], res)
        return res["id"]

    def test_step_up_push_approve_issues_usable_token_and_deny_blocks(self) -> None:
        self._seed_sub()
        captured: list[dict] = []

        def fake_send(data_dir, payload_or_fn, ttl=0, only=None):
            subs = [s for s in wp._load_subs(data_dir) if only is None or only(s)]
            for s in subs:
                p = payload_or_fn(s) if callable(payload_or_fn) else payload_or_fn
                captured.append(p)
            return {"ok": True, "sent": len(subs), "failed": 0}

        with mock.patch.object(wp, "send_webpush", side_effect=fake_send):
            st, methods = self.call("GET", "/api/v56/rmm-agent/step-up/methods")
            self.assertEqual(st, 200)
            self.assertTrue(methods["push"])

            st, start = self.call("POST", "/api/v56/rmm-agent/step-up/push-start", {"action_label": "Restart service"})
            self.assertEqual(st, 200, start)
            self.assertEqual(start["sent"], 1)
            rid = start["request_id"]
            self.assertEqual(len(captured), 1)
            action_tok = captured[0]["actionToken"]

            # Still pending before tap
            st, poll0 = self.call("GET", f"/api/v56/rmm-agent/step-up/push-result?id={rid}")
            self.assertEqual((st, poll0["status"]), (200, "pending"))

            # Tampered token rejected
            st_bad, _ = self.call("POST", "/api/v62/webpush/action", {"id": rid, "kind": "step_up", "decision": "approve", "token": "bad.9999999999.sig"}, token="")
            self.assertEqual(st_bad, 403)

            # Valid phone Approve tap (public endpoint authenticated by signed actionToken)
            st_ok, ans = self.call("POST", "/api/v62/webpush/action", {"id": rid, "kind": "step_up", "decision": "approve", "token": action_tok}, token="")
            self.assertEqual((st_ok, ans["status"]), (200, "approved"))

            # Polling returns usable step_up_token once, then consumes it
            st1, poll1 = self.call("GET", f"/api/v56/rmm-agent/step-up/push-result?id={rid}")
            self.assertEqual((st1, poll1["status"]), (200, "approved"))
            tok = poll1["result"]["step_up_token"]
            self.assertIsNotNone(su.verify_step_up_token(tok, "Admin PIN"))

            st2, poll2 = self.call("GET", f"/api/v56/rmm-agent/step-up/push-result?id={rid}")
            self.assertEqual((st2, poll2["status"]), (200, "expired"))

            # Deny flow
            st, start2 = self.call("POST", "/api/v56/rmm-agent/step-up/push-start", {"action_label": "Delete backup"})
            rid2 = start2["request_id"]
            tok2 = captured[-1]["actionToken"]
            st_d, ans_d = self.call("POST", "/api/v62/webpush/action", {"id": rid2, "kind": "step_up", "decision": "deny", "token": tok2}, token="")
            self.assertEqual((st_d, ans_d["status"]), (200, "denied"))
            st3, poll3 = self.call("GET", f"/api/v56/rmm-agent/step-up/push-result?id={rid2}")
            self.assertEqual((st3, poll3["status"], poll3["result"]), (200, "denied", None))

    def _sign_up(self, **extra) -> dict:
        body = {"subscription": {"endpoint": "https://push.example.test/own-1", "keys": {
            "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4", "auth": "BTBZMqHH6r4Tts7J_aSIgg"}}, **extra}
        st, res = self.call("POST", "/api/v62/webpush/subscribe", body)
        self.assertEqual(st, 200, res)
        return wp.list_subscriptions(self.sm.DATA_DIR)[0]

    def test_a_browser_signed_up_with_only_a_session_cannot_confirm(self) -> None:
        self.assertFalse(self._sign_up()["confirms"])
        self.assertFalse(self.call("GET", "/api/v56/rmm-agent/step-up/methods")[1]["push"])
        self.assertNotEqual(self.call("POST", "/api/v56/rmm-agent/step-up/push-start", {"action_label": "x"})[1].get("sent"), 1)
        # A forged answer from that browser: its token is genuine, but it has no right to confirm.
        rec = su.create_push_step_up(self.sm.DATA_DIR, "Admin PIN")
        rid = rec["request_id"]
        self.assertEqual(rec["sent"], 0)
        sub = wp._load_subs(self.sm.DATA_DIR)[0]
        tok = wp.issue_push_action_token(self.sm.DATA_DIR, sub["id"], rid)
        self.assertNotEqual(self.call("POST", "/api/v62/webpush/action", {"id": rid, "decision": "approve", "token": tok}, token="")[0], 200)
        # With a confirmation it can, and signing up again later without one keeps that.
        stp = self.call("POST", "/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})[1]["step_up_token"]
        self.assertTrue(self._sign_up(step_up_token=stp)["confirms"])
        self.assertTrue(self._sign_up()["confirms"])
        self.assertTrue(self.call("GET", "/api/v56/rmm-agent/step-up/methods")[1]["push"])

    def test_the_phone_of_somebody_else_is_not_asked_and_cannot_answer(self) -> None:
        self._seed_sub(actor="someone-else", n=2)
        self.assertFalse(self.call("GET", "/api/v56/rmm-agent/step-up/methods")[1]["push"])
        self.assertFalse(wp.can_confirm(self.sm.DATA_DIR, "Admin PIN"))
        rec = su.create_push_step_up(self.sm.DATA_DIR, "Admin PIN")
        rid = rec["request_id"]
        self.assertEqual(rec["sent"], 0)
        self.assertFalse(su.answer_push_step_up(self.sm.DATA_DIR, rid, "approve", "someone-else")["ok"])


if __name__ == "__main__":
    unittest.main()
