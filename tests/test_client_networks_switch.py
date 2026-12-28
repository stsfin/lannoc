"""Synthetic live-HTTP tests for real per-client-network map, device, and settings switching."""
from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import z9_client_networks as cn
from z9_common import KeyedError, active_map_file, read_json
from live_server import LiveServerCase


class TestClientNetworkFiles(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.main = (self.d / "maps" / "map.json", self.d / "conf" / "settings.json")  # as with TOPOLOGY_PATH and SETTINGS_PATH
        self.at = self.main

    def switch(self, wid, saved):
        def runtime(topo, settings):
            self.at = (topo, settings)
            return {}
        return cn.switch_workspace(saved, self.d, wid, runtime, self.main)

    def test_the_open_network_survives_a_restart_and_main_keeps_its_own_paths(self) -> None:
        cn.save_workspace({}, self.d, {"name": "Acme"}, self.main)
        self.assertIsNone(cn.paths_after_restart(self.d))
        self.switch("acme", {})
        self.assertEqual(cn.paths_after_restart(self.d), self.at)
        self.assertEqual(active_map_file(self.d), self.at[0])
        self.switch("default", {})
        self.assertEqual((self.at, cn.paths_after_restart(self.d)), (self.main, None))

    def test_who_may_sign_in_is_the_same_everywhere(self) -> None:
        cn.save_workspace({"oidc": {"enabled": True}, "security": {"pin": "a"}}, self.d, {"name": "Acme"}, self.main)
        self.switch("acme", {"oidc": {"enabled": True, "issuer": "https://id.example.test"}, "security": {"pin": "b"}})
        self.assertEqual(read_json(self.at[1], {}), {"oidc": {"enabled": True, "issuer": "https://id.example.test"}, "security": {"pin": "b"}})
        self.switch("default", {"security": {"pin": "b"}})
        self.switch("acme", {"security": {"pin": "b"}})
        self.assertNotIn("oidc", read_json(self.at[1], {}))  # turned off in the main network: off here too

    def test_a_strange_id_deletes_nothing(self) -> None:
        cn.save_workspace({}, self.d, {"name": "Acme"}, self.main)
        for bad in ("---", "", "..", "nobody"):
            try:
                cn.save_workspace({}, self.d, {"deleteId": bad}, self.main)
            except KeyedError as exc:
                self.assertEqual(exc.key, "commonErrGone")
            self.assertTrue((self.d / "workspaces" / "acme" / "topology.json").exists(), bad)

    def test_a_second_network_with_the_same_name_is_a_new_one(self) -> None:
        cn.save_workspace({}, self.d, {"name": "Acme"}, self.main)
        rows = cn.save_workspace({}, self.d, {"name": "Acme"}, self.main)["workspaces"]
        self.assertEqual(len({w["id"] for w in rows if w["name"] == "Acme"}), 2)

    def test_business_mode_keeps_its_map(self) -> None:
        cn.save_workspace({}, self.d, {"name": "Acme"}, self.main)
        with self.assertRaises(KeyedError) as e:
            self.switch("acme", {"businessMode": {"enabled": True}})
        self.assertEqual((e.exception.key, self.at), ("clientNetErrBusiness", self.main))


class TestClientNetworksSwitch(LiveServerCase):
    def test_a_page_that_shows_another_network_cannot_save_over_the_map(self) -> None:
        self.call("POST", "/api/v50/workspaces", {"name": "Beta"})
        stale = self.call("GET", "/api/topology")[1]
        self.assertEqual(self.call("POST", "/api/v50/workspaces/switch", {"id": "beta"})[0], 200)
        try:
            self.assertEqual(self.call("GET", "/api/topology/version")[1]["workspaceId"], "beta")
            st, res = self.call("POST", "/api/save-topology", {**stale, "expectedVersion": 1})
            self.assertEqual((st, res["error_key"]), (409, "mapSyncWsErrOther"), res)
            self.assertNotIn("serverVersion", res)  # the page would merge both maps
            now = self.call("GET", "/api/topology")[1]
            self.assertEqual(now["nodes"], [])
            now["nodes"].append({"id": "beta-1", "label": "Beta", "category": "server", "ips": ["192.0.2.8"]})
            self.assertEqual(self.call("POST", "/api/save-topology", now)[0], 200)
            self.assertEqual(self.call("GET", "/api/topology/version")[1]["workspaceId"], "beta")
        finally:
            self.assertEqual(self.call("POST", "/api/v50/workspaces/switch", {"id": "default"})[0], 200)
        self.assertEqual(self.call("GET", "/api/topology/version")[1]["workspaceId"], "")
        self.assertEqual(self.call("POST", "/api/save-topology", stale)[0], 200)
        self.assertEqual(self.sm._primary_paths(), (self.sm.TOPOLOGY_PATH, self.sm.SETTINGS_PATH))

    def test_create_switch_isolate_map_and_settings_and_switch_back(self) -> None:
        # Record primary network node count
        default_topo = self.sm.load_topology()
        default_count = len(default_topo.get("nodes") or [])

        # 1. Create a new client network
        st, res = self.call("POST", "/api/v50/workspaces", {"name": "Acme Branch", "itglueOrgId": "445566"})
        self.assertEqual(st, 200, res)
        acme = next(w for w in res["workspaces"] if w["id"] == "acme-branch")
        self.assertFalse(acme["active"])
        self.assertEqual(acme["nodeCount"], 0)

        # 2. Switch to Acme Branch
        st2, sw = self.call("POST", "/api/v50/workspaces/switch", {"id": "acme-branch"})
        self.assertEqual(st2, 200, sw)
        self.assertEqual(sw["activeId"], "acme-branch")
        self.assertEqual(len(sw["topology"].get("nodes") or []), 0)

        # 3. Save a device only in Acme Branch's map
        acme_topo = self.sm.load_topology()
        acme_topo["nodes"].append({"id": "acme-fw", "label": "Acme Firewall", "category": "firewall", "ips": ["192.0.2.254"]})
        self.save_map(acme_topo)

        # 4. Cannot delete the active workspace
        st_del, _ = self.call("POST", "/api/v50/workspaces", {"deleteId": "acme-branch"})
        self.assertEqual(st_del, 400)

        # 5. Switch back to default -> primary map is completely untouched
        st3, sw_back = self.call("POST", "/api/v50/workspaces/switch", {"id": "default"})
        self.assertEqual(st3, 200, sw_back)
        self.assertEqual(sw_back["activeId"], "default")
        self.assertEqual(len(sw_back["topology"].get("nodes") or []), default_count)
        self.assertNotIn("acme-fw", {n.get("id") for n in (sw_back["topology"].get("nodes") or [])})

        # 6. Listing shows Acme Branch has 1 device and can now be deleted cleanly
        st4, listed = self.call("GET", "/api/v50/workspaces")
        self.assertEqual(st4, 200)
        acme2 = next(w for w in listed["workspaces"] if w["id"] == "acme-branch")
        self.assertEqual(acme2["nodeCount"], 1)
        st5, after_del = self.call("POST", "/api/v50/workspaces", {"deleteId": "acme-branch"})
        self.assertEqual(st5, 200)
        self.assertNotIn("acme-branch", {w["id"] for w in after_del["workspaces"]})


if __name__ == "__main__":
    unittest.main()
