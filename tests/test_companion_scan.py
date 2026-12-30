"""The network scan of Z9 Companion compared with the map, and new devices sent to it (synthetic devices)."""
import _paths  # noqa: F401
import unittest
from unittest import mock

import z9_android_companion as ac
import z9_companion_scan as scan
from live_server import LiveServerCase

SCAN = "/api/v64/android-companion/scan"
ARP = [{"ip": "192.0.2.10", "mac": "02:00:00:00:00:10"}, {"ip": "192.0.2.30", "mac": "00:11:32:00:00:30"}, {"ip": "192.0.2.40", "mac": "02:00:00:00:00:44"}]


class CompanionScanTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "gw-1", "label": "Synthetic router", "category": "router", "ips": ["192.0.2.1"], "vendor": "Synthetic Networks", "model": "SR-4000", "room": "Closet", "notes": "Main gateway", "x": 0, "y": 0},
            {"id": "nas", "label": "Synthetic NAS", "ips": ["192.0.2.99"], "mac": "02:00:00:00:00:10", "x": 200, "y": 0},
            {"id": "old", "label": "Synthetic lamp", "ips": ["192.0.2.40"], "mac": "02:00:00:00:00:40", "x": 400, "y": 0},
            {"id": "rp", "label": "Other site", "ips": ["192.0.2.50"], "source": "remote-probe", "x": 600, "y": 0}]})
        patch = mock.patch.object(scan, "_read_arp_table", return_value=ARP)
        patch.start()
        self.addCleanup(patch.stop)
        self.token = self.pair()

    def tearDown(self) -> None:
        for d in ac.list_devices(self.d):
            ac.revoke_device(self.d, d["id"])

    def pair(self, **kw) -> str:
        return ac.complete_pairing(self.d, {}, ac.start_pairing(self.d, {}, actor="admin", base_url=self.base, **kw)["code"], "Phone")["token"]

    def ask(self, ips, path=SCAN, own="127.0.0.1", token="", **more):
        hosts = [{"ip": ip, "hostname": "", "openPorts": [80]} for ip in ips]
        return self.call("POST", path, {"ownIp": own, "hosts": hosts, **more}, token=False, headers={"Authorization": f"Bearer {token or self.token}"})

    def known(self, *ips, **kw) -> dict:
        return {d["ip"]: d for d in self.ask(ips, **kw)[1]["devices"]}

    def test_devices_are_found_by_mac_first_and_then_by_address(self) -> None:
        got = self.known("192.0.2.1", "192.0.2.10", "192.0.2.30", "192.0.2.40")
        self.assertEqual({ip: d["name"] for ip, d in got.items() if d["known"]}, {"192.0.2.1": "Synthetic router", "192.0.2.10": "Synthetic NAS"})
        self.assertEqual(got["192.0.2.1"]["maker"], "Synthetic Networks")
        self.assertEqual(got["192.0.2.1"]["category"], "router")
        self.assertEqual(got["192.0.2.1"]["model"], "SR-4000")
        self.assertEqual(got["192.0.2.1"]["room"], "Closet")
        self.assertEqual(got["192.0.2.1"]["notes"], "Main gateway")
        self.assertEqual(got["192.0.2.30"]["mac"], "00:11:32:00:00:30")
        self.assertFalse(got["192.0.2.40"]["known"], "the address is on the map, but with another MAC address")

    def test_makers_come_without_asking_outside(self) -> None:
        with mock.patch.object(self.sm._mac_lookup, "_oui_map", {"00:11:32": "Synthetic Storage"}), \
                mock.patch.object(self.sm._mac_lookup, "_fetch_from_api", side_effect=AssertionError("asked outside")):
            self.assertEqual({ip: d["maker"] for ip, d in self.known("192.0.2.30", "192.0.2.60").items()}, {"192.0.2.30": "Synthetic Storage", "192.0.2.60": ""})

    def test_another_network_is_not_compared_unless_the_owner_is_sure(self) -> None:
        st, res = self.ask(["192.0.2.1"], own="192.0.2.77")
        self.assertEqual((st, res["sameNetwork"], res["devices"]), (200, False, []))
        self.assertTrue(self.known("192.0.2.1", own="192.0.2.77", sure=True)["192.0.2.1"]["known"])
        self.assertFalse(self.known("192.0.2.50")["192.0.2.50"]["known"], "a device of another site")
        self.assertTrue(self.known("192.0.2.50", own="192.0.2.77", sure=True)["192.0.2.50"]["known"])
        self.assertEqual(self.ask(["192.0.2.61"], SCAN + "/add", own="192.0.2.77")[0], 400)

    def test_new_devices_go_on_the_map_once(self) -> None:
        new = ["192.0.2.1", "192.0.2.30", "192.0.2.60", "192.0.2.60"]
        self.assertEqual(self.ask(new, SCAN + "/add")[1], {"ok": True, "added": 2})
        self.assertEqual(self.ask(new, SCAN + "/add")[1], {"ok": True, "added": 0})
        topo = self.sm.load_topology()
        added = [n for n in topo["nodes"] if n.get("discovered")]
        self.assertEqual([(n["ips"], n["mac"], n["confirmed"]) for n in added], [(["192.0.2.30"], "00:11:32:00:00:30", False), (["192.0.2.60"], "", False)])
        self.assertEqual(len({(n["x"], n["y"]) for n in added}), 2)
        self.assertEqual([(ln["from"], ln["to"]) for ln in topo["links"]], [("gw-1", n["id"]) for n in added])
        self.assertEqual(topo["meta"]["version"], 2)
        self.assertIn("map.devices_added", (self.d / "compliance_audit_chain.jsonl").read_text(encoding="utf-8"))

    def test_who_may_not(self) -> None:
        for path in (SCAN, SCAN + "/add"):
            self.assertEqual(self.ask(["192.0.2.60"], path, token="z9m_wrong")[0], 401)
            with mock.patch.object(ac, "_still_allowed", return_value=True):
                self.assertEqual(self.ask(["192.0.2.60"], SCAN + "/add", token=self.pair(sign_in_only=True))[0], 403, "only administrators add")
            for bad in ({"hosts": "x"}, {"hosts": [{"ip": "192.0.2.1"}] * 257}):
                self.assertEqual(self.ask([], path, **bad)[0], 400)
        self.assertEqual(len(self.sm.load_topology()["nodes"]), 4)
        self.assertEqual(self.known("192.0.2.1", "nonsense").keys(), {"192.0.2.1"})


if __name__ == "__main__":
    unittest.main()
