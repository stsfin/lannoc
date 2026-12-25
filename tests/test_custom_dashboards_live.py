"""Synthetic bidirectional tests for live saved boards, start-page selection, and read-only share links."""
from __future__ import annotations

import unittest

import live_server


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
        self.assertIn(b"Read-Only", pub_html)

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


if __name__ == "__main__":
    unittest.main()
