"""Synthetic tests for room-by-room placement of newly synced smart-home hub devices."""
from __future__ import annotations

import _paths  # noqa: F401
import unittest

import lannoc_hub_map as hm


def _room_bbox(nodes: list[dict], pad_x: int = 85, pad_y: int = 45) -> tuple[float, float, float, float]:
    xs = [float(n["x"]) for n in nodes]
    ys = [float(n["y"]) for n in nodes]
    return (min(xs) - pad_x, min(ys) - pad_y, max(xs) + pad_x, max(ys) + pad_y)


def _intersects(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


class HubRoomLayoutTests(unittest.TestCase):
    def test_interleaved_devices_get_disjoint_room_bounding_boxes(self) -> None:
        # 16 devices across 4 rooms interleaved in arbitrary hub order
        rooms = ["Kitchen", "Living Room", "Office", "Bedroom"]
        devs = [{"id": f"d{i}", "room": rooms[i % 4], "x": 0, "y": 0} for i in range(16)]
        devs.append({"id": "d_unassigned", "room": "", "x": 0, "y": 0})
        hm.place_new_hub_devices_by_room(devs, hub_x=800, hub_y=200)

        by_room: dict[str, list[dict]] = {}
        for d in devs:
            by_room.setdefault(d["room"], []).append(d)

        boxes = {rm: _room_bbox(ns) for rm, ns in by_room.items()}
        room_names = list(boxes.keys())
        for i in range(len(room_names)):
            for j in range(i + 1, len(room_names)):
                r1, r2 = room_names[i], room_names[j]
                self.assertFalse(
                    _intersects(boxes[r1], boxes[r2]),
                    f"Room frames overlap: {r1} {boxes[r1]} vs {r2} {boxes[r2]}",
                )

    def test_second_sync_does_not_move_existing_nodes_or_overlap_them(self) -> None:
        existing = [
            {"id": "hub1", "x": 800, "y": 200},
            {"id": "old1", "hubId": "hub1", "room": "Kitchen", "x": 500, "y": 500},
            {"id": "old2", "hubId": "hub1", "room": "Kitchen", "x": 685, "y": 500},
        ]
        new_nodes = [
            {"id": "new1", "hubId": "hub1", "room": "Office", "x": 0, "y": 0},
            {"id": "new2", "hubId": "hub1", "room": "Office", "x": 0, "y": 0},
        ]
        all_nodes = existing + new_nodes
        hm.place_new_hub_devices_by_room(new_nodes, hub_x=800, hub_y=200, existing_nodes=all_nodes, hub_id="hub1")
        # Existing nodes untouched
        self.assertEqual((existing[1]["x"], existing[1]["y"]), (500, 500))
        self.assertEqual((existing[2]["x"], existing[2]["y"]), (685, 500))
        # New nodes strictly below existing nodes with room gap
        for n in new_nodes:
            self.assertGreaterEqual(n["y"], 500 + 120)


if __name__ == "__main__":
    unittest.main()
