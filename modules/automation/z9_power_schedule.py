"""Off-hours power schedules: savings calculator plus scheduled Wake-on-LAN and RMM shutdown with preview, confirmation, and in-use exceptions."""
from __future__ import annotations

import datetime as _dt
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from z9_common import clean_mac, node_macs, now_iso, read_json, to_float, write_json
from z9_compliance_log import append_compliance_audit

_LOCK = threading.Lock()
_SCHED_LOCK = threading.Lock()
_LAST_TICK_TS: float = 0.0
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
LATE_MIN = 10  # a busy or restarted server still does what became due this many minutes ago
SHUTDOWN_WAIT_SEC = 600  # an endpoint that does not fetch the command by then is left on
BUSY_CPU = 25.0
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
    default_cur = __import__("z9_currency").get_server_currency(data_dir)
    return {
        "ok": True,
        "schedules": rows,
        "totals": {
            "currency": str(rows[-1].get("currency") or default_cur) if rows else default_cur,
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
            return {"ok": False, "error_key": "offHoursNoDev", "error": "Enter at least one device."}
        own_rate = to_float(payload.get("kwh_rate")) is not None or bool(old.get("own_rate"))
        days = field("days", None)
        days = [d for d in DAYS if d in {str(x).lower()[:3] for x in days}] if isinstance(days, list) else []
        times = {"shutdown_time": str(field("shutdown_time", "20:00")).strip(), "wake_time": str(field("wake_time", "07:00")).strip()}
        if any(_minutes(v) is None for v in times.values()):
            return {"ok": False, "error_key": "offHoursBadTime", "error": "Give the times as HH:MM."}
        rec = {
            "id": sid or f"grn_{uuid.uuid4().hex[:10]}",
            "name": str(field("name", "") or "").strip()[:100],
            "targets": targets,
            **times,
            "days": days or list(DAYS[:5]),
            "watts_per_device": _positive(field("watts_per_device", 65.0), 65.0),
            "kwh_rate": _positive(field("kwh_rate", price_per_kwh), price_per_kwh) if own_rate else price_per_kwh,
            "own_rate": own_rate,
            "currency": str(field("currency", __import__("z9_currency").get_server_currency(data_dir)) or __import__("z9_currency").get_server_currency(data_dir)).strip().upper()[:6],
            "enabled": bool(field("enabled", True)),
            "execute_enabled": bool(field("execute_enabled", False)),
            "skip_in_use": bool(field("skip_in_use", True)),
            "updated_at": now_iso(),
        }
        now = _dt.datetime.now().astimezone()
        for _, when, last in _TURNS:  # a time that has already passed today starts tomorrow, not in the minute it is saved
            same = _switches(old) and old.get(when) == rec[when]
            passed = _minutes(rec[when]) <= now.hour * 60 + now.minute
            rec[last] = str(old.get(last) or "") if same else now.strftime("%Y-%m-%d") if passed else ""
        write_json(_path(data_dir), {"schedules": [s for s in rows if s.get("id") != rec["id"]] + [rec]})
    return {"ok": True, "schedule": {**rec, "savings": _savings(rec)}}


def delete_green_energy_schedule(data_dir: Path, schedule_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _load(data_dir)
        left = [s for s in rows if s.get("id") != schedule_id]
        if len(left) < len(rows):
            write_json(_path(data_dir), {"schedules": left})
    return {"ok": True, "deleted": len(left) < len(rows)}


def _find_target(target: str, topology: dict[str, Any] | None, agents: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    """(map device, endpoint, MAC addresses) of a target typed as a MAC address, name, map id or endpoint id."""
    tl = str(target or "").strip().lower()
    typed = clean_mac(tl) if _MAC_RE.match(tl) else ""

    def agent_macs(ag: dict[str, Any]) -> list[str]:
        return [m for m in (clean_mac(x) for x in (ag.get("mac"), *(ag.get("merged_macs") or []))) if m]

    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    node = next((n for n in nodes if tl in {str(n.get(k) or "").strip().lower() for k in ("id", "label", "hostname")}
                 or typed and typed in {clean_mac(m) for m in node_macs(n)}), None)
    macs = [typed] if typed else [clean_mac(m) for m in node_macs(node)] if node else []
    live = [(aid, ag) for aid, ag in (agents or {}).items() if isinstance(ag, dict) and not ag.get("revoked")]
    hit = next(((aid, ag) for aid, ag in live if tl in (str(aid).lower(), str(ag.get("hostname") or "").lower())), None) \
        or next(((aid, ag) for aid, ag in live if set(agent_macs(ag)) & set(macs)), None)
    if hit and not macs:
        macs = agent_macs(hit[1])
    return node, {**hit[1], "agent_id": hit[0]} if hit else None, [m for m in dict.fromkeys(macs) if m][:8]


def _in_use(agent: dict[str, Any]) -> str:
    """Who is signed in, or how busy the processor is, by the endpoint's last report. Empty when nothing speaks against it."""
    telem = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    # "logged_in_users" also names accounts that nobody uses now; "signed_in" tells which are.
    users = [str(u.get("name") or "") for u in telem.get("user_accounts") or [] if isinstance(u, dict) and u.get("signed_in")]
    if any(users):
        return ", ".join(u for u in users if u)[:80]
    cpu = to_float(telem.get("cpu_pct"))
    return f"CPU {cpu:.0f} %" if cpu is not None and cpu >= BUSY_CPU else ""


def _why(status: str, key: str, text: str, **params: Any) -> dict[str, Any]:
    return {"status": status, "detail": text.format(**params) if params else text, "detailKey": key, "detailParams": params}


def _shut_down(data_dir: Path, sched: dict[str, Any], agent: dict[str, Any] | None, dry_run: bool, actor: str) -> dict[str, Any]:
    from z9_rmm_command_queue import dispatch_signed_command
    from z9_rmm_store import is_agent_online, os_kind
    if not agent:
        return _why("skipped", "offHoursNoAgent", "no computer with the Z9 agent has this name")
    if not (agent.get("capabilities") or {}).get("remote_exec"):
        return _why("skipped", "commonErrRemoteExecDisabled", "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first.")
    if not is_agent_online(agent):  # the command would wait, and turn the computer off when somebody starts it
        return _why("skipped", "repOfflineLbl", "Offline")
    if sched.get("skip_in_use", True) and (what := _in_use(agent)):
        return _why("skipped_in_use", "offHoursInUse", "in use: {what}", what=what)
    if dry_run:
        return {"status": "simulated", "method": "rmm_shutdown"}
    windows = os_kind(agent.get("os")) == "windows"
    script = "shutdown.exe /s /t 60 /c 'Z9: off-hours power schedule'" if windows else "shutdown -h +1 'Z9: off-hours power schedule'"
    res = dispatch_signed_command(data_dir, str(agent["agent_id"]), script, shell="powershell" if windows else "sh", script_name="Off-hours shutdown",
                                  actor=actor, inject_sdk=False, wait_sec=SHUTDOWN_WAIT_SEC, once_key=f"off-hours:{sched.get('id')}")
    if res.get("ok"):
        return {"status": "queued", "method": "rmm_shutdown"}
    return {"status": "error", "detail": str(res.get("error") or ""), "detailKey": res.get("error_key") or "", "detailParams": res.get("error_params") or {}}


def _wake(macs: list[str], dry_run: bool) -> dict[str, Any]:
    from z9_wake_on_lan import send_wol_magic_packet
    if not macs:
        return _why("skipped", "offHoursNoMac", "no MAC address known, so it can't be woken")
    if not dry_run:
        try:
            for mac in macs:
                send_wol_magic_packet(mac)
        except (OSError, ValueError) as exc:
            return {"status": "error", "detail": str(exc)}
    return {"status": "simulated" if dry_run else "sent", "method": "wol", "macs": macs}


def run_green_energy_schedule(data_dir: Path, schedule_id: str, action: str = "wake", dry_run: bool = True, *,
                              topology: dict[str, Any] | None = None, actor: str = "admin") -> dict[str, Any]:
    """What a run would do (dry_run), or the run itself: Wake-on-LAN, or a shutdown through the Z9 agent."""
    from z9_rmm_endpoint_tools import _load_agents
    from z9_warroom import _locked_answer, automation_lock, find_device_lock
    sched = next((s for s in _load(data_dir) if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error_key": "offHoursGone", "error": "This schedule no longer exists."}
    if not dry_run and not sched.get("execute_enabled"):
        return {"ok": False, "error_key": "offHoursNotRun", "error": "This schedule only calculates. Add it again with automatic switching on."}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    agents = _load_agents(data_dir).get("agents") or {}
    results: list[dict[str, Any]] = []
    for tgt in sched.get("targets") or []:
        node, agent, macs = _find_target(tgt, topology, agents)
        if act == "wake":
            res = _wake(macs, dry_run)
        else:
            names = [tgt, (node or {}).get("id"), *((agent or {}).get(k) for k in ("agent_id", "hostname", "ip"))]
            lock = find_device_lock(data_dir, topology or {}, names, None) if dry_run else None
            if not dry_run:
                held = automation_lock(data_dir, topology or {}, f"off-hours: {sched.get('name') or schedule_id}", names)
            else:
                held = _locked_answer(lock) if lock else None
            if held:
                res = {"status": "skipped", "detail": held["error"], "detailKey": held.get("error_key") or "", "detailParams": held.get("error_params") or {}}
            else:
                res = _shut_down(data_dir, sched, agent, dry_run, actor)
        results.append({"target": tgt, "action": act, **res})
    if not dry_run:
        append_compliance_audit(data_dir, actor, f"power_schedule.{act}", str(sched.get("name") or schedule_id), details={
            "schedule_id": schedule_id, "done": sum(r["status"] in ("queued", "sent") for r in results), "of": len(results)})
    return {"ok": True, "schedule_id": schedule_id, "action": act, "dry_run": dry_run, "target_count": len(results), "results": results}


_TURNS = (("shutdown", "shutdown_time", "last_shutdown_date"), ("wake", "wake_time", "last_wake_date"))


def _switches(s: dict[str, Any]) -> bool:
    return bool(s.get("enabled", True) and s.get("execute_enabled"))


def tick_due_power_schedules(data_dir: Path, topology: dict[str, Any] | None, now_dt: _dt.datetime | None = None) -> list[dict[str, Any]]:
    """Runs what became due in the last LATE_MIN minutes, once a day. The mark is saved before the run, so nothing runs twice."""
    dt = now_dt or _dt.datetime.now().astimezone()
    today, minute = dt.strftime("%Y-%m-%d"), dt.hour * 60 + dt.minute
    due: list[tuple[str, str]] = []
    with _LOCK:
        rows = _load(data_dir)
        for s in rows:
            if not _switches(s) or DAYS[dt.weekday()] not in (s.get("days") or []):
                continue
            for act, when, last in _TURNS:
                at = _minutes(s.get(when))
                if at is not None and 0 <= minute - at < LATE_MIN and s.get(last) != today:
                    s[last] = today
                    due.append((str(s.get("id")), act))
        if due:
            write_json(_path(data_dir), {"schedules": rows})
    return [run_green_energy_schedule(data_dir, sid, act, False, topology=topology, actor="scheduler") for sid, act in due]


def maybe_tick_power_schedules(data_dir: Path, load_topology: Callable[[], dict[str, Any]]) -> bool:
    """For the server's background loop: looks every 45 seconds, on a thread of its own."""
    global _LAST_TICK_TS
    if time.time() - _LAST_TICK_TS < 45 or not any(_switches(s) for s in _load(data_dir)) or not _SCHED_LOCK.acquire(blocking=False):
        return False
    _LAST_TICK_TS = time.time()

    def _run() -> None:
        try:
            tick_due_power_schedules(data_dir, load_topology())
        except Exception as exc:
            print(f"[power schedule] {exc}", flush=True)
        finally:
            _SCHED_LOCK.release()

    threading.Thread(target=_run, name="z9-power-schedule-tick", daemon=True).start()
    return True


def _price(req: Any) -> float:
    """The price from the power card, where the rest of Z9 takes it from."""
    return _positive(req.settings().get("v41PowerRateEur"), 0.15)


def _route_list(req: Any) -> None:
    req.send(200, list_green_energy_schedules(req.data_dir, _price(req)))


def _may_switch(req: Any) -> bool:
    """Shutting down endpoints needs the same right as a restart in the RMM console. Answers 403 without it."""
    from z9_rmm_agent import check_rmm_permission, rmm_permission_error
    ok, err = check_rmm_permission(req.data_dir, req.group(), "rmm_scripting")
    if not ok:
        req.send(403, rmm_permission_error(err))
    return ok


def _route_save(req: Any) -> None:
    body = req.body()
    old = next((s for s in _load(req.data_dir) if s.get("id") == str(body.get("id") or "").strip()), {})
    after = {k: body[k] if body.get(k) is not None else old.get(k, d) for k, d in (("enabled", True), ("execute_enabled", False))}
    if _switches(after):  # also a change of the devices or times of one that already switches
        if not _may_switch(req):
            return
        ok, _ = req.require_step_up(body, "Confirm again to let Z9 switch devices by this schedule.", "commonStepUpNeeded")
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
        if not _may_switch(req):
            return
        ok, stp = req.require_step_up(body, "Fresh confirmation is required to run an off-hours power action.", "commonStepUpNeeded")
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
