"""Off-hours power schedules: savings calculation plus optional scheduled Wake-on-LAN and safe shutdown.

Switching is off by default (`auto_switch=False`) and requires a fresh Step-Up confirmation to arm or run live.
Shutdown skips exempt devices, War Room locked devices, and devices currently in use.
"""
from __future__ import annotations

import datetime as _dt
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso, read_json, to_float, write_json
from lannoc_rmm_endpoint_tools import confirmed_actor

_LOCK = threading.Lock()
_LAST_FIRED: dict[str, str] = {}
_MAC_RE = re.compile(r"^[0-9a-fA-F]{2}([:\-][0-9a-fA-F]{2}){5}$")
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
        exempt = field("exempt_targets", [])
        exempt = exempt.split(",") if isinstance(exempt, str) else exempt if isinstance(exempt, list) else []
        exempt = list(dict.fromkeys(str(x).strip()[:120] for x in exempt if str(x).strip()))[:200]
        rec = {
            "id": sid or f"grn_{uuid.uuid4().hex[:10]}",
            "name": str(field("name", "") or "").strip()[:100],
            "targets": targets,
            "exempt_targets": exempt,
            **times,
            "days": days or list(DAYS[:5]),
            "watts_per_device": _positive(field("watts_per_device", 65.0), 65.0),
            "kwh_rate": _positive(field("kwh_rate", price_per_kwh), price_per_kwh) if own_rate else price_per_kwh,
            "own_rate": own_rate,
            "currency": str(field("currency", "EUR") or "EUR").strip().upper()[:6],
            "enabled": bool(field("enabled", True)),
            "auto_switch": bool(field("auto_switch", False)),
            "skip_in_use": bool(field("skip_in_use", True)),
            "last_run": old.get("last_run"),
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


def _resolve_node(target: str, topology: dict[str, Any] | None) -> dict[str, Any] | None:
    t_low = target.strip().lower()
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    for n in (nodes or []):
        if not isinstance(n, dict):
            continue
        if str(n.get("id") or "").lower() == t_low or str(n.get("label") or "").lower() == t_low:
            return n
        if str(n.get("mac") or "").lower() == t_low:
            return n
        ips = [str(ip).lower() for ip in (n.get("ips") or [])] + ([str(n.get("ip")).lower()] if n.get("ip") else [])
        if t_low in ips:
            return n
    return None


def _is_locked(data_dir: Path, node_id: str) -> bool:
    if not node_id:
        return False
    try:
        from lannoc_warroom import get_warroom_state
        locks = (get_warroom_state(data_dir) or {}).get("locks") or {}
        return node_id in locks
    except Exception:
        return False


def _default_wake(mac: str) -> tuple[bool, str]:
    from lannoc_wake_on_lan import send_wol_packet
    res = send_wol_packet(mac)
    return bool(res.get("ok")), str(res.get("message") or res.get("error") or "WoL sent")


def _default_shutdown(data_dir: Path, target: str, node: dict[str, Any] | None) -> tuple[bool, str]:
    """Queue OS shutdown via enrolled RMM agent if available, else return honest skipped_no_method."""
    try:
        import lannoc_rmm_agent as rmm
        agents = (rmm.list_agents(data_dir) or {}).get("agents") or []
        t_low = target.strip().lower()
        lbl_low = str((node or {}).get("label") or "").lower()
        nid_low = str((node or {}).get("id") or "").lower()
        for ag in agents:
            if not isinstance(ag, dict) or not ag.get("online") or not ag.get("remote_exec"):
                continue
            vals = {str(ag.get("id") or "").lower(), str(ag.get("hostname") or "").lower(), str(ag.get("ip") or "").lower(), str(ag.get("node_id") or "").lower()}
            if t_low in vals or (lbl_low and lbl_low in vals) or (nid_low and nid_low in vals):
                os_name = str(ag.get("os") or "").lower()
                cmd = "shutdown /s /t 30" if "win" in os_name else "shutdown -h now"
                shell = "cmd" if "win" in os_name else "bash"
                q = rmm.queue_command(data_dir, str(ag["id"]), cmd, shell=shell, actor="power_schedule")
                return bool(q.get("ok")), f"Queued RMM shutdown on {ag.get('hostname') or ag['id']}"
    except Exception as exc:
        return False, str(exc)[:160]
    return False, "No enrolled RMM agent with remote_exec found for target"


def run_green_energy_schedule(
    data_dir: Path,
    schedule_id: str,
    action: str = "wake",
    dry_run: bool = True,
    *,
    topology: dict[str, Any] | None = None,
    wake_fn: Callable[[str], tuple[bool, str]] | None = None,
    shutdown_fn: Callable[[Path, str, dict[str, Any] | None], tuple[bool, str]] | None = None,
) -> dict[str, Any]:
    """Preview (dry_run=True) or execute (dry_run=False) Wake-on-LAN / shutdown for a schedule's targets."""
    sched = next((s for s in _load(data_dir) if s.get("id") == schedule_id), None)
    if not sched:
        return {"ok": False, "error_key": "v61GreenGone", "error": "This schedule no longer exists."}
    act = "shutdown" if str(action).lower() == "shutdown" else "wake"
    exempt_set = {str(x).strip().lower() for x in (sched.get("exempt_targets") or [])}
    skip_in_use = bool(sched.get("skip_in_use", True))
    results: list[dict[str, Any]] = []

    for tgt in sched.get("targets") or []:
        node = _resolve_node(tgt, topology)
        nid = str((node or {}).get("id") or "")
        if act == "shutdown":
            if tgt.strip().lower() in exempt_set or (nid and nid.lower() in exempt_set):
                results.append({"target": tgt, "action": act, "status": "skipped_exempt", "detail": "Listed in exceptions"})
                continue
            if _is_locked(data_dir, nid):
                results.append({"target": tgt, "action": act, "status": "skipped_locked", "detail": "Protected by War Room lock"})
                continue
            if skip_in_use and isinstance(node, dict) and node.get("inUse"):
                results.append({"target": tgt, "action": act, "status": "skipped_in_use", "detail": "Device currently in use"})
                continue
        if dry_run:
            results.append({"target": tgt, "action": act, "status": "simulated"})
            continue
        if act == "wake":
            mac = tgt if _MAC_RE.match(tgt) else str((node or {}).get("mac") or "")
            if not mac or not _MAC_RE.match(mac):
                results.append({"target": tgt, "action": act, "status": "skipped_no_mac", "detail": "No MAC address found"})
                continue
            try:
                ok, detail = (wake_fn or _default_wake)(mac)
                results.append({"target": tgt, "action": act, "status": "ok" if ok else "error", "detail": detail})
            except Exception as exc:
                results.append({"target": tgt, "action": act, "status": "error", "detail": str(exc)[:160]})
        else:
            try:
                ok, detail = (shutdown_fn or _default_shutdown)(data_dir, tgt, node)
                results.append({"target": tgt, "action": act, "status": "ok" if ok else "skipped_no_method", "detail": detail})
            except Exception as exc:
                results.append({"target": tgt, "action": act, "status": "error", "detail": str(exc)[:160]})

    if not dry_run:
        with _LOCK:
            rows = _load(data_dir)
            for s in rows:
                if s.get("id") == schedule_id:
                    s["last_run"] = {"ts": now_iso(), "action": act, "results": results}
            write_json(_path(data_dir), {"schedules": rows})
    return {"ok": True, "schedule_id": schedule_id, "action": act, "dry_run": dry_run, "target_count": len(results), "results": results}


def check_power_schedules(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    *,
    now_dt: _dt.datetime | None = None,
    wake_fn: Callable[[str], tuple[bool, str]] | None = None,
    shutdown_fn: Callable[[Path, str, dict[str, Any] | None], tuple[bool, str]] | None = None,
) -> list[dict[str, Any]]:
    """Run any armed (`enabled` + `auto_switch`) schedules matching the current day & HH:MM (at most once per minute)."""
    dt = now_dt or _dt.datetime.now()
    day = DAYS[dt.weekday()]
    hhmm = dt.strftime("%H:%M")
    stamp = dt.strftime("%Y-%m-%d %H:%M")
    fired: list[dict[str, Any]] = []
    for s in _load(data_dir):
        if not s.get("enabled", True) or not s.get("auto_switch", False):
            continue
        if day not in (s.get("days") or []):
            continue
        sid = str(s.get("id") or "")
        for act, sched_time in (("shutdown", s.get("shutdown_time")), ("wake", s.get("wake_time"))):
            if str(sched_time or "").strip() != hhmm:
                continue
            fire_key = f"{sid}:{act}"
            if _LAST_FIRED.get(fire_key) == stamp:
                continue
            _LAST_FIRED[fire_key] = stamp
            res = run_green_energy_schedule(data_dir, sid, action=act, dry_run=False, topology=topology, wake_fn=wake_fn, shutdown_fn=shutdown_fn)
            fired.append(res)
    return fired


def start_power_schedule_watch(
    data_dir: Path,
    stop_event: threading.Event,
    get_topology: Callable[[], dict[str, Any]],
    log: Callable[[str], None] = print,
) -> None:
    def loop() -> None:
        while not stop_event.wait(30):
            try:
                for res in check_power_schedules(data_dir, get_topology()):
                    log(f"Power schedule {res.get('schedule_id')} ran {res.get('action')}: {res.get('target_count')} targets")
            except Exception as exc:
                log(f"Power schedule check failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="power-schedules").start()


def _price(req: Any) -> float:
    """The price from the power card, where the rest of Z9 takes it from."""
    return _positive(req.settings().get("v41PowerRateEur"), 0.15)


def _route_list(req: Any) -> None:
    req.send(200, list_green_energy_schedules(req.data_dir, _price(req)))


def _route_save(req: Any) -> None:
    body = req.body()
    if body.get("auto_switch"):
        if not confirmed_actor(req, body):
            return
    req.send_result(save_green_energy_schedule(req.data_dir, body, _price(req)))


def _route_delete(req: Any) -> None:
    req.send_result(delete_green_energy_schedule(req.data_dir, str(req.body().get("id") or "")))


def _route_run(req: Any) -> None:
    body = req.body()
    dry = body.get("dry_run", True) is not False
    if not dry:
        if not confirmed_actor(req, body):
            return
    req.send_result(run_green_energy_schedule(req.data_dir, str(body.get("id") or ""), action=str(body.get("action") or "wake"), dry_run=dry, topology=req.topology()))


ROUTES = [
    ("GET",  "/api/v61/green-energy/schedules", _route_list,   None),
    ("POST", "/api/v61/green-energy/save",      _route_save,   None),
    ("POST", "/api/v61/green-energy/delete",    _route_delete, None),
    ("POST", "/api/v61/green-energy/run",       _route_run,    None),
]
