"""Cable links between floors."""
from __future__ import annotations

import secrets
from typing import Any

from lannoc_common import KeyedError, list_full


def _node_floor(node: dict[str, Any]) -> str:
    return str(node.get("floor") or node.get("building") or "").strip()


def list_risers(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = topology.get("nodes") or []
    links = topology.get("links") or []
    node_map = {str(n.get("id")): n for n in nodes if n.get("id")}
    floors = sorted({f for f in (_node_floor(n) for n in nodes) if f})

    manual_raw = (saved or {}).get("v43Risers")
    manual: list[dict[str, Any]] = []
    if isinstance(manual_raw, list):
        for r in manual_raw:
            if not isinstance(r, dict):
                continue
            fn = node_map.get(str(r.get("fromNodeId") or ""))
            tn = node_map.get(str(r.get("toNodeId") or ""))
            manual.append({
                "id": str(r.get("id") or ""),
                "label": str(r.get("label") or ""),
                "fromNodeId": str(r.get("fromNodeId") or ""),
                "fromLabel": str((fn or {}).get("label") or r.get("fromNodeId") or ""),
                "fromFloor": str(r.get("fromFloor") or _node_floor(fn or {})),
                "toNodeId": str(r.get("toNodeId") or ""),
                "toLabel": str((tn or {}).get("label") or r.get("toNodeId") or ""),
                "toFloor": str(r.get("toFloor") or _node_floor(tn or {})),
                "medium": str(r.get("medium") or ""),
                "speed": str(r.get("speed") or ""),
                "notes": str(r.get("notes") or ""),
                "auto": False,
            })

    seen_pairs = {(r["fromNodeId"], r["toNodeId"]) for r in manual} | {(r["toNodeId"], r["fromNodeId"]) for r in manual}
    auto_risers: list[dict[str, Any]] = []
    for lk in links:
        a = str(lk.get("from") or "")
        b = str(lk.get("to") or "")
        if not a or not b or (a, b) in seen_pairs:
            continue
        na, nb = node_map.get(a), node_map.get(b)
        if not na or not nb:
            continue
        fa, fb = _node_floor(na), _node_floor(nb)
        if fa and fb and fa != fb:
            seen_pairs.add((a, b))
            auto_risers.append({
                "id": f"auto_{a}_{b}",
                "label": f"{fa} ↔ {fb}",
                "fromNodeId": a,
                "fromLabel": str(na.get("label") or a),
                "fromFloor": fa,
                "toNodeId": b,
                "toLabel": str(nb.get("label") or b),
                "toFloor": fb,
                "medium": str(lk.get("type") or "uplink"),
                "speed": str(lk.get("speed") or ""),
                "notes": "",
                "auto": True,
            })

    infra_nodes = [
        {"id": str(n.get("id")), "label": str(n.get("label") or n.get("id")), "floor": _node_floor(n), "category": str(n.get("category") or "")}
        for n in nodes if n.get("id")
    ]
    infra_nodes.sort(key=lambda n: n["label"].lower())
    return {"risers": manual + auto_risers, "floors": floors, "nodes": infra_nodes}


def save_riser(saved: dict[str, Any], body: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """A riser between two devices of the map. An empty floor is taken from the device."""
    nodes = {str(n.get("id")): n for n in topology.get("nodes") or [] if n.get("id")}
    ends = [str(body.get(k) or "").strip() for k in ("fromNodeId", "toNodeId")]
    if ends[0] == ends[1] or not all(e in nodes for e in ends):
        raise KeyedError("v43ErrRiserNodes", "Choose two different devices that are on the map.")
    floors = []
    for end, field in zip(ends, ("fromFloor", "toFloor")):
        floor = str(body.get(field) or "").strip()[:50] or _node_floor(nodes[end])[:50]
        if not floor:
            name = str(nodes[end].get("label") or end)
            raise KeyedError("v43ErrRiserFloor", f"Enter the floor or building of {name}.", {"name": name})
        floors.append(floor)
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != str(body.get("id") or "")]
    if len(arr) >= 60:
        raise list_full(60)
    rec = {
        "id": str(body.get("id") or ("riser_" + secrets.token_hex(4))).strip()[:40],
        "label": str(body.get("label") or f"{floors[0]} ↔ {floors[1]}").strip()[:110],
        "fromNodeId": ends[0], "fromFloor": floors[0], "toNodeId": ends[1], "toFloor": floors[1],
        "medium": str(body.get("medium") or "").strip()[:40],
        "speed": str(body.get("speed") or "").strip()[:24],
        "notes": str(body.get("notes") or "").strip()[:160],
    }
    saved["v43Risers"] = [rec, *arr]
    return rec


def delete_riser(saved: dict[str, Any], riser_id: str) -> None:
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != str(riser_id)]
    saved["v43Risers"] = arr


def _route_risers_get(req: Any) -> None:
    req.send(200, {"ok": True, **list_risers(req.settings(), req.topology())})


def _route_risers_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    topo = req.topology()
    rec, cur = req.update_settings(lambda cur: (save_riser(cur, body, topo), dict(cur)))
    req.send(200, {"ok": True, "riser": rec, **list_risers(cur, topo)})


def _route_risers_delete(req: Any) -> None:
    body = req.body(allow_empty=False)

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        delete_riser(cur, str(body.get("id") or ""))
        return dict(cur)
    cur = req.update_settings(_mut)
    req.send(200, {"ok": True, **list_risers(cur, req.topology())})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v43/risers",               _route_risers_get,            None),
    ("POST", "/api/v43/risers",               _route_risers_post,           None),
    ("POST", "/api/v43/risers/delete",        _route_risers_delete,         None),
]
