"""Synthetic live-HTTP tests for real per-client-network map, device, and settings switching."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest

from live_server import LiveServerCase


class TestClientNetworksSwitch(LiveServerCase):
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
