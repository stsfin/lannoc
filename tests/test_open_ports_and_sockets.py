"""Open ports and the sockets of a switch are two things, printers get no web requests, and a service that fails once is asked again."""
import _paths  # noqa: F401

import json
import socket
import threading
import unittest
from unittest import mock

import aruba_client as aruba
import lannoc_diagnostics as diag
import lannoc_metrics_probes as metrics
import lannoc_services as services
import nokia_client as nokia
import routeros_client as ros
import swos_client as swos
from lannoc_common import node_ports, sockets_apart
from lannoc_port_vlan_audit import run_vlan_and_unused_port_audit
from live_server import LiveServerCase

NOW = "2026-12-25T12:00:00+00:00"
SOCKETS = [{"port": i, "name": f"P{i}", "up": i != 22, "speed": "1G", "sfp": i > 22} for i in range(1, 25)]
HOST = "127.0.0.91"  # an address of this computer that nothing else uses


class Printer:
    """Listens where told and keeps what it is sent: a printer would print it."""

    def __init__(self, test: unittest.TestCase, port: int = 9100, host: str = HOST) -> None:
        self.paper = b""
        self.sock = socket.create_server((host, port))
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        test.addCleanup(self.stop)

    def stop(self) -> None:
        """Linux keeps the port of a closed socket as long as a thread waits in accept(), so that is woken up first."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # Windows: a listening socket has nothing to shut down, and closing it is enough
        self.sock.close()
        self.thread.join(2)

    def run(self) -> None:
        while True:
            try:
                con, _ = self.sock.accept()
            except OSError:
                return
            con.settimeout(0.6)
            try:
                while chunk := con.recv(4096):
                    self.paper += chunk
            except OSError:
                pass
            con.close()


class SocketTests(unittest.TestCase):
    def test_every_switch_reader_keeps_open_ports_and_sockets_apart(self) -> None:
        snap = {"ports": SOCKETS, "portCount": 24}
        for name, apply in (("swos", swos.apply_swos_snapshot), ("aruba", aruba.apply_aruba_snapshot), ("routeros", ros.apply_routeros_snapshot)):
            t = {"nodes": [{"id": "s", "ips": ["192.0.2.20"], "ports": [80, 443]}], "links": []}
            apply(t, snap, NOW, host="192.0.2.20")
            n = t["nodes"][0]
            self.assertEqual((n["ports"], len(n["switchPorts"]), node_ports(n)), ([80, 443], 24, [80, 443]), name)

    def test_a_map_from_before_is_put_right(self) -> None:
        t = {"nodes": [{"id": "old", "ports": SOCKETS}, {"id": "both", "ports": [80, SOCKETS[0]]}, {"id": "pc", "ports": [22]},
                       {"id": "page", "ports": SOCKETS[:3], "switchPorts": SOCKETS}, "x", {"id": "none"}]}
        sockets_apart(t)
        n = {x["id"]: x for x in t["nodes"] if isinstance(x, dict)}
        self.assertEqual((n["old"], n["both"]), ({"id": "old", "switchPorts": SOCKETS}, {"id": "both", "ports": [80], "switchPorts": SOCKETS[:1]}))
        self.assertEqual((n["pc"], n["page"], n["none"]), ({"id": "pc", "ports": [22]}, {"id": "page", "switchPorts": SOCKETS}, {"id": "none"}))

    def test_unused_sockets_are_still_found(self) -> None:
        old = [{**SOCKETS[21], "lastUpTs": 1}]
        res = run_vlan_and_unused_port_audit({"nodes": [{"id": "s", "category": "switch", "ports": [22, 80], "switchPorts": old}]})
        self.assertEqual([p["port"] for p in res["unused_ports"]], ["P22"])


class PrinterTests(unittest.TestCase):
    def test_a_service_check_sends_a_printer_nothing(self) -> None:
        p = Printer(self)
        node = {"id": "p", "label": "Syn", "online": True, "ips": [HOST], "ports": [9100]}
        for deep in (False, True):
            with mock.patch.object(services, "DEEP_SCAN_BY_PORT", {9100: services.DEEP_SCAN_BY_PORT[9100]}):
                res = services.probe_topology_services({"nodes": [node]}, deep=deep)
            self.assertEqual((res["up"], p.paper), (1, b""), f"deep={deep}")

    def test_the_speed_test_sends_a_printer_nothing(self) -> None:
        p = Printer(self)
        diag.run_diagnostics(HOST, "speedtest")
        self.assertEqual(p.paper, b"")

    def test_node_metrics_asks_computers_only(self) -> None:
        def asked(**more) -> bool:
            node = {"id": "n", "ips": [HOST], "online": True, "ports": [9100], **more}
            return any(j["doExporter"] for j in metrics.plan_metrics_targets({"nodes": [node]}, {}))
        for more in ({}, {"label": "HP LaserJet", "ports": [22, 9100]}, {"vendor": "Brother", "category": "server"}, {"ports": [515, 631, 9100, 22]},
                     {"category": "printer", "ports": [22, 9100]}, {"category": "iot"}):
            self.assertFalse(asked(**more), more)
        for more in ({"ports": [22, 9100]}, {"category": "server"}, {"category": "nas", "ports": [631, 9100]}, {"metrics": {"cpuLoad1": 0.2}},
                     {"label": "Octoprint 3D printer", "ports": [22, 9100]}):
            self.assertTrue(asked(**more), more)

    def test_the_reason_is_told_when_one_device_is_asked(self) -> None:
        silent: list = []
        jobs = metrics.plan_metrics_targets({"nodes": [{"id": "n", "label": "Syn", "ips": [HOST], "online": True, "ports": [9100]}]}, {}, "n")
        self.assertEqual(metrics.probe_metrics_targets(jobs, {}, silent), {})
        self.assertEqual([(x["name"], x["error_key"]) for x in silent], [("Syn", "metricsErrPrinter")])


class RetryTests(unittest.TestCase):
    def check(self, answers: list[bool], was: bool = True) -> dict:
        node = {"id": "n", "label": "Syn", "online": True, "ips": ["192.0.2.1"], "ports": [22], "services": [{"port": 22, "ok": was}]}

        def one(node_id, ip, port, name, proto, timeout, at):
            return node_id, {"name": name, "port": port, "proto": proto, "ok": answers.pop(0), "statusCode": None, "latencyMs": 1, "certDaysLeft": None, "checkedAt": at}
        with mock.patch.object(services, "_probe_single_service", one), mock.patch.object(services, "RETRY_AFTER", 0):
            return services.probe_topology_services({"nodes": [node]})

    def test_one_failed_try_is_not_down(self) -> None:
        res = self.check([False, True])
        self.assertEqual((res["up"], res["down"], res["downTransitions"], res["upTransitions"]), (1, 0, [], []))

    def test_two_are(self) -> None:
        self.assertEqual([t["port"] for t in self.check([False, False])["downTransitions"]], [22])

    def test_one_known_to_be_down_is_not_asked_twice_and_its_return_is_told(self) -> None:
        self.assertEqual(self.check([False], was=False)["down"], 1)
        self.assertEqual([t["port"] for t in self.check([True], was=False)["upTransitions"]], [22])

    def test_a_device_with_one_plain_address_is_checked(self) -> None:
        Printer(self)
        self.assertEqual(services.probe_topology_services({"nodes": [{"id": "n", "online": True, "ip": HOST, "ports": [9100]}]})["up"], 1)

    def test_the_scan_and_the_button_tell_the_same(self) -> None:
        hist, said = mock.Mock(), []
        res = {"downTransitions": [{"nodeId": "a", "label": "A", "name": "SSH", "port": 22}], "upTransitions": [{"nodeId": "b", "label": "B", "name": "RDP", "port": 3389}],
               "expiringTls": [{"nodeId": "c", "label": "C", "name": "HTTPS", "port": 443, "tlsDaysLeft": 3}]}
        services.tell_changes(res, hist, lambda *a: said.append(a[:2]), NOW)
        self.assertEqual(said, [("service_down", "a"), ("service_up", "b"), ("tls_expiring", "c")])
        self.assertEqual([c.args[0] for c in hist.add_event.call_args_list], ["service_down", "service_up"])


class DeepScanRouteTests(LiveServerCase):
    def test_a_deep_scan_with_a_switch_on_the_map_is_saved(self) -> None:
        Printer(self)
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "sw", "label": "Switch", "category": "switch", "online": True, "ips": [HOST], "ports": SOCKETS, "x": 1, "y": 1}]})
        with mock.patch.object(services, "DEEP_SCAN_BY_PORT", {9100: services.DEEP_SCAN_BY_PORT[9100]}):
            st, res = self.call("POST", "/api/service-check", {"deep": True})
        self.assertEqual(st, 200, res)
        n = json.loads((self.d / "topology.json").read_text("utf-8"))["nodes"][0]
        self.assertEqual((n["ports"], len(n["switchPorts"]), n["services"][0]["ok"]), ([9100], 24, True))
        st, res = self.call("POST", "/api/diagnostics", {"ip": HOST, "mode": "ports", "savePorts": True, "nodeId": "sw"})
        n = res["topology"]["nodes"][0]
        self.assertEqual((9100 in n["ports"], len(n["switchPorts"])), (True, 24))


class NokiaTests(unittest.TestCase):
    def test_nokia_uses_the_same_field(self) -> None:
        import inspect
        self.assertNotIn('target["ports"]', inspect.getsource(nokia))


if __name__ == "__main__":
    unittest.main()