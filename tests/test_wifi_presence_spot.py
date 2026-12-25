"""Wi-Fi radar, presence and the spot price."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import lannoc_presence
import lannoc_spot_price
import lannoc_wifi_radar
from http_recorder import Recorder


class WifiTests(unittest.TestCase):
    def radar(self, topo: dict) -> dict:
        with mock.patch.object(lannoc_wifi_radar, "_scan_windows_wifi", return_value=[]), mock.patch.object(lannoc_wifi_radar, "_scan_linux_wifi", return_value=[]):
            return lannoc_wifi_radar.scan_wifi_radar({}, topology=topo)

    def test_no_advice_without_data(self) -> None:
        r = self.radar({"nodes": []})
        self.assertEqual((r["apCount"], r["bestChannel24"], r["bestChannel5"]), (0, None, None))

    def test_neighbours_four_channels_away_count(self) -> None:
        r = self.radar({"nodes": [{"id": "ap", "label": "AP", "category": "ap", "channel": 4}]})
        self.assertEqual((r["apCount"], r["bestChannel24"], r["aps"][0]["signalPct"]), (1, 11, None), r["aps"])

    def test_5ghz_channels_scored_and_ui_band_switch_wired(self) -> None:
        r = self.radar({"nodes": [
            {"id": "ap1", "label": "AP1", "category": "ap", "ch24": 6, "ch5": 36},
            {"id": "ap2", "label": "AP2", "category": "ap", "ch5": 44},
        ]})
        scores5 = {c["ch"]: c["score"] for c in r["channels5"]}
        self.assertGreater(scores5[36], 0)
        self.assertGreater(scores5[44], 0)
        self.assertEqual(scores5[40], 0.0)
        self.assertIn(r["bestChannel5"], (40, 48, 149, 153, 157, 161))
        js = (Path(__file__).resolve().parents[1] / "modules" / "automation" / "lannoc-insights.js").read_text(encoding="utf-8")
        self.assertIn('data-wifi-band="5"', js)
        self.assertIn("d.channels5", js)
        self.assertIn("d.bestChannel5", js)


class PresenceTests(unittest.TestCase):
    def test_minutes_events_and_hidden_webhook(self) -> None:
        rec = Recorder()
        self.addCleanup(rec.close)
        saved: dict = {}
        lannoc_presence.save_presence_member(saved, {"id": "m1", "name": "Syn", "mac": "02-00-00-00-00-0A", "haWebhookUrl": rec.url + "/api/webhook/secret"})
        node = {"id": "p", "macs": ["02:00:00:00:00:0B", "02:00:00:00:00:0a"], "online": False}
        now = time.time()
        with tempfile.TemporaryDirectory(prefix="z9_pres_") as t:
            d = Path(t)
            with mock.patch.object(time, "time", lambda: now):
                lannoc_presence.get_presence_dashboard(saved, {"nodes": [node]}, d)
                node["online"] = True
                for _ in range(21):
                    now += 10
                    r = lannoc_presence.get_presence_dashboard(saved, {"nodes": [node]}, d)
            m, = r["members"]
            self.assertTrue(m["isHome"] and m["hasWebhook"])
            self.assertAlmostEqual(m["minutesToday"], 3.5, delta=0.51)
            self.assertNotIn("secret", json.dumps(r))
        for _ in range(50):
            if rec.calls:
                break
            time.sleep(0.05)
        self.assertEqual([c[1] for c in rec.calls], ["/api/webhook/secret"])
        # saving the member again without the address keeps it
        lannoc_presence.save_presence_member(saved, {"id": "m1", "name": "New name", "mac": "02:00:00:00:00:0A"})
        self.assertIn("secret", saved["v49PresenceMembers"][0]["haWebhookUrl"])


class SpotPriceTests(unittest.TestCase):
    def setUp(self) -> None:
        lannoc_spot_price._SPOT_CACHE.update({"ts": 0.0, "hours": [], "region": "", "day": ""})

    def test_quarter_hours_become_hours(self) -> None:
        start = datetime.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        rows = [{"DateTime": (start + datetime.timedelta(minutes=15 * i)).isoformat(), "PriceWithTax": 0.01 * (i % 4 + 1)} for i in range(96)]

        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(rows).encode()
        with mock.patch.object(urllib.request, "urlopen", return_value=Answer()):
            hours = lannoc_spot_price._fetch_spot_hinta_hours("FI")
        self.assertIn(len(hours), (23, 24, 25))
        self.assertEqual({h["centsKwh"] for h in hours}, {2.5})

    def test_without_a_live_price_the_fixed_rate_stands_alone(self) -> None:
        with mock.patch.object(urllib.request, "urlopen", side_effect=OSError("offline")), tempfile.TemporaryDirectory() as d:
            r = lannoc_spot_price.get_spot_price_summary({"v41PowerRateEur": 0.30}, {"nodes": []}, Path(d))
        self.assertEqual((r["source"], r["currentTotalCents"], r["isSpike"]), ("offline_fallback", 30.0, False))
        with self.assertRaises(ValueError):
            lannoc_spot_price.save_spot_price_config({}, {"marginCents": "NaN"})
        self.assertEqual(lannoc_spot_price.save_spot_price_config({}, {"marginCents": 0})["marginCents"], 0)


if __name__ == "__main__":
    unittest.main()
