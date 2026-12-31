"""The port matrix (/api/v39/port-matrix): every cable with both of its ends, with QR codes for the labels."""
from __future__ import annotations

from typing import Any

from z9_cables import cable_id, cable_link, has_cable, link_ends


def build_port_matrix(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    rows: list[dict[str, Any]] = []
    for lk in links:
        if not has_cable(lk, by_id):
            continue
        src_id, dst_id = link_ends(lk)
        sn = by_id.get(src_id) or {}
        dn = by_id.get(dst_id) or {}
        rows.append({
            "cableId": cable_id(lk),
            "linkId": str(lk.get("id") or ""),
            "open": cable_link(str(lk.get("id") or ""), dst_id),
            "confirmed": bool(lk.get("confirmed")),
            "label": "" if lk.get("label") == "New?" else str(lk.get("label") or ""),  # "New?" is what a scan writes
            "srcId": src_id,
            "srcName": str(sn.get("label") or sn.get("name") or src_id),
            "srcPort": str(lk.get("srcPort") or "—"),
            "dstId": dst_id,
            "dstName": str(dn.get("label") or dn.get("name") or dst_id),
            "dstPort": str(lk.get("dstPort") or "—"),
            "dstIp": str(dn.get("ip") or ((dn.get("ips") or [""])[0])),
            "type": str(lk.get("type") or "ethernet"),
            "vlan": str(lk.get("vlan") or dn.get("vlan") or ""),
            "online": dn.get("online") if isinstance(dn.get("online"), bool) else None,
        })
    rows.sort(key=lambda r: (r["srcName"].lower(), r["srcPort"], r["dstName"].lower()))
    return {"ok": True, "rows": rows}


def _route_port_matrix(req: Any) -> None:
    res = build_port_matrix(req.topology())
    if req.query("qr") == "1":
        from z9_qr_code import qr_svg
        base = req.query("base")[:120]
        for r in res["rows"][:1000]:
            r["qr"] = qr_svg(base + r["open"], 72)
    req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v39/port-matrix",     _route_port_matrix,     None),
]
