#!/usr/bin/env python3
"""LAN NOC Phase 24.4 — RMM Intelligence Submodule (OS EOL Radar & Predictive Disk Forecast).

Extracted from lannoc_rmm_agent.py to keep core control-plane logic modular and testable.
Re-exported by lannoc_rmm_agent.py for 100% backward compatibility.
"""
from __future__ import annotations

import datetime
import re
import secrets
import time
from typing import Any


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Phase 22.9: OS Lifecycle & EOL Radar
# ---------------------------------------------------------------------------
_OS_EOL_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (re.compile(r"\bwindows\s+7\b", re.I), "2020-01-14", "Windows 7"),
    (re.compile(r"\bwindows\s+8\.1\b", re.I), "2023-01-10", "Windows 8.1"),
    (re.compile(r"\bwindows\s+8\b", re.I), "2016-01-12", "Windows 8"),
    (re.compile(r"\bwindows\s+10\b", re.I), "2025-10-14", "Windows 10"),
    (re.compile(r"\bwindows\s+11\b", re.I), "2028-10-10", "Windows 11"),
    (re.compile(r"\bwindows\s+server\s+2012\b", re.I), "2023-10-10", "Windows Server 2012/R2"),
    (re.compile(r"\bwindows\s+server\s+2016\b", re.I), "2027-01-12", "Windows Server 2016"),
    (re.compile(r"\bwindows\s+server\s+2019\b", re.I), "2029-01-09", "Windows Server 2019"),
    (re.compile(r"\bwindows\s+server\s+2022\b", re.I), "2031-10-14", "Windows Server 2022"),
    (re.compile(r"\bwindows\s+server\s+2025\b", re.I), "2034-10-10", "Windows Server 2025"),
    (re.compile(r"\bubuntu\s+18\.04\b", re.I), "2023-05-31", "Ubuntu 18.04 LTS"),
    (re.compile(r"\bubuntu\s+20\.04\b", re.I), "2025-05-31", "Ubuntu 20.04 LTS"),
    (re.compile(r"\bubuntu\s+22\.04\b", re.I), "2027-06-01", "Ubuntu 22.04 LTS"),
    (re.compile(r"\bubuntu\s+24\.04\b", re.I), "2029-05-31", "Ubuntu 24.04 LTS"),
    (re.compile(r"\bubuntu\s+26\.04\b", re.I), "2031-05-31", "Ubuntu 26.04 LTS"),
    (re.compile(r"\bdebian\b[^0-9]*\b10\b|\bbuster\b", re.I), "2024-06-30", "Debian 10"),
    (re.compile(r"\bdebian\b[^0-9]*\b11\b|\bbullseye\b", re.I), "2026-08-31", "Debian 11"),
    (re.compile(r"\bdebian\b[^0-9]*\b12\b|\bbookworm\b", re.I), "2028-06-30", "Debian 12"),
    (re.compile(r"\bdebian\b[^0-9]*\b13\b|\btrixie\b", re.I), "2030-06-30", "Debian 13"),
    (re.compile(r"\b(?:centos|rhel|red\s+hat|rocky|alma)\b[^0-9]*\b7\b", re.I), "2024-06-30", "EL 7"),
    (re.compile(r"\b(?:centos|rhel|red\s+hat|rocky|alma)\b[^0-9]*\b8\b", re.I), "2029-05-31", "EL 8"),
    (re.compile(r"\b(?:rhel|red\s+hat|rocky|alma)\b[^0-9]*\b9\b", re.I), "2032-05-31", "EL 9"),
    (re.compile(r"\balpine\b[^0-9]*3\.18\b", re.I), "2025-05-09", "Alpine 3.18"),
    (re.compile(r"\balpine\b[^0-9]*3\.19\b", re.I), "2025-11-01", "Alpine 3.19"),
    (re.compile(r"\balpine\b[^0-9]*3\.20\b", re.I), "2026-04-01", "Alpine 3.20"),
    (re.compile(r"\balpine\b[^0-9]*3\.21\b", re.I), "2026-11-01", "Alpine 3.21"),
    (re.compile(r"\bmac\s*os\b[^0-9]*10\.15\b|\bcatalina\b", re.I), "2022-11-30", "macOS 10.15 Catalina"),
    (re.compile(r"\bmac\s*os\b[^0-9]*11\b|\bbig\s+sur\b", re.I), "2023-11-30", "macOS 11 Big Sur"),
    (re.compile(r"\bmac\s*os\b[^0-9]*12\b|\bmonterey\b", re.I), "2024-09-16", "macOS 12 Monterey"),
    (re.compile(r"\bmac\s*os\b[^0-9]*13\b|\bventura\b", re.I), "2025-09-15", "macOS 13 Ventura"),
    (re.compile(r"\bmac\s*os\b[^0-9]*14\b|\bsono?ma\b", re.I), "2026-09-15", "macOS 14 Sonoma"),
    (re.compile(r"\bmac\s*os\b[^0-9]*15\b|\bsequoia\b", re.I), "2027-09-15", "macOS 15 Sequoia"),
]


def evaluate_os_eol(os_str: str, os_build: str = "") -> dict[str, Any]:
    """Evaluate OS lifecycle / End-of-Life status from OS string & build."""
    hay = f"{os_str or ''} {os_build or ''}".strip()
    if not hay:
        return {"status": "unknown", "eol_date": "", "label": "", "days_left": None}
    today = datetime.date.today()
    for pat, iso_date, label in _OS_EOL_RULES:
        if pat.search(hay):
            try:
                eol_d = datetime.date.fromisoformat(iso_date)
                days = (eol_d - today).days
                status = "eol" if days < 0 else ("soon" if days <= 180 else "supported")
                return {"status": status, "eol_date": iso_date, "label": label, "days_left": days}
            except Exception:
                pass
    return {"status": "unknown", "eol_date": "", "label": "", "days_left": None}


# ---------------------------------------------------------------------------
# Phase 23.3: Predictive "Days Until Disk Full" Forecast
# ---------------------------------------------------------------------------
def record_disk_trend_and_forecast(
    ag: dict[str, Any],
    disks: list[dict[str, Any]],
    now_ts: float | None = None,
) -> list[dict[str, Any]]:
    """Record disk usage samples (>= 4h apart) and compute linear-regression days_until_full."""
    ts = float(now_ts if now_ts is not None else time.time())
    hist = ag.setdefault("disk_trend_history", {})
    forecasts: list[dict[str, Any]] = []
    for dk in (disks or [])[:12]:
        if not isinstance(dk, dict):
            continue
        mount = str(dk.get("mount") or dk.get("name") or "").strip()[:64]
        pct = dk.get("used_pct") if dk.get("used_pct") is not None else dk.get("pct")
        if not mount or pct is None:
            continue
        try:
            pct_f = float(pct)
        except (TypeError, ValueError):
            continue
        samples = hist.setdefault(mount, [])
        if not samples or (ts - float(samples[-1].get("ts") or 0)) >= 14400.0:
            samples.append({"ts": round(ts, 1), "pct": round(pct_f, 2)})
            hist[mount] = samples[-30:]
        if len(samples) >= 2:
            t0 = float(samples[0]["ts"])
            xs = [(float(s["ts"]) - t0) / 86400.0 for s in samples]
            ys = [float(s["pct"]) for s in samples]
            mx = sum(xs) / len(xs)
            my = sum(ys) / len(ys)
            denom = sum((x - mx) ** 2 for x in xs)
            slope = (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom) if denom > 1e-6 else 0.0
            if slope > 0.2 and pct_f < 100.0:
                days_left = round((100.0 - pct_f) / slope, 1)
                forecasts.append({"mount": mount, "used_pct": round(pct_f, 1), "pct_per_day": round(slope, 2), "days_until_full": days_left})
                if days_left <= 14.0:
                    alerts = ag.setdefault("alerts", [])
                    title = f"Disk Forecast: {mount} full in ~{int(round(days_left))}d"
                    if not any(str(a.get("title") or "").startswith(f"Disk Forecast: {mount}") for a in alerts[-10:]):
                        alerts.append({
                            "id": "dsk_" + secrets.token_hex(4),
                            "title": title,
                            "message": f"{mount} is at {pct_f:.1f}% and growing by ~{slope:.2f}%/day.",
                            "severity": "warn",
                            "ts": _now_iso(),
                        })
                        ag["alerts"] = alerts[-40:]
    ag["disk_forecast"] = forecasts
    return forecasts
