"""What somebody who is limited to one customer does not get from the lists of the whole server, and pages without a sign-in."""
from __future__ import annotations

import http.client
import json
import unittest
from unittest import mock

from msp_fleet_case import TECH_A, FleetCase


class ListsForOneCustomer(FleetCase):
    def as_a(self, path: str) -> dict:
        st, res = self.call("GET", path, headers={"X-Z9-Rmm-Group": TECH_A})
        self.assertEqual(st, 200, (path, res))
        return res

    def test_dashboards_come_without_the_share_link(self) -> None:
        import z9_custom_dashboards as cdb
        did = cdb.save_custom_dashboard(self.d, {"name": "Syn", "widgets": ["devices_online"]})["dashboard"]["id"]
        cdb.set_board_share(self.d, did, True)
        self.assertIn("/board/share/", json.dumps(self.call("GET", "/api/v63/dashboards")[1]))
        res = self.as_a("/api/v63/dashboards")
        self.assertIn(did, json.dumps(res))
        self.assertNotIn("/board/share/", json.dumps(res))

    def test_patch_rings(self) -> None:
        import z9_patch_rings as pr
        def ring(rid: str, *agents: str) -> dict:
            return {"id": rid, "name": rid, "status": "soaking", "pilot_dispatch": {"sent_agents": list(agents), "command_ids": ["c-1"], "skipped": 0}}
        pr._save(self.d, [ring("r-both", "a-srv", "b-pc"), ring("r-b", "b-pc")])
        self.addCleanup(pr._save, self.d, [])
        rows = self.as_a("/api/v56/rmm-agent/patch-rings")["rollouts"]
        self.assertEqual([(r["id"], r["pilot_dispatch"]["sent_agents"]) for r in rows], [("r-both", ["a-srv"])])

    def test_policy_folders_and_status_pages(self) -> None:
        import z9_policies
        import z9_status_pages as sp
        for cid in ("syn-a", "syn-b", ""):
            z9_policies.save_policy_folder(self.d, {"name": f"Folder {cid or 'all'}", "customer_id": cid})
            sp.save_status_page(self.d, {"slug": f"page-{cid or 'all'}", "title": "Syn", "customer_id": cid})
        self.assertEqual({f["name"] for f in self.as_a("/api/v56/policies")["folders"]}, {"Folder syn-a", "Folder all"})
        self.assertEqual([p["slug"] for p in self.as_a("/api/v57/status-pages")["pages"]], ["page-syn-a"])

    def test_maintenance_windows(self) -> None:
        import z9_maintenance as mw
        for kind, ids in (("customer", ("syn-a", "syn-b")), ("agent", ("a-srv", "b-pc")), ("all", ("",))):
            for i in ids:
                self.assertTrue(mw.save_window(self.d, {"name": f"{kind} {i}", "scope_type": kind, "scope_id": i, "recurrence": "daily", "start_time": "02:00",
                                                        "duration_min": 60})["ok"])
        self.addCleanup(mw._save, self.d, [])
        for path in ("/api/noc/maintenance", "/api/v40/maintenance", "/api/v56/maintenance-windows"):
            text = json.dumps(self.as_a(path))
            self.assertEqual("a-srv" in text, path != "/api/v40/maintenance", path)  # that one lists no endpoints
            self.assertNotIn("syn-b", text, path)
            self.assertNotIn("b-pc", text, path)

    def test_honeypot_sensors_and_outside_tickets(self) -> None:
        import z9_helpdesk
        with mock.patch.object(z9_helpdesk, "list_psa_tickets", lambda _d: [{"id": "T1", "subject": "Beta"}]):
            self.assertEqual(self.as_a("/api/v48/ticketing/tickets")["tickets"], [])
            self.assertEqual(len(self.call("GET", "/api/v48/ticketing/tickets")[1]["tickets"]), 1)
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["b-pc"]["device_role"] = "server"
            self.rmm._save_state(self.d, st)
        self.assertEqual([s["id"] for s in self.as_a("/api/v63/honeypot/config")["available_sensors"]], ["a-srv"])

    def test_a_limited_role_makes_reports_of_its_own_customers(self) -> None:
        go = lambda cid: self.call("POST", "/api/v57/reports/generate", {"report_type": "disk_smart_health", "customer_id": cid}, headers={"X-Z9-Rmm-Group": TECH_A})
        self.assertEqual(go("syn-b")[0], 403)
        st, res = go("syn-a")
        self.assertEqual(st, 200, res)
        self.assertNotIn("B-PC", json.dumps(res))
        self.assertIn(self.call("POST", "/api/v57/reports/generate", {}, token=False)[0], (401, 403))


class PagesWithoutASignIn(FleetCase):
    def get(self, path: str) -> tuple[int, bytes]:
        """As it is written: urllib would tidy up the address."""
        con = http.client.HTTPConnection("127.0.0.1", int(self.base.rsplit(":", 1)[1]), timeout=20)
        self.addCleanup(con.close)
        con.putrequest("GET", path)
        con.endheaders()
        r = con.getresponse()
        return r.status, r.read()

    def test_more_slashes_open_no_way_around_the_sign_in(self) -> None:
        for start in ("/", "//", "///"):
            for name in ("topology.json", "api/settings"):
                self.assertEqual(self.get(start + name)[0], 401, start + name)
            self.assertIn(b"TOPOLOGY_DATA = null", self.get(start + "topology-data.js")[1])
        self.assertEqual(self.get("/manifest.json")[0], 200)

    def test_portals_and_status_pages_go_away_with_their_module(self) -> None:
        import z9_modules
        import z9_status_pages as sp
        sp.save_status_page(self.d, {"slug": "syn-page", "title": "Syn"})
        self.assertEqual(self.get("/status/syn-page")[0], 200)
        res = json.loads(self.get("/api/v57/status-pages/syn-page")[1])
        self.assertNotIn("scope_id", json.dumps(res))
        self.assertNotIn('"role"', json.dumps(res))
        z9_modules.save_modules_config(self.d, {"modules": {"services_view": False, "portal": False}})
        self.addCleanup(z9_modules.save_modules_config, self.d, {"profile": "enterprise_msp"})
        self.assertEqual((self.get("/status/syn-page")[0], self.get("/portal/syn")[0]), (404, 404))
        self.assertEqual(self.get("/api/v57/status-pages/syn-page")[0], 403)


if __name__ == "__main__":
    unittest.main()
