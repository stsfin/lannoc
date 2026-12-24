"""Mesh peers you note down (/api/v63/mesh/*) and saved widget boards (/api/v63/dashboards*)."""
from __future__ import annotations

import unittest

from live_server import LiveServerCase


class MeshOverlayTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "mesh_overlay.json").unlink(missing_ok=True)
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "ts-up", "label": "Tail up", "ips": ["100.64.0.5"], "online": True},
            {"id": "ts-down", "label": "Tail down", "ips": ["192.0.2.9", "100.64.0.6"], "online": False},
            {"id": "plain", "label": "Plain", "ips": ["192.0.2.10"], "online": True}]})

    def peers(self) -> dict[str, dict]:
        self.res = self.call("GET", "/api/v63/mesh/overlay")[1]
        return {p["label"]: p for p in self.res["peers"]}

    def test_devices_with_a_tailscale_address_come_from_the_map(self) -> None:
        got = self.peers()
        self.assertEqual({k: (v["mesh_ip"], v["online"], v["auto"]) for k, v in got.items()},
                         {"Tail up": ("100.64.0.5", True, True), "Tail down": ("100.64.0.6", False, True)})

    def test_a_noted_peer_is_not_called_online(self) -> None:
        for body in ({"label": "Branch", "mesh_ip": "10.8.0.2"}, {"label": "Linked", "mesh_ip": "10.8.0.3", "node_id": "plain"}):
            self.assertEqual(self.call("POST", "/api/v63/mesh/peer/save", body)[0], 200)
        got = self.peers()
        self.assertIsNone(got["Branch"]["online"])  # nothing measures it
        self.assertIs(got["Linked"]["online"], True)  # the map does
        self.assertFalse(self.res.get("tunnels"))  # nobody measured a tunnel either

    def test_bad_addresses_and_unknown_peers_are_refused(self) -> None:
        for body in ({"label": "x", "mesh_ip": "<b>"}, {"label": "", "mesh_ip": "10.8.0.2"}, {"label": "x", "mesh_ip": "300.1.1.1"}):
            st, res = self.call("POST", "/api/v63/mesh/peer/save", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), body)
        self.assertEqual(self.call("POST", "/api/v63/mesh/peer/delete", {"id": "none"})[0], 400)

    def test_save_change_and_delete(self) -> None:
        pid = self.call("POST", "/api/v63/mesh/peer/save", {"label": "A", "mesh_ip": "fd7a::1", "mesh_type": "tailscale"})[1]["peer"]["id"]
        self.call("POST", "/api/v63/mesh/peer/save", {"id": pid, "label": "B", "mesh_ip": "fd7a::2"})
        self.assertIn("B", self.peers())
        self.assertNotIn("A", self.peers())
        self.assertEqual(self.call("POST", "/api/v63/mesh/peer/delete", {"id": pid})[0], 200)
        self.assertNotIn("B", self.peers())


    def test_what_is_no_tailscale_device_and_what_is_listed_already(self) -> None:
        self.save_map({"meta": {"version": 1}, "links": [], "nodes": [
            {"id": "wan", "label": "Provider", "category": "wan", "ips": ["100.64.1.1"], "online": True},  # the provider's shared addresses are the same range
            {"id": "six", "label": "Six", "ips": ["fd7a:115c:a1e0::5"], "online": True},
            {"id": "noted", "label": "On the map", "ips": ["100.64.0.7"], "online": True}]})
        self.call("POST", "/api/v63/mesh/peer/save", {"label": "By hand", "mesh_ip": "100.64.0.7", "mesh_type": "tailscale"})
        got = self.peers()
        self.assertEqual({k: (v["online"], v["auto"]) for k, v in got.items()}, {"By hand": (True, False), "Six": (True, True)})


class CustomDashboardTests(LiveServerCase):
    def setUp(self) -> None:
        (self.d / "custom_dashboards.json").unlink(missing_ok=True)

    def save(self, **body: object) -> tuple[int, dict]:
        return self.call("POST", "/api/v63/dashboards/save", body)

    def boards(self) -> list[tuple[str, list[str]]]:
        return [(d["name"], [w["type"] for w in d["widgets"]]) for d in self.call("GET", "/api/v63/dashboards")[1]["dashboards"]]

    def test_save_change_and_delete(self) -> None:
        did = self.save(name="Board", widgets=[{"type": "alert_feed"}, {"type": "kpi_uptime"}])[1]["dashboard"]["id"]
        self.assertEqual(self.boards(), [("Board", ["alert_feed", "kpi_uptime"])])
        self.assertEqual(self.save(id=did, name="Renamed", widgets=[{"type": "kpi_uptime"}])[0], 200)
        self.assertEqual(self.boards(), [("Renamed", ["kpi_uptime"])])
        self.assertEqual(self.call("POST", "/api/v63/dashboards/delete", {"id": did})[0], 200)
        self.assertEqual(self.boards(), [])

    def test_nothing_unknown_is_stored(self) -> None:
        self.save(name="Board", widgets=[{"type": "kpi_uptime", "title": "<b>x</b>", "extra": 1}, {"type": "nonsense"}, "text"])
        self.assertEqual(self.boards(), [("Board", ["kpi_uptime"])])
        self.assertNotIn("extra", str(self.call("GET", "/api/v63/dashboards")[1]["dashboards"]))

    def test_it_does_not_claim_to_be_shareable(self) -> None:
        self.assertNotIn("shareable", self.save(name="Board")[1]["dashboard"])

    def test_unknown_boards_are_refused(self) -> None:
        self.assertEqual(self.save(id="dash_none", name="x")[0], 400)
        self.assertEqual(self.call("POST", "/api/v63/dashboards/delete", {"id": "dash_none"})[0], 400)
        self.assertEqual(self.save(name="  ")[0], 400)


if __name__ == "__main__":
    unittest.main()
