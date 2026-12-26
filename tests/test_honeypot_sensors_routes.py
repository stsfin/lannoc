"""Decoy settings and hits (/api/v63/honeypot/*)."""
from __future__ import annotations

import unittest

from live_server import LiveServerCase

P = "/api/v63/honeypot/"


class HoneypotSensorTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        for f in ("honeypot_config.json", "honeypot_events.json"):
            (self.d / f).unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["agents"] = {a: {"agent_id": a, "hostname": a, "device_role": r} for a, r in (("srv", "server"), ("pc", "workstation"))}
            rmm._save_state(self.d, st)
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [{"id": "n1", "label": "Laptop", "ips": ["192.0.2.7"], "mac": "02:00:00:00:00:07"}]})

    def hit(self, **body: object) -> tuple[int, dict]:
        return self.call("POST", P + "alert", {"src_ip": "192.0.2.7", "dst_port": 2222, **body})

    def test_a_hit_names_the_device_on_the_map(self) -> None:
        by_ip, by_mac = self.hit()[1]["event"], self.hit(src_ip="192.0.2.99", src_mac="02-00-00-00-00-07")[1]["event"]
        self.assertEqual([(e["matched_node"] or {}).get("label") for e in (by_ip, by_mac)], ["Laptop", "Laptop"])
        self.assertIsNone(self.hit(src_ip="192.0.2.99")[1]["event"]["matched_node"])
        self.assertEqual(self.call("GET", P + "events")[1]["count"], 3)

    def test_bad_hits_are_refused(self) -> None:
        for body in ({"src_ip": ""}, {"src_ip": "<b>"}, {"dst_port": 0}, {"dst_port": 70000}, {"dst_port": "x"}):
            st, res = self.hit(**body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)

    def test_the_settings_say_that_nothing_listens(self) -> None:
        self.assertEqual(self.call("POST", P + "config", {"enabled": True, "acknowledged_risks": True, "sensor_ids": ["srv"]})[0], 200)
        res = self.call("GET", P + "config")[1]
        self.assertIs(res["config"].get("acknowledged_risks"), True)
        self.assertIs(res.get("listening"), False)

    def test_bad_settings_are_refused(self) -> None:
        ok = {"enabled": True, "acknowledged_risks": True}
        for body in ({"enabled": True}, {"enabled": True, "acknowledged_risks": "false"}, {**ok, "sensor_ids": ["pc"]}, {**ok, "sensor_ids": ["nobody"]},
                     {**ok, "decoys": ["x"]}, {**ok, "decoys": [{"port": 0, "service": "x"}]}):
            st, res = self.call("POST", P + "config", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)


if __name__ == "__main__":
    unittest.main()
