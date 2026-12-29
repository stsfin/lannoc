"""Port speeds and a UPS over SNMP, against a made-up device on this computer that answers real SNMP packets."""
from __future__ import annotations

import socket
import threading
import time
import unittest
from typing import Any
from unittest import mock

import _paths  # noqa: F401

import z9_snmp_bandwidth as bw
import z9_ups as ups
import snmp_client as sc
from z9_common import KeyedError

IF, IFX = "1.3.6.1.2.1.2.2.1.", "1.3.6.1.2.1.31.1.1.1."
C32, GAUGE, C64, TEXT = 0x41, 0x42, 0x46, 0x04


class Device:
    """rows: {oid: (tag, value)}"""

    def __init__(self, rows: dict[str, tuple[int, Any]], host: str = "127.0.0.1") -> None:
        self.rows, self.asked, self.bulk = rows, 0, True
        self.may_write = b""  # the community that may change something
        self.sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((host, 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        key = lambda oid: [int(x) for x in oid.split(".")]
        while True:
            try:
                data, peer = self.sock.recvfrom(65535)
            except OSError:
                return
            self.asked += 1
            _, msg, _ = sc._decode_tlv(data, 0)
            _, _, i = sc._decode_tlv(msg, 0)
            _, community, i = sc._decode_tlv(msg, i)
            head = msg[:i]
            pdu, body, _ = sc._decode_tlv(msg, len(head))
            if pdu == 0xA5 and not self.bulk:
                continue
            _, rid, i = sc._decode_tlv(body, 0)
            _, _, i = sc._decode_tlv(body, i)
            _, most, i = sc._decode_tlv(body, i)
            _, binds, _ = sc._decode_tlv(body, i)
            oids, i = [], 0
            while i < len(binds):
                _, one, i = sc._decode_tlv(binds, i)
                oids.append(sc._decode_oid(sc._decode_tlv(one, 0)[1]))
            if pdu == 0xA3:
                if community != self.may_write:  # as a real one: no answer
                    continue
                _, value, _ = sc._decode_tlv(one, sc._decode_tlv(one, 0)[2])
                self.rows[oids[0]] = (2, value)
            if pdu in (0xA0, 0xA3):
                out = [(o, *self.rows.get(o, (0x80, b""))) for o in oids]
            else:
                later = sorted((o for o in self.rows if key(o) > key(oids[0])), key=key)[:int.from_bytes(most, "big") if pdu == 0xA5 else 1]
                out = [(o, *self.rows[o]) for o in later] or [(oids[0], 0x82, b"")]
            packed = b"".join(sc._tlv(0x30, sc._encode_oid(o) + sc._tlv(tag, v if isinstance(v, bytes) else v.to_bytes(v.bit_length() // 8 + 1, "big")))
                              for o, tag, v in out)
            answer = sc._tlv(0xA2, sc._tlv(2, rid) + sc._encode_int(0) + sc._encode_int(0) + sc._tlv(0x30, packed))
            self.sock.sendto(sc._tlv(0x30, head + answer), peer)


def port(idx: int, name: str, speed: int, count_in: int, count_out: int, big: bool = True) -> dict[str, tuple[int, Any]]:
    rows = {f"{IF}2.{idx}": (TEXT, name.encode()), f"{IF}5.{idx}": (GAUGE, min(speed, 2 ** 32 - 1)), f"{IF}14.{idx}": (C32, 3), f"{IF}20.{idx}": (C32, 4),
            f"{IF}10.{idx}": (C32, count_in % 2 ** 32), f"{IF}16.{idx}": (C32, count_out % 2 ** 32)}
    if big:
        rows |= {f"{IFX}6.{idx}": (C64, count_in), f"{IFX}10.{idx}": (C64, count_out), f"{IFX}15.{idx}": (GAUGE, speed // 10 ** 6)}
    return rows


class Ipv6Tests(unittest.TestCase):
    def test_a_device_answers_over_ipv6(self) -> None:
        name = "1.3.6.1.2.1.1.5.0"
        try:
            dev = Device({name: (TEXT, b"synthetic-switch")}, "::1")
        except OSError:
            self.skipTest("this computer has no IPv6")
        self.addCleanup(dev.sock.close)
        self.assertEqual(sc.snmp_get("::1", [name], port=dev.port), {name: "synthetic-switch"})
        self.assertEqual(sc.snmp_walk("::1", "1.3.6.1.2.1.1", port=dev.port), [(name, "synthetic-switch")])


class PortSpeedTests(unittest.TestCase):
    def setUp(self) -> None:
        bw._SNMP_BW_PREV.clear()
        self.addCleanup(bw._SNMP_BW_PREV.clear)

    def twice(self, before: dict, after: dict, sec: float) -> list[dict[str, Any]]:
        dev = Device(before)
        self.addCleanup(dev.sock.close)
        first = bw.fetch_snmp_bandwidth("127.0.0.1", port=dev.port)["interfaces"]
        self.assertTrue(all(p["rxMbps"] is None and p["utilPct"] is None for p in first))
        for key, (ts, count, bits) in list(bw._SNMP_BW_PREV.items()):
            bw._SNMP_BW_PREV[key] = (ts - sec, count, bits)
        dev.rows = after
        return bw.fetch_snmp_bandwidth("127.0.0.1", port=dev.port)["interfaces"]

    def test_fast_ports_over_a_minute(self) -> None:
        gig, minute = 10 ** 9, 60
        got = self.twice({**port(1, "ge-1", gig, 5 * 10 ** 9, 0), **port(2, "xe-2", 10 * gig, 0, 7)},
                         {**port(1, "ge-1", gig, 5 * 10 ** 9 + gig // 8 * minute, 0), **port(2, "xe-2", 10 * gig, 0, 7 + 5 * gig // 8 * minute)}, minute)
        self.assertEqual([(p["name"], p["speedMbps"]) for p in got], [("ge-1", 1000.0), ("xe-2", 10000.0)])
        self.assertAlmostEqual(got[0]["rxMbps"], 1000, delta=10)
        self.assertAlmostEqual(got[1]["txMbps"], 5000, delta=50)
        self.assertAlmostEqual(got[1]["utilPct"], 50, delta=1)
        self.assertEqual((got[0]["txMbps"], got[0]["inErrors"], got[0]["outErrors"]), (0.0, 3, 4))

    def test_a_device_with_only_the_small_counters(self) -> None:
        mb100, near = 10 ** 8, 2 ** 32 - 1000
        got = self.twice(port(1, "eth1", mb100, near, 0, big=False), port(1, "eth1", mb100, near + 125_000_000, 0, big=False), 20)
        self.assertAlmostEqual(got[0]["rxMbps"], 50, delta=1)  # it started over in between
        bw._SNMP_BW_PREV.clear()
        got = self.twice(port(1, "eth1", 10 ** 9, 0, 0, big=False), port(1, "eth1", 10 ** 9, 500, 0, big=False), 60)
        self.assertIsNone(got[0]["rxMbps"])  # it may have started over more than once: no number instead of a wrong one

    def test_a_restarted_device_shows_no_speed(self) -> None:
        for big in (True, False):
            bw._SNMP_BW_PREV.clear()
            got = self.twice(port(1, "eth1", 10 ** 8, 3 * 10 ** 9, 0, big=big), port(1, "eth1", 10 ** 8, 1000, 0, big=big), 10)
            self.assertIsNone(got[0]["rxMbps"], big)

    def test_a_switch_with_more_than_64_ports(self) -> None:
        rows: dict = {}
        for n in range(1, 101):
            rows |= port(n, f"p{n}", 10 ** 9, n, n)
        self.assertEqual(len(self.twice(rows, rows, 30)), 100)

    def test_a_switch_that_does_not_know_the_fast_question(self) -> None:
        rows: dict = {}
        for n in range(1, 71):
            rows |= port(n, f"p{n}", 10 ** 9, n, n, big=False)
        dev = Device(rows)
        dev.bulk = False
        self.addCleanup(dev.sock.close)
        self.assertEqual(len(bw.fetch_snmp_bandwidth("127.0.0.1", port=dev.port)["interfaces"]), 70)

    def test_nobody_answers(self) -> None:
        silent = mock.Mock(side_effect=TimeoutError("timed out"))
        with mock.patch.multiple(sc, snmp_bulk_walk=silent, snmp_walk=silent), self.assertRaises(KeyedError) as got:
            bw.fetch_snmp_bandwidth("192.0.2.1")
        self.assertEqual(got.exception.key, "snmpErrNoAnswer")


class UpsTests(unittest.TestCase):
    def test_both_kinds(self) -> None:
        for base, rows, want in (
            ("ups", {"1.3.6.1.2.1.33.1.1.2.0": (TEXT, b"Syn UPS"), "1.3.6.1.2.1.33.1.2.3.0": (2, 40), "1.3.6.1.2.1.33.1.2.4.0": (2, 95)}, ("snmp-ups", "Syn UPS", 40, 95)),
            ("apc", {"1.3.6.1.4.1.318.1.1.1.1.1.1.0": (TEXT, b"Syn APC"), "1.3.6.1.4.1.318.1.1.1.2.2.3.0": (0x43, 180000), "1.3.6.1.4.1.318.1.1.1.2.2.1.0": (GAUGE, 80)},
             ("apc-powernet-snmp", "Syn APC", 30.0, 80)),
        ):
            with self.subTest(base):
                dev = Device(rows)
                self.addCleanup(dev.sock.close)
                got = ups.fetch_snmp_ups("127.0.0.1", port=dev.port)
                self.assertEqual((got["protocol"], got["model"], got["estMinutes"], got["chargePct"]), want)
                self.assertLessEqual(dev.asked, 2)

    def test_a_silent_address_is_given_up_soon(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as quiet:
            quiet.bind(("127.0.0.1", 0))
            began = time.monotonic()
            with self.assertRaises(KeyedError) as got:
                ups.fetch_snmp_ups("127.0.0.1", port=quiet.getsockname()[1])
        self.assertEqual(got.exception.key, "snmpErrNoAnswer")
        self.assertLess(time.monotonic() - began, 5)


if __name__ == "__main__":
    unittest.main()