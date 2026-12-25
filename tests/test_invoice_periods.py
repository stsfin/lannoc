"""Invoices: a contract is billed once per period, for live endpoints only; policy folders count who gets them.
Custom fields end up in scripts, so changing one needs the Scripting permission."""
from __future__ import annotations

import contextlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import lannoc_policies as pol
import lannoc_alert_tickets
import lannoc_custom_fields
import lannoc_psa_billing
import lannoc_psa_store
from msp_fleet_case import TECH_A, FleetCase


@contextlib.contextmanager
def at(y, m, d):
    with contextlib.ExitStack() as clock:
        for mod in ("lannoc_psa_store", "lannoc_psa_billing", "lannoc_alert_tickets"):
            clock.enter_context(mock.patch(f"{mod}._now_utc", lambda: datetime(y, m, d, tzinfo=timezone.utc)))
        yield


class InvoicePeriodTests(unittest.TestCase):
    AGENTS = [{"agent_id": "a1", "customer_id": "c1"}, {"agent_id": "a2", "customer_id": "c1", "revoked": True}]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)

    def test_once_a_month_and_again_only_on_request(self):
        lannoc_psa_billing.save_contract(self.d, {"id": "k", "name": "Care", "customer_id": "c1", "base_monthly_fee": 100, "rate_per_endpoint": 10})
        with at(2026, 12, 22):
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 110.0)  # the removed endpoint is free
            res = lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS)
            self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "v88ErrAlreadyInvoiced", {"date": "2027-01-01"}))
            lannoc_psa_billing.save_contract(self.d, {"id": "k", "name": "Care", "customer_id": "c1", "base_monthly_fee": 120})
            self.assertFalse(lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS)["ok"])  # editing the contract does not bill it again
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS, again=True)["invoice"]["subtotal"], 120.0)
            lannoc_psa_billing.log_time_entry(self.d, {"ticket_id": "1", "customer_id": "c1", "minutes": 60, "hourly_rate": 95})
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 95.0)
        with at(2027, 1, 1):
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", self.AGENTS)["invoice"]["subtotal"], 120.0)

    def test_quarterly_and_annual(self):
        lannoc_psa_billing.save_contract(self.d, {"name": "Q", "customer_id": "c1", "base_monthly_fee": 100, "billing_cycle": "quarterly"})
        lannoc_psa_billing.save_contract(self.d, {"name": "Y", "customer_id": "c1", "base_monthly_fee": 10, "billing_cycle": "annual"})
        with at(2026, 11, 5):
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 420.0)
        with at(2027, 1, 31):
            self.assertFalse(lannoc_psa_billing.generate_invoice(self.d, "c1", [])["ok"])
        with at(2027, 2, 1):
            self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 300.0)

    def test_each_currency_gets_its_own_invoice(self):
        for cur in ("EUR", "SEK"):
            lannoc_psa_billing.save_contract(self.d, {"name": cur, "customer_id": "c1", "base_monthly_fee": 100, "currency": cur})
        res = lannoc_psa_billing.generate_invoice(self.d, "c1", [])
        self.assertEqual(sorted((i["currency"], i["subtotal"]) for i in res["invoices"]), [("EUR", 100.0), ("SEK", 100.0)])

    def test_old_unbilled_time_is_kept(self):
        lannoc_psa_billing.log_time_entry(self.d, {"ticket_id": "old", "customer_id": "c1", "minutes": 60, "hourly_rate": 50})
        st = lannoc_psa_store._load(self.d)
        st["time_entries"] = [{"id": str(i), "billable": False} for i in range(1000)] + st["time_entries"]
        lannoc_psa_store._save(self.d, st)
        lannoc_psa_billing.log_time_entry(self.d, {"ticket_id": "new", "customer_id": "c2", "minutes": 5, "hourly_rate": 50})
        self.assertEqual(len(lannoc_psa_store._load(self.d)["time_entries"]), 1001)
        self.assertEqual(lannoc_psa_billing.generate_invoice(self.d, "c1", [])["invoice"]["subtotal"], 50.0)

    def test_a_price_that_is_no_number_is_refused(self):
        for bad in ("75,50", "nan", "inf"):
            self.assertEqual(lannoc_psa_billing.log_time_entry(self.d, {"ticket_id": "1", "hourly_rate": bad})["error_key"], "errNotANumber", bad)
            self.assertEqual(lannoc_psa_billing.save_contract(self.d, {"name": "x", "customer_id": "c1", "base_monthly_fee": bad})["error_key"], "errNotANumber", bad)
        self.assertEqual(lannoc_psa_billing.log_time_entry(self.d, {"ticket_id": "1", "minutes": "inf"})["error_key"], "v84ErrMinutesRange")

    def test_old_invoices_stay(self):
        st = lannoc_psa_store._load(self.d)
        st["invoices"] = [{"id": f"i{i}", "customer_id": "c9", "status": "draft"} for i in range(500)]
        lannoc_psa_store._save(self.d, st)
        lannoc_psa_billing.save_contract(self.d, {"name": "Care", "customer_id": "c1", "base_monthly_fee": 1})
        lannoc_psa_billing.generate_invoice(self.d, "c1", [])
        self.assertEqual(lannoc_psa_store._load(self.d)["invoices"][-1]["id"], "i499")
        self.assertEqual(len(lannoc_psa_store._load(self.d)["invoices"]), 501)

    def test_a_ticket_that_gets_worse_gets_the_shorter_time(self):
        with at(2026, 12, 1):
            lannoc_alert_tickets.endpoint_alert_ticket(self.d, "a1", "Disk", "warn")
        with at(2026, 12, 2):
            tk = lannoc_alert_tickets.endpoint_alert_ticket(self.d, "a1", "Disk", "critical")["ticket"]
            self.assertEqual((tk["priority"], tk["occurrences"], tk["sla_resolve_due"]), ("critical", 2, "2026-12-01T02:00:00Z"))
            self.assertEqual(lannoc_alert_tickets.endpoint_alert_ticket(self.d, "a1", "Disk", "info")["ticket"]["priority"], "critical")
        long = "k" * 150
        lannoc_alert_tickets.ingest_alert_dedup(self.d, long, "Long")
        self.assertTrue(lannoc_alert_tickets.resolve_alert_autoclose(self.d, long)["closed"])

    def test_policy_folder_of_a_customer_counts_its_endpoints(self):
        fid = pol.save_policy_folder(self.d, {"name": "Acme", "customer_id": "c1", "overrides": {"watched_services": ["sshd"]}})["folder"]["id"]
        self.assertEqual(pol.list_policies(self.d, self.AGENTS)["folders"][0]["member_count"], 1)
        self.assertEqual(pol.get_effective_policy_for_agent(self.d, "a1", "c1")["folder_id"], fid)


class CustomFieldRoleTests(FleetCase):
    def test_fields_need_scripting(self):
        def ask(path, body):
            return self.raw("POST", "/api/v56/psa/custom-fields/" + path, body, headers={"X-LanMap-Rmm-Group": TECH_A})[0]
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "note", "scope": "asset", "field_type": "secret"})
        value = {"scope": "asset", "target_id": "a-srv", "values": {"note": "$(id)"}}
        self.assertEqual(ask("set", value), 403)
        self.assertEqual(ask("def", {"key": "note", "scope": "asset", "field_type": "text"}), 403)
        self.rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_scripting": True}})
        self.assertEqual(ask("set", value), 200)
        self.assertEqual(ask("set", {**value, "target_id": "b-pc"}), 403)
        lannoc_custom_fields.save_custom_field_def(self.d, {"key": "vpn", "scope": "customer", "field_type": "text"})
        for scope in ("customer", "Customer", "CUSTOMER"):
            self.assertEqual(ask("set", {"scope": scope, "target_id": "syn-b", "values": {"vpn": "x"}}), 403, scope)
            self.assertEqual(self.raw("GET", f"/api/v56/psa/custom-fields?scope={scope}&target_id=syn-b", headers={"X-LanMap-Rmm-Group": TECH_A})[0], 403, scope)

    def test_a_sent_invoice_reaches_the_customer(self):
        from lannoc_portal_access import create_portal_token
        lannoc_psa_billing.save_contract(self.d, {"name": "Care", "customer_id": "syn-a", "base_monthly_fee": 100})
        iid = lannoc_psa_billing.generate_invoice(self.d, "syn-a", [])["invoice"]["id"]
        tok = create_portal_token(self.d, "syn-a", "Syn")["token"]

        def seen():
            return [i["id"] for i in self.call("GET", "/api/v56/portal/view", headers={"Authorization": f"Bearer {tok}"})[1]["invoices"]]
        self.assertEqual(seen(), [], "a draft is not for the customer")
        self.assertEqual(self.call("POST", "/api/v56/psa/invoices/sent", {"id": "none"})[0], 404)
        self.assertEqual(self.call("POST", "/api/v56/psa/invoices/sent", {"id": iid})[0], 200)
        self.assertEqual(seen(), [iid])
        other = lannoc_psa_store._load(self.d)
        other["invoices"][0]["customer_id"] = "syn-b"
        lannoc_psa_store._save(self.d, other)
        self.rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "psa_billing": True}})
        self.assertEqual(self.raw("POST", "/api/v56/psa/invoices/sent", {"id": iid}, headers={"X-LanMap-Rmm-Group": TECH_A})[0], 403)


if __name__ == "__main__":
    unittest.main()
