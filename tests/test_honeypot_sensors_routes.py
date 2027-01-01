"""Decoy settings and hits (/api/v63/honeypot/*)."""
from __future__ import annotations

import unittest

from live_server import LiveServerCase

P = "/api/v63/honeypot/"


class HoneypotSensorTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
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

    def test_a_sensor_says_that_its_firewall_is_closed(self) -> None:
        import z9_honeypot_sensors as hs
        self.call("POST", P + "config", {"enabled": True, "acknowledged_risks": True, "sensor_ids": ["srv"]})
        for said, kept in ((True, True), (False, None), ("yes", None)):
            hs.report_sensor_status(self.d, "srv", [2222], [], said)
            self.assertEqual(self.call("GET", P + "config")[1]["sensor_status"]["srv"].get("firewall_closed"), kept, said)
        hs.report_sensor_status(self.d, "srv", [], [], True)
        self.assertNotIn("firewall_closed", self.call("GET", P + "config")[1]["sensor_status"]["srv"], "no port is open")

    def test_bad_settings_are_refused(self) -> None:
        ok = {"enabled": True, "acknowledged_risks": True}
        for body in ({"enabled": True}, {"enabled": True, "acknowledged_risks": "false"}, {**ok, "sensor_ids": ["pc"]}, {**ok, "sensor_ids": ["nobody"]},
                     {**ok, "decoys": ["x"]}, {**ok, "decoys": [{"port": 0, "service": "x"}]}):
            st, res = self.call("POST", P + "config", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)

    def test_probe_agent_opens_real_decoy_ports_warns_in_use_and_reports_knock(self) -> None:
        import importlib.util
        import socket
        import time
        from pathlib import Path
        import z9_probe_hub as ph

        # Enroll a real probe with a token
        enr = ph.create_enrollment_token(self.d, site_name="Branch", subnet="192.168.50.0/24")
        reg = ph.register_probe(self.d, {"enrollToken": enr["enrollToken"], "name": "BranchProbe", "hostname": "pi-probe"})
        pid, ptok = reg["probeId"], reg["token"]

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

        # Configure the probe as a decoy sensor
        st_c, _ = self.call("POST", P + "config", {
            "enabled": True, "acknowledged_risks": True, "sensor_ids": [pid],
            "decoys": [{"port": free_port, "service": "SSH", "enabled": True}, {"port": occ_port, "service": "HTTP", "enabled": True}],
        })
        self.assertEqual(st_c, 200)

        # Probe check-in receives assigned decoy_ports from /api/v52/probe/report
        st_r, rep = self.call("POST", "/api/v52/probe/report", {"subnet": "192.168.50.0/24", "hosts": []}, headers={"X-Probe-Token": ptok})
        self.assertEqual(st_r, 200, rep)
        self.assertEqual({d["port"] for d in rep.get("decoy_ports") or []}, {free_port, occ_port})

        # Load the ACTUAL probe script modules/rmm/z9-probe.py and run its _DecoyPortManager against our live server
        agent_py = Path(__file__).resolve().parent.parent / "modules" / "rmm" / "z9-probe.py"
        spec = importlib.util.spec_from_file_location("z9_probe_agent_test", str(agent_py))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mgr = mod._DecoyPortManager(bind_host="127.0.0.1")
        self.addCleanup(mgr.stop)
        bound, failed = mgr.sync(self.base, ptok, rep["decoy_ports"])
        self.assertEqual(bound, [free_port])
        self.assertEqual([f["port"] for f in failed], [occ_port])

        # Knock on the real loopback decoy port -> probe reports hit to /api/v63/honeypot/sensor-report
        with socket.create_connection(("127.0.0.1", free_port), timeout=3):
            pass
        evs = []
        for _ in range(30):
            evs = self.call("GET", P + "events")[1]["events"]
            if evs:
                break
            time.sleep(0.05)
        self.assertTrue(evs, "Expected probe to report TCP knock to server")
        self.assertEqual(evs[0]["sensor_id"], pid)
        self.assertEqual(evs[0]["dst_port"], free_port)

        # Config now truthfully reports listening=True + bound_ports + port-in-use failed_ports
        cfg = self.call("GET", P + "config")[1]
        self.assertTrue(cfg["listening"])
        self.assertEqual(cfg["sensor_status"][pid]["bound_ports"], [free_port])
        self.assertEqual(cfg["sensor_status"][pid]["failed_ports"][0]["port"], occ_port)

        # The list changes: the port that stays keeps listening, and the one that was in use is tried again
        occupied.close()
        bound, failed = mgr.sync(self.base, ptok, rep["decoy_ports"])
        self.assertEqual((bound, failed), (sorted([free_port, occ_port]), []))
        self.assertEqual(self.call("GET", P + "config")[1]["sensor_status"][pid]["bound_ports"], bound)
        keep = [d for d in rep["decoy_ports"] if d["port"] == free_port]
        self.assertEqual(mgr.sync(self.base, ptok, keep), ([free_port], []))
        with socket.create_connection(("127.0.0.1", free_port), timeout=3):
            pass
        time.sleep(1.2)
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", occ_port), timeout=3)
        self.call("POST", P + "config", {"enabled": False, "sensor_ids": [pid]})
        cfg = self.call("GET", P + "config")[1]
        self.assertEqual((cfg["listening"], cfg["sensor_status"]), (False, {}))

        # Unauthenticated sensor-report is refused (401)
        st_no, _ = self.call("POST", P + "sensor-report", {"bound_ports": [free_port]})
        self.assertEqual(st_no, 401)

    def test_available_sensors_and_knock_triggers_alert_and_ticket(self) -> None:
        from unittest import mock
        from z9_psa_store import _load as _load_psa

        # available_sensors includes server-role agent 'srv' and excludes workstation 'pc'
        cfg = self.call("GET", P + "config")[1]
        ids = {s["id"]: s["kind"] for s in cfg.get("available_sensors") or []}
        self.assertEqual(ids.get("srv"), "server")
        self.assertNotIn("pc", ids)

        # Recording a knock dispatches a 'canary_hit' alert via _alerts.notify AND creates a critical alert ticket
        calls: list[tuple] = []
        with mock.patch.object(self.sm._alerts, "notify", side_effect=lambda *a: calls.append(a) or True):
            st, res = self.hit(sensor_id="srv", service="SSH", dst_port=2222)
        self.assertEqual(st, 200, res)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "canary_hit")
        self.assertIn("2222", calls[0][3])
        self.assertIn("Laptop", calls[0][3])
        dedup = (_load_psa(self.d).get("dedup_tickets") or {})
        self.assertIn("decoy:srv:192.0.2.7:2222", dedup)
        self.assertEqual(dedup["decoy:srv:192.0.2.7:2222"]["priority"], "critical")


if __name__ == "__main__":
    unittest.main()
