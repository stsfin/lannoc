"""A device that got a new address, and the settings that still have the old one."""
import unittest

from live_server import LiveServerCase
from lannoc_moved_device import change_address

OLD, NEW = "192.0.2.13", "192.0.2.14"
PATH = "/api/settings/device-address"


class MovedDeviceTests(LiveServerCase):
    def setup_map(self, *nodes, **settings):
        self.save_map({"nodes": [{"label": n["id"], **n} for n in nodes], "links": []})
        self.sm._update_settings_under_lock(lambda s: s.update({"integrations": {}, "hue": {}, "networkDevices": [], **settings}))

    def moves(self):
        return [(m["label"], m["from"], m["to"], m["settings"]) for m in self.call("GET", PATH)[1]["moves"]]

    def test_a_scan_finds_the_device_at_a_new_address(self):
        printer = {"id": "mv-pr", "label": "Printer", "mac": "02:00:00:00:00:31"}
        self.setup_map({**printer, "ips": [OLD]}, integrations={"prusaEnabled": True, "prusaHost": f"http://{OLD}:80", "prusaApiKey": "syn-key"})
        self.assertEqual(self.moves(), [])
        self.save_map({"nodes": [{**printer, "ips": [NEW]}], "links": []})  # as the scan does for a MAC it knows
        self.assertEqual(self.moves(), [("Printer", OLD, NEW, ["PrusaLink"])])
        self.assertEqual(self.call("GET", PATH, token=False)[1].get("moves", []), [])
        st, r = self.call("POST", PATH, {"from": OLD, "to": NEW})
        self.assertEqual((st, r["settings"]), (200, ["PrusaLink"]))
        saved = self.sm._read_settings_under_lock()["integrations"]
        self.assertEqual((saved["prusaHost"], saved["prusaApiKey"]), (f"http://{NEW}:80", "syn-key"))
        self.assertEqual(self.sm._get_raw_integrations_settings()["prusaHost"], f"http://{NEW}:80")  # in use without a restart
        self.assertEqual(self.moves(), [])
        self.assertEqual(self.call("POST", PATH, {"from": OLD, "to": NEW})[1]["error_key"], "errMovedGone")

    def test_a_device_whose_main_address_came_from_an_import(self):
        self.setup_map({"id": "mv-i", "label": "Camera", "ip": "192.0.2.63"}, integrations={"truenasHost": "192.0.2.63"})
        self.save_map({"nodes": [{"id": "mv-i", "label": "Camera", "ip": "192.0.2.63", "ips": ["192.0.2.64"]}], "links": []})  # as a scan writes it
        self.assertEqual(self.sm.load_topology()["nodes"][0]["ip"], "192.0.2.64")
        self.assertEqual(self.moves(), [("Camera", "192.0.2.63", "192.0.2.64", ["TrueNAS"])])

    def test_a_switch_in_the_list_follows_by_itself(self):
        import lannoc_network_devices as nd
        asked = []

        def read(row):
            asked.append(row["host"])
            if row["host"] != "192.0.2.74":
                raise RuntimeError("no answer")
            return {"ok": True, "mac": "02:00:00:00:00:71", "identity": "Switch", "ports": [], "host": row["host"]}
        real, nd._read = nd._read, read
        self.addCleanup(setattr, nd, "_read", real)
        sw = {"id": "mv-s", "label": "Switch", "mac": "02:00:00:00:00:71", "swos": {"host": "192.0.2.73"}}
        lists = {"swos": {"enabled": True, "switches": [{"id": "s1", "host": "192.0.2.73", "port": 80, "user": "admin", "password": "syn-pw"}]},
                 "aruba": {"enabled": True, "switches": [{"id": "a1", "host": "192.0.2.73", "port": 443, "https": True, "user": "u", "password": "p"}]}}
        self.setup_map({**sw, "ips": ["192.0.2.73"]}, **lists)
        self.save_map({"nodes": [{**sw, "label": "Switch", "ips": ["192.0.2.74"]}], "links": []})
        rid = next(d["id"] for d in self.call("GET", "/api/network-devices")[1]["devices"] if d["type"] == "swos")
        st, res = self.call("POST", "/api/network-devices/sync", {"id": rid})
        self.assertEqual((st, set(asked)), (200, {"192.0.2.74"}), res)  # the unchecked HTTPS one is not tried: the page asks
        saved = self.sm._read_settings_under_lock()
        self.assertEqual([(s["host"], s["user"]) for s in saved["swos"]["switches"]], [("192.0.2.74", "admin")])
        self.assertEqual(saved["aruba"]["switches"][0]["host"], "192.0.2.73")
        self.assertIn(("Switch", "192.0.2.73", "192.0.2.74", ["Aruba"]), self.moves())

    def test_an_address_another_device_has_now_is_left_alone(self):
        self.setup_map({"id": "mv-a", "ips": ["192.0.2.23"]}, integrations={"truenasHost": "192.0.2.23"})
        self.save_map({"nodes": [{"id": "mv-a", "ips": ["192.0.2.24"]}, {"id": "mv-b", "ips": ["192.0.2.23"]}], "links": []})
        self.assertEqual(self.moves(), [])

    def test_the_list_of_merged_devices(self):
        old = {"node": {"id": "x", "ips": ["192.0.2.33"], "online": False}, "mergedAt": "2026-01-01T00:00:00Z"}
        node = {"id": "mv-c", "label": "Bridge", "ips": ["192.0.2.34", "192.0.2.33"], "mergedNodes": [old]}
        self.setup_map(node, hue={"host": "192.0.2.33"})
        self.assertEqual(self.moves(), [("Bridge", "192.0.2.33", "192.0.2.34", ["Philips Hue"])])
        old["node"]["online"] = True  # one device with two network cards: both addresses are right
        self.setup_map(node, hue={"host": "192.0.2.33"})
        self.assertEqual(self.moves(), [])

    def test_the_dialog_asks_by_address_and_odd_input_is_refused(self):
        self.setup_map({"id": "mv-d", "ips": ["192.0.2.44"]}, networkDevices=[{"name": "Office switch", "host": "192.0.2.43"}])
        self.assertEqual(self.call("GET", f"{PATH}?from=192.0.2.4,192.0.2.43,x")[1]["moves"], [{"from": "192.0.2.43", "settings": ["Office switch"]}])
        for body, key in (({"from": "192.0.2.43", "to": "192.0.2.99"}, "errMovedTo"), ({"from": "192.0.2.43", "to": "evil.example"}, "errMovedTo"),
                          ({"from": "x", "to": "192.0.2.44"}, "errMovedGone")):
            st, r = self.call("POST", PATH, body)
            self.assertEqual((st, r["error_key"]), (400, key))
        self.assertIn(self.call("POST", PATH, {"from": "192.0.2.43", "to": "192.0.2.44"}, token=False)[0], (401, 403))

    def test_only_whole_addresses_in_address_fields(self):
        s = {"integrations": {"windowsHost": f"{OLD}, {OLD}0", "note": OLD}, "nets": {"lanIp": f"{OLD}/24"}, "security": {"host": OLD},
             "docker": {"urls": [f"http://{OLD}:2375", f"http://1{OLD}:1"]}}
        self.assertEqual(change_address(s, OLD, NEW), ["Windows Server", "docker"])
        self.assertEqual(s, {"integrations": {"windowsHost": f"{NEW}, {OLD}0", "note": OLD}, "nets": {"lanIp": f"{OLD}/24"}, "security": {"host": OLD},
                             "docker": {"urls": [f"http://{NEW}:2375", f"http://1{OLD}:1"]}})


if __name__ == "__main__":
    unittest.main()
