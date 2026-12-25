"""SNMP traps, port baseline, map notes, address conflicts, cable trace, versions and the digest, with made-up data."""
import _paths  # noqa: F401
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import lannoc_annotations as notes
import lannoc_digest_preview
import lannoc_vpn_mesh
import lannoc_port_baseline as ports
import lannoc_dhcp_dns_check
import lannoc_firmware_age
import lannoc_path_trace
import lannoc_syslog_traps as traps
import lannoc_wan_speedtest as speed
import snmp_client as snmp
from lannoc_common import KeyedError


def tlv(tag, *parts):
    return snmp._tlv(tag, b"".join(parts))


def row(oid, value):
    return tlv(0x30, snmp._encode_oid(oid), value)


def trap(version, tag, *fields, community=b"s3cret-community"):
    return tlv(0x30, snmp._encode_int(version), tlv(4, community), tlv(tag, *fields))


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_chk_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class TrapTests(unittest.TestCase):
    V2 = (snmp._encode_int(1), snmp._encode_int(0), snmp._encode_int(0))

    def read(self, raw):
        e = traps._parse_snmp_trap_packet(raw, "192.0.2.1")
        self.assertNotIn("s3cret", str(e), "the community is a password")
        return e

    def test_version_2(self):
        rows = tlv(0x30, row("1.3.6.1.2.1.1.3.0", tlv(0x43, b"\x05")), row("1.3.6.1.6.3.1.1.4.1.0", snmp._encode_oid("1.3.6.1.6.3.1.1.5.3")),
                   row("1.3.6.1.2.1.2.2.1.2.7", tlv(4, b"ether7")))
        e = self.read(trap(1, 0xA7, *self.V2, rows))
        self.assertEqual((e["message"], e["severity"]), ("linkDown | 1.3.6.1.2.1.2.2.1.2.7 = ether7", "warn"))

    def test_version_1(self):
        def v1(generic, specific):
            return trap(0, 0xA4, snmp._encode_oid("1.3.6.1.4.1.99999"), tlv(0x40, bytes([192, 0, 2, 1])), snmp._encode_int(generic), snmp._encode_int(specific),
                        tlv(0x43, b"\x05"), tlv(0x30))
        e = self.read(v1(3, 0))
        self.assertEqual((e["message"], e["severity"]), ("linkUp", "notice"))
        self.assertEqual(self.read(v1(6, 42))["message"], "1.3.6.1.4.1.99999.0.42")

    def test_version_3_and_rubbish(self):
        self.assertIn("SNMPv3", self.read(tlv(0x30, snmp._encode_int(3), tlv(0x30)))["message"])
        good = trap(1, 0xA7, *self.V2, tlv(0x30, row("1.3.6.1.2.1.1.5.0", tlv(4, b"x"))))
        for raw in (b"", b"s3cret-community", good[:20], *(good[:i] for i in range(len(good)))):
            self.assertIn("trap", self.read(raw)["message"])


class PortTests(TempDir):
    def test_closed_gone_and_new(self):
        topo = {"nodes": [{"id": "a", "label": "A", "ips": ["192.0.2.1"], "ports": [22]}, {"id": "b", "label": "B", "ports": [80]}, {"id": "c", "label": "C", "ports": [53]}]}
        ports.save_port_baseline(self.d, topo)
        self.assertEqual(ports.compute_port_diff(self.d, topo)["changes"], [])
        after = {"nodes": [{"id": "a", "label": "A", "ips": ["192.0.2.1"], "ports": []}, topo["nodes"][2], {"id": "n", "label": "N", "ports": [443]}]}
        got = {c["label"]: (c["state"], c["addedPorts"], c["removedPorts"]) for c in ports.compute_port_diff(self.d, after)["changes"]}
        self.assertEqual(got, {"A": ("", [], [22]), "B": ("gone", [], [80]), "N": ("new", [443], [])})


class NoteTests(TempDir):
    def note(self, i, **more):
        return {"id": f"n{i}", "text": f"note {i}", "x": 0, "y": 0, **more}

    def test_zero_is_a_place(self):
        rows = notes.change_annotation(self.d, put=self.note(1))
        self.assertEqual((rows[0]["x"], rows[0]["y"]), (0, 0))

    def test_full_is_refused_and_nothing_is_lost(self):
        notes.save_annotations(self.d, [self.note(i) for i in range(100)])
        with self.assertRaises(KeyedError):
            notes.change_annotation(self.d, put=self.note(100))
        notes.change_annotation(self.d, put=self.note(5, text="changed"))
        notes.change_annotation(self.d, remove="n6")
        got = {a["id"]: a["text"] for a in notes.load_annotations(self.d)}
        self.assertEqual((len(got), got["n5"], "n6" in got), (99, "changed", False))

    def test_two_people_at_once(self):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda i: notes.change_annotation(self.d, put=self.note(i)), range(24)))
        self.assertEqual(len(notes.load_annotations(self.d)), 24)


class NetworkToolTests(TempDir):
    def test_conflicts_of_devices_with_the_same_name(self):
        topo = {"nodes": [{"id": "a", "label": "Syn", "ips": ["192.0.2.1"], "mac": "02-00-00-00-00-01"}, {"id": "b", "label": "Syn", "ips": ["192.0.2.1"], "mac": "0200.0000.0001"},
                          {"id": "c", "label": "Other", "ip": "192.0.2.3", "ips": ["192.0.2.3"]}]}
        with mock.patch.object(lannoc_dhcp_dns_check.socket, "gethostbyaddr", side_effect=OSError):
            r = lannoc_dhcp_dns_check.analyze_dhcp_and_dns(topo)
        self.assertEqual([(c["ip"], c["devices"]) for c in r["ipConflicts"]], [("192.0.2.1", ["Syn", "Syn"])])
        self.assertEqual([c["mac"] for c in r["macConflicts"]], ["02:00:00:00:00:01"])
        self.assertEqual(r["dnsTotal"], 3)

    def test_trace_shows_ports_and_a_broken_path(self):
        topo = {"nodes": [{"id": "gw", "category": "router"}, {"id": "sw", "category": "switch"}, {"id": "pc", "category": "pc"}, {"id": "lone", "category": "pc"}],
                "links": [{"from": "gw", "to": "sw", "srcPort": "LAN1", "dstPort": "8"}, {"from": "sw", "to": "pc", "srcPort": "3", "dstPort": "eth0"}]}
        r = lannoc_path_trace.trace_node_path(self.d, topo, "pc")
        self.assertTrue(r["reachesRouter"])
        self.assertTrue({"3", "eth0", "8", "LAN1"} & {str(h["port"]) for h in r["hops"]}, r["hops"])
        self.assertFalse(lannoc_path_trace.trace_node_path(self.d, topo, "lone")["reachesRouter"])

    def test_versions(self):
        def status(fw, **more):
            return lannoc_firmware_age.analyze_firmware_eol(self.d, {"nodes": [{"id": "x", "firmware": fw, **more}]})["items"][0]["status"]
        self.assertEqual(status("9.1.2"), "unlisted", "a version nobody checked is not called fine")
        for old in ("Windows Server 2012 R2", "CentOS Linux 7", "Ubuntu 18.04", "Debian GNU/Linux 10", "Windows 7 Pro"):
            self.assertEqual(status(old), "outdated", old)
        for fine in ("Windows Server 2025", "Ubuntu 24.04", "Debian GNU/Linux 12", "Windows 11 Pro", "build 20122008"):
            self.assertEqual(status(fine), "unlisted", fine)
        self.assertEqual(status("6.49.1", vendor="MikroTik"), "outdated")

    def test_digest_reads_the_speed_tests(self):
        rows = [{"ts": "a", "downMbps": 90.0, "pingMs": 5, "error": ""}, {"ts": "b", "downMbps": 0, "pingMs": 0, "error": "timeout"}]
        with mock.patch.object(speed, "list_v42_history", return_value=rows):
            r = lannoc_digest_preview.build_v35_digest_summary({}, self.d)
        self.assertEqual((r["latestSpeedtest"]["ts"], r["speedtestCount"]), ("a", 1))

    def test_vpn_token_stays_with_its_service(self):
        saved = {}
        lannoc_vpn_mesh.save_vpn_mesh_config(saved, {"provider": "headscale", "baseUrl": "https://a.example", "apiToken": "syn"})
        lannoc_vpn_mesh.save_vpn_mesh_config(saved, {"provider": "headscale", "baseUrl": "https://a.example", "enabled": True})
        self.assertEqual(saved["vpnMesh"]["apiToken"], "syn")
        lannoc_vpn_mesh.save_vpn_mesh_config(saved, {"provider": "headscale", "baseUrl": "https://b.example"})
        self.assertNotIn("apiToken", saved["vpnMesh"])


if __name__ == "__main__":
    unittest.main()
