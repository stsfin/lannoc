"""Invoices: a contract is billed once per period, for live endpoints only; policy folders count who gets them.
Custom fields end up in scripts, so changing one needs the Scripting permission."""
from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import lannoc_policies as pol
import lannoc_psa_ext as psa
from msp_fleet_case import TECH_A, FleetCase


def at(y, m, d):
    return mock.patch.object(psa, "_now_utc", lambda: datetime(y, m, d, tzinfo=timezone.utc))


class InvoicePeriodTests(unittest.TestCase):
    AGENTS = [{"agent_id": "a1", "customer_id": "c1"}, {"agent_id": "a2", "customer_id": "c1", "revoked": True}]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)

    def test_once_a_month_and_again_only_on_request(self):
        psa.save_contract(self.d, {"id": "k", "name": "Care", "customer_id": "c1", "base_monthly_fee": 100, "rate_per_endpoint": 10})
        with at(2026, 12, 22):
            self.assertEqual(psa.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 110.0)  # the removed endpoint is free
            res = psa.generate_invoice(self.d, "c1", self.AGENTS)
            self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "v88ErrAlreadyInvoiced", {"date": "2027-01-01"}))
            psa.save_contract(self.d, {"id": "k", "name": "Care", "customer_id": "c1", "base_monthly_fee": 120})
            self.assertFalse(psa.generate_invoice(self.d, "c1", self.AGENTS)["ok"])  # editing the contract does not bill it again
            self.assertEqual(psa.generate_invoice(self.d, "c1", self.AGENTS, again=True)["invoice"]["subtotal"], 120.0)
            psa.log_time_entry(self.d, {"ticket_id": "1", "customer_id": "c1", "minutes": 60, "hourly_rate": 95})
            self.assertEqual(psa.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 95.0)
        with at(2027, 1, 1):
            self.assertEqual(psa.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 120.0)

    def test_quarterly_and_annual(self):
        psa.save_contract(self.d, {"name": "Q", "customer_id": "c1", "base_monthly_fee": 100, "billing_cycle": "quarterly"})
        psa.save_contract(self.d, {"name": "Y", "customer_id": "c1", "base_monthly_fee": 10, "billing_cycle": "annual"})
        with at(2026, 11, 5):
            self.assertEqual(psa.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 420.0)
        with at(2027, 1, 31):
            self.assertFalse(psa.generate_invoice(self.d, "c1", [])["ok"])
        with at(2027, 2, 1):
            self.assertEqual(psa.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 300.0)

    def test_each_currency_gets_its_own_invoice(self):
        for cur in ("EUR", "SEK"):
            psa.save_contract(self.d, {"name": cur, "customer_id": "c1", "base_monthly_fee": 100, "currency": cur})
        res = psa.generate_invoice(self.d, "c1", [])
        self.assertEqual(sorted((i["currency"], i["subtotal"]) for i in res["invoices"]), [("EUR", 100.0), ("SEK", 100.0)])

    def test_old_unbilled_time_is_kept(self):
        psa.log_time_entry(self.d, {"ticket_id": "old", "customer_id": "c1", "minutes": 60, "hourly_rate": 50})
        st = psa._load(self.d)
        st["time_entries"] = [{"id": str(i), "billable": False} for i in range(1000)] + st["time_entries"]
        psa._save(self.d, st)
        psa.log_time_entry(self.d, {"ticket_id": "new", "customer_id": "c2", "minutes": 5, "hourly_rate": 50})
        self.assertEqual(len(psa._load(self.d)["time_entries"]), 1001)
        self.assertEqual(psa.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 50.0)

    def test_policy_folder_of_a_customer_counts_its_endpoints(self):
        fid = pol.save_policy_folder(self.d, {"name": "Acme", "customer_id": "c1", "overrides": {"watched_services": ["sshd"]}})["folder"]["id"]
        self.assertEqual(pol.list_policies(self.d, self.AGENTS)["folders"][0]["member_count"], 1)
        self.assertEqual(pol.get_effective_policy_for_agent(self.d, "a1", "c1")["folder_id"], fid)


class CustomFieldRoleTests(FleetCase):
    def test_fields_need_scripting(self):
        def ask(path, body):
            return self.raw("POST", "/api/v56/psa/custom-fields/" + path, body, headers={"X-LanMap-Rmm-Group": TECH_A})[0]
        psa.save_custom_field_def(self.d, {"key": "note", "scope": "asset", "field_type": "secret"})
        value = {"scope": "asset", "target_id": "a-srv", "values": {"note": "$(id)"}}
        self.assertEqual(ask("set", value), 403)
        self.assertEqual(ask("def", {"key": "note", "scope": "asset", "field_type": "text"}), 403)
        self.rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_scripting": True}})
        self.assertEqual(ask("set", value), 200)
        self.assertEqual(ask("set", {**value, "target_id": "b-pc"}), 403)


if __name__ == "__main__":
    unittest.main()
