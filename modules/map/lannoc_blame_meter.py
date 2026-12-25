"""Who uses the connection right now (/api/v46/blame-meter), from the flows of the NetFlow collector."""
from __future__ import annotations

from typing import Any, Dict

from lannoc_common import exact_now_iso, node_ips
from lannoc_netflow import per_ip_view


def get_blame_meter(topology: Dict[str, Any]) -> Dict[str, Any]:
    """Who used the most in the last five minutes, from the NetFlow / sFlow / IPFIX collector."""
    view = per_ip_view(topology)
    by_ip = {ip: n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) for ip in node_ips(n)}
    rows = [r for r in view.get("talkers") or [] if r.get("totalBytes")]
    top = max((r["totalBytes"] for r in rows), default=1)
    consumers = [{
        "ip": r["ip"],
        "label": r["label"],
        "nodeId": (by_ip.get(r["ip"]) or {}).get("id", ""),
        "bytes": r["totalBytes"],
        "mbps": round(r["kbps"] / 1000.0, 2),
        "source": "NetFlow",
        "sharePct": round(r["totalBytes"] / top * 100),
    } for r in rows[:12]]
    return {"ok": True, "consumers": consumers, "running": bool((view.get("collector") or {}).get("running")), "updatedAt": exact_now_iso()}


def route_v46_blame_meter(req: Any) -> None:
    req.send(200, get_blame_meter(req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v46/blame-meter", route_v46_blame_meter, "stats"),
]
