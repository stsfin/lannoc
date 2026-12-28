"""Z9 Control Center: what the smart-home hub clients (DIRIGERA, Hue, Homey, Home Assistant) share when they write the map,
and the errors they raise."""
from __future__ import annotations

import ipaddress
import json
import urllib.error
from typing import Any

from z9_common import KeyedError, ipv6_literal

CHILD_KEYS = ("dirigeraId", "hueId", "homeyId", "haEntityId")


def request_error(name: str, host: str, port: int, exc: Exception) -> KeyedError:
    """Why a request to a hub failed, as a text the page can show in the user's language."""
    if isinstance(exc, KeyedError):
        return exc
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 401:
            return repair_error(name)
        if exc.code == 403:
            return rights_error(name)
        return KeyedError("shErrHttp", f"{name} answered with an error (HTTP {exc.code}).", {"name": name, "code": exc.code})
    if isinstance(exc, json.JSONDecodeError):
        return bad_answer(name)
    return KeyedError("shErrNoAnswer", f"{name} does not answer at {host}:{port}. Check the address and that it is switched on.",
                      {"name": name, "host": host, "port": port})


def repair_error(name: str) -> KeyedError:
    return KeyedError("shErrToken", f"{name} does not accept the saved key. Pair it again or save a new key.", {"name": name})


def rights_error(name: str) -> KeyedError:
    return KeyedError("shErrScope", f"The key for {name} does not have the rights that this needs.", {"name": name})


def host_error(name: str) -> KeyedError:
    return KeyedError("shErrHost", f"{name}: type only an IP address or a host name, without http://, a port or a path.", {"name": name})


def port_error() -> KeyedError:
    return KeyedError("hwErrPort", "The port must be a number from 1 to 65535.")


def setup_error(name: str) -> KeyedError:
    return KeyedError("shErrSetup", f"{name} is not set up yet. Add its address and key in Settings.", {"name": name})


def button_error(name: str) -> KeyedError:
    return KeyedError("shErrButton", f"The button on the {name} has not been pressed yet. Press it and try again.", {"name": name})


def pair_error(name: str, detail: Any) -> KeyedError:
    return KeyedError("shErrPairFail", f"{name} did not complete the pairing: {detail}", {"name": name, "detail": str(detail)[:200]})


def bad_answer(name: str) -> KeyedError:
    """Half an answer is an error: taken as it is, it would turn every device offline, or online."""
    return KeyedError("shErrAnswer", f"{name} gave an answer that Z9 cannot read. It may still be starting.", {"name": name})


def is_child(node: Any) -> bool:
    """A device behind a hub, which must never be taken for the hub itself."""
    return isinstance(node, dict) and any(node.get(k) for k in CHILD_KEYS)


def coord(node: dict[str, Any], key: str, default: float) -> float:
    try:
        return float(node.get(key))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def add_hub(topo: dict[str, Any], node_id: str, label: str, vendor: str, host: str, now_iso: str) -> dict[str, Any]:
    """A hub that is not on the map yet: next to the router, with a link that says it is only assumed."""
    nodes = topo.setdefault("nodes", [])
    router = next((n for n in nodes if isinstance(n, dict) and n.get("category") == "router"), None)
    x, y = (coord(router, "x", 600) + 220, coord(router, "y", 200) + 120) if router else (820.0, 320.0)
    while any(isinstance(n, dict) and abs(coord(n, "x", 0) - x) < 170 and abs(coord(n, "y", 0) - y) < 70 for n in nodes):
        y += 90
    try:
        ips = [str(ipaddress.IPv4Address(host))]
    except ValueError:
        ips = []  # a host name does not belong in the addresses
    hub = {"id": node_id, "label": label, "category": "smarthome", "discovered": False, "confirmed": True, "ips": ips,
           "mac": None, "macs": [], "macIpMap": {}, "vendor": vendor, "ports": [], "pingMs": None, "room": "", "notes": "",
           "x": round(x), "y": round(y), **({"ipv6": [ipv6_literal(host)]} if ipv6_literal(host) else {}), "online": True, "lastSeen": now_iso, "smartHub": True}
    nodes.append(hub)
    if router:
        topo.setdefault("links", []).append({"id": f"l-{node_id}", "from": router["id"], "to": node_id, "type": "inferred",
                                             "label": "", "confirmed": False})
    return hub


def note_change(node: dict[str, Any], was: Any, came: list[dict[str, str]], went: list[dict[str, str]]) -> None:
    """Notes a device that came online or went offline since the last sync."""
    entry = {"id": str(node.get("id")), "label": str(node.get("label") or node.get("id"))}
    if was is False and node.get("online") is True:
        came.append(entry)
    elif was is True and node.get("online") is False:
        went.append(entry)


def missing_go_offline(nodes: list[Any], key: str, active: set[str], went: list[dict[str, str]]) -> None:
    """Devices the hub no longer lists stay on the map, offline."""
    for n in nodes:
        if isinstance(n, dict) and n.get(key) and str(n[key]) not in active:
            was, n["online"] = n.get("online"), False
            note_change(n, was, [], went)


# How z9-map-drawing.js and z9-map-zones.js draw the map: the size of a card, what a room's frame adds around its cards, and how far apart
# two devices of a room may be to share one frame.
_CARD_W, _CARD_H = 158, 56
_FRAME_SIDE, _FRAME_TOP, _FRAME_BOTTOM = 24, 32, 20
_SAME_FRAME_X, _SAME_FRAME_Y = 380, 260
_CELL_X, _CELL_Y, _GAP = 185, 98, 12
_Box = tuple[float, float, float, float]
_Spot = tuple[float, float]


def _card(p: _Spot) -> _Box:
    return p[0] - _CARD_W / 2, p[1] - _CARD_H / 2, p[0] + _CARD_W / 2, p[1] + _CARD_H / 2


def _touch(a: _Box, b: _Box) -> bool:
    return a[0] - _GAP < b[2] and b[0] - _GAP < a[2] and a[1] - _GAP < b[3] and b[1] - _GAP < a[3]


def _frames(spots: list[_Spot]) -> list[_Box]:
    """The frames around the devices of one room: one for each group that stands together."""
    left, boxes = list(spots), []
    while left:
        group = [left.pop()]
        for x, y in group:
            near = [p for p in left if abs(p[0] - x) <= _SAME_FRAME_X and abs(p[1] - y) <= _SAME_FRAME_Y]
            group += near
            left = [p for p in left if p not in near]
        xs, ys = [p[0] for p in group], [p[1] for p in group]
        boxes.append((min(xs) - _CARD_W / 2 - _FRAME_SIDE, min(ys) - _CARD_H / 2 - _FRAME_TOP,
                      max(xs) + _CARD_W / 2 + _FRAME_SIDE, max(ys) + _CARD_H / 2 + _FRAME_BOTTOM))
    return boxes


def place_new_hub_devices_by_room(new_nodes: list[dict[str, Any]], hub_x: float, hub_y: float, nodes: list[Any]) -> None:
    """Places new devices of a hub room by room: no card on another card, and no room's frame over another room.

    A room that is on the map already gets its new devices beside the old ones when there is space. Nothing else moves.
    """
    new_ids = {id(n) for n in new_nodes}
    placed: list[tuple[str, _Spot, bool]] = [
        (str(n.get("room") or "").strip(), (coord(n, "x", 0), coord(n, "y", 0)), is_child(n))
        for n in nodes if isinstance(n, dict) and id(n) not in new_ids]
    groups: dict[str, list[dict[str, Any]]] = {}
    for n in new_nodes:
        groups.setdefault(str(n.get("room") or "").strip(), []).append(n)
    left, top = round(hub_x) - 360, round(hub_y) + 160

    for room, devices in sorted(groups.items(), key=lambda g: (g[0] == "", g[0].lower())):
        mates = [p for r, p, _ in placed if room and r == room]
        others: dict[str, list[_Spot]] = {}
        for r, p, _ in placed:
            if not room or r != room:
                others.setdefault(r, []).append(p)
        taken = [_card(p) for r, p, _ in placed] + [box for r, spots in others.items() if r for box in _frames(spots)]
        in_the_way = [box for box in taken if box not in [_card(p) for p in mates]]
        cols = min(len(devices), 4 if len(devices) > 9 else 3)

        def block(x: float, y: float) -> list[_Spot]:
            return [(x + i % cols * _CELL_X, y + i // cols * _CELL_Y) for i in range(len(devices))]

        def fits(spots: list[_Spot]) -> bool:
            cards = [_card(p) for p in spots]
            if any(_touch(c, box) for c in cards for box in taken):
                return False
            return not any(_touch(f, box) for f in (_frames(mates + spots) if room else []) for box in in_the_way)

        beside = [p for r, p, child in placed if child and room and r == room]
        tries = []
        if beside:
            x, y = min(p[0] for p in beside), min(p[1] for p in beside)
            tries = [block(max(p[0] for p in beside) + _CELL_X, y), block(x, max(p[1] for p in beside) + _CELL_Y)]
        lowest = max((p[1] for _, p, _ in placed), default=top)
        rows = int(max(0, lowest - top) // (_CELL_Y / 2)) + 1
        spots = next((b for b in tries if fits(b)), None) or next(
            (b for row in range(rows) for col in range(7) if fits(b := block(left + col * _CELL_X, top + row * _CELL_Y / 2))),
            None) or block(left, lowest + _SAME_FRAME_Y + _CELL_Y)
        for node, (x, y) in zip(devices, spots):
            node["x"], node["y"] = round(x), round(y)
            placed.append((room, (node["x"], node["y"]), True))
