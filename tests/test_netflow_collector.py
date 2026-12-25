"""One NetFlow collector behind the three NetFlow cards (Infra v25, Stats v52, RMM v59), synthetic data."""
import _paths  # noqa: F401
import json
import socket
import struct
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

import lannoc_net_sensors
import lannoc_netflow as nf

TOPO = {"nodes": [{"id": "nas", "label": "NAS", "ips": ["10.0.0.5"]}, {"id": "pc", "label": "Desktop", "ips": ["10.0.1.20"]}]}


def _free_udp_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _v5_packet(flows):
    """NetFlow v5 datagram: 24-byte header + 48-byte records (src, dst, packets, octets, dport, proto)."""
    out = struct.pack("!HHIIIIBBH", 5, len(flows), 0, 0, 0, 0, 0, 0, 0)
    for src, dst, pkts, octets, dport, proto in flows:
        rec = bytearray(48)
        rec[0:4], rec[4:8] = socket.inet_aton(src), socket.inet_aton(dst)
        rec[16:24] = struct.pack("!II", pkts, octets)
        rec[32:36] = struct.pack("!HH", 50000, dport)
        rec[38] = proto
        out += bytes(rec)
    return out


class NetflowCollectorTests(unittest.TestCase):
    def setUp(self):
        nf.reset_for_tests()
        self.addCleanup(nf.reset_for_tests)
        tmp = tempfile.TemporaryDirectory(prefix="z9_netflow_")
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def _wait(self, cond, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.05)
        return False

    def test_router_export_reaches_all_three_cards(self):
        port, sport = _free_udp_port(), _free_udp_port()
        self.assertTrue(nf.start(port, sport, data_dir=self.data)["ok"])
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tx.sendto(_v5_packet([("10.0.1.20", "10.0.0.5", 120, 9_000_000, 445, 6),
                              ("10.0.1.20", "1.1.1.1", 4, 600, 53, 17)]), ("127.0.0.1", port))
        tx.sendto(b"\x00\x05sflow-ish", ("127.0.0.1", sport))  # not v5: counted, not turned into a flow
        tx.close()
        self.assertTrue(self._wait(lambda: nf.status()["flowsIngested"] >= 2 and nf.status()["otherPackets"] >= 1))

        v25 = nf.per_ip_view(TOPO)  # Infra: per IP, last 5 minutes
        pc = next(r for r in v25["talkers"] if r["ip"] == "10.0.1.20")
        self.assertEqual((pc["label"], pc["txBytes"], pc["rxBytes"]), ("Desktop", 9_000_600, 0))
        self.assertEqual(v25["collector"]["port"], port)

        v52 = nf.matrix_view(TOPO)  # Stats: conversations
        conv = v52["conversations"][0]
        self.assertEqual((conv["srcName"], conv["dstName"], conv["dstPort"], conv["proto"], conv["crossVlan"]),
                         ("Desktop", "NAS", 445, "TCP", True))
        self.assertEqual(v52["sflowPort"], sport)
        self.assertNotIn("collector", [c["dst"] for c in v52["conversations"]])

        v59 = nf.flows_view(self.data)  # RMM: records
        self.assertEqual(v59["talkers"][0], {"src_ip": "10.0.1.20", "dst_ip": "10.0.0.5", "dst_port": 445, "proto": "TCP",
                                             "bytes": 9_000_000, "packets": 120, "last_seen": v59["talkers"][0]["last_seen"]})
        self.assertEqual(v59["total_flows"], 2)

    def test_api_ingest_shows_on_every_card_and_survives_restart(self):
        nf.ingest_records(self.data, [{"src_ip": "10.0.0.5", "dst_ip": "10.0.1.20", "dst_port": 22, "proto": "TCP",
                                       "bytes": 5000, "packets": 7}])
        nf.ingest_sample({"src": "10.0.1.20", "dst": "10.0.0.5", "dstPort": 443, "proto": 6, "bytes": 3000, "packets": 2},
                         topology=TOPO, data_dir=self.data)
        self.assertEqual(len(nf.matrix_view(TOPO)["conversations"]), 2)
        self.assertEqual({r["ip"] for r in nf.per_ip_view(TOPO)["talkers"]}, {"10.0.0.5", "10.0.1.20"})
        nf.stop()  # saves
        saved = json.loads((self.data / "netflow_talkers.json").read_text(encoding="utf-8"))
        self.assertEqual({(r["src_ip"], r["dst_port"], r["bytes"]) for r in saved}, {("10.0.0.5", 22, 5000), ("10.0.1.20", 443, 3000)})

        nf.reset_for_tests()  # restart
        after = nf.flows_view(self.data)
        self.assertEqual({(r["src_ip"], r["dst_port"], r["bytes"]) for r in after["talkers"]},
                         {("10.0.0.5", 22, 5000), ("10.0.1.20", 443, 3000)})
        self.assertEqual(nf.matrix_view(TOPO)["conversations"][0]["srcName"], "NAS")

    def test_reads_the_rmm_cards_existing_file(self):
        (self.data / "netflow_talkers.json").write_text(json.dumps([
            {"src_ip": "10.0.0.5", "dst_ip": "10.0.1.20", "dst_port": 873, "proto": "TCP", "bytes": 42, "packets": 3,
             "last_seen": "2026-12-01T10:00:00Z"}]), encoding="utf-8")
        self.assertEqual(lannoc_net_sensors.get_netflow_top_talkers(self.data)["talkers"][0]["dst_port"], 873)
        self.assertEqual(nf.matrix_view()["conversations"][0]["firstTs"], "2026-12-01T10:00:00Z")

    def test_more_than_500_flows_are_kept(self):
        """The RMM copy emptied its whole list once it passed 500 flows."""
        res = lannoc_net_sensors.ingest_netflow_records(self.data, [
            {"src_ip": f"10.1.{i // 250}.{i % 250}", "dst_ip": "10.9.9.9", "dst_port": 443, "bytes": 1000 + i} for i in range(501)])
        self.assertEqual(res["tracked_flows"], 501)
        self.assertEqual(lannoc_net_sensors.get_netflow_top_talkers(self.data, limit=5)["talkers"][0]["bytes"], 1500)

    def test_cards_share_one_listener(self):
        """Each card used to open its own UDP socket on the same port."""
        port = _free_udp_port()
        self.assertTrue(nf.start(netflow_port=port)["ok"])
        self.assertEqual(lannoc_net_sensors.start_netflow_collector(self.data, port), {"ok": True, "running": True, "port": port})
        m = nf.matrix_view()
        self.assertTrue(m["running"])
        self.assertEqual(m["netflowPort"], port)
        self.assertEqual(len(nf._sockets), 2)  # NetFlow port + sFlow port, opened once
        nf.stop()
        self.assertFalse(lannoc_net_sensors.get_netflow_top_talkers(self.data)["running"])

    def test_bind_failure_is_reported(self):
        res = nf.start(70000, 70001)  # out of range: nothing opens
        self.assertFalse(res["ok"])
        self.assertIn("invalid port", res["error"])

    def test_restore_from_settings(self):
        port = _free_udp_port()
        self.assertIsNone(nf.restore_from_settings(self.data, {"netflow": {"enabled": False, "port": port}}))
        self.assertTrue(nf.restore_from_settings(self.data, {"netflow": {"enabled": True, "port": port}})["running"])
        self.assertEqual(nf.status()["netflowPort"], port)

    def test_netflow_v9_template_data_before_template_ipv6_and_vlan(self):
        """NetFlow v9: data arriving before its template is buffered and decoded once the template arrives."""
        def _v9_msg(source_id, flowsets):
            hdr = struct.pack("!HHIIII", 9, len(flowsets), 1000, 1700000000, 1, source_id)
            body = b""
            for fs_id, payload in flowsets:
                body += struct.pack("!HH", fs_id, 4 + len(payload)) + payload
            return hdr + body

        # Template 256: IPv4 src(8,4), dst(12,4), dport(11,2), proto(4,1), bytes(1,4), pkts(2,4), src_vlan(58,2), dst_vlan(59,2)
        tpl_fields = [(8, 4), (12, 4), (11, 2), (4, 1), (1, 4), (2, 4), (58, 2), (59, 2)]
        tpl_payload = struct.pack("!HH", 256, len(tpl_fields)) + b"".join(struct.pack("!HH", t, l) for t, l in tpl_fields)
        data_rec = (socket.inet_aton("10.0.1.20") + socket.inet_aton("10.0.1.50") +
                    struct.pack("!HBIIHH", 443, 6, 250_000, 180, 10, 20))

        # 1) Send data BEFORE template -> buffered, 0 flows yet, NOT counted as otherPackets
        ok_d, n_d = nf.parse_netflow_v9(_v9_msg(42, [(256, data_rec)]), exporter="192.168.50.1")
        self.assertTrue(ok_d)
        self.assertEqual(n_d, 0)
        self.assertEqual(nf.status()["flowsIngested"], 0)

        # 2) Now send template -> buffered data replays immediately; VLAN 10 -> 20 marks crossVlan even on same /24!
        ok_t, n_t = nf.parse_netflow_v9(_v9_msg(42, [(0, tpl_payload)]), exporter="192.168.50.1")
        self.assertTrue(ok_t)
        self.assertEqual(n_t, 1)
        m = nf.matrix_view(TOPO)
        self.assertEqual(len(m["conversations"]), 1)
        conv = m["conversations"][0]
        self.assertEqual((conv["src"], conv["dst"], conv["dstPort"], conv["proto"], conv["bytes"], conv["packets"], conv["crossVlan"]),
                         ("10.0.1.20", "10.0.1.50", 443, "TCP", 250_000, 180, True))

        # 3) IPv6 template 257 on same exporter
        v6_fields = [(27, 16), (28, 16), (11, 2), (4, 1), (1, 8), (2, 4)]
        v6_tpl = struct.pack("!HH", 257, len(v6_fields)) + b"".join(struct.pack("!HH", t, l) for t, l in v6_fields)
        v6_rec = (socket.inet_pton(socket.AF_INET6, "2001:db8::10") +
                  socket.inet_pton(socket.AF_INET6, "2001:db8::20") +
                  struct.pack("!HBQI", 53, 17, 12_000, 12))
        ok_v6, n_v6 = nf.parse_netflow_v9(_v9_msg(42, [(0, v6_tpl), (257, v6_rec)]), exporter="192.168.50.1")
        self.assertTrue(ok_v6)
        self.assertEqual(n_v6, 1)
        v6_conv = next(c for c in nf.matrix_view()["conversations"] if c["src"] == "2001:db8::10")
        self.assertEqual((v6_conv["dst"], v6_conv["dstPort"], v6_conv["proto"], v6_conv["bytes"]),
                         ("2001:db8::20", 53, "UDP", 12_000))

    def test_ipfix_enterprise_variable_length_and_data_before_template(self):
        """IPFIX (v10): handles enterprise fields, variable-length IEs, and data-before-template over live UDP."""
        def _ipfix_msg(obs_domain, sets):
            body = b""
            for sid, payload in sets:
                body += struct.pack("!HH", sid, 4 + len(payload)) + payload
            return struct.pack("!HHIII", 10, 16 + len(body), 1700000000, 7, obs_domain) + body

        # Template 300: src(8,4), dst(12,4), enterprise custom(0x8000|99, 4, ent=12345), varlen(96, 65535), dport(11,2), proto(4,1), bytes(1,8), pkts(2,4)
        tpl = struct.pack("!HH", 300, 8)
        tpl += struct.pack("!HH", 8, 4) + struct.pack("!HH", 12, 4)
        tpl += struct.pack("!HHI", 0x8000 | 99, 4, 12345)
        tpl += struct.pack("!HH", 96, 65535)
        tpl += struct.pack("!HH", 11, 2) + struct.pack("!HH", 4, 1)
        tpl += struct.pack("!HH", 1, 8) + struct.pack("!HH", 2, 4)

        rec = (socket.inet_aton("10.0.1.20") + socket.inet_aton("10.0.0.5") +
               struct.pack("!I", 0xCAFEBABE) + bytes([3]) + b"app" +
               struct.pack("!HBQI", 8443, 6, 1_500_000, 950))

        port, sport = _free_udp_port(), _free_udp_port()
        self.assertTrue(nf.start(port, sport, data_dir=self.data)["ok"])
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tx.sendto(_ipfix_msg(99, [(300, rec)]), ("127.0.0.1", port))  # data first
        tx.sendto(_ipfix_msg(99, [(2, tpl)]), ("127.0.0.1", port))    # template second
        tx.close()
        self.assertTrue(self._wait(lambda: nf.status()["flowsIngested"] >= 1))
        self.assertEqual(nf.status()["otherPackets"], 0)
        conv = nf.matrix_view(TOPO)["conversations"][0]
        self.assertEqual((conv["srcName"], conv["dstName"], conv["dstPort"], conv["proto"], conv["bytes"], conv["packets"]),
                         ("Desktop", "NAS", 8443, "TCP", 1_500_000, 950))

    def test_sflow_v5_flow_samples_ipv4_ipv6_vlan_scaling_and_counters(self):
        """sFlow v5 on UDP 6343: Ethernet + 802.1Q + IPv4/IPv6 + TCP/UDP scaled by sampling rate + counter sample."""
        # Build raw Ethernet + 802.1Q (VLAN 10) + IPv4 + TCP (dport 443) header
        eth_v4 = b"\xaa" * 6 + b"\xbb" * 6 + struct.pack("!HHH", 0x8100, 10, 0x0800)
        ip4 = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 40, 1, 0, 64, 6, 0,
                          socket.inet_aton("10.0.1.20"), socket.inet_aton("10.0.0.5"))
        tcp4 = struct.pack("!HHII", 54321, 443, 0, 0)
        raw_hdr_v4 = eth_v4 + ip4 + tcp4
        raw_rec_v4 = struct.pack("!IIII", 1, 1500, 4, len(raw_hdr_v4)) + raw_hdr_v4
        ext_sw = struct.pack("!IIII", 10, 0, 20, 0)  # src_vlan=10, dst_vlan=20
        flow_sample_v4 = (struct.pack("!IIIIIIII", 1, 1, 512, 512, 0, 1, 2, 2) +
                          struct.pack("!II", 1, len(raw_rec_v4)) + raw_rec_v4 +
                          struct.pack("!II", 1001, len(ext_sw)) + ext_sw)

        # Build expanded flow sample (format=3) with Ethernet + IPv6 + UDP (dport 53)
        eth_v6 = b"\xcc" * 6 + b"\xdd" * 6 + struct.pack("!H", 0x86DD)
        ip6 = struct.pack("!IHBB16s16s", 0x60000000, 16, 17, 64,
                          socket.inet_pton(socket.AF_INET6, "2001:db8::1"),
                          socket.inet_pton(socket.AF_INET6, "2001:db8::53"))
        udp6 = struct.pack("!HHHH", 55000, 53, 16, 0)
        raw_hdr_v6 = eth_v6 + ip6 + udp6
        raw_rec_v6 = struct.pack("!IIII", 1, 200, 0, len(raw_hdr_v6)) + raw_hdr_v6
        flow_sample_v6 = (struct.pack("!IIIIIIIIIII", 2, 0, 1, 100, 100, 0, 0, 1, 0, 2, 1) +
                          struct.pack("!II", 1, len(raw_rec_v6)) + raw_rec_v6)

        # Build Generic Interface Counters sample (format=2, record format=1, 88 bytes)
        ctr_rec = struct.pack("!IIQIIQIIIIIIQI", 5, 6, 1_000_000_000, 1, 3,
                              999_000, 800, 0, 0, 0, 0, 0, 444_000, 300) + b"\x00" * 20
        ctr_sample = struct.pack("!III", 3, 1, 1) + struct.pack("!II", 1, len(ctr_rec)) + ctr_rec

        sflow_pkt = (struct.pack("!II", 5, 1) + socket.inet_aton("192.168.50.2") +
                     struct.pack("!IIII", 0, 1, 5000, 3) +
                     struct.pack("!II", 1, len(flow_sample_v4)) + flow_sample_v4 +
                     struct.pack("!II", 3, len(flow_sample_v6)) + flow_sample_v6 +
                     struct.pack("!II", 2, len(ctr_sample)) + ctr_sample)

        port, sport = _free_udp_port(), _free_udp_port()
        self.assertTrue(nf.start(port, sport, data_dir=self.data)["ok"])
        tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tx.sendto(sflow_pkt, ("127.0.0.1", sport))
        tx.close()
        self.assertTrue(self._wait(lambda: nf.status()["flowsIngested"] >= 2 and nf.status()["counterSamples"] >= 1))
        self.assertEqual(nf.status()["otherPackets"], 0)
        convs = {c["src"]: c for c in nf.matrix_view(TOPO)["conversations"]}
        # 1500 bytes * 512 rate = 768_000 bytes, 512 packets, crossVlan=True
        self.assertEqual((convs["10.0.1.20"]["bytes"], convs["10.0.1.20"]["packets"], convs["10.0.1.20"]["dstPort"], convs["10.0.1.20"]["crossVlan"]),
                         (768_000, 512, 443, True))
        # 200 bytes * 100 rate = 20_000 bytes, 100 packets, UDP/53
        self.assertEqual((convs["2001:db8::1"]["bytes"], convs["2001:db8::1"]["packets"], convs["2001:db8::1"]["dstPort"], convs["2001:db8::1"]["proto"]),
                         (20_000, 100, 53, "UDP"))
        self.assertIn(("192.168.50.2", 5), nf._sflow_counters)
        self.assertEqual(nf._sflow_counters[("192.168.50.2", 5)]["inOctets"], 999_000)

    def test_one_bad_packet_does_not_stop_the_collector(self):
        """A template with a 2000-byte counter: the number could neither be saved nor shown, and the listener ended."""
        def v9(*sets):
            return struct.pack("!HHIIII", 9, len(sets), 1, 1, 1, 7) + b"".join(struct.pack("!HH", i, 4 + len(p)) + p for i, p in sets)

        def template(tid, fields):
            return struct.pack("!HH", tid, len(fields)) + b"".join(struct.pack("!HH", *f) for f in fields)

        ends = socket.inet_aton("10.0.1.20") + socket.inet_aton("10.0.1.50")
        port, sport = _free_udp_port(), _free_udp_port()
        self.assertTrue(nf.start(port, sport, data_dir=self.data)["ok"])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as tx:
            tx.sendto(v9((0, template(256, [(8, 4), (12, 4), (1, 2000)])), (256, ends + b"\xff" * 2000)), ("127.0.0.1", port))
            self.assertTrue(self._wait(lambda: nf.status()["packetsReceived"] == 1))
            with mock.patch.object(nf, "parse_datagram", side_effect=RuntimeError("synthetic")):
                tx.sendto(b"x" * 30, ("127.0.0.1", port))
                self.assertTrue(self._wait(lambda: nf.status()["otherPackets"] == 1))
            tx.sendto(v9((0, template(257, [(8, 4), (12, 4), (1, 4)])), (257, ends + struct.pack("!I", 700))), ("127.0.0.1", port))
            self.assertTrue(self._wait(lambda: nf.status()["flowsIngested"] == 2))
        conv = json.loads(json.dumps(nf.matrix_view(TOPO)))["conversations"][0]
        self.assertEqual((conv["bytes"], conv["proto"]), (700, "?"))  # no protocol in the template: not called TCP

    def test_what_strangers_send_does_not_grow_without_end(self):
        head = struct.pack("!HHIIII", 9, 1, 1, 1, 1, 8)
        many = struct.pack("!HH", 256, 300) + struct.pack("!HH", 8, 4) * 300
        nf.parse_netflow_v9(head + struct.pack("!HH", 0, 4 + len(many)) + many, exporter="192.0.2.8")
        self.assertNotIn(("192.0.2.8", 8, 256), nf._v9_templates)
        with mock.patch.object(nf, "_MAX_COUNTERS", 3), mock.patch.dict(nf._sflow_counters, clear=True):
            for i in range(9):
                rec = struct.pack("!IIQIIQIIIIIIQI", i, 6, 1, 1, 3, 1, 1, 0, 0, 0, 0, 0, 1, 1) + b"\x00" * 20
                sample = struct.pack("!IIIII", 1, 1, 1, 1, len(rec)) + rec
                nf.parse_sflow_v5(struct.pack("!II4sIIII", 5, 1, socket.inet_aton("192.0.2.8"), 0, 1, 1, 1) + struct.pack("!II", 2, len(sample)) + sample)
            self.assertEqual(sorted(k[1] for k in nf._sflow_counters), [6, 7, 8])

    def test_malformed_datagrams_fail_gracefully(self):
        for bad in (b"", b"\x00\x09", b"\x00\x0a\x00\x04", b"\x00\x00\x00\x05\x00\x00\x00\x09", b"garbage-data-1234567890"):
            self.assertFalse(nf.parse_datagram(bad, exporter="192.168.50.9"))
        self.assertEqual(nf.status()["flowsIngested"], 0)


if __name__ == "__main__":
    unittest.main()
