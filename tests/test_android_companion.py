"""End-to-end tests for the Android Companion backend: QR pairing, single-use codes,
live SSE alert/approval/step-up delivery, Approve/Deny actions, and immediate revocation.
"""
from __future__ import annotations

import _paths  # noqa: F401
import json
import threading
import unittest
import urllib.request

import lannoc_android_companion as ac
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


if __name__ == "__main__":
    unittest.main()
