"""Off-hours power schedules: savings calculator plus scheduled Wake-on-LAN and RMM shutdown with preview, confirmation, and in-use exceptions."""
from __future__ import annotations

import datetime as _dt
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from lannoc_common import clean_mac, node_macs, now_iso, read_json, to_float, write_json
from lannoc_compliance_log import append_compliance_audit

_LOCK = threading.Lock()
_SCHED_LOCK = threading.Lock()
_LAST_TICK_TS: float = 0.0
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
KG_CO2_PER_KWH = 0.23
WEEKS_PER_MONTH = 4.33
_MAC_RE = re.compile(r"^(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}$")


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
            "execute_enabled": bool(field("execute_enabled", False)),
            "skip_in_use": bool(field("skip_in_use", True)),
            "last_shutdown_date": str(old.get("last_shutdown_date") or ""),
            "last_wake_date": str(old.get("last_wake_date") or ""),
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


def _resolve_target(target: str, topology: dict[str, Any] | None, agents: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str]:
    """Resolve a target string (MAC, hostname, node ID, or agent ID) to (node, agent, mac)."""
    t = str(target or "").strip()
    tl = t.lower()
    mac = clean_mac(t) if _MAC_RE.match(t) else ""
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    node = next((
        n for n in nodes
        if str(n.get("id") or "").lower() == tl
        or str(n.get("label") or "").lower() == tl
        or str(n.get("hostname") or "").lower() == tl
        or (mac and mac in {clean_mac(m) for m in node_macs(n)})
    ), None)
    if node and not mac:
        macs = node_macs(node)
        mac = clean_mac(macs[0]) if macs else ""
    agent = None
    for aid, ag in (agents or {}).items():
        if not isinstance(ag, dict) or ag.get("revoked"):
            continue
        if (str(aid).lower() == tl
                or str(ag.get("hostname") or "").lower() == tl
                or (mac and clean_mac(ag.get("mac")) == mac)):
            agent = {**ag, "agent_id": aid}
            if not mac and ag.get("mac"):
                mac = clean_mac(ag.get("mac"))
            break
    return node, agent, mac


def _in_use_reason(data_dir: Path, node: dict[str, Any] | None, agent: dict[str, Any] | None) -> str:
    """Return a non-empty reason if the device appears to be actively in use or locked."""
    if node and node.get("id"):
        try:
            from lannoc_warroom import get_war_room_locks
            locks = get_war_room_locks(data_dir)
            if str(node["id"]) in (locks if isinstance(locks, dict) else {}):
                return "War Room lock active"
        except Exception:
            pass
    if agent:
        telem = agent.get("last_telemetry") if isinstance(agent.get("last_telemetry"), dict) else {}
        user = str(telem.get("logged_in_user") or agent.get("logged_in_user") or "").strip()
        if user:
            return f"User signed in ({user})"
        cpu = to_float(telem.get("cpu_pct") if telem.get("cpu_pct") is not None else agent.get("cpu_pct"))
        if cpu is not None and cpu >= 25.0:
            return f"Active load ({cpu:.0f}% CPU)"
    return ""


def run_green_energy_schedule(
    data_dir: Path,
    schedule_id: str,
    action: str = "wake",
    dry_run: bool = True,
    *,
    topology: dict[str, Any] | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    """Preview (dry_run=True) or execute real Wake-on-LAN / RMM shutdown for a schedule, respecting in-use exceptions."""
    sched = next((s for s in _load(data_dir) if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error_key": "v61GreenGone", "error": "This schedule no longer exists."}
    if not dry_run and not sched.get("execute_enabled"):
        return {"ok": False, "error_key": "v61GreenNotRun", "error": "Enable automatic switching on this schedule first (with confirmation)."}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    skip_in_use = bool(sched.get("skip_in_use", True))
    from lannoc_rmm_endpoint_tools import _load_agents
    agents = (_load_agents(data_dir) or {}).get("agents") or {}

    results: list[dict[str, Any]] = []
    for tgt in sched.get("targets") or []:
        node, agent, mac = _resolve_target(tgt, topology, agents)
        if act == "shutdown" and skip_in_use:
            reason = _in_use_reason(data_dir, node, agent)
            if reason:
                results.append({"target": tgt, "action": act, "status": "skipped_in_use", "detail": reason})
                continue
        if dry_run:
            method = ("wol" if mac else "no_mac") if act == "wake" else ("rmm_shutdown" if agent else "no_agent")
            results.append({"target": tgt, "action": act, "status": "simulated", "method": method, "mac": mac, "agentId": (agent or {}).get("agent_id", "")})
            continue
        if act == "wake":
            if not mac:
                results.append({"target": tgt, "action": act, "status": "skipped_unmatched", "detail": "No MAC address found for Wake-on-LAN"})
                continue
            try:
                from lannoc_wake_on_lan import send_wol_magic_packet
                send_wol_magic_packet(mac)
                results.append({"target": tgt, "action": act, "status": "sent", "method": "wol", "mac": mac})
            except Exception as exc:
                results.append({"target": tgt, "action": act, "status": "error", "detail": str(exc)})
        else:
            if not agent:
                results.append({"target": tgt, "action": act, "status": "skipped_unmatched", "detail": "No enrolled RMM agent matched for shutdown"})
                continue
            try:
                from lannoc_rmm_command_queue import dispatch_signed_command
                os_s = str(agent.get("os") or "").lower()
                if "win" in os_s:
                    shell, cmd = "powershell", "shutdown /s /t 60 /c 'Z9 scheduled off-hours shutdown'"
                else:
                    shell, cmd = "sh", "shutdown -h +1 'Z9 scheduled off-hours shutdown'"
                q = dispatch_signed_command(data_dir, str(agent["agent_id"]), cmd, shell=shell, actor=actor)
                results.append({"target": tgt, "action": act, "status": "queued" if q.get("ok") else "error", "method": "rmm_shutdown",
                                "agentId": agent["agent_id"], "commandId": q.get("command_id", ""), "detail": q.get("error", "")})
            except Exception as exc:
                results.append({"target": tgt, "action": act, "status": "error", "detail": str(exc)})

    if not dry_run:
        append_compliance_audit(data_dir, actor, f"power_schedule.{act}", str(sched.get("name") or schedule_id),
                                details={"schedule_id": schedule_id, "count": len(results)})
    return {"ok": True, "schedule_id": schedule_id, "action": act, "dry_run": dry_run, "target_count": len(results), "results": results}


def tick_due_power_schedules(
    data_dir: Path,
    topology: dict[str, Any] | None,
    now_dt: _dt.datetime | None = None,
) -> list[dict[str, Any]]:
    """Run any enabled + execute_enabled schedule whose shutdown_time or wake_time matches now_dt's local HH:MM."""
    dt = now_dt or _dt.datetime.now().astimezone()
    day_key = DAYS[dt.weekday()]
    hhmm = dt.strftime("%H:%M")
    today = dt.strftime("%Y-%m-%d")
    executed: list[dict[str, Any]] = []
    with _LOCK:
        rows = _load(data_dir)
    changed = False
    for s in rows:
        if not (s.get("enabled", True) and s.get("execute_enabled")):
            continue
        if day_key not in (s.get("days") or []):
            continue
        if s.get("shutdown_time") == hhmm and s.get("last_shutdown_date") != today:
            executed.append(run_green_energy_schedule(data_dir, str(s["id"]), action="shutdown", dry_run=False, topology=topology, actor="scheduler"))
            s["last_shutdown_date"] = today
            changed = True
        if s.get("wake_time") == hhmm and s.get("last_wake_date") != today:
            executed.append(run_green_energy_schedule(data_dir, str(s["id"]), action="wake", dry_run=False, topology=topology, actor="scheduler"))
            s["last_wake_date"] = today
            changed = True
    if changed:
        with _LOCK:
            write_json(_path(data_dir), {"schedules": rows})
    return executed


def maybe_tick_power_schedules(data_dir: Path, load_topology: Callable[[], dict[str, Any]]) -> bool:
    """Non-blocking background scheduler hook called from serve_map's periodic loop."""
    global _LAST_TICK_TS
    now = time.time()
    if (now - _LAST_TICK_TS) < 45:
        return False
    if not _SCHED_LOCK.acquire(blocking=False):
        return False
    _LAST_TICK_TS = now

    def _run() -> None:
        try:
            tick_due_power_schedules(data_dir, load_topology())
        finally:
            _SCHED_LOCK.release()

    threading.Thread(target=_run, name="z9-power-schedule-tick", daemon=True).start()
    return True


def _price(req: Any) -> float:
    """The price from the power card, where the rest of Z9 takes it from."""
    return _positive(req.settings().get("v41PowerRateEur"), 0.15)


def _route_list(req: Any) -> None:
    req.send(200, list_green_energy_schedules(req.data_dir, _price(req)))


def _route_save(req: Any) -> None:
    body = req.body()
    if body.get("execute_enabled") is True:
        ok, _ = req.require_step_up(body, "Fresh confirmation is required to enable automatic off-hours power switching.", "v87StepUpNeeded")
        if not ok:
            return
    req.send_result(save_green_energy_schedule(req.data_dir, body, _price(req)))


def _route_delete(req: Any) -> None:
    req.send_result(delete_green_energy_schedule(req.data_dir, str(req.body().get("id") or "")))


def _route_run(req: Any) -> None:
    body = req.body()
    dry = body.get("dry_run", True) is not False
    actor = req.actor()
    if not dry:
        ok, stp = req.require_step_up(body, "Fresh confirmation is required to run an off-hours power action.", "v87StepUpNeeded")
        if not ok:
            return
        actor = req.actor(stp)
    req.send_result(run_green_energy_schedule(
        req.data_dir,
        str(body.get("id") or ""),
        action=str(body.get("action") or "wake"),
        dry_run=dry,
        topology=req.topology(),
        actor=actor,
    ))


ROUTES = [
    ("GET",  "/api/v61/green-energy/schedules", _route_list,   None, "signed_in"),
    ("POST", "/api/v61/green-energy/save",      _route_save,   None, "settings:write"),
    ("POST", "/api/v61/green-energy/delete",    _route_delete, None, "settings:write"),
    ("POST", "/api/v61/green-energy/run",       _route_run,    None, "settings:write"),
]
