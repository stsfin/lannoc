"""Daily up/down samples per device for the /status page and Live Stats (the 30-day bars and uptime %).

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
    """Per device: "bars" (oldest first, one per day: "ok", "partial", "down" or "none"), "daily" (the same
    days in percent, None without samples), "uptime_pct" and "uptime7d" (None without samples)."""
    with _LOCK:
        raw = read_json(_path(data_dir), {"days": {}})
    stored = raw.get("days") if isinstance(raw, dict) and isinstance(raw.get("days"), dict) else {}
    end = datetime.fromtimestamp(now if now is not None else time.time(), tz=timezone.utc).date()
    dates = [(end - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    ids = {nid for d in dates for nid in (stored.get(d) or {})}
    out: dict[str, dict[str, Any]] = {}
    for nid in ids:
        bars: list[str] = []
        daily: list[float | None] = []
        up_t = down_t = 0
        for d in dates:
            up, down = ((stored.get(d) or {}).get(nid) or [0, 0])[:2]
            up_t += up
            down_t += down
            daily.append(round(up / (up + down) * 100, 1) if up or down else None)
            if not up and not down:
                bars.append("none")
            elif not down:
                bars.append("ok")
            elif not up or down / (up + down) > 0.5:
                bars.append("down")
            else:
                bars.append("partial")
        total = up_t + down_t
        week = [(stored.get(d) or {}).get(nid) or [0, 0] for d in dates[-7:]]
        up_w, all_w = sum(w[0] for w in week), sum(w[0] + w[1] for w in week)
        out[nid] = {"bars": bars, "daily": daily, "uptime_pct": round(up_t / total * 100, 2) if total else None,
                    "uptime7d": round(up_w / all_w * 100, 2) if all_w else None}
    return out


def _route_uptime(req: Any) -> None:
    """The last 30 days of the devices in ?nodes=id,id (Live Stats)."""
    wanted = set(str(req.query("nodes", "") or "").split(","))
    today = datetime.now(timezone.utc).date()
    req.send(200, {"ok": True, "dates": [(today - timedelta(days=i)).isoformat() for i in range(29, -1, -1)],
                   "devices": {nid: h for nid, h in device_history(req.data_dir).items() if nid in wanted}})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/uptime", _route_uptime, None),
]
