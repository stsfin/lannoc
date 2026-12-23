"""Made-up Nokia devices on a real Z9 server: SR Linux (JSON-RPC), NSP (RESTCONF) and SR OS (SNMP) that refuse, stop in the
middle or do not answer. Every name and address is made up."""
from __future__ import annotations

from unittest import mock

import _paths  # noqa: F401
import nokia_client
import nokia_sros_mib as nk
import snmp_client
from http_recorder import Recorder
from lannoc_common import KeyedError
from live_server import LiveServerCase
from nokia_client import NokiaConfig, NokiaSwitchClient
from test_nokia_sros import FakeAgent, T, build_mib

SAVED = {"neId": "pe1", "name": "pe1", "model": "7750 SR-1", "portsTotal": 9, "portsUp": 3}


class NokiaAnswerTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "pe1", "label": "pe1", "category": "router", "ips": ["127.0.0.1"], "online": True, "nokia": dict(SAVED)}]})
        self.sm._update_settings_under_lock(lambda cur: cur.pop("nokia", None))
        nk.state_path(self.d).unlink(missing_ok=True)

    def device(self, answer) -> Recorder:
        rec = Recorder(answer)
        self.addCleanup(rec.close)
        return rec

    def agent(self, mib=None) -> FakeAgent:
        a = FakeAgent(build_mib() if mib is None else mib)
        self.addCleanup(a.close)
        return a

    def save(self, **kw) -> None:
        self.assertEqual(self.call("POST", "/api/v24/nokia/save", {"enabled": True, "host": "127.0.0.1", "https": False, "username": "syn", "password": "syn-pw", **kw})[0], 200)

    def client(self, mode: str, port: int, **kw) -> NokiaSwitchClient:
        return NokiaSwitchClient(NokiaConfig(**{"enabled": True, "mode": mode, "host": "127.0.0.1", "port": port, "https": False, "username": "syn", "password": "syn-pw", "timeout": 2, **kw}))

    def node(self) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == "pe1")

    # --- SR Linux and NSP -----------------------------------------------------------------------------------------
    def srl(self, name=lambda: (200, {"result": ["leaf1"]})) -> Recorder:
        def answer(method, path, body):
            asked = [c["path"] for c in body["params"]["commands"]]
            if "/interface[name=*]" in asked:
                faces = [{"name": n, "oper-state": "up"} for n in ("ethernet-1/1", "ethernet-1/2", "mgmt0", "system0", "irb0", "lag1", "lo0")]
                return 200, {"result": [{"version": "v24.3.1"}, {"srl_nokia-interfaces:interface": faces}]}
            return name() if "name" in asked[0] else (200, {"result": [{"type": "7220 IXR-D2L"}]})
        return self.device(answer)

    def test_srlinux_says_who_it_is_and_counts_its_real_ports(self) -> None:
        el = self.client("srlinux", self.srl().port).fetch_snapshot()["elements"][0]
        self.assertEqual((el["name"], el["model"], el["version"], el["portsTotal"]), ("leaf1", "Nokia 7220 IXR-D2L", "v24.3.1", 3))
        el = self.client("srlinux", self.srl(lambda: (200, {"error": {"code": -1, "message": "no such path"}})).port).fetch_snapshot()["elements"][0]
        self.assertEqual((el["name"], el["portsTotal"]), ("127.0.0.1", 3), "without its name the rest is still there")

    def test_an_error_inside_a_good_answer(self) -> None:
        self.save(mode="srlinux", port=self.device(lambda m, p, b: (200, {"jsonrpc": "2.0", "error": {"code": -1, "message": "syn refused"}})).port)
        st, res = self.call("POST", "/api/v24/nokia/test", {})
        self.assertEqual((st, res.get("error_key"), (res.get("error_params") or {}).get("detail")), (400, "errDeviceSaid", "syn refused"), res)

    def test_nsp_asks_the_other_address_only_when_the_first_is_missing(self) -> None:
        for status, tried in ((404, 2), (500, 1)):
            rec = self.device(lambda m, p, b: (200, {"access_token": "syn"}) if "token" in p else (status, {}) if "equipment" in p else (200, {"managed-element": [{"name": "syn", "ne-id": "192.0.2.9"}]}))
            try:
                el = self.client("nsp", rec.port).fetch_snapshot()["elements"][0]
                self.assertIsNone(el["online"], "it did not say")
            except KeyedError as exc:
                self.assertEqual((status, exc.key), (500, "errServiceAnswer"))
            self.assertEqual(len([c for c in rec.calls if "restconf" in c[1]]), tried)

    def test_secrets_stay_with_their_server(self) -> None:
        good, other = self.srl(), self.srl()
        self.save(mode="srlinux", port=good.port)
        for what in ("test", "sync"):
            st, res = self.call("POST", f"/api/v24/nokia/{what}", {"port": other.port})
            self.assertEqual((st, res.get("error_key"), other.calls), (400, "errSecretNewAddress", []))
        self.assertEqual(self.call("POST", "/api/v24/nokia/test", {"port": good.port})[0], 200)
        self.save(mode="sros", port=1161, community="syn-comm", host="192.0.2.1, 192.0.2.2")
        cfg = nokia_client.typed_config(self.sm._read_settings_file()["nokia"], {"host": "192.0.2.2"})
        self.assertEqual(cfg.community, "syn-comm", "one of the saved ones")
        with self.assertRaises(KeyedError):
            nokia_client.typed_config(self.sm._read_settings_file()["nokia"], {"host": "192.0.2.2, 192.0.2.3"})

    def test_a_password_replaces_a_saved_token(self) -> None:
        self.save(mode="nsp", password="", bearerToken="syn-token")
        self.save(mode="nsp", password="syn-pw")
        cfg = self.call("GET", "/api/v24/nokia")[1]["config"]
        self.assertEqual((cfg["hasToken"], cfg["hasPassword"]), (False, True), "the token would always win")

    # --- SR OS ----------------------------------------------------------------------------------------------------
    def test_a_silent_device_keeps_what_is_known(self) -> None:
        a = self.agent()
        a.close()
        self.save(mode="sros", port=a.port, community="syn")
        st, res = self.call("POST", "/api/v24/nokia/sync", {"importUnmatched": True})
        self.assertEqual((st, res["errorList"][0]["error_key"]), (400, "snmpErrNoAnswer"), res)
        self.assertEqual((self.node()["nokia"], self.node()["online"], len(self.sm.load_topology()["nodes"])), (SAVED, True, 1))

        def answer(mode, host, **kw):
            raise TimeoutError("timed out")
        with mock.patch.object(NokiaSwitchClient, "_poll_sros_host", lambda c, h: {"ip": h, "error": "x", "error_key": "snmpErrNoAnswer"} if h == "127.0.0.1" else
                               {"id": "pe2", "name": "pe2", "ip": h, "model": "Nokia 7750 SR", "online": True}):
            self.save(mode="sros", host="127.0.0.1, 192.0.2.7", port=1161)
            st, res = self.call("POST", "/api/v24/nokia/sync", {"importUnmatched": True})
        self.assertEqual((st, res["imported"], len(res["snapshot"]["errors"])), (200, 1, 1), res)
        self.assertEqual({k: self.node()["nokia"].get(k) for k in SAVED}, SAVED)
        self.assertEqual(self.node()["nokia"]["error"], "x")

    def test_a_table_that_stops_is_not_empty(self) -> None:
        a = self.agent()
        self.save(mode="sros", port=a.port, community="syn")
        self.assertEqual(self.call("POST", "/api/v24/nokia/sync", {})[0], 200)
        real = snmp_client.snmp_bulk_walk

        def walk(host, oid, **kw):
            if oid.startswith(nk.SVC_BASE) or oid.startswith(f"{T}.6.1.1."):  # services and LSPs
                raise TimeoutError("timed out")
            return real(host, oid, **kw)
        with mock.patch.object(snmp_client, "snmp_bulk_walk", walk):
            st, res = self.call("POST", "/api/v24/nokia/sync", {})
        self.assertEqual((st, res["srosChanges"]), (200, 0), "nothing is gone or down")
        host = self.call("GET", "/api/v24/nokia/services")[1]["hosts"]["127.0.0.1"]
        self.assertEqual((len(host["services"]), len(host["lsps"]), host["counts"]["services"], host["failed"]), (1, 1, 1, ["lsps", "services"]))
        self.assertEqual(self.node()["nokia"]["sros"]["services"], 1)

    def test_a_failed_poll_is_seen_and_a_removed_device_goes(self) -> None:
        a = self.agent()
        self.save(mode="sros", port=a.port, community="syn")
        settings = self.sm._read_settings_file()
        poll = lambda: nokia_client.record_sros(self.d, settings, NokiaSwitchClient(nokia_client.config_from(settings["nokia"])).fetch_sros_services(), print)
        poll()
        a.close()
        self.assertEqual(poll(), 0)
        host = self.call("GET", "/api/v24/nokia/services")[1]["hosts"]["127.0.0.1"]
        self.assertEqual((host["error_key"], len(host["services"])), ("snmpErrNoAnswer", 1), "the last known state, and that it is old")
        self.save(mode="sros", host="192.0.2.8", port=1161)
        self.assertEqual(self.call("GET", "/api/v24/nokia/services")[1]["hosts"], {})


if __name__ == "__main__":
    import unittest
    unittest.main()
