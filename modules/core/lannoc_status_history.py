"""Daily up/down samples per device for the /status page (the 30-day bars and uptime %).

The event history keeps only the last few hundred events for the whole network, which is not enough to say how
each device did on each of the last 30 days. Here the background monitor samples every device's online state
every SAMPLE_EVERY_SEC seconds and counts, per UTC day, how many samples were up and how many down.

File: status_history.json = {"days": {"2026-12-15": {"<node id>": [up, down], ...}, ...}}, newest KEEP_DAYS days.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_common import read_json, write_json

SAMPLE_EVERY_SEC = 300
KEEP_DAYS = 31

_LOCK = threading.Lock()
_last_sample = 0.0


def _path(data_dir: Path) -> Path:
    return Path(data_dir) / "status_history.json"


def _today(now: float | None = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time(), tz=timezone.utc).strftime("%Y-%m-%d")


def record_sample(data_dir: Path, nodes: list[dict[str, Any]], now: float | None = None) -> None:
    """Count one sample for every device whose state is known (online True / False); unknown is not counted."""
    day = _today(now)
    with _LOCK:
        raw = read_json(_path(data_dir), {"days": {}})
        days = raw.get("days") if isinstance(raw, dict) and isinstance(raw.get("days"), dict) else {}
        bucket = days.setdefault(day, {})
        for n in nodes:
            nid = str(n.get("id") or "")
            if not nid or n.get("online") not in (True, False):
                continue
            if n.get("online") is False and n.get("mobileDevice"):
                continue  # mobile devices away from the premises do not lower uptime
            up_down = bucket.setdefault(nid, [0, 0])
            up_down[0 if n.get("online") is True else 1] += 1
        for old in sorted(days)[:-KEEP_DAYS]:
            days.pop(old, None)
        write_json(_path(data_dir), {"days": days})


def maybe_record(data_dir: Path, load_topology: Callable[[], dict[str, Any]]) -> bool:
    """Called from the background monitor every minute; samples at most every SAMPLE_EVERY_SEC seconds."""
    global _last_sample
    now = time.time()
    if now - _last_sample < SAMPLE_EVERY_SEC:
        return False
    _last_sample = now
    nodes = [n for n in ((load_topology() or {}).get("nodes") or []) if isinstance(n, dict)]
    record_sample(data_dir, nodes, now)
    return True


def device_history(data_dir: Path, days: int = 30, now: float | None = None) -> dict[str, dict[str, Any]]:
    """Per device: "bars" (oldest first, one per day: "ok", "partial", "down" or "none") and "uptime_pct" (None
    without samples)."""
    with _LOCK:
        raw = read_json(_path(data_dir), {"days": {}})
    stored = raw.get("days") if isinstance(raw, dict) and isinstance(raw.get("days"), dict) else {}
    end = datetime.fromtimestamp(now if now is not None else time.time(), tz=timezone.utc).date()
    dates = [(end - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    ids = {nid for d in dates for nid in (stored.get(d) or {})}
    out: dict[str, dict[str, Any]] = {}
    for nid in ids:
        bars: list[str] = []
        up_t = down_t = 0
        for d in dates:
            up, down = ((stored.get(d) or {}).get(nid) or [0, 0])[:2]
            up_t += up
            down_t += down
            if not up and not down:
                bars.append("none")
            elif not down:
                bars.append("ok")
            elif not up or down / (up + down) > 0.5:
                bars.append("down")
            else:
                bars.append("partial")
        total = up_t + down_t
        out[nid] = {"bars": bars, "uptime_pct": round(up_t / total * 100, 2) if total else None}
    return out
