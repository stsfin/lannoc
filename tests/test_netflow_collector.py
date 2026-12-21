"""One NetFlow collector behind the three NetFlow cards (Infra v25, Stats v52, RMM v59), synthetic data."""
import _paths  # noqa: F401
import json
import socket
import struct
import tempfile
import time
import unittest
from pathlib import Path

import lannoc_net_audit
import lannoc_net_sensors
import lannoc_netflow as nf
import lannoc_netflow_switch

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
        legacy_v25 = lannoc_net_audit.NetFlowCollector()
        self.assertTrue(legacy_v25.start(port)["ok"])
        self.assertEqual(lannoc_net_sensors.start_netflow_collector(self.data, port), {"ok": True, "running": True, "port": port})
        m = lannoc_netflow_switch.get_netflow_matrix()
        self.assertTrue(m["running"])
        self.assertEqual(m["netflowPort"], port)
        self.assertEqual(len(nf._sockets), 2)  # NetFlow port + sFlow port, opened once
        legacy_v25.stop()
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


if __name__ == "__main__":
    unittest.main()
