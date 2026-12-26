"""Tests for pure-Python Web Push (VAPID RFC 8292 + aes128gcm RFC 8291) over live HTTP."""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import http.server
import json
import secrets
import threading
import unittest
from typing import Any

import lannoc_mobile_push as mp
import lannoc_webpush as wp
import live_server
from lannoc_p256_certs import b64u, generate_p256_key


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

        # Save valid subscription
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

    def test_flow_approval_gate_push_and_approve_deny_action(self) -> None:
        from lannoc_flow_approvals import create_approval_request, list_approvals
        ua_d, ua_x, ua_y = generate_p256_key()
        ua_pub = b"\x04" + ua_x.to_bytes(32, "big") + ua_y.to_bytes(32, "big")
        auth = secrets.token_bytes(16)
        self.call("POST", "/api/v62/webpush/subscribe", {
            "label": "Admin Phone",
            "subscription": {"endpoint": self.push_url, "keys": {"p256dh": b64u(ua_pub), "auth": b64u(auth)}},
        })
        # Save a simple flow so approval check succeeds
        st_f, fl_res = self.call("POST", "/api/v41/flows", {
            "name": "Auto Heal", "enabled": True,
            "nodes": [{"id": "n1", "type": "approval_gate", "label": "Ask Admin", "cfg": {}}],
            "edges": [],
        })
        self.assertEqual(st_f, 200)
        flow_id = fl_res["flow"]["id"]
        rec = create_approval_request(self.d, flow_id, "Auto Heal", "n1", "Restart router?")
        self.assertEqual(len(self.received), 1)
        payload = json.loads(wp.decrypt_webpush_payload(ua_d, ua_pub, auth, self.received[0]["body"]).decode("utf-8"))
        self.assertEqual(payload["approvalId"], rec["id"])
        self.assertEqual([a["action"] for a in payload["actions"]], ["approve", "deny"])
        tok = payload["actionToken"]

        # Bad token is refused (403)
        st_bad, _ = self.call("POST", "/api/v62/webpush/action", {"id": rec["id"], "decision": "approve", "token": "0.bad", "kind": "flow_approval"})
        self.assertEqual(st_bad, 403)

        # Valid signed token approves the pending gate directly
        st_ok, res_ok = self.call("POST", "/api/v62/webpush/action", {"id": rec["id"], "decision": "approve", "token": tok, "kind": "flow_approval"})
        self.assertEqual(st_ok, 200)
        self.assertEqual(res_ok["approval"]["status"], "approved")
        self.assertEqual(list_approvals(self.d)[0]["status"], "approved")

        # Second click on already-decided gate is refused cleanly
        st_dup, _ = self.call("POST", "/api/v62/webpush/action", {"id": rec["id"], "decision": "deny", "token": tok, "kind": "flow_approval"})
        self.assertEqual(st_dup, 400)


if __name__ == "__main__":
    unittest.main()
