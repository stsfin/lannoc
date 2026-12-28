"""Scripts, flows and updates by a schedule, and what is coming up for an endpoint."""
from __future__ import annotations

import datetime
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from z9_rmm_asset_groups import asset_group_ids_of, dispatch_to_target, resolve_group_agent_ids
from z9_rmm_patch_policy import _normalize_patch_policy, dispatch_patch_policy_to_target
from z9_rmm_script_library import _script_too_long
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK


SCHEDULED_SCRIPT_TIMEOUT_SEC = 600  # nobody waits for it, and a backup or a clean-up takes its time


def _next_run(anchor: float, interval_min: int, after: float) -> float:
    """The first run later than `after`, counted from the anchor. Whole days keep their time on the clock when summer
    time begins or ends, also after a day on which that time did not exist."""
    n = max(0, int((after - anchor) // (interval_min * 60)))
    while True:
        if interval_min % 1440:
            ts = anchor + n * interval_min * 60
        else:
            ts = (datetime.datetime.fromtimestamp(anchor) + datetime.timedelta(minutes=n * interval_min)).timestamp()
        if ts > after:
            return ts
        n += 1


def list_rmm_schedules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "schedules": _private_copy(st.get("schedules") or [])}


def save_rmm_schedule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    target_type = str(body.get("target_type") or "group").strip().lower()
    target_id = str(body.get("target_id") or "").strip()
    run_type = str(body.get("run_type") or "script").strip().lower()
    if not name:
        return {"ok": False, "error_key": "commonErrName", "error": "Enter a name."}
    if not target_id:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Pick an endpoint or a group"}
    if target_type not in ("agent", "group") or run_type not in ("script", "flow", "patch"):
        return {"ok": False, "error": "Invalid target_type or run_type"}
    script = str(body.get("script") or "").strip()
    if run_type == "script":
        if not script:
            return {"ok": False, "error_key": "commonErrScriptReq", "error": "Script content is required"}
        too_long = _script_too_long(script, str(body.get("shell") or "").strip().lower())
        if too_long:
            return too_long
    if run_type == "flow" and not str(body.get("flow_id") or "").strip():
        return {"ok": False, "error_key": "rmmSchedErrFlow", "error": "Pick an automation flow."}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        scheds = st.setdefault("schedules", [])
        sid = str(body.get("id") or ("sch_" + secrets.token_hex(6))).strip()
        existing = next((s for s in scheds if s.get("id") == sid), {})
        interval_min = max(5, min(int(body.get("interval_min") or 1440), 43200))
        # First run: the time the browser picked (epoch, so the user's own time zone applies), else one
        # interval from now. A new schedule used to run on the next 30 s scheduler tick.
        now = time.time()
        try:
            first = float(body.get("first_run_ts") or 0)
        except (TypeError, ValueError):
            first = 0.0
        if first > now - 60:
            anchor = next_run = first
        elif existing.get("next_run_ts") and int(existing.get("interval_min") or 0) == interval_min:
            next_run = float(existing["next_run_ts"])
            anchor = float(existing.get("anchor_ts") or next_run)
            if next_run < now - 60:  # paused for a while: go on at the usual time, not at once
                next_run = _next_run(anchor, interval_min, now - 60)
        else:
            anchor = next_run = now + interval_min * 60
        rec = {
            "id": sid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "target_type": target_type,
            "target_id": target_id,
            "run_type": run_type,
            "shell": str(body.get("shell") or "").strip().lower(),
            "script": script,
            "flow_id": str(body.get("flow_id") or "").strip()[:80],
            "patch_policy": _normalize_patch_policy(body.get("patch_policy")) if run_type == "patch" else None,
            "interval_min": interval_min,
            "next_run_ts": next_run,
            "anchor_ts": anchor,
            "last_run_ts": float(existing.get("last_run_ts") or 0),
            "last_run_at": str(existing.get("last_run_at") or ""),
            "last_run_summary": str(existing.get("last_run_summary") or ""),
            "last_run_key": str(existing.get("last_run_key") or ""),
            "last_run_params": existing.get("last_run_params") or {},
        }
        scheds[:] = [s for s in scheds if s.get("id") != sid]
        scheds.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "rmm_schedule_saved", "schedule_id": sid, "name": name, "target_type": target_type, "target_id": target_id})
        return {"ok": True, "schedule": rec}


def list_agent_upcoming_runs(data_dir: Path, agent_id: str, app_patch_policy: dict[str, Any] | None = None,
                             horizon_days: int = 14) -> dict[str, Any]:
    """Scheduled work that will touch one endpoint in the next `horizon_days`: RMM schedules (scripts, flows,
    patch runs) aimed at it or at a group it is in, third-party app patching, custom log-file scans and the
    maintenance windows of its customer. Each item: kind, name, next run (epoch), repeat interval, target."""
    from z9_rmm_log_alerts import _log_rule_targets
    now = time.time()
    end = now + horizon_days * 86400
    items: list[dict[str, Any]] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        groups = {str(g.get("id")): g for g in (st.get("asset_groups") or [])}
        my_groups = {gid for gid, g in groups.items() if agent_id in resolve_group_agent_ids(st, g)}
        for sch in st.get("schedules") or []:
            if not sch.get("enabled"):
                continue
            tt, tid = str(sch.get("target_type") or ""), str(sch.get("target_id") or "")
            if not ((tt == "agent" and tid == agent_id) or (tt == "group" and tid in my_groups)):
                continue
            interval = max(300, int(sch.get("interval_min") or 1440) * 60)
            nxt = float(sch.get("next_run_ts") or now)
            if nxt < now:
                nxt = _next_run(float(sch.get("anchor_ts") or nxt), interval // 60, now)
            items.append({
                "kind": str(sch.get("run_type") or "script"), "name": str(sch.get("name") or ""), "id": sch.get("id"),
                "next_ts": nxt, "interval_min": interval // 60,
                "via": "" if tt == "agent" else str((groups.get(tid) or {}).get("name") or tid),
                "last_run_at": sch.get("last_run_at") or "", "last_run_summary": sch.get("last_run_summary") or "", "last_run_key": sch.get("last_run_key") or "", "last_run_params": sch.get("last_run_params") or {},
            })
        exec_on = bool((ag.get("capabilities") or {}).get("remote_exec"))
        for r in st.get("log_alert_rules") or []:
            if not (r.get("enabled") and r.get("source_type") == "custom_file" and exec_on):
                continue
            if agent_id not in _log_rule_targets({"agents": {agent_id: {**ag, "last_seen_ts": now}}}, r):
                continue
            every = max(5, int(r.get("cooldown_min") or 15)) * 60
            try:
                last = datetime.datetime.fromisoformat(str(r.get("last_scan_at") or "").replace("Z", "+00:00")).timestamp()
            except ValueError:
                last = 0.0
            items.append({"kind": "log_scan", "name": str(r.get("name") or ""), "id": r.get("id"),
                          "next_ts": max(now, last + every), "interval_min": every // 60, "via": ""})
        cust = str(ag.get("customer_id") or "")
        # Maintenance windows from the one store (modules/rmm/z9_maintenance.py) that cover this agent.
        import z9_maintenance as _mw
        in_groups = asset_group_ids_of(st, agent_id)
        for w in _mw.list_windows(data_dir).get("windows") or []:
            if not w.get("enabled", True) or not _mw._window_matches_agent(w, {**ag, "customer_id": cust, "group_ids": in_groups}):
                continue
            nxt = _mw.next_start(w, horizon_days=7)
            if nxt is None:
                continue
            try:
                dur_min = max(5, int(w.get("duration_min") or 60)) if str(w.get("recurrence") or "once") != "once" else 0
            except (TypeError, ValueError):
                dur_min = 60
            end_dt = (nxt + datetime.timedelta(minutes=dur_min)) if dur_min else (_mw._parse_iso(w.get("end_iso") or "") or nxt)
            items.append({"kind": "maintenance", "name": str(w.get("name") or ""), "id": w.get("id"), "next_ts": nxt.timestamp(),
                          "interval_min": 0, "via": "", "until_hour": end_dt.astimezone().hour})
        if exec_on:
            from z9_policy_updates import upcoming
            if by_folder := upcoming(data_dir, {**ag, "agent_id": agent_id}, now):
                items.append(by_folder)
        skip = bool(ag.get("app_patch_skip"))
    pol = app_patch_policy or {}
    if pol.get("enabled") and exec_on and not skip:
        try:
            from z9_app_patching import _app_patch_last_window
            last_start = _app_patch_last_window(str(pol.get("maintenance_window") or ""), str(pol.get("cadence") or "weekly"), datetime.datetime.now())
            if last_start:
                step = datetime.timedelta(days=1 if pol.get("cadence") == "daily" else 7)
                nxt_dt = last_start if last_start.timestamp() > now else last_start + step
                items.append({"kind": "app_patch", "name": "Third-party app updates", "id": "app_patching",
                              "next_ts": nxt_dt.timestamp(), "interval_min": int(step.total_seconds() // 60), "via": ""})
        except Exception:
            pass
    items = [i for i in items if i["next_ts"] <= end]
    items.sort(key=lambda i: i["next_ts"])
    return {"ok": True, "items": items, "horizon_days": horizon_days}


def delete_rmm_schedule(data_dir: Path, sched_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("schedules") or [])
        st["schedules"] = [s for s in (st.get("schedules") or []) if s.get("id") != sched_id]
        gone = len(st["schedules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "rmm_schedule_deleted", "sched_id": sched_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def run_rmm_schedule_now(
    data_dir: Path,
    sched_id: str,
    run_flow_fn: Any = None,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sch = next((s for s in (st.get("schedules") or []) if s.get("id") == sched_id), None)
        if not sch:
            return {"ok": False, "error_key": "commonErrGone", "error": "Schedule not found"}
        sch_copy = dict(sch)

    if sch_copy["run_type"] == "flow":
        if callable(run_flow_fn) and sch_copy.get("flow_id"):
            r = run_flow_fn(sch_copy["flow_id"])
        else:
            r = {"ok": False}
        summary, key, params = ("The flow was run.", "rmmSchedFlowOk", {}) if r.get("ok") and not r.get("failed") else ("The flow failed.", "rmmSchedFlowFail", {})
    elif sch_copy["run_type"] == "patch":
        r = dispatch_patch_policy_to_target(
            data_dir,
            sch_copy["target_type"],
            sch_copy["target_id"],
            sch_copy.get("patch_policy") or {},
            script_name=f"[Patch Schedule] {sch_copy['name']}",
            actor=actor,
            once_key=f"schedule:{sched_id}",
        )
    else:
        r = dispatch_to_target(
            data_dir,
            sch_copy["target_type"],
            sch_copy["target_id"],
            sch_copy.get("script") or "",
            shell=sch_copy.get("shell") or "",
            script_name=f"[Scheduled] {sch_copy['name']}",
            actor=actor,
            once_key=f"schedule:{sched_id}",
            timeout_sec=SCHEDULED_SCRIPT_TIMEOUT_SEC,
        )
    if sch_copy["run_type"] != "flow":
        if r.get("error_key") == "rmmGrpSchedGone":
            summary, key, params = r["error"], "rmmGrpSchedGone", {}
        else:
            params = {"n": int(r.get("count") or 0), "s": len(r.get("skipped") or [])}
            summary, key = f"Sent to {params['n']} endpoint(s), skipped {params['s']}", "commonSchedSent"
    failed = key in ("rmmGrpSchedGone", "rmmSchedFlowFail")

    with _STATE_LOCK:
        st = _load_state(data_dir)
        for s in st.get("schedules") or []:
            if s.get("id") == sched_id:
                s["last_run_ts"] = time.time()
                s["last_run_at"] = _now_iso()
                s["last_run_summary"], s["last_run_key"], s["last_run_params"] = summary, key, params
                break
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_schedule_executed", "schedule_id": sched_id, "name": sch_copy["name"], "summary": summary, "actor": actor})
    out = {"ok": not failed, "schedule_id": sched_id, "summary": summary, "summary_key": key, "summary_params": params}
    return {**out, "error_key": key, "error": summary} if failed else out


_FLOW_SCHEDULES_RUNNING: set[str] = set()


def _run_flow_schedule_aside(data_dir: Path, sched_id: str, run_flow_fn: Any) -> None:
    """In a thread: a flow can wait for minutes. While one is still running, its schedule starts no second one."""
    with _STATE_LOCK:
        if sched_id in _FLOW_SCHEDULES_RUNNING:
            return
        _FLOW_SCHEDULES_RUNNING.add(sched_id)

    def _go() -> None:
        try:
            run_rmm_schedule_now(data_dir, sched_id, run_flow_fn=run_flow_fn, actor="scheduler")
        except Exception as exc:
            print(f"[rmm schedule] {sched_id}: {exc}", flush=True)
        finally:
            with _STATE_LOCK:
                _FLOW_SCHEDULES_RUNNING.discard(sched_id)

    threading.Thread(target=_go, name="lannoc-rmm-flow-schedule", daemon=True).start()


def evaluate_due_rmm_schedules(data_dir: Path, run_flow_fn: Any = None, flows_in_background: bool = False) -> list[dict[str, Any]]:
    now = time.time()
    due_ids: list[str] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for s in st.get("schedules") or []:
            if not s.get("enabled"):
                continue
            interval_sec = max(300, int(s.get("interval_min") or 1440) * 60)
            nxt = s.get("next_run_ts")
            if nxt is None:  # schedules saved before next_run_ts existed
                last_ts = float(s.get("last_run_ts") or 0)
                if last_ts == 0 or (now - last_ts) >= interval_sec:
                    due_ids.append(str(s["id"]))
                    s["next_run_ts"] = now + interval_sec
                continue
            nxt = float(nxt)
            if now >= nxt:
                due_ids.append(str(s["id"]))
                # Keep the time of day: step whole intervals forward, skipping runs missed while offline.
                s["anchor_ts"] = float(s.get("anchor_ts") or nxt)
                s["next_run_ts"] = _next_run(s["anchor_ts"], interval_sec // 60, now)
        if due_ids:
            _save_state(data_dir, st)
        flow_ids = {str(s["id"]) for s in st.get("schedules") or [] if s.get("run_type") == "flow"}
    fired: list[dict[str, Any]] = []
    for sid in due_ids:
        if flows_in_background and sid in flow_ids:
            _run_flow_schedule_aside(data_dir, sid, run_flow_fn)
            continue
        try:
            fired.append(run_rmm_schedule_now(data_dir, sid, run_flow_fn=run_flow_fn, actor="scheduler"))
        except Exception as exc:  # the others that are due still run
            print(f"[rmm schedule] {sid}: {exc}", flush=True)
    return fired
