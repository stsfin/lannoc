"""Batch 19 routes through the router, against synthetic data in both directions: NOC Pro rules, probes and quick jobs,
the customer portal and its integrations, UI text overrides and TLS. Agents, invoices and the TLS manager are stubbed."""
import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import lannoc_i18n_overrides
import lannoc_custom_probes
import lannoc_endpoint_rules
import lannoc_quick_jobs
import lannoc_psa_billing
import lannoc_m365_edr
import lannoc_msp_store
import lannoc_portal_access
import lannoc_rmm_agent
import lannoc_router
import lannoc_tls

AGENTS = [
    {"agent_id": "ag-1", "hostname": "synthetic-ws-1", "os": "Windows 11", "online": True, "customer_id": "cust-a", "ip": "10.96.0.21"},
    {"agent_id": "ag-2", "hostname": "synthetic-srv-2", "os": "Ubuntu 24.04", "online": False, "customer_id": "cust-b", "ip": "10.96.0.22"},
]


class FakeHttp:
    def __init__(self, body=None, headers=None):
        self.sent = []
        self._body = body
        self.headers = headers or {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body

    def _rmm_actor(self, step_up=None):
        return "synthetic-tech"

    def _rmm_group(self, requested=None):
        return "ugrp_admins"


class Batch19RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b19_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.saved = {}
        self.writes = 0

        def update(mut):
            cur = dict(self.saved)
            res = mut(cur)
            self.saved = cur
            self.writes += 1
            return res
        self.tls = mock.Mock()
        self.tls.http_port = 18080
        self.router = lannoc_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "read_settings": lambda: dict(self.saved), "update_settings": update, "tls_manager": lambda: self.tls,
            "step_up_available": lambda: False,
        })
        for mod in (lannoc_endpoint_rules, lannoc_custom_probes, lannoc_quick_jobs, lannoc_portal_access, lannoc_m365_edr, lannoc_i18n_overrides, lannoc_tls):
            self.router.add(mod)
        self.dispatched = []
        for name, fn in {
            "list_rmm_agents": lambda d: {"agents": [dict(a) for a in AGENTS]},
            "get_command_statuses": lambda d, ids: {},
            "dispatch_signed_command": lambda d, aid, scr, **kw: (self.dispatched.append((aid, scr, kw)), {"ok": True, "command_id": "cmd-1"})[1],
        }.items():
            p = mock.patch.object(lannoc_rmm_agent, name, fn)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(lannoc_psa_billing, "get_psa_summary", lambda d: {"invoices": [
            {"id": "inv-1", "customer_id": "cust-a", "total": 120.0}, {"id": "inv-2", "customer_id": "cust-b", "total": 80.0}]})
        p.start()
        self.addCleanup(p.stop)

    def call(self, method, path, body=None, qs=None, headers=None):
        http = FakeHttp(body, headers)
        self.assertTrue(self.router.dispatch(http, method, path, qs or {}), path)
        return http.sent[-1]

    # --- NOC Pro -------------------------------------------------------------------------------------------------
    def test_auto_rules_save_list_evaluate_delete(self):
        st, res = self.call("POST", "/api/v56/noc/rules/save", {"name": ""})
        self.assertEqual((st, res["ok"]), (400, False))
        st, res = self.call("POST", "/api/v56/noc/rules/save", {"name": "Windows desks", "conditions": [{"field": "os", "op": "contains", "value": "windows"}],
                                                                  "add_watched_services": ["Spooler"]})
        self.assertEqual(st, 200, res)
        rid = res.get("rule", {}).get("id") or res.get("id")
        st, res = self.call("GET", "/api/v56/noc/pro-summary")
        self.assertEqual(st, 200)
        self.assertEqual([r["name"] for r in res["auto_rules"]], ["Windows desks"])
        rid = rid or res["auto_rules"][0]["id"]
        st, res = self.call("POST", "/api/v56/noc/rules/evaluate")
        self.assertEqual((st, res["evaluated"], res["matched"]), (200, 2, 1))
        st, res = self.call("POST", "/api/v56/noc/rules/delete", {"id": rid})
        self.assertEqual((st, res["ok"]), (200, True))
        st, res = self.call("POST", "/api/v56/noc/rules/delete", {"id": rid})
        self.assertEqual((st, res["ok"]), (404, False))
        st, _ = self.call("POST", "/api/v56/noc/rules/save")  # no body
        self.assertEqual(st, 400)

    def test_custom_probes_save_and_delete(self):
        st, res = self.call("POST", "/api/v56/noc/probes/save", {"name": "Synthetic web", "host": ""})
        self.assertEqual(st, 400)
        st, res = self.call("POST", "/api/v56/noc/probes/save", {"name": "Synthetic web", "host": "10.96.0.30", "kind": "tcp", "port": 443})
        self.assertEqual(st, 200, res)
        probes = self.call("GET", "/api/v56/noc/pro-summary")[1]["custom_probes"]
        self.assertEqual([(p["name"], p["host"], p["kind"]) for p in probes], [("Synthetic web", "10.96.0.30:443", "tcp")])
        self.assertEqual(self.call("POST", "/api/v56/noc/probes/delete", {"id": probes[0]["id"]})[0], 200)
        self.assertEqual(self.call("POST", "/api/v56/noc/probes/delete", {"id": probes[0]["id"]})[0], 404)

    def test_quick_job_dispatches_to_online_agents_as_the_technician(self):
        st, res = self.call("POST", "/api/v56/noc/quick-jobs/create", {"name": "", "script": "hostname", "target_agent_ids": ["ag-1"]})
        self.assertEqual(st, 400)
        st, res = self.call("POST", "/api/v56/noc/quick-jobs/create",
                            {"name": "Who am I", "script": "whoami", "shell": "powershell", "target_agent_ids": ["ag-1", "ag-2"]})
        self.assertEqual(st, 200, res)
        self.assertEqual(len(self.dispatched), 1)
        aid, scr, kw = self.dispatched[0]
        self.assertEqual((aid, scr, kw["shell"], kw["actor"], kw["script_name"]), ("ag-1", "whoami", "powershell", "synthetic-tech", "[QuickJob] Who am I"))
        jobs = self.call("GET", "/api/v56/noc/pro-summary")[1]["quick_jobs"]
        self.assertEqual(len(jobs), 1)

    # --- Customer portal ------------------------------------------------------------------------------------------
    def test_portal_token_view_and_tickets(self):
        self.assertEqual(self.call("POST", "/api/v56/portal/tokens/create", {"customer_id": ""})[0], 400)
        st, res = self.call("POST", "/api/v56/portal/tokens/create", {"customer_id": "cust-a", "label": "Synthetic contact"})
        self.assertEqual(st, 200)
        tok = res["token"]
        st, res = self.call("GET", "/api/v56/portal/view", qs={"token": ["wrong"]})
        self.assertEqual((st, res["error_key"]), (401, "v84ErrInvalidPortalTok"))
        st, res = self.call("POST", "/api/v56/portal/tickets/create", {"token": tok, "subject": "Printer offline", "body": "Synthetic"})
        self.assertEqual(st, 200, res)
        tid = res["ticket"]["id"]
        st, res = self.call("POST", "/api/v56/portal/tickets/reply", {"ticket_id": tid, "text": "Still offline"},
                            headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual(st, 200, res)
        self.assertEqual([m["text"] for m in res["ticket"]["messages"]], ["Synthetic", "Still offline"])
        st, res = self.call("POST", "/api/v56/portal/tickets/reply", {"token": tok, "ticket_id": "PTK-NONE", "text": "x"})
        self.assertEqual(st, 400)
        st, res = self.call("POST", "/api/v56/portal/tickets/create", {"token": "wrong", "subject": "x"})
        self.assertEqual((st, res["error"]), (401, "Invalid portal token"))
        # the view shows only this customer's tickets, endpoints and invoices
        st, res = self.call("GET", "/api/v56/portal/view", headers={"Authorization": tok})
        self.assertEqual(st, 200)
        self.assertEqual(([t["id"] for t in res["tickets"]], [a["agent_id"] for a in res["assets"]], [i["id"] for i in res["invoices"]]),
                         ([tid], ["ag-1"], ["inv-1"]))

    def test_integrations_save_and_summary_mask_secrets(self):
        self.assertEqual(self.call("POST", "/api/v56/integrations/m365/save", {"customer_id": "cust-a"})[0], 400)
        st, res = self.call("POST", "/api/v56/integrations/m365/save",
                            {"customer_id": "cust-a", "tenant_id": "00000000-synthetic", "client_id": "app-1", "client_secret": "s3cret-synthetic"})
        self.assertEqual((st, res["tenant"]["client_secret"]), (200, "••••••••"))
        self.assertEqual(self.call("POST", "/api/v56/integrations/edr/save", {"vendor": "nope"})[0], 400)
        st, res = self.call("POST", "/api/v56/integrations/edr/save", {"vendor": "huntress", "api_key": "k-synthetic", "api_url": "https://edr.invalid"})
        self.assertEqual(st, 200)
        st, res = self.call("GET", "/api/v56/integrations/summary")
        self.assertEqual(st, 200)
        self.assertEqual([t["client_secret"] for t in res["m365_tenants"]], ["••••••••"])
        self.assertEqual([(c["vendor"], c["api_key"]) for c in res["edr_connectors"]], [("huntress", "••••••••")])
        self.assertNotIn("s3cret-synthetic", repr(res))
        # saving with __KEEP__ keeps the stored secret
        self.call("POST", "/api/v56/integrations/m365/save", {"customer_id": "cust-a", "tenant_id": "00000000-synthetic", "client_secret": "__KEEP__"})
        st_file = lannoc_msp_store._load(self.d)
        self.assertEqual(st_file["m365_tenants"]["cust-a"]["client_secret"], "s3cret-synthetic")

    # --- UI text overrides ----------------------------------------------------------------------------------------
    def test_i18n_overrides_round_trip(self):
        self.assertEqual(self.call("GET", "/api/v56/i18n-overrides")[1], {"ok": True, "overrides": {}})
        st, res = self.call("POST", "/api/v56/i18n-overrides", {"lang": "FI", "overrides": {"navMap": "Kartta", "navRmm": "  "}})
        self.assertEqual((st, res["overrides"]), (200, {"fi": {"navMap": "Kartta"}}))
        st, res = self.call("POST", "/api/v56/i18n-overrides", {"lang": "fi", "merge": True, "overrides": {"navStats": "Tilastot"}})
        self.assertEqual(res["overrides"], {"fi": {"navMap": "Kartta", "navStats": "Tilastot"}})
        st, res = self.call("POST", "/api/v56/i18n-overrides", {"lang": "fi", "merge": True, "overrides": {"navMap": ""}})
        self.assertEqual(res["overrides"], {"fi": {"navStats": "Tilastot"}})
        self.assertEqual(self.call("GET", "/api/v56/i18n-overrides")[1]["overrides"], {"fi": {"navStats": "Tilastot"}})
        st, res = self.call("POST", "/api/v56/i18n-overrides", {"all_overrides": {"en": {"navMap": "Floor plan", "x": ""}, "": {"a": "b"}}})
        self.assertEqual(res["overrides"], {"en": {"navMap": "Floor plan"}})
        writes = self.writes
        st, res = self.call("POST", "/api/v56/i18n-overrides", {"overrides": {"a": "b"}})
        self.assertEqual((st, res["error"]), (400, "Missing lang"))
        self.assertEqual(self.writes, writes)  # nothing saved
        self.assertEqual(self.saved["i18nOverrides"], {"en": {"navMap": "Floor plan"}})
        self.assertEqual(self.call("POST", "/api/v56/i18n-overrides")[0], 400)

    # --- TLS ------------------------------------------------------------------------------------------------------
    def test_tls_status_and_config(self):
        self.tls.get_status.return_value = {"https_enabled": False, "mode": "off"}
        self.tls.pin_info.return_value = {"sha256": "ab"}
        self.assertEqual(self.call("GET", "/api/tls/status")[1], {"ok": True, "https_enabled": False, "mode": "off", "pins": {"sha256": "ab"}})
        self.tls.update_config.return_value = {"config": {"https_port": 18443}}
        st, res = self.call("POST", "/api/tls/config", {"https_port": 18443})
        self.assertEqual((st, res), (200, {"ok": True, "config": {"https_port": 18443}}))
        self.tls.update_config.assert_called_once_with({"https_port": 18443})
        self.assertEqual(self.call("POST", "/api/tls/config")[0], 400)  # body required
        self.tls.update_config.side_effect = ValueError("bad port")
        self.assertEqual(self.call("POST", "/api/tls/config", {"https_port": 1}), (400, {"ok": False, "error": "bad port"}))

    def test_tls_preflight_uses_body_then_saved_config(self):
        self.tls.load_config.return_value = {"domain": "saved.example.test", "https_port": 18443}
        with mock.patch.object(lannoc_tls, "run_tls_preflight", return_value={"ok": True, "checks": []}) as pf:
            self.assertEqual(self.call("POST", "/api/tls/preflight")[0], 200)
            pf.assert_called_with("saved.example.test", https_port=18443, http_port=18080)
            self.call("POST", "/api/tls/preflight", {"domain": " z9.example.test ", "https_port": 9443})
            pf.assert_called_with("z9.example.test", https_port=9443, http_port=18080)

    def test_tls_issue_import_self_signed_clear(self):
        self.tls.issue_letsencrypt.return_value = {"ok": False, "error": "DNS does not point here"}
        st, res = self.call("POST", "/api/tls/letsencrypt/issue", {"domain": "z9.example.test", "email": "ops@example.test"})
        self.assertEqual((st, res["ok"]), (400, False))
        self.tls.issue_letsencrypt.assert_called_once_with(domain="z9.example.test", san_domains=None, email="ops@example.test", staging=None)
        self.tls.import_custom_certificate.return_value = {"ok": True}
        self.assertEqual(self.call("POST", "/api/tls/import", {"cert_pem": "C", "key_pem": "K"})[0], 200)
        self.tls.import_custom_certificate.assert_called_once_with(cert_pem="C", key_pem="K", chain_pem="", passphrase="", enable_https=True, sure=False)
        self.tls.create_self_signed.return_value = {"ok": True}
        self.call("POST", "/api/tls/self-signed", {"names": ["nas.lan", " "]}, headers={"Host": "10.96.0.5:8080"})
        self.tls.create_self_signed.assert_called_with(extra_names=["nas.lan", "10.96.0.5"], enable_https=True, redirect_http=None, sure=False)
        self.call("POST", "/api/tls/self-signed", {"redirect_http": 0, "enable_https": False}, headers={"Host": "[fd00::5]:8443"})
        self.tls.create_self_signed.assert_called_with(extra_names=["fd00::5"], enable_https=False, redirect_http=False, sure=False)
        self.call("POST", "/api/tls/self-signed", {}, headers={"Host": "bad host<>"})
        self.tls.create_self_signed.assert_called_with(extra_names=[], enable_https=True, redirect_http=None, sure=False)
        self.tls.clear_certificate.return_value = {"ok": True, "cleared": True}
        self.assertEqual(self.call("POST", "/api/tls/clear"), (200, {"ok": True, "cleared": True}))


if __name__ == "__main__":
    unittest.main()
