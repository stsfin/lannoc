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


if __name__ == "__main__":
    unittest.main()
