"""Stale addresses (/api/v62/ipam/stale): devices on the map that have been gone for long."""
from __future__ import annotations

import datetime
import time
from typing import Any


def find_stale_reserved_ips(topology: dict[str, Any] | None, stale_days: int = 60) -> dict[str, Any]:
    now_ts = time.time()
    cutoff = now_ts - max(1, int(stale_days)) * 86400
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    stale: list[dict[str, Any]] = []
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        if n.get("online", True):
            continue
        ls = n.get("lastSeenTs") or n.get("last_seen_ts") or 0
        if not ls and n.get("lastSeen"):
            # nodes only carry an ISO "lastSeen", so this check never found anything
            try:
                dt = datetime.datetime.fromisoformat(str(n["lastSeen"]).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.astimezone()
                ls = dt.timestamp()
            except ValueError:
                ls = 0
        if isinstance(ls, (int, float)) and 0 < ls < cutoff:
            ip = str(n.get("ip") or ((n.get("ips") or [""])[0] if isinstance(n.get("ips"), list) else ""))
            stale.append({
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or ip or "Device"),
                "ip": ip,
                "mac": str(n.get("mac") or ""),
                "days_offline": int((now_ts - float(ls)) // 86400),
            })
    stale.sort(key=lambda x: -x["days_offline"])
    return {"ok": True, "stale_days": stale_days, "count": len(stale), "items": stale}


def _days(text: str) -> int:
    return max(1, min(3650, int(text))) if text.isdigit() else 60


def _route_stale(req: Any) -> None:
    req.send(200, find_stale_reserved_ips(req.topology(), stale_days=_days(req.query("days", "60"))))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v62/ipam/stale",      _route_stale, None),
]
