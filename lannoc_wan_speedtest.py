#!/usr/bin/env python3
"""LAN NOC Phase 25.17 — Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker.

Pure-stdlib WAN throughput, idle/loaded latency, jitter, and bufferbloat grader
(A+..F) with contracted ISP SLA tracking and history for Stats & Executive Reports.
"""
from __future__ import annotations

import json
import socket
import ssl
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.RLock()
_CLOUDFLARE_DOWN_URL = "https://speed.cloudflare.com/__down?bytes=8000000"
_CLOUDFLARE_UP_URL = "https://speed.cloudflare.com/__up"
_PROBE_HOST = "speed.cloudflare.com"
_PROBE_PORT = 443


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "wan_speedtest.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _default_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "interval_hours": 6,
        "isp_name": "Primary WAN",
        "contracted_down_mbps": 100.0,
        "contracted_up_mbps": 50.0,
        "sla_min_pct": 80.0,
        "alert_on_sla_breach": True,
    }


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {"config": _default_config(), "history": [], "last_run_epoch": 0.0}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg = _default_config()
                if isinstance(raw.get("config"), dict):
                    cfg.update(raw["config"])
                base["config"] = cfg
                if isinstance(raw.get("history"), list):
                    base["history"] = [x for x in raw["history"] if isinstance(x, dict)][-500:]
                base["last_run_epoch"] = float(raw.get("last_run_epoch") or 0.0)
        except Exception:
            pass
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def grade_bufferbloat(bloat_ms: float) -> str:
    d = max(0.0, float(bloat_ms))
    if d <= 5.0:
        return "A+"
    if d <= 15.0:
        return "A"
    if d <= 30.0:
        return "B"
    if d <= 60.0:
        return "C"
    if d <= 150.0:
        return "D"
    return "F"


def _tcp_rtt_ms(host: str = _PROBE_HOST, port: int = _PROBE_PORT, timeout: float = 3.0) -> float | None:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.perf_counter() - t0) * 1000.0
    except Exception:
        return None


def measure_wan_live(timeout: float = 15.0) -> dict[str, Any]:
    """Run a live WAN speedtest + idle/loaded latency probe against Cloudflare edge."""
    # 1. Idle latency & jitter (5 TCP RTT samples)
    idle_samples = [r for r in (_tcp_rtt_ms() for _ in range(5)) if r is not None]
    if not idle_samples:
        return {"ok": False, "error": "Unable to reach WAN speedtest endpoint (offline or firewall blocked)"}
    idle_ms = round(sum(idle_samples) / len(idle_samples), 1)
    diffs = [abs(idle_samples[i] - idle_samples[i - 1]) for i in range(1, len(idle_samples))]
    jitter_ms = round(sum(diffs) / len(diffs), 1) if diffs else 0.0

    # Concurrent RTT sampler during transfer to measure bufferbloat under load
    loaded_samples: list[float] = []
    stop_ev = threading.Event()

    def _sampler():
        while not stop_ev.is_set():
            r = _tcp_rtt_ms(timeout=2.0)
            if r is not None:
                loaded_samples.append(r)
            stop_ev.wait(0.25)

    t_samp = threading.Thread(target=_sampler, daemon=True)
    t_samp.start()
    ctx = ssl.create_default_context()
    try:
        # 2. Download test (8 MB)
        req_d = urllib.request.Request(_CLOUDFLARE_DOWN_URL, headers={"User-Agent": "LAN-NOC-Speedtest/1.0"})
        t0 = time.perf_counter()
        total_d = 0
        with urllib.request.urlopen(req_d, timeout=timeout, context=ctx) as resp:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total_d += len(chunk)
        dt_d = max(0.05, time.perf_counter() - t0)
        down_mbps = round((total_d * 8.0) / (dt_d * 1_000_000.0), 2)

        # 3. Upload test (3 MB)
        payload = b"0" * 3_000_000
        req_u = urllib.request.Request(
            _CLOUDFLARE_UP_URL,
            data=payload,
            headers={"User-Agent": "LAN-NOC-Speedtest/1.0", "Content-Type": "application/octet-stream"},
            method="POST",
        )
        t1 = time.perf_counter()
        with urllib.request.urlopen(req_u, timeout=timeout, context=ctx) as resp:
            resp.read(256)
        dt_u = max(0.05, time.perf_counter() - t1)
        up_mbps = round((len(payload) * 8.0) / (dt_u * 1_000_000.0), 2)
    except Exception as exc:
        stop_ev.set()
        t_samp.join(timeout=1.0)
        return {"ok": False, "error": f"Speedtest transfer failed: {str(exc)[:160]}"}
    finally:
        stop_ev.set()
        t_samp.join(timeout=1.0)

    loaded_ms = round(sum(loaded_samples) / len(loaded_samples), 1) if loaded_samples else idle_ms
    bloat_ms = round(max(0.0, loaded_ms - idle_ms), 1)
    return {
        "ok": True,
        "down_mbps": down_mbps,
        "up_mbps": up_mbps,
        "idle_ms": idle_ms,
        "loaded_ms": loaded_ms,
        "bloat_ms": bloat_ms,
        "jitter_ms": jitter_ms,
        "grade": grade_bufferbloat(bloat_ms),
    }


def save_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        cfg = st["config"]
        if "enabled" in body:
            cfg["enabled"] = bool(body.get("enabled"))
        if "interval_hours" in body:
            try:
                cfg["interval_hours"] = max(1, min(168, int(body.get("interval_hours") or 6)))
            except (TypeError, ValueError):
                pass
        if "isp_name" in body:
            cfg["isp_name"] = str(body.get("isp_name") or "Primary WAN").strip()[:64] or "Primary WAN"
        for k, lo, hi in (("contracted_down_mbps", 1.0, 100000.0), ("contracted_up_mbps", 1.0, 100000.0), ("sla_min_pct", 10.0, 100.0)):
            if k in body:
                try:
                    cfg[k] = round(max(lo, min(hi, float(body.get(k)))), 1)
                except (TypeError, ValueError):
                    pass
        if "alert_on_sla_breach" in body:
            cfg["alert_on_sla_breach"] = bool(body.get("alert_on_sla_breach"))
        st["config"] = cfg
        _save(data_dir, st)
    return {"ok": True, "config": cfg}


def _compute_summary(cfg: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    if not history:
        return {
            "count": 0,
            "avg_down_mbps": 0.0,
            "avg_up_mbps": 0.0,
            "avg_idle_ms": 0.0,
            "avg_bloat_ms": 0.0,
            "sla_compliance_pct": 100.0,
            "latest": None,
        }
    n = len(history)
    sla_ok_cnt = sum(1 for h in history if h.get("sla_ok", True))
    return {
        "count": n,
        "avg_down_mbps": round(sum(float(h.get("down_mbps") or 0) for h in history) / n, 1),
        "avg_up_mbps": round(sum(float(h.get("up_mbps") or 0) for h in history) / n, 1),
        "avg_idle_ms": round(sum(float(h.get("idle_ms") or 0) for h in history) / n, 1),
        "avg_bloat_ms": round(sum(float(h.get("bloat_ms") or 0) for h in history) / n, 1),
        "sla_compliance_pct": round((sla_ok_cnt / n) * 100.0, 1),
        "latest": history[-1],
    }


def get_status(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    return {
        "ok": True,
        "config": st["config"],
        "summary": _compute_summary(st["config"], st["history"]),
        "history": list(reversed(st["history"][-60:])),
    }


def run_speedtest(
    data_dir: Path,
    source: str = "manual",
    probe_fn: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    raw = (probe_fn or measure_wan_live)()
    if not raw.get("ok"):
        return {"ok": False, "error": str(raw.get("error") or "Speedtest failed")}
    with _LOCK:
        st = _load(data_dir)
        cfg = st["config"]
        c_down = max(1.0, float(cfg.get("contracted_down_mbps") or 100.0))
        c_up = max(1.0, float(cfg.get("contracted_up_mbps") or 50.0))
        sla_min = float(cfg.get("sla_min_pct") or 80.0)
        down_mbps = round(float(raw.get("down_mbps") or 0.0), 2)
        up_mbps = round(float(raw.get("up_mbps") or 0.0), 2)
        idle_ms = round(float(raw.get("idle_ms") or 0.0), 1)
        loaded_ms = round(float(raw.get("loaded_ms") or idle_ms), 1)
        bloat_ms = round(float(raw.get("bloat_ms") if raw.get("bloat_ms") is not None else max(0.0, loaded_ms - idle_ms)), 1)
        jitter_ms = round(float(raw.get("jitter_ms") or 0.0), 1)
        down_pct = round((down_mbps / c_down) * 100.0, 1)
        up_pct = round((up_mbps / c_up) * 100.0, 1)
        sla_ok = (down_pct >= sla_min) and (up_pct >= sla_min)
        rec = {
            "ts": _now_iso(),
            "isp_name": str(cfg.get("isp_name") or "Primary WAN"),
            "down_mbps": down_mbps,
            "up_mbps": up_mbps,
            "idle_ms": idle_ms,
            "loaded_ms": loaded_ms,
            "bloat_ms": bloat_ms,
            "jitter_ms": jitter_ms,
            "grade": str(raw.get("grade") or grade_bufferbloat(bloat_ms)),
            "down_pct": down_pct,
            "up_pct": up_pct,
            "sla_ok": sla_ok,
            "source": str(source or "manual")[:24],
        }
        st["history"].append(rec)
        st["history"] = st["history"][-500:]
        st["last_run_epoch"] = time.time()
        _save(data_dir, st)
        summary = _compute_summary(cfg, st["history"])
    return {"ok": True, "result": rec, "summary": summary}


def clear_history(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        st["history"] = []
        _save(data_dir, st)
    return {"ok": True}


def maybe_run_scheduled(data_dir: Path, probe_fn: Callable[[], dict[str, Any]] | None = None) -> dict[str, Any] | None:
    with _LOCK:
        st = _load(data_dir)
        cfg = st["config"]
        if not cfg.get("enabled"):
            return None
        interval_sec = max(3600, int(cfg.get("interval_hours") or 6) * 3600)
        if time.time() - float(st.get("last_run_epoch") or 0.0) < interval_sec:
            return None
    return run_speedtest(data_dir, source="scheduled", probe_fn=probe_fn)
