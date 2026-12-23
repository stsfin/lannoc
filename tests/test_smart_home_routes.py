"""Batch 24: the smart-home hub routes (lannoc_smart_home_routes) through the router, with synthetic hubs. Pairing goes
out to the hub and its secret comes back into Settings; a sync brings the hub's devices in and onto the map (with the real
apply_* functions), and clearing takes them off again. Only the hub clients are synthetic."""
import _paths  # noqa: F401
import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import lannoc_router
import lannoc_smart_home_routes

DEVICES = [
    {"id": "syn-lamp-1", "name": "Synthetic lamp", "type": "light", "deviceType": "light", "reachable": True},
    {"id": "syn-sensor-1", "name": "Synthetic sensor", "type": "sensor", "deviceType": "motionSensor", "reachable": False},
]


class FakeHub:
    """A DIRIGERA hub or Hue Bridge: kind decides the name of its secret."""

    def __init__(self, kind):
        self.kind = kind
        self.cfg = SimpleNamespace(enabled=False, host="", port=8443 if kind == "dirigera" else 443, token="", app_key="",
                                   sync_to_map=True, auto_sync_on_scan=False)
        self.calls = []
        self.fail = None

    @property
    def is_configured(self):
        return bool(self.cfg.host and (self.cfg.token or self.cfg.app_key))

    def fetch_snapshot(self, **over):
        self.calls.append(("fetch", over))
        if self.fail:
            raise RuntimeError(self.fail)
        return {"hub": {"name": f"Synthetic {self.kind} hub", "firmwareVersion": "9.9"}, "devices": copy.deepcopy(DEVICES),
                "totalDevices": 2, "reachableDevices": 1, "lowBatteryCount": 0}

    def start_pairing(self, host, port):
        self.calls.append(("start", host, port))
        return {"ok": True, "host": host, "port": int(port), "pressButton": True}

    def complete_pairing(self, client_name):
        self.calls.append(("complete", client_name))
        return {"host": "192.0.2.10", "port": 8443, "token": "syn-dirigera-token"}

    def pair(self, host, port, app_name):
        self.calls.append(("pair", host, port, app_name))
        return {"host": host, "port": int(port), "appKey": "syn-hue-key"}


class FakeHomey:
    def __init__(self):
        self.cfg = SimpleNamespace(enabled=True, host="192.0.2.30", port=80, https=False, verify_ssl=True, token="syn-homey",
                                   sync_to_map=True, auto_sync_on_scan=False)
        self.is_configured = True
        self.overrides = None

    def fetch_snapshot(self, **over):
        self.overrides = over
        return {"name": "Synthetic Homey", "model": "Homey Pro", "deviceCount": 1, "reachableCount": 1,
                "devices": [{"id": "syn-homey-dev", "name": "Synthetic plug", "class": "socket", "available": True}]}


class FakeHa:
    def __init__(self):
        self.cfg = SimpleNamespace(enabled=True, host="192.0.2.40", port=8123, https=False, verify_ssl=False, auto_on_scan=True, token="syn-ha")
        self.published = None
        self.fail = None

    def test_connection(self):
        if self.fail:
            raise RuntimeError(self.fail)
        return {"ok": True, "locationName": "Synthetic home", "version": "2026.12", "climateCount": 1}

    def fetch_climate_devices(self):
        if self.fail:
            raise RuntimeError(self.fail)
        return [{"entityId": "climate.syn_living", "label": "Synthetic thermostat", "online": True, "currentTemp": 21.5,
                 "targetTemp": 22, "state": "heat", "hvacAction": "heating"}]

    def publish_lanmap_sensors(self, topo):
        self.published = topo
        return {"ok": True, "published": len(topo.get("nodes") or [])}


class FakeHttp:
    def __init__(self, body):
        self.sent = []
        self._body = body
        self.headers = {}

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        return self._body


class SmartHomeRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b24_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        # devices go onto the map under their hub's node, found by the hub's address
        self.topo = {"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "router", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.1"]},
            {"id": "syn-dirigera-hub", "label": "IKEA DIRIGERA", "category": "iot", "ips": ["192.0.2.10"]},
            {"id": "syn-hue-bridge", "label": "Philips Hue Bridge", "category": "iot", "ips": ["192.0.2.20"]}]}
        self.saved_topo = 0
        self.settings = {}
        self.alerts, self.paged = [], []
        self.alert_cfg = {}
        self.history = mock.Mock()
        self.hubs = {"dirigera": FakeHub("dirigera"), "hue": FakeHub("hue")}
        self.status = {k: {} for k in ("dirigera", "hue", "homey", "ha")}
        self.homey, self.ha = FakeHomey(), FakeHa()
        self.logs = []

        def save_settings(mut):
            res = mut(self.settings)
            for kind, secret in (("dirigera", "token"), ("hue", "app_key")):  # what applying the settings does to the clients
                sa = self.settings.get(kind) or {}
                if sa:
                    self.hubs[kind].cfg.host, self.hubs[kind].cfg.enabled = sa["host"], sa["enabled"]
                    setattr(self.hubs[kind].cfg, secret, sa.get("token" if kind == "dirigera" else "appKey"))
            return res

        def record(kind):
            return lambda snap, now: self.status[kind].update({"connected": True, "lastSyncAt": now, "hubName": snap["hub"]["name"],
                                                               "totalDevices": snap["totalDevices"], "reachableDevices": snap["reachableDevices"]})

        def save_topology(t):
            self.saved_topo += 1
            self.topo = copy.deepcopy(t)

        runtime = {
            "dirigera": self.hubs["dirigera"], "dirigera_status": self.status["dirigera"], "record_dirigera": record("dirigera"),
            "hue": self.hubs["hue"], "hue_status": self.status["hue"], "record_hue": record("hue"),
            "homey": self.homey, "homey_status": self.status["homey"],
            "ha": self.ha, "ha_status": self.status["ha"], "ha_settings": lambda: {"host": self.ha.cfg.host, "hasToken": True},
            "save_settings": save_settings, "history": self.history, "alert_settings": lambda: self.alert_cfg,
            "notify_alert": lambda *a: self.alerts.append(a), "page_alert": lambda *a: self.paged.append(a), "log": self.logs.append,
        }
        self.router = lannoc_router.Router(data_dir=lambda: self.dir, module_enabled=lambda d, key: True, services={
            "smart_home": lambda: runtime,
            "scan_lock": lambda: threading.Lock(),
            "load_topology": lambda: copy.deepcopy(self.topo),
            "save_topology": lambda: save_topology,
            "topology_path": lambda: self.dir / "topology.json",
            "read_settings": lambda: self.settings,
        })
        self.router.add(lannoc_smart_home_routes)

    def call(self, method, path, body=None):
        http = FakeHttp(body)
        self.assertTrue(self.router.dispatch(http, method, path, {}), path)
        return http.sent[-1]

    def test_route_table(self):
        self.assertEqual(len(lannoc_smart_home_routes.ROUTES), 21)
        self.assertEqual({r[3] for r in lannoc_smart_home_routes.ROUTES}, {"iot"})

    def test_dirigera_pairing_out_and_secret_in(self):
        st, res = self.call("POST", "/api/dirigera/pair/start", {"host": "192.0.2.10", "port": 8443})
        self.assertEqual((st, self.hubs["dirigera"].calls[-1]), (200, ("start", "192.0.2.10", 8443)))
        st, res = self.call("POST", "/api/dirigera/pair/complete", {"name": "Synthetic Z9"})
        self.assertEqual(st, 200, res)
        self.assertEqual((res["hubName"], res["totalDevices"], res["hasToken"]), ("Synthetic dirigera hub", 2, True))
        self.assertEqual(self.settings["dirigera"], {"host": "192.0.2.10", "port": 8443, "token": "syn-dirigera-token", "enabled": True,
                                                     "syncToMap": True, "autoSyncOnScan": False})
        st, res = self.call("GET", "/api/dirigera/status")
        self.assertEqual((res["configured"], res["hasToken"], res["connected"], res["hubName"]), (True, True, True, "Synthetic dirigera hub"))
        self.assertNotIn("syn-dirigera-token", json.dumps(res))

    def test_dirigera_sync_in_and_clear(self):
        st, res = self.call("POST", "/api/dirigera/sync", {})
        self.assertEqual((st, res["configured"]), (400, False))
        self.assertEqual(res["error_key"], "shErrSetup")
        self.call("POST", "/api/dirigera/pair/complete", {})
        (self.dir / "baseline.json").write_text(json.dumps({"nodes": [{"id": "syn-gone"}], "links": []}), encoding="utf-8")
        self.alert_cfg["onBaselineDrift"] = True
        st, res = self.call("POST", "/api/dirigera/sync", {})
        self.assertEqual((st, res["totalDevices"], res["reachableDevices"], res["version"]), (200, 2, 1, 2), res)
        labels = {n.get("label") for n in self.topo["nodes"]}
        self.assertTrue({"Synthetic lamp", "Synthetic sensor"} <= labels, labels)
        self.assertEqual(self.saved_topo, 1)
        self.assertEqual([a[0] for a in self.alerts], ["baseline_drift"])
        self.assertTrue(any("DIRIGERA sync v2" in m for m in self.logs))
        st, res = self.call("POST", "/api/dirigera/clear-nodes")
        self.assertEqual(st, 200)
        self.assertGreater(res["removedCount"], 0)
        self.assertEqual((res["syncOff"], self.settings["dirigera"]["syncToMap"]), (True, False), "or the next scan puts them back")
        self.assertNotIn("Synthetic lamp", {n.get("label") for n in self.topo["nodes"]})

    def test_dirigera_test_uses_the_overrides_and_bad_bodies_are_refused(self):
        st, res = self.call("POST", "/api/dirigera/test", {"dirigera": {"host": "192.0.2.11", "port": 8443, "token": "syn-other"}})
        self.assertEqual((st, res["model"]), (200, "DIRIGERA Hub for smart products"))
        self.assertEqual(self.hubs["dirigera"].calls[-1], ("fetch", {"host_override": "192.0.2.11", "port_override": 8443, "token_override": "syn-other"}))
        self.assertEqual(self.status["dirigera"], {})  # not the configured hub: its status is left alone
        self.assertEqual(self.call("POST", "/api/dirigera/test", ["not", "an", "object"]), (400, {"ok": False, "error": "Invalid JSON body"}))
        self.hubs["dirigera"].fail = "Synthetic hub offline"
        self.assertEqual(self.call("POST", "/api/dirigera/test", {}), (400, {"ok": False, "error": "Synthetic hub offline"}))

    def test_hue_pair_sync_and_discover(self):
        st, res = self.call("POST", "/api/hue/pair", {"host": "192.0.2.20", "port": 443})
        self.assertEqual((st, res["hasAppKey"]), (200, True), res)
        self.assertEqual(self.settings["hue"]["appKey"], "syn-hue-key")
        self.alert_cfg["onBaselineDrift"] = True
        (self.dir / "baseline.json").write_text(json.dumps({"nodes": [{"id": "syn-gone"}], "links": []}), encoding="utf-8")
        st, res = self.call("POST", "/api/hue/sync", {"syncToMap": True})
        self.assertEqual((st, res["totalDevices"]), (200, 2), res)
        self.assertEqual([a[0] for a in self.alerts], ["baseline_drift"])
        self.alerts.clear()
        next(n for n in self.topo["nodes"] if n["label"] == "Synthetic lamp")["critical"] = True
        # the lamp goes offline: the next sync records it in the history
        offline = [dict(DEVICES[0], reachable=False), DEVICES[1]]
        with mock.patch(__name__ + ".DEVICES", offline):
            self.assertEqual(self.call("POST", "/api/hue/sync", {})[0], 200)
        ev = [c.args for c in self.history.add_event.call_args_list]
        self.assertEqual([(a[0], a[2], a[3]) for a in ev], [("offline", "Synthetic lamp", "Unreachable (Philips Hue)")])
        self.history.flush.assert_called_once()
        self.assertIn(("critical_offline", "Synthetic lamp"), [(a[0], a[2]) for a in self.alerts], "the next scan sees no change any more")
        self.assertEqual(self.paged, [("critical_offline", "Synthetic lamp")])
        with mock.patch.object(lannoc_smart_home_routes, "discover_hue_bridges", return_value=[]), \
                mock.patch.object(lannoc_smart_home_routes, "discover_ssdp_services", return_value=[
                    {"server": "Linux/3.14 UPnP/1.0 IpBridge/1.60", "ip": "192.0.2.21"}, {"server": "Synthetic TV", "ip": "192.0.2.99"}]):
            self.assertEqual(self.call("POST", "/api/hue/discover"), (200, {"ok": True, "bridges": [{"id": "", "host": "192.0.2.21", "port": 443}]}))

    def test_homey_sync_and_clear(self):
        st, res = self.call("POST", "/api/homey/test", {"homey": {"host": "192.0.2.31", "token": "syn-t", "https": True}})
        self.assertEqual((st, self.homey.overrides["host_override"], self.homey.overrides["https_override"]), (200, "192.0.2.31", True))
        st, res = self.call("POST", "/api/homey/sync")
        self.assertEqual((st, res["version"], self.status["homey"]["deviceCount"]), (200, 2, 1), res)
        self.assertTrue(any(n.get("homeyId") for n in self.topo["nodes"]), self.topo["nodes"])
        st, res = self.call("POST", "/api/homey/clear-nodes")
        self.assertEqual((st, res["version"], res["removedCount"], res["syncOff"]), (200, 3, 1, True))
        self.homey.cfg.sync_to_map = False
        st, res = self.call("POST", "/api/homey/clear-nodes")
        self.assertEqual((st, res["removedCount"], res["syncOff"], self.saved_topo), (200, 0, False, 2), "nothing to remove, nothing to save")
        self.homey.is_configured = False
        self.assertEqual(self.call("POST", "/api/homey/sync")[0], 400)

    def test_home_assistant_both_ways(self):
        st, res = self.call("POST", "/api/ha/test", {})
        self.assertEqual((st, self.status["ha"]["locationName"]), (200, "Synthetic home"))
        st, res = self.call("POST", "/api/ha/test", {"host": "http://192.0.2.41"})
        self.assertEqual((st, res["error_key"]), (400, "shErrHost"))
        with mock.patch.object(lannoc_smart_home_routes, "HomeAssistantClient", side_effect=RuntimeError("syn")):
            self.call("POST", "/api/ha/test", {"host": "192.0.2.41"})
            self.assertTrue(self.status["ha"]["connected"], "another address says nothing about the saved one")
            self.call("POST", "/api/ha/test", {"host": "192.0.2.40"})
            self.assertFalse(self.status["ha"]["connected"])
        st, res = self.call("POST", "/api/ha/sync")
        self.assertEqual((st, res["summary"]["added"]), (200, 1), res)
        self.assertIn("climate.syn_living", [n.get("haEntityId") for n in self.topo["nodes"]])
        st, res = self.call("POST", "/api/ha/publish-sensors")
        self.assertEqual((st, res["ok"]), (200, True))
        self.assertIn("climate.syn_living", json.dumps(self.ha.published))
        self.assertEqual(self.call("GET", "/api/ha/status"), (200, {"ok": True, "homeAssistant": {"host": "192.0.2.40", "hasToken": True}}))
        st, res = self.call("POST", "/api/ha/clear-nodes")
        self.assertEqual((st, res["removedCount"]), (200, 1))
        self.ha.fail = "Synthetic HA down"
        self.assertEqual(self.call("POST", "/api/ha/sync"), (400, {"ok": False, "error": "Synthetic HA down"}))
        self.assertEqual((self.status["ha"]["connected"], self.status["ha"]["lastError"]), (False, "Synthetic HA down"))


if __name__ == "__main__":
    unittest.main()
