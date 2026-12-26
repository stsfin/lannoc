"""Tests that real alerts are delivered over the Mobile Push (ntfy / Gotify) card when configured."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
for _sub in ("core", "automation", "map", "integrations", "rmm"):
    _p = str(ROOT / "modules" / _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lannoc_alert_followup as af  # noqa: E402
import lannoc_mobile_push as mp  # noqa: E402


class _OkResp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestMobilePushAlertDelivery(unittest.TestCase):
    def setUp(self):
        af._LAST_SENT.clear()
        af._LAST_PUSH.clear()

    def test_follow_up_delivers_real_alert_to_ntfy_and_respects_cooldown(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            mp.save_mobile_push_config(dd, {"ntfy_url": "https://ntfy.example.test", "ntfy_topic": "z9-alerts"})
            seen_urls: list[str] = []

            def _fake_open(req, timeout=8.0):
                seen_urls.append(req.full_url)
                return _OkResp()

            with mock.patch.object(mp, "open_url", side_effect=_fake_open):
                d1 = af.follow_up(dd, {}, "critical_offline", "sw-1", "Core Switch", "Core Switch is offline")
                self.assertTrue(d1["push"])
                self.assertEqual(seen_urls, ["https://ntfy.example.test/z9-alerts"])

                # Immediate repeat within cooldown is suppressed
                d2 = af.follow_up(dd, {}, "critical_offline", "sw-1", "Core Switch", "Core Switch is offline")
                self.assertFalse(d2.get("push"))
                self.assertEqual(len(seen_urls), 1)

    def test_follow_up_skips_push_when_not_configured(self):
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            with mock.patch.object(mp, "open_url", side_effect=AssertionError("should not be called")):
                d = af.follow_up(dd, {}, "critical_offline", "sw-1", "Core Switch", "Core Switch is offline")
                self.assertFalse(d.get("push"))

    def _sent(self, dd, saved, *alert, answers=None):
        sent: list = []

        def push(_dd, title, _text, priority=4):
            sent.append((title, priority))
            return (answers or {"ok": True})
        with mock.patch.object(af, "send_mobile_push", side_effect=push), mock.patch.object(af.threading, "Timer") as timer:
            af.follow_up(dd, saved, *alert, log=lambda _m: None)
        return sent, timer

    def test_the_choices_and_quiet_hours_of_alert_routing_count(self):
        new, down = ("new_mac", "n1", "Synthetic", "new device"), ("critical_offline", "s1", "Core", "Core is offline")
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            mp.save_mobile_push_config(dd, {"ntfy_url": "https://ntfy.example.test", "ntfy_topic": "z9-alerts"})
            self.assertEqual(self._sent(dd, {"alertRouting": {"events": {"unknownMac": False}}}, *new)[0], [])
            quiet = {"alertRouting": {"quietEnabled": True}}
            with mock.patch.object(af, "is_in_quiet_hours", return_value=True):
                self.assertEqual(self._sent(dd, quiet, *new)[0], [])
                self.assertEqual(self._sent(dd, quiet, *down)[0], [("[Z9] Critical device offline: Core", 5)])
                af._LAST_PUSH.clear()
                self.assertEqual(self._sent(dd, {"alertRouting": {"quietEnabled": True, "bypassCritical": False}}, *down)[0], [])
            with mock.patch.object(af, "is_in_quiet_hours", return_value=False):
                self.assertEqual(len(self._sent(dd, quiet, *new)[0]), 1)  # told in the morning
            self.assertEqual(self._sent(dd, {}, "wan_restored", "wan", "WAN Uplink", "back")[0], [("[Z9] Internet connection restored: WAN Uplink", 3)])
            self.assertTrue(af.anyone_wants(dd, {}, "drift"))
            self.assertFalse(af.anyone_wants(dd / "none", {}, "drift"))

    def test_a_push_that_fails_is_tried_again_and_then_given_up(self):
        alert = ("wan_down", "wan", "WAN Uplink", "down")
        with tempfile.TemporaryDirectory() as td:
            dd = pathlib.Path(td)
            mp.save_mobile_push_config(dd, {"ntfy_url": "https://ntfy.example.test", "ntfy_topic": "z9-alerts"})
            sent, timer = self._sent(dd, {}, *alert, answers={"ok": False, "error": "no route"})
            self.assertEqual((len(sent), timer.call_args[0][0]), (1, 30))
            self.assertEqual(self._sent(dd, {}, *alert)[0], [])  # the retry is on its way: the next scan sends nothing
            fn, args = timer.call_args[0][1:]
            with mock.patch.object(af, "send_mobile_push", return_value={"ok": False, "error": "no route"}), mock.patch.object(af.threading, "Timer") as later:
                fn(*args[:-1], len(af.PUSH_RETRY_SEC))
            later.assert_not_called()
            self.assertEqual(af._LAST_PUSH, {})


if __name__ == "__main__":
    unittest.main()
