"""Synthetic live-HTTP tests for phone Web Push Approve/Deny step-up confirmations."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest
from unittest import mock

import lannoc_rmm_step_up as su
import lannoc_webpush as wp
from live_server import LiveServerCase


class TestStepUpWebPush(LiveServerCase):
    def _seed_sub(self) -> str:
        res = wp.save_subscription(self.sm.DATA_DIR, "Admin PIN", {
            "endpoint": "https://push.example.test/sub-stepup-1",
            "keys": {
                "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                "auth": "BTBZMqHH6r4Tts7J_aSIgg",
            },
            "label": "Test Phone",
        })
        self.assertTrue(res["ok"], res)
        return res["id"]

    def test_step_up_push_approve_issues_usable_token_and_deny_blocks(self) -> None:
        sub_id = self._seed_sub()
        captured: list[dict] = []

        def fake_send(data_dir, payload_or_fn):
            subs = wp._load_subs(data_dir)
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


if __name__ == "__main__":
    unittest.main()
