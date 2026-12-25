"""Nokia SR OS TIMETRA polling and trap decoding, against a small fake SNMP agent on localhost."""

from __future__ import annotations

import _paths  # noqa: F401
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import snmp_client as sc  # noqa: E402
import nokia_sros_mib as nk  # noqa: E402
from nokia_client import NokiaConfig, NokiaSwitchClient  # noqa: E402

T = nk.T
PORT_ID = 35684352  # a 7750-style TmnxPortID; on SR OS it is also the port's ifIndex


def _oid_key(oid: str) -> tuple[int, ...]:
    return tuple(int(x) for x in oid.split("."))


def _val(v):
    if isinstance(v, tuple):  # (tag, payload)
        return sc._tlv(v[0], v[1])
    if isinstance(v, bytes):
        return sc._tlv(sc.TAG_OCTET_STRING, v)
    if isinstance(v, str):
        return sc._tlv(sc.TAG_OCTET_STRING, v.encode())
    return sc._encode_int(int(v))


def _c64(n: int):
    return (sc.TAG_COUNTER64, n.to_bytes(8, "big").lstrip(b"\x00") or b"\x00")


class FakeAgent:
    def __init__(self, mib: dict[str, object]):
        self.mib = mib
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.settimeout(0.3)
        self.stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def _sorted(self):
        return sorted(self.mib.items(), key=lambda kv: _oid_key(kv[0]))

    def _loop(self):
        while not self.stop:
            try:
                data, addr = self.sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                return
            _, body, _ = sc._decode_tlv(data, 0)
            _, ver_b, pos = sc._decode_tlv(body, 0)
            _, comm_b, pos = sc._decode_tlv(body, pos)
            pdu_tag, pdu, _ = sc._decode_tlv(body, pos)
            _, rid_b, p = sc._decode_tlv(pdu, 0)
            _, f2, p = sc._decode_tlv(pdu, p)
            _, f3, p = sc._decode_tlv(pdu, p)
            _, vbl, _ = sc._decode_tlv(pdu, p)
            _, vb, _ = sc._decode_tlv(vbl, 0)
            _, oid_b, _ = sc._decode_tlv(vb, 0)
            req = sc._decode_oid(oid_b)
            out = []
            if pdu_tag == sc.TAG_GET_REQUEST:
                q = 0
                while q < len(vbl):
                    _, vb, q = sc._decode_tlv(vbl, q)
                    _, ob, _ = sc._decode_tlv(vb, 0)
                    o = sc._decode_oid(ob)
                    out.append((o, self.mib.get(o, (sc.TAG_NO_SUCH_OBJECT, b""))))
            else:
                reps = int.from_bytes(f3, "big") if pdu_tag == sc.TAG_GETBULK_REQUEST else 1
                items = [kv for kv in self._sorted() if _oid_key(kv[0]) > _oid_key(req)]
                out = items[:max(1, reps)] or [(req, (sc.TAG_END_OF_MIB, b""))]
            vbs = b"".join(sc._tlv(sc.TAG_SEQUENCE, sc._encode_oid(o) + _val(v)) for o, v in out)
            resp_pdu = sc._tlv(sc.TAG_GET_RESPONSE, sc._tlv(sc.TAG_INTEGER, rid_b) + sc._encode_int(0) + sc._encode_int(0) + sc._tlv(sc.TAG_SEQUENCE, vbs))
            msg = sc._encode_int(int.from_bytes(ver_b, "big")) + sc._tlv(sc.TAG_OCTET_STRING, comm_b) + resp_pdu
            self.sock.sendto(sc._tlv(sc.TAG_SEQUENCE, msg), addr)

    def close(self):
        self.stop = True
        self.sock.close()


def build_mib(sap_oper: int = 1, in_octets: int = 1_000_000, mtu_mismatch: bool = False) -> dict[str, object]:
    m: dict[str, object] = {
        "1.3.6.1.2.1.1.1.0": "TiMOS-C-22.10.R1 cpm/hops64 Nokia 7750 SR Copyright (c) 2000-2022 Nokia.",
        "1.3.6.1.2.1.1.5.0": "pe1",
        f"1.3.6.1.2.1.31.1.1.1.1.{PORT_ID}": "1/1/3",
    }
    sv = f"{T}.4.2.2.1"
    for col, v in {3: 3, 4: 1, 6: "Customer VPLS", 7: 1514, 8: 1, 9: 1, 10: 1, 11: 1, 29: "vpls-100"}.items():
        m[f"{sv}.{col}.100"] = v
    sap_idx = f"100.{PORT_ID}.{(20 << 16) | 10}"   # qinq 10.20
    for col, v in {5: "to CE", 6: 1, 7: sap_oper, 8: 10, 11: 20}.items():
        m[f"{T}.4.3.2.1.{col}.{sap_idx}"] = v
    for col, v in {12: _c64(in_octets), 14: _c64(0), 8: _c64(500), 10: _c64(0), 20: _c64(2000), 22: _c64(0), 16: _c64(0), 18: _c64(0)}.items():
        m[f"{T}.4.3.6.1.{col}.{sap_idx}"] = v
    m[f"{T}.4.3.7.1.7.{sap_idx}.1"] = _c64(4096)
    m[f"{T}.4.3.7.1.12.{sap_idx}.1"] = _c64(in_octets)
    for col, v in {3: 2, 6: "to pe2", 8: 1, 9: 1, 10: 0, 11: 9190, 26: b"\x00", 61: bytes([10, 0, 0, 2])}.items():
        m[f"{T}.4.4.3.1.{col}.5"] = v
    bind = "100." + ".".join(str(b) for b in (5).to_bytes(4, "big") + (100).to_bytes(4, "big"))
    flags = bytearray(5)
    if mtu_mismatch:
        flags[0] |= 0x01  # bit 7 svcMtuMismatch
    for col, v in {5: 131070, 6: 131069, 7: 1, 8: 1 if not mtu_mismatch else 6, 10: 1, 17: 4, 20: bytes(flags)}.items():
        m[f"{T}.4.4.4.1.{col}.{bind}"] = v
    m[f"{T}.4.4.5.1.6.{bind}"] = _c64(777)
    lsp = "1.7"
    for col, v in {4: "to-pe2", 5: 2, 6: 2, 7: (sc.TAG_IPADDRESS, bytes([10, 0, 0, 1])), 8: (sc.TAG_IPADDRESS, bytes([10, 0, 0, 2])), 9: 2, 34: 1, 50: 1}.items():
        m[f"{T}.6.1.1.{col}.{lsp}"] = v
    for col, v in {3: 2, 6: 100, 8: 2, 17: 2, 18: 2, 31: 250}.items():
        m[f"{T}.6.4.1.{col}.{lsp}.7.1.10.0.0.1"] = v
    m[f"{T}.8.9.1.6.1.10.0.0.2.0.0"] = 5
    return m


def build_mib_mpls_ng() -> dict[str, object]:
    """SR OS 13.0+ shape: LDP sessions in vRtrLdpNgSessionTable (T.91.4.1), RSVP sessions and neighbours.
    Column numbers and index encodings follow the published TIMETRA-LDP-NG / -RSVP MIB texts."""
    m = build_mib()
    del m[f"{T}.8.9.1.6.1.10.0.0.2.0.0"]           # no rows in the obsolete table
    v4 = "1.1.6.10.0.0.3.0.0"                        # vRtrID 1, ipv4(1), len 6, 10.0.0.3, label space 0
    for col, v in {7: 5, 8: 1, 16: 1, 17: bytes([10, 0, 0, 3]), 20: 360000}.items():
        m[f"{T}.91.4.1.{col}.{v4}"] = v
    v6addr = [0x20, 0x01, 0x0d, 0xb8] + [0] * 11 + [1]
    v6 = "1.2.18." + ".".join(str(b) for b in v6addr) + ".0.0"   # ipv6(2), len 18
    for col, v in {7: 2, 8: 2, 16: 2, 17: bytes(v6addr), 20: 0}.items():
        m[f"{T}.91.4.1.{col}.{v6}"] = v
    for col, v in {2: 3, 3: "to-pe3::primary", 7: (sc.TAG_IPADDRESS, bytes([10, 0, 0, 3]))}.items():
        m[f"{T}.7.5.1.{col}.1.42"] = v
    m[f"{T}.7.10.1.3.1.{PORT_ID}.1.4.10.1.1.2"] = 2    # vRtrID, ifIndex, ipv4, len 4, 10.1.1.2: inService
    return m


class TestNokiaSros(unittest.TestCase):
    def poll(self, agent: FakeAgent) -> dict:
        cli = NokiaSwitchClient(NokiaConfig(enabled=True, mode="sros", host="127.0.0.1", port=agent.port, community="public", timeout=2))
        res = cli.fetch_sros_services()
        self.assertEqual(len(res), 1)
        return res[0]

    def test_poll_reads_timetra_tables(self):
        agent = FakeAgent(build_mib())
        try:
            d = self.poll(agent)
        finally:
            agent.close()
        self.assertEqual(d["name"], "pe1")
        self.assertIn("7750", d["model"])
        self.assertEqual(d["services"][0]["name"], "vpls-100")
        self.assertEqual(d["services"][0]["type"], "vpls")
        sap = d["saps"][0]
        self.assertEqual(sap["sap"], "1/1/3:10.20")
        self.assertEqual((sap["oper"], sap["ingQos"], sap["egrQos"]), ("up", 10, 20))
        self.assertEqual(sap["inOctets"], 1_000_000)
        self.assertEqual(sap["queues"][0]["dropOctets"], 4096)
        self.assertEqual(d["sdps"][0]["farEnd"], "10.0.0.2")
        self.assertEqual(d["sdps"][0]["delivery"], "mpls")
        b = d["sdpBinds"][0]
        self.assertEqual((b["bind"], b["type"], b["vcType"], b["ingLabel"]), ("5:100", "spoke", "vlan", 131070))
        self.assertFalse(b["mtuMismatch"])
        lsp = d["lsps"][0]
        self.assertEqual((lsp["name"], lsp["oper"], lsp["to"], lsp["autoBandwidth"]), ("to-pe2", "up", "10.0.0.2", True))
        self.assertEqual(lsp["paths"][0]["type"], "primary")
        self.assertEqual(lsp["paths"][0]["operBwMbps"], 250)
        self.assertEqual(d["ldpSessions"][0]["peer"], "10.0.0.2:0")
        self.assertEqual(d["ldpSessions"][0]["state"], "operational")
        self.assertEqual(d["counts"]["servicesDown"], 0)

    def test_ldp_ng_and_rsvp(self):
        agent = FakeAgent(build_mib_mpls_ng())
        try:
            d = self.poll(agent)
        finally:
            agent.close()
        ldp = {x["peer"]: x for x in d["ldpSessions"]}
        self.assertEqual(set(ldp), {"10.0.0.3:0", "2001:db8::1[0]"})
        self.assertEqual((ldp["10.0.0.3:0"]["state"], ldp["10.0.0.3:0"]["adjacency"], ldp["10.0.0.3:0"]["peerAddr"], ldp["10.0.0.3:0"]["upSec"]),
                         ("operational", "link", "10.0.0.3", 3600))
        self.assertEqual((ldp["2001:db8::1[0]"]["state"], ldp["2001:db8::1[0]"]["adjacency"]), ("initialized", "targeted"))
        rs = d["rsvpSessions"][0]
        self.assertEqual((rs["name"], rs["state"], rs["endpoint"]), ("to-pe3::primary", "down", "10.0.0.3"))
        nb = d["rsvpNeighbors"][0]
        self.assertEqual((nb["address"], nb["oper"], nb["interface"]), ("10.1.1.2", "up", "1/1/3"))

    def test_state_changes_rates_and_mtu(self):
        with tempfile.TemporaryDirectory() as td:
            a1 = FakeAgent(build_mib())
            try:
                first = self.poll(a1)
            finally:
                a1.close()
            self.assertEqual(nk.record_poll(Path(td), "127.0.0.1", "pe1", first), [])  # first poll: no alerts
            time.sleep(1.1)
            a2 = FakeAgent(build_mib(sap_oper=5, in_octets=1_125_000, mtu_mismatch=True))
            try:
                second = self.poll(a2)
            finally:
                a2.close()
            self.assertEqual(second["saps"][0]["operReason"], "portMtuTooSmall")
            self.assertGreater(second["saps"][0]["inBps"], 0)
            self.assertTrue(second["sdpBinds"][0]["mtuMismatch"])
            ev = nk.record_poll(Path(td), "127.0.0.1", "pe1", second)
            text = " | ".join(e["summary"] for e in ev)
            self.assertIn("SAP 1/1/3:10.20", text)
            self.assertIn("MTU on spoke-sdp 5:100 ok → mismatch", text)
            self.assertTrue(any(e["severity"] == "critical" for e in ev))
            self.assertEqual(len(nk.load_state(Path(td))["events"]), len(ev))

    def test_trap_decoding(self):
        sap_status = f"{T}.4.3.2.1.7.100.{PORT_ID}.10"
        vbs = [
            ("1.3.6.1.2.1.1.3.0", (sc.TAG_TIMETICKS, (12345).to_bytes(2, "big"))),
            (nk.SNMP_TRAP_OID, (sc.TAG_OID, sc._encode_oid(nk.N + ".4.3.0.2")[2:])),
            (sap_status, 2),
        ]
        body = b"".join(sc._tlv(sc.TAG_SEQUENCE, sc._encode_oid(o) + _val(v)) for o, v in vbs)
        pdu = sc._tlv(0xA7, sc._encode_int(42) + sc._encode_int(0) + sc._encode_int(0) + sc._tlv(sc.TAG_SEQUENCE, body))
        raw = sc._tlv(sc.TAG_SEQUENCE, sc._encode_int(1) + sc._tlv(sc.TAG_OCTET_STRING, b"public") + pdu)
        trap = nk.decode_snmp_trap(raw)
        self.assertEqual(trap["trapOid"], nk.N + ".4.3.0.2")
        summary, sev = nk.describe_trap(trap)
        self.assertEqual(sev, "critical")
        self.assertIn("sap", summary.lower())
        self.assertIn("down", summary)
        # SNMPv1 linkDown
        v1 = sc._tlv(0xA4, sc._encode_oid("1.3.6.1.4.1.6527") + sc._tlv(0x40, bytes([10, 0, 0, 1])) + sc._encode_int(2) + sc._encode_int(0)
                     + sc._tlv(sc.TAG_TIMETICKS, b"\x01") + sc._tlv(sc.TAG_SEQUENCE, b""))
        t1 = nk.decode_snmp_trap(sc._tlv(sc.TAG_SEQUENCE, sc._encode_int(0) + sc._tlv(sc.TAG_OCTET_STRING, b"public") + v1))
        self.assertEqual((t1["trapOid"], t1["agentAddr"]), ("1.3.6.1.6.3.1.1.5.3", "10.0.0.1"))
        self.assertEqual(nk.describe_trap(t1)[1], "critical")
        # inform gets a response with the same request id
        inf = raw.replace(bytes([0xA7]), bytes([0xA6]), 1)
        resp = nk.inform_response(inf)
        self.assertEqual(sc._parse_response(resp)[0], 42)

    def test_trap_trigger_filter(self):
        from lannoc_snmp_trap_receiver import _trap_matches
        ev = {"oid": nk.N + ".4.3.0.2", "source_ip": "10.0.0.1", "severity": "critical", "summary": "Nokia sap: SAP is down"}
        self.assertTrue(_trap_matches({"oidPrefix": "1.3.6.1.4.1.6527.3.1.3", "minSeverity": "critical"}, ev))
        self.assertFalse(_trap_matches({"oidPrefix": "1.3.6.1.4.1.9"}, ev))
        self.assertFalse(_trap_matches({"source": "10.0.0.9"}, ev))
        self.assertFalse(_trap_matches({"minSeverity": "critical"}, dict(ev, severity="info")))
        self.assertTrue(_trap_matches({"contains": "sap"}, ev))


if __name__ == "__main__":
    unittest.main()
