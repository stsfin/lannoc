"""The multi-WAN monitor (/api/v55/multi-wan*) and the ISP evidence pack (/api/v52/isp-sla*), on made-up answers."""
from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401

import lannoc_isp_evidence
import lannoc_multi_wan
import lannoc_wan_speedtest as speed

WIN_FI = "Vastaus isännältä 1.1.1.1: tavuja=32 aika=12ms TTL=57\nVastaus isännältä 1.1.1.1: tavuja=32 aika=14ms TTL=57\n    Paketit: Lähetetty = 2, Kadotettu = 0 (0% häviö)"
WIN_UNREACHABLE = "Reply from 192.0.2.1: Destination host unreachable.\n    Packets: Sent = 2, Received = 2, Lost = 0 (0% loss)"
LINUX = "64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=9.8 ms\n2 packets transmitted, 1 received, 50% packet loss, time 1001ms"
WIN_V6 = "Reply from 2001:db8::1: time<1ms\nReply from 2001:db8::1: time=3ms"


class MultiWanTests(unittest.TestCase):
    def setUp(self) -> None:
        lannoc_multi_wan._live.clear()
        self.addCleanup(lannoc_multi_wan._live.clear)
        self.saved: dict = {"other": 1}
        cfg = lannoc_multi_wan.save_multi_wan_config(self.saved, {"enabled": True, "isps": [
            {"name": "Fibre", "role": "primary", "probeHost": "192.0.2.1"}, {"name": "5G", "role": "backup", "probeHost": "192.0.2.2"}]})
        self.a, self.b = (x["id"] for x in cfg["isps"])
        self.down: set[str] = set()
        self.alerts: list[tuple] = []
        p = mock.patch.object(lannoc_multi_wan, "_tcp_probe_once", lambda host, port, timeout: None if host in self.down else 10.0)
        for x in (p, mock.patch.object(lannoc_multi_wan, "_ping_samples", return_value=[])):
            x.start()
            self.addCleanup(x.stop)

    def check(self, **kw) -> dict:
        return lannoc_multi_wan.run_multi_wan_check(self.saved, lambda fn: fn(self.saved), lambda *a: self.alerts.append(a), **kw)

    def test_nothing_is_known_before_the_first_check(self) -> None:
        x = lannoc_multi_wan.current_multi_wan(self.saved)["isps"][0]
        self.assertEqual([x[k] for k in ("online", "slaPct", "lossPct", "latencyMs")], [None] * 4)

    def test_failover_and_back(self) -> None:
        self.check()
        self.down = {"192.0.2.1"}
        first = self.check()
        self.assertEqual((first["failoverActive"], first["activePrimaryId"], self.alerts), (True, self.b, []))  # one lost check is no outage
        self.check()
        self.check()
        self.assertEqual([(a[0], a[2]) for a in self.alerts], [("wan_uplink_down", "Fibre")])
        self.assertIn("Backup still up: 5G", self.alerts[0][3])
        self.down = set()
        self.assertFalse(self.check()["failoverActive"])
        self.assertEqual([a[0] for a in self.alerts], ["wan_uplink_down", "wan_uplink_up"])
        fibre = self.saved["multiWan"]["isps"][0]
        self.assertEqual((fibre["checks"], fibre["okChecks"], fibre["slaPct"], self.saved["other"]), (5, 2, 40.0, 1))

    def by_hand(self) -> dict:
        return lannoc_multi_wan.run_multi_wan_check(self.saved, lambda fn: fn(self.saved), by_hand=True)

    def kinds(self) -> list[str]:
        return [a[0] for a in self.alerts]

    def test_a_check_by_hand_swallows_no_alert(self) -> None:
        """Every order of checks by hand (h) and by the clock (c) in an outage of three minutes, and after it."""
        for order in ("chcc", "hccc", "chhcc", "cchc", "hhhcc", "cc"):
            for after in ("c", "hc", "hhc"):
                with self.subTest(order=order, after=after):
                    self.setUp()
                    self.check()
                    self.down = {"192.0.2.1"}
                    for x in order:
                        self.check() if x == "c" else self.by_hand()
                    self.assertEqual(self.kinds(), ["wan_uplink_down"])
                    self.down = set()
                    for x in after:
                        self.check() if x == "c" else self.by_hand()
                    self.assertEqual(self.kinds(), ["wan_uplink_down", "wan_uplink_up"])
                    self.check()
                    self.assertEqual(len(self.alerts), 2)

    def test_pressing_the_button_twice_is_no_outage(self) -> None:
        self.down = {"192.0.2.1"}
        self.assertIs(self.by_hand()["isps"][0]["online"], False)  # the card shows it at once
        self.by_hand(), self.by_hand()
        self.assertEqual(self.alerts, [])
        self.check()
        self.assertEqual(self.alerts, [])  # the first failed minute
        self.down = set()
        self.by_hand()
        self.down = {"192.0.2.1"}
        self.check()
        self.assertEqual(self.alerts, [])  # it answered in between

    def test_an_alert_that_could_not_go_out_yet_comes_later(self) -> None:
        """Two outages within the pause between equal alerts: the second one was never told."""
        sent: list[str] = []
        quiet = False

        def notify(kind: str, *a: object) -> bool:
            if not quiet:
                sent.append(kind)
            return not quiet
        def minute() -> None:
            lannoc_multi_wan.run_multi_wan_check(self.saved, lambda fn: fn(self.saved), notify)
        self.down = {"192.0.2.1"}
        minute(), minute()
        self.down = set()
        minute()
        quiet, self.down = True, {"192.0.2.1"}
        minute(), minute(), minute()
        quiet = False
        minute(), minute()
        self.assertEqual(sent, ["wan_uplink_down", "wan_uplink_up", "wan_uplink_down"])

    def test_alerts_switched_on_during_an_outage(self) -> None:
        lannoc_multi_wan.save_multi_wan_config(self.saved, {"failoverAlert": False})
        self.down = {"192.0.2.1"}
        self.check(), self.check(), self.check()
        lannoc_multi_wan.save_multi_wan_config(self.saved, {"failoverAlert": True})
        self.check(), self.check()
        self.assertEqual(self.kinds(), ["wan_uplink_down"])
        self.saved["alerts"] = {"enabled": False}  # off when it comes back: no old news when they are switched on again
        self.down = set()
        self.check()
        self.saved["alerts"] = {"enabled": True}
        self.check()
        self.assertEqual(self.kinds(), ["wan_uplink_down"])

    def test_an_outage_from_before_the_update_or_a_restart(self) -> None:
        self.down = {"192.0.2.1"}
        self.check(), self.check()
        lannoc_multi_wan._live.clear()  # a restart
        self.check()
        self.saved["multiWan"]["isps"][0].pop("downTold", None)  # saved by an older version
        lannoc_multi_wan._live.clear()
        self.check()
        self.assertEqual(self.kinds(), ["wan_uplink_down"])
        self.down = set()
        self.check()
        self.assertEqual(self.kinds(), ["wan_uplink_down", "wan_uplink_up"])

    def test_a_check_by_hand_during_the_one_by_the_clock(self) -> None:
        self.down = {"192.0.2.1"}
        self.check()
        with mock.patch.object(lannoc_multi_wan, "_tcp_probe_once", lambda *a: time.sleep(0.05)):
            jobs = [threading.Thread(target=self.by_hand), threading.Thread(target=self.check), threading.Thread(target=self.by_hand)]
            for j in jobs:
                j.start()
                time.sleep(0.02)
            for j in jobs:
                j.join()
        self.assertEqual(self.saved["multiWan"]["isps"][0]["checks"], 4)
        self.assertIn("Fibre", [a[2] for a in self.alerts])

    def test_an_outage_while_the_clocks_go_back(self) -> None:
        times = iter(["2026-10-25T03:58:00+03:00", "2026-10-25T03:59:00+03:00", "2026-10-25T03:00:00+02:00", "2026-10-25T03:01:00+02:00"])
        with mock.patch.object(lannoc_multi_wan, "_now_iso_wan", lambda: next(times)):
            self.check(), self.check()
            self.down = {"192.0.2.1"}
            self.check(), self.check()
        self.assertEqual((self.kinds(), self.saved["multiWan"]["isps"][0]["checks"]), (["wan_uplink_down"], 4))

    def test_many_dead_lines_are_checked_at_the_same_time(self) -> None:
        cfg = {"isps": [{"id": f"x{i}", "name": f"X{i}", "probeHost": f"192.0.2.{i}", "probePort": 443} for i in range(10)]}
        t0 = time.monotonic()
        with mock.patch.object(lannoc_multi_wan, "_tcp_probe_once", lambda *a: time.sleep(0.1)):
            res = lannoc_multi_wan.probe_multi_wan(cfg)
        self.assertLess(time.monotonic() - t0, 1.5)
        self.assertEqual([x["id"] for x in res["isps"]], [f"x{i}" for i in range(10)])

    def test_no_alerts_when_switched_off(self) -> None:
        lannoc_multi_wan.save_multi_wan_config(self.saved, {"failoverAlert": False})
        self.down = {"192.0.2.1"}
        self.check(), self.check()
        self.assertEqual(self.alerts, [])

    def test_quiet_checks_stay_in_memory(self) -> None:
        self.check()
        saves = []
        lannoc_multi_wan.run_multi_wan_check(self.saved, saves.append, always_save=False)
        self.assertEqual((saves, lannoc_multi_wan.current_multi_wan(self.saved)["isps"][0]["checks"], self.saved["multiWan"]["isps"][0]["checks"]), ([], 2, 1))

    def test_an_edit_keeps_the_right_results(self) -> None:
        self.check()
        rows = [{"id": self.b, "name": "5G new", "role": "backup", "probeHost": "192.0.2.2"}, {"name": "Third", "probeHost": "192.0.2.3"},
                {"id": self.a, "name": "Fibre", "role": "primary", "probeHost": "192.0.2.9"}]
        out = lannoc_multi_wan.save_multi_wan_config(self.saved, {"isps": rows})["isps"]
        self.assertEqual([x["checks"] for x in out], [1, None, None])  # the new line and the new address start over
        self.assertEqual(len({x["id"] for x in out}), 3)
        self.assertEqual([x["checks"] for x in lannoc_multi_wan.current_multi_wan(self.saved)["isps"]], [1, None, None])

    def test_a_refused_port_is_an_answer(self) -> None:
        mock.patch.stopall()
        with mock.patch.object(lannoc_multi_wan.socket, "create_connection", side_effect=ConnectionRefusedError):
            self.assertIsNotNone(lannoc_multi_wan._tcp_probe_once("192.0.2.1", 443))
        with mock.patch.object(lannoc_multi_wan.socket, "create_connection", side_effect=TimeoutError):
            self.assertIsNone(lannoc_multi_wan._tcp_probe_once("192.0.2.1", 443))


class IspEvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_isp_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def probe(self, out: str) -> dict:
        with mock.patch.object(lannoc_isp_evidence.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, out, "")):
            return lannoc_isp_evidence.capture_isp_evidence_probe(self.d)

    def test_a_gateway_that_drops_the_port_still_answers_ping(self) -> None:
        cfg = {"isps": [{"id": "a", "name": "A", "probeHost": "192.0.2.1", "probePort": 443}]}
        for out, up in ((LINUX, True), (WIN_UNREACHABLE, False)):
            with mock.patch.object(lannoc_multi_wan, "_tcp_probe_once", return_value=None), \
                    mock.patch.object(lannoc_isp_evidence.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, out, "")):
                self.assertIs(lannoc_multi_wan.probe_multi_wan(cfg)["isps"][0]["online"], up)

    def test_ping_in_other_languages(self) -> None:
        self.assertEqual(lannoc_isp_evidence.parse_ping(WIN_FI, "1.1.1.1"), (True, 0.0, 13.0))
        self.assertEqual(lannoc_isp_evidence.parse_ping(LINUX, "1.1.1.1"), (True, 50.0, 9.8))
        self.assertEqual(lannoc_isp_evidence.parse_ping(WIN_V6, "2001:db8::1"), (True, 0.0, 2.0))
        self.assertEqual(lannoc_isp_evidence.parse_ping(WIN_UNREACHABLE, "192.0.2.9"), (False, 100.0, None))

    def test_no_samples_is_no_uptime(self) -> None:
        res = lannoc_isp_evidence.get_isp_sla_config(self.d)
        self.assertEqual((res["summary"]["uptimePct"], res["summary"]["slaMet"], res["config"]["ispName"], res["config"]["contractDownMbps"]), (None, None, "", None))
        page = lannoc_isp_evidence.build_isp_evidence_pack_html(self.d, {})
        self.assertNotIn("LAN NOC", page)
        self.assertNotIn("100", page.split("<div class=\"grid\">")[1].split("Contracted")[0])

    def test_samples_contract_and_report(self) -> None:
        lannoc_isp_evidence.save_isp_sla_config(self.d, {"ispName": "=Syn<b>", "contractDownMbps": 200, "contractUpMbps": 100, "slaTargetPct": 99, "opticalDbm": "-19.5"})
        self.probe(LINUX)
        res = self.probe(WIN_UNREACHABLE)
        self.assertEqual((res["summary"]["uptimePct"], res["summary"]["slaMet"], res["summary"]["outageSamples"], res["probe"]["latencyMs"]), (50.0, False, 1, None))
        speed.run_speedtest(self.d, probe_fn=lambda: {"ok": True, "down_mbps": 50.0, "up_mbps": 100.0, "idle_ms": 8.0}, saved_settings={})
        page = lannoc_isp_evidence.build_isp_evidence_pack_html(self.d, {})
        self.assertIn("50.0 Mbps (25%)", page)
        self.assertIn("=Syn&lt;b&gt;", page)
        rows = lannoc_isp_evidence.build_isp_evidence_pack_csv(self.d).decode("utf-8").splitlines()
        self.assertEqual((len(rows), "'=Syn" in rows[1], ",-19.5," in rows[1]), (3, True, True), rows)

    def test_every_time_in_the_report_is_utc(self) -> None:
        speed.record_samples(self.d, [{"ts": "2026-12-05T10:00:00+05:00", "down_mbps": 50.0, "up_mbps": 10.0, "idle_ms": 8.0}], "syn")
        self.assertIn("<td>2026-12-05 05:00</td>", lannoc_isp_evidence.build_isp_evidence_pack_html(self.d, {}))

    def test_a_long_list_says_that_it_is_cut(self) -> None:
        bad = [{"ts": f"2026-12-01T{i // 60:02d}:{i % 60:02d}:00Z", "target": "192.0.2.1", "ok": False, "lossPct": 100.0} for i in range(205)]
        for n, said in ((205, True), (200, False)):
            lannoc_isp_evidence._isp_sla_file(self.d).write_text(json.dumps({"probes": bad[:n]}), encoding="utf-8")
            self.assertEqual("The newest 200 of 205 outage samples" in lannoc_isp_evidence.build_isp_evidence_pack_html(self.d, {}), said)

    def test_old_made_up_defaults_are_dropped(self) -> None:
        lannoc_isp_evidence.write_json(lannoc_isp_evidence._isp_sla_file(self.d), {"ispName": "Primary Fiber / Cable ISP", "contractDownMbps": 1000, "contractUpMbps": 500, "probes": []})
        cfg = lannoc_isp_evidence.get_isp_sla_config(self.d)["config"]
        self.assertEqual((cfg["ispName"], cfg["contractDownMbps"]), ("", None))


if __name__ == "__main__":
    unittest.main()
