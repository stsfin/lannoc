"""Mobile device away-mode helpers and bulk/suggestion routes (/api/map/mobile-devices).

A device marked ``mobileDevice: true`` (e.g. a laptop, phone, or tablet that leaves the premises)
is treated as *away* rather than faulted when it drops off the LAN: no offline alerts or incidents,
no self-healing or offline-flow triggers, and no health-score or uptime penalty.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from lannoc_common import first_node_ip


def is_mobile_device(node: Any) -> bool:
    return isinstance(node, dict) and bool(node.get("mobileDevice"))


def is_device_away(node: Any) -> bool:
    if not is_mobile_device(node):
        return False
    return node.get("online") is False or str(node.get("status") or "").strip().lower() in ("offline", "away")


def suggest_mobile_devices(
    topo: dict[str, Any],
    history_events: list[dict[str, Any]] | None = None,
    min_transitions: int = 4,
) -> list[dict[str, Any]]:
    """Suggest non-mobile devices that frequently go online/offline without auto-marking them."""
    nodes_by_id = {
        str(n.get("id") or ""): n
        for n in ((topo or {}).get("nodes") or [])
        if isinstance(n, dict) and n.get("id")
    }
    counts: Counter[str] = Counter()
    for ev in (history_events or []):
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("kind") or "").lower()
        if kind not in ("online", "offline", "critical_offline"):
            continue
        nid = str(ev.get("nodeId") or "")
        if nid and nid in nodes_by_id:
            counts[nid] += 1

    threshold = max(2, int(min_transitions))
    suggestions: list[dict[str, Any]] = []
    for nid, cnt in counts.most_common():
        if cnt < threshold:
            continue
        node = nodes_by_id[nid]
        if is_mobile_device(node):
            continue
        # Never suggest infrastructure core devices unless explicitly chosen by user
        cat = str(node.get("category") or "").lower()
        if cat in ("router", "wan", "switch", "firewall", "ups", "ap"):
            continue
        suggestions.append({
            "id": nid,
            "label": str(node.get("label") or nid),
            "ip": first_node_ip(node) or "",
            "category": cat,
            "transitions": cnt,
            "lastSeen": str(node.get("lastSeen") or ""),
        })
    return suggestions


def bulk_set_mobile(topo: dict[str, Any], node_ids: list[str], mobile: bool) -> dict[str, Any]:
    """Mark or unmark multiple topology nodes as mobile devices."""
    wanted = {str(x).strip() for x in (node_ids or []) if str(x).strip()}
    updated: list[str] = []
    for node in ((topo or {}).get("nodes") or []):
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        if nid in wanted:
            if mobile:
                node["mobileDevice"] = True
            else:
                node.pop("mobileDevice", None)
            updated.append(nid)
    return {"ok": True, "mobile": bool(mobile), "updated": updated, "count": len(updated)}


def _route_mobile_devices_get(req: Any) -> None:
    topo = req.topology()
    hist_svc = req.service("history")
    events = (hist_svc.get_payload().get("events") if hist_svc else []) or []
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    mobile_ids = [str(n.get("id") or "") for n in nodes if is_mobile_device(n) and n.get("id")]
    away = [
        {
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("id") or ""),
            "ip": first_node_ip(n) or "",
            "lastSeen": str(n.get("lastSeen") or ""),
        }
        for n in nodes
        if is_device_away(n)
    ]
    req.send(200, {
        "ok": True,
        "mobileNodeIds": mobile_ids,
        "awayDevices": away,
        "suggestions": suggest_mobile_devices(topo, events),
    })


def _route_mobile_devices_post(req: Any) -> None:
    body = req.body()
    node_ids = body.get("nodeIds") if isinstance(body.get("nodeIds"), list) else []
    if not node_ids and body.get("nodeId"):
        node_ids = [str(body.get("nodeId"))]
    if not node_ids:
        req.send(400, {"ok": False, "error_key": "v63ErrGone", "error": "nodeIds: which devices?"})
        return
    mobile = body.get("mobile", True) is True
    with req.service("scan_lock"):  # a scan saving its older copy of the map would undo it
        topo = req.topology()
        res = bulk_set_mobile(topo, [str(x) for x in node_ids], mobile)
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        req.service("save_topology")(topo)
    req.send(200, res)


ROUTES = [
    ("GET", "/api/map/mobile-devices", _route_mobile_devices_get, None),
    ("POST", "/api/map/mobile-devices", _route_mobile_devices_post, None),
]
