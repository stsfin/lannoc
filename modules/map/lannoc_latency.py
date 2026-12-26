"""Per-node latency, packet-loss, and jitter history."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import active_map_file, read_json as _read_json, write_json as _write_json

_LATENCY_LOCK = threading.Lock()
_KEEP_UNUSED_SEC = 7 * 86400
_LATENCY_CACHE: dict[str, list[dict[str, Any]]] = {}


def record_latency_sample(
    data_dir: Path,
    ip: str,
    rtt_ms: float | None,
    alive: bool,
    loss_pct: float | None = None,
    flush: bool = False,
) -> None:
    ip_s = str(ip or "").strip()
    if not ip_s:
        return
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        if not _LATENCY_CACHE and hist_path.exists():
            loaded = _read_json(hist_path, {})
            if isinstance(loaded, dict):
                _LATENCY_CACHE.update(loaded)
        series = _LATENCY_CACHE.setdefault(ip_s, [])
        series.append({
            "ts": int(time.time()),
            "rttMs": round(float(rtt_ms), 2) if rtt_ms is not None else None,
            "alive": bool(alive),
            "lossPct": round(float(loss_pct), 1) if loss_pct is not None else (0.0 if alive else 100.0),
        })
        if len(series) > 60:
            del series[:-60]
        if flush:
            _write_json(hist_path, _LATENCY_CACHE)


def flush_latency_history(data_dir: Path, on_map: set[str] | None = None) -> None:
    """Saves the samples. With the addresses on the map: another address goes a week after its last sample."""
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        old = time.time() - _KEEP_UNUSED_SEC
        for ip in [ip for ip, rows in _LATENCY_CACHE.items() if on_map and ip not in on_map and (not rows or rows[-1].get("ts", 0) < old)]:
            del _LATENCY_CACHE[ip]
        if _LATENCY_CACHE:
            _write_json(hist_path, _LATENCY_CACHE)


def _summarize_latency(samples: list[dict[str, Any]]) -> dict[str, Any]:
    if not samples:
        return {"count": 0, "avgMs": None, "minMs": None, "maxMs": None, "jitterMs": None, "lossPct": 0.0, "points": []}
    rtts = [s["rttMs"] for s in samples if s.get("rttMs") is not None]
    down_cnt = sum(1 for s in samples if not s.get("alive"))
    loss_pct = round((down_cnt / len(samples)) * 100.0, 1)
    jitter = None
    if len(rtts) >= 2:
        diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
        jitter = round(sum(diffs) / len(diffs), 2)
    return {
        "count": len(samples),
        "avgMs": round(sum(rtts) / len(rtts), 2) if rtts else None,
        "minMs": round(min(rtts), 2) if rtts else None,
        "maxMs": round(max(rtts), 2) if rtts else None,
        "jitterMs": jitter,
        "lossPct": loss_pct,
        "points": [s.get("rttMs") for s in samples[-30:]],
    }


def get_latency_history(data_dir: Path, ip: str = "") -> dict[str, Any]:
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        if not _LATENCY_CACHE and hist_path.exists():
            loaded = _read_json(hist_path, {})
            if isinstance(loaded, dict):
                _LATENCY_CACHE.update(loaded)
        if not _LATENCY_CACHE:
            topo = _read_json(active_map_file(data_dir), {})
            now_ts = int(time.time())
            for n in (topo.get("nodes") or []) if isinstance(topo, dict) else []:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or "").strip()
                if not ip_s and isinstance(n.get("ips"), list) and n["ips"]:
                    ip_s = str(n["ips"][0] or "").strip()
                if not ip_s:
                    continue
                alive = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
                rtt = n.get("pingMs") if alive else None
                if rtt is None and alive:
                    rtt = n.get("latencyMs")
                _LATENCY_CACHE[ip_s] = [{
                    "ts": now_ts,
                    "rttMs": round(float(rtt), 2) if rtt is not None else None,
                    "alive": alive,
                    "lossPct": 0.0 if alive else 100.0,
                }]
        if ip:
            samples = list(_LATENCY_CACHE.get(ip, []))
            return {"ok": True, "ip": ip, "summary": _summarize_latency(samples), "samples": samples}
        summaries = {k: _summarize_latency(v) for k, v in _LATENCY_CACHE.items()}
        return {"ok": True, "summaries": summaries}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_get(req: Any) -> None:
    req.send(200, get_latency_history(req.data_dir, req.query("ip")))


ROUTES = [
    ("GET", "/api/noc/latency", route_get, "stats"),
]
