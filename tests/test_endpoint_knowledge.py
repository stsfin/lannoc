"""End-to-end tests for linked tickets, KB articles, and similar-fix suggestions on an RMM endpoint page."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import unittest

from live_server import LiveServerCase  # noqa: E402
from z9_runbook_wiki import save_runbook_wiki  # noqa: E402
from z9_tickets import create_ticket  # noqa: E402


class EndpointKnowledgeTests(LiveServerCase):
    def test_linked_and_suggested_tickets_and_articles(self):
        # Seed a synthetic RFC 5737 RMM endpoint
        (self.d / "rmm_agents.json").write_text(json.dumps({
            "agents": {
                "ep-know-1": {
                    "agent_id": "ep-know-1",
                    "hostname": "ws-finance-01",
                    "ip": "192.0.2.77",
                    "os": "windows",
                    "os_version": "Windows 11 Pro",
                    "customer_id": "cust_alpha",
                    "watched_services_down": [{"name": "PrintSpooler"}],
                    "inventory": {
                        "hardware": {"vendor": "Lenovo", "model": "ThinkPad-T14"},
                        "software": [{"name": "PostgreSQL 16"}, {"name": "7-Zip"}, {"name": "Edge"}],
                    },
                },
            },
        }), encoding="utf-8")

        # 1. Ticket directly linked to this endpoint
        t_linked = create_ticket(self.d, {
            "title": "Printer offline on ws-finance-01",
            "agent_id": "ep-know-1",
            "customer_id": "cust_alpha",
            "priority": "high",
        })
        self.assertTrue(t_linked.get("ok"), t_linked)

        # 2. Unlinked resolved ticket matching by stopped service + model
        t_sim = create_ticket(self.d, {
            "title": "PrintSpooler crash on ThinkPad-T14",
            "description": "Restarted PrintSpooler and cleared spool queue.",
            "status": "resolved",
            "customer_id": "cust_alpha",
        })
        self.assertTrue(t_sim.get("ok"), t_sim)

        # 3. Directly linked KB article + unlinked KB article matching installed software
        a_linked = save_runbook_wiki(self.d, {
            "title": "ws-finance-01 recovery notes",
            "content": "Endpoint specific notes",
            "device_id": "ep-know-1",
            "repo": "internal",
        })
        self.assertTrue(a_linked.get("ok"), a_linked)

        a_sim = save_runbook_wiki(self.d, {
            "title": "PostgreSQL 16 service troubleshooting",
            "content": "Fix PostgreSQL startup and PrintSpooler conflicts",
            "category": "Database",
            "repo": "internal",
        })
        self.assertTrue(a_sim.get("ok"), a_sim)

        # The same address at another customer, and a word that only contains "edge"
        other = create_ticket(self.d, {"title": "Router swap", "node_ip": "192.0.2.77", "customer_id": "cust_beta"})
        self.assertTrue(other.get("ok"), other)
        self.assertTrue(save_runbook_wiki(self.d, {"title": "Knowledge transfer", "content": "Nothing else", "repo": "internal"}).get("ok"))

        # Missing agentId -> 400; unknown agent -> 404
        st, _ = self.call("GET", "/api/rmm/endpoint-knowledge")
        self.assertEqual(st, 400)
        st, _ = self.call("GET", "/api/rmm/endpoint-knowledge?agentId=no-such-agent")
        self.assertEqual(st, 404)

        # Happy path
        st, res = self.call("GET", "/api/rmm/endpoint-knowledge?agentId=ep-know-1")
        self.assertEqual(st, 200, res)
        self.assertEqual(len(res["tickets"]), 1)
        self.assertEqual(res["tickets"][0]["title"], "Printer offline on ws-finance-01")
        self.assertEqual(len(res["articles"]), 1)
        self.assertEqual(res["articles"][0]["title"], "ws-finance-01 recovery notes")

        self.assertEqual(len(res["similarTickets"]), 1)
        self.assertEqual(res["similarTickets"][0]["title"], "PrintSpooler crash on ThinkPad-T14")
        self.assertIn("alert", res["similarTickets"][0]["reasons"])
        self.assertIn("model", res["similarTickets"][0]["reasons"])

        self.assertEqual(len(res["similarArticles"]), 1)
        self.assertEqual(res["similarArticles"][0]["title"], "PostgreSQL 16 service troubleshooting")
        self.assertIn("software", res["similarArticles"][0]["reasons"])


if __name__ == "__main__":
    unittest.main()
