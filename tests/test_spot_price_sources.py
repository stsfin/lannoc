"""Synthetic tests for multi-country electricity price sources (elecz-api, ENTSO-E, Octopus Agile) and external lookup switches."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime as _dt
import json
import unittest
from unittest import mock

import z9_spot_price as sp
from live_server import LiveServerCase


class SpotPriceSourcesTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        sp._SPOT_CACHE.update({"ts": 0.0, "key": "", "region": "", "hours": [], "meta": {}})

    def test_the_hours_of_tomorrow_do_not_mix_with_today(self) -> None:
        noon = _dt.datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
        raw = {"currency": "EUR", "unit": "c/kWh", "prices": [{"start": (noon + _dt.timedelta(days=d)).isoformat(), "price": p} for d, p in ((0, 5.0), (1, 50.0))]}
        self.assertEqual([(h["hour"], h["centsKwh"]) for h in sp._parse_elecz_payload(raw)["hours"]], [(12, 5.0)])

    def test_elecz_native_currency_jpy_and_never_guesses_missing_hours(self) -> None:
        cur_h = _dt.datetime.now().hour
        other_h = (cur_h + 1) % 24
        # Only 1 hour returned (not current hour) -> current hour must be None, never guessed!
        raw = {
            "currency": "JPY",
            "unit": "JPY/kWh",
            "market": "JEPX Tokyo",
            "prices": [{"hour": other_h, "price": 28.5}],
        }
        saved = {
            "externalLookups": {"spotElecz": True},
            "v49SpotPrice": {"provider": "elecz", "region": "JP", "marginCents": 1.5, "transferCents": 0.0, "spikeThresholdCents": 40.0},
        }
        with mock.patch.object(sp, "_http_get_bytes", return_value=json.dumps(raw).encode("utf-8")):
            res = sp.get_spot_price_summary(saved, {"nodes": []}, self.d)
        self.assertEqual(res["source"], "elecz")
        self.assertEqual((res["currency"], res["currencySymbol"], res["unitLabel"], res["subunitFactor"]), ("JPY", "¥", "¥/kWh", 1.0))
        self.assertEqual(res["market"], "JEPX Tokyo")
        self.assertFalse(res["currentPriceAvailable"])
        self.assertIsNone(res["currentTotalCents"])
        by_h = {h["hour"]: h["totalCents"] for h in res["hours"]}
        self.assertEqual(by_h[other_h], 30.0)
        self.assertIsNone(by_h[cur_h])

    def test_entsoe_xml_parsing_and_token_redaction(self) -> None:
        midnight = _dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)  # here: in UTC it may still be yesterday
        today_utc = midnight.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <Publication_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:0">
          <TimeSeries>
            <Period>
              <timeInterval><start>{today_utc}</start></timeInterval>
              <resolution>PT60M</resolution>
              <Point><position>1</position><price.amount>85.00</price.amount></Point>
              <Point><position>2</position><price.amount>110.00</price.amount></Point>
            </Period>
          </TimeSeries>
        </Publication_MarketDocument>""".encode("utf-8")

        saved: dict = {"externalLookups": {"spotEntsoe": True}}
        pub = sp.save_spot_price_config(saved, {"provider": "entsoe", "region": "DE-LU", "entsoeToken": "syn-entsoe-secret"})
        self.assertTrue(pub["entsoeHasToken"])
        self.assertNotIn("entsoeToken", pub)
        # __KEEP__ preserves token
        sp.save_spot_price_config(saved, {"region": "FR", "entsoeToken": "__KEEP__"})
        self.assertEqual(sp.get_spot_price_config(saved, redact=False)["entsoeToken"], "syn-entsoe-secret")

        with mock.patch.object(sp, "_http_get_bytes", return_value=xml):
            res = sp.get_spot_price_summary(saved, {"nodes": []}, self.d)
        self.assertEqual(res["source"], "entsoe")
        self.assertEqual((res["currency"], res["unitLabel"]), ("EUR", "c/kWh"))
        known = [h["spotCents"] for h in res["hours"] if h["spotCents"] is not None]
        self.assertEqual(sorted(known), [8.5, 11.0])

    def test_octopus_agile_gbp_pence_and_lookup_switch_blocks_requests(self) -> None:
        now_iso = _dt.datetime.now(_dt.timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
        now_iso30 = _dt.datetime.now(_dt.timezone.utc).replace(minute=30, second=0, microsecond=0).isoformat().replace("+00:00", "Z")
        payload = {
            "results": [
                {"valid_from": now_iso, "value_inc_vat": 18.0},
                {"valid_from": now_iso30, "value_inc_vat": 22.0},
            ]
        }
        # Switch OFF -> zero outbound requests, source == "disabled", currentTotalCents is None
        saved_off = {"externalLookups": {"spotOctopus": False}, "v49SpotPrice": {"provider": "octopus", "region": "C"}}
        with mock.patch.object(sp, "_http_get_bytes", side_effect=AssertionError("Must not call Octopus when disabled")):
            res_off = sp.get_spot_price_summary(saved_off, {"nodes": []}, self.d)
        self.assertEqual(res_off["source"], "disabled")
        self.assertIsNone(res_off["currentTotalCents"])

        # Switch ON -> averages 18p + 22p = 20p/kWh + margin/transfer
        saved_on = {
            "externalLookups": {"spotOctopus": True},
            "v49SpotPrice": {"provider": "octopus", "region": "C", "marginCents": 0.0, "transferCents": 0.0},
        }
        with mock.patch.object(sp, "_http_get_bytes", return_value=json.dumps(payload).encode("utf-8")):
            res_on = sp.get_spot_price_summary(saved_on, {"nodes": []}, self.d)
        self.assertEqual(res_on["source"], "octopus")
        self.assertEqual((res_on["currency"], res_on["currencySymbol"], res_on["unitLabel"]), ("GBP", "£", "p/kWh"))
        self.assertEqual(res_on["currentTotalCents"], 20.0)

    def test_entsoe_gives_today_only_and_fills_repeated_prices(self) -> None:
        midnight = _dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        def series(days: int, points: str) -> str:
            a, b = ((midnight + _dt.timedelta(days=d)).astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ") for d in (days, days + 1))
            return f"<TimeSeries><Period><timeInterval><start>{a}</start><end>{b}</end></timeInterval><resolution>PT60M</resolution>{points}</Period></TimeSeries>"
        pt = "<Point><position>{}</position><price.amount>{}</price.amount></Point>".format
        xml = "<D>" + series(0, pt(1, 100) + pt(5, 200)) + series(1, pt(1, 900)) + "</D>"
        got = {h["hour"]: h["centsKwh"] for h in sp._parse_entsoe_xml(xml.encode(), "FI")["hours"]}
        self.assertEqual((got[0], got[3], got[4], got[23]), (10.0, 10.0, 20.0, 20.0))


if __name__ == "__main__":
    unittest.main()
