"""End-to-end tests for the Android Companion backend: QR pairing, single-use codes,
live SSE alert/approval/step-up delivery, Approve/Deny actions, and immediate revocation.
"""
from __future__ import annotations

import _paths  # noqa: F401
import base64
import hashlib
import json
import socket
import ssl
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import lannoc_android_companion as ac
import lannoc_mobile_push as mp
from lannoc_p256_certs import generate_p256_key, generate_self_signed_p256_cert, p256_spki_sha256_b64
from live_server import LiveServerCase


class AndroidCompanionTests(LiveServerCase):
    def get(self, path: str, **kw):
        return self.call("GET", path, **kw)

    def post(self, path: str, body: object = None, **kw):
        return self.call("POST", path, body, **kw)

    def tearDown(self) -> None:
        for d in ac.list_devices(self.sm.DATA_DIR):
            ac.revoke_device(self.sm.DATA_DIR, d["id"])

    def _step_up(self) -> dict[str, str]:
        st, res = self.post("/api/v56/rmm-agent/step-up", {"pin": "live-test-pin-1"})
        self.assertEqual(st, 200, res)
        return {"X-LanMap-StepUp-Token": res["step_up_token"]}

    def test_pairing_requires_step_up_and_single_use_code(self) -> None:
        # Without step-up -> rejected (403)
        st, _ = self.post("/api/v64/android-companion/pair-start", {"url": self.base})
        self.assertEqual(st, 403)

        # With step-up -> returns compact QR payload + pairing code
        st, started = self.post(
            "/api/v64/android-companion/pair-start",
            {"url": self.base, "certSha256": "a" * 64},
            headers=self._step_up(),
        )
        self.assertEqual(st, 200, started)
        self.assertTrue(started["ok"])
        qr = json.loads(started["qrPayload"])
        self.assertEqual(qr["v"], 1)
        self.assertEqual(qr["u"], self.base)
        self.assertEqual(qr["p"], "a" * 64)
        self.assertLessEqual(len(started["qrPayload"].encode("utf-8")), 230)

        # Complete pairing (public endpoint, no admin token needed)
        st, paired = self.post(
            "/api/v64/android-companion/pair",
            {"code": qr["c"], "deviceName": "Pixel 8 Test"},
            token=False,
        )
        self.assertEqual(st, 200, paired)
        self.assertTrue(paired["token"].startswith("z9m_"))
        self.assertTrue(paired["deviceId"].startswith("and_"))

        # Single-use code: second attempt fails with 403
        st2, _ = self.post(
            "/api/v64/android-companion/pair",
            {"code": qr["c"], "deviceName": "Attacker"},
            token=False,
        )
        self.assertEqual(st2, 403)

        # Token is never stored in plaintext on disk
        raw_store = (self.sm.DATA_DIR / "android_companion_devices.json").read_text(encoding="utf-8")
        self.assertNotIn(paired["token"], raw_store)

        # Device appears in list_devices and enables push step-up method
        st, listed = self.get("/api/v64/android-companion/devices")
        self.assertEqual(st, 200)
        self.assertEqual(len(listed["devices"]), 1)
        self.assertEqual(listed["devices"][0]["name"], "Pixel 8 Test")

        st, methods = self.get("/api/v56/rmm-agent/step-up/methods")
        self.assertEqual(st, 200)
        self.assertTrue(methods["push"])

    def test_sse_stream_alert_step_up_and_revoke(self) -> None:
        st, started = self.post(
            "/api/v64/android-companion/pair-start",
            {"url": self.base},
            headers=self._step_up(),
        )
        self.assertEqual(st, 200)
        qr = json.loads(started["qrPayload"])
        st, paired = self.post(
            "/api/v64/android-companion/pair",
            {"code": qr["c"], "deviceName": "Ops Phone"},
            token=False,
        )
        self.assertEqual(st, 200)
        token = paired["token"]
        did = paired["deviceId"]

        # Open SSE stream in background thread
        received: list[str] = []
        stream_ready = threading.Event()

        def reader() -> None:
            req = urllib.request.Request(
                f"{self.base}/api/v64/android-companion/stream?maxSec=5",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                    received.append(line)
                    if line.startswith("event: hello"):
                        stream_ready.set()
                    if line.startswith("event: revoked"):
                        break

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        self.assertTrue(stream_ready.wait(timeout=3.0), "SSE stream did not emit hello")

        # 1. Send a test alert -> delivered over SSE
        st, tres = self.post("/api/v64/android-companion/test", {"title": "UPS", "message": "On battery"})
        self.assertEqual(st, 200, tres)
        self.assertGreaterEqual(tres["delivered"], 1)

        # 2. Start a push step-up -> delivered over SSE, then approve from Android Companion action route
        st, stp = self.post("/api/v56/rmm-agent/step-up/push-start", {"action_label": "Reboot Core"})
        self.assertEqual(st, 200, stp)
        self.assertGreaterEqual(stp["sent"], 1)
        req_id = stp["request_id"]

        st, act = self.post(
            "/api/v64/android-companion/action",
            {"id": req_id, "kind": "step_up", "decision": "approve"},
            token=False,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(st, 200, act)
        self.assertEqual(act["status"], "approved")

        # Poll step-up result -> returns a real step_up_token
        st, polled = self.get(f"/api/v56/rmm-agent/step-up/push-result?id={req_id}")
        self.assertEqual(st, 200, polled)
        self.assertEqual(polled["status"], "approved")
        self.assertTrue(polled["result"]["step_up_token"].startswith("lnstp_"))

        # 3. Revoke device -> SSE stream receives event: revoked and closes cleanly
        st, rev = self.post("/api/v64/android-companion/revoke", {"id": did})
        self.assertEqual(st, 200, rev)
        t.join(timeout=3.0)
        blob = "\n".join(received)
        self.assertIn("event: hello", blob)
        self.assertIn("event: alert", blob)
        self.assertIn("On battery", blob)
        self.assertIn("event: step_up", blob)
        self.assertIn("event: revoked", blob)

        # Revoked token is rejected on subsequent calls
        st, _ = self.post(
            "/api/v64/android-companion/action",
            {"id": req_id, "kind": "step_up", "decision": "deny"},
            token=False,
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(st, 401)

    def _pair(self, actor: str = "Admin PIN", confirms: bool = True) -> dict[str, str]:
        code = ac.start_pairing(self.d, {}, actor=actor, base_url=self.base, confirms=confirms)["code"]
        return ac.complete_pairing(self.d, {}, code, "Phone")

    def _listen(self, token: str, last_id: str = "", seconds: int = 1) -> str:
        """Everything the phone gets in that time."""
        req = urllib.request.Request(f"{self.base}/api/v64/android-companion/stream?maxSec={seconds}",
                                     headers={"Authorization": f"Bearer {token}", **({"Last-Event-ID": last_id} if last_id else {})})
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.read().decode("utf-8")  # ends only when the server closes the connection

    def test_phone_alerts_reach_the_app_like_the_other_ways(self) -> None:
        self.assertFalse(mp.is_mobile_push_configured(self.d))
        phone = self._pair()
        self.assertTrue(mp.is_mobile_push_configured(self.d))
        res = mp.send_mobile_push(self.d, "Host down", "NAS")
        self.assertFalse(res["ok"])  # nobody is listening: it is tried again, and not called sent
        self.assertIn("no paired phone is connected", str(res["errors"]))
        got: list[str] = []
        t = threading.Thread(target=lambda: got.append(self._listen(phone["token"], seconds=2)), daemon=True)
        t.start()
        for _ in range(50):
            if ac.list_devices(self.d)[0]["connected"]:
                break
            time.sleep(0.05)
        res = mp.send_mobile_push(self.d, "Host down", "NAS", priority=5)
        self.assertEqual(res["sent"], ["android(1)"])
        t.join(timeout=6)
        self.assertIn('"severity": "critical"', got[0])

    def test_a_phone_that_was_away_gets_what_it_missed(self) -> None:
        phone = self._pair()
        now = int(time.time() * 1000)
        ev = lambda ago, kind, **more: {"id": f"ev_{now - ago * 1000}_{ago:06x}", "kind": kind, "_exp": time.time() + 900 - ago, "title": f"{kind}-{ago}", **more}
        events = [ev(600, "alert"), ev(300, "step_up", forActor="Admin PIN"), ev(60, "step_up", forActor="Somebody"),
                  ev(50, "step_up", forActor="Admin PIN"), ev(40, "alert")]
        with mock.patch.object(ac, "_RECENT_EVENTS", events):
            long_ago = self._listen(phone["token"], f"ev_{now - 3600 * 1000}_abcdef")  # no longer in the buffer
            self.assertIn("alert-600", long_ago)
            self.assertIn("step_up-50", long_ago)
            self.assertNotIn("step_up-300", long_ago)  # a confirmation waits two minutes only
            self.assertNotIn("step_up-60", long_ago)  # somebody else's
            self.assertNotIn("alert-600", self._listen(phone["token"], events[0]["id"]))
            self.assertNotIn("alert-40", self._listen(phone["token"]))  # a phone that was just paired
        no_confirms = self._pair(confirms=False)
        with mock.patch.object(ac, "_RECENT_EVENTS", events):
            self.assertNotIn("step_up", self._listen(no_confirms["token"], events[0]["id"]))

    def test_an_open_connection_ends_when_its_admin_is_no_longer_one(self) -> None:
        phone = self._pair()
        got: list[str] = []
        t = threading.Thread(target=lambda: got.append(self._listen(phone["token"], seconds=20)), daemon=True)
        t.start()
        for _ in range(50):
            if ac.list_devices(self.d)[0]["connected"]:
                break
            time.sleep(0.05)
        with mock.patch.object(ac, "_still_administrator", return_value=False):
            ac.publish_companion_event(self.d, "alert", {"title": "Secret", "body": "x"})
            t.join(timeout=5)
        self.assertFalse(t.is_alive())
        self.assertIn("event: revoked", got[0])
        self.assertNotIn("Secret", got[0])


class CertificatePinTests(unittest.TestCase):
    def _served(self, days: int, key: tuple[int, int, int], trusted: bool = False) -> tuple[str, str]:
        """(the pin, the certificate) of a server on 127.0.0.1."""
        cert, key_pem = generate_self_signed_p256_cert(["z9.test", "127.0.0.1"], days=days, key=key)
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("c.pem", cert), ("k.pem", key_pem)):
                (Path(tmp) / name).write_text(text, encoding="utf-8")
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(Path(tmp) / "c.pem", Path(tmp) / "k.pem")
            srv = socket.create_server(("127.0.0.1", 0))

            def serve() -> None:
                while True:
                    try:
                        conn, _ = srv.accept()
                    except OSError:
                        return
                    try:
                        ctx.wrap_socket(conn, server_side=True).close()
                    except OSError:
                        conn.close()
            threading.Thread(target=serve, daemon=True).start()
            make = ssl.create_default_context
            try:
                with mock.patch.object(ac.ssl, "create_default_context", lambda: make(cafile=str(Path(tmp) / "c.pem")) if trusted else make()):
                    return ac.certificate_pin(srv.getsockname(), "z9.test"), cert
            finally:
                srv.close()

    def test_the_pin_is_of_the_key_and_stays_when_the_certificate_is_renewed(self) -> None:
        key = generate_p256_key()
        pin, cert = self._served(30, key)
        self.assertEqual(pin, base64.b64decode(p256_spki_sha256_b64(cert)).hex())
        renewed, new_cert = self._served(397, key)
        self.assertNotEqual(cert, new_cert)
        self.assertEqual(renewed, pin)
        self.assertNotEqual(self._served(30, generate_p256_key())[0], pin)

    def test_a_certificate_that_phones_trust_is_not_pinned(self) -> None:
        self.assertEqual(self._served(30, generate_p256_key(), trusted=True)[0], "")

    def test_another_kind_of_key_pins_the_certificate(self) -> None:
        with mock.patch.object(ac, "p256_spki_sha256_b64", return_value=""):
            pin, cert = self._served(30, generate_p256_key())
        self.assertEqual(pin, hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert)).hexdigest())


if __name__ == "__main__":
    unittest.main()
