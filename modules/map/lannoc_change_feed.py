"""The change feed (/api/v38/changes): what happened on the network, from the history and the logs in one list."""
from __future__ import annotations

import datetime
import json
import pathlib
import time
from typing import Any


def _event_time(value: Any) -> float:
    """Seconds since 1970 of a time stored as a number or as text, or 0 when it cannot be read."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        return datetime.datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def build_network_change_feed(data_dir: pathlib.Path, days: int = 30, query: str = "") -> dict[str, Any]:
    cutoff = time.time() - max(1, int(days or 30)) * 86400
    q = str(query or "").strip().lower()
    events: list[dict[str, Any]] = []

    # 1. topology-changes.json / history.json
    for fname in ("topology-changes.json", "history.json"):
        p = data_dir / fname
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        items = raw if isinstance(raw, list) else (raw.get("events") or raw.get("changes") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            ts_val = it.get("ts") or it.get("timestamp") or ""
            ts_num = _event_time(ts_val)
            if ts_num and ts_num < cutoff:
                continue
            msg = str(it.get("message") or it.get("summary") or it.get("detail") or it.get("event") or "").strip()
            kind = str(it.get("type") or it.get("kind") or it.get("action") or "change").strip()
            node_id = str(it.get("nodeId") or it.get("id") or "").strip()
            label = str(it.get("label") or it.get("device") or it.get("name") or "").strip()
            if not msg and not label:
                continue
            hay = f"{kind} {label} {msg}".lower()
            if q and q not in hay:
                continue
            ts_str = (
                datetime.datetime.fromtimestamp(ts_num).strftime("%Y-%m-%d %H:%M")
                if ts_num else str(ts_val)[:19]
            )
            events.append({
                "ts": ts_str,
                "kind": kind,
                "nodeId": node_id,
                "label": label,
                "message": msg or kind,
            })

    events.sort(key=lambda e: e.get("ts") or "", reverse=True)
    return {"ok": True, "total": len(events), "events": events[:200]}


def _route_changes(req: Any) -> None:
    days_q = int(req.query("days", "30") or 30)
    q_txt = req.query("q", "")
    req.send(200, build_network_change_feed(req.data_dir, days=days_q, query=q_txt))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v38/changes",         _route_changes,         None),
]
