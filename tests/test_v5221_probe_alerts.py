#!/usr/bin/env python3
"""Custom probes (5.22.1): a sustained breach or a probe with no answer opens one PSA ticket, which closes once the probe is OK."""

from __future__ import annotations

import _paths  # noqa: F401
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_noc_pro as NP  # noqa: E402
import lannoc_psa_ext as PSA  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
