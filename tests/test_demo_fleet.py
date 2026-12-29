"""The made-up endpoints, customers, tickets and logs of the enterprise demo: they come with the demo, refuse every command, and go without touching what is real."""
import _paths  # noqa: F401
import re
import unittest
from unittest import mock

import z9_demo_fleet as fleet
import z9_demo_map as demo_map
import z9_packet_storm as storm
import z9_rmm_agent as rmm
import z9_rmm_filevault as filevault
import z9_rmm_remote_desktop as desktop
import z9_rmm_warranty_digest as warranty
import z9_session_log as slog
import z9_tickets as tickets
from test_live_sessions import LiveSessionCase


class DemoFleetTests(LiveSessionCase):
    def setUp(self):
        super().setUp()
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            for key in ("agents", "customers", "commands"):
                st.pop(key, None)
            rmm._save_state(self.d, st)

    def files(self):
        return {p.name: p.read_text(encoding="utf-8") for p in self.d.rglob("*.json") if "backups" not in p.parts}

    def test_it_shows_the_new_features(self):
        self.assertTrue(fleet.add(self.d))
        listed = {a["hostname"]: a for a in rmm.list_rmm_agents(self.d)["agents"]}
        self.assertEqual((listed["HQ-FS-01"]["online"], listed["BRANCH-MAC-02"]["online"]), (True, False))
        self.assertTrue(listed["HQ-FS-01"]["telemetry"]["update_cache"]["running"])
        self.assertEqual({a["os"] for a in listed.values()}, {"windows", "macos", "linux"})  # as an agent reports it
        self.assertFalse([a for a in listed.values() if "signing_key" in a or "token_hash" in a])
        self.assertEqual({t["status"] for t in tickets.list_tickets(self.d)["tickets"]} & {"open", "pending", "in_progress", "closed"}, {"open", "pending", "in_progress", "closed"})
        self.assertEqual({i["hostname"]: i["filevault_enabled"] for i in filevault.get_macos_posture_summary(self.d)["items"]}, {"DESIGN-MAC-01": True, "BRANCH-MAC-02": False})
        self.assertEqual((len(storm.list_packet_storm_events(self.d)["events"]), slog.list_entries(self.d)["total"]), (1, 3))

    def test_every_endpoint_is_on_the_map_with_the_same_address(self):
        nodes = {n["label"].split(" (")[0]: n["ips"][0] for n in demo_map.build_enterprise_demo_topology()["nodes"]}
        for e in fleet._endpoints():
            self.assertEqual(nodes.get(e["hostname"]), e["ip"], e["hostname"])

    def test_no_command_and_no_remote_desktop(self):
        fleet.add(self.d)
        self.assertEqual(rmm.dispatch_signed_command(self.d, "demo-ws01", "echo synthetic")["error_key"], "rmmErrDemo")
        self.assertEqual(desktop.start_rd_session(self.d, "demo-ws01")["error_key"], "rmmErrDemo")
        self.assertFalse(rmm._load_state(self.d).get("commands"))

    def test_no_made_up_serial_number_goes_to_a_maker(self):
        fleet.add(self.d)
        with mock.patch.object(warranty, "lookup_allowed_in", return_value=True), mock.patch("z9_hardware_warranty.lookup_hardware_warranty") as ask:
            self.assertEqual(warranty.tick_weekly_warranty_refresh(self.d), 0)
        ask.assert_not_called()

    def test_it_goes_without_a_trace_and_twice_is_once(self):
        fleet.add(self.d)
        once = {k: len(v) for k, v in self.files().items()}
        fleet.add(self.d)
        self.assertEqual(set(self.files()), set(once))
        self.assertEqual(slog.list_entries(self.d)["total"], 3)
        fleet.remove(self.d)
        self.assertEqual([k for k, v in self.files().items() if re.search(r'"demo-', v)], [])

    def test_real_data_stays_and_is_not_mixed(self):
        rmm.save_customer(self.d, {"name": "Real Synthetic"})
        slog.log_start(self.d, "real-1", "rd", "syn", "SYN-PC", "syn-tech")
        before = self.files()
        self.assertFalse(fleet.add(self.d))
        fleet.remove(self.d)
        self.assertEqual(self.files(), before)

    def test_a_ticket_of_its_own_survives_the_end_of_the_demo(self):
        fleet.add(self.d)
        mine = tickets.create_ticket(self.d, {"title": "Synthetic"})["ticket"]["id"]
        fleet.remove(self.d)
        self.assertEqual([t["id"] for t in tickets.list_tickets(self.d)["tickets"]], [mine])


if __name__ == "__main__":
    unittest.main()
