#!/usr/bin/env python3
"""Z9 Control Center — Maintenance Windows & Alert Silencing Calendar.

Supports one-off and recurring (daily/weekly/monthly) maintenance windows scoped
to All, Customer, Site, Asset Group, Individual Endpoint, or a map device (IP, device ID
or CIDR). Active windows mute outage/reboot alerts and can automatically display a
"Scheduled Maintenance" banner on the public status page.

This is the one store for maintenance windows: the RMM calendar (v56), the NOC
"Maintenance Windows / Mute Schedules" card and the Ops Advisor's "Planned Maintenance Windows"
card all edit it. Rows the NOC card saved in its old format (target / mode / start / end) are
converted the first time the file is read; the Ops Advisor windows (settings "v40Maintenance")
and the RMM agent's weekly windows (RMM state "maintenance_windows") are moved in once at startup.
"""
from __future__ import annotations

import calendar
import ipaddress
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from z9_common import read_json, write_json

_LOCK = threading.RLock()
_VALID_SCOPES = ("all", "customer", "site", "group", "agent", "device", "name")
# One-off windows saved without a start or an end (the Ops Advisor card allows both) run from / until these.
OPEN_START = "2000-01-01T00:00:00Z"
OPEN_END = "2099-12-31T23:59:00Z"
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_VALID_TIME_ZONES = ("utc", "local")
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


def _hhmm_minutes(val: str) -> int | None:
    parts = str(val or "").strip().split(":")
    try:
        h, m = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    except (TypeError, ValueError):
        return None
    return h * 60 + m if 0 <= h <= 23 and 0 <= m <= 59 else None


def _from_noc_row(w: dict[str, Any]) -> dict[str, Any]:
    """A row in the NOC card's old format -> this format, same behaviour: daily windows in local time,
    one-time windows as ISO (no zone = UTC), always muting, never a status-page banner."""
    tgt = str(w.get("target") or "all").strip() or "all"
    daily = str(w.get("mode") or "once") == "daily"
    rec: dict[str, Any] = {
        "id": "mw_" + (str(w.get("id") or "").strip()[:40] or secrets.token_hex(6)),
        "name": str(w.get("name") or "Maintenance")[:96],
        "scope_type": "all" if tgt.lower() == "all" else "device",
        "scope_id": "" if tgt.lower() == "all" else tgt[:96],
        "recurrence": "daily" if daily else "once",
        "start_iso": "",
        "end_iso": "",
        "start_time": "02:00",
        "duration_min": 60,
        "weekdays": [6],
        "day_of_month": 1,
        "time_zone": "local" if daily else "utc",
        "mute_alerts": True,
        "show_status_banner": False,
        "banner_message": "",
        "enabled": bool(w.get("enabled", True)),
        "updated_at": _now_utc().isoformat().replace("+00:00", "Z"),
        "converted_from": "noc",
    }
    if daily:
        s_min, e_min = _hhmm_minutes(w.get("start")), _hhmm_minutes(w.get("end"))
        if s_min is None or e_min is None:
            rec["enabled"] = False  # the old card never matched a window it could not read
        else:
            rec["start_time"] = f"{s_min // 60:02d}:{s_min % 60:02d}"
            rec["duration_min"] = max(1, (e_min - s_min) % 1440 or 1)
    else:
        s_dt, e_dt = _parse_iso(w.get("start") or ""), _parse_iso(w.get("end") or "")
        rec["start_iso"] = s_dt.isoformat().replace("+00:00", "Z") if s_dt else str(w.get("start") or "")
        rec["end_iso"] = e_dt.isoformat().replace("+00:00", "Z") if e_dt else str(w.get("end") or "")
    return rec


def _load(data_dir: Path) -> list[dict[str, Any]]:
    p = _store_path(data_dir)
    items = [x for x in read_json(p, [], list) if isinstance(x, dict)]
    if any("recurrence" not in x and ("target" in x or "mode" in x) for x in items):
        items = [_from_noc_row(x) if "recurrence" not in x and ("target" in x or "mode" in x) else x for x in items]
        _save(data_dir, items)
    return items


def _save(data_dir: Path, items: list[dict[str, Any]]) -> None:
    p = _store_path(data_dir)
    write_json(p, items)


def _parse_hhmm(val: str) -> tuple[int, int]:
    parts = str(val or "02:00").strip().split(":")
    try:
        h = max(0, min(23, int(parts[0])))
        m = max(0, min(59, int(parts[1]) if len(parts) > 1 else 0))
        return h, m
    except Exception:
        return 2, 0


def _is_monthly_day(day: Any, win: dict[str, Any]) -> bool:
    """The window's day of the month; the last day in a month that is too short for it."""
    try:
        dom = max(1, min(31, int(win.get("day_of_month") or 1)))
    except (TypeError, ValueError):
        dom = 1
    return day.day == min(dom, calendar.monthrange(day.year, day.month)[1])


def is_window_active(win: dict[str, Any], now: datetime | None = None) -> bool:
    if not isinstance(win, dict) or not win.get("enabled", True):
        return False
    ref = (now or _now_utc()).astimezone(timezone.utc)
    rec = str(win.get("recurrence") or "once").lower()
    # Recurring windows run on UTC clock times, or on the server's local clock when time_zone is "local".
    zone = timezone.utc
    if rec != "once" and str(win.get("time_zone") or "utc").lower() == "local":
        ref = ref.astimezone()
        zone = ref.tzinfo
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

    # Today and every earlier day a window this long can still be running from.
    for day_offset in range(0, -(dur // 1440) - 2, -1):
        cand_date = (ref + timedelta(days=day_offset)).date()
        if rec == "weekly":
            wds = win.get("weekdays")
            if not isinstance(wds, list) or not wds:
                wds = [6]  # Sunday default
            if cand_date.weekday() not in [int(x) for x in wds if str(x).isdigit()]:
                continue
        elif rec == "monthly" and not _is_monthly_day(cand_date, win):
            continue
        start_dt = datetime(cand_date.year, cand_date.month, cand_date.day, hh, mm, tzinfo=zone)
        end_dt = start_dt + timedelta(minutes=dur)
        if start_dt <= ref <= end_dt:
            return True
    return False


def _window_matches_device(win: dict[str, Any], ip: str = "", node_id: str = "", label: str = "", room: str = "") -> bool:
    st = str(win.get("scope_type") or "all").lower()
    if st == "all":
        return True
    if st == "name":
        # A device or room by name (the Ops Advisor card): label, room, IP or ID, case ignored.
        tgt = str(win.get("scope_id") or "").strip().lower()
        if not tgt or tgt in ("*", "all"):
            return True
        return tgt in {str(x).strip().lower() for x in (label, room, ip, node_id) if str(x or "").strip()}
    if st != "device":
        return False  # customer / site / group / agent scopes are RMM endpoints, not map devices
    tgt = str(win.get("scope_id") or "").strip()
    if not tgt or tgt.lower() == "all":
        return True
    if tgt in (ip, node_id):
        return True
    if "/" in tgt and ip:
        try:
            return ipaddress.ip_address(ip) in ipaddress.ip_network(tgt, strict=False)
        except ValueError:
            return False
    return False


def is_device_in_maintenance(data_dir: Path, ip: str = "", node_id: str = "", now: datetime | None = None,
                             label: str = "", room: str = "") -> bool:
    """True when an active alert-muting window covers this map device (by IP, device ID, CIDR, name or room, or "all")."""
    return any(w.get("mute_alerts", True) and _window_matches_device(w, ip, node_id, label, room) for w in get_active_windows(data_dir, now=now))


def active_window_for_device(data_dir: Path, ip: str = "", node_id: str = "", label: str = "", room: str = "",
                             now: datetime | None = None) -> dict[str, Any] | None:
    """The first running window that covers this map device, muting or not (automation flows and config drift ask this)."""
    for w in get_active_windows(data_dir, now=now):
        if str(w.get("scope_type") or "all").lower() in ("all", "device", "name") and _window_matches_device(w, ip, node_id, label, room):
            return w
    return None


def next_start(win: dict[str, Any], now: datetime | None = None, horizon_days: int = 8) -> datetime | None:
    """When the window next starts (or started, if it is running now), within the horizon; None if not."""
    if not isinstance(win, dict) or not win.get("enabled", True):
        return None
    ref = (now or _now_utc()).astimezone(timezone.utc)
    rec = str(win.get("recurrence") or "once").lower()
    if rec == "once":
        s, e = _parse_iso(win.get("start_iso") or ""), _parse_iso(win.get("end_iso") or "")
        if not s or not e or e < ref or s > ref + timedelta(days=horizon_days):
            return None
        return s
    zone = timezone.utc
    if str(win.get("time_zone") or "utc").lower() == "local":
        ref = ref.astimezone()
        zone = ref.tzinfo
    hh, mm = _parse_hhmm(win.get("start_time") or "02:00")
    try:
        dur = max(5, min(10080, int(win.get("duration_min") or 60)))
    except (TypeError, ValueError):
        dur = 60
    for d in range(-(dur // 1440) - 1, horizon_days + 1):
        day = (ref + timedelta(days=d)).date()
        if rec == "weekly":
            wds = win.get("weekdays") if isinstance(win.get("weekdays"), list) and win.get("weekdays") else [6]
            if day.weekday() not in [int(x) for x in wds if str(x).isdigit()]:
                continue
        elif rec == "monthly" and not _is_monthly_day(day, win):
            continue
        start = datetime(day.year, day.month, day.day, hh, mm, tzinfo=zone)
        if start + timedelta(minutes=dur) >= ref:
            return start.astimezone(timezone.utc)
    return None


def status_page_windows(data_dir: Path, now: datetime | None = None, days: int = 7) -> list[dict[str, Any]]:
    """Windows shown on status pages: banner on, running now or starting within `days`, soonest first.
    Each row gets start_iso (its next start) and customer_id (for customer-scoped windows)."""
    with _LOCK:
        items = _load(data_dir)
    ref = now or _now_utc()
    rows = []
    for w in items:
        if not w.get("show_status_banner", True):
            continue
        st = next_start(w, ref, horizon_days=days)
        if st is None:
            continue
        r = dict(w)
        r["start_iso"] = st.isoformat().replace("+00:00", "Z")
        r["active_now"] = is_window_active(w, ref)
        if str(w.get("scope_type") or "").lower() == "customer":
            r["customer_id"] = str(w.get("scope_id") or "")
        rows.append(r)
    rows.sort(key=lambda r: r["start_iso"])
    return rows


def _local_to_utc_iso(val: str, fallback: str) -> str:
    """A naive local "YYYY-MM-DDTHH:MM" (a datetime-local field) -> UTC ISO; empty -> fallback."""
    s = str(val or "").strip().replace(" ", "T")[:16]
    if not s:
        return fallback
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return fallback
    if dt.tzinfo is None:
        dt = dt.astimezone()  # the server's local time, as the Ops Advisor card always meant
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _utc_iso_to_local(val: str, open_value: str) -> str:
    if not val or val == open_value:
        return ""
    dt = _parse_iso(val)
    return dt.astimezone().strftime("%Y-%m-%dT%H:%M") if dt else ""


def _from_ops_advisor_row(w: dict[str, Any]) -> dict[str, Any]:
    tgt = str(w.get("target") or "").strip()
    reason = str(w.get("reason") or "Planned maintenance").strip()[:120]
    return {
        "id": "mw_" + (str(w.get("id") or "").strip()[:40] or secrets.token_hex(6)),
        "name": reason[:96] or "Planned maintenance",
        "scope_type": "all" if tgt.lower() in ("", "*", "all") else "name",
        "scope_id": "" if tgt.lower() in ("", "*", "all") else tgt[:96],
        "recurrence": "once",
        "start_iso": _local_to_utc_iso(w.get("start") or "", OPEN_START),
        "end_iso": _local_to_utc_iso(w.get("end") or "", OPEN_END),
        "start_time": "02:00", "duration_min": 60, "weekdays": [6], "day_of_month": 1, "time_zone": "utc",
        "mute_alerts": bool(w.get("suppressAlerts", True)),
        "show_status_banner": True,
        "banner_message": reason,
        "enabled": True,
        "updated_at": _now_utc().isoformat().replace("+00:00", "Z"),
        "converted_from": "ops_advisor",
    }


def _from_agent_row(w: dict[str, Any]) -> dict[str, Any]:
    days = [_DAYS.index(str(d)[:3].capitalize()) for d in (w.get("days") or ["Sun"]) if str(d)[:3].capitalize() in _DAYS] or [6]
    try:
        sh, eh = max(0, min(23, int(w.get("start_hour") or 0))), max(0, min(23, int(w.get("end_hour") or 0)))
    except (TypeError, ValueError):
        sh, eh = 2, 5
    cust = str(w.get("customer_id") or "").strip()[:64]
    return {
        "id": str(w.get("id") or ("mw_" + secrets.token_hex(5)))[:48],
        "name": str(w.get("name") or "Maintenance")[:96],
        "scope_type": "customer" if cust else "all",
        "scope_id": cust,
        "recurrence": "weekly",
        "start_iso": "", "end_iso": "",
        "start_time": f"{sh:02d}:00",
        "duration_min": (((eh - sh) % 24) or 24) * 60,
        "weekdays": sorted(set(days)),
        "day_of_month": 1,
        "time_zone": "local",  # the agent schedule always read these hours on the server's clock
        "mute_alerts": False,  # they never muted alerts
        "show_status_banner": True,  # MSP status pages listed them
        "banner_message": "",
        "enabled": bool(w.get("enabled", True)),
        "updated_at": _now_utc().isoformat().replace("+00:00", "Z"),
        "converted_from": "rmm_agent",
    }


def import_windows(data_dir: Path, rows: list[dict[str, Any]]) -> int:
    """Add converted windows whose id is not in the store yet; returns how many were added."""
    with _LOCK:
        items = _load(data_dir)
        have = {x.get("id") for x in items}
        new = [r for r in rows if r.get("id") not in have]
        if new:
            _save(data_dir, items + new)
    return len(new)


def migrate_ops_advisor_windows(data_dir: Path, saved: dict[str, Any]) -> int | None:
    """Move settings "v40Maintenance" into the store once. None when there is nothing to move (no settings write)."""
    if "v40Maintenance" not in (saved or {}):
        return None
    rows = saved.pop("v40Maintenance")
    rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    return import_windows(data_dir, [_from_ops_advisor_row(r) for r in rows])


def migrate_agent_windows(data_dir: Path, rows: list[dict[str, Any]]) -> int:
    return import_windows(data_dir, [_from_agent_row(r) for r in rows if isinstance(r, dict)])


# ── The Ops Advisor card's view: one-off windows for map devices ─────────────

def ops_advisor_view(data_dir: Path) -> list[dict[str, Any]]:
    """One-off windows that cover map devices, in the card's shape (target / reason / start / end, local time)."""
    with _LOCK:
        items = _load(data_dir)
    out = []
    for w in items:
        st = str(w.get("scope_type") or "all").lower()
        if str(w.get("recurrence") or "once") != "once" or st not in ("all", "device", "name"):
            continue
        out.append({
            "id": w.get("id"),
            "target": "*" if st == "all" else str(w.get("scope_id") or ""),
            "reason": str(w.get("banner_message") or w.get("name") or ""),
            "start": _utc_iso_to_local(w.get("start_iso") or "", OPEN_START),
            "end": _utc_iso_to_local(w.get("end_iso") or "", OPEN_END),
            "suppressAlerts": bool(w.get("mute_alerts", True)),
            "active": is_window_active(w),
        })
    out.sort(key=lambda r: (r["start"] or "", r["id"] or ""), reverse=True)
    return out


def add_ops_advisor_window(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    target = str(body.get("target") or "").strip()
    if not target:
        raise ValueError("Target device or room is required")
    row = _from_ops_advisor_row({"id": secrets.token_hex(6), **body, "target": target})
    row.pop("converted_from", None)
    if _parse_iso(row["end_iso"]) <= _parse_iso(row["start_iso"]):
        raise ValueError("The end must be after the start")
    with _LOCK:
        items = _load(data_dir)
        items.append(row)
        _save(data_dir, items)
    return next(r for r in ops_advisor_view(data_dir) if r["id"] == row["id"])


# ── The RMM agent API's view: weekly windows (no screen uses it; kept for API clients) ──

def agent_view(data_dir: Path) -> list[dict[str, Any]]:
    with _LOCK:
        items = _load(data_dir)
    out = []
    for w in items:
        if str(w.get("recurrence") or "") != "weekly" or str(w.get("scope_type") or "all").lower() not in ("all", "customer"):
            continue
        sh, _ = _parse_hhmm(w.get("start_time") or "02:00")
        try:
            dur_h = max(1, int(w.get("duration_min") or 60) // 60)
        except (TypeError, ValueError):
            dur_h = 1
        out.append({
            "id": w.get("id"), "name": w.get("name"),
            "days": [_DAYS[int(d)] for d in (w.get("weekdays") or [6]) if str(d).isdigit() and 0 <= int(d) <= 6],
            "start_hour": sh, "end_hour": (sh + dur_h) % 24,
            "customer_id": str(w.get("scope_id") or "") if str(w.get("scope_type")) == "customer" else "",
            "enabled": bool(w.get("enabled", True)), "updated_at": w.get("updated_at"),
        })
    return out


def save_agent_window(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    if not name:
        return {"ok": False, "error": "Maintenance window name is required"}
    # The hours keep their old defaults (02-05), but days must be given: a missing or misspelled day list used to
    # save a Sunday window without a word, and hours that are not numbers quietly became 02-05.
    days = body.get("days")
    if not isinstance(days, list) or not days or any(str(d)[:3].capitalize() not in _DAYS for d in days):
        return {"ok": False, "error": "days must be a list of day names (Mon, Tue, Wed, Thu, Fri, Sat, Sun)"}
    for key in ("start_hour", "end_hour"):
        if key in body:
            try:
                hour = int(body[key])
            except (TypeError, ValueError):
                hour = -1
            if not 0 <= hour <= 23 or isinstance(body[key], bool):
                return {"ok": False, "error": f"{key} must be a whole hour from 0 to 23"}
    row = _from_agent_row({**body, "start_hour": body.get("start_hour", 2), "end_hour": body.get("end_hour", 5),
                          "name": name, "id": str(body.get("id") or ("mw_" + secrets.token_hex(5))).strip()})
    row.pop("converted_from", None)
    with _LOCK:
        items = [x for x in _load(data_dir) if x.get("id") != row["id"]]
        items.append(row)
        _save(data_dir, items)
    return {"ok": True, "window": next(r for r in agent_view(data_dir) if r["id"] == row["id"])}


def _window_matches_agent(win: dict[str, Any], agent: dict[str, Any]) -> bool:
    st = str(win.get("scope_type") or "all").lower()
    sid = str(win.get("scope_id") or "").strip().lower()
    if st == "all":
        return True
    if not sid:
        return False  # a customer, site, group or endpoint window that names none covers nobody, not everybody
    if st == "device":
        ips = {str(x) for x in (agent.get("ips") or [])} | {str(agent.get("ip") or agent.get("source_ip") or "")}
        return any(_window_matches_device(win, ip, str(agent.get("agent_id") or agent.get("id") or "")) for ip in ips)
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
    if scope_type != "all" and not scope_id:
        return {"ok": False, "error_key": "maintErrScopeId", "error": "Say what the window applies to: the ID is missing."}
    recurrence = str(body.get("recurrence") or "once").strip().lower()
    if recurrence not in _VALID_RECURRENCES:
        return {"ok": False, "error": f"Invalid recurrence '{recurrence}'"}
    time_zone = str(body.get("time_zone") or "utc").strip().lower()
    if time_zone not in _VALID_TIME_ZONES:
        time_zone = "utc"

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
        "time_zone": time_zone,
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


def list_maintenance_windows(data_dir: Path) -> list[dict[str, Any]]:
    return ops_advisor_view(Path(data_dir))


def add_maintenance_window(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    return add_ops_advisor_window(Path(data_dir), body)


def delete_maintenance_window(data_dir: Path, win_id: str) -> list[dict[str, Any]]:
    delete_window(Path(data_dir), str(win_id or ""))
    return ops_advisor_view(Path(data_dir))


def _for_caller(req: Any, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Without the windows of other customers and their endpoints, when the caller is limited to some."""
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_endpoint_tools import scoped_agent_ids
    scope = customer_scope(req)
    if scope is None:
        return windows
    theirs, ids = {*scope, *getattr(scope, "sites", {})}, scoped_agent_ids(req) or set()
    fits = {"customer": lambda w: w.get("scope_id") in theirs, "agent": lambda w: w.get("scope_id") in ids}
    hidden = {str(w.get("id")) for w in list_windows(req.data_dir)["windows"] if not fits.get(str(w.get("scope_type")), lambda _w: True)(w)}
    return [w for w in windows if str(w.get("id")) not in hidden]


def _route_maintenance_get(req: Any) -> None:
    req.send(200, {"ok": True, "windows": _for_caller(req, list_maintenance_windows(req.data_dir))})


def _route_maintenance_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        item = add_maintenance_window(req.data_dir, body)
        req.send(200, {"ok": True, "item": item, "windows": list_maintenance_windows(req.data_dir)})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_maintenance_delete(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        req.send(200, {"ok": True, "windows": delete_maintenance_window(req.data_dir, str(body.get("id") or ""))})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _with_noc_view(w: dict[str, Any]) -> dict[str, Any]:
    """A window plus the old NOC fields (target / mode / start / end) for anything that still reads them."""
    rec = dict(w)
    rec["target"] = str(w.get("scope_id") or "all") if w.get("scope_type") == "device" else str(w.get("scope_type") or "all")
    rec["mode"] = "once" if w.get("recurrence") == "once" else str(w.get("recurrence") or "once")
    if rec["mode"] == "once":
        rec["start"], rec["end"] = str(w.get("start_iso") or ""), str(w.get("end_iso") or "")
    else:
        h, m = (int(x) for x in str(w.get("start_time") or "02:00").split(":")[:2])
        e = (h * 60 + m + int(w.get("duration_min") or 60)) % 1440
        rec["start"], rec["end"] = f"{h:02d}:{m:02d}", f"{e // 60:02d}:{e % 60:02d}"
    return rec


def get_maintenance_windows(data_dir: Path) -> list[dict[str, Any]]:
    return [_with_noc_view(w) for w in list_windows(data_dir)["windows"]]


def save_maintenance_windows(data_dir: Path, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The old NOC API: the posted list is the whole set of windows the NOC card made. Windows the RMM
    calendar made are left alone; NOC windows missing from the list are deleted."""
    with _LOCK:
        current = _load(data_dir)
        posted: list[dict[str, Any]] = []
        for w in windows or []:
            if not isinstance(w, dict):
                continue
            if "recurrence" not in w:
                old_id = str(w.get("id") or "")
                w = _from_noc_row(w)
                if old_id.startswith("mw_"):
                    w["id"] = old_id
            posted.append(w)
        keep_ids = {str(w.get("id")) for w in posted}
        kept = [x for x in current if x.get("converted_from") != "noc" or str(x.get("id")) in keep_ids]
        by_id = {str(x.get("id")): i for i, x in enumerate(kept)}
        for w in posted:
            i = by_id.get(str(w.get("id")))
            if i is None:
                kept.append(w)
            else:
                kept[i] = w
        _save(data_dir, kept)
    return get_maintenance_windows(data_dir)


def is_in_maintenance(data_dir: Path, ip: str = "", node_id: str = "", label: str = "", room: str = "") -> bool:
    return is_device_in_maintenance(data_dir, ip=ip, node_id=node_id, label=label, room=room)


def route_maint_get(req: Any) -> None:
    req.send(200, {"ok": True, "windows": _for_caller(req, get_maintenance_windows(req.data_dir))})


def route_maint_save(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, {"ok": True, "windows": save_maintenance_windows(req.data_dir, body.get("windows") or [])})


# ── HTTP routes (served through modules/core/z9_router.py) ──────────────

def route_list(req: Any) -> None:
    res = list_windows(req.data_dir)
    req.send(200, {**res, "windows": _for_caller(req, res["windows"])})


def route_active(req: Any) -> None:
    req.send(200, {"ok": True, "windows": _for_caller(req, get_active_windows(req.data_dir))})


def route_save(req: Any) -> None:
    req.send_result(save_window(req.data_dir, req.body()))


def route_delete(req: Any) -> None:
    body = req.body()
    req.send_result(delete_window(req.data_dir, str(body.get("id") or "")), fail_status=404)


ROUTES = [
    ("GET", "/api/v56/maintenance-windows", route_list, None),
    ("GET", "/api/v56/maintenance-windows/active", route_active, None),
    ("POST", "/api/v56/maintenance-windows/save", route_save, None),
    ("POST", "/api/v56/maintenance-windows/delete", route_delete, None),
    ("GET",  "/api/v40/maintenance",        _route_maintenance_get,    None),
    ("POST", "/api/v40/maintenance",        _route_maintenance_post,   None),
    ("POST", "/api/v40/maintenance/delete", _route_maintenance_delete, None),
    ("GET", "/api/noc/maintenance", route_maint_get, None),
    ("POST", "/api/noc/maintenance", route_maint_save, None),
]
