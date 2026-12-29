"""Packet storms read from a switch over SNMP, and its port shut after an approval. The switch is made up, and answers real SNMP packets."""
from __future__ import annotations

import json
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from live_server import LiveServerCase

import z9_packet_storm as storms
import z9_storm_watch as watch
from test_snmp_ports_and_ups import C32, C64, IF, IFX, TEXT, Device

V = "/api/v60/packet-storm/"
INT = 0x02


def switch() -> Device:
    rows: dict = {}
    for i, name, kind in ((1, "Gi0/1", 6), (2, "Gi0/2", 6), (3, "Vlan1", 53)):
        rows |= {f"{IF}2.{i}": (TEXT, f"Port {name}".encode()), f"{IF}3.{i}": (INT, kind), f"{IF}7.{i}": (INT, 1), f"{IFX}1.{i}": (TEXT, name.encode()),
                 f"{IFX}8.{i}": (C64, 100), f"{IFX}9.{i}": (C64, 100)}
    lldp = "1.0.8802.1.1.2.1."
    rows |= {f"{lldp}3.7.1.3.1": (TEXT, b"Gi0/1"), f"{lldp}4.1.1.9.0.1.1": (TEXT, b"syn-access-2")}
    d = Device(rows)
    d.may_write = b"syn-write"
    return d


class StormWatchTests(LiveServerCase):
    def setUp(self) -> None:
        storms._STORM_PREV.clear()
        for f in ("packet_storm_events.json", "packet_storm_watch.json", "rmm_audit.jsonl"):
            (self.d / f).unlink(missing_ok=True)
        self.sw = switch()
        self.addCleanup(self.sw.sock.close)
        snmp = self.sm._snmp_cfg
        for k, v in (("port", self.sw.port), ("timeout_sec", 0.5), ("community", "syn-read"), ("version", "v2c")):
            self.addCleanup(setattr, snmp, k, getattr(snmp, k))
            setattr(snmp, k, v)
        self.topo = {"nodes": [{"id": "s1", "label": "syn-sw", "category": "switch", "ip": "127.0.0.1"}, {"id": "p", "label": "syn-pc", "category": "client", "ip": "127.0.0.1"}]}
        self.alerts: list = []

    def round(self) -> list[dict]:
        time.sleep(0.03)
        return watch.watch_once(self.d, self.topo, self.sm._snmp_cfg, lambda *a: self.alerts.append(a))

    def flood(self, *ports: int) -> None:
        for i in ports:
            self.sw.rows[f"{IFX}9.{i}"] = (C64, self.sw.rows[f"{IFX}9.{i}"][1] + 10**6)

    def event(self) -> dict:
        return self.call("GET", V + "events")[1]["events"][0]

    def shut(self, on: bool = False, sid: str = "") -> tuple[int, dict]:
        return self.call("POST", V + "port", {"storm_id": sid or self.event()["id"], "on": on}, headers=self.confirmed())

    def confirmed(self) -> dict[str, str]:
        import z9_rmm_step_up as su
        return {"X-Z9-StepUp-Token": su.issue_step_up_token(self.d)["step_up_token"]}

    def write_community(self) -> None:
        self.assertEqual(self.call("POST", V + "watch", {"write_community": "syn-write"})[0], 200)

    def test_a_storm_is_found_once_with_its_port_and_neighbour(self) -> None:
        self.assertEqual(self.round(), [])
        self.assertEqual(self.round(), [], "quiet counters")
        self.flood(1, 3)
        self.assertEqual([s["interface"] for s in self.round()], ["Gi0/1"], "the VLAN counts the same packets and is no port")
        self.flood(1)
        self.assertEqual(self.round(), [], "still the same storm")
        ev = self.event()
        self.assertEqual((ev["device_id"], ev["host"], ev["if_index"], ev["neighbour"]), ("syn-sw", "127.0.0.1", "1", "syn-access-2"))
        self.assertEqual(len(self.alerts), 1)
        self.assertEqual(self.sw.rows[f"{IF}7.1"][1], 1, "nothing is shut without an approval")

    def test_an_older_switch_with_small_counters_and_no_bulk_questions(self) -> None:
        for i in (1, 2, 3):
            for big, small in ((8, 2), (9, 3)):
                self.sw.rows[f"{IFX}{small}.{i}"] = (C32, self.sw.rows.pop(f"{IFX}{big}.{i}")[1])
        self.sm._snmp_cfg.version = "v1"
        self.round()
        self.sw.rows[f"{IFX}3.2"] = (C32, 10**6)
        self.assertEqual([s["interface"] for s in self.round()], ["Gi0/2"])

    def test_two_switches_with_one_name_are_not_mixed_up(self) -> None:
        for n, host in ((10**9, "192.0.2.1"), (5, "192.0.2.2"), (10**9, "192.0.2.1")):
            time.sleep(0.03)
            self.assertFalse(storms.evaluate_packet_storm(self.d, "syn-sw", "1", n, 0, about={"host": host})["storm_detected"], host)

    def test_a_silent_switch_is_named(self) -> None:
        self.topo["nodes"][0]["ip"] = "127.0.0.2"
        with mock.patch.object(watch.snmp_client, "snmp_bulk_walk", side_effect=TimeoutError):
            self.assertEqual(self.round(), [])
        self.assertEqual(self.call("GET", V + "events")[1]["watch"]["last"]["silent"], ["syn-sw"])

    def test_the_port_is_shut_and_turned_on_again(self) -> None:
        self.round(), self.flood(1), self.round()
        self.assertEqual(self.shut()[1]["error_key"], "stormErrNoWrite")
        self.write_community()
        self.assertTrue(self.call("POST", V + "port", {"storm_id": self.event()["id"]})[1]["step_up_required"])
        st, res = self.shut()
        self.assertEqual((st, res.get("event", {}).get("isolation_status")), (200, "port_off"), res)
        self.assertEqual([int.from_bytes(self.sw.rows[f"{IF}7.{i}"][1], "big") if isinstance(self.sw.rows[f"{IF}7.{i}"][1], bytes) else 1 for i in (1, 2)], [2, 1])
        self.assertEqual(self.shut(on=True)[1]["event"]["isolation_status"], "port_on")
        log = (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8")
        self.assertIn("packet_storm_port_off", log)
        self.flood(1)
        self.assertEqual(len(self.round()), 1, "a storm after that is a new one")

    def test_a_port_that_cannot_be_shut_stays_as_it_is(self) -> None:
        self.round(), self.flood(1), self.round()
        self.write_community()
        sid = self.event()["id"]
        self.sw.may_write = b"another"
        self.assertEqual(self.shut()[1]["error_key"], "stormErrWrite")
        self.sw.may_write = b"syn-write"
        for oid in (f"{IFX}1.1", f"{IF}2.1"):
            self.sw.rows[oid] = (TEXT, b"Gi0/9")
        self.assertEqual(self.shut()[1]["error_key"], "stormErrMoved")
        self.assertEqual(self.sw.rows[f"{IF}7.1"][1], 1)
        self.assertEqual(self.event()["isolation_status"], "awaiting_approval")
        for n in (0, 10**6):  # sent in by another program
            time.sleep(0.03)
            res = self.call("POST", V + "evaluate", {"device_id": "syn-other", "interface": "1", "bcast_pkts": n})[1]
        self.assertEqual(self.shut(sid=res["isolation_approval_id"])[1]["error_key"], "stormErrNotRead")
        self.assertEqual(self.shut(sid="storm_none")[1]["error_key"], "stormErrStorm")
        self.assertNotEqual(sid, res["isolation_approval_id"])

    def test_the_community_that_may_write_is_never_shown(self) -> None:
        self.write_community()
        self.assertNotIn("syn-write", (self.d / "packet_storm_watch.json").read_text(encoding="utf-8"))
        st, res = self.call("POST", V + "watch", {"enabled": True, "limit_pps": 500})
        self.assertEqual((st, res["watch"]["enabled"], res["watch"]["limit_pps"], res["watch"]["can_shut"]), (200, True, 500, True))
        self.assertNotIn("syn-write", json.dumps(res) + json.dumps(self.call("GET", V + "events")[1]))
        self.assertFalse(self.call("POST", V + "watch", {"clear_write_community": True})[1]["watch"]["can_shut"])
        self.assertEqual(self.call("POST", V + "watch", {"limit_pps": 0})[0], 400)
        self.assertEqual(self.call("POST", V + "watch", {"enabled": True}, token=False)[0], 401)

    def test_switches_of_the_map(self) -> None:
        self.assertEqual(watch.switches(self.topo), [("syn-sw", "127.0.0.1")])
        self.assertEqual(watch.switches({"nodes": [{"category": "switch", "label": "x"}, None]}), [])
        self.assertEqual(watch._ask(SimpleNamespace(community="c", version="v1", port=1, timeout_sec=2))["timeout"], 2)


if __name__ == "__main__":
    unittest.main()
