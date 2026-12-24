"""Port-exposure drift (against listeners on this computer) and packet storm events (made-up switch counters)."""
from __future__ import annotations

import socket
import time
import unittest
from unittest import mock

from live_server import LiveServerCase

V = "/api/v60/"


class PortExposureTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "port_exposure_audit.json").unlink(missing_ok=True)

    def listen(self) -> socket.socket:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        s.listen(8)
        self.addCleanup(s.close)
        return s

    def run_audit(self, ports: list[int]) -> dict:
        st, res = self.call("POST", V + "port-exposure/run", {"targets": [{"ip": "127.0.0.1", "label": "SYN", "ports": ports}]})
        self.assertEqual(st, 200, res)
        return res["results"][0]

    def test_a_new_open_port_is_drift_until_it_is_accepted(self) -> None:
        a = self.listen().getsockname()[1]
        self.assertEqual(self.run_audit([a])["baseline_ports"], [a])
        b = self.listen().getsockname()[1]
        r = self.run_audit([a, b])
        self.assertEqual((r["unexpected_ports"], r["drifted"]), ([b], True))
        st, res = self.call("POST", V + "port-exposure/run", {"accept_ips": ["127.0.0.1"]})
        self.assertEqual((st, res.get("accepted")), (200, ["127.0.0.1"]), res)
        self.assertEqual(self.run_audit([a, b])["drifted"], False)

    def test_the_map_is_checked_when_no_target_is_named(self) -> None:
        self.save_map({"nodes": [{"id": "syn", "label": "SYN", "ips": ["127.0.0.1"]}, {"id": "noip", "label": "No address"}], "links": []})
        t0 = time.time()
        st, res = self.call("POST", V + "port-exposure/run")
        self.assertEqual((st, [r["label"] for r in res["results"]]), (200, ["SYN"]))
        self.assertLess(time.time() - t0, 3.0, "ports are tried side by side")

    def test_a_device_that_was_off_gets_no_empty_baseline(self) -> None:
        import lannoc_port_exposure as pe
        t = [{"ip": "192.0.2.7", "label": "SYN", "ports": [22, 80]}]
        with mock.patch.object(socket, "create_connection", side_effect=TimeoutError("synthetic: no answer")):
            res = pe.run_port_exposure_audit(self.d, t)
        self.assertEqual((res["results"][0].get("answered"), res["results"][0]["baseline_ports"]), (False, []))

        def on(addr, timeout=0):
            if addr[1] == 80:
                raise ConnectionRefusedError("synthetic")
            return mock.MagicMock()
        with mock.patch.object(socket, "create_connection", on):
            res = pe.run_port_exposure_audit(self.d, t)
        self.assertEqual((res["drift_count"], res["results"][0]["baseline_ports"]), (0, [22]), "its first check is this one")

    def test_every_device_of_the_map_is_checked_at_its_private_ipv4_address(self) -> None:
        self.save_map({"nodes": [{"id": f"n{i}", "label": f"N{i}", "ips": ["fe80::1", f"127.0.1.{i}"]} for i in range(1, 21)]
                       + [{"id": "wan", "label": "WAN", "ip": "8.8.8.8"}, {"id": "same", "label": "Same", "ip": "127.0.1.1"}], "links": []})
        with mock.patch.object(socket, "create_connection", side_effect=ConnectionRefusedError("synthetic")):
            res = self.call_in_process()
        self.assertEqual(sorted(r["ip"] for r in res["results"]), sorted(f"127.0.1.{i}" for i in range(1, 21)))

    def call_in_process(self) -> dict:
        import lannoc_port_exposure as pe
        out = {}
        req = mock.MagicMock(data_dir=self.d)
        req.body.return_value, req.topology.return_value = {}, self.sm.load_topology()
        req.send_result.side_effect = lambda r, *a: out.update(r)
        pe._route_run(req)
        return out

    def test_wrong_ports_are_refused(self) -> None:
        for ports in (["ssh"], [0], [70000]):
            st, res = self.call("POST", V + "port-exposure/run", {"targets": [{"ip": "127.0.0.1", "ports": ports}]})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)


class PacketStormTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_features as rf
        rf._STORM_PREV.clear()
        (self.d / "packet_storm_events.json").unlink(missing_ok=True)
        (self.d / "rmm_audit.jsonl").unlink(missing_ok=True)

    def count(self, n: int, **f: object) -> dict:
        time.sleep(0.03)
        st, res = self.call("POST", V + "packet-storm/evaluate", {"device_id": "syn-sw", "interface": "eth1", "bcast_pkts": n, **f})
        self.assertEqual(st, 200, res)
        return res

    def events(self) -> list[dict]:
        return self.call("GET", V + "packet-storm/events")[1]["events"]

    def test_one_storm_is_one_event(self) -> None:
        self.assertFalse(self.count(0)["storm_detected"])
        ids = {self.count(n)["isolation_approval_id"] for n in (10**6, 2 * 10**6, 3 * 10**6)}
        self.assertEqual((len(ids), len(self.events())), (1, 1))
        self.assertFalse(self.count(3 * 10**6 + 1, threshold_pps=10**9)["storm_detected"])

    def test_approving_is_recorded_as_an_approval(self) -> None:
        self.count(0)
        sid = self.count(10**6)["isolation_approval_id"]
        st, res = self.call("POST", V + "packet-storm/approve", {"storm_id": sid})
        self.assertEqual((st, res["event"]["approved_by"]), (200, "Admin PIN"))
        self.assertNotIn("port_isolated", (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8"), "Z9 does not shut the port")
        self.assertEqual(self.call("POST", V + "packet-storm/approve", {"storm_id": "storm_x"})[0], 400)

    def test_counters_without_a_port_or_a_number_are_refused(self) -> None:
        good = {"device_id": "syn-sw", "interface": "eth1", "bcast_pkts": 1}
        for bad in ({"device_id": ""}, {"interface": ""}, {"bcast_pkts": "many"}, {"bcast_pkts": -1}, {"threshold_pps": 0}, {"threshold_pps": "x"}):
            st, res = self.call("POST", V + "packet-storm/evaluate", {**good, **bad})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), (bad, res))


if __name__ == "__main__":
    unittest.main()
