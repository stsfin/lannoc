"""Syslog, SNMP traps, NetFlow and decoy ports hear IPv6 while "Enable IPv6 Support" is on, and only then."""
import importlib.util
import json
import shutil
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import z9_canary_ports
import z9_honeypot_sensors
import z9_listen
import z9_netflow
import z9_snmp_trap_receiver as traps
import z9_syslog_traps as syslog
from test_ipv6_listener import _ipv6_here

NODE = {"id": "r", "label": "Syn-Router", "ips": [], "ipv6": ["::1"]}


def free_port(kind=socket.SOCK_DGRAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("0.0.0.0", 0))
        return s.getsockname()[1]


def send(ip, port, data):
    with socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, (ip, port))


def until(get, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = get()
        if got:
            return got
        time.sleep(0.02)
    return get()


@unittest.skipUnless(_ipv6_here(), "this computer has no IPv6")
class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="z9_v6rx_"))
        self.topo = self.d / "topology.json"
        self.topo.write_text(json.dumps({"nodes": [NODE], "links": []}), encoding="utf-8")
        self.addCleanup(shutil.rmtree, self.d, True)
        for p in (mock.patch.object(z9_listen, "_ipv6", False), mock.patch.object(z9_listen, "_again", {}), mock.patch.object(z9_listen, "_heard", {})):
            p.start()
            self.addCleanup(p.stop)

    def switch(self, on):
        th = z9_listen.follow(on)
        if th:
            th.join(10)

    def test_syslog(self):
        port = free_port()
        syslog.start_syslog_trap_listeners(self.d, lambda: {"nodes": [NODE]}, port, free_port())
        self.addCleanup(syslog.stop_syslog_trap_listeners)
        rows = lambda: [(e["sourceIp"], e.get("nodeName")) for e in syslog.get_syslog_trap_state(self.d)["events"]]  # noqa: E731
        self.switch(True)
        send("::1", port, b"<13>one")
        self.assertEqual(until(rows), [("::1", "Syn-Router")])
        send("127.0.0.1", port, b"<13>two")
        until(lambda: len(rows()) > 1)
        self.assertEqual(rows()[0], ("127.0.0.1", None), "IPv4 keeps its usual form")
        self.switch(False)
        send("127.0.0.1", port, b"<13>three")
        until(lambda: len(rows()) > 2)
        try:
            send("::1", port, b"<13>four")
        except OSError:
            pass
        time.sleep(0.3)
        self.assertEqual([r[0] for r in rows()], ["127.0.0.1", "127.0.0.1", "::1"])

    def test_snmp_traps(self):
        port = free_port()
        self.switch(True)
        self.assertTrue(traps.start_snmp_trap_listener(self.d, port, topo_loader=lambda: {"nodes": [NODE]})["ok"])
        self.addCleanup(traps.stop_snmp_trap_listener)
        send("::1", port, b"not a trap")
        got = until(lambda: traps.get_snmp_traps_status(self.d)["traps"])
        self.assertEqual(got[0]["source_ip"], "::1")
        old = traps._TRAP_THREAD
        self.switch(False)
        self.assertFalse(old.is_alive())
        self.assertTrue(traps.listener_running(), "it goes on over IPv4")
        self.assertEqual(traps._TRAP_SOCK.family, socket.AF_INET)

    def test_a_flow_filter_takes_any_way_to_write_the_address(self):
        ev = {"oid": "1", "source_ip": "2001:db8::1", "severity": "warn", "summary": ""}
        self.assertTrue(traps._trap_matches({"source": "192.0.2.1, 2001:DB8:0::1"}, ev))
        self.assertFalse(traps._trap_matches({"source": "2001:db8::2"}, ev))

    def test_netflow(self):
        nf, sf = free_port(), free_port()
        self.addCleanup(z9_netflow.reset_for_tests)
        self.assertTrue(z9_netflow.start(nf, sf, self.d)["ok"])
        old = [thread for _, thread in z9_netflow._sockets]
        self.switch(True)
        self.assertEqual([th.is_alive() for th in old], [False, False], "on Linux they would take the IPv4 packets of the new ones")
        self.assertTrue(z9_netflow.status()["running"])
        with mock.patch.object(z9_netflow, "parse_datagram", return_value=True) as parse:
            send("::1", nf, b"x" * 8)
            until(lambda: parse.call_args_list)
            send("127.0.0.1", nf, b"x" * 8)
            until(lambda: len(parse.call_args_list) > 1)  # call_count goes up before the call is in this list
        self.assertEqual([c.kwargs["exporter"] for c in parse.call_args_list], ["::1", "127.0.0.1"])
        z9_netflow.stop()
        self.assertEqual(z9_listen._again, {}, "one that was stopped stays stopped")
        self.assertEqual(z9_netflow._labels({"nodes": [NODE]}), {"::1": "Syn-Router"})

    def test_decoy_ports_of_the_server(self):
        port = free_port(socket.SOCK_STREAM)
        self.addCleanup(z9_canary_ports.stop_canary_listeners)
        with mock.patch.object(z9_canary_ports, "_notify", None), mock.patch.object(z9_canary_ports, "_tell"):
            self.assertEqual(z9_canary_ports.start_canary_listeners(self.d, self.topo, [port]), [port])
            with self.assertRaises(OSError):
                socket.create_connection(("::1", port), timeout=3)
            self.switch(True)
            for ip in ("::1", "127.0.0.1"):
                socket.create_connection((ip, port), timeout=3).close()
            hits = until(lambda: len(z9_canary_ports.get_canary_status(self.d)["hits"]) > 1) and z9_canary_ports.get_canary_status(self.d)["hits"]
        self.assertEqual(sorted((h["sourceIp"], h["nodeLabel"]) for h in hits), [("127.0.0.1", "127.0.0.1"), ("::1", "Syn-Router")])

    def test_decoy_ports_of_a_probe(self):
        spec = importlib.util.spec_from_file_location("z9_probe_v6", str(Path(__file__).resolve().parent.parent / "modules" / "rmm" / "z9-probe.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        port, sent = free_port(socket.SOCK_STREAM), []
        mgr = mod._DecoyPortManager()
        self.addCleanup(mgr.stop)
        with mock.patch.object(mod, "_post_json", lambda _url, body, **_k: sent.append(body["hit"]["src_ip"]) if "hit" in body else None):
            self.assertEqual(mgr.sync("http://192.0.2.1", "t", [{"port": port, "service": "SSH", "ipv6": True}]), ([port], []))
            for ip in ("::1", "127.0.0.1"):
                socket.create_connection((ip, port), timeout=3).close()
            until(lambda: len(sent) > 1)
            self.assertEqual(sorted(sent), ["127.0.0.1", "::1"])
            until(lambda: mgr.sync("http://192.0.2.1", "t", [{"port": port, "service": "SSH"}])[0])
            with self.assertRaises(OSError):
                socket.create_connection(("::1", port), timeout=3)

    def test_probes_are_told_about_the_switch(self):
        cfg = {"enabled": True, "sensor_ids": ["p1"], "decoys": [{"port": 2222, "service": "SSH", "enabled": True}]}
        with mock.patch.object(z9_honeypot_sensors, "get_honeypot_config", return_value={"config": cfg}):
            self.assertEqual(z9_honeypot_sensors.get_sensor_decoys(self.d, "p1"), [{"port": 2222, "service": "SSH"}])
            self.switch(True)
            self.assertEqual(z9_honeypot_sensors.get_sensor_decoys(self.d, "p1"), [{"port": 2222, "service": "SSH", "ipv6": True}])


class SenderTests(unittest.TestCase):
    def test_who_sent_it(self):
        said = [("::ffff:192.0.2.1", 1, 0, 0), ("fe80::1%eth0", 1, 0, 2), ("192.0.2.1", 1), ("2001:db8::1", 1, 0, 0), None]
        self.assertEqual([z9_listen.sender(a) for a in said], ["192.0.2.1", "fe80::1", "192.0.2.1", "2001:db8::1", ""])

    def test_a_computer_with_many_addresses_does_not_flood_the_alerts(self):
        with mock.patch.object(z9_listen, "_heard", {}):
            told = [z9_listen.worth_an_alert(f"2001:db8::{i:x}") for i in range(1, 40)]
            self.assertEqual(sum(told), z9_listen.MAX_SENDERS)
            self.assertTrue(z9_listen.worth_an_alert("2001:db8::1"))
            self.assertTrue(z9_listen.worth_an_alert("192.0.2.1"))

    def test_a_system_without_ipv6_goes_on_with_ipv4(self):
        real = socket.socket

        def no_v6(family=socket.AF_INET, *a, **k):
            if family == socket.AF_INET6:
                raise OSError("not supported")
            return real(family, *a, **k)

        with mock.patch.object(z9_listen, "_ipv6", True), mock.patch.object(z9_listen.socket, "socket", no_v6):
            s = z9_listen.open_port(socket.SOCK_DGRAM, 0, lambda _s: None)
        self.addCleanup(s.close)
        self.assertEqual(s.family, socket.AF_INET)


if __name__ == "__main__":
    unittest.main()
