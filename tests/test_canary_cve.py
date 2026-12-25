"""Canary port trap, CVE list and firewall notes, on made-up devices and the loopback address."""
import _paths  # noqa: F401

import json
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import lannoc_canary_ports
import lannoc_cve_radar
import lannoc_firewall_matrix


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_canary_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.topo = self.d / "topology.json"

    def map(self, *nodes):
        self.topo.write_text(json.dumps({"nodes": list(nodes), "links": []}), encoding="utf-8")


class CanaryTests(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        for p in (mock.patch.object(lannoc_canary_ports, "_BIND_HOST", "127.0.0.1"), mock.patch.object(lannoc_canary_ports, "_notify", None), mock.patch.object(lannoc_canary_ports, "_last_ticket", {})):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lannoc_canary_ports.stop_canary_listeners)
        self.map({"id": "pc", "label": "Syn-Intruder", "ips": ["127.0.0.1"]})
        self.port = free_port()

    def wait_hits(self, n):
        end = time.monotonic() + 5
        while time.monotonic() < end:
            hits = lannoc_canary_ports.get_canary_status(self.d)["hits"]
            if len(hits) >= n:
                return hits
            time.sleep(0.02)
        self.fail("no hit recorded")

    def test_a_restart_opens_the_trap_again_and_a_touch_names_the_device_and_alerts_once(self):
        self.assertTrue(lannoc_canary_ports.configure_canary(self.d, self.topo, {"enabled": True, "ports": str(self.port)})["running"])
        lannoc_canary_ports.stop_canary_listeners()
        self.assertFalse(lannoc_canary_ports.get_canary_status(self.d)["running"])
        st = lannoc_canary_ports.autostart_canary(self.d, self.topo, lambda *a: self.sent.append(a))
        self.assertEqual(st["boundPorts"], [self.port])
        for _ in range(2):
            socket.create_connection(("127.0.0.1", self.port), timeout=3).close()
        hits = self.wait_hits(2)
        self.assertEqual(hits[0]["nodeLabel"], "Syn-Intruder")
        self.assertEqual([a[:3] for a in self.sent], [("canary_hit", "pc", "Syn-Intruder")])
        from lannoc_psa_store import _load
        tickets = list(_load(self.d)["dedup_tickets"].values())
        self.assertEqual([(t["title_key"], t["title_params"]["port"], t["occurrences"]) for t in tickets], [("v46TkCanary", self.port, 1)])

    def test_a_trap_that_was_off_stays_off(self):
        self.assertFalse(lannoc_canary_ports.autostart_canary(self.d, self.topo)["running"])

    def test_ports_in_use_are_named(self):
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen(1)
            taken = busy.getsockname()[1]
            st = lannoc_canary_ports.configure_canary(self.d, self.topo, {"enabled": True, "ports": f"{taken}, {self.port}"})
        self.assertEqual((st["boundPorts"], st["failedPorts"]), ([self.port], [taken]))

    def test_bad_ports_are_refused_not_replaced(self):
        for bad in ("", "80", "2323,abc", "70000", ",".join(str(p) for p in range(3000, 3009))):
            res = lannoc_canary_ports.configure_canary(self.d, self.topo, {"enabled": True, "ports": bad})
            self.assertEqual(res.get("error_key"), "v46CanaryBadPorts", bad)


class CveListTests(Base):
    def cves(self, **node):
        self.map({"id": "n", **node})
        return {f["cve"] for f in lannoc_cve_radar.scan_cve_radar(self.topo)["findings"]}

    def test_right_kind_of_device(self):
        self.assertEqual(self.cves(label="Core", vendor="MikroTik", category="router"), {"CVE-2023-30799"})
        self.assertEqual(self.cves(label="GW", vendor="Zyxel", category="firewall"), {"CVE-2023-28771"})
        self.assertEqual(self.cves(label="Hall", vendor="Zyxel", category="ap"), {"CVE-2024-7261"})
        self.assertEqual(self.cves(label="nas TrueNAS CORE", category="nas"), {"CVE-2024-11944"})
        self.assertEqual(self.cves(label="srv iLO", category="server"), {"CVE-2017-12542"})
        self.assertEqual(self.cves(label="Linux box", category="server", services=[{"port": 22}]), {"CVE-2024-6387"})

    def test_what_only_sounds_alike_does_not_match(self):
        self.assertEqual(self.cves(label="HP printer room", vendor="HP", category="printer"), set())
        self.assertEqual(self.cves(label="Rack", vendor="Zyxel", category="switch"), set())
        self.assertEqual(self.cves(label="Laptop", vendor="ASUSTek ASUS", category="pc"), set())
        self.assertEqual(self.cves(label="Silo controller", category="iot"), set())
        self.assertEqual(self.cves(label="TrueNAS SCALE", category="nas"), set())

    def test_a_known_fixed_version_is_left_out(self):
        self.assertEqual(self.cves(label="Core", vendor="MikroTik", category="router", firmware="RouterOS 7.16.2"), set())
        self.assertEqual(self.cves(label="Core", vendor="MikroTik", category="router", firmware="6.48.1"), {"CVE-2023-30799"})

    def test_finding_has_address_and_registry_link(self):
        self.map({"id": "n", "label": "Core", "vendor": "MikroTik", "category": "router", "ips": ["10.9.0.1"]})
        f = lannoc_cve_radar.scan_cve_radar(self.topo)["findings"][0]
        self.assertEqual((f["ip"], f["url"]), ("10.9.0.1", "https://www.cve.org/CVERecord?id=CVE-2023-30799"))


class FirewallNotesTests(Base):
    def test_an_empty_map_has_no_invented_vlans(self):
        self.map()
        fw = lannoc_firewall_matrix.get_fw_matrix(self.d, self.topo)
        self.assertEqual((fw["vlans"], fw["rules"]), ([], []))
        self.assertFalse(hasattr(lannoc_firewall_matrix, "seed_fw_matrix"))


if __name__ == "__main__":
    unittest.main()
