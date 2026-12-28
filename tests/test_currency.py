"""Synthetic tests for the server-wide currency setting and its consumers."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import unittest

from live_server import LiveServerCase


class ServerCurrencyTests(LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        for fname in ("rack_cabinets.json", "v61_billing_rates.json", "v61_green_energy.json", "v62_idle_rates.json", "v63_psa_billing.json"):
            (self.d / fname).unlink(missing_ok=True)

    def test_currency_persists_and_applies_to_prices_and_defaults(self) -> None:
        import z9_idle_resources as idle
        import z9_msp_billing as msp
        import z9_power_schedule as pwr_sched
        import z9_psa_billing as psa
        import z9_racks as racks

        # Default is EUR
        st, raw, _ = self.raw("GET", "/api/settings")
        self.assertEqual(st, 200)
        s0 = json.loads(raw)
        self.assertEqual((s0.get("currency"), s0.get("currencySymbol")), ("EUR", "€"))

        # Save an existing contract in EUR before changing the server currency
        c_old = psa.save_contract(self.d, {"name": "Legacy Retainer", "customer_id": "syn-c1", "base_monthly_fee": 100})
        self.assertTrue(c_old["ok"])
        self.assertEqual(c_old["contract"]["currency"], "EUR")

        # Change global server currency to USD
        st2, raw2, _ = self.raw("POST", "/api/settings", {"currency": "usd"})
        self.assertEqual(st2, 200, raw2)
        st3, raw3, _ = self.raw("GET", "/api/settings")
        s1 = json.loads(raw3)
        self.assertEqual((s1.get("currency"), s1.get("currencySymbol")), ("USD", "$"))

        # Direct consumers (assets, CSV, power-cost, TCO forecast, default racks) use USD / $
        st_a, raw_a, _ = self.raw("GET", "/api/v40/assets")
        self.assertEqual(st_a, 200)
        ja = json.loads(raw_a)
        self.assertEqual((ja["currency"], ja["currencySymbol"]), ("USD", "$"))

        st_csv, raw_csv, _ = self.raw("GET", "/api/v40/assets.csv")
        self.assertEqual(st_csv, 200)
        self.assertIn("Cost (USD)", raw_csv.decode("utf-8"))

        st_p, raw_p, _ = self.raw("GET", "/api/v41/power-cost")
        self.assertEqual(st_p, 200)
        jp = json.loads(raw_p)
        self.assertEqual((jp["currency"], jp["currencySymbol"]), ("USD", "$"))

        st_t, raw_t, _ = self.raw("GET", "/api/v50/tco-forecast")
        self.assertEqual(st_t, 200)
        jt = json.loads(raw_t)
        self.assertEqual((jt["currency"], jt["currencySymbol"]), ("USD", "$"))

        self.assertEqual(racks.load_rack_cabinets(self.d)[0]["currency"], "$")

        # Default-starting consumers inherit USD when new, while existing contracts keep EUR
        self.assertEqual(msp.get_msp_billing_rates(self.d)["currency"], "USD")
        self.assertEqual(idle.load_idle_host_rates(self.d)["currency"], "USD")
        self.assertEqual(pwr_sched.list_green_energy_schedules(self.d)["totals"]["currency"], "USD")
        c_new = psa.save_contract(self.d, {"name": "New US Retainer", "customer_id": "syn-c2", "base_monthly_fee": 200})
        self.assertEqual(c_new["contract"]["currency"], "USD")
        all_contracts = psa.get_psa_summary(self.d)["contracts"]
        by_name = {c["name"]: c["currency"] for c in all_contracts}
        self.assertEqual(by_name["Legacy Retainer"], "EUR")
        self.assertEqual(by_name["New US Retainer"], "USD")


if __name__ == "__main__":
    unittest.main()
