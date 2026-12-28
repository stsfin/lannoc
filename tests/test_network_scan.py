"""Network scan of a server agent: who may scan, what the agent is told, and what its reports do on the map. All data is made up."""
from __future__ import annotations

import json
from unittest import mock

import live_server
import z9_honeypot_sensors as honeypot
import z9_probe_hub as hub
import z9_rmm_agent as rmm

V = "/api/v59/"
MAC = "02:00:00:00:00:{:02X}".format


class NetworkScanTests(live_server.LiveServerCase):
    def setUp(self) -> None:
        super().setUp()
        for name in ("rmm_agents.json", hub.PROBE_STORE_FILE):
            (self.d / name).unlink(missing_ok=True)

    def _server(self, name: str = "syn-srv", **more) -> tuple[str, str]:
        reg = rmm.register_rmm_agent(self.d, {"enroll_token": rmm.create_enrollment_token(self.d)["token"], "hostname": name, "os": "linux"})
        st = rmm._load_state(self.d)
        st["agents"][reg["agent_id"]].update({"ip": "192.168.7.10", "device_role": "server", "customer_id": "c1", "site": "Head Office", "features": ["network-scan"], **more})
        rmm._save_state(self.d, st)
        return reg["agent_id"], reg["agent_token"]

    def _in(self, aid: str) -> dict:
        return rmm.ingest_agent_telemetry(self.d, aid, {"cpu_pct": 1.0, "ip": "192.168.7.10", "features": rmm._load_state(self.d)["agents"][aid]["features"]})

    def _switch(self, aid: str, on: bool = True, **more) -> dict:
        return self.call("POST", V + "agent-probe/toggle", {"agent_id": aid, "enabled": on, **more})[1]

    def _report(self, token: str, *hosts: dict, **more) -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", V + "agent-probe/ingest", json.dumps({"hosts": list(hosts), "intervalSec": 900, **more}).encode(), token=False,
                              headers={"Authorization": f"Bearer {token}"})
        return st, json.loads(raw)

    def _state(self, aid: str) -> dict:
        return next(r for r in self.call("GET", V + "probe-discoveries")[1]["servers"] if r["agent_id"] == aid)

    def test_the_agent_is_told_how_often_and_where(self) -> None:
        aid, _ = self._server()
        self.assertIsNone(self._in(aid)["network_scan"])
        self.assertTrue(self._switch(aid, every_min=30, subnet_cidr="192.168.7.9/24")["ok"])
        self.assertEqual(self._in(aid)["network_scan"], {"every_min": 30, "subnet": "192.168.7.0/24", "skip": []})
        self._switch(aid, False)
        self.assertIsNone(self._in(aid)["network_scan"])
        self.assertEqual((self._state(aid)["enabled"], self._state(aid)["every_min"]), (False, 30))  # for the next time

    def test_only_a_server_that_can(self) -> None:
        for want, more in (("nscErrRole", {"device_role": "workstation"}), ("updCacheErrOld", {"features": []})):
            self.assertEqual(self._switch(self._server("syn-x", **more)[0]).get("error_key"), want)
        aid, _ = self._server()
        for minutes in (0, 4, 1441, "x", None):
            self.assertEqual(self._switch(aid, every_min=minutes).get("error_key"), "nscErrMinutes", minutes)
        for net in ("junk", "2001:db8::/64", "192.168.7.0/99"):
            self.assertEqual(self._switch(aid, subnet_cidr=net).get("error_key"), "ipamErrCidr", net)
        self.assertFalse(self._state(aid)["enabled"])
        self.assertNotIn("network_scan", self._in(self._server("syn-old", features=[])[0]))

    def test_an_old_switch_that_did_nothing_starts_no_scan(self) -> None:
        aid, token = self._server(probe_mode_enabled=True, probe_subnet_cidr="192.168.7.0/24")
        self.assertIsNone(self._in(aid)["network_scan"])
        self.assertEqual(self._report(token)[0], 409)

    def test_finds_go_to_the_map_under_the_site_of_the_server(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": []})
        aid, token = self._server()
        self._switch(aid)
        nas = {"ip": "192.168.7.20", "mac": MAC(20), "hostname": "syn-nas", "online": True, "openPorts": [22, 445]}
        self.assertEqual(self._report(token, nas, subnet="192.168.7.0/24, 192.168.107.0/24, 192.168.108.0/24")[1]["unmatched"], 1)
        row = self._state(aid)
        self.assertEqual((row["found"], row["new"], row["networks"][-16:]), (1, 1, "192.168.108.0/24"))
        [probe] = self.call("GET", "/api/v52/probe/list")[1]["probes"]
        self.assertEqual((probe["agentId"], probe["name"], probe["siteName"], probe["customerId"], probe["online"]), (aid, "syn-srv", "Head Office", "c1", True))
        self.assertEqual(self.call("POST", "/api/v52/probe/import", {"probeId": probe["id"]})[1]["imported"], 1)
        dev = next(n for n in self.sm.load_topology()["nodes"] if n["label"] == "syn-nas")
        self.assertEqual((dev["site"], dev["customerId"], dev["category"]), ("Head Office", "c1", "server"))
        # Off and on again: the same probe, so its devices are found again.
        self._switch(aid, False)
        self.assertEqual(self.call("GET", "/api/v52/probe/list")[1]["probes"], [])
        self._switch(aid)
        self.assertEqual(self._report(token, {**nas, "ip": "192.168.7.21"})[1]["matched"], 1)
        self.assertEqual(next(n for n in self.sm.load_topology()["nodes"] if n["label"] == "syn-nas")["ips"], ["192.168.7.21"])

    def test_who_may_report(self) -> None:
        aid, token = self._server()
        self.assertEqual(self._report(token)[0], 409)  # off
        self._switch(aid)
        self.assertEqual((self._report("wrong")[0], self._report(token)[0]), (401, 200))
        self.assertEqual(self.call("POST", V + "agent-probe/ingest", {"agent_id": aid, "hosts": []})[0], 401)  # a signed-in user is no agent
        self.assertIsNone(hub.authenticate_probe(self.d, "wrong"))
        rmm.revoke_rmm_agent(self.d, aid)
        self.assertEqual(self._report(token)[0], 401)
        self.assertEqual(hub.list_probes(self.d)["probes"], [])

    def test_a_scan_that_found_no_network_says_why(self) -> None:
        aid, token = self._server()
        self._switch(aid, subnet_cidr="192.168.9.0/24")
        self._report(token, subnet="192.168.9.0/24", fault="not-on-network")
        self.assertEqual(self._state(aid)["fault"], "not-on-network")
        self._report(token, subnet="192.168.7.0/24")
        self.assertEqual(self._state(aid)["fault"], "")

    def test_it_does_not_knock_on_decoy_ports_and_is_one_sensor(self) -> None:
        aid, token = self._server()
        other, _ = self._server("syn-decoy")
        self._switch(aid)
        self._report(token)
        self.assertEqual([s["id"] for s in honeypot.list_available_sensors(self.d)].count(aid), 1)
        self.assertEqual([s["kind"] for s in honeypot.list_available_sensors(self.d)], ["server", "server"])
        cfg = {"config": {"enabled": True, "sensor_ids": [other], "decoys": [{"port": 22, "enabled": True}, {"port": 445, "enabled": False}]}}
        with mock.patch.object(honeypot, "get_honeypot_config", return_value=cfg):
            self.assertEqual(self._in(aid)["network_scan"]["skip"], ["192.168.7.10:22"])

    def test_the_probe_page_leaves_the_switch_alone(self) -> None:
        aid, token = self._server()
        self._switch(aid)
        self._report(token)
        res = self.call("POST", "/api/v52/probe/revoke", {"probeId": f"probe_{aid}", "delete": True})[1]
        self.assertEqual(res.get("error_key"), "nscOwnSwitch")
        self.assertTrue(self._state(aid)["probe_id"])
