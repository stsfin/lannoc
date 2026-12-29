"""Two things that must not stay on the map: a server that is switched off as online, and the endpoints of the demo beside a real map."""
from __future__ import annotations

from unittest import mock

from live_server import LiveServerCase  # first: it adds the module folders
import z9_demo_fleet


class ScanTests(LiveServerCase):
    def test_a_switched_off_server_stays_offline_although_its_ilo_answers(self) -> None:
        self.save_map({"nodes": [{"id": "srv", "label": "Synthetic server", "ips": ["192.0.2.20", "192.0.2.21"], "online": True}], "links": [], "meta": {}})

        def told(state: str):
            def sync(_clients, topo, now_iso, *_a):
                node = next(n for n in topo["nodes"] if n["id"] == "srv")
                node.update({"online": state != "Off", "ilo": {"host": "192.0.2.21", "powerState": state, "syncedAt": now_iso}})
                return {"srv"}  # its address was found
            return sync
        for state, online in (("On", True), ("Off", False), ("On", True)):
            with mock.patch.object(self.sm._z9_client_scan_mod, "sync_on_scan", told(state)):
                self.sm.run_quick_scan(skip_mac_lookup=True, subnet_override="192.0.2.0/30")
            self.assertEqual(self.sm.load_topology()["nodes"][0]["online"], online, state)


class DemoTests(LiveServerCase):
    def test_a_map_from_a_file_takes_the_demo_with_it(self) -> None:
        demo = {"nodes": [{"id": "a", "label": "Synthetic"}], "links": [], "meta": {"demoProfile": "enterprise"}}
        self.save_map(demo)
        with mock.patch.object(z9_demo_fleet, "remove") as gone:
            self.assertEqual(self.call("POST", "/api/save-topology", demo)[0], 200)
            gone.assert_not_called()  # an edit of the demo keeps it
            self.assertEqual(self.call("POST", "/api/save-topology", {**demo, "meta": {}})[0], 200)
            gone.assert_called_once()
            self.assertEqual(self.call("POST", "/api/save-topology", {**demo, "meta": {}})[0], 200)
            gone.assert_called_once()
