#!/usr/bin/env python3
"""Custom probes (5.22.1): a sustained breach or a probe with no answer opens one PSA ticket, which closes once the probe is OK."""

from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_custom_probes as NP  # noqa: E402
import lannoc_psa_store as PSA  # noqa: E402
import snmp_client as sc  # noqa: E402


class ProbeAlertTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="lannoc_5221_")
        self.d = pathlib.Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _tickets(self) -> dict:
        return PSA._load(self.d).get("dedup_tickets", {})

    def _open(self) -> list:
        return [t for t in self._tickets().values() if t["status"] == "open"]

    def test_sustained_breach_opens_one_ticket_and_ok_closes_it(self) -> None:
        pid = NP.save_custom_probe(self.d, {"name": "UPS battery", "host": "10.0.0.9", "kind": "snmp_oid", "oid": "1.3.6.1.2.1.33.1.2.4.0",
                                            "comparator": "lt", "warn_threshold": 50, "crit_threshold": 20, "sustained_min": 5})["probe"]["id"]
        t0 = 1_800_000_000.0
        self.assertEqual(NP.evaluate_sustained_probe(self.d, pid, 40, now_epoch=t0)["probe"]["state"], "pending_breach")
        self.assertEqual(self._open(), [])  # not yet sustained
        self.assertEqual(NP.evaluate_sustained_probe(self.d, pid, 40, now_epoch=t0 + 301)["probe"]["state"], "warning")
        self.assertEqual(NP.evaluate_sustained_probe(self.d, pid, 39, now_epoch=t0 + 361)["probe"]["state"], "warning")
        op = self._open()
        self.assertEqual(len(op), 1)
        self.assertEqual(op[0]["title_key"], "v88ProbeAlertWarn")
        self.assertEqual(op[0]["title_params"], {"name": "UPS battery", "value": "40"})
        self.assertEqual(op[0]["occurrences"], 1)  # one ticket per state change, not per poll

        NP.evaluate_sustained_probe(self.d, pid, 15, now_epoch=t0 + 400)
        op = self._open()
        self.assertEqual([t["title_key"] for t in op], ["v88ProbeAlertCrit"])
        self.assertEqual(op[0]["priority"], "critical")

        self.assertEqual(NP.evaluate_sustained_probe(self.d, pid, 90, now_epoch=t0 + 500)["probe"]["state"], "ok")
        self.assertEqual(self._open(), [])

    def test_no_answer_counts_as_critical(self) -> None:
        pid = NP.save_custom_probe(self.d, {"name": "Web", "host": "127.0.0.1:1", "kind": "tcp", "warn_threshold": 500, "crit_threshold": 2000, "sustained_min": 1})["probe"]["id"]
        t0 = 1_800_000_000.0
        res = NP.poll_all_custom_probes(self.d, tcp_fn=lambda h: None, now_epoch=t0)
        self.assertEqual(res["updated"], 1)
        p = res["probes"][0]
        self.assertTrue(p["unreachable"])
        self.assertEqual(p["state"], "pending_breach")
        p = NP.poll_all_custom_probes(self.d, tcp_fn=lambda h: None, now_epoch=t0 + 61)["probes"][0]
        self.assertEqual(p["state"], "critical")
        op = self._open()
        self.assertEqual([(t["title_key"], t["title_params"]) for t in op], [("v88ProbeAlertDown", {"name": "Web", "host": "127.0.0.1:1"})])
        p = NP.poll_all_custom_probes(self.d, tcp_fn=lambda h: 12.5, now_epoch=t0 + 120)["probes"][0]
        self.assertEqual(p["state"], "ok")
        self.assertFalse(p["unreachable"])
        self.assertEqual(self._open(), [])

    def test_deleting_a_probe_closes_its_ticket(self) -> None:
        pid = NP.save_custom_probe(self.d, {"name": "Lat", "host": "h", "kind": "http", "warn_threshold": 1, "crit_threshold": 2, "sustained_min": 1})["probe"]["id"]
        NP.evaluate_sustained_probe(self.d, pid, 5, now_epoch=1000.0)
        NP.evaluate_sustained_probe(self.d, pid, 5, now_epoch=1061.0)
        self.assertEqual(len(self._open()), 1)
        self.assertTrue(NP.delete_custom_probe(self.d, pid)["ok"])
        self.assertEqual(self._open(), [])


class SnmpAnswerWithoutANumberTests(unittest.TestCase):
    """A made-up SNMP device on this computer: a real UDP answer without a number is not "no answer"."""

    def setUp(self) -> None:
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.d = pathlib.Path(self._t.name)

    def device(self, tag: int, val: bytes) -> tuple[str, int]:
        import socket
        import threading
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        self.addCleanup(sock.close)

        def answer() -> None:
            try:
                ask, who = sock.recvfrom(4096)
            except OSError:
                return
            tlv, rest = sc._tlv, sc._decode_tlv(ask, 0)[1]
            for _ in range(2):  # version, community
                rest = rest[sc._decode_tlv(rest, 0)[2]:]
            number = sc._decode_tlv(sc._decode_tlv(rest, 0)[1], 0)[1]
            bind = tlv(0x30, tlv(0x30, sc._encode_oid("1.3.6.1.2.1.1.3.0") + tlv(tag, val)))
            pdu = tlv(0xA2, tlv(2, number) + tlv(2, b"\x00") + tlv(2, b"\x00") + bind)
            sock.sendto(tlv(0x30, tlv(2, b"\x01") + tlv(4, b"public") + pdu), who)
        threading.Thread(target=answer, daemon=True).start()
        return sock.getsockname()

    def read(self, tag: int, val: bytes) -> float | None:
        host, port = self.device(tag, val)
        return NP._snmpv2c_get_numeric(host, "public", "1.3.6.1.2.1.1.3.0", port=port)

    def test_what_a_device_can_say(self) -> None:
        import math
        self.assertEqual(self.read(0x43, b"\x01\x00"), 256.0)
        self.assertTrue(math.isnan(self.read(0x80, b"")), "no such object")
        self.assertTrue(math.isnan(self.read(0x04, b"Synthetic switch")), "a text")
        self.assertEqual(self.read(0x04, b" 21.5 "), 21.5, "a number as text")
        for odd in (b"inf", b"1e999", b"\x12\x34"):  # the page could not read the summary with an endless number in it
            self.assertTrue(math.isnan(self.read(0x04, odd)), odd)

    def test_an_oid_below_2(self) -> None:
        for oid in ("2.999.3", "2.16.840.1.113883", "1.3.6.1.4.1.99999", "0.0"):
            self.assertEqual(sc._decode_oid(sc._decode_tlv(sc._encode_oid(oid), 0)[1]), oid)

    def test_its_ticket_says_so(self) -> None:
        pid = NP.save_custom_probe(self.d, {"name": "Syn", "kind": "snmp_oid", "host": "192.0.2.9", "oid": "1.3.6.1.2.1.1.3.0", "sustained_min": 1})["probe"]["id"]
        with mock.patch("lannoc_alert_tickets.ingest_alert_dedup") as ticket:
            for at in (1000.0, 1061.0):
                p = NP.evaluate_sustained_probe(self.d, pid, float("nan"), now_epoch=at)["probe"]
        self.assertEqual((p["state"], p["unreachable"], p["no_number"], p["last_value"]), ("critical", False, True, None))
        self.assertEqual(ticket.call_args.kwargs["i18n"]["title_key"], "v90ProbeAlertNoNum")


if __name__ == "__main__":
    unittest.main()
