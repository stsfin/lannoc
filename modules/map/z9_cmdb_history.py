"""What changed on cables and racks. It is written beside the history of the devices, in device-history.json, under "cable:…" and "rack:…"."""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

from z9_cable_register import node_name
from z9_cables import cable_id, has_cable, link_ends
from z9_device_history import add_changes


def _now() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _cables(topo: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{ID of the connection: its ID as a cable and its two ends in words}"""
    by_id = {str(n["id"]): n for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    out = {}
    for link in topo.get("links") or []:
        if isinstance(link, dict) and link.get("id") and has_cable(link, by_id):
            ends = link_ends(link)
            words = [" ".join(x for x in (node_name(by_id.get(e) or {}, e), str(link.get(p) or "")) if x) for e, p in zip(ends, ("srcPort", "dstPort"))]
            out[str(link["id"])] = {"id": cable_id(link), "nodes": list(ends), "words": " ↔ ".join(words),
                                    "plugged": (*ends, str(link.get("srcPort") or ""), str(link.get("dstPort") or ""))}
    return out


def record_map_cables(data_dir: Path, before: dict[str, Any], after: dict[str, Any]) -> None:
    """Cables that were added, removed or plugged in elsewhere, and a new ID. A device that only got another name is no change of its cable."""
    old, new, ts = _cables(before), _cables(after), _now()
    found: dict[str, list[dict[str, Any]]] = {}

    def note(lid: str, field: str, was: str, now: str, cable: dict[str, Any], more: list[str] = ()) -> None:
        found.setdefault(f"cable:{lid}", []).append(
            {"ts": ts, "field": field, "from": was, "to": now, "name": cable["id"], "nodes": list(dict.fromkeys([*cable["nodes"], *more]))})

    for lid in old.keys() | new.keys():
        was, now = old.get(lid), new.get(lid)
        if not was:
            note(lid, "cable_added", "", now["words"], now)
        elif not now:
            note(lid, "cable_removed", "", was["words"], was)
        else:
            if was["plugged"] != now["plugged"]:
                note(lid, "cable_moved", was["words"], now["words"], now, was["nodes"])
            if was["id"] != now["id"]:
                note(lid, "item_id", was["id"], now["id"], now)
    add_changes(data_dir, found)


def _places(rack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for s in rack.get("slots") or []:
        side = " ⇄" if s.get("side") == "rear" else ""  # the rear of the rack
        out[str(s.get("nodeId") or s.get("id") or "")] = {"name": str(s.get("label") or ""), "at": f"U{s.get('startU')}{side}", "node": str(s.get("nodeId") or "")}
    return out


def record_racks(data_dir: Path, before: list[dict[str, Any]], after: list[dict[str, Any]], actor: str) -> None:
    """What was put into a rack, moved in it or taken out."""
    ts, old = _now(), {str(r.get("id")): r for r in before}
    found: dict[str, list[dict[str, Any]]] = {}
    for rack in after:
        was = old.get(str(rack.get("id")))
        if was is None:
            continue  # a new rack: what stands in it now is where its history starts
        rows = found.setdefault(f"rack:{rack['id']}", [])
        for field, key in (("name", "name"), ("item_id", "tag")):
            if str(was.get(key) or "") != str(rack.get(key) or ""):
                rows.append({"ts": ts, "field": field, "from": str(was.get(key) or ""), "to": str(rack.get(key) or ""), "by": actor})
        a, b = _places(was), _places(rack)
        for key in [*a, *(k for k in b if k not in a)]:
            x, y = a.get(key) or {}, b.get(key) or {}
            if x.get("at") != y.get("at"):
                rows.append({"ts": ts, "field": "mounted" if y else "unmounted", "from": x.get("at", ""), "to": y.get("at", ""),
                             "name": (y or x)["name"], "rack": str(rack.get("name") or ""), "nodes": [n for n in [(y or x)["node"]] if n], "by": actor})
    add_changes(data_dir, {k: v for k, v in found.items() if v})


_ENTRY = ("wallJack", "room", "patchPanel", "patchPort", "switchName", "switchPort", "cableType", "color", "vlan", "note")


def record_entry(data_dir: Path, before: dict[str, Any], after: dict[str, Any], actor: str) -> None:
    """A change in the cable book."""
    was, now = (" · ".join(str(e.get(k)) for k in _ENTRY if e.get(k)) for e in (before, after))
    eid = str((after or before).get("id") or "")
    rows = [{"ts": _now(), "field": "cable_book", "from": was, "to": now, "by": actor}] if was != now else []
    if before and after and str(before.get("cableId") or "") != str(after.get("cableId") or ""):
        rows.append({"ts": _now(), "field": "item_id", "from": str(before.get("cableId") or ""), "to": str(after.get("cableId") or ""), "by": actor})
    add_changes(data_dir, {f"cable:{eid}": rows} if rows else {})
