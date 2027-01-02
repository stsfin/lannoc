"""All cables in one list: the connections of the map with what the cable book says about them, and the cables that are only in the book."""
from __future__ import annotations

import re
from typing import Any

from z9_cables import cable_id, cable_link, has_cable, link_ends
from z9_common import first_node_ip

NOT_ON_MAP = "none"  # the linkId of an entry that somebody keeps apart from the map
_BOOK = ("wallJack", "room", "patchPanel", "patchPort", "cableType", "color", "note")


def node_name(node: dict[str, Any], fallback: str = "") -> str:
    return str(node.get("label") or node.get("name") or fallback)


def _port(value: Any) -> str:
    """4, P4, P04 and Port 4 are the same port."""
    text = str(value or "").strip().lower()
    found = re.fullmatch(r"(?:port|p)?[\s#-]*0*(\d+)", text)
    return found[1] if found else text


def _own(thing: dict[str, Any]) -> str:
    return str(thing.get("cableId") or "").strip()


def join_book(links: list[dict[str, Any]], book: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """{ID of a connection: its entry in the cable book}. What somebody has chosen counts first, then the same ID on both, then the
    same switch port. An entry that could be two cables is left alone."""
    free = {str(k["id"]): k for k in links if k.get("id")}
    joined: dict[str, dict[str, Any]] = {}
    rest = []
    for entry in book:
        want = str(entry.get("linkId") or "")
        if want in free:
            joined[want] = entry
            del free[want]
        elif not want:
            rest.append(entry)

    def same_id(entry: dict[str, Any], link: dict[str, Any]) -> bool:
        return bool(_own(entry)) and _own(entry).lower() == _own(link).lower()

    def same_port(entry: dict[str, Any], link: dict[str, Any]) -> bool:
        switch, port, node = str(entry.get("switchName") or "").strip().lower(), _port(entry.get("switchPort")), str(entry.get("nodeId") or "")
        if not switch or not port or (_own(entry) and _own(link)):
            return False
        a, b = link_ends(link)
        return any(node_name(by_id.get(end) or {}).strip().lower() == switch and _port(link.get(key)) == port and node in ("", other)
                   for end, key, other in ((a, "srcPort", b), (b, "dstPort", a)))

    for fits in (same_id, same_port):
        for entry in rest[:]:
            hits = [k for k, link in free.items() if fits(entry, link)]
            if len(hits) == 1:
                joined[hits[0]] = entry
                del free[hits[0]]
                rest.remove(entry)
    return joined


def _row_of_link(link: dict[str, Any], entry: dict[str, Any], by_id: dict[str, dict[str, Any]], cabling: dict[str, Any]) -> dict[str, Any]:
    src, dst = link_ends(link)
    far = by_id.get(dst) or {}
    return {
        "cableId": _own(link) or _own(entry) or cable_id(link),
        "ownId": bool(_own(link) or _own(entry)),
        "otherIds": [cable_id({**link, "cableId": ""}), *([_own(entry), str(entry["id"]).upper()] if entry else [])],
        "linkId": str(link.get("id") or ""),
        "mapId": _own(link),
        "bookId": str(entry.get("id") or ""),
        "open": cable_link(str(link.get("id") or ""), dst),
        "confirmed": bool(link.get("confirmed")),
        "label": "" if link.get("label") == "New?" else str(link.get("label") or ""),  # "New?" is what a scan writes
        "srcId": src,
        "srcName": node_name(by_id.get(src) or {}, src),
        "srcPort": str(link.get("srcPort") or "—"),
        "dstId": dst,
        "dstName": node_name(far, dst),
        "dstPort": str(link.get("dstPort") or "—"),
        "dstIp": str(far.get("ip") or ((far.get("ips") or [""])[0])),
        "type": str(link.get("type") or "ethernet"),
        "vlan": str(link.get("vlan") or far.get("vlan") or entry.get("vlan") or ""),
        "online": far.get("online") if isinstance(far.get("online"), bool) else None,
        **{k: str(entry.get(k) or cabling.get(k) or "") for k in _BOOK},
    }


def _row_of_entry(entry: dict[str, Any], by_id: dict[str, dict[str, Any]], by_name: dict[str, str]) -> dict[str, Any]:
    node = by_id.get(str(entry.get("nodeId") or "")) or {}
    printed = str(entry.get("id") or "").upper()
    return {
        "cableId": _own(entry) or printed,
        "ownId": bool(_own(entry)),
        "otherIds": [printed],
        "linkId": "",
        "apart": entry.get("linkId") == NOT_ON_MAP,
        "bookId": str(entry.get("id") or ""),
        "open": cable_link(str(entry.get("id") or ""), str(entry.get("nodeId") or "")),
        "confirmed": True,
        "label": "",
        "srcId": by_name.get(str(entry.get("switchName") or "").strip().lower(), ""),
        "srcName": str(entry.get("switchName") or ""),
        "srcPort": str(entry.get("switchPort") or "—"),
        "dstId": str(entry.get("nodeId") or ""),
        "dstName": node_name(node) or str(entry.get("deviceLabel") or ""),
        "dstPort": "—",
        "dstIp": first_node_ip(node),
        "type": str(entry.get("cableType") or ""),
        "vlan": str(entry.get("vlan") or ""),
        "online": node.get("online") if isinstance(node.get("online"), bool) else None,
        **{k: str(entry.get(k) or "") for k in _BOOK},
    }


def all_cables(topology: dict[str, Any], book: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row for each cable. linkId: its connection on the map, bookId: its entry in the cable book; one of them may be empty."""
    by_id = {str(n["id"]): n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    links = [k for k in (topology or {}).get("links") or [] if isinstance(k, dict) and has_cable(k, by_id)]
    joined = join_book(links, book, by_id)
    names: dict[str, list[str]] = {}
    for nid, n in by_id.items():
        names.setdefault(node_name(n).strip().lower(), []).append(nid)
    by_name = {name: ids[0] for name, ids in names.items() if name and len(ids) == 1}
    ends: dict[str, int] = {}
    for link in links:
        for end in link_ends(link):
            ends[end] = ends.get(end, 0) + 1

    def cabling(link: dict[str, Any]) -> dict[str, Any]:
        """What was written into the panel of the device at the end. With two cables nobody can tell which one it is about."""
        for end in reversed(link_ends(link)):
            noted = (by_id.get(end) or {}).get("layer1")
            if ends.get(end) == 1 and isinstance(noted, dict):
                return {**noted, "color": noted.get("cableColor")}
        return {}

    rows = [_row_of_link(link, joined.get(str(link.get("id") or "")) or {}, by_id, cabling(link)) for link in links]
    used = {id(e) for e in joined.values()}
    rows += [_row_of_entry(e, by_id, by_name) for e in book if id(e) not in used]
    rows.sort(key=lambda r: (r["srcName"].lower(), r["srcPort"], r["dstName"].lower()))
    return rows
