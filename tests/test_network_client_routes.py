"""Test and Sync of the network clients on a real server: Sagemcom modem, SNMP, HP iLO, MikroTik SwOS and RouterOS, Zyxel
Nebula, HP Aruba and Aruba Central. Only the connection to the device is synthetic: what the operator typed or saved goes out
to it, and what it answers is merged into the map by the real code."""
from __future__ import annotations

import copy
import unittest
from unittest import mock

from live_server import LiveServerCase

PORTS = [{"port": 1, "name": "Port1", "up": True, "speed": "1G", "sfp": False}, {"port": 2, "name": "Port2", "up": False, "speed": "", "sfp": False}]
SNAP = {
    "sagemcom": {"ok": True, "host": "192.0.2.1", "model": "F-3896", "mac": "02:00:00:00:00:01", "dsCount": 24, "usCount": 4, "firmwareVersion": "9.9"},
    "ilo": {"ok": True, "host": "192.0.2.10", "model": "Synthetic ProLiant", "iloVersion": "iLO 5", "health": "Warning", "hostName": "syn-esx", "serialNumber": "SYN1"},
    "swos": {"ok": True, "identity": "Syn CSS326", "board": "CSS326", "mac": "02:00:00:00:00:20", "version": "2.17", "ports": PORTS, "upCount": 1, "portCount": 2},
    "routeros": {"ok": True, "identity": "Syn RB5009", "board": "RB5009", "version": "7.16", "ports": PORTS, "upCount": 1, "portCount": 2},
    "nebula": {"ok": True, "deviceCount": 1, "devices": [{"name": "Syn NWA", "mac": "02:00:00:00:00:40", "model": "NWA210", "type": "AP", "ip": "192.0.2.40", "online": True}]},
    "aruba": {"ok": True, "name": "Syn 2930F", "model": "2930F", "mac": "02:00:00:00:00:50", "firmware": "16.11", "ports": PORTS, "upCount": 1, "portCount": 2},
    "aruba_central": {"ok": True, "apCount": 1, "aps": [{"name": "Syn AP-515", "mac": "02:00:00:00:00:60", "ip": "192.0.2.60", "model": "AP-515", "status": "Up"}]},
}


class NetworkClientRouteTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "gw", "label": "Synthetic modem", "category": "router", "ips": ["192.0.2.1"]},
            {"id": "srv", "label": "Synthetic server", "category": "server", "ips": ["192.0.2.10"]},
            {"id": "sw1", "label": "Synthetic switch", "category": "switch", "ips": ["192.0.2.20"]},
            {"id": "ros1", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.30"]},
            {"id": "ar1", "label": "Synthetic Aruba", "category": "switch", "ips": ["192.0.2.50"]}]})
        self.calls: dict[str, list] = {}
        self.faults: dict[str, str] = {}
        for key in SNAP:
            client = getattr(self.sm, "_" + key)
            old = copy.copy(client.cfg)
            self.addCleanup(setattr, client, "cfg", old)
            p = mock.patch.object(client, "fetch_snapshot", self.device(key))
            p.start()
            self.addCleanup(p.stop)
        for name in ("_swos_switches", "_routeros_devices", "_aruba_switches", "_snmp_cfg"):
            self.addCleanup(setattr, self.sm, name, getattr(self.sm, name))

    def device(self, key: str):
        def fetch(**kw):
            self.calls.setdefault(key, []).append(kw)
            host = str(kw.get("host") or kw.get("host_override") or "")
            if key in self.faults or host in self.faults:
                raise RuntimeError(self.faults.get(key) or self.faults[host])
            return copy.deepcopy(SNAP[key])
        return fetch

    def cfg(self, key: str, **kw) -> None:
        for k, v in kw.items():
            object.__setattr__(getattr(self.sm, "_" + key).cfg, k, v)

    def node(self, nid: str) -> dict:
        return next(n for n in self.sm.load_topology()["nodes"] if n["id"] == nid)

    def version(self) -> int:
        return self.sm.load_topology()["meta"]["version"]

    # --- one device ----------------------------------------------------------------------------------------------
    def test_not_configured_is_refused(self) -> None:
        for path, word in (("sagemcom", "not set up"), ("ilo", "not set up"), ("nebula", "not set up"), ("aruba-central", "not set up"),
                           ("swos", "switched off"), ("routeros", "switched off"), ("aruba", "switched off")):
            key = path.replace("-", "_")
            self.cfg(key, enabled=False)
            st, res = self.call("POST", f"/api/{path}/sync", {})
            self.assertEqual((st, res["ok"], word in res["error"], bool(res["error_key"])), (400, False, True, True), (path, res))
        self.assertEqual((self.calls, self.version()), ({}, 1))
        for path in ("sagemcom", "snmp", "ilo", "swos", "routeros", "nebula", "aruba", "aruba-central"):
            for what in ("test", "sync"):
                self.assertEqual(self.call("POST", f"/api/{path}/{what}", {}, token=False)[0], 401, path)

    def test_sagemcom(self) -> None:
        self.cfg("sagemcom", enabled=True, host="192.0.2.1", user="admin", password="syn-saved", port=80, https=False)
        st, res = self.call("POST", "/api/sagemcom/test", {"sagemcom": {"host": "192.0.2.2", "password": ""}})
        self.assertEqual((st, res["error_key"], self.calls), (400, "errSecretNewAddress", {}))  # the saved password stays with its modem
        st, res = self.call("POST", "/api/sagemcom/test", {"sagemcom": {"host": "192.0.2.1", "password": ""}})
        self.assertEqual((st, res["model"]), (200, "F-3896"))
        sent = self.calls["sagemcom"][-1]
        self.assertEqual((sent["host_override"], sent["user_override"], sent["password_override"]), ("192.0.2.1", "admin", "syn-saved"))
        st, res = self.call("POST", "/api/sagemcom/sync", {})
        self.assertEqual((st, res["version"], res["modemNodeId"], res["matched"]), (200, 2, "gw", 1), res)
        self.assertEqual(res["topology"]["meta"]["version"], self.version())
        self.faults["sagemcom"] = "Synthetic modem down"
        self.assertEqual(self.call("POST", "/api/sagemcom/sync", {}), (400, {"ok": False, "error": "Synthetic modem down"}))
        self.assertEqual((self.sm._last_sagemcom_status["connected"], self.sm._last_sagemcom_status["lastError"]), (False, "Synthetic modem down"))
        self.assertEqual(self.call("POST", "/api/sagemcom/test", ["x"]), (400, {"ok": False, "error": "Invalid JSON body"}))

    def test_ilo(self) -> None:
        self.cfg("ilo", enabled=True, host="192.0.2.10", user="Administrator", password="syn-saved", port=443, verify_ssl=False)
        self.assertEqual(self.call("POST", "/api/ilo/test", {"ilo": {"user": "syn-typed", "password": "syn-new"}})[0], 200)
        sent = self.calls["ilo"][-1]
        self.assertEqual((sent["host_override"], sent["user_override"], sent["password_override"]), ("192.0.2.10", "syn-typed", "syn-new"))
        st, res = self.call("POST", "/api/ilo/sync", {})
        self.assertEqual((st, res["nodeId"], res["matched"], res["imported"], res["version"]), (200, "srv", 1, 0, 2), res)
        self.assertEqual(self.sm._last_ilo_status["health"], "Warning")
        self.assertEqual(self.call("POST", "/api/ilo/test", ["x"]), (400, {"ok": False, "error": "Invalid JSON body"}))

    def test_nebula_and_aruba_central_import(self) -> None:
        self.cfg("nebula", enabled=True, api_key="syn-key", org_id="syn-org")
        self.cfg("aruba_central", enabled=True, base_url="https://central.example.com", access_token="syn-token")
        for path, count, test_body, sent in (
                ("nebula", "deviceCount", {"nebula": {"apiKey": "typed"}}, {"api_key_override": "typed", "org_id_override": "", "site_id_override": ""}),
                ("aruba-central", "apCount", {"arubaCentral": {"accessToken": "typed"}},
                 {"base_url_override": "", "access_token_override": "typed", "client_id_override": "", "client_secret_override": "", "refresh_token_override": ""})):
            key = path.replace("-", "_")
            with self.subTest(path):
                self.assertEqual(self.call("POST", f"/api/{path}/test", test_body)[0], 200)
                self.assertEqual(self.calls[key][-1], sent)
                v = self.version()
                st, res = self.call("POST", f"/api/{path}/sync", {})
                self.assertEqual((st, res["matched"], res["imported"], res["unmatched"], len(res["unmatchedSample"]), res["version"]), (200, 0, 0, 1, 1, v + 1), res)
                before = len(self.sm.load_topology()["nodes"])
                st, res = self.call("POST", f"/api/{path}/sync", {"importUnmatched": True})
                self.assertEqual((st, res["imported"], len(self.sm.load_topology()["nodes"])), (200, 1, before + 1), res)
                last = getattr(self.sm, f"_last_{key}_status")
                self.assertEqual((last["connected"], last[count]), (True, 1))
                self.faults[key] = "Synthetic cloud down"
                self.assertEqual(self.call("POST", f"/api/{path}/sync", {}), (400, {"ok": False, "error": "Synthetic cloud down"}))
                self.assertEqual((last["connected"], last["lastError"]), (False, "Synthetic cloud down"))
        self.assertIn("topologyResult", self.synced_nebula())

    def synced_nebula(self) -> dict:
        self.faults.clear()
        return self.call("POST", "/api/nebula/sync", {})[1]

    # --- lists of devices ----------------------------------------------------------------------------------------
    LISTS = {  # path: (key, list in serve_map, id field, map node, snapshot name, its host)
        "swos": ("swos", "_swos_switches", "switchId", "sw1", "192.0.2.20"),
        "routeros": ("routeros", "_routeros_devices", "deviceId", "ros1", "192.0.2.30"),
        "aruba": ("aruba", "_aruba_switches", "switchId", "ar1", "192.0.2.50"),
    }

    def device_list(self, key: str, attr: str, host: str) -> None:
        dev = {"port": 443, "https": True, "verifySsl": False, "mode": "rest", "user": "admin"}
        setattr(self.sm, attr, [{**dev, "id": "one", "name": "First", "host": host, "password": "syn-one"},
                                {**dev, "id": "two", "name": "Second", "host": "192.0.2.99", "password": "syn-two"},
                                {**dev, "id": "three", "name": "No password", "host": "192.0.2.98", "password": ""}])
        self.cfg(key, enabled=True)

    def test_saved_password_stays_with_its_device(self) -> None:
        self.cfg("ilo", enabled=True, host="192.0.2.10", user="Administrator", password="syn-saved", port=443)
        asked = [("ilo", {"ilo": {"host": "192.0.2.77"}}), ("ilo", {"ilo": {"port": 8443}})]
        for path, (key, attr, id_field, _, host) in self.LISTS.items():
            self.device_list(key, attr, host)
            asked += [(path, {key: {id_field: "one", "host": "192.0.2.77"}}), (path, {key: {id_field: "one", "port": 444}})]
        for path, body in asked:
            st, res = self.call("POST", f"/api/{path}/test", body)
            self.assertEqual((st, res["error_key"]), (400, "errSecretNewAddress"), (path, body))
        self.assertEqual(self.calls, {})

    def test_device_lists(self) -> None:
        for path, (key, attr, id_field, nid, host) in self.LISTS.items():
            with self.subTest(path):
                self.device_list(key, attr, host)
                # test: a saved device by its id, with its own password, and typed values over the saved ones
                self.assertEqual(self.call("POST", f"/api/{path}/test", {key: {id_field: "one", "user": "typed"}})[0], 200)
                sent = {k.replace("_override", ""): v for k, v in self.calls[key][-1].items()}
                self.assertEqual((sent["host"], sent["user"], sent["password"]), (host, "typed", "syn-one"))
                # one device
                self.calls[key].clear()
                v = self.version()
                st, res = self.call("POST", f"/api/{path}/sync", {id_field: "one"})
                self.assertEqual((st, res["synced"], res["matched"], res["errors"], res["version"], len(self.calls[key])), (200, 1, 1, [], v + 1, 1), res)
                self.assertTrue(self.node(nid)["online"])
                self.assertEqual(res["snapshot"]["portCount"], 2)
                # all: one answers, one does not; a MikroTik without a password is read too, as it leaves the factory without one
                self.faults["192.0.2.99"] = "Synthetic timeout"
                st, res = self.call("POST", f"/api/{path}/sync", {})
                self.assertEqual((st, res["synced"], res["errors"]), (200, 1 if key == "aruba" else 2, ["Second: Synthetic timeout"]), res)
                self.assertIs(getattr(self.sm, f"_last_{key}_status")["connected"], True)
                self.assertEqual(self.call("POST", f"/api/{path}/sync", {id_field: "nope"})[0], 400)
                # none answers: not a success, the reason is given and the map is left alone
                v = self.version()
                st, res = self.call("POST", f"/api/{path}/sync", {id_field: "two"})
                self.assertEqual((st, res), (400, {"ok": False, "error": "Second: Synthetic timeout", "errorList": [{"name": "Second", "error": "Synthetic timeout"}]}))
                self.assertEqual(self.version(), v)
                last = getattr(self.sm, f"_last_{key}_status")
                self.assertEqual((last["connected"], last["lastError"]), (False, "Second: Synthetic timeout"))
                self.faults.clear()

    def test_swos_single_switch_from_the_environment(self) -> None:
        self.sm._swos_switches = []
        self.cfg("swos", enabled=True, host="192.0.2.20", port=80, user="admin", password="syn-env")
        st, res = self.call("POST", "/api/swos/sync", {})
        self.assertEqual((st, res["synced"], self.calls["swos"][-1]["password_override"]), (200, 1, "syn-env"), res)
        self.assertEqual(self.sm._last_swos_status["board"], "CSS326")
        self.assertEqual(self.call("POST", "/api/swos/test", ["x"]), (400, {"ok": False, "error": "Invalid JSON body"}))

    # --- SNMP ----------------------------------------------------------------------------------------------------
    def test_snmp(self) -> None:
        import snmp_client
        asked = []

        def poll(host, **kw):
            asked.append((host, kw))
            if host == "192.0.2.50":
                raise RuntimeError("Synthetic SNMP timeout")
            return {"ok": True, "host": host, "sysName": "syn-snmp", "sysDescr": "Synthetic", "uptimeSec": 60, "ifUp": 1, "ifTotal": 2, "custom": []}
        self.sm._snmp_cfg = snmp_client.SnmpConfig(enabled=True, community="syn-comm", version="v2c", port=161, queries=[
            {"nodeId": "sw1", "oid": "1.3.6.1.2.1.1.3.0", "label": "Uptime"}, {"nodeId": "ar1", "oid": "1.3.6.1.2.1.1.3.0", "label": "Uptime"}])
        with mock.patch.object(self.sm, "poll_device_snmp", poll, create=True), mock.patch.object(snmp_client, "poll_device_snmp", poll):
            st, res = self.call("POST", "/api/snmp/test", {"host": "192.0.2.20", "oid": "1.3.6.1.4.1", "label": "Temp", "port": "bad"})
            self.assertEqual((st, res["sysName"]), (200, "syn-snmp"))
            host, kw = asked[-1]
            self.assertEqual((host, kw["community"], kw["port"], kw["custom_queries"][0]["label"]), ("192.0.2.20", "syn-comm", 161, "Temp"))
            asked.clear()
            st, res = self.call("POST", "/api/snmp/sync", {})
            self.assertEqual((st, res["polled"], res["errors"], res["version"]), (200, 1, ["Synthetic Aruba: Synthetic SNMP timeout"], 2), res)
            self.assertEqual(sorted(h for h, _ in asked), ["192.0.2.20", "192.0.2.50"])
            self.assertEqual(self.node("sw1")["snmp"]["sysName"], "syn-snmp")
            asked.clear()
            self.assertEqual(self.call("POST", "/api/snmp/sync", {"nodeId": "sw1"})[1]["polled"], 1)
            self.assertEqual([h for h, _ in asked], ["192.0.2.20"])
            self.assertEqual(self.sm._last_snmp_status["polledDevices"], 1)
            v = self.version()
            self.assertEqual(self.call("POST", "/api/snmp/sync", {"nodeId": "ar1"}), (400, {"ok": False, "error": "Synthetic Aruba: Synthetic SNMP timeout",
                             "errorList": [{"name": "Synthetic Aruba", "error": "Synthetic SNMP timeout"}]}))
            self.assertEqual((self.version(), self.sm._last_snmp_status["lastError"]), (v, "Synthetic Aruba: Synthetic SNMP timeout"))
            self.assertEqual(self.call("POST", "/api/snmp/test", ["x"]), (400, {"ok": False, "error": "Invalid JSON body"}))
            self.save_map({"meta": {"version": 1}, "nodes": [], "links": []})
            self.assertEqual(self.call("POST", "/api/snmp/sync", {})[1]["error_key"], "snmpErrNothing")
            self.sm._snmp_cfg.enabled = False
            self.assertEqual(self.call("POST", "/api/snmp/sync", {})[1]["error_key"], "cliErrOff")

    def test_snmp_test_of_a_saved_query_uses_its_own_community(self) -> None:
        import snmp_client
        self.sm._snmp_cfg = snmp_client.SnmpConfig(enabled=True, community="syn-comm", queries=[{"id": "q1", "host": "192.0.2.20", "oid": "1.3.6.1.4.1", "community": "syn-own"}])
        asked = []
        with mock.patch.object(snmp_client, "poll_device_snmp", lambda host, **kw: asked.append((host, kw["community"])) or {"ok": True}):
            for body in ({"host": "192.0.2.20", "queryId": "q1"}, {"host": "192.0.2.21", "queryId": "q1"}, {"host": "192.0.2.20"}):
                self.assertEqual(self.call("POST", "/api/snmp/test", {**body, "oid": "1.3.6.1.4.1"})[0], 200)
        self.assertEqual(asked, [("192.0.2.20", "syn-own"), ("192.0.2.21", "syn-comm"), ("192.0.2.20", "syn-comm")])

    # --- in the status scan --------------------------------------------------------------------------------------
    def test_what_was_typed_wrong_is_told(self) -> None:
        for section, typed, key in (
                ("snmp", {"queries": [{"id": "q1", "host": "192.0.2.20", "oid": "1.2.x"}]}, "snmpErrOid"),
                ("ilo", {"host": "192.0.2.10 x"}, "shErrHost"), ("sagemcom", {"host": "192.0.2.1/x"}, "shErrHost"),
                ("arubaCentral", {"baseUrl": "http://central.example.com"}, "haErrUrl")):
            st, res = self.call("POST", "/api/settings", {section: typed})
            self.assertEqual((st, res.get("error_key")), (400, key), f"{section}: {res}")

    def test_the_scan_reads_those_that_ask_for_it(self) -> None:
        import snmp_client
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "gw", "label": "Modem", "ips": ["192.0.2.1"], "online": False}, {"id": "srv", "label": "Server", "ips": ["192.0.2.10"], "online": False},
            {"id": "sw1", "label": "Switch", "ips": ["192.0.2.20"], "online": False}, {"id": "ros1", "label": "Router", "ips": ["192.0.2.30"], "online": True},
            {"id": "nap", "label": "Nebula AP", "ips": ["192.0.2.40"], "online": False}, {"id": "ar1", "label": "Aruba", "ips": ["192.0.2.50"], "online": False},
            {"id": "aap", "label": "Central AP", "ips": ["192.0.2.60"], "online": False}, {"id": "sn1", "label": "SNMP", "ips": ["192.0.2.70"], "online": False}]})
        self.cfg("sagemcom", enabled=True, auto_sync_on_scan=True, host="192.0.2.1", user="admin", password="p")
        self.cfg("ilo", enabled=True, auto_sync_on_scan=True, host="192.0.2.10", password="p")
        self.cfg("nebula", enabled=True, auto_sync_on_scan=True, api_key="k", org_id="o")
        self.cfg("aruba_central", enabled=True, auto_sync_on_scan=False, access_token="t")
        for key, attr, _, _, host in self.LISTS.values():
            self.device_list(key, attr, host)
            self.cfg(key, auto_sync_on_scan=True)
        self.faults.update({"192.0.2.99": "Synthetic timeout", "192.0.2.98": "Synthetic timeout", "routeros": "Synthetic router down"})
        self.sm._snmp_cfg = snmp_client.SnmpConfig(enabled=True, auto_sync_on_scan=True, queries=[{"nodeId": "sn1", "oid": "1.3.6.1.2.1.1.3.0"}])
        with mock.patch.object(snmp_client, "poll_device_snmp", lambda host, **kw: {"ok": True, "host": host, "sysName": "syn"}):
            self.sm.run_quick_scan(skip_mac_lookup=True, subnet_override="192.0.2.0/29")
        self.assertEqual({n["id"]: n["online"] for n in self.sm.load_topology()["nodes"]},
                         {"gw": True, "srv": True, "sw1": True, "ros1": False, "nap": True, "ar1": True, "aap": False, "sn1": True})
        self.assertEqual((self.node("srv")["ilo"]["health"], self.node("sn1")["snmp"]["sysName"], "arubaCentral" in self.node("aap")), ("Warning", "syn", False))
        self.assertNotIn("aruba_central", self.calls)
        self.assertTrue(self.sm._last_ilo_status["connected"])
        self.assertEqual((self.sm._last_routeros_status["connected"], self.sm._last_routeros_status["lastProblems"][0]["error"]), (False, "Synthetic router down"))

    # --- Aruba Central: the new tokens reach the settings ----------------------------------------------------------
    def test_new_tokens_of_aruba_central_are_saved(self) -> None:
        old = {"enabled": True, "baseUrl": "https://central.example.com", "clientId": "id", "clientSecret": "s", "accessToken": "a0", "refreshToken": "r0"}
        self.sm._update_settings_and_apply(lambda s: s.update(arubaCentral=dict(old)))
        self.addCleanup(self.sm._update_settings_and_apply, lambda s: s.pop("arubaCentral", None))
        self.sm._aruba_central.save_tokens("another", "a1", "r1")  # typed for a test and not saved
        self.assertEqual(self.sm._aruba_central.cfg.refresh_token, "r0")
        self.sm._aruba_central.save_tokens("r0", "a1", "r1")
        self.assertEqual((self.sm._aruba_central.cfg.access_token, self.sm._aruba_central.cfg.refresh_token, self.sm._aruba_central.cfg.client_secret), ("a1", "r1", "s"))


if __name__ == "__main__":
    unittest.main()
