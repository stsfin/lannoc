"""Where new smart-home devices land on the map: made-up homes, checked with the same frames that network-map.html draws."""
from __future__ import annotations

import random
import re
import unittest
from pathlib import Path

import _paths  # noqa: F401
import ha_client
import homey_client
import lannoc_hub_map as hm

MAP = Path(__file__).resolve().parents[1] / "modules" / "map"
PAGE = "".join((MAP / f).read_text(encoding="utf-8") for f in ("lannoc-map-drawing.js", "lannoc-map-zones.js"))


def cross(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class HubRoomLayoutTests(unittest.TestCase):
    def check(self, nodes: list[dict]) -> None:
        rooms: dict[str, list] = {}
        for n in nodes:
            rooms.setdefault(n.get("room") or "", []).append((n["x"], n["y"]))
        cards = [(n.get("room") or "", hm._card((n["x"], n["y"]))) for n in nodes]
        frames = [(r, f) for r, spots in rooms.items() if r for f in hm._frames(spots)]
        for i, (_, a) in enumerate(cards):
            self.assertFalse([b for _, b in cards[i + 1:] if cross(a, b)], "cards on each other")
        for i, (r, a) in enumerate(frames):
            self.assertFalse([q for q, b in frames[i + 1:] if cross(a, b)], f"the frame of {r} covers another")
            self.assertFalse([q for q, c in cards if q != r and cross(a, c)], f"a foreign card in the frame of {r}")

    def test_many_homes_that_grow(self) -> None:
        for seed in range(40):
            rnd = random.Random(seed)
            nodes = [{"id": "hub", "x": 800, "y": 200}] + [{"id": f"pc{i}", "x": 500 + 190 * i, "y": 380, "room": "Cellar"} for i in range(3)]
            for sync in range(4):
                new = [{"id": f"{sync}-{i}", "hueId": f"{sync}-{i}", "room": rnd.choice(("Kitchen", "Office", "Bedroom", "Hall", "Cellar", ""))}
                       for i in range(rnd.choice((1, 3, 12)))]
                before = [dict(n) for n in nodes]
                nodes += new
                hm.place_new_hub_devices_by_room(new, 800, 200, nodes)
                self.assertEqual(nodes[:len(before)], before)  # what is there stays
                self.check(nodes)

    def test_a_later_device_joins_its_room(self) -> None:
        nodes = [{"id": "a", "hueId": "a", "room": "Kitchen", "x": 500, "y": 500}, {"id": "b", "hueId": "b", "room": "Kitchen", "x": 685, "y": 500}]
        new = [{"id": "c", "hueId": "c", "room": "Kitchen"}]
        hm.place_new_hub_devices_by_room(new, 800, 200, nodes + new)
        self.assertEqual((new[0]["x"], new[0]["y"]), (870, 500))

    def test_the_hubs_use_it(self) -> None:
        topo = {"nodes": [{"id": "hub", "label": "Home Assistant", "category": "smarthome", "ips": ["192.0.2.60"], "x": 800, "y": 200},
                          {"id": "hub2", "label": "Homey Pro", "category": "smarthome", "ips": ["192.0.2.61"], "x": 800, "y": 330}, {"id": "pc", "x": 640, "y": 335}], "links": []}
        ha_client.apply_ha_snapshot(topo, [{"entityId": f"climate.t{i}", "label": f"T{i}", "room": ("Kitchen", "Office")[i % 2], "online": True}
                                           for i in range(8)], "192.0.2.60")
        snap = {"devices": [{"id": f"syn-{i}", "name": f"H{i}", "zone": ("Kitchen", "Hall")[i % 2], "available": True} for i in range(8)], "deviceCount": 8}
        homey_client.apply_homey_snapshot(topo, snap, "2026-12-25T12:00:00+02:00", host="192.0.2.61")
        self.assertEqual(len(topo["nodes"]), 3 + 8 + 8)
        self.check(topo["nodes"])

    def test_the_numbers_are_those_of_the_page(self) -> None:
        self.assertIn(f"const CARD_W = {hm._CARD_W};", PAGE)
        self.assertIn(f"const CARD_H = {hm._CARD_H};", PAGE)
        self.assertIn(f"const padX = {hm._FRAME_SIDE}, padTop = {hm._FRAME_TOP}, padBot = {hm._FRAME_BOTTOM};", PAGE)
        self.assertTrue(re.search(rf"<= {hm._SAME_FRAME_X} && .*<= {hm._SAME_FRAME_Y}\)", PAGE))


if __name__ == "__main__":
    unittest.main()