"""Off-hours power schedules and the power they would save."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json as load_json_file, write_json as save_json_file


def _calc_schedule_savings(sched: dict[str, Any]) -> dict[str, float]:
    targets = sched.get("targets") if isinstance(sched.get("targets"), list) else []
    n_dev = max(1, len(targets))
    watts = max(1.0, float(sched.get("watts_per_device") or 65.0))
    kwh_rate = max(0.01, float(sched.get("kwh_rate") or 0.18))
    days = sched.get("days") if isinstance(sched.get("days"), list) else ["mon", "tue", "wed", "thu", "fri"]
    days_per_week = max(1, min(7, len(days)))

    def _to_min(hhmm: str, default_min: int) -> int:
        try:
            parts = str(hhmm).split(":")
            return int(parts[0]) * 60 + int(parts[1])
        except Exception:
            return default_min

    off_m = _to_min(str(sched.get("shutdown_time") or "20:00"), 20 * 60)
    on_m = _to_min(str(sched.get("wake_time") or "07:00"), 7 * 60)
    off_hours = ((on_m - off_m) % (24 * 60)) / 60.0
    if off_hours <= 0:
        off_hours = 11.0

    monthly_kwh = round((n_dev * watts / 1000.0) * off_hours * (days_per_week * 4.33), 2)
    monthly_cost = round(monthly_kwh * kwh_rate, 2)
    annual_kwh = round(monthly_kwh * 12.0, 1)
    annual_cost = round(monthly_cost * 12.0, 2)
    annual_co2_kg = round(annual_kwh * 0.23, 1)
    return {
        "off_hours_per_day": round(off_hours, 1),
        "monthly_kwh_saved": monthly_kwh,
        "monthly_cost_saved": monthly_cost,
        "annual_kwh_saved": annual_kwh,
        "annual_cost_saved": annual_cost,
        "annual_co2_kg_saved": annual_co2_kg,
    }


def list_green_energy_schedules(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "v61_green_energy.json", {})
    items = raw.get("schedules") if isinstance(raw, dict) else []
    if not isinstance(items, list):
        items = []
    enriched = []
    tot_mkwh = 0.0
    tot_mcost = 0.0
    tot_co2 = 0.0
    currency = "EUR"
    for s in items:
        if not isinstance(s, dict):
            continue
        est = _calc_schedule_savings(s)
        if s.get("enabled", True):
            tot_mkwh += est["monthly_kwh_saved"]
            tot_mcost += est["monthly_cost_saved"]
            tot_co2 += est["annual_co2_kg_saved"]
        currency = str(s.get("currency") or currency)
        enriched.append({**s, "savings": est})
    return {
        "ok": True,
        "schedules": enriched,
        "totals": {
            "currency": currency,
            "monthly_kwh_saved": round(tot_mkwh, 2),
            "monthly_cost_saved": round(tot_mcost, 2),
            "annual_cost_saved": round(tot_mcost * 12.0, 2),
            "annual_co2_kg_saved": round(tot_co2, 1),
        },
    }


def save_green_energy_schedule(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    sid = str(payload.get("id") or "").strip() or f"grn_{uuid.uuid4().hex[:10]}"
    targets = payload.get("targets")
    if isinstance(targets, str):
        targets = [x.strip() for x in targets.split(",") if x.strip()]
    if not isinstance(targets, list):
        targets = []
    days = payload.get("days")
    if not isinstance(days, list) or not days:
        days = ["mon", "tue", "wed", "thu", "fri"]
    rec = {
        "id": sid,
        "name": str(payload.get("name") or "Off-Hours Power Saver").strip()[:100],
        "targets": [str(t) for t in targets[:200]],
        "shutdown_time": str(payload.get("shutdown_time") or "20:00")[:5],
        "wake_time": str(payload.get("wake_time") or "07:00")[:5],
        "days": [str(d).lower()[:3] for d in days[:7]],
        "watts_per_device": max(1.0, float(payload.get("watts_per_device") or 65.0)),
        "kwh_rate": max(0.01, float(payload.get("kwh_rate") or 0.18)),
        "currency": str(payload.get("currency") or "EUR").upper()[:6],
        "enabled": bool(payload.get("enabled", True)),
        "updated_at": now_iso(),
    }
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != sid]
    schedules.append(rec)
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "schedule": {**rec, "savings": _calc_schedule_savings(rec)}}


def delete_green_energy_schedule(data_dir: Path, schedule_id: str) -> dict[str, Any]:
    cur = load_json_file(data_dir / "v61_green_energy.json", {"schedules": []})
    schedules = cur.get("schedules") if isinstance(cur, dict) and isinstance(cur.get("schedules"), list) else []
    before = len(schedules)
    schedules = [s for s in schedules if isinstance(s, dict) and s.get("id") != schedule_id]
    save_json_file(data_dir / "v61_green_energy.json", {"schedules": schedules})
    return {"ok": True, "deleted": len(schedules) < before}


def run_green_energy_schedule(data_dir: Path, schedule_id: str, action: str = "wake", dry_run: bool = True) -> dict[str, Any]:
    cur = list_green_energy_schedules(data_dir)
    sched = next((s for s in cur["schedules"] if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error": "Schedule not found"}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    targets = sched.get("targets") or []
    results = [
        {"target": t, "action": act, "status": "simulated" if dry_run else "queued"}
        for t in targets
    ]
    return {
        "ok": True,
        "schedule_id": schedule_id,
        "action": act,
        "dry_run": bool(dry_run),
        "target_count": len(results),
        "results": results,
        "executed_at": now_iso(),
    }


def _route_list(req: Any) -> None:
    req.send(200, list_green_energy_schedules(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_green_energy_schedule(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_green_energy_schedule(req.data_dir, str(req.body().get("id") or "")))


def _route_run(req: Any) -> None:
    body = req.body()
    req.send_result(run_green_energy_schedule(req.data_dir, str(body.get("id") or ""), action=str(body.get("action") or "wake"), dry_run=bool(body.get("dry_run", True))))


ROUTES = [
    ("GET",  "/api/v61/green-energy/schedules", _route_list,   "flows"),
    ("POST", "/api/v61/green-energy/save",      _route_save,   "flows"),
    ("POST", "/api/v61/green-energy/delete",    _route_delete, "flows"),
    ("POST", "/api/v61/green-energy/run",       _route_run,    "flows"),
]
