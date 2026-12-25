"""Z9 Control Center: what the smart-home hub clients (DIRIGERA, Hue, Homey, Home Assistant) share when they write the map,
and the errors they raise."""
from __future__ import annotations

import ipaddress
import json
import urllib.error
from typing import Any

from lannoc_common import KeyedError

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
           "x": round(x), "y": round(y), "online": True, "lastSeen": now_iso, "smartHub": True}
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


def place_new_hub_devices_by_room(
    new_nodes: list[dict[str, Any]],
    hub_x: float,
    hub_y: float,
    existing_nodes: list[Any] | None = None,
    hub_id: str = "",
) -> None:
    """Place newly added hub devices room by room in non-overlapping blocks.

    Each room gets its own rectangular grid with enough margin between rooms that
    the Zigbee/Matter sub-map's room frames and headers never overlap each other.
    Existing nodes on the map are never moved.
    """
    if not new_nodes:
        return
    cell_x, cell_y = 185, 98
    room_gap_x, room_gap_y = 110, 120
    max_band_w = 1150

    groups: dict[str, list[dict[str, Any]]] = {}
    for n in new_nodes:
        rm = str(n.get("room") or "").strip()
        groups.setdefault(rm, []).append(n)
    ordered_rooms = sorted(groups.keys(), key=lambda r: (r == "", r.lower()))

    base_x = int(round(hub_x)) - 360
    base_y = int(round(hub_y)) + 160
    if existing_nodes and hub_id:
        new_ids = {id(n) for n in new_nodes}
        prior_ys = [
            coord(n, "y", 0)
            for n in existing_nodes
            if isinstance(n, dict) and id(n) not in new_ids and str(n.get("hubId") or "") == hub_id
        ]
        if prior_ys:
            base_y = max(base_y, int(round(max(prior_ys))) + room_gap_y)

    cur_x = base_x
    cur_y = base_y
    band_h = 0
    for rm in ordered_rooms:
        devs = groups[rm]
        cols = min(4 if len(devs) > 9 else 3, max(1, len(devs)))
        rows = (len(devs) + cols - 1) // cols
        block_w = cols * cell_x
        block_h = rows * cell_y
        if cur_x > base_x and (cur_x - base_x) + block_w > max_band_w:
            cur_x = base_x
            cur_y += band_h + room_gap_y
            band_h = 0
        for idx, node in enumerate(devs):
            node["x"] = cur_x + (idx % cols) * cell_x
            node["y"] = cur_y + (idx // cols) * cell_y
        cur_x += block_w + room_gap_x
        band_h = max(band_h, block_h)
