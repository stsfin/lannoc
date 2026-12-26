"""Synthetic tests verifying alerts, network reports, executive reports, post-mortems, and helpdesk ticket notes in the user's or customer's language."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import lannoc_alerts as al
import lannoc_alert_followup as af
import lannoc_digest as dg
import lannoc_enterprise_store as es
import lannoc_executive_report as er
import lannoc_helpdesk as hd
import lannoc_page_text as pt
import lannoc_postmortems as pm
import lannoc_report_files as rf


class TestLocalizedReports(unittest.TestCase):
    def test_resolve_report_lang_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            st = es._load_state(d)
            st["customers"] = [{"id": "cust-se", "name": "Nordic AB", "lang": "sv"}]
            es._save_state(d, st)

            saved_fi = {"uiPreferences": {"lang": "fi"}}
            self.assertEqual(pt.resolve_report_lang(saved_fi), "fi")
            self.assertEqual(pt.resolve_report_lang(saved_fi, data_dir=d, customer_id="cust-se"), "sv")
            self.assertEqual(pt.resolve_report_lang(saved_fi, lang="de", data_dir=d, customer_id="cust-se"), "de")
            self.assertEqual(pt.resolve_report_lang({}, accept_language="sr-Latn,en;q=0.5"), "sr")

    def test_a_real_alert_takes_the_language_of_the_settings(self) -> None:
        import serve_map as sm
        from unittest import mock
        with mock.patch.object(sm, "_saved_settings", return_value={"uiPreferences": {"lang": "fi"}}):
            self.assertEqual(sm._alert_settings_with_language()["lang"], "fi")
        sent: list[str] = []
        d = al.AlertDispatcher(lambda: {"enabled": True, "onCriticalOffline": True, "lang": "fi"}, None)
        with mock.patch.object(d, "_send", side_effect=lambda item: sent.append(item["title"])), \
             mock.patch.object(al.threading, "Thread", side_effect=lambda target, args, daemon: mock.Mock(start=lambda: target(*args))):
            d.notify("critical_offline", "sw-1", "Core")
        self.assertEqual(sent, [al.AlertDispatcher._item("critical_offline", "sw-1", "Core", "", None, lang="fi")["title"]])
        self.assertNotIn("Critical", sent[0])

    def test_the_pdf_is_english_where_its_font_has_no_letters(self) -> None:
        self.assertEqual([rf._pdf_lang(x) for x in ("fi", "de", "pl", "is", "uk", "el", "ja", "th")], ["fi", "de", "pl", "is", "en", "en", "en", "en"])
        self.assertNotIn(b"???", rf.build_pdf_report({"nodes": []}, "full", {}, {}, [], None, lang="uk"))

    def test_alerts_and_digest_in_user_language(self) -> None:
        item_fi = al.AlertDispatcher._item("critical_offline", "sw-1", "Core Switch", "unreachable", "2026-12-26T12:00:00Z", lang="fi")
        self.assertIn("Kriittinen laite pois verkosta", item_fi["title"])

        item_sr = al.AlertDispatcher._item("wan_down", "wan", "WAN", "down", "2026-12-26T12:00:00Z", lang="sr")
        self.assertIn("Internet veza je prekinuta", item_sr["title"])

        facts = {"total": 10, "online": 9, "offline": ["NAS-1"], "wanMs": 12, "lossPct": 0, "pools": [], "certs": []}
        dig_fi = dg.build_digest_summary(facts, lang="fi")
        self.assertIn("9/10 verkossa, 1 poissa", dig_fi)
        self.assertIn("WAN-viive: 12 ms", dig_fi)

    def test_network_report_executive_report_postmortem_and_ticket_notes(self) -> None:
        topo = {
            "nodes": [
                {"id": "rt-1", "label": "Main Router", "category": "router", "ips": ["192.0.2.1"], "online": True},
                {"id": "sw-1", "label": "Core Switch", "category": "switch", "ips": ["192.0.2.2"], "online": False, "critical": True},
            ],
            "links": [{"from": "rt-1", "to": "sw-1"}],
        }
        # 1. Network report (German)
        title_de, lines_de = rf.build_report_lines(topo, mode="full", lang="de")
        self.assertIn("Vollständiger Netzwerkbericht", title_de)
        joined_de = "\n".join(lines_de)
        self.assertIn("ZUSAMMENFASSUNG", joined_de)
        self.assertIn("GERÄTEINVENTAR", joined_de)

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # 2. Executive report HTML (Finnish)
            html_fi = er.render_executive_report_html({"uiPreferences": {"lang": "fi"}}, topo, data_dir=d)
            self.assertIn('<html lang="fi">', html_fi)
            self.assertIn("Johdon yhteenvetoraportti", html_fi)
            self.assertIn("Laitteita verkossa", html_fi)

            # 3. Post-mortem (customer Swedish overrides server Finnish)
            st = es._load_state(d)
            st["customers"] = [{"id": "cust-se", "name": "Nordic AB", "lang": "sv"}]
            es._save_state(d, st)
            res_pm = pm.generate_postmortem({"uiPreferences": {"lang": "fi"}}, topo, d, {"nodeId": "rt-1", "durationMin": 20, "customerId": "cust-se"})
            self.assertEqual(res_pm["postmortem"]["lang"], "sv")
            self.assertIn("Efteranalys av nätverksavbrott", res_pm["postmortem"]["markdown"])
            self.assertIn("Månatlig SLA-påverkan", res_pm["postmortem"]["markdown"])

            # 4. Helpdesk ticket auto-recovery note (Finnish)
            saved_tkt = {"uiPreferences": {"lang": "fi"}, "v48Ticketing": {"enabled": True, "autoResolveOnRecovery": True}}
            created = hd.create_psa_ticket(saved_tkt, d, "Core Switch down", "Core Switch down", node_id="rt-1", source=af.OUTAGE_SOURCE)
            self.assertTrue(created["ok"])
            closed = af.resolve_recovered(d, saved_tkt, topo)
            self.assertEqual(closed, 1)
            tkts = hd.list_psa_tickets(d)
            self.assertEqual(tkts[0]["resolutionNote"], "Laite on palannut verkkoon.")


if __name__ == "__main__":
    unittest.main()
