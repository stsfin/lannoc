"""The port matrix (/api/v39/port-matrix): every cable with both of its ends, with QR codes for the labels."""
from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from typing import Any


def build_port_matrix(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    rows: list[dict[str, Any]] = []
    # Cables only: Wi-Fi, mesh backhaul, virtual and Zigbee/Matter links are not something you label.
    wireless = ("wifi", "wireless", "wlan", "backhaul", "mesh", "virtual", "vpn", "zigbee", "matter", "thread", "bluetooth", "ble", "zwave", "z-wave")
    import hashlib as _hl
    for lk in links:
        if str(lk.get("type") or "ethernet").strip().lower() in wireless:
            continue
        src_id = str(lk.get("from") or lk.get("source") or "")
        dst_id = str(lk.get("to") or lk.get("target") or "")
        sn = by_id.get(src_id) or {}
        dn = by_id.get(dst_id) or {}
        # Stable id: it was the link's position in the list, so adding or removing a link renumbered printed labels.
        ends = sorted([f"{src_id}:{lk.get('srcPort') or ''}", f"{dst_id}:{lk.get('dstPort') or ''}"])
        cable_id = str(lk.get("cableId") or "").strip() or "CBL-" + _hl.sha1("|".join(ends).encode("utf-8")).hexdigest()[:6].upper()
        rows.append({
            "cableId": cable_id,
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
        # QR codes for printed cable labels (scan opens the far-end device)
        from lannoc_qr_code import qr_svg as _qr_svg
        base = req.query("base")[:120]
        made: dict[str, str] = {}
        for r in (res.get("rows") or [])[:1000]:
            dst = str(r.get("dstId") or "")
            if dst not in made:
                made[dst] = _qr_svg(f"{base}/?node={urllib.parse.quote(dst, safe='')}", 72)
            r["qr"] = made[dst]
    req.send(200, res)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/port-matrix",     _route_port_matrix,     None),
]
