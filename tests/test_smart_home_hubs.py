"""The smart-home hub clients against made-up hubs: what a hub really sends goes in, what the map, the history and Home
Assistant get comes out. The hubs are synthetic; the clients and the functions that write the map are the real ones."""
import _paths  # noqa: F401
import json
import re
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import dirigera_client
import ha_client
import homey_client
import hue_client
import lannoc_smart_home_routes as routes

NOW = "2026-12-23T12:00:00+02:00"
ROOT = Path(__file__).resolve().parent.parent


class FakeHub:
    """A hub over plain HTTP on this computer. pages: path -> answer, or (status, answer)."""

    def __init__(self, case, pages):
        self.pages, self.posted, hub = pages, {}, self

        class H(BaseHTTPRequestHandler):
            def _answer(self):
                page = hub.pages.get(urllib.parse.urlparse(self.path).path, (404, {}))
                status, data = page if isinstance(page, tuple) else (200, page)
                raw = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = _answer

            def do_POST(self):
                hub.posted[self.path] = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                hub.pages.setdefault(self.path, {})
                self._answer()

            def log_message(self, *_a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        case.addCleanup(self.srv.server_close)
        case.addCleanup(self.srv.shutdown)


def topo(*nodes):
    return {"meta": {"version": 1}, "links": [], "nodes": [
        {"id": "r", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.1"], "x": 600, "y": 200}, *nodes]}


def by(t, key, value):
    return next(n for n in t["nodes"] if n.get(key) == value)


HUE = {
    "device": [
        {"id": "br", "metadata": {"name": "Synthetic bridge"}, "product_data": {"product_archetype": "bridge_v2"}, "services": []},
        {"id": "lamp", "metadata": {"name": "Lamp"}, "product_data": {"product_archetype": "sultan_bulb"}, "services": [{"rid": "l1", "rtype": "light"}]},
        {"id": "tap", "metadata": {"name": "Tap switch"}, "product_data": {}, "services": [{"rid": "b1", "rtype": "button"}]},
    ],
    "zigbee_connectivity": [{"id": "z1", "owner": {"rid": "lamp"}, "status": "connectivity_issue"},
                            {"id": "z2", "owner": {"rid": "tap"}, "status": "unidirectional_incoming"}],
    "light": [{"id": "l1", "owner": {"rid": "lamp"}, "on": {"on": True}, "dimming": {"brightness": 80}}],
}


class HueTests(unittest.TestCase):
    def client(self, res, fail=()):
        c = hue_client.HueClient(hue_client.HueConfig(host="192.0.2.20", app_key="syn-key"))

        def answer(url, **_k):
            name = url.rsplit("/", 1)[1]
            if name in fail:
                raise RuntimeError("Philips Hue request failed: timed out")
            return 200, {"data": res[name]} if isinstance(res.get(name, []), list) else res[name]

        c._request_json = mock.Mock(side_effect=answer)
        return c

    def test_states_a_bridge_reports(self):
        d = {x["id"]: x for x in self.client(HUE).fetch_snapshot()["devices"]}
        self.assertEqual((d["lamp"]["reachable"], d["lamp"]["stateSummary"]), (False, "Unreachable"), "a lamp without power is not On")
        self.assertTrue(d["tap"]["reachable"], "a switch without a battery only sends")

    def test_what_sensors_measure(self):
        """The fields as the OpenHue description has them, with the older ones beside them."""
        kinds = {"m1": "motion", "m2": "motion", "c1": "contact", "t1": "temperature", "x1": "motion"}
        res = dict(HUE, device=[{"id": k, "metadata": {"name": k}, "product_data": {}, "services": [{"rid": "s" + k, "rtype": v}]} for k, v in kinds.items()],
                   motion=[{"owner": {"rid": "m1"}, "enabled": True, "motion": {"motion": False, "motion_valid": True, "motion_report": {"motion": True}}},
                           {"owner": {"rid": "m2"}, "enabled": True, "motion": {"motion": False, "motion_valid": True}},
                           {"owner": {"rid": "x1"}, "enabled": False, "motion": {"motion": True, "motion_valid": True}}],
                   contact=[{"owner": {"rid": "c1"}, "contact_report": {"state": "no_contact"}}],
                   temperature=[{"owner": {"rid": "t1"}, "enabled": True, "temperature": {"temperature_report": {"temperature": 21.46}}}])
        d = {x["id"]: x["stateSummary"] for x in self.client(res).fetch_snapshot()["devices"]}
        self.assertEqual(d, {"m1": "Motion", "m2": "Clear", "c1": "Open", "t1": "21.5°C", "x1": "Connected"})

    def test_half_an_answer_is_not_a_good_answer(self):
        with self.assertRaises(Exception):
            self.client(HUE, fail=("zigbee_connectivity",)).fetch_snapshot()
        with self.assertRaises(Exception):
            self.client(dict(HUE, device={"errors": ["busy"]})).fetch_snapshot()

    def test_pairing_never_settles_for_a_port_that_cannot_be_read(self):
        c = self.client({})
        c._request_json = mock.Mock(side_effect=[RuntimeError("Philips Hue request failed: timed out"), (200, [{"success": {"username": "k"}}])])
        with self.assertRaises(RuntimeError):
            c.pair("192.0.2.20", 443)

    def test_its_lamps_are_never_taken_for_the_bridge(self):
        lamp = {"id": "hue-x", "label": "Hue lamp", "category": "iot", "hueId": "gone", "hubId": "old"}
        t = topo(lamp, {"id": "nowhere", "label": "No place", "x": None, "y": None})
        hue_client.apply_hue_snapshot(t, self.client(HUE).fetch_snapshot(), NOW, host="192.0.2.20")
        self.assertNotIn("hue", by(t, "id", "hue-x"))
        self.assertEqual(by(t, "id", "smarthome-hue-bridge")["ips"], ["192.0.2.20"])


class DirigeraTests(unittest.TestCase):
    def snap(self, *devs):
        c = dirigera_client.DirigeraClient(dirigera_client.DirigeraConfig(host="192.0.2.10", token="syn"))
        c._request_json = mock.Mock(return_value=(200, list(devs)))
        return c.fetch_snapshot()

    HUB = {"id": "g", "type": "gateway", "attributes": {"customName": "Synthetic hub"}}
    LAMP = {"id": "a_1", "type": "light", "isReachable": True, "attributes": {"customName": "Lamp", "isOn": True}}

    def test_devices_show_up_when_the_hub_is_not_on_the_map_yet(self):
        t = topo()
        res = dirigera_client.apply_dirigera_snapshot(t, self.snap(self.HUB, self.LAMP), NOW, host="192.0.2.10")
        self.assertEqual(res["addedCount"], 1)
        hub = by(t, "id", res["hubNodeId"])
        self.assertEqual((hub["ips"], hub["label"]), (["192.0.2.10"], "Synthetic hub"))
        dirigera_client.apply_dirigera_snapshot(t, self.snap(self.HUB, self.LAMP), NOW, host="192.0.2.10")
        self.assertEqual(len(t["nodes"]), 3)

    PARTS = [
        {"id": "s_1", "relationId": "s", "type": "sensor", "deviceType": "occupancySensor", "isReachable": True, "room": {"name": "Hall"},
         "attributes": {"customName": "Hall sensor", "isDetected": False, "batteryPercentage": 80}},
        {"id": "s_3", "relationId": "s", "type": "sensor", "deviceType": "lightSensor", "isReachable": True, "attributes": {"customName": "", "illuminance": 12}}]

    def test_one_product_is_one_device(self):
        t = topo()
        old = [dict(p, relationId="") for p in self.PARTS]  # how earlier versions drew it: two devices
        dirigera_client.apply_dirigera_snapshot(t, self.snap(self.HUB, *old), NOW, host="192.0.2.10")
        self.assertEqual(len([n for n in t["nodes"] if n.get("dirigeraId")]), 2)
        dirigera_client.apply_dirigera_snapshot(t, self.snap(self.HUB, *self.PARTS), NOW, host="192.0.2.10")
        node, = [n for n in t["nodes"] if n.get("dirigeraId")]
        self.assertEqual((node["label"], node["dirigeraMeta"]["stateSummary"], node["batteryPct"]), ("Hall sensor", "Clear · 12 lx", 80))
        self.assertEqual([lk["to"] for lk in t["links"] if lk["to"] not in ("smarthome-dirigera-hub",)], [node["id"]])

    def test_lamps_of_one_product_stay_apart(self):
        two = [dict(self.LAMP, id=f"a_{i}", relationId="a") for i in (1, 2)]
        self.assertEqual(self.snap(self.HUB, *two)["totalDevices"], 2)

    def test_pairing_says_what_went_wrong(self):
        for code, detail, key in ((403, "Button not pressed or presence time stamp timed out.", "shErrButton"),
                                  (403, "Pairing request timed out", "shErrPairLate"), (401, "Invalid authorization code", "shErrPairLate")):
            c = dirigera_client.DirigeraClient(dirigera_client.DirigeraConfig(host="192.0.2.10"))
            c._request_json = mock.Mock(return_value=(200, {"code": "c"}))
            c.start_pairing("192.0.2.10", 8443)
            c._request_json = mock.Mock(side_effect=dirigera_client.HTTPErrorWithBody(code, "Refused", json.dumps({"error": detail})))
            with self.assertRaises(Exception) as cm:
                c.complete_pairing("Z9")
            self.assertEqual(getattr(cm.exception, "key", cm.exception), key, detail)

    def test_an_empty_list_does_not_take_every_device_offline(self):
        with self.assertRaises(Exception):
            self.snap()


HOMEY = {
    "/api/manager/system/": {"hostname": "Synthetic Homey", "homeyVersion": "12.1"},
    "/api/manager/zones/zone/": {"z": {"name": "Olohuone"}},
    "/api/manager/devices/device/": {
        "11111111-1111-4111-8111-111111111111": {"name": "Zigbee lamp", "zone": "z", "flags": ["zigbee"], "capabilitiesObj": {"onoff": {"value": True}}},
        "22222222-2222-4222-8222-222222222222": {"name": "Z-Wave lock", "flags": ["zwave", "zwaveRoot"]},
        "33333333-3333-4333-8333-333333333333": {"name": "Cloud thing", "driverId": "homey:app:com.example:x"},
    },
}


class HomeyTests(unittest.TestCase):
    def setUp(self):
        self.hub = FakeHub(self, dict(HOMEY))
        self.c = homey_client.HomeyClient(homey_client.HomeyConfig(enabled=True, host="127.0.0.1", port=self.hub.port, token="syn"))

    def test_only_what_the_homey_says(self):
        t = topo()
        res = homey_client.apply_homey_snapshot(t, self.c.fetch_snapshot(), NOW, host="192.0.2.30")
        proto = {n["label"]: n.get("protocol") for n in t["nodes"] if n.get("homeyId")}
        self.assertEqual((proto["Zigbee lamp"], proto["Z-Wave lock"]), ("zigbee", "zwave"))
        self.assertFalse(proto["Cloud thing"], "a device that is not Zigbee was shown as Zigbee")
        self.assertEqual(by(t, "id", res["hubNodeId"]).get("room") or "", "", "nobody said the Homey is in the living room")
        self.assertEqual((by(t, "label", "Zigbee lamp")["room"], by(t, "label", "Z-Wave lock")["room"]), ("Olohuone", ""))

    def test_a_removed_device_goes_offline_and_the_change_is_told(self):
        t = topo()
        homey_client.apply_homey_snapshot(t, self.c.fetch_snapshot(), NOW, host="192.0.2.30")
        devs = dict(HOMEY["/api/manager/devices/device/"])
        devs.pop("22222222-2222-4222-8222-222222222222")
        self.hub.pages["/api/manager/devices/device/"] = devs
        res = homey_client.apply_homey_snapshot(t, self.c.fetch_snapshot(), NOW, host="192.0.2.30")
        self.assertIs(by(t, "label", "Z-Wave lock")["online"], False)
        self.assertEqual([x["label"] for x in res["wentOffline"]], ["Z-Wave lock"])

    def test_the_hub_is_not_one_of_its_devices(self):
        t = topo({"id": "homey-dev", "label": "Homey Device", "homeyId": "old"}, {"id": "h", "label": "Box", "ips": ["192.0.2.30"]})
        self.assertEqual(homey_client.apply_homey_snapshot(t, self.c.fetch_snapshot(), NOW, host="192.0.2.30")["hubNodeId"], "h")

    def test_a_key_with_few_rights(self):
        self.hub.pages["/api/manager/system/"] = (403, {"error": "Missing Scopes"})
        self.assertEqual(self.c.fetch_snapshot()["deviceCount"], 3, "devices are enough")
        self.hub.pages["/api/manager/devices/device/"] = (403, {"error": "Missing Scopes"})
        with self.assertRaises(Exception) as cm:
            self.c.fetch_snapshot()
        self.assertEqual(getattr(cm.exception, "key", None), "shErrScope")

    def test_half_an_answer_and_a_bad_address(self):
        self.hub.pages["/api/manager/devices/device/"] = ["not", "devices"]
        with self.assertRaises(Exception):
            self.c.fetch_snapshot()
        for bad in ("http://192.0.2.30", "192.0.2.30/api", "a@192.0.2.30", "192.0.2.30:80"):
            with self.assertRaises(ValueError, msg=bad):
                homey_client.validate_homey_host(bad)

    def test_errors_have_a_key(self):
        self.hub.pages["/api/manager/system/"] = (401, {})
        with self.assertRaises(Exception) as cm:
            self.c.fetch_snapshot()
        self.assertEqual(getattr(cm.exception, "key", None), "shErrToken")
        self.hub.srv.shutdown()
        self.hub.srv.server_close()
        with self.assertRaises(Exception) as cm:
            self.c.fetch_snapshot()
        self.assertEqual(getattr(cm.exception, "key", None), "shErrNoAnswer")


def ha_state(eid, state, **attrs):
    return {"entity_id": eid, "state": state, "attributes": attrs}


class HomeAssistantTests(unittest.TestCase):
    def setUp(self):
        self.hub = FakeHub(self, {
            "/api/": {"message": "API running."}, "/api/config": {"location_name": "Synthetic home", "version": "2026.12", "unit_system": {"temperature": "°F"}},
            "/api/states": [
                ha_state("climate.office_thermostat", "heat", friendly_name="Office", current_temperature=70, temperature=72, hvac_action="heating"),
                ha_state("climate.hall", "heat", friendly_name="Hall", current_temperature=66),
                ha_state("sensor.phone_battery_temperature", "30", device_class="temperature", unit_of_measurement="°C"),
                ha_state("sensor.hallway_phone_battery", "7", device_class="battery"),
                ha_state("sensor.office_thermostat_battery", "88", device_class="battery"),
            ]})
        self.c = ha_client.HomeAssistantClient(ha_client.HaConfig(enabled=True, host="127.0.0.1", port=self.hub.port, token="syn"))

    def test_batteries_and_degrees(self):
        d = {x["entityId"]: x for x in self.c.fetch_climate_devices()}
        self.assertEqual((d["climate.office_thermostat"]["batteryPct"], d["climate.hall"]["batteryPct"]), (88, None),
                         "a phone's battery is not the thermostat's")
        t = topo()
        ha_client.apply_ha_snapshot(t, list(d.values()), "192.0.2.40")
        self.assertIn("70°F", by(t, "haEntityId", "climate.office_thermostat")["haClimate"]["summary"])

    def test_thermostats_hang_on_home_assistant(self):
        t = topo({"id": "gw-1", "label": "Something else", "category": "switch"})
        devs = self.c.fetch_climate_devices()
        res = ha_client.apply_ha_snapshot(t, devs, "192.0.2.40")
        self.assertEqual(by(t, "id", res["hubId"])["ips"], ["192.0.2.40"])
        th = by(t, "haEntityId", "climate.hall")
        self.assertFalse(th.get("protocol"), "Home Assistant does not say how a thermostat is connected")
        self.assertNotIn("66", " ".join(str(x.get("label")) for x in t["links"]), "a link label keeps the first temperature for ever")
        res = ha_client.apply_ha_snapshot(t, devs[:1], "192.0.2.40")
        self.assertIs(th["online"], False)
        self.assertEqual([x["label"] for x in res["wentOffline"]], ["Hall"])

    def test_published_sensors_do_not_invent(self):
        self.c.publish_lanmap_sensors(topo())
        got = {k.rsplit("/", 1)[1]: v for k, v in self.hub.posted.items()}
        self.assertEqual(got["binary_sensor.lanmap_wan_connected"]["state"], "unknown")
        self.assertEqual(got["sensor.lanmap_wan_mbps"]["state"], "unknown")
        self.c.publish_lanmap_sensors(topo({"id": "w", "category": "wan", "online": False}))
        self.assertEqual(self.hub.posted["/api/states/binary_sensor.lanmap_wan_connected"]["state"], "off")
        self.assertFalse([v for v in got.values() if "LanMap" in v["attributes"]["friendly_name"]])

    def test_errors_have_a_key(self):
        self.hub.pages["/api/states/sensor.lanmap_online_nodes"] = (401, {})  # a good token of a user who is no administrator
        with self.assertRaises(Exception) as cm:
            self.c.publish_lanmap_sensors(topo())
        self.assertEqual(getattr(cm.exception, "key", None), "shErrScope")
        self.hub.pages["/api/states"] = self.hub.pages["/api/"] = (401, {})
        for call in (self.c.fetch_climate_devices, lambda: self.c.publish_lanmap_sensors(topo())):
            with self.assertRaises(Exception) as cm:
                call()
            self.assertEqual(getattr(cm.exception, "key", None), "shErrToken")

    def test_rooms_come_from_home_assistant(self):
        self.hub.pages["/api/template"] = ["Työhuone", ""]
        self.assertEqual([d["room"] for d in self.c.fetch_climate_devices()], ["Työhuone", ""])
        self.assertIn("climate.office_thermostat", self.hub.posted["/api/template"]["template"])
        self.hub.pages["/api/template"] = (401, {})
        self.c.fetch_climate_devices()
        self.hub.posted.clear()
        self.assertEqual(self.c.fetch_climate_devices()[0]["room"], "Office")
        self.assertEqual(self.hub.posted, {}, "Home Assistant counts every refusal as a failed sign-in")

    def test_names_out_of_an_mdns_answer(self):
        def name(*labels):
            return b"".join(bytes([len(x)]) + x for x in labels) + b"\0"
        owner = name(b"_meshcop", b"_udp", b"local")
        target = bytes([13]) + "Olohuone BR ä".encode()[:13] + b"\xc0\x0c"  # the rest of the name: a pointer back
        pkt = b"\0\0\x84\0\0\0\0\1\0\0\0\0" + owner + b"\0\x0c\0\1\0\0\0\x78" + len(target).to_bytes(2, "big") + target
        (svc, instance), = ha_client._ptr_answers(pkt)
        self.assertEqual((svc, instance[:11]), ("_meshcop._udp.local", "Olohuone BR"))
        for broken in (b"", pkt[:30], b"\0\0\x84\0\0\0\0\1\0\0\0\0\xc0\x0c"):
            self.assertEqual(ha_client._ptr_answers(broken), [])


class ScanTests(unittest.TestCase):
    def test_a_scan_reads_every_hub_that_asks_for_it(self):
        """The Homey card has always had the switch; nothing read it."""
        snaps = {"homey": {"name": "H", "deviceCount": 1, "reachableCount": 1, "devices": [{"id": "d1", "name": "Plug", "available": True}]}}
        cfg = lambda **k: SimpleNamespace(enabled=True, host="192.0.2.30", port=80, sync_to_map=True, **k)
        off = SimpleNamespace(cfg=cfg(auto_sync_on_scan=False), is_configured=True, fetch_snapshot=mock.Mock())
        rt = {"dirigera": off, "hue": off, "dirigera_status": {}, "hue_status": {}, "homey_status": {}, "ha_status": {}, "log": lambda *_: None,
              "record_dirigera": None, "record_hue": None,
              "homey": SimpleNamespace(cfg=cfg(auto_sync_on_scan=True), is_configured=True, fetch_snapshot=lambda: snaps["homey"]),
              "ha": SimpleNamespace(cfg=cfg(auto_on_scan=True), is_configured=True, fetch_climate_devices=mock.Mock(side_effect=RuntimeError("syn down")))}
        t = topo()
        info = routes.sync_on_scan(rt, t, NOW)
        self.assertTrue(by(t, "homeyId", "d1"))
        self.assertEqual((info["homey"]["synced"], info["homeAssistant"]["synced"], rt["ha_status"]["lastError"]), (True, False, "syn down"))
        off.fetch_snapshot.assert_not_called()

    def test_a_scan_leaves_the_state_of_hub_devices_to_the_hub(self):
        import serve_map
        for node in ({"homeyId": "x", "protocol": "zwave"}, {"haEntityId": "climate.x", "discovered": True}, {"hueId": "x"}):
            self.assertTrue(serve_map.is_mesh_child_node(node), node)
        self.assertFalse(serve_map.is_mesh_child_node({"homeyId": "x", "ips": ["192.0.2.77"]}), "one with an address is pinged")


class MapSyncOffTests(unittest.TestCase):
    def test_nothing_new_on_the_map(self):
        """With the switch off a sync only reads: not even the hub itself appears. One that is there keeps its details."""
        one = {"id": "x1", "name": "Lamp", "available": True, "reachable": True}
        snap = {"hub": {"name": "Syn hub"}, "name": "Syn hub", "devices": [one], "totalDevices": 1, "reachableDevices": 1, "deviceCount": 1}
        for key, apply in (("dirigera", dirigera_client.apply_dirigera_snapshot), ("hue", hue_client.apply_hue_snapshot), ("homey", homey_client.apply_homey_snapshot)):
            t = topo()
            before = json.dumps(t, sort_keys=True)
            res = apply(t, json.loads(json.dumps(snap)), NOW, host="192.0.2.10", sync_to_map=False)
            self.assertEqual((json.dumps(t, sort_keys=True), res["hubNodeId"]), (before, None), key)
            apply(t, json.loads(json.dumps(snap)), NOW, host="192.0.2.10", sync_to_map=True)
            count = len(t["nodes"])
            hub = next(n for n in t["nodes"] if key in n)
            hub.pop(key)
            apply(t, json.loads(json.dumps(snap)), NOW, host="192.0.2.10", sync_to_map=False)
            self.assertEqual((len(t["nodes"]), key in hub), (count, True), key)


class HubOnTheMapTests(unittest.TestCase):
    SNAP = {"hub": {"name": "Syn hub"}, "name": "Syn hub", "devices": [], "totalDevices": 0, "reachableDevices": 0, "deviceCount": 0}
    APPLY = {
        "dirigera": lambda t, s: dirigera_client.apply_dirigera_snapshot(t, s, NOW, host="192.0.2.10"),
        "hue": lambda t, s: hue_client.apply_hue_snapshot(t, s, NOW, host="192.0.2.10"),
        "homey": lambda t, s: homey_client.apply_homey_snapshot(t, s, NOW, host="192.0.2.10"),
        "ha": lambda t, s: ha_client.apply_ha_snapshot(t, [], "192.0.2.10"),
    }

    def nodes_after(self, key, **node):
        t = {"nodes": [{"id": "dev-1", "label": "Box", "category": "iot", "x": 1, "y": 1, **node}], "links": []}
        self.APPLY[key](t, json.loads(json.dumps(self.SNAP)))
        return len(t["nodes"])

    def test_no_second_hub_for_one_that_is_there(self):
        for key in self.APPLY:
            for where in ({"ips": ["192.0.2.10"]}, {"ip": "192.0.2.10"}):
                self.assertEqual(self.nodes_after(key, **where), 1, (key, where))
            self.assertEqual(self.nodes_after(key, ips=["192.0.2.99"]), 2, key)

    def test_a_dirigera_with_an_old_address_is_known_by_its_name(self):
        self.assertEqual(self.nodes_after("dirigera", label="My DIRIGERA", ips=["192.0.2.99"]), 1)
        self.assertEqual(self.nodes_after("dirigera", label="IKEA lamp", ips=["192.0.2.99"]), 2)


class PageTests(unittest.TestCase):
    def test_the_cards_show_errors_in_the_users_language(self):
        for f in ("modules/iot/lannoc-dirigera.js", "modules/iot/lannoc-hue.js", "modules/iot/lannoc-ha.js"):
            js = (ROOT / f).read_text(encoding="utf-8")
            self.assertFalse(re.findall(r"new Error\(\w+\.error \|\|", js), f)
            self.assertFalse(re.findall(r'show(?:Ha)?Msg\("\w+", ["`](?:✓ )?[A-Z]', js), f)
        live = (ROOT / "modules/iot/lannoc-homey.js").read_text(encoding="utf-8")
        self.assertFalse(re.findall(r'showHomeyMsg\("\w+", ["`][A-Z]', live))


if __name__ == "__main__":
    unittest.main()
