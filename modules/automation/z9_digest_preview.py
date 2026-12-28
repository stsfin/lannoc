"""What the daily digest would say now (/api/v35/digest-preview)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any


def build_v35_digest_summary(saved: dict[str, Any], data_dir: Path, may_read_audit: bool = False) -> dict[str, Any]:
    from z9_wan_speedtest import list_v42_history
    speed_hist = [r for r in list_v42_history(data_dir, saved) if not r["error"] and r["downMbps"] > 0]
    latest_speed = speed_hist[-1] if speed_hist else None

    fiber_summary = None
    if (saved.get("fiberOnt") or {}).get("enabled"):
        try:
            from fiber_ont_client import fetch_fiber_overview
            fiber_summary = fetch_fiber_overview(saved)
        except Exception:
            fiber_summary = None

    # Only how many: the lines name people and addresses, and Audit shows them to those who may read them.
    audit_count = 0
    if may_read_audit and (saved.get("businessMode") or {}).get("enabled"):
        from business_mode import list_sessions_and_audit
        audit_count = min(10, len(list_sessions_and_audit(saved).get("audit") or []))

    return {
        "ok": True,
        "latestSpeedtest": latest_speed,
        "speedtestCount": len(speed_hist),
        "fiberOnt": fiber_summary,
        "auditCount": audit_count,
        "generatedAt": int(time.time()),
    }


def _route_digest_preview(req: Any) -> None:
    try:
        from business_mode import _allowed
        req.send(200, build_v35_digest_summary(req.settings(), req.data_dir, _allowed(req, "audit:read")))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v35/digest-preview",   _route_digest_preview,        None),
]
