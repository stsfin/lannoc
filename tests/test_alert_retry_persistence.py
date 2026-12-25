"""Tests that waiting alerts in AlertDispatcher and Alert Routing persist on disk and deliver after restart."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map", "automation"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_alert_routing as routing  # noqa: E402
from lannoc_alerts import AlertDispatcher  # noqa: E402
from lannoc_history import HistoryStore  # noqa: E402


class _OkResp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestAlertRetryPersistence(unittest.TestCase):
    def tearDown(self):
        # Reset module-global routing queue after each test so no background thread lingers
        routing.configure_retry_queue(None, settings_getter=lambda: {})

    def test_alert_dispatcher_persists_queue_and_delivers_after_restart(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            history = HistoryStore(root / "history.json")
            queue_file = root / "alerts_retry_queue.json"
            cfg = {
                "enabled": True,
                "provider": "generic",
                "webhookUrl": "https://hooks.example.test/secret-token-xyz",
                "authToken": "super-secret-bearer",
                "onCriticalOffline": True,
                "cooldownMinutes": 0,
            }

            # 1) First dispatcher encounters transient 503 -> writes queue to disk without secrets
            d1 = AlertDispatcher(lambda: cfg, history_store=history, queue_path=queue_file)
            err_503 = urllib.error.HTTPError(cfg["webhookUrl"], 503, "Unavailable", {}, None)
            with mock.patch("lannoc_alerts.open_url", side_effect=err_503):
                item = d1._item("critical_offline", "sw-1", "Core Switch", "Core Switch is offline", "2026-12-25T10:00:00+00:00")
                item["key"] = ("critical_offline", "sw-1")
                d1._send(item)

            self.assertTrue(queue_file.is_file())
            raw_text = queue_file.read_text(encoding="utf-8")
            self.assertNotIn("secret-token-xyz", raw_text)
            self.assertNotIn("super-secret-bearer", raw_text)
            queued = json.loads(raw_text)
            self.assertEqual(len(queued), 1)
            self.assertEqual(queued[0]["label"], "Core Switch")

            # Stop d1's waiting list in-memory so only d2 handles delivery
            with d1._lock:
                d1._waiting.clear()
                d1._wake.notify_all()

            # 2) Simulated restart: brand new AlertDispatcher loads queue_file and delivers on retry_now()
            delivered_payloads: list[dict] = []
            delivered_evt = threading.Event()

            def _ok_open(req, timeout=6.0):
                delivered_payloads.append(json.loads(req.data.decode("utf-8")))
                delivered_evt.set()
                return _OkResp()

            with mock.patch("lannoc_alerts.open_url", side_effect=_ok_open):
                d2 = AlertDispatcher(lambda: cfg, history_store=history, queue_path=queue_file)
                d2.retry_now()
                self.assertTrue(delivered_evt.wait(timeout=3.0), "Restarted dispatcher did not deliver queued alert")
                # Give queue flush a moment
                for _ in range(30):
                    if json.loads(queue_file.read_text(encoding="utf-8")) == []:
                        break
                    time.sleep(0.05)

            self.assertEqual(len(delivered_payloads), 1)
            self.assertIn("Sent late:", delivered_payloads[0]["message"])
            self.assertEqual(json.loads(queue_file.read_text(encoding="utf-8")), [])

    def test_alert_routing_persists_queue_and_delivers_after_restart(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            queue_file = root / "alert_routing_retry_queue.json"
            saved = {
                "alertRouting": {
                    "enabled": True,
                    "preset": "generic",
                    "url": "https://routing.example.test/hook/my-secret",
                    "token": "routing-secret-key",
                    "quietEnabled": False,
                }
            }

            routing.configure_retry_queue(queue_file, settings_getter=lambda: saved)

            # 1) Transient network failure queues to disk (without secrets) and re-raises
            with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
                with self.assertRaises(urllib.error.URLError):
                    routing.send_routed_alert(saved, "WAN Down", "Primary ISP link is down", severity="critical")

            self.assertTrue(queue_file.is_file())
            raw_text = queue_file.read_text(encoding="utf-8")
            self.assertNotIn("my-secret", raw_text)
            self.assertNotIn("routing-secret-key", raw_text)
            queued = json.loads(raw_text)
            self.assertEqual(len(queued), 1)
            self.assertEqual(queued[0]["title"], "WAN Down")

            # Permanent 400 error must NOT enqueue a second item
            err_400 = urllib.error.HTTPError(saved["alertRouting"]["url"], 400, "Bad Request", {}, None)
            with mock.patch("urllib.request.urlopen", side_effect=err_400):
                with self.assertRaises(urllib.error.HTTPError):
                    routing.send_routed_alert(saved, "Bad", "Should not queue", severity="info")
            self.assertEqual(len(json.loads(queue_file.read_text(encoding="utf-8"))), 1)

            # 2) Simulate restart by reconfiguring from disk, then deliver via retry_routed_alerts_now()
            delivered: list[dict] = []
            delivered_evt = threading.Event()

            def _ok_urlopen(req, timeout=10, context=None):
                delivered.append(json.loads(req.data.decode("utf-8")))
                delivered_evt.set()
                return _OkResp()

            with mock.patch("urllib.request.urlopen", side_effect=_ok_urlopen):
                routing.configure_retry_queue(queue_file, settings_getter=lambda: saved)
                routing.retry_routed_alerts_now()
                self.assertTrue(delivered_evt.wait(timeout=3.0), "Restarted routing queue did not deliver queued alert")
                for _ in range(30):
                    if json.loads(queue_file.read_text(encoding="utf-8")) == []:
                        break
                    time.sleep(0.05)

            self.assertEqual(len(delivered), 1)
            self.assertEqual(delivered[0]["title"], "WAN Down")
            self.assertIn("Sent late:", delivered[0]["message"])
            self.assertEqual(json.loads(queue_file.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
