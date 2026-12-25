"""The storage pools of TrueNAS (/api/v29/truenas-pools): how full they are and whether they are healthy."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from lannoc_common import open_url
from lannoc_metrics_probes import switched_on


def fetch_truenas_pools(settings: dict[str, Any], ws_call_fn: Any = None, timeout: float = 5.0) -> dict[str, Any]:
    """Fetch ZFS storage pools from TrueNAS SCALE (WebSocket JSON-RPC 2.0 + REST fallback)."""
    integ = settings.get("integrations") if isinstance(settings.get("integrations"), dict) else {}
    host = str(integ.get("truenasHost") or settings.get("truenasHost") or "").strip()
    api_key = str(integ.get("truenasApiKey") or settings.get("truenasApiKey") or "").strip()
    off = integ.get("switchesShown") and not switched_on(integ, "truenas")
    if off or not host or not api_key:
        return {"ok": False, "configured": False, "pools": [], "error": "TrueNAS not configured"}

    raw_pools: Any = None
    err_msg = ""

    # Try WebSocket JSON-RPC (TrueNAS SCALE 25.04+) first if helper provided
    if callable(ws_call_fn):
        try:
            ws_base = host if host.startswith(("http://", "https://")) else f"https://{host}"
            raw_pools = ws_call_fn(ws_base.rstrip("/"), api_key, "pool.query", [])
        except Exception as exc:
            err_msg = str(exc)

    # Fallback: REST /api/v2.0/pool
    if not isinstance(raw_pools, list):
        base = host if host.startswith(("http://", "https://")) else f"https://{host}"
        base = base.rstrip("/")
        # Never http:// on its own: the key would cross the network readable, and TrueNAS cancels a key it gets that way.
        try:
            req = urllib.request.Request(
                f"{base}/api/v2.0/pool",
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            )
            with open_url(req, timeout, insecure=True) as resp:
                raw_pools = json.loads(resp.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            err_msg = str(exc)

    if not isinstance(raw_pools, list):
        return {"ok": False, "configured": True, "host": host, "pools": [], "error": err_msg or "Unable to query TrueNAS pools"}

    pools: list[dict[str, Any]] = []
    for p in raw_pools:
        if not isinstance(p, dict):
            continue
        size = int(p.get("size") or 0)
        allocated = int(p.get("allocated") or 0)
        free = int(p.get("free") or max(0, size - allocated))
        used_pct = round((allocated / size) * 100.0, 1) if size > 0 else 0.0
        scan = p.get("scan") if isinstance(p.get("scan"), dict) else {}
        status = str(p.get("status") or "UNKNOWN").upper()
        healthy = bool(p.get("healthy", status == "ONLINE"))
        pools.append({
            "id": p.get("id"),
            "name": str(p.get("name") or "pool"),
            "status": status,
            "healthy": healthy,
            "sizeBytes": size,
            "usedBytes": allocated,
            "freeBytes": free,
            "usedPct": used_pct,
            "scrubState": str(scan.get("state") or ""),
            "scrubErrors": int(scan.get("errors") or 0),
        })

    return {
        "ok": True,
        "configured": True,
        "host": host,
        "pools": pools,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _route_truenas_pools(req: Any) -> None:
    saved = req.settings()
    try:
        from lannoc_ops import _truenas_ws_call as _tn_ws
    except Exception:
        _tn_ws = None
    req.send(200, fetch_truenas_pools(saved, ws_call_fn=_tn_ws))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v29/truenas-pools",     _route_truenas_pools,     None),
]
