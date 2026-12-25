"""What the daily digest would say now (/api/v35/digest-preview)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any


def build_v35_digest_summary(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    from lannoc_wan_speedtest import list_v42_history
    speed_hist = [r for r in list_v42_history(data_dir, saved) if not r["error"] and r["downMbps"] > 0]
    latest_speed = speed_hist[-1] if speed_hist else None

    fiber_summary = None
    if (saved.get("fiberOnt") or {}).get("enabled"):
        try:
            from fiber_ont_client import fetch_fiber_overview
            fiber_summary = fetch_fiber_overview(saved)
        except Exception:
            fiber_summary = None

    audit_rows = []
    if (saved.get("businessMode") or {}).get("enabled"):
        try:
            from business_mode import list_sessions_and_audit
            audit_rows = (list_sessions_and_audit(saved).get("audit") or [])[:10]
        except Exception:
            audit_rows = []

    return {
        "ok": True,
        "latestSpeedtest": latest_speed,
        "speedtestCount": len(speed_hist),
        "fiberOnt": fiber_summary,
        "recentAudit": audit_rows,
        "generatedAt": int(time.time()),
    }


def _route_digest_preview(req: Any) -> None:
    try:
        saved = req.settings()
        req.send(200, build_v35_digest_summary(saved, req.data_dir))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v35/digest-preview",   _route_digest_preview,        None),
]
