"""Response time, jitter and loss: one measurement behind the two matrix cards, the mesh test, the flow step and the scan.
Pings and connections are stand-ins, except one listener on this computer: nothing leaves it."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_ping_matrix as pinger
from live_server import LiveServerCase


class PingCase(unittest.TestCase):
    def setUp(self) -> None:
        pinger._SAMPLES.clear()
        self.addCleanup(pinger._SAMPLES.clear)
        self.icmp: dict[str, list] = {}  # address -> the answers to come; the last one stays
        self.tcp: dict[tuple[str, int], float] = {}
        self.asked: list = []

        def icmp(ip, timeout=1.5):
            self.asked.append(ip)
            left = self.icmp.get(ip, [None])
            return left.pop(0) if len(left) > 1 else left[0]

        def tcp(ip, port, timeout=1.5):
            self.asked.append((ip, port))
            return self.tcp.get((ip, port))
        for name, fake in (("icmp_ms", icmp), ("tcp_ms", tcp)):
            p = mock.patch.object(pinger, name, fake)
            p.start()
            self.addCleanup(p.stop)


class ProgramTests(unittest.TestCase):
    def ping(self, out: str, os_name: str = "nt", platform: str = "win32", code: int = 0):
        with mock.patch.object(pinger.subprocess, "run", return_value=subprocess.CompletedProcess([], code, out, "")) as run, \
                mock.patch.object(pinger, "os", mock.Mock(name=os_name)) as fake_os, mock.patch.object(pinger.sys, "platform", platform):
            fake_os.name = os_name
            res = pinger.icmp_ms("192.0.2.1", 1.5)
        self.cmd = run.call_args.args[0]
        return res

    def test_windows_in_other_languages(self) -> None:
        self.assertEqual(self.ping("Vastaus: 192.0.2.1: tavuja=32 aika=7 ms TTL=64"), 7.0)
        self.assertEqual(self.ping("Reply from 192.0.2.1: bytes=32 time<1ms TTL=64"), 1.0)

    def test_a_router_that_says_unreachable_is_no_answer(self) -> None:
        self.assertIsNone(self.ping("Reply from 192.0.2.254: Destination host unreachable."))

    def test_linux_and_macos(self) -> None:
        self.assertEqual(self.ping("64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=0.452 ms", "posix", "linux"), 0.5)
        self.assertEqual(self.cmd[3:5], ["-W", "1"], "seconds")
        self.assertEqual(self.ping("64 bytes from 192.0.2.1: icmp_seq=1 ttl=64 time=3,4 ms", "posix", "linux"), 3.4)
        self.assertEqual(self.ping("64 bytes from 192.0.2.1: icmp_seq=0 ttl=64 time=2.1 ms", "posix", "darwin"), 2.1)
        self.assertEqual(self.cmd[3:5], ["-W", "1500"], "milliseconds")
        self.assertIsNone(self.ping("", "posix", "linux", 1))

    def test_a_connection_is_timed_and_a_refused_one_counts(self) -> None:
        with socket.create_server(("127.0.0.1", 0)) as srv:
            self.assertIsNotNone(pinger.tcp_ms("127.0.0.1", srv.getsockname()[1]))
        with mock.patch.object(pinger.socket, "create_connection", side_effect=ConnectionRefusedError()):
            self.assertIsNotNone(pinger.tcp_ms("192.0.2.1", 443))
        with mock.patch.object(pinger.socket, "create_connection", side_effect=TimeoutError()):
            self.assertIsNone(pinger.tcp_ms("192.0.2.1", 443))

    def test_the_scan_uses_the_same_ping(self) -> None:
        import serve_map
        with mock.patch.object(serve_map, "icmp_ms", return_value=3.6):
            self.assertEqual(serve_map.ping_one("192.0.2.1"), ("192.0.2.1", 4))


class MeasureTests(PingCase):
    def test_a_lost_ping_is_a_loss(self) -> None:
        """The device answers pings, so its open web port must not hide the lost one."""
        self.icmp["192.0.2.1"], self.tcp[("192.0.2.1", 443)] = [2.0, None, 4.0], 9.0
        run = pinger.measure([("192.0.2.1", 0, 3)])[("192.0.2.1", 0)]
        self.assertEqual(run, [2.0, None, 4.0])
        self.assertEqual(pinger.stats(run), {"avgMs": 3.0, "minMs": 2.0, "maxMs": 4.0, "jitterMs": 2.0, "lossPct": 33.3})

    def test_what_answers_no_ping_is_timed_over_tcp(self) -> None:
        self.tcp[("192.0.2.2", 443)] = 11.0
        self.assertEqual(pinger.measure([("192.0.2.2", 0, 3)])[("192.0.2.2", 0)], [11.0] * 3)
        self.assertEqual(self.asked.count("192.0.2.2"), 1, "it isn't pinged again when a connection worked")

    def test_a_device_that_stops_answering_pings_is_tried_over_tcp_again(self) -> None:
        self.icmp["192.0.2.1"], self.tcp[("192.0.2.1", 22)] = [2.0, None], 5.0
        self.assertEqual(pinger.measure([("192.0.2.1", 0, 5)])[("192.0.2.1", 0)], [2.0, None, None, None, 5.0])

    def test_nothing_answers(self) -> None:
        self.assertEqual(pinger.stats(pinger.measure([("192.0.2.9", 0, 2)])[("192.0.2.9", 0)]),
                         {"avgMs": None, "minMs": None, "maxMs": None, "jitterMs": None, "lossPct": 100.0})
        self.assertIsNone(pinger.stats([])["lossPct"], "not measured is not a loss")

    def test_a_name_that_is_an_option_is_never_run(self) -> None:
        self.assertEqual(pinger.measure([("-f", 0, 1)]), {("-f", 0): [None]})
        self.assertIsNone(pinger.probe("-oops"))
        self.assertEqual(self.asked, [])

    def test_old_samples_go(self) -> None:
        self.icmp["192.0.2.1"] = [2.0]
        pinger.measure([("192.0.2.1", 0, 15)])
        self.assertEqual(len(pinger._kept("192.0.2.1", 0)), pinger.KEEP_SAMPLES)
        with mock.patch.object(pinger.time, "time", return_value=time.time() + 2 * pinger.KEEP_SEC):
            self.assertEqual(pinger._kept("192.0.2.1", 0), [])
            pinger.measure([("192.0.2.3", 0, 1)])
        self.assertEqual(list(pinger._SAMPLES), ["192.0.2.3 0"])


class CardTests(PingCase):
    def setUp(self) -> None:
        super().setUp()
        tmp = tempfile.TemporaryDirectory(prefix="z9_ping_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.file = self.d / "v46_ping_matrix.json"

    def test_the_cards_show_the_same_figures(self) -> None:
        self.icmp["192.0.2.1"] = [2.0, 4.0, None, 6.0]
        self.file.write_text("[]", encoding="utf-8")
        pinger.save_target(self.d, {"name": "Core", "host": "192.0.2.1"})
        self.assertEqual(pinger.run_targets(self.d)["targets"][0]["avgMs"], 3.0)
        with mock.patch.object(pinger, "FRESH_SEC", 0):
            live = pinger.live_matrix({}, {"nodes": [{"id": "a", "label": "Core", "category": "switch", "ips": ["192.0.2.1"]}]})["targets"][0]
        own = pinger.list_targets(self.d)["targets"][0]
        for k in ("ms", "avgMs", "minMs", "maxMs", "jitterMs", "lossPct"):
            self.assertEqual(live[k], own[k], k)
        self.assertEqual((live["label"], live["avgMs"], live["lossPct"], live["history"]), ("Core", 4.0, 25.0, [2.0, 4.0, None, 6.0]))

    def test_open_pages_do_not_each_ask_again(self) -> None:
        topo = {"nodes": [{"id": "a", "category": "router", "ip": "192.0.2.1"}]}
        self.icmp["192.0.2.1"] = [1.0]
        first = pinger.live_matrix({}, topo)
        n = len(self.asked)
        self.assertEqual(pinger.live_matrix({}, topo)["targets"], first["targets"])
        self.assertEqual(len(self.asked), n)

    def test_a_chosen_port_is_the_one_that_is_asked(self) -> None:
        self.icmp["192.0.2.1"], self.tcp[("192.0.2.1", 25565)] = [1.0], 30.0
        self.file.write_text("[]", encoding="utf-8")
        pinger.save_target(self.d, {"name": "Game", "host": "192.0.2.1", "port": 25565})
        self.assertEqual(pinger.run_targets(self.d)["targets"][0]["avgMs"], 30.0)
        self.assertEqual(set(self.asked), {("192.0.2.1", 25565)})

    def test_a_target_added_during_a_run_stays(self) -> None:
        self.file.write_text("[]", encoding="utf-8")
        pinger.save_target(self.d, {"name": "One", "host": "192.0.2.1"})
        real = pinger.measure

        def slow(targets):
            pinger.save_target(self.d, {"name": "Two", "host": "192.0.2.2"})
            return real(targets)
        with mock.patch.object(pinger, "measure", slow):
            pinger.run_targets(self.d)
        self.assertEqual([t["name"] for t in json.loads(self.file.read_text(encoding="utf-8"))], ["One", "Two"])

    def test_saved_targets(self) -> None:
        self.assertEqual(len(pinger.list_targets(self.d)["targets"]), 5)
        self.assertFalse(self.file.exists(), "looking saves nothing")
        self.assertEqual(len(pinger.delete_target(self.d, "pm-cf")["targets"]), 4)
        for bad in ({}, {"name": "x"}, {"host": "-f"}, {"host": "a b"}, {"host": "192.0.2.1", "port": "web"}, {"host": "192.0.2.1", "port": 70000}):
            with self.assertRaises(ValueError, msg=str(bad)):
                pinger.save_target(self.d, bad)
        for t in pinger.list_targets(self.d)["targets"]:
            pinger.delete_target(self.d, t["id"])
        self.assertEqual(pinger.list_targets(self.d)["targets"], [], "an emptied list stays empty")

    def test_figures_from_before_a_restart_stay(self) -> None:
        self.file.write_text(json.dumps([{"id": "a", "name": "A", "host": "192.0.2.1", "port": 443, "region": "Custom", "avgMs": 7.5, "lossPct": 0}, "junk"]), encoding="utf-8")
        self.assertEqual([t["avgMs"] for t in pinger.list_targets(self.d)["targets"]], [7.5])


class RouteTests(LiveServerCase):
    def test_all_three_over_a_real_server(self) -> None:
        pinger._SAMPLES.clear()
        self.addCleanup(pinger._SAMPLES.clear)
        self.save_map({"meta": {"version": 1}, "nodes": [{"id": "sw", "label": "Synthetic switch", "category": "switch", "ips": ["192.0.2.1"], "online": True, "x": 0, "y": 0}], "links": []})
        p = mock.patch.object(pinger, "icmp_ms", lambda ip, timeout=1.5: 3.0)
        p.start()
        self.addCleanup(p.stop)
        st, res = self.call("GET", "/api/v38/ping-matrix")
        self.assertEqual((st, {r["ip"]: r["ms"] for r in res["targets"]}), (200, {"192.0.2.1": 3.0, "1.1.1.1": 3.0, "8.8.8.8": 3.0}))
        st, res = self.call("POST", "/api/v46/ping-matrix", {"name": "Own", "host": "192.0.2.1"})
        own = next(t for t in res["targets"] if t["name"] == "Own")
        self.assertEqual((st, own["avgMs"], own["region"]), (200, 3.0, ""), "already measured by the other card")
        self.assertEqual(self.call("POST", "/api/v46/ping-matrix", {"name": "Own"})[1]["error_key"], "hwErrHost")
        st, res = self.call("POST", "/api/v46/ping-matrix/run", {})
        self.assertEqual((st, next(t for t in res["targets"] if t["id"] == own["id"])["lossPct"]), (200, 0.0))
        self.assertNotIn(own["id"], str(self.call("POST", "/api/v46/ping-matrix/delete", {"id": own["id"]})))
        st, res = self.call("POST", "/api/v24/perf/mesh-ping", {"samples": 2})
        self.assertEqual((st, [(r["label"], r["avgMs"], r["online"]) for r in res["results"]], res["total"]), (200, [("Synthetic switch", 3.0, True)], 1))


if __name__ == "__main__":
    unittest.main()