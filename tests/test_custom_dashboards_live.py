"""Synthetic bidirectional tests for live saved boards, start-page selection, and read-only share links."""
from __future__ import annotations

import time
import unittest

import live_server
import lannoc_custom_dashboards as boards
import lannoc_netflow
import lannoc_rmm_agent as rmm


class TestCustomDashboardsLive(live_server.LiveServerCase):
    def test_board_live_widgets_start_page_and_share_lifecycle(self) -> None:
        # 1. Create a board and set as start page
        st, saved = self.call("POST", "/api/v63/dashboards/save", {
            "name": "NOC Overview",
            "is_start_page": True,
            "widgets": [{"type": "kpi_uptime"}, {"type": "open_tickets"}, {"type": "alert_feed"}],
        })
        self.assertEqual(st, 200)
        self.assertTrue(saved["ok"])
        did = saved["dashboard"]["id"]
        self.assertTrue(saved["dashboard"]["is_start_page"])

        # 2. Fetch live widget JSON
        st_live, live = self.call("GET", f"/api/v63/dashboards/live?id={did}")
        self.assertEqual(st_live, 200)
        self.assertEqual([w["type"] for w in live["widgets"]], ["kpi_uptime", "open_tickets", "alert_feed"])
        self.assertTrue(live["widgets"][0]["value"])

        # 3. Fetch live HTML page /board/<id>
        st_html, raw_html, _ = self.raw("GET", f"/board/{did}")
        self.assertEqual(st_html, 200)
        self.assertIn(b"NOC Overview", raw_html)

        # 4. Enable read-only share link and verify unauthenticated access
        st_sh, sh = self.call("POST", "/api/v63/dashboards/share", {"id": did, "enable": True})
        self.assertEqual(st_sh, 200)
        self.assertTrue(sh["shared"])
        share_url = sh["share_url"]
        self.assertTrue(share_url.startswith("/board/share/"))

        st_pub, pub_html, _ = self.raw("GET", share_url, token=False)
        self.assertEqual(st_pub, 200)
        self.assertIn(b"NOC Overview", pub_html)
        self.assertIn(b"v83ReadOnly", pub_html)

        # 5. Revoke share link -> 404
        st_rev, rev = self.call("POST", "/api/v63/dashboards/share", {"id": did, "enable": False})
        self.assertEqual(st_rev, 200)
        self.assertFalse(rev["shared"])
        st_pub2, _, _ = self.raw("GET", share_url, token=False)
        self.assertEqual(st_pub2, 404)

        # 6. Delete board -> cleans up start_board_id
        st_del, res_del = self.call("POST", "/api/v63/dashboards/delete", {"id": did})
        self.assertEqual(st_del, 200)
        self.assertTrue(res_del["ok"])
        st_list, lst = self.call("GET", "/api/v63/dashboards")
        self.assertEqual(st_list, 200)
        self.assertEqual(lst["start_board_id"], "")


    def test_the_numbers_come_from_what_is_stored(self) -> None:
        st = rmm._load_state(self.d)
        for aid, customer, waiting in (("b1", "cust-a", 0), ("b2", "cust-b", 3)):
            st["agents"][aid] = {"agent_id": aid, "hostname": aid, "os": "windows", "customer_id": customer, "signing_key": "00" * 32, "last_seen_ts": time.time(),
                                 "telemetry": {"pending_updates": waiting}, "available_updates": [{"id": f"u{i}"} for i in range(waiting)], "updates_scanned_at": "2026-12-25T10:00:00Z"}
        rmm._save_state(self.d, st)
        self.addCleanup(lambda: rmm._save_state(self.d, {**rmm._load_state(self.d), "agents": {}}))
        lannoc_netflow.record_flow("192.0.2.20", "192.0.2.30", 443, 6, 9 * 1048576)
        topo = {"nodes": [{"id": "pc", "label": "Backup PC", "ips": ["192.0.2.20"], "online": True}, {"id": "ph", "label": "Phone", "online": False, "mobileDevice": True}]}

        def values(scope=None):
            board = {"id": "x", "name": "x", "widgets": [{"type": t} for t in boards._TITLES]}
            return {w["type"]: w for w in boards.build_live_board(self.d, topo, {}, board, {"internetMs": 12.5}, scope)["widgets"]}
        all_ = values()
        self.assertEqual([w["type"] for w in all_.values() if w["status"] == "error"], [])
        self.assertEqual(all_["kpi_uptime"]["value"], "1/1", "a phone that is away is not down")
        self.assertEqual((all_["rmm_patch_ring"]["value"], all_["rmm_patch_ring"]["detail"]), ("50%", "1/2"))
        self.assertEqual(values(["cust-a"])["rmm_patch_ring"]["detail"], "1/1")
        self.assertEqual(all_["sparkline_latency"]["value"], "12.5 ms")
        self.assertNotEqual(all_["top_talkers"]["value"], "—")
        self.assertEqual(values(["cust-a"])["top_talkers"]["value"], "—", "traffic belongs to no customer")


if __name__ == "__main__":
    unittest.main()
