#!/usr/bin/env python3
"""Z9 Control Center — Maintenance Windows & Alert Silencing Calendar.

Supports one-off and recurring (daily/weekly/monthly) maintenance windows scoped
to All, Customer, Site, Asset Group, or Individual Endpoint. Active windows mute
outage/reboot alerts and can automatically display a "Scheduled Maintenance"
banner on the public status page.
"""
from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
_VALID_SCOPES = ("all", "customer", "site", "group", "agent")
_VALID_RECURRENCES = ("once", "daily", "weekly", "monthly")


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "maintenance_windows.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(val: str) -> datetime | None:
    s = str(val or "").strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load(data_dir: Path) -> list[dict[str, Any]]:
    p = _store_path(data_dir)
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)]
    except Exception:
        pass
    return []


def _save(data_dir: Path, items: list[dict[str, Any]]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _parse_hhmm(val: str) -> tuple[int, int]:
    parts = str(val or "02:00").strip().split(":")
    try:
        h = max(0, min(23, int(parts[0])))
        m = max(0, min(59, int(parts[1]) if len(parts) > 1 else 0))
        return h, m
    except Exception:
        return 2, 0


def is_window_active(win: dict[str, Any], now: datetime | None = None) -> bool:
    if not isinstance(win, dict) or not win.get("enabled", True):
        return False
    ref = (now or _now_utc()).astimezone(timezone.utc)
    rec = str(win.get("recurrence") or "once").lower()
    if rec == "once":
        s = _parse_iso(win.get("start_iso") or "")
        e = _parse_iso(win.get("end_iso") or "")
        if not s or not e or e <= s:
            return False
        return s <= ref <= e

    hh, mm = _parse_hhmm(win.get("start_time") or "02:00")
    try:
        dur = max(5, min(10080, int(win.get("duration_min") or 60)))
    except (TypeError, ValueError):
        dur = 60

    # Check both today and yesterday (handles overnight windows wrapping past 00:00 UTC)
    for day_offset in (0, -1):
        cand_date = (ref + timedelta(days=day_offset)).date()
        if rec == "weekly":
            wds = win.get("weekdays")
            if not isinstance(wds, list) or not wds:
                wds = [6]  # Sunday default
            if cand_date.weekday() not in [int(x) for x in wds if str(x).isdigit()]:
                continue
        elif rec == "monthly":
            try:
                dom = max(1, min(31, int(win.get("day_of_month") or 1)))
            except (TypeError, ValueError):
                dom = 1
            if cand_date.day != dom:
                continue
        start_dt = datetime(cand_date.year, cand_date.month, cand_date.day, hh, mm, tzinfo=timezone.utc)
        end_dt = start_dt + timedelta(minutes=dur)
        if start_dt <= ref <= end_dt:
            return True
    return False


def _window_matches_agent(win: dict[str, Any], agent: dict[str, Any]) -> bool:
    st = str(win.get("scope_type") or "all").lower()
    sid = str(win.get("scope_id") or "").strip().lower()
    if st == "all" or not sid:
        return True
    if st == "agent":
        return str(agent.get("agent_id") or agent.get("id") or "").strip().lower() == sid
    if st == "customer":
        return str(agent.get("customer") or agent.get("customer_id") or "").strip().lower() == sid
    if st == "site":
        return str(agent.get("site") or agent.get("site_id") or "").strip().lower() == sid
    if st == "group":
        groups = agent.get("group_ids") or agent.get("groups") or []
        if isinstance(groups, str):
            groups = [groups]
        return any(str(g).strip().lower() == sid for g in groups) or str(agent.get("asset_group") or "").strip().lower() == sid
    return False


def list_windows(data_dir: Path, now: datetime | None = None) -> dict[str, Any]:
    with _LOCK:
        items = _load(data_dir)
    ref = now or _now_utc()
    out = []
    for w in items:
        rec = dict(w)
        rec["active_now"] = is_window_active(w, ref)
        out.append(rec)
    return {"ok": True, "windows": out, "active_count": sum(1 for x in out if x["active_now"])}


def get_active_windows(data_dir: Path, now: datetime | None = None, banner_only: bool = False) -> list[dict[str, Any]]:
    with _LOCK:
        items = _load(data_dir)
    ref = now or _now_utc()
    res = [w for w in items if is_window_active(w, ref)]
    if banner_only:
        res = [w for w in res if w.get("show_status_banner", True)]
    return res


def is_endpoint_in_maintenance(
    data_dir: Path,
    agent: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Return the first active alert-muting maintenance window matching `agent`, or None."""
    active = get_active_windows(data_dir, now=now)
    ag = agent or {}
    for w in active:
        if not w.get("mute_alerts", True):
            continue
        if _window_matches_agent(w, ag):
            return w
    return None


def save_window(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    if not name:
        return {"ok": False, "error": "Maintenance window name is required"}
    scope_type = str(body.get("scope_type") or "all").strip().lower()
    if scope_type not in _VALID_SCOPES:
        return {"ok": False, "error": f"Invalid scope_type '{scope_type}'"}
    scope_id = "" if scope_type == "all" else str(body.get("scope_id") or "").strip()[:96]
    recurrence = str(body.get("recurrence") or "once").strip().lower()
    if recurrence not in _VALID_RECURRENCES:
        return {"ok": False, "error": f"Invalid recurrence '{recurrence}'"}

    start_iso = str(body.get("start_iso") or "").strip()[:40]
    end_iso = str(body.get("end_iso") or "").strip()[:40]
    if recurrence == "once":
        s_dt = _parse_iso(start_iso)
        e_dt = _parse_iso(end_iso)
        if not s_dt or not e_dt or e_dt <= s_dt:
            return {"ok": False, "error": "Valid start_iso and end_iso (end > start) are required for one-off windows"}
        start_iso = s_dt.isoformat().replace("+00:00", "Z")
        end_iso = e_dt.isoformat().replace("+00:00", "Z")

    hh, mm = _parse_hhmm(body.get("start_time") or "02:00")
    try:
        dur = max(5, min(10080, int(body.get("duration_min") or 60)))
    except (TypeError, ValueError):
        dur = 60
    raw_wds = body.get("weekdays") if isinstance(body.get("weekdays"), list) else [6]
    weekdays = sorted({int(x) for x in raw_wds if str(x).isdigit() and 0 <= int(x) <= 6}) or [6]
    try:
        dom = max(1, min(31, int(body.get("day_of_month") or 1)))
    except (TypeError, ValueError):
        dom = 1

    win_id = str(body.get("id") or "").strip()[:48] or f"mw_{secrets.token_hex(6)}"
    rec = {
        "id": win_id,
        "name": name,
        "scope_type": scope_type,
        "scope_id": scope_id,
        "recurrence": recurrence,
        "start_iso": start_iso,
        "end_iso": end_iso,
        "start_time": f"{hh:02d}:{mm:02d}",
        "duration_min": dur,
        "weekdays": weekdays,
        "day_of_month": dom,
        "mute_alerts": bool(body.get("mute_alerts", True)),
        "show_status_banner": bool(body.get("show_status_banner", True)),
        "banner_message": str(body.get("banner_message") or "").strip()[:240],
        "enabled": bool(body.get("enabled", True)),
        "updated_at": _now_utc().isoformat().replace("+00:00", "Z"),
    }
    with _LOCK:
        items = _load(data_dir)
        idx = next((i for i, x in enumerate(items) if x.get("id") == win_id), -1)
        if idx >= 0:
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, items)
    rec["active_now"] = is_window_active(rec)
    return {"ok": True, "window": rec}


def delete_window(data_dir: Path, win_id: str) -> dict[str, Any]:
    wid = str(win_id or "").strip()
    if not wid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        items = _load(data_dir)
        kept = [x for x in items if x.get("id") != wid]
        if len(kept) == len(items):
            return {"ok": False, "error": "Maintenance window not found"}
        _save(data_dir, kept)
    return {"ok": True, "deleted": wid}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_list(req: Any) -> None:
    req.send(200, list_windows(req.data_dir))


def route_active(req: Any) -> None:
    req.send(200, {"ok": True, "windows": get_active_windows(req.data_dir)})


def route_save(req: Any) -> None:
    req.send_result(save_window(req.data_dir, req.body()))


def route_delete(req: Any) -> None:
    body = req.body()
    req.send_result(delete_window(req.data_dir, str(body.get("id") or "")), fail_status=404)


ROUTES = [
    ("GET", "/api/v56/maintenance-windows", route_list, "ops_radars"),
    ("GET", "/api/v56/maintenance-windows/active", route_active, "ops_radars"),
    ("POST", "/api/v56/maintenance-windows/save", route_save, "ops_radars"),
    ("POST", "/api/v56/maintenance-windows/delete", route_delete, "ops_radars"),
]
