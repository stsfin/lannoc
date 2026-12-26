"""Decoy settings and hits (/api/v63/honeypot/*)."""
from __future__ import annotations

import unittest

from live_server import LiveServerCase

P = "/api/v63/honeypot/"


class HoneypotSensorTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        for f in ("honeypot_config.json", "honeypot_events.json", "honeypot_sensor_status.json"):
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

    def test_decoy_listener_port_in_use_warning_and_sensor_report_roundtrip(self) -> None:
        import socket
        import time
        import lannoc_honeypot_sensors as hp
        import lannoc_rmm_agent as rmm

        # Enroll a real server agent with a token
        enr = rmm.create_enrollment_token(self.d, device_role="server")
        reg = rmm.register_rmm_agent(self.d, {"enroll_token": enr["token"], "hostname": "SRV-DECOY", "os": "linux"})
        self.assertTrue(reg.get("ok"), reg)
        aid, atok = reg["agent_id"], reg["agent_token"]

        # Occupy one ephemeral port, find one free ephemeral port
        occupied = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        occ_port = occupied.getsockname()[1]
        self.addCleanup(occupied.close)

        probe_s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe_s.bind(("127.0.0.1", 0))
        free_port = probe_s.getsockname()[1]
        probe_s.close()

        st_c, _ = self.call("POST", P + "config", {
            "enabled": True, "acknowledged_risks": True, "sensor_ids": [aid],
            "decoys": [{"port": free_port, "service": "SSH", "enabled": True}, {"port": occ_port, "service": "HTTP", "enabled": True}],
        })
        self.assertEqual(st_c, 200)

        hits: list[tuple[str, int, str]] = []
        listener = hp.DecoyPortListener(hp.get_sensor_decoys(self.d, aid), lambda ip, p, svc: hits.append((ip, p, svc)), bind_host="127.0.0.1")
        bound, failed = listener.start()
        self.addCleanup(listener.stop)
        self.assertEqual(bound, [free_port])
        self.assertEqual([f["port"] for f in failed], [occ_port])

        # Knock on the real loopback decoy port
        with socket.create_connection(("127.0.0.1", free_port), timeout=3):
            pass
        for _ in range(20):
            if hits:
                break
            time.sleep(0.05)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][1], free_port)

        # Unauthenticated sensor-report is refused (401)
        st_no, _ = self.call("POST", P + "sensor-report", {"bound_ports": bound, "failed_ports": failed})
        self.assertEqual(st_no, 401)

        # Authenticated sensor-report updates listening status + port-in-use warning + records hit
        st_rep, rep = self.call(
            "POST", P + "sensor-report",
            {"bound_ports": bound, "failed_ports": failed, "hit": {"src_ip": "192.0.2.7", "dst_port": free_port, "service": "SSH"}},
            headers={"Authorization": f"Bearer {atok}"},
        )
        self.assertEqual(st_rep, 200, rep)
        cfg = self.call("GET", P + "config")[1]
        self.assertTrue(cfg["listening"])
        self.assertEqual(cfg["sensor_status"][aid]["bound_ports"], [free_port])
        self.assertEqual(cfg["sensor_status"][aid]["failed_ports"][0]["port"], occ_port)
        evs = self.call("GET", P + "events")[1]
        self.assertEqual(evs["events"][0]["sensor_id"], aid)
        self.assertEqual(evs["events"][0]["dst_port"], free_port)


if __name__ == "__main__":
    unittest.main()
