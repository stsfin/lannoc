"""Tests for pure-Python Web Push (VAPID RFC 8292 + aes128gcm RFC 8291) over live HTTP."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import http.server
import json
import secrets
import threading
import time
import unittest
from typing import Any
from unittest import mock

import business_mode as bm
import z9_mobile_push as mp
import z9_webpush as wp
import live_server
from z9_flow_approvals import create_approval_request, list_approvals
from z9_p256_certs import b64u, generate_p256_key


class TestWebPushCrypto(unittest.TestCase):
    def test_rfc8291_appendix_a_exact_vector(self) -> None:
        # Official RFC 8291 Appendix A test vector
        ua_pub = base64.urlsafe_b64decode("BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4=")
        as_priv_d = int.from_bytes(base64.urlsafe_b64decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw="), "big")
        as_pub = base64.urlsafe_b64decode("BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8=")
        as_x = int.from_bytes(as_pub[1:33], "big")
        as_y = int.from_bytes(as_pub[33:65], "big")
        auth = base64.urlsafe_b64decode("BTBZMqHH6r4Tts7J_aSIgg==")
        salt = base64.urlsafe_b64decode("DGv6ra1nlYgDCS1FRnbzlw==")
        pt = b"When I grow up, I want to be a watermelon"
        expected = base64.urlsafe_b64decode(
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
        )
        ct = wp.encrypt_webpush_payload(pt, ua_pub, auth, as_keypair=(as_priv_d, as_x, as_y), salt=salt, record_size=4096)
        self.assertEqual(ct, expected)

    def test_roundtrip_and_tamper_detection(self) -> None:
        ua_d, ua_x, ua_y = generate_p256_key()
        ua_pub = b"\x04" + ua_x.to_bytes(32, "big") + ua_y.to_bytes(32, "big")
        auth = secrets.token_bytes(16)
        pt = json.dumps({"title": "Alert", "body": "Switch offline"}).encode("utf-8")
        body = wp.encrypt_webpush_payload(pt, ua_pub, auth)
        self.assertEqual(wp.decrypt_webpush_payload(ua_d, ua_pub, auth, body), pt)
        # Flip one bit in ciphertext -> must fail GCM tag verification
        tampered = bytearray(body)
        tampered[-1] ^= 0x01
        with self.assertRaises(ValueError):
            wp.decrypt_webpush_payload(ua_d, ua_pub, auth, bytes(tampered))


class TestWebPushLiveHttp(live_server.LiveServerCase):
    def setUp(self) -> None:
        with wp._LOCK:  # an earlier question may still be on its way out
            (self.d / "webpush_subscriptions.json").unlink(missing_ok=True)
        self.received: list[dict[str, Any]] = []
        self.next_status = 201
        parent = self

        class MockPushHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                pass

            def do_POST(self) -> None:
                ln = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(ln)
                parent.received.append({
                    "path": self.path,
                    "encoding": self.headers.get("Content-Encoding"),
                    "auth": self.headers.get("Authorization"),
                    "ttl": self.headers.get("TTL"),
                    "body": body,
                })
                self.send_response(parent.next_status)
                self.end_headers()

        self.push_srv = http.server.HTTPServer(("127.0.0.1", 0), MockPushHandler)
        threading.Thread(target=self.push_srv.serve_forever, daemon=True).start()
        self.push_url = f"http://127.0.0.1:{self.push_srv.server_address[1]}/push/dev1"

    def tearDown(self) -> None:
        self.push_srv.shutdown()
        self.push_srv.server_close()

    def test_subscribe_send_decrypt_and_prune_410(self) -> None:
        st_k, vk = self.call("GET", "/api/v62/webpush/vapid-key")
        self.assertEqual(st_k, 200)
        self.assertTrue(vk["ok"])
        self.assertTrue(len(vk["publicKey"]) > 80)

        # Encrypted VAPID private key on disk (never plaintext hex)
        raw_vapid = (self.d / "webpush_vapid.json").read_text(encoding="utf-8")
        self.assertIn("privateKeyEnc", raw_vapid)

        ua_d, ua_x, ua_y = generate_p256_key()
        ua_pub = b"\x04" + ua_x.to_bytes(32, "big") + ua_y.to_bytes(32, "big")
        auth = secrets.token_bytes(16)

        # Reject invalid keys
        st_bad, _ = self.call("POST", "/api/v62/webpush/subscribe", {"endpoint": self.push_url, "keys": {"p256dh": "bad", "auth": "bad"}})
        self.assertEqual(st_bad, 400)

        # Only an administrator signs a browser up: what it gets lets it answer flows
        self.assertEqual(self.call("POST", "/api/v62/webpush/subscribe", {"endpoint": self.push_url}, token=False)[0], 401)
        st_s, sub = self.call("POST", "/api/v62/webpush/subscribe", {
            "label": "Pixel 9",
            "subscription": {"endpoint": self.push_url, "keys": {"p256dh": b64u(ua_pub), "auth": b64u(auth)}},
        })
        self.assertEqual(st_s, 200)
        self.assertTrue(sub["ok"])

        # List redacts keys
        st_l, lst = self.call("GET", "/api/v62/webpush/subscriptions")
        self.assertEqual(st_l, 200)
        self.assertEqual(len(lst["subscriptions"]), 1)
        self.assertNotIn("auth", lst["subscriptions"][0])
        self.assertNotIn("p256dh", lst["subscriptions"][0])
        with mock.patch.dict(self.sm._security_settings, {"requireLogin": False}):  # the map is open to everybody, the list is not
            self.assertEqual(self.call("GET", "/api/v62/webpush/subscriptions", token=False)[1]["subscriptions"], [])
            self.assertEqual(self.call("POST", "/api/v62/webpush/subscribe", {}, token=False)[0], 401)

        # Send test push over live HTTP and decrypt what the mock push service received
        st_t, res = self.call("POST", "/api/v62/webpush/test", {"title": "Z9 Test", "message": "Core switch back online"})
        self.assertEqual(st_t, 200)
        self.assertEqual(res["sent"], 1)
        self.assertEqual(len(self.received), 1)
        msg = self.received[0]
        self.assertEqual(msg["encoding"], "aes128gcm")
        self.assertTrue(str(msg["auth"]).startswith("vapid t="))
        self.assertIn(f", k={vk['publicKey']}", str(msg["auth"]))
        decrypted = json.loads(wp.decrypt_webpush_payload(ua_d, ua_pub, auth, msg["body"]).decode("utf-8"))
        self.assertEqual(decrypted["title"], "Z9 Test")
        self.assertEqual(decrypted["body"], "Core switch back online")

        # Alert delivery helper also sees Web Push as configured and sends through it
        self.assertTrue(mp.is_mobile_push_configured(self.d))
        mp_res = mp.send_mobile_push(self.d, "Host Down", "NAS offline")
        self.assertTrue(mp_res["ok"])
        self.assertIn("webpush(1)", mp_res["sent"])

        # 410 Gone automatically prunes the expired subscription
        self.next_status = 410
        st_g, gone = self.call("POST", "/api/v62/webpush/test", {"title": "Gone", "message": "Should prune"})
        self.assertEqual(st_g, 400)
        self.assertEqual(gone["pruned"], 1)
        _, lst2 = self.call("GET", "/api/v62/webpush/subscriptions")
        self.assertEqual(lst2["subscriptions"], [])

    def _phone(self, **more: Any) -> tuple[str, Any]:
        """A signed-up browser: its id, and a function that reads what the push service got for it."""
        d, x, y = generate_p256_key()
        pub, auth = b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big"), secrets.token_bytes(16)
        url = f"{self.push_url}-{secrets.token_hex(3)}"
        st, res = self.call("POST", "/api/v62/webpush/subscribe", {
            "label": "Phone", "subscription": {"endpoint": url, "keys": {"p256dh": b64u(pub), "auth": b64u(auth)}}, **more})
        self.assertEqual(st, 200, res)

        def read() -> dict[str, Any]:
            deadline = time.monotonic() + 15
            while not (got := [m for m in self.received if url.endswith(m["path"])]) and time.monotonic() < deadline:
                time.sleep(0.02)
            return json.loads(wp.decrypt_webpush_payload(d, pub, auth, got[-1]["body"]))
        return res["id"], read

    def _question(self) -> dict[str, Any]:
        st, res = self.call("POST", "/api/v41/flows", {
            "name": "Auto Heal", "enabled": True, "nodes": [{"id": "n1", "type": "approval_gate", "label": "Ask Admin", "cfg": {}}], "edges": []})
        self.assertEqual(st, 200)
        return create_approval_request(self.d, res["flow"]["id"], "Auto Heal", "n1", "Restart router?")

    def _answer(self, rec: dict[str, Any], token: str, decision: str = "approve") -> tuple[int, Any]:
        # as sw.js does it: without a sign-in
        return self.call("POST", "/api/v62/webpush/action", {"id": rec["id"], "decision": decision, "token": token}, token=False)

    def _status(self, rec: dict[str, Any]) -> str:
        return next(a["status"] for a in list_approvals(self.d) if a["id"] == rec["id"])

    def test_a_flow_is_answered_from_the_notification(self) -> None:
        _, read = self._phone(texts={"approve": "Hyväksy", "deny": "Hylkää", "failed": "Avaa Z9"})
        _, read_other = self._phone()
        rec, other = self._question(), self._question()
        self.assertEqual(self.call("GET", "/api/topology", token=False)[0], 401)  # Require sign-in is on
        msg = read()
        while msg["approvalId"] != rec["id"]:  # the two questions are sent at the same time
            self.received = [m for m in self.received if m is not self.received[-1]]
            msg = read()
        self.assertEqual([a["title"] for a in msg["actions"]], ["Hyväksy", "Hylkää"])
        self.assertEqual(msg["failedText"], "Avaa Z9")
        self.assertTrue(read_other()["actionToken"])
        self.assertEqual(self._answer(rec, "0.bad")[0], 403)
        self.assertEqual(self._answer(other, msg["actionToken"])[0], 403)  # good for its own question only
        self.assertEqual(self._answer(rec, msg["actionToken"], "maybe")[0], 400)
        self.assertEqual(self._status(rec), "pending")
        st, res = self._answer(rec, msg["actionToken"])
        self.assertEqual((st, res), (200, {"ok": True, "status": "approved"}))
        self.assertEqual(self._status(rec), "approved")
        self.assertEqual(self._answer(rec, msg["actionToken"], "deny")[0], 400)  # answered already

    def test_an_old_token_and_a_removed_phone_answer_nothing(self) -> None:
        sid, _ = self._phone()
        rec = self._question()
        self.assertEqual(self._answer(rec, wp.issue_push_action_token(self.d, sid, rec["id"], ttl_sec=-1))[0], 403)
        token = wp.issue_push_action_token(self.d, sid, rec["id"])
        self.assertEqual(self.call("POST", "/api/v62/webpush/unsubscribe", {"id": sid}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/v62/webpush/unsubscribe", {"id": sid})[1]["removed"], 1)
        self.assertEqual(self._answer(rec, token)[0], 403)
        self.assertEqual(self._status(rec), "pending")

    def test_the_phone_of_somebody_who_lost_the_right_answers_nothing(self) -> None:
        saved = {"businessMode": {"enabled": True, "dsn": "sqlite://" + (self.d / "push.db").as_posix()}}
        with bm.open_db_client(saved["businessMode"]["dsn"]) as pg:
            bm.ensure_schema(pg)
        groups = {g["name"]: g for g in bm.list_users_and_groups(saved)["groups"]}
        admin = next(g["id"] for g in groups.values() if "settings:write" in g["permissions"])
        viewer = next(g["id"] for g in groups.values() if "settings:write" not in g["permissions"])
        bm.upsert_user(saved, {"username": "mia", "password": "made-up-pw-1", "groupIds": [admin]})
        self.assertTrue(wp._still_administrator(saved, "mia"))
        bm.upsert_user(saved, {"username": "mia", "groupIds": [viewer]})
        self.assertFalse(wp._still_administrator(saved, "mia"))
        bm.upsert_user(saved, {"username": "mia", "groupIds": [admin], "isActive": False})
        self.assertFalse(wp._still_administrator(saved, "mia"))
        self.assertFalse(wp._still_administrator(saved, "nobody"))
        self.assertFalse(wp._still_administrator({}, "mia"))
        self.assertFalse(wp._still_administrator(saved, "Admin PIN"))
        self.assertTrue(wp._still_administrator({**saved, "security": {"pinHash": "x"}}, "Admin PIN"), "a server from before accounts")


if __name__ == "__main__":
    unittest.main()
