#!/usr/bin/env python3
"""Z9 Control Center — Unified WAN Speedtest, Bufferbloat, ISP SLA & Speedtest Tracker Store.

Single store (`DATA_DIR/wan_speedtest.json`) backing all WAN speedtest UIs and APIs:
  - RMM Ops & Radars (`/api/v56/wan-speedtest*`): full throughput, idle/loaded RTT, bufferbloat, SLA %
  - Stats WAN Speedtest card & Map overlay (`/api/v42/speedtest*`)
  - Stats ISP Speedtest button & external Speedtest Tracker sync (`/api/isp-speedtest`, `/api/speedtest-tracker/*`)

Legacy stores (`isp-speed.json` and `settings.json["v42SpeedHistory"]`) are migrated in once
without deleting the old data (`isp-speed.json` is renamed to `isp-speed.json.migrated`).
"""
from __future__ import annotations

import json
import socket
import ssl
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http import HTTPStatus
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
    base: dict[str, Any] = {
        "config": _default_config(),
        "history": [],
        "last_run_epoch": 0.0,
        "migrated_sources": [],
    }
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
                if isinstance(raw.get("migrated_sources"), list):
                    base["migrated_sources"] = [str(x) for x in raw["migrated_sources"] if x]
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


def _build_record(cfg: dict[str, Any], raw: dict[str, Any], source: str = "manual") -> dict[str, Any]:
    c_down = max(1.0, float(cfg.get("contracted_down_mbps") or 100.0))
    c_up = max(1.0, float(cfg.get("contracted_up_mbps") or 50.0))
    sla_min = float(cfg.get("sla_min_pct") or 80.0)
    down_mbps = round(float(raw.get("down_mbps") if raw.get("down_mbps") is not None else (raw.get("mbps") or raw.get("downMbps") or 0.0)), 2)
    up_raw = raw.get("up_mbps") if raw.get("up_mbps") is not None else raw.get("uploadMbps")
    up_mbps = round(float(up_raw), 2) if up_raw not in (None, "") else 0.0
    lat_raw = raw.get("idle_ms") if raw.get("idle_ms") is not None else (raw.get("latencyMs") if raw.get("latencyMs") is not None else raw.get("pingMs"))
    idle_ms = round(float(lat_raw), 1) if lat_raw not in (None, "") else 0.0
    loaded_ms = round(float(raw.get("loaded_ms") if raw.get("loaded_ms") is not None else idle_ms), 1)
    bloat_ms = round(float(raw.get("bloat_ms") if raw.get("bloat_ms") is not None else max(0.0, loaded_ms - idle_ms)), 1)
    jitter_ms = round(float(raw.get("jitter_ms") or 0.0), 1)
    down_pct = round((down_mbps / c_down) * 100.0, 1)
    up_pct = round((up_mbps / c_up) * 100.0, 1) if up_raw not in (None, "") else down_pct
    sla_ok = (down_pct >= sla_min) and (up_pct >= sla_min)
    rec: dict[str, Any] = {
        "ts": str(raw.get("ts") or _now_iso()),
        "isp_name": str(raw.get("isp_name") or cfg.get("isp_name") or "Primary WAN"),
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
        "source": str(raw.get("source") or source or "manual")[:24],
    }
    if raw.get("server"):
        rec["server"] = str(raw["server"])[:80]
    if raw.get("bytes"):
        try:
            rec["bytes"] = int(raw["bytes"])
        except (TypeError, ValueError):
            pass
    if raw.get("error"):
        rec["error"] = str(raw["error"])[:160]
    return rec


def _dedup_key(rec: dict[str, Any]) -> tuple[str, float, str]:
    return (str(rec.get("ts") or ""), round(float(rec.get("down_mbps") or 0.0), 2), str(rec.get("source") or ""))


def _ts_epoch(ts: Any) -> float:
    """Sort key for a sample's time. The old stores wrote UTC with Z, ISO with an offset, and local time
    with no zone ("2026-12-05 10:00", the v42 card); a zone-less time is read as local time.
    Unreadable times sort first, so they never become "latest"."""
    s = str(ts or "").strip()
    if not s:
        return 0.0
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    try:
        return dt.timestamp()  # naive -> local time
    except (OverflowError, OSError, ValueError):
        return 0.0


def _in_time_order(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Oldest first; "latest" is the last entry. Stable, so equal times keep their order."""
    return sorted(history, key=lambda h: _ts_epoch(h.get("ts")))


def _ensure_migrated(data_dir: Path, saved_settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """One-time non-destructive import of legacy `isp-speed.json` and `settings.json["v42SpeedHistory"]`."""
    with _LOCK:
        st = _load(data_dir)
        changed = False
        existing = {_dedup_key(h) for h in st["history"]}

        # 1. Legacy isp-speed.json (kept as isp-speed.json.migrated)
        isp_src = Path(data_dir) / "isp-speed.json"
        if isp_src.is_file():
            try:
                rows = json.loads(isp_src.read_text(encoding="utf-8"))
                if isinstance(rows, list):
                    moved = 0
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        rec = _build_record(st["config"], row, source=str(row.get("source") or "isp-legacy"))
                        k = _dedup_key(rec)
                        if k not in existing:
                            st["history"].append(rec)
                            existing.add(k)
                            moved += 1
                    isp_src.replace(Path(data_dir) / "isp-speed.json.migrated")
                    if "isp-speed.json" not in st["migrated_sources"]:
                        st["migrated_sources"].append("isp-speed.json")
                    changed = True
                    print(f"[wan-speedtest] moved {moved} sample(s) from isp-speed.json", flush=True)
            except Exception as exc:
                print(f"[wan-speedtest] isp-speed.json not moved, unreadable: {exc}", flush=True)

        # 2. Legacy settings.json["v42SpeedHistory"] (left untouched in settings.json; flagged here)
        if isinstance(saved_settings, dict) and "v42SpeedHistory" not in st["migrated_sources"]:
            v42_rows = saved_settings.get("v42SpeedHistory")
            if isinstance(v42_rows, list) and v42_rows:
                moved = 0
                for row in v42_rows:
                    if not isinstance(row, dict):
                        continue
                    rec = _build_record(st["config"], row, source="v42-legacy")
                    k = _dedup_key(rec)
                    if k not in existing:
                        st["history"].append(rec)
                        existing.add(k)
                        moved += 1
                st["migrated_sources"].append("v42SpeedHistory")
                changed = True
                print(f"[wan-speedtest] moved {moved} sample(s) from v42SpeedHistory", flush=True)

        # 3. Legacy v62_bufferbloat.json, a second store that only the API filled (kept as .migrated)
        bloat_src = Path(data_dir) / "v62_bufferbloat.json"
        if bloat_src.is_file():
            try:
                for row in json.loads(bloat_src.read_text(encoding="utf-8")).get("samples") or []:
                    rec = _build_record(st["config"], {"ts": row.get("ts"), "isp_name": row.get("isp"), "down_mbps": row.get("download_mbps"), "up_mbps": row.get("upload_mbps"),
                                                       "idle_ms": row.get("unloaded_ms"), "loaded_ms": row.get("loaded_ms")}, source="api")
                    k = _dedup_key(rec)
                    if k not in existing:
                        st["history"].append(rec)
                        existing.add(k)
                bloat_src.replace(Path(data_dir) / "v62_bufferbloat.json.migrated")
                changed = True
            except (OSError, ValueError, AttributeError, TypeError) as exc:
                print(f"[wan-speedtest] v62_bufferbloat.json not moved, unreadable: {exc}", flush=True)

        # Keep time order (also repairs a store that an earlier version of this migration left out of order).
        ordered = _in_time_order(st["history"])
        if ordered != st["history"]:
            st["history"] = ordered
            changed = True
        if changed:
            st["history"] = st["history"][-500:]
            _save(data_dir, st)
        return st


def record_samples(data_dir: Path, entries: list[dict[str, Any]], source: str = "manual",
                   saved_settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Append one or more speedtest samples to the unified store (deduplicated)."""
    with _LOCK:
        st = _ensure_migrated(data_dir, saved_settings)
        existing = {_dedup_key(h) for h in st["history"]}
        added: list[dict[str, Any]] = []
        for row in entries:
            if not isinstance(row, dict):
                continue
            rec = _build_record(st["config"], row, source=source)
            k = _dedup_key(rec)
            if k not in existing:
                st["history"].append(rec)
                existing.add(k)
                added.append(rec)
        if added:
            st["history"] = _in_time_order(st["history"])[-500:]
            st["last_run_epoch"] = time.time()
            _save(data_dir, st)
        return added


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
        req_d = urllib.request.Request(_CLOUDFLARE_DOWN_URL, headers={"User-Agent": "Z9-Control-Center-Speedtest/1.0"})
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
            headers={"User-Agent": "Z9-Control-Center-Speedtest/1.0", "Content-Type": "application/octet-stream"},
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
        "bytes": total_d,
        "grade": grade_bufferbloat(bloat_ms),
    }


def save_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        st = _ensure_migrated(data_dir)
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


def get_status(data_dir: Path, saved_settings: dict[str, Any] | None = None) -> dict[str, Any]:
    with _LOCK:
        st = _ensure_migrated(data_dir, saved_settings)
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
    saved_settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw = (probe_fn or measure_wan_live)()
    if not raw.get("ok"):
        return {"ok": False, "error": str(raw.get("error") or "Speedtest failed")}
    with _LOCK:
        st = _ensure_migrated(data_dir, saved_settings)
        rec = _build_record(st["config"], raw, source=source)
        st["history"].append(rec)
        st["history"] = st["history"][-500:]
        st["last_run_epoch"] = time.time()
        _save(data_dir, st)
        summary = _compute_summary(st["config"], st["history"])
    return {"ok": True, "result": rec, "summary": summary}


def clear_history(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _ensure_migrated(data_dir)
        st["history"] = []
        _save(data_dir, st)
    return {"ok": True}


def maybe_run_scheduled(data_dir: Path, probe_fn: Callable[[], dict[str, Any]] | None = None) -> dict[str, Any] | None:
    with _LOCK:
        st = _ensure_migrated(data_dir)
        cfg = st["config"]
        if not cfg.get("enabled"):
            return None
        interval_sec = max(3600, int(cfg.get("interval_hours") or 6) * 3600)
        if time.time() - float(st.get("last_run_epoch") or 0.0) < interval_sec:
            return None
    return run_speedtest(data_dir, source="scheduled", probe_fn=probe_fn)


def start_speedtest_scheduler(
    data_dir: Path,
    stop_event: threading.Event,
    log: Callable[[str], None] | None = None,
    poll_sec: float = 900.0,
) -> threading.Thread:
    """Background daemon that invokes maybe_run_scheduled() when scheduled WAN speedtests are enabled."""
    def _loop() -> None:
        while not stop_event.wait(poll_sec):
            try:
                res = maybe_run_scheduled(data_dir)
                if res and log:
                    if res.get("ok"):
                        r = res.get("result") or {}
                        log(f"Scheduled WAN speedtest: {r.get('down_mbps')}↓ / {r.get('up_mbps')}↑ Mbps (grade {r.get('grade')})")
                    else:
                        log(f"Scheduled WAN speedtest failed: {res.get('error')}")
            except Exception as exc:
                if log:
                    log(f"Scheduled WAN speedtest error: {exc}")

    th = threading.Thread(target=_loop, name="lannoc-wan-speedtest-sched", daemon=True)
    th.start()
    return th


# ── Compatibility views for /api/v42/speedtest* and /api/isp-speedtest ──────

def _to_v42_entry(rec: dict[str, Any]) -> dict[str, Any]:
    ts = str(rec.get("ts") or "")
    short_ts = ts[:16].replace("T", " ") if len(ts) >= 16 else ts
    return {
        "ts": short_ts,
        "pingMs": round(float(rec.get("idle_ms") or 0.0), 1),
        "downMbps": round(float(rec.get("down_mbps") or 0.0), 1),
        "error": str(rec.get("error") or ""),
    }


def _to_isp_entry(rec: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "ts": str(rec.get("ts") or ""),
        "mbps": round(float(rec.get("down_mbps") or 0.0), 2),
        "uploadMbps": round(float(rec.get("up_mbps") or 0.0), 2) if rec.get("up_mbps") is not None else None,
        "latencyMs": round(float(rec.get("idle_ms") or 0.0), 1),
    }
    if rec.get("bytes") is not None:
        out["bytes"] = int(rec["bytes"])
    if rec.get("server"):
        out["server"] = str(rec["server"])
    if rec.get("source"):
        out["source"] = str(rec["source"])
    return out


def list_v42_history(data_dir: Path, saved_settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    with _LOCK:
        st = _ensure_migrated(data_dir, saved_settings)
        return [_to_v42_entry(r) for r in st["history"][-24:]]


def run_v42_speedtest(data_dir: Path, saved_settings: dict[str, Any] | None = None,
                      probe_fn: Callable[[], dict[str, Any]] | None = None) -> dict[str, Any]:
    res = run_speedtest(data_dir, source="v42", probe_fn=probe_fn, saved_settings=saved_settings)
    hist = list_v42_history(data_dir, saved_settings)
    if not res.get("ok"):
        err_rec = {"ts": _now_iso()[:16].replace("T", " "), "pingMs": -1.0, "downMbps": 0.0, "error": str(res.get("error") or "Speedtest failed")}
        return {"ok": True, "latest": err_rec, "history": hist}
    return {"ok": True, "latest": _to_v42_entry(res["result"]), "history": hist}


def run_isp_compat(data_dir: Path, sample_only: bool = False, saved_settings: dict[str, Any] | None = None,
                   probe_fn: Callable[[], dict[str, Any]] | None = None) -> dict[str, Any]:
    if sample_only:
        with _LOCK:
            st = _ensure_migrated(data_dir, saved_settings)
            return {"ok": True, "history": [_to_isp_entry(r) for r in st["history"][-30:]]}
    res = run_speedtest(data_dir, source="isp", probe_fn=probe_fn, saved_settings=saved_settings)
    if not res.get("ok"):
        raise RuntimeError(str(res.get("error") or "Speedtest failed"))
    with _LOCK:
        st = _load(data_dir)
        hist = [_to_isp_entry(r) for r in st["history"][-30:]]
    latest = _to_isp_entry(res["result"])
    return {"ok": True, **latest, "history": hist}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def _parse_port_safe(val: Any, default: int) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except (TypeError, ValueError):
        return default


def route_wan_status(req: Any) -> None:
    req.send(200, get_status(req.data_dir, saved_settings=req.settings()))


def route_wan_config(req: Any) -> None:
    req.send(200, save_config(req.data_dir, req.body()))


def route_wan_run(req: Any) -> None:
    res = run_speedtest(req.data_dir, source="manual", saved_settings=req.settings())
    req.send(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_GATEWAY, res)


def route_wan_clear(req: Any) -> None:
    req.send(200, clear_history(req.data_dir))


def route_v42_get(req: Any) -> None:
    req.send(200, {"ok": True, "history": list_v42_history(req.data_dir, saved_settings=req.settings())})


def route_v42_run(req: Any) -> None:
    req.send(200, run_v42_speedtest(req.data_dir, saved_settings=req.settings()))


def route_isp_speedtest(req: Any) -> None:
    try:
        body = req.body(allow_empty=True)
        sample_only = body.get("action") == "history"
        saved = req.settings()
        st_cfg = saved.get("speedtestTracker")
        if not sample_only and isinstance(st_cfg, dict) and st_cfg.get("useForIspTest") and st_cfg.get("host"):
            import lannoc_ops
            res = lannoc_ops.fetch_speedtest_tracker(
                str(st_cfg.get("host")),
                port=_parse_port_safe(st_cfg.get("port", 80), 80),
                use_https=bool(st_cfg.get("https", False)),
                token=str(st_cfg.get("token") or ""),
                history_path="",
            )
            if res.get("ok") and isinstance(res.get("history"), list):
                record_samples(req.data_dir, res["history"], source="speedtest-tracker", saved_settings=saved)
            req.send(200, res)
            return
        req.send(200, run_isp_compat(req.data_dir, sample_only=sample_only, saved_settings=saved))
    except Exception as exc:
        req.send(200, {"ok": False, "error": str(exc)})


def _handle_tracker(req: Any, sync: bool) -> None:
    import lannoc_ops
    body = req.body(allow_empty=True)
    saved = req.settings()
    st_cfg = saved.get("speedtestTracker") if isinstance(saved.get("speedtestTracker"), dict) else {}
    inc = (body.get("speedtestTracker") if isinstance(body.get("speedtestTracker"), dict) else body)
    host = str(inc.get("host") or st_cfg.get("host") or "").strip()
    if not host:
        req.send(200, {"ok": False, "error": "Host / IP is required.", "error_key": "ui.rosHostRequired"})
        return
    https = bool(inc["https"]) if "https" in inc and inc["https"] is not None else bool(st_cfg.get("https", False))
    port = _parse_port_safe(inc.get("port") if inc.get("port") not in (None, "") else st_cfg.get("port", 80), 443 if https else 80)
    tok = str(inc.get("token") or st_cfg.get("token") or "").strip()
    res = lannoc_ops.fetch_speedtest_tracker(host, port=port, use_https=https, token=tok, history_path="")
    if sync and res.get("ok") and isinstance(res.get("history"), list):
        record_samples(req.data_dir, res["history"], source="speedtest-tracker", saved_settings=saved)
    req.send(200, res)


def route_tracker_test(req: Any) -> None:
    _handle_tracker(req, sync=False)


def route_tracker_sync(req: Any) -> None:
    _handle_tracker(req, sync=True)


# ── /api/v62/bufferbloat: the same samples under other field names, for scripts that send their own measurements ──

def _bufferbloat_view(rec: dict[str, Any]) -> dict[str, Any]:
    return {"ts": rec["ts"], "download_mbps": rec["down_mbps"], "upload_mbps": rec["up_mbps"], "unloaded_ms": rec["idle_ms"], "loaded_ms": rec["loaded_ms"],
            "bloat_delta_ms": rec["bloat_ms"], "grade": rec["grade"], "isp": rec["isp_name"]}


def record_bufferbloat_sample(data_dir: Path, download_mbps: Any, upload_mbps: Any, unloaded_ms: Any, loaded_ms: Any, isp: str = "") -> dict[str, Any]:
    from lannoc_common import to_float
    vals = [to_float(v) for v in (download_mbps, upload_mbps, unloaded_ms, loaded_ms)]
    if any(v is None or v < 0 for v in vals):
        return {"ok": False, "error_key": "bloatErrNumbers", "error": "Give download_mbps, upload_mbps, unloaded_ms and loaded_ms as numbers from 0 up."}
    added = record_samples(data_dir, [{"ts": _now_iso(), "isp_name": str(isp or "")[:64], "down_mbps": vals[0], "up_mbps": vals[1], "idle_ms": vals[2], "loaded_ms": vals[3]}], source="api")
    return {"ok": True, "sample": _bufferbloat_view(added[0])}


def get_bufferbloat_history(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        rows = [_bufferbloat_view(r) for r in reversed(_ensure_migrated(data_dir)["history"][-50:])]
    return {"ok": True, "samples": rows, "latest": rows[0] if rows else None}


def route_bufferbloat_history(req: Any) -> None:
    req.send(200, get_bufferbloat_history(req.data_dir))


def route_bufferbloat_record(req: Any) -> None:
    body = req.body()
    req.send_result(record_bufferbloat_sample(req.data_dir, *(body.get(k) for k in ("download_mbps", "upload_mbps", "unloaded_ms", "loaded_ms")), isp=str(body.get("isp") or "")))


# Always on: both Stats (/api/isp-speedtest, /api/v42/speedtest) and RMM Ops & Radars (/api/v56/wan-speedtest) use it.
ROUTES = [
    ("GET", "/api/v56/wan-speedtest", route_wan_status, None),
    ("POST", "/api/v56/wan-speedtest/config", route_wan_config, None),
    ("POST", "/api/v56/wan-speedtest/run", route_wan_run, None),
    ("POST", "/api/v56/wan-speedtest/clear", route_wan_clear, None),
    ("GET", "/api/v42/speedtest", route_v42_get, None),
    ("POST", "/api/v42/speedtest/run", route_v42_run, None),
    ("POST", "/api/isp-speedtest", route_isp_speedtest, None),
    ("POST", "/api/speedtest-tracker/test", route_tracker_test, None),
    ("POST", "/api/speedtest-tracker/sync", route_tracker_sync, None),
    ("GET", "/api/v62/bufferbloat/history", route_bufferbloat_history, None),
    ("POST", "/api/v62/bufferbloat/record", route_bufferbloat_record, None),
]
