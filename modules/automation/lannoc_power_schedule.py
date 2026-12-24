"""Off-hours power schedules: which devices could be off when, and the power that would save.

Z9 switches nothing by them. A flow with a schedule trigger can (see docs/ROADMAP.md).
"""
from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, to_float, write_json

_LOCK = threading.Lock()
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
KG_CO2_PER_KWH = 0.23
WEEKS_PER_MONTH = 4.33


def _path(data_dir: Path) -> Path:
    return data_dir / "v61_green_energy.json"


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_path(data_dir), {})
    rows = raw.get("schedules") if isinstance(raw, dict) else None
    return [s for s in rows if isinstance(s, dict)] if isinstance(rows, list) else []


def _minutes(hhmm: Any) -> int | None:
    h, _, m = str(hhmm or "").strip().partition(":")
    if not (h.isdecimal() and m.isdecimal() and int(h) < 24 and int(m) < 60):
        return None
    return int(h) * 60 + int(m)


def _positive(value: Any, fallback: float) -> float:
    num = to_float(value)
    return num if num is not None and num > 0 else fallback


def _savings(s: dict[str, Any]) -> dict[str, float]:
    off, on = _minutes(s.get("shutdown_time")), _minutes(s.get("wake_time"))
    hours = ((on - off) % 1440) / 60.0 if off is not None and on is not None else 0.0
    kwh = round(len(s.get("targets") or []) * _positive(s.get("watts_per_device"), 65.0) / 1000.0 * hours * len(s.get("days") or []) * WEEKS_PER_MONTH, 2)
    cost = round(kwh * _positive(s.get("kwh_rate"), 0.15), 2)
    return {
        "off_hours_per_day": round(hours, 1),
        "monthly_kwh_saved": kwh,
        "monthly_cost_saved": cost,
        "annual_kwh_saved": round(kwh * 12, 1),
        "annual_cost_saved": round(cost * 12, 2),
        "annual_co2_kg_saved": round(kwh * 12 * KG_CO2_PER_KWH, 1),
    }


def list_green_energy_schedules(data_dir: Path, price_per_kwh: float = 0.15) -> dict[str, Any]:
    """price_per_kwh: today's price, for the schedules saved without one of their own."""
    rows = [s if s.get("own_rate") else {**s, "kwh_rate": price_per_kwh} for s in _load(data_dir)]
    rows = [{**s, "savings": _savings(s)} for s in rows]
    on = [s["savings"] for s in rows if s.get("enabled", True)]
    return {
        "ok": True,
        "schedules": rows,
        "totals": {
            "currency": str(rows[-1].get("currency") or "EUR") if rows else "EUR",
            "monthly_kwh_saved": round(sum(x["monthly_kwh_saved"] for x in on), 2),
            "monthly_cost_saved": round(sum(x["monthly_cost_saved"] for x in on), 2),
            "annual_cost_saved": round(sum(x["annual_cost_saved"] for x in on), 2),
            "annual_co2_kg_saved": round(sum(x["annual_co2_kg_saved"] for x in on), 1),
        },
    }


def save_green_energy_schedule(data_dir: Path, payload: dict[str, Any], price_per_kwh: float = 0.15) -> dict[str, Any]:
    """Creates a schedule, or changes the fields sent of an existing one."""
    with _LOCK:
        rows = _load(data_dir)
        sid = str(payload.get("id") or "").strip()[:64]
        old = next((s for s in rows if s.get("id") == sid), {}) if sid else {}

        def field(key: str, fallback: Any) -> Any:
            return payload[key] if payload.get(key) is not None else old.get(key, fallback)

        targets = field("targets", [])
        targets = targets.split(",") if isinstance(targets, str) else targets if isinstance(targets, list) else []
        targets = list(dict.fromkeys(str(x).strip()[:120] for x in targets if str(x).strip()))[:200]
        if not targets:
            return {"ok": False, "error_key": "v61GreenNoDev", "error": "Enter at least one device."}
        own_rate = to_float(payload.get("kwh_rate")) is not None or bool(old.get("own_rate"))
        days = field("days", None)
        days = [d for d in DAYS if d in {str(x).lower()[:3] for x in days}] if isinstance(days, list) else []
        times = {"shutdown_time": str(field("shutdown_time", "20:00")).strip(), "wake_time": str(field("wake_time", "07:00")).strip()}
        if any(_minutes(v) is None for v in times.values()):
            return {"ok": False, "error_key": "v61GreenBadTime", "error": "Give the times as HH:MM."}
        rec = {
            "id": sid or f"grn_{uuid.uuid4().hex[:10]}",
            "name": str(field("name", "") or "").strip()[:100],
            "targets": targets,
            **times,
            "days": days or list(DAYS[:5]),
            "watts_per_device": _positive(field("watts_per_device", 65.0), 65.0),
            "kwh_rate": _positive(field("kwh_rate", price_per_kwh), price_per_kwh) if own_rate else price_per_kwh,
            "own_rate": own_rate,
            "currency": str(field("currency", "EUR") or "EUR").strip().upper()[:6],
            "enabled": bool(field("enabled", True)),
            "updated_at": now_iso(),
        }
        write_json(_path(data_dir), {"schedules": [s for s in rows if s.get("id") != rec["id"]] + [rec]})
    return {"ok": True, "schedule": {**rec, "savings": _savings(rec)}}


def delete_green_energy_schedule(data_dir: Path, schedule_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _load(data_dir)
        left = [s for s in rows if s.get("id") != schedule_id]
        if len(left) < len(rows):
            write_json(_path(data_dir), {"schedules": left})
    return {"ok": True, "deleted": len(left) < len(rows)}


def run_green_energy_schedule(data_dir: Path, schedule_id: str, action: str = "wake", dry_run: bool = True) -> dict[str, Any]:
    """What a run would switch. A real run is refused: nothing here can switch a device."""
    if not dry_run:
        return {"ok": False, "error_key": "v61GreenNotRun", "error": "Z9 doesn't switch devices by these schedules. Build a flow with a schedule trigger for that."}
    sched = next((s for s in _load(data_dir) if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error_key": "v61GreenGone", "error": "This schedule no longer exists."}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    results = [{"target": x, "action": act, "status": "simulated"} for x in sched.get("targets") or []]
    return {"ok": True, "schedule_id": schedule_id, "action": act, "dry_run": True, "target_count": len(results), "results": results}


def _price(req: Any) -> float:
    """The price from the power card, where the rest of Z9 takes it from."""
    return _positive(req.settings().get("v41PowerRateEur"), 0.15)


def _route_list(req: Any) -> None:
    req.send(200, list_green_energy_schedules(req.data_dir, _price(req)))


def _route_save(req: Any) -> None:
    req.send_result(save_green_energy_schedule(req.data_dir, req.body(), _price(req)))


def _route_delete(req: Any) -> None:
    req.send_result(delete_green_energy_schedule(req.data_dir, str(req.body().get("id") or "")))


def _route_run(req: Any) -> None:
    body = req.body()
    req.send_result(run_green_energy_schedule(req.data_dir, str(body.get("id") or ""), action=str(body.get("action") or "wake"), dry_run=body.get("dry_run", True) is not False))


ROUTES = [
    ("GET",  "/api/v61/green-energy/schedules", _route_list,   "flows"),
    ("POST", "/api/v61/green-energy/save",      _route_save,   "flows"),
    ("POST", "/api/v61/green-energy/delete",    _route_delete, "flows"),
    ("POST", "/api/v61/green-energy/run",       _route_run,    "flows"),
]
