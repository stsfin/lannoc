"""Z9 Control Center: the golden baseline: a snapshot of the devices and links of the map, and what has changed since.

The routes are in lannoc_baseline_routes.py. The alert about a drift goes out after every scan and sync that changed the map.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, local_now_iso, read_text_file, write_json


def baseline_path(topology_path: Any) -> Path:
    return Path(topology_path).parent / "baseline.json"


def _facts(n: dict[str, Any]) -> dict[str, Any]:
    """What is compared of a device."""
    return {
        "ips": sorted(str(x) for x in (n.get("ips") or []) if x),
        "mac": str(n.get("mac") or "").upper(),
        "ports": sorted(int(p) for p in (n.get("ports") or []) if str(p).isdigit()),
        "room": str(n.get("room") or ""),
        "vlan": str(n.get("vlan") or ""),
    }


def _nodes(topo: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(n["id"]): n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}


def _links(topo: dict[str, Any]) -> list[str]:
    return sorted({f"{x['from']}->{x['to']}:{x.get('type') or 'ethernet'}" for x in (topo.get("links") or [])
                   if isinstance(x, dict) and x.get("from") and x.get("to")})


def save_golden_baseline(path: Any, topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [{"id": nid, "label": str(n.get("label") or nid), **_facts(n)} for nid, n in _nodes(topo).items()]
    snap = {"savedAt": local_now_iso(), "nodes": nodes, "links": _links(topo)}
    write_json(Path(path), snap)
    return {"ok": True, "savedAt": snap["savedAt"], "nodeCount": len(nodes), "linkCount": len(snap["links"])}


def _read(path: Any) -> dict[str, Any] | None:
    if not Path(path).is_file():
        return None
    try:
        base = json.loads(read_text_file(Path(path)))
        if all(isinstance(base.get(k), list) for k in ("nodes", "links")):
            return base
    except (ValueError, AttributeError):
        pass
    raise KeyedError("baselineErrBroken", "The saved baseline is damaged. Pin the current map as the new baseline.")


def _show(value: Any) -> str:
    return ", ".join(str(x) for x in value) if isinstance(value, list) else str(value)


_NAMES = {"ips": "IP", "mac": "MAC", "ports": "Ports", "room": "Room", "vlan": "VLAN"}


def diff_golden_baseline(path: Any, topo: dict[str, Any]) -> dict[str, Any]:
    """What differs between the map and the baseline. "changes" holds English sentences for the reports, "details" the same in
    parts for the page."""
    base = _read(path)
    if base is None:
        return {"ok": False, "hasBaseline": False, "error_key": "baselineNone", "error": "No Golden Baseline pinned yet. Click Pin Current as Baseline below."}
    was, now = _nodes(base), _nodes(topo)

    def named(ids: list[str], nodes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"id": nid, "label": str(nodes[nid].get("label") or nid)} for nid in ids]

    changed = []
    for nid in was.keys() & now.keys():
        old, new = was[nid], _facts(now[nid])
        details = [{"what": k, "from": _show(old[k]), "to": _show(new[k])} for k in _NAMES if k in old and (old[k] or new[k]) and old[k] != new[k]]
        if details:
            changed.append({"id": nid, "label": str(now[nid].get("label") or nid), "details": details,
                            "changes": [f"{_NAMES[d['what']]}: {d['from'] or '—'} → {d['to'] or '—'}" for d in details]})

    def pair(link: str) -> tuple[Any, str]:
        """The same cable drawn from the other end is no change."""
        ends, _, kind = link.rpartition(":")
        a, _, b = ends.partition("->")
        return frozenset((a, b)), kind

    def wires(links: list[str]) -> list[str]:
        out = []
        for link in links:
            ends, _, kind = link.rpartition(":")
            a, b = (str((now.get(x) or was.get(x) or {}).get("label") or x) for x in ends.split("->", 1))
            out.append(f"{a} → {b} ({kind})")
        return sorted(out)
    old_links, new_links = ({pair(x): x for x in links if "->" in str(x)} for links in (base["links"], _links(topo)))
    return {
        "ok": True, "hasBaseline": True, "savedAt": base.get("savedAt"),
        "addedNodes": named([i for i in now if i not in was], now),
        "missingNodes": named([i for i in was if i not in now], was),
        "changedNodes": sorted(changed, key=lambda c: c["label"].lower()),
        "addedLinks": wires([x for k, x in new_links.items() if k not in old_links]),
        "missingLinks": wires([x for k, x in old_links.items() if k not in new_links]),
    }


def report_diff(topology_path: Any, topo: dict[str, Any]) -> dict[str, Any] | None:
    """The comparison for a report; None without a (readable) baseline, which is no reason to send no report."""
    try:
        diff = diff_golden_baseline(baseline_path(topology_path), topo)
    except KeyedError:
        return None
    return diff if diff["ok"] else None


def alert_on_drift(topology_path: Any, topo: dict[str, Any], notify: Callable[..., Any], now_iso: str) -> None:
    diff = report_diff(topology_path, topo)
    counts = [(len((diff or {}).get(key) or []), text) for key, text in (
        ("missingNodes", "missing node(s)"), ("addedNodes", "added node(s)"), ("changedNodes", "changed node(s)"),
        ("missingLinks", "missing link(s)"), ("addedLinks", "added link(s)"))]
    if any(n for n, _ in counts):
        notify("baseline_drift", "baseline", "Golden Baseline Drift", ", ".join(f"{n} {text}" for n, text in counts if n), now_iso)
