"""The network device list (/api/network-devices) on a real server: settings saved by the old cards show up as rows and keep
working, devices are added, moved, paused and removed, and each type is tested and synced. Only the devices are synthetic."""
from __future__ import annotations

import copy
import json
import unittest
from unittest import mock

from live_server import LiveServerCase

L = "/api/network-devices"
PORTS = [{"port": 1, "name": "ether1", "up": True, "speed": "1G", "sfp": False}, {"port": 2, "name": "ether2", "up": False, "speed": "", "sfp": False}]
OLD = {  # as the old cards saved them
    "asus": {"enabled": False, "host": "192.0.2.1", "port": 8443, "https": True, "user": "admin", "password": "syn-asus"},
    "routerFirewall": {"enabled": True, "platform": "pfsense", "host": "192.0.2.2", "port": 443, "https": True, "username": "fw", "secret": "syn-fw"},
    "fiberOnt": {"enabled": True, "model": "google_wifi", "host": "192.0.2.3", "port": 80},
    "sagemcom": {"enabled": True, "host": "192.0.2.4", "port": 80, "user": "admin", "password": "syn-sag", "encryption": "sha512"},
    "routeros": {"enabled": True, "devices": [{"id": "ros-1", "name": "Core", "host": "192.0.2.5", "port": 8080, "mode": "rest", "https": False, "user": "admin", "password": "syn-ros"}]},
    "swos": {"enabled": True, "switches": [{"id": "swos-1", "name": "Attic", "host": "192.0.2.6", "port": 80, "user": "admin", "password": "syn-swos"}]},
}


class NetworkDeviceTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_network_devices as nd
        self.nd = nd
        nd._status.clear()
        nd._status_file().unlink(missing_ok=True)
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "sw", "label": "Synthetic switch", "category": "switch", "ips": ["192.0.2.5"]}, {"id": "modem", "label": "Synthetic modem", "category": "router", "ips": ["192.0.2.4"]},
            {"id": "pc", "label": "Synthetic PC", "category": "pc", "ips": ["192.0.2.50"], "mac": "02:00:00:00:00:50", "macs": ["02:00:00:00:00:50"], "online": False}]})
        self.settings({})
        self.addCleanup(self.settings, {})
        for st in (self.sm._last_asus_status, self.sm._last_sagemcom_status, self.sm._last_routeros_status, self.sm._last_swos_status):
            st.update({"lastSyncAt": None, "lastError": None})

    def settings(self, sections: dict) -> None:
        def _mut(cur):
            for k in (*OLD, "aruba", "networkDevices"):
                cur.pop(k, None)
            cur.update(copy.deepcopy(sections))
        self.sm._update_settings_and_apply(_mut)

    def saved(self) -> dict:
        return self.sm._read_settings_file()

    def rows(self) -> dict[str, dict]:
        st, res = self.call("GET", L)
        self.assertEqual(st, 200)
        self.assertNotIn("syn-", json.dumps(res))
        return {r["id"]: r for r in res["devices"]}

    def add(self, **kw) -> str:
        st, res = self.call("POST", L + "/save", kw)
        self.assertEqual(st, 200, res)
        return res["id"]

    def patch(self, target, name, fn):
        p = mock.patch.object(target, name, fn)
        p.start()
        self.addCleanup(p.stop)

    # --- the saved devices ----------------------------------------------------------------------------------------
    def test_settings_of_the_old_cards_show_up(self) -> None:
        self.settings(OLD)
        rows = self.rows()
        self.assertEqual({k: (r["type"], r["host"], r["enabled"], r["hasPassword"]) for k, r in rows.items()}, {
            "asus:main": ("asus", "192.0.2.1", True, True),  # its old "Enable" box never did anything: a set-up router is active
            "fw:main": ("pfsense", "192.0.2.2", True, True),
            "fiber:main": ("google_wifi", "192.0.2.3", True, False),
            "sagemcom:main": ("sagemcom", "192.0.2.4", True, True),
            "routeros:ros-1": ("routeros", "192.0.2.5", True, True),
            "swos:swos-1": ("swos", "192.0.2.6", True, True)})
        self.assertEqual((rows["fw:main"]["user"], rows["routeros:ros-1"]["name"], rows["sagemcom:main"]["encryption"]), ("fw", "Core", "sha512"))
        self.assertEqual({k: self.saved()[k] for k in OLD}, OLD)  # looking changes nothing

    def test_rename_keeps_everything_else(self) -> None:
        self.settings(OLD)
        for rid in list(self.rows()):
            with self.subTest(rid):
                before = next(r for r in self.nd.devices(self.saved()) if r["id"] == rid)
                new = self.add(id=rid, name="Renamed")
                after = next(r for r in self.nd.devices(self.saved()) if r["id"] == new)
                self.assertEqual({**after, "id": ""}, {**before, "id": "", "name": "Renamed"})
        self.assertEqual(len(self.rows()), 6)
        self.assertEqual(self.sm._asus.cfg.password, "syn-asus")
        self.assertEqual([(d["host"], d["password"]) for d in self.sm._routeros_devices], [("192.0.2.5", "syn-ros")])
        self.assertTrue(self.sm._sagemcom.cfg.enabled)

    def test_several_of_a_kind_pause_and_remove(self) -> None:
        first = self.add(type="unifi", host="192.0.2.10", user="u", password="syn-a")
        second = self.add(type="omada", host="192.0.2.11", user="u", password="syn-b")
        self.assertEqual((first, second[:2]), ("asus:main", "x:"))
        self.assertEqual((self.saved()["asus"]["routerType"], self.saved()["asus"]["host"]), ("unifi", "192.0.2.10"))  # the scan reads it here
        # pausing keeps the sign-in, and the next one takes its place
        paused = self.add(id=first, enabled=False)
        rows = self.rows()
        self.assertEqual((rows[paused]["enabled"], rows[paused]["hasPassword"], rows["asus:main"]["type"]), (False, True, "omada"))
        self.assertEqual(self.sm._asus.cfg.password, "syn-b")
        # back on: it joins as a further device
        again = self.add(id=paused, enabled=True)
        self.assertEqual((self.rows()[again]["type"], len(self.rows())), ("unifi", 2))
        self.assertEqual(self.call("POST", L + "/delete", {"id": "asus:main"})[0], 200)
        rows = self.rows()
        self.assertEqual([(r["type"], r["enabled"]) for r in rows.values()], [("unifi", True)])
        self.assertEqual(self.sm._asus.cfg.password, "syn-a")
        self.assertEqual(self.call("POST", L + "/delete", {"id": "asus:main"})[0], 200)
        self.assertEqual(self.rows(), {})
        self.assertFalse(self.sm._asus.is_configured)
        self.assertEqual(self.call("POST", L + "/delete", {"id": "asus:main"})[0], 404)

    def test_devices_from_environment_variables_are_kept(self) -> None:
        env = {"ASUS_HOST": "192.0.2.60", "ASUS_USER": "admin", "ASUS_PASS": "syn-env", "Z9_SWOS_ENABLED": "true",
               "Z9_SWOS_HOST": "192.0.2.61", "Z9_SWOS_PASSWORD": "syn-env2"}
        with mock.patch.dict("os.environ", env):
            self.settings({})
            self.assertEqual(sorted((r["type"], r["host"], r["enabled"]) for r in self.rows().values()), [("asus", "192.0.2.60", True), ("swos", "192.0.2.61", True)])
            self.add(type="unifi", host="192.0.2.62", user="u", password="syn-u")
            self.assertEqual(sorted((r["type"], r["host"], r["hasPassword"]) for r in self.rows().values()),
                             [("asus", "192.0.2.60", True), ("swos", "192.0.2.61", True), ("unifi", "192.0.2.62", True)])
            self.assertEqual((self.sm._asus.cfg.host, self.sm._asus.cfg.password), ("192.0.2.60", "syn-env"))
            for rid in list(self.rows()):
                rid = next(iter(self.rows()))
                self.assertEqual(self.call("POST", L + "/delete", {"id": rid})[0], 200)
            self.assertEqual(self.rows(), {})  # removed means removed, also when the variable is still there

    def test_switching_one_on_does_not_wake_the_others(self) -> None:
        off = copy.deepcopy(OLD["routeros"])
        off["enabled"] = False
        off["devices"].append({**off["devices"][0], "id": "ros-2", "host": "192.0.2.7"})
        self.settings({"routeros": off})
        self.assertEqual([r["enabled"] for r in self.rows().values()], [False, False])
        self.add(id="routeros:ros-2", enabled=True)
        self.assertEqual(sorted((r["host"], r["enabled"], r["hasPassword"]) for r in self.rows().values()), [("192.0.2.5", False, True), ("192.0.2.7", True, True)])
        self.assertEqual([d["host"] for d in self.sm._routeros_devices], ["192.0.2.7"])

    def test_opnsense_is_shown_once_and_keeps_its_status_card(self) -> None:
        rid = self.add(type="opnsense", host="192.0.2.20", user="key", password="syn-secret")
        self.assertEqual(list(self.rows()), [rid])
        self.assertEqual((self.saved()["routerFirewall"]["platform"], self.saved()["routerFirewall"]["secret"]), ("opnsense", "syn-secret"))
        self.call("POST", L + "/delete", {"id": rid})
        self.assertEqual((self.rows(), self.saved()["routerFirewall"]["host"], self.saved()["routerFirewall"]["secret"]), ({}, "", ""))
        self.settings({"routerFirewall": {**OLD["routerFirewall"], "platform": "opnsense"}})  # only on the old firewall card
        self.assertEqual([(k, r["type"]) for k, r in self.rows().items()], [("fw:main", "opnsense")])

    def test_what_is_typed_is_checked(self) -> None:
        for bad in ({"type": "fax", "host": "a"}, {"type": "asus", "host": ""}, {"type": "asus", "host": "a b"}, {"type": "asus", "host": "192.0.2.1;ls"},
                    {"type": "asus", "host": "192.0.2.1", "port": "x"}, {"type": "asus", "host": "192.0.2.1", "port": 70000}):
            st, res = self.call("POST", L + "/save", bad)
            self.assertEqual((st, res["ok"]), (400, False), bad)
            if bad["type"] != "fax":
                self.assertEqual(res["error_key"], "hwErrPort" if "port" in bad else "hwErrHost")
        self.assertEqual(self.rows(), {})
        rid = self.add(type="routeros", host="http://192.0.2.9:8080/", user="", password="syn-x")
        r = self.rows()[rid]
        self.assertEqual((r["host"], r["port"], r["https"], r["user"]), ("192.0.2.9", 8080, False, "admin"))
        self.assertEqual(self.call("POST", L + "/save", {"id": "x:gone", "name": "a"})[0], 404)
        for what in ("save", "delete", "test", "sync"):
            self.assertEqual(self.call("POST", f"{L}/{what}", {}, token=False)[0], 401, what)
        self.assertEqual(self.call("GET", L, token=False)[0], 401)

    # --- test and sync --------------------------------------------------------------------------------------------
    def fakes(self) -> list:
        nd, used = self.nd, []
        clients = {"ok": True, "clients": [{"mac": "02:00:00:00:00:50", "ip": "192.0.2.50"}], "leases": [], "aps": [], "wan": {}}

        def note(kind, answer):
            def f(*a, **k):
                used.append((kind, a, k))
                if any("syn-wrong" in str(x) for x in (*a, *k.values())):
                    raise RuntimeError("Synthetic sign-in refused")
                return copy.deepcopy(answer)
            return f
        self.patch(nd, "fetch_alt_router_sync", note("alt", clients))
        self.patch(nd._home_router, "fetch_alt_router_sync", note("home-alt", clients))
        self.patch(nd, "fetch_fw_status", note("fw", {"ok": True, "hostname": "lab-fw", "version": "24.7", "model": "pfSense"}))
        self.patch(nd, "probe_fiber_ont", note("fiber", {"ok": True, "model": "Google Wifi", "firmware": "1.2", "portsUp": 1, "portsTotal": 2, "rxDbm": -18.5}))
        self.patch(nd.SagemcomClient, "fetch_snapshot", lambda c, **k: used.append(("sagemcom", c.cfg)) or {"ok": True, "host": c.cfg.host, "model": "F-3896", "dsCount": 24, "usCount": 4})
        self.patch(nd.RouterOsClient, "fetch_snapshot", note("routeros", {"ok": True, "identity": "lab-sw", "board": "CRS326", "version": "7.16", "ports": PORTS, "upCount": 1, "portCount": 2}))
        self.patch(nd.AsusClient, "test_connection", lambda c, *a: used.append(("asus", c.cfg)) or {"ok": True, "model": "GT-AX6000", "fwver": "3.0"})
        return used

    def test_test_reads_without_touching_the_map(self) -> None:
        self.settings(OLD)
        used = self.fakes()
        want = {"asus:main": ("GT-AX6000", "3.0"), "fw:main": ("lab-fw (pfSense)", "24.7"), "fiber:main": ("Google Wifi", "1.2"), "sagemcom:main": ("F-3896", ""),
                "routeros:ros-1": ("lab-sw (CRS326)", "7.16")}
        for rid, (model, version) in want.items():
            st, res = self.call("POST", L + "/test", {"id": rid})
            self.assertEqual((st, res["summary"]["model"], res["summary"]["version"]), (200, model, version), (rid, res))
        self.assertEqual(self.sm.load_topology()["meta"]["version"], 1)
        self.assertEqual(used[1][1][0]["routerFirewall"]["secret"], "syn-fw")  # with the saved password
        self.assertEqual((used[3][1].password, used[3][1].encryption), ("syn-sag", "sha512"))
        # typed values go first, and a new device can be tried before it is saved
        st, res = self.call("POST", L + "/test", {"type": "omada", "host": "192.0.2.30", "user": "u", "password": "syn-wrong"})
        self.assertEqual((st, res), (400, {"ok": False, "error": "Synthetic sign-in refused"}))
        self.assertEqual(self.call("POST", L + "/test", {"type": "omada", "host": "192.0.2.30", "password": "syn-ok"})[1]["summary"]["clients"], 1)
        self.assertNotIn("omada", [r["type"] for r in self.rows().values()])

    def test_sync_each_kind(self) -> None:
        self.settings(OLD)
        self.fakes()
        st, res = self.call("POST", L + "/sync", {"id": "routeros:ros-1"})
        self.assertEqual((st, res["summary"]["portsUp"], res["summary"]["ports"], res["summary"]["matched"], res["version"]), (200, 1, 2, 1, 2), res)
        self.assertEqual(self.call("POST", L + "/sync", {"id": "sagemcom:main"})[1]["summary"]["channels"], "24/4")
        v = self.sm.load_topology()["meta"]["version"]
        for rid in ("fw:main", "fiber:main"):  # status only: read, but nothing for the map
            st, res = self.call("POST", L + "/sync", {"id": rid})
            self.assertEqual((st, "topology" in res), (200, False), res)
        self.assertEqual(self.sm.load_topology()["meta"]["version"], v)
        self.assertEqual(self.rows()["fiber:main"]["status"]["summary"]["rxDbm"], -18.5)
        self.add(id="fiber:main", type="tplink_deco")  # a gateway that tells its clients puts them on the map
        self.patch(self.nd, "probe_fiber_ont", lambda *a, **k: {"ok": True, "model": "Deco", "clients": [{"mac": "02:00:00:00:00:50", "ip": "192.0.2.50"}]})
        res = self.call("POST", L + "/sync", {"id": "fiber:main"})[1]
        self.assertEqual((res["summary"]["matched"], "topology" in res), (1, True), res)
        # a further router puts its clients on the map too
        self.add(id="asus:main", type="unifi")
        rid = self.add(type="fritzbox", host="192.0.2.40", user="u", password="syn-f")
        self.assertEqual(rid[:2], "x:")
        self.assertEqual(self.call("POST", L + "/sync", {"id": rid})[1]["summary"]["matched"], 1)
        self.assertTrue(next(n for n in self.sm.load_topology()["nodes"] if n["id"] == "pc")["online"])
        self.assertEqual(self.call("POST", L + "/sync", {"id": "asus:main"})[1]["summary"]["matched"], 1)
        # a failure stays visible on its row, and only there
        self.add(id=rid, password="syn-wrong")
        rid = next(k for k, r in self.rows().items() if r["type"] == "fritzbox")
        self.assertEqual(self.call("POST", L + "/sync", {"id": rid}), (400, {"ok": False, "error": "Synthetic sign-in refused"}))
        rows = self.rows()
        self.assertEqual((rows[rid]["status"]["ok"], rows[rid]["status"]["error"], rows["asus:main"]["status"]["ok"]), (False, "Synthetic sign-in refused", True))

    def test_the_scan_reads_further_routers(self) -> None:
        self.fakes()
        self.add(type="unifi", host="192.0.2.10", user="u", password="syn-a")
        on = self.add(type="omada", host="192.0.2.11", user="u", password="syn-b")
        self.add(type="fritzbox", host="192.0.2.12", user="u", password="syn-c", enabled=False)
        logs = []
        topo = self.sm.load_topology()
        rt = {"client": self.sm._asus, "status": self.sm._last_asus_status, "apply": self.sm.apply_asus_snapshot, "normalize_mac": self.sm.normalize_mac}
        self.assertEqual(self.nd.sync_extras(self.saved(), topo, "2026-12-22T08:00:00+02:00", rt, logs.append), {"pc"})
        self.assertEqual((logs, self.rows()[on]["status"]["ok"]), ([], True))
        self.add(id=on, password="syn-wrong")
        self.assertEqual(self.nd.sync_extras(self.saved(), topo, "2026-12-22T08:00:00+02:00", rt, logs.append), set())
        self.assertIn("Synthetic sign-in refused", logs[0])  # one that is down does not stop the scan

    def test_one_sync_and_a_restart_leave_the_other_rows_alone(self) -> None:
        self.settings(OLD)
        self.fakes()
        for rid in ("fw:main", "sagemcom:main", "routeros:ros-1"):
            self.assertEqual(self.call("POST", L + "/sync", {"id": rid})[0], 200)
        before = {k: r["status"] for k, r in self.rows().items()}
        self.nd._status.clear()  # what a restart forgets
        for st in (self.sm._last_sagemcom_status, self.sm._last_routeros_status):
            st.update({"lastSyncAt": None, "lastError": None})
        self.assertEqual(self.call("POST", L + "/sync", {"id": "fiber:main"})[0], 200)
        after = self.rows()
        for rid in ("fw:main", "sagemcom:main", "routeros:ros-1"):
            self.assertTrue(before[rid]["ok"])
            self.assertEqual(after[rid]["status"], before[rid])
        self.add(id="routeros:ros-1", name="Renamed")
        self.assertTrue(next(r for r in self.rows().values() if r["type"] == "routeros")["status"]["ok"])

    def test_the_scan_syncs_every_active_device(self) -> None:
        old = copy.deepcopy(OLD)
        for k in ("sagemcom", "routeros", "swos"):
            old[k]["autoSyncOnScan"] = False  # the box of the former cards
        self.settings(old)
        used = self.fakes()
        self.patch(self.nd.SwosClient, "fetch_snapshot", lambda c, **k: used.append(("swos", k)) or {"ok": True, "host": k["host_override"], "identity": "Attic", "ports": PORTS, "upCount": 1, "portCount": 2})
        self.patch(self.nd.SagemcomClient, "fetch_snapshot", lambda c, **k: {"ok": True, "host": c.cfg.host, "model": "F-3896", "dsCount": 24, "usCount": 4,
                                                                             "clients": [{"mac": "02:00:00:00:00:50", "ip": "192.0.2.50"}]})
        self.patch(self.nd.AsusClient, "fetch_snapshot", mock.Mock(side_effect=RuntimeError("Synthetic router down")))
        self.sm.run_quick_scan(skip_mac_lookup=True, subnet_override="192.0.2.0/29")
        status = {k: r["status"] and r["status"]["ok"] for k, r in self.rows().items()}
        self.assertEqual(status, {"asus:main": False, "fw:main": True, "fiber:main": True, "sagemcom:main": True, "routeros:ros-1": True, "swos:swos-1": True})
        self.assertTrue(next(n for n in self.sm.load_topology()["nodes"] if n["id"] == "pc")["online"])  # seen by the modem only
        # paused ones are left alone, and a gateway that refused the password is not asked again and again
        from z9_client_sync import login_refused
        self.nd._remember("fiber:main", False, login_refused())
        self.add(id="fw:main", enabled=False)
        used.clear()
        self.sm.run_quick_scan(skip_mac_lookup=True, subnet_override="192.0.2.0/29")
        self.assertEqual({u[0] for u in used} & {"fw", "fiber"}, set())


if __name__ == "__main__":
    unittest.main()
