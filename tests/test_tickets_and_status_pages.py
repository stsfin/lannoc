"""Tickets with a helpdesk link, status page passwords, and the standby servers in the agent installers."""
from __future__ import annotations

import unittest
from datetime import datetime
from unittest import mock

from live_server import LiveServerCase

import z9_standby_servers as ha
import z9_status_pages
import z9_tickets
import z9_rmm_agent as rmm


class TicketTests(LiveServerCase):
    def ticket(self, tid: str) -> dict:
        return next(t for t in z9_tickets.list_tickets(self.d)["tickets"] if t["id"] == tid)

    def test_the_helpdesk_only_changes_what_it_sends(self) -> None:
        cfg = self.call("POST", "/api/v57/tickets/psa-config", {"enabled": True})[1]["psa_config"]
        self.assertGreaterEqual(len(cfg["inbound_secret"]), 32)
        again = self.call("POST", "/api/v57/tickets/psa-config", {"enabled": True})[1]["psa_config"]
        self.assertEqual(again["inbound_secret"], cfg["inbound_secret"])
        hdr = {"X-PSA-Secret": cfg["inbound_secret"]}
        url = "/api/v57/tickets/webhook-inbound"
        self.assertEqual(self.raw("POST", url, {"title": "Synthetic", "external_id": "X1", "assignee": "Pat"}, token=False, headers=hdr)[0], 200)
        t = next(t for t in z9_tickets.list_tickets(self.d)["tickets"] if t["external_id"] == "X1")
        self.assertEqual(t["assignee"], "Pat")
        self.assertEqual(self.raw("POST", url, {"external_id": "X1", "status": "in_progress"}, token=False, headers=hdr)[0], 200)
        now = self.ticket(t["id"])
        self.assertEqual((now["status"], now["assignee"], now["external_id"]), ("in_progress", "Pat", "X1"))
        self.assertNotIn(cfg["inbound_secret"].encode(), self.raw("GET", "/api/v57/tickets")[1])
        self.assertTrue(self.call("GET", "/api/v57/tickets")[1]["psa_config"]["has_inbound_secret"])
        # The one typed on the page counts, and the next save without one keeps it.
        self.call("POST", "/api/v57/tickets/psa-config", {"enabled": True, "inbound_secret": " syn-typed "})
        self.call("POST", "/api/v57/tickets/psa-config", {"enabled": True})
        for secret, st in (("syn-typed", 200), (cfg["inbound_secret"], 401)):
            self.assertEqual(self.raw("POST", url, {"external_id": "X1"}, token=False, headers={"X-PSA-Secret": secret})[0], st)

    def test_the_deadline_follows_the_priority(self) -> None:
        t = z9_tickets.create_ticket(self.d, {"title": "Synthetic", "priority": "low"})["ticket"]
        z9_tickets.update_ticket(self.d, {"id": t["id"], "priority": "critical"})
        now = self.ticket(t["id"])
        hours = (datetime.fromisoformat(now["sla_due_at"].replace("Z", "+00:00")) - datetime.fromisoformat(now["created_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        self.assertAlmostEqual(hours, z9_tickets._SLA_HOURS["critical"], places=2)

    def test_open_tickets_are_not_pushed_out(self) -> None:
        rows = [{"id": i, "status": "open"} for i in range(3)] + [{"id": i, "status": "closed"} for i in range(3, 6)]
        self.assertEqual([t["id"] for t in z9_tickets._newest_tickets(rows, 4)], [0, 1, 2, 5])
        self.assertEqual([t["id"] for t in z9_tickets._newest_tickets(rows[:3], 2)], [1, 2])


class StatusPagePasswordTests(LiveServerCase):
    def test_guessing_is_stopped(self) -> None:
        self.call("POST", "/api/v57/status-pages/save", {"slug": "syn-lock", "title": "Synthetic", "enabled": True, "password": "syn-pw"})
        get = lambda pw: self.raw("GET", "/api/v57/status-pages/syn-lock", token=False, headers={"X-Status-Password": pw})[0]
        self.assertEqual({get("") for _ in range(12)}, {401})  # opening the page is no guess
        self.assertEqual({get(f"no{i}") for i in range(10)}, {401})
        self.assertEqual((get("one more"), get("syn-pw")), (429, 429))
        st, raw, _ = self.raw("GET", "/status/syn-lock?pw=syn-pw", token=False)
        self.assertEqual((st, b"Try again in 15 minutes" in raw), (429, True))
        code, res = z9_status_pages.public_status_page(self.d, "syn-lock", "syn-pw", {}, client="192.0.2.7")
        self.assertEqual((code, res["ok"]), (200, True))  # somebody else is not locked out
        with mock.patch.object(z9_status_pages.time, "monotonic", lambda real=z9_status_pages.time.monotonic: real() + 901):
            self.assertEqual(get("syn-pw"), 200)


class StatusPageCustomerTests(LiveServerCase):
    def test_a_page_of_one_customer_shows_only_theirs(self) -> None:
        rows = [{"agent_id": "a1", "hostname": "syn-one", "customer_id": "c1", "online": True}, {"agent_id": "a2", "hostname": "syn-two", "customer_id": "c2", "online": True}]
        windows = [{"name": "all", "scope_type": "all"}, {"name": "two", "scope_type": "customer", "customer_id": "c2"}, {"name": "device", "scope_type": "device"}]
        def shown() -> tuple[list[str], list[str]]:
            res = z9_status_pages.build_status_page_payload(self.d, "syn-cust", rmm_agents=rows, maint_windows=windows)
            return [c["name"] for c in res["components"]], [w["name"] for w in res["maintenance_windows"]]
        save = lambda **more: self.assertEqual(self.call("POST", "/api/v57/status-pages/save", {"slug": "syn-cust", "title": "Synthetic", **more})[0], 200)
        save(customer_id="c1")
        self.assertEqual(shown(), (["syn-one"], ["all"]))
        save()  # who does not mention the customer keeps it
        self.assertEqual(shown()[0], ["syn-one"])
        save(customer_id="")
        self.assertEqual(shown()[0], ["syn-one", "syn-two"])


class FailoverInstallerTests(LiveServerCase):
    def script(self, path: str) -> str:
        return self.raw("GET", path)[1].decode("utf-8")

    def test_every_installer_gets_the_standby_servers(self) -> None:
        good = "https://standby.example:8443"
        bad = self.call("POST", "/api/v57/ha/config", {"enabled": True, "standby_urls": [good, "https://x.example/';calc;'"]})
        self.assertEqual((bad[0], bad[1]["error_key"]), (400, "haErrUrl"))
        self.assertEqual(self.call("POST", "/api/v57/ha/config", {"enabled": True, "standby_urls": [good]})[0], 200)
        self.assertEqual(ha.failover_urls(self.d), [good])
        for make in (rmm.generate_linux_installer_sh, rmm.generate_windows_installer_ps1, rmm.generate_macos_installer_sh):
            with self.subTest(make.__name__):
                line = next(x for x in make("https://z9.example", "tok", failover_urls=[good, "https://x/'$(calc)"]).splitlines() if "--failover-urls" in x)
                self.assertIn(f"--failover-urls '{good}'", line)
                self.assertNotIn("calc", line)
                self.assertNotIn("--failover-urls", make("https://z9.example", "tok"))
        self.call("POST", "/api/v57/ha/config", {"enabled": False, "standby_urls": [good]})
        self.assertEqual(ha.failover_urls(self.d), [])


if __name__ == "__main__":
    unittest.main()
