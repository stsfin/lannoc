"""Which offline device is the cause, and which are only cut off (/api/v63/alert-correlation/*)."""
from __future__ import annotations

import json
import time
import unittest

from live_server import LiveServerCase

P = "/api/v63/alert-correlation/"


def node(nid: str, online: bool = True, category: str = "other") -> dict:
    return {"id": nid, "label": nid.upper(), "category": category, "online": online}


class AlertCorrelationTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "alert_correlation.json").unlink(missing_ok=True)
        self.save_map({"meta": {"version": 1}, "nodes": [
            node("gw", category="router"), node("sw1", False), node("sw2"), node("ap1", False), node("cam", False), node("both", False), node("lone", False), node("pc")],
            # cam -> ap1 is drawn towards the router: the direction somebody drew a line in says nothing.
            "links": [{"from": "gw", "to": "sw1"}, {"from": "gw", "to": "sw2"}, {"from": "sw1", "to": "ap1"}, {"from": "cam", "to": "ap1"},
                      {"from": "sw1", "to": "both"}, {"from": "sw2", "to": "both"}, {"from": "sw2", "to": "pc"}]})
        now = int(time.time())

        def change(nid: str, ago: int, up: int) -> dict:
            return {"nodeId": nid, "status": "up" if up else "down", "ts": now - ago}
        (self.d / "node_state_events.json").write_text(json.dumps({"states": {}, "events":
            [change("pc", 60 * i, i % 2) for i in range(6)] + [change("sw2", 86400 + 60 * i, i % 2) for i in range(9)]}), encoding="utf-8")

    def test_devices_behind_a_dead_switch_are_grouped_under_it(self) -> None:
        st, res = self.call("GET", P + "evaluate")
        self.assertEqual(st, 200)
        self.assertEqual({g["root_node_id"]: sorted(d["node_id"] for d in g["downstream"]) for g in res["groups"]}, {"sw1": ["ap1", "cam"]})
        self.assertEqual((res["offline_count"], res["grouped_count"]), (5, 2))
        # "both" has a second way to the router that works, "lone" is linked to nothing: both are off by themselves.
        self.assertEqual(sorted(a["node_id"] for a in res["root_alerts"]), ["both", "lone", "sw1"])

    def test_going_up_and_down_is_counted_from_the_outage_log(self) -> None:
        res = self.call("GET", P + "evaluate")[1]
        self.assertEqual([(f["node_id"], f["transitions"]) for f in res["flapping"]], [("pc", 6)])  # sw2 did so yesterday
        self.assertEqual(self.call("POST", P + "config", {"flapping_threshold": 7})[0], 200)
        self.assertEqual(self.call("GET", P + "evaluate")[1]["flapping"], [])
        self.call("POST", P + "config", {"flapping_threshold": 2, "flapping_window_min": 2})
        self.assertLessEqual(self.call("GET", P + "evaluate")[1]["flapping"][0]["transitions"], 3)

    def test_suppression_and_escalation_fields_are_transparent(self) -> None:
        self.call("POST", P + "config", {"flapping_threshold": 4, "escalation_min": 20})
        ev = self.call("GET", P + "evaluate")[1]
        cfg = self.call("GET", P + "config")[1]["config"]
        self.assertIsInstance(ev.get("suppressed"), list)
        self.assertIsInstance(ev.get("pending_escalations"), list)
        self.assertEqual(cfg.get("escalation_min"), 20)

    def test_alerts_can_be_handed_in(self) -> None:
        res = self.call("POST", P + "evaluate", {"alerts": [{"node_id": "sw2"}, {"node_id": "pc", "transitions": 1}, {"node_id": "nope"}, "x"]})[1]
        self.assertEqual([(g["root_node_id"], [d["node_id"] for d in g["downstream"]]) for g in res["groups"]], [("sw2", ["pc"])])

    def test_bad_settings_are_refused(self) -> None:
        for body in ({"flapping_threshold": "x"}, {"flapping_window_min": 0}, {"flapping_threshold": 1}):
            st, res = self.call("POST", P + "config", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)

    def test_a_second_router_is_not_taken_for_the_way_out(self) -> None:
        self.save_map({"meta": {"version": 1}, "nodes": [node("old", False, "router"), node("sw", False, "switch"), node("gw", category="firewall"), node("wan", category="wan")],
                       "links": [{"from": "wan", "to": "gw"}, {"from": "gw", "to": "sw"}, {"from": "sw", "to": "old"}]})
        res = self.call("GET", P + "evaluate")[1]
        self.assertEqual([(g["root_node_id"], [d["node_id"] for d in g["downstream"]]) for g in res["groups"]], [("sw", ["old"])])

    def test_an_internet_outage_is_not_the_cause_of_what_is_inside(self) -> None:
        self.save_map({"meta": {"version": 1}, "nodes": [node("wan", False, "wan"), node("gw", category="router"), node("pc", False)],
                       "links": [{"from": "wan", "to": "gw"}, {"from": "gw", "to": "pc"}]})
        self.assertEqual(sorted(a["node_id"] for a in self.call("GET", P + "evaluate")[1]["root_alerts"]), ["pc", "wan"])

if __name__ == "__main__":
    unittest.main()
