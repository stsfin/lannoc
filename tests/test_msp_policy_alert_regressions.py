#!/usr/bin/env python3
"""Regression tests for the MSP hub and NOC tools (fixed in 5.20.5): policy folder services reach endpoints,
auto-assign rules match real agent records and keep their watched services, custom fields fill
script placeholders, endpoint alerts open deduplicated PSA tickets, and empty invoices are refused."""

from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import z9_endpoint_rules as NP  # noqa: E402
import z9_policies as POL  # noqa: E402
import z9_custom_fields  # noqa: E402
import z9_psa_billing  # noqa: E402
import z9_psa_store  # noqa: E402
import z9_rmm_agent as R  # noqa: E402
import z9_rmm_services as SVC  # noqa: E402


def _enroll(d: pathlib.Path, hostname: str = "WIN-SRV-01", os_name: str = "windows", os_version: str = "Windows Server 2022") -> str:
    tok = R.create_enrollment_token(d, allow_remote_exec=True)["enroll_token"]
    res = R.register_rmm_agent(d, {"enroll_token": tok, "hostname": hostname, "os": os_name,
                                   "os_version": os_version, "allow_remote_exec": True})
    assert res["ok"], res
    st = R._load_state(d)
    st["commands"] = {}  # drop the onboarding scan
    R._save_state(d, st)
    return res["agent_id"]


class _Base(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lannoc_5205_")
        self.d = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class PolicyAndRuleTests(_Base):
    def test_folder_services_reach_the_endpoint(self) -> None:
        aid = _enroll(self.d)
        base = POL.save_policy_folder(self.d, {"name": "Base", "overrides": {"watched_services": ["Spooler"]}})["folder"]
        child = POL.save_policy_folder(self.d, {"name": "Servers", "parent_id": base["id"],
                                                "overrides": {"watched_services": ["W3SVC"]}})["folder"]
        self.assertTrue(POL.assign_agent_policy(self.d, aid, child["id"])["ok"])
        wl = SVC.get_effective_service_watchlist(R._load_state(self.d), aid, self.d)
        self.assertEqual(sorted(wl["effective_watched"]), ["Spooler", "W3SVC"])
        self.assertEqual(wl["policy_folder"], "Base → Servers")
        listed = next(a for a in R.list_rmm_agents(self.d)["agents"] if a["agent_id"] == aid)
        self.assertIn("W3SVC", listed["service_watchlist"]["effective_watched"])

    def test_rule_matches_os_version_and_keeps_watched_services(self) -> None:
        aid = _enroll(self.d)
        _enroll(self.d, "lnx-web-02", "linux", "Ubuntu 24.04")
        fid = POL.save_policy_folder(self.d, {"name": "Servers"})["folder"]["id"]
        NP.save_auto_rule(self.d, {"name": "Windows Servers", "conditions": [{"field": "os", "op": "contains", "value": "Server"}],
                                   "target_policy_folder_id": fid, "add_watched_services": ["W3SVC"]})
        for ag in R._load_state(self.d)["agents"].values():
            NP.evaluate_auto_rules_for_agent(self.d, ag)
        self.assertEqual(POL._load(self.d)["agent_assignments"], {aid: fid})
        self.assertEqual(R._load_state(self.d)["agents"][aid].get("watched_services"), ["W3SVC"])


class CustomFieldScriptTests(_Base):
    def test_placeholders_filled_and_secret_hidden_from_lists(self) -> None:
        aid = _enroll(self.d)
        z9_custom_fields.save_custom_field_def(self.d, {"key": "site_code", "scope": "asset", "field_type": "text"})
        z9_custom_fields.save_custom_field_def(self.d, {"key": "api_key", "scope": "asset", "field_type": "secret"})
        z9_custom_fields.set_custom_field_values(self.d, "asset", aid, {"site_code": "HEL-1", "api_key": "s3cr3t-value"})
        res = R.dispatch_signed_command(self.d, aid, "echo {{asset.site_code}} {{asset.api_key}}", shell="powershell",
                                        inject_sdk=False)
        self.assertTrue(res["ok"], res)
        cid = res["command"]["cmd_id"]
        stored = R._load_state(self.d)["commands"][cid]
        self.assertEqual(stored["script"], "echo HEL-1 s3cr3t-value")  # what the agent runs
        listed = next(c for c in R.list_rmm_agents(self.d)["commands"] if c["cmd_id"] == cid)
        self.assertNotIn("s3cr3t-value", str(listed))
        self.assertIn("{{asset.api_key}}", listed["script"])
        hist = R.list_agent_command_history(self.d, aid)
        self.assertNotIn("s3cr3t-value", str(hist))

    def test_a_typographic_quote_does_not_end_the_text_in_powershell(self) -> None:
        import shutil
        import subprocess
        import z9_rmm_script_sdk as sdk
        for q in "'\u2018\u2019\u201a\u201b":
            line = next(x for x in sdk.build_script_preamble("powershell", {"who": f"Ann{q}s; Write-Output RAN; {q}"}).split("\n") if "Z9_VAR_WHO" in x)
            self.assertEqual(line.count(q * 2), 4 if q != "'" else line.count("''"), line)
            _, script = R.build_app_uninstall_script("windows", "reg64:Syn App", f"Syn{q}; Write-Output RAN; {q}")
            self.assertIn(f"--name 'Syn{q}{q}; Write-Output RAN; {q}{q}' --exact", script)
            if shutil.which("powershell"):
                enc = __import__("base64").b64encode((line + "\n[int[]][char[]]$WHO -join ','").encode("utf-16-le")).decode()
                out = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", enc], capture_output=True, text=True, timeout=60).stdout
                self.assertEqual(out.strip(), ",".join(str(ord(c)) for c in f"Ann{q}s; Write-Output RAN; {q}"))

    def test_no_placeholders_left_untouched(self) -> None:
        aid = _enroll(self.d)
        res = R.dispatch_signed_command(self.d, aid, "echo {{asset.missing}}", shell="powershell", inject_sdk=False)
        cmd = R._load_state(self.d)["commands"][res["command"]["cmd_id"]]
        self.assertEqual(cmd["script"], "echo {{asset.missing}}")
        self.assertNotIn("script_shown", cmd)


class AlertTicketTests(_Base):
    def _open(self) -> list[dict]:
        return [t for t in z9_psa_store._load(self.d).get("dedup_tickets", {}).values() if t.get("status") == "open"]

    def test_script_alert_opens_one_ticket_and_clear_closes_it(self) -> None:
        aid = _enroll(self.d)
        for _ in range(3):
            R.handle_script_callback(self.d, aid, {"action": "alert", "title": "Backup failed", "severity": "err"})
        tickets = self._open()
        self.assertEqual(len(tickets), 1)
        self.assertEqual(tickets[0]["occurrences"], 3)
        self.assertEqual(tickets[0]["priority"], "high")
        self.assertEqual(tickets[0]["agent_id"], aid)
        R.handle_script_callback(self.d, aid, {"action": "clear_alert", "title": "Backup failed"})
        self.assertEqual(self._open(), [])

    def test_support_request_alert_keeps_translation_key(self) -> None:
        aid = _enroll(self.d)
        R.handle_support_request(self.d, {"agent_id": aid, "user": "anna", "message": "printer"})
        alert = R._load_state(self.d)["agents"][aid]["alerts"][0]
        self.assertEqual((alert["title_key"], alert["title_params"]), ("rmmAlertSupportTitle", {"who": "anna"}))
        self.assertEqual(self._open(), [], "the ticket is in the ticket desk (test_ticket_desk.py)")

    def test_create_ticket_callback_opens_ticket(self) -> None:
        aid = _enroll(self.d)
        R.handle_script_callback(self.d, aid, {"action": "create_ticket", "subject": "Disk almost full", "priority": "critical"})
        t = self._open()[0]
        self.assertEqual((t["title"], t["priority"], t["description"]), ("Disk almost full", "critical", ""))
        for text in ("C: has 2 GB left", "C: has 1 GB left"):
            R.handle_script_callback(self.d, aid, {"action": "create_ticket", "subject": "Disk almost full", "description": text})
        self.assertEqual([(t["description"], t["occurrences"]) for t in self._open()], [("C: has 1 GB left", 3)], "the newest text")
        R.handle_script_callback(self.d, aid, {"action": "create_ticket", "subject": "Disk almost full"})
        self.assertEqual(self._open()[0]["description"], "C: has 1 GB left")
        R.handle_script_callback(self.d, aid, {"action": "create_ticket", "subject": "Long", "description": "x" * 9000})
        self.assertEqual(len(self._open()[1]["description"]), 2000)

    def test_smart_alert_has_translation_key(self) -> None:
        aid = _enroll(self.d)
        R.handle_script_callback(self.d, aid, {"action": "report_inventory", "hardware_health": {"disks": [{"model": "WD Blue", "health": "Warning"}]}})
        alert = next(a for a in R._load_state(self.d)["agents"][aid]["alerts"] if a["id"].startswith("smart_"))
        self.assertEqual(alert["title_key"], "rmmAlertSmartTitle")
        self.assertEqual(self._open()[0]["title_key"], "rmmAlertSmartTitle")


class InvoiceTests(_Base):
    def test_nothing_to_invoice_is_refused(self) -> None:
        res = z9_psa_billing.generate_invoice(self.d, "zzz", [])
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_key"], "psaErrNothingToInvoice")
        self.assertEqual(z9_psa_store._load(self.d).get("invoices", []), [])


if __name__ == "__main__":
    unittest.main()
