"""Tests that waiting alerts in AlertDispatcher and Alert Routing persist on disk and deliver after restart."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest

import _paths  # noqa: F401
import urllib.error
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "map", "automation"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import z9_alert_routing as routing  # noqa: E402
from z9_alerts import AlertDispatcher  # noqa: E402
from z9_history import HistoryStore  # noqa: E402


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
            with mock.patch("z9_alerts.open_url", side_effect=err_503):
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

            with mock.patch("z9_alerts.open_url", side_effect=_ok_open):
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

    DAMAGED = [None, 7, {}, {"kind": "x"}, {"kind": "x", "title": "t", "tries": "many", "key": ["x", "y"], "dueAt": 0},
               {"kind": "x", "title": "t", "tries": 1, "key": [], "dueAt": "soon"}, {"kind": "x", "title": "t", "tries": 99, "key": ["x", "y"], "dueAt": 0}]
    GOOD = {"kind": "wan_down", "nodeId": "wan", "label": "WAN", "title": "WAN down", "message": "gone", "severity": "critical",
            "ts": "2026-01-01T00:00:00Z", "tries": 1, "key": ["wan_down", "wan"], "dueAt": 0}

    def _dir(self) -> pathlib.Path:
        tmp = tempfile.TemporaryDirectory(prefix="z9_queue_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        return pathlib.Path(tmp.name)

    def _wait(self, what) -> None:
        end = time.monotonic() + 5
        def done():
            try:
                return what()
            except PermissionError:  # Windows, while the server puts the new file in its place
                return False
        while not done() and time.monotonic() < end:
            time.sleep(0.01)
        self.assertTrue(done())

    def test_waiting_alerts_wait_for_the_settings(self):
        """The server makes the dispatcher before it has read the settings, and until then the alerts count as switched off."""
        queue = self._dir() / "q.json"
        queue.write_text(json.dumps([self.GOOD]), encoding="utf-8")
        cfg, sent, own = {"enabled": False}, [], "https://hooks.example.test/after-the-settings"
        # Servers of other tests in the same process may send alerts too, so only those to this address count.
        with mock.patch("z9_alerts.open_url", side_effect=lambda req, *a: (sent.append(req.full_url), _OkResp())[1]):
            d = AlertDispatcher(lambda: cfg, queue_path=queue)
            time.sleep(0.2)
            self.assertEqual((len(d._waiting), len(json.loads(queue.read_text(encoding="utf-8")))), (1, 1))
            cfg = {"enabled": True, "provider": "generic", "webhookUrl": own}
            d.resume()
            self._wait(lambda: not d._waiting)
            self.assertEqual(sent.count(own), 1)

    def test_a_damaged_file_does_not_stop_the_server(self):
        folder = self._dir()
        for name, text, left in (("a", json.dumps([*self.DAMAGED, self.GOOD]), 1), ("b", "{not json", 0), ("c", '{"a": 1}', 0), ("d", '[{"kind": "x", "tries": Infinity}]', 0)):
            with self.subTest(name), mock.patch.object(routing.time, "monotonic", lambda: 1000.0):
                queue = folder / name
                queue.write_text(text, encoding="utf-8")
                self.assertEqual(len(AlertDispatcher(lambda: {}, queue_path=queue)._waiting), left)
                q = routing._RoutedRetryQueue()
                q._queue_path = queue
                self.assertEqual([x["title"] for x in q._load()], ["WAN down"] * left)

    def test_a_changed_clock_does_not_hold_an_alert_back(self):
        queue = self._dir() / "q.json"
        queue.write_text(json.dumps([{**self.GOOD, "dueAt": time.time() + 400 * 86400}]), encoding="utf-8")
        item, = AlertDispatcher(lambda: {}, queue_path=queue)._waiting
        self.assertLess(item["due"] - time.monotonic(), 3601)  # adding and subtracting the clock rounds

    def test_an_alert_stays_on_disk_while_it_is_sent(self):
        """A server that stops in the middle of a try must not lose the alert."""
        folder, seen = self._dir(), []
        main, routed = folder / "m.json", folder / "r.json"
        main.write_text(json.dumps([self.GOOD]), encoding="utf-8")
        routed.write_text(json.dumps([self.GOOD]), encoding="utf-8")
        with mock.patch("z9_alerts.open_url", side_effect=lambda *a: (seen.append(len(json.loads(main.read_text(encoding="utf-8")))), _OkResp())[1]):
            d = AlertDispatcher(lambda: {"enabled": True, "provider": "generic", "webhookUrl": "https://hooks.example.test/in"}, queue_path=main)
            d.resume()
            self._wait(lambda: json.loads(main.read_text(encoding="utf-8")) == [])
        saved = {"alertRouting": {"enabled": True, "preset": "generic", "url": "https://routing.example.test/hook"}}
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: (seen.append(len(json.loads(routed.read_text(encoding="utf-8")))), _OkResp())[1]):
            routing.configure_retry_queue(routed, settings_getter=lambda: saved)
            self._wait(lambda: json.loads(routed.read_text(encoding="utf-8")) == [])
        self.assertEqual(seen, [1, 1])

    def test_an_alert_that_is_raised_again_is_delivered_once(self):
        """While the internet is away every scan raises the same alert again."""
        import z9_alert_followup as followup
        folder, log = self._dir(), []
        saved = {"alertRouting": {"enabled": True, "preset": "generic", "url": "https://routing.example.test/hook"}}
        followup._LAST_SENT.clear()
        routing.configure_retry_queue(folder / "r.json", settings_getter=lambda: saved, logger=log.append)

        def to_here(m):  # a thread of another test may ask for something else meanwhile
            return sum("routing.example.test" in getattr(c.args[0], "full_url", str(c.args[0])) for c in m.call_args_list)

        def scan():
            return followup.follow_up(folder, saved, "new_mac", "aa", "Unknown", "Unknown device", log.append)["routed"]

        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")) as tried:
            self.assertEqual([scan() for _ in range(3)], [False] * 3)
            self.assertEqual(to_here(tried), 1, "it waits, so the next scan leaves it alone")
            for _ in range(3):  # a self-healing rule or a flow has no memory of its own
                self.assertRaises(urllib.error.URLError, routing.send_routed_alert, saved, "Rule", "NAS is offline", severity="critical")
        self.assertEqual([x["title"] for x in routing._ROUTED_QUEUE._waiting], ["Unknown device detected: Unknown", "Rule"])
        with mock.patch("urllib.request.urlopen", side_effect=lambda *a, **k: _OkResp()) as sent:
            routing.retry_routed_alerts_now()
            self._wait(lambda: not routing._ROUTED_QUEUE._waiting)
            self.assertFalse(scan(), "already delivered, and once a day is enough")
            self.assertEqual(to_here(sent), 2)

    def test_an_unreadable_settings_file_or_quiet_hours_do_not_end_the_retries(self):
        log = []
        q = routing._RoutedRetryQueue()
        item = {"title": "T", "message": "m", "severity": "info", "ts": "now", "tries": 1, "due": 0.0}
        self.assertFalse(q._attempt(item, mock.Mock(side_effect=OSError("locked")), log.append))
        self.assertEqual((item["tries"], log), (2, []))
        quiet = {"alertRouting": {"enabled": True, "url": "https://routing.example.test/hook", "quietEnabled": True, "quietStart": "00:00", "quietEnd": "23:59"}}
        with mock.patch.object(routing, "is_in_quiet_hours", lambda cfg: True):
            self.assertTrue(q._attempt(item, lambda: quiet, log.append))
        self.assertIn("quiet hours", log[-1])
        item["tries"] = len(routing.RETRY_AFTER_SEC)
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("https://routing.example.test/hook")):
            self.assertTrue(q._attempt(item, lambda: {"alertRouting": {**quiet["alertRouting"], "quietEnabled": False}}, log.append))
        self.assertIn("gave up", log[-1])
        self.assertNotIn("routing.example.test", " ".join(log))


if __name__ == "__main__":
    unittest.main()
