#!/usr/bin/env python3
"""Z9 Control Center — Canary / Patch-Ring Rollouts (Pilot → Production).

Dispatches OS and/or third-party app updates to a Pilot Asset Group first,
monitors pilot command results and endpoint health during a configurable soak
window (1–168h), halts with an alert if any pilot update fails or a pilot
endpoint becomes unhealthy, and promotes (dispatching updates to Production)
automatically after a clean soak or manually on operator approval.
"""
from __future__ import annotations

import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from z9_common import read_json, write_json

_LOCK = threading.RLock()
_VALID_PATCH_TYPES = ("os", "third_party", "all")
_WAITING = ("queued", "dispatched", "running", "pending")
_OFFLINE_GRACE_SEC = 1800  # updates restart the computer: a pilot counts as lost only when it stays away


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_patch_rings.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso(dt: datetime | None = None) -> str:
    return (dt or _now_utc()).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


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
    return [x for x in read_json(p, [], list) if isinstance(x, dict)]


def _save(data_dir: Path, items: list[dict[str, Any]]) -> None:
    p = _store_path(data_dir)
    write_json(p, items)


def _audit(data_dir: Path, actor: str, action: str, rec: dict[str, Any], detail: str = "") -> None:
    try:
        from z9_rmm_store import _append_audit
        _append_audit(data_dir, {
            "actor": actor,
            "action": action,
            "rollout_id": str(rec.get("id") or ""),
            "rollout_name": str(rec.get("name") or ""),
            "detail": detail[:240],
        })
    except Exception:
        pass


def _agent_in_group(ag: dict[str, Any], group_id: str) -> bool:
    gid = group_id.strip().lower()
    groups = ag.get("group_ids") or ag.get("groups") or []
    if isinstance(groups, str):
        groups = [groups]
    if any(str(g).strip().lower() == gid for g in groups):
        return True
    if str(ag.get("asset_group") or "").strip().lower() == gid:
        return True
    return str(ag.get("role") or "").strip().lower() == gid


def _resolve_group_member_ids(data_dir: Path, group_id: str) -> list[str]:
    """Resolve endpoint IDs belonging to an RMM asset group via z9_rmm_asset_groups."""
    try:
        from z9_rmm_asset_groups import resolve_group_agent_ids
        from z9_rmm_store import _load_state_ro, _STATE_LOCK
        with _STATE_LOCK:
            st = _load_state_ro(data_dir)
            grp = next((g for g in (st.get("asset_groups") or []) if isinstance(g, dict) and str(g.get("id") or "") == group_id), None)
            if grp is not None:
                return resolve_group_agent_ids(st, grp)
    except Exception:
        pass
    return []


def _dispatch_ring_updates(
    data_dir: Path,
    group_id: str,
    patch_type: str,
    actor: str = "patch-ring",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Send OS and/or third-party updates to every eligible online endpoint in `group_id`."""
    from z9_app_patching import dispatch_app_patching, get_app_patching_policy
    from z9_rmm_store import _load_state_ro, _STATE_LOCK, ONLINE_GRACE_SEC
    from z9_rmm_updates import install_agent_updates

    member_ids = _resolve_group_member_ids(data_dir, group_id)
    if not member_ids:
        return {"sent_agents": [], "command_ids": [], "skipped": 0, "dispatched_at": _now_iso(now)}

    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        agents_map = st.get("agents") or {}
        existing_cmd_ids = set((st.get("commands") or {}).keys())

    eligible: list[str] = []
    skipped = 0
    now_ts = time.time()
    for aid in member_ids:
        ag = agents_map.get(aid)
        if not isinstance(ag, dict) or ag.get("revoked"):
            skipped += 1
            continue
        online = now_ts - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        if not online or not (ag.get("capabilities") or {}).get("remote_exec"):
            skipped += 1
            continue
        eligible.append(aid)

    sent_agents: set[str] = set()
    cmd_ids: list[str] = []

    if eligible and patch_type in ("os", "all"):
        for aid in eligible:
            res = install_agent_updates(data_dir, aid, install_all_unblocked=True, actor=actor)
            if res.get("ok"):
                sent_agents.add(aid)
                cid = str((res.get("command") or {}).get("cmd_id") or "")
                if cid and cid not in cmd_ids:
                    cmd_ids.append(cid)
            else:
                skipped += 1

    if eligible and patch_type in ("third_party", "all"):
        pol = get_app_patching_policy(data_dir)
        allowed_apps = [a for a in (pol.get("apps") or []) if str(a.get("rule") or "allow") != "block"]
        if allowed_apps:
            ap_res = dispatch_app_patching(data_dir, allowed_apps, actor=actor, agent_ids=set(eligible))
            if ap_res.get("ok") and ap_res.get("sent", 0) > 0:
                with _STATE_LOCK:
                    st2 = _load_state_ro(data_dir)
                    for cid, c in (st2.get("commands") or {}).items():
                        if cid not in existing_cmd_ids and cid not in cmd_ids and str(c.get("agent_id") or "") in eligible:
                            cmd_ids.append(cid)
                            sent_agents.add(str(c.get("agent_id") or ""))

    return {
        "sent_agents": sorted(sent_agents),
        "command_ids": cmd_ids,
        "skipped": skipped,
        "dispatched_at": _now_iso(now),
    }


def list_rollouts(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        items = _load(data_dir)
    return {"ok": True, "rollouts": items}


def only_theirs(rows: list[dict[str, Any]], ids: set[str]) -> list[dict[str, Any]]:
    """The rollouts that reached one of these endpoints, without the names of any other endpoint."""
    def cut(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: cut(v) for k, v in x.items() if k != "command_ids"}
        return [cut(v) for v in x if not isinstance(v, str) or v in ids] if isinstance(x, list) else x

    def reached(x: Any) -> bool:
        return any(reached(v) for v in (x.values() if isinstance(x, dict) else x)) if isinstance(x, (dict, list)) else x in ids
    return [cut(r) for r in rows if reached(r)]


def create_rollout(
    data_dir: Path,
    body: dict[str, Any],
    now: datetime | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    if not name:
        return {"ok": False, "error": "Rollout name is required"}
    pilot_group = str(body.get("pilot_group_id") or "").strip()[:64]
    prod_group = str(body.get("prod_group_id") or "").strip()[:64]
    if not pilot_group or not prod_group:
        return {"ok": False, "error": "Both pilot_group_id and prod_group_id are required"}
    if pilot_group == prod_group:
        return {"ok": False, "error": "Pilot and Production groups must be different"}
    patch_type = str(body.get("patch_type") or "all").strip().lower()
    if patch_type not in _VALID_PATCH_TYPES:
        patch_type = "all"
    try:
        soak_hours = max(1, min(168, int(body.get("soak_hours") or 24)))
    except (TypeError, ValueError):
        soak_hours = 24
    ref = now or _now_utc()
    rid = f"pr_{secrets.token_hex(6)}"

    pilot_dispatch = _dispatch_ring_updates(data_dir, pilot_group, patch_type, actor=f"patch-ring:{actor}", now=ref)

    rec = {
        "id": rid,
        "name": name,
        "patch_type": patch_type,
        "pilot_group_id": pilot_group,
        "prod_group_id": prod_group,
        "soak_hours": soak_hours,
        "auto_promote": bool(body.get("auto_promote", True)),
        "status": "soaking",
        "started_at": _now_iso(ref),
        "soak_until": _now_iso(ref + timedelta(hours=soak_hours)),
        "promoted_at": "",
        "halted_at": "",
        "halted_reason": "",
        "pilot_dispatch": pilot_dispatch,
        "prod_dispatch": {"sent_agents": [], "command_ids": [], "skipped": 0, "dispatched_at": ""},
        "health_summary": {
            "pilot_total": len(pilot_dispatch["sent_agents"]),
            "pilot_online": len(pilot_dispatch["sent_agents"]),
            "pending_commands": len(pilot_dispatch["command_ids"]),
            "stopped_watched_services": [],
            "failed_installs": [],
            "crash_events": [],
            "offline_pilots": [],
            "healthy": True,
            "checked_at": "",
        },
    }
    with _LOCK:
        items = _load(data_dir)
        items.insert(0, rec)
        _save(data_dir, items[:100])
    _audit(data_dir, actor, "patch_ring_started", rec, f"pilot={pilot_group} sent={len(pilot_dispatch['sent_agents'])} cmds={len(pilot_dispatch['command_ids'])}")
    return {"ok": True, "rollout": rec}


def delete_rollout(data_dir: Path, rollout_id: str) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    if not rid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        items = _load(data_dir)
        kept = [x for x in items if x.get("id") != rid]
        if len(kept) == len(items):
            return {"ok": False, "error": "Rollout not found"}
        _save(data_dir, kept)
    return {"ok": True, "deleted": rid}


def evaluate_rollout_health(
    data_dir: Path,
    rollout_id: str,
    agents: list[dict[str, Any]],
    now: datetime | None = None,
    notify_fn: Any = None,
    actor: str = "patch-ring-evaluator",
) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    halted_alert_msg = ""
    halted_name = ""
    promote_prod_group = ""
    promote_patch_type = ""

    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}

        # Match pilot endpoints via real RMM asset_groups first, falling back to _agent_in_group
        real_member_ids = set(_resolve_group_member_ids(data_dir, rec["pilot_group_id"]))
        pilot_disp = rec.get("pilot_dispatch") if isinstance(rec.get("pilot_dispatch"), dict) else {}
        dispatched_ids = set(pilot_disp.get("sent_agents") or [])
        pilot_cmd_ids = list(pilot_disp.get("command_ids") or [])

        pilot_agents = [
            a for a in (agents or [])
            if isinstance(a, dict) and (
                (real_member_ids and str(a.get("agent_id") or "") in real_member_ids)
                or (not real_member_ids and _agent_in_group(a, rec["pilot_group_id"]))
                or (str(a.get("agent_id") or "") in dispatched_ids)
            )
        ]

        stopped_svcs: list[dict[str, str]] = []
        failed_installs: list[dict[str, str]] = []
        crash_events: list[dict[str, str]] = []
        offline_pilots: list[str] = []
        online_cnt = 0
        host_by_id: dict[str, str] = {}

        for a in pilot_agents:
            aid = str(a.get("agent_id") or "")
            hn = str(a.get("hostname") or aid or "unknown")
            if aid:
                host_by_id[aid] = hn
            is_online = bool(a.get("online", True))
            if is_online:
                online_cnt += 1
            elif aid in dispatched_ids and time.time() - float(a.get("last_seen_ts") or 0) > _OFFLINE_GRACE_SEC:
                offline_pilots.append(hn)
            tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
            for svc in a.get("watched_services_down") or []:
                stopped_svcs.append({"host": hn, "service": str(svc.get("service") or "")})
            for fail in (a.get("failed_patches") or tel.get("failed_patches") or []):
                fname = fail.get("name") if isinstance(fail, dict) else str(fail)
                if fname:
                    failed_installs.append({"host": hn, "package": fname})
            for ev in (tel.get("critical_events") or []):
                msg = ev.get("message") if isinstance(ev, dict) else str(ev)
                if msg:
                    crash_events.append({"host": hn, "event": msg[:140]})

        # Inspect actual dispatched pilot command outcomes from rmm_agents.json
        # Only a command that ended well counts as a success. Its result is kept here: the command list of an endpoint is
        # trimmed, and one that is gone without a known result says nothing good.
        pending_cmds = 0
        results = pilot_disp.setdefault("results", {})
        if any(results.get(cid) != "ok" for cid in pilot_cmd_ids):
            from z9_rmm_store import _load_state_ro, _STATE_LOCK
            with _STATE_LOCK:
                cmds_map = {cid: dict((_load_state_ro(data_dir).get("commands") or {}).get(cid) or {}) for cid in pilot_cmd_ids}
            for cid in pilot_cmd_ids:
                if results.get(cid) == "ok":
                    continue
                c = cmds_map[cid]
                cst, ec = str(c.get("status") or "unknown").lower(), c.get("exit_code")
                if cst in _WAITING:
                    pending_cmds += 1
                elif cst == "completed" and ec in (None, 0, "0"):
                    results[cid] = "ok"
                else:
                    aid = str(c.get("agent_id") or "")
                    failed_installs.append({
                        "host": host_by_id.get(aid) or str(c.get("hostname") or aid or "unknown"),
                        "package": str(c.get("script_name") or cid),
                        "exit_code": str(ec if ec not in (None, 0, "0") else cst),
                    })

        healthy = (
            len(stopped_svcs) == 0
            and len(failed_installs) == 0
            and len(crash_events) == 0
            and len(offline_pilots) == 0
        )
        rec["health_summary"] = {
            "pilot_total": len(pilot_agents),
            "pilot_online": online_cnt,
            "pending_commands": pending_cmds,
            "stopped_watched_services": stopped_svcs[:25],
            "failed_installs": failed_installs[:25],
            "crash_events": crash_events[:25],
            "offline_pilots": offline_pilots[:25],
            "healthy": healthy,
            "checked_at": _now_iso(ref),
        }

        if rec["status"] in ("pilot_running", "soaking"):
            if not healthy:
                reasons = []
                if failed_installs:
                    reasons.append(f"{len(failed_installs)} failed install(s)")
                if offline_pilots:
                    reasons.append(f"{len(offline_pilots)} offline pilot endpoint(s)")
                if stopped_svcs:
                    reasons.append(f"{len(stopped_svcs)} stopped service(s)")
                if crash_events:
                    reasons.append(f"{len(crash_events)} crash event(s)")
                rec["status"] = "halted"
                rec["halted_at"] = _now_iso(ref)
                rec["halted_reason"] = "Pilot health check failed: " + ", ".join(reasons)
                rec["halted_reason_key"] = "ringHaltHealth"
                rec["halted_reason_params"] = {
                    "services": len(stopped_svcs),
                    "installs": len(failed_installs) + len(offline_pilots),
                    "crashes": len(crash_events),
                }
                halted_alert_msg = f"Canary patch rollout '{rec['name']}' halted: {rec['halted_reason']}"
                halted_name = rec["name"]
            else:
                soak_end = _parse_iso(rec.get("soak_until") or "")
                due = pending_cmds == 0 and soak_end and ref >= soak_end and rec.get("auto_promote", True)
                if due and not pilot_cmd_ids:
                    rec["status"] = "halted"
                    rec["halted_at"] = _now_iso(ref)
                    rec["halted_reason"] = "No pilot endpoint got an update, so nothing was tested. Promote by hand or start again."
                    rec["halted_reason_key"], rec["halted_reason_params"] = "ringHaltNoPilot", {}
                    halted_alert_msg = f"Canary patch rollout '{rec['name']}' halted: {rec['halted_reason']}"
                    halted_name = rec["name"]
                elif due:
                    rec["status"] = "promoted"
                    rec["promoted_at"] = _now_iso(ref)
                    rec["prod_dispatch"] = {"sent_agents": [], "command_ids": [], "skipped": 0, "dispatched_at": _now_iso(ref)}  # taken: nobody sends it twice
                    promote_prod_group = rec["prod_group_id"]
                    promote_patch_type = rec["patch_type"]
        _save(data_dir, items)

    if promote_prod_group:
        prod_disp = _dispatch_ring_updates(data_dir, promote_prod_group, promote_patch_type, actor=f"patch-ring:{actor}", now=ref)
        with _LOCK:
            items = _load(data_dir)
            rec = next((x for x in items if x.get("id") == rid), None)
            if rec:
                rec["prod_dispatch"] = prod_disp
                _save(data_dir, items)
                _audit(data_dir, actor, "patch_ring_promoted", rec, f"auto prod={promote_prod_group} sent={len(prod_disp['sent_agents'])}")
    elif halted_alert_msg:
        _audit(data_dir, actor, "patch_ring_halted", rec, halted_alert_msg)
        if callable(notify_fn):
            try:
                notify_fn("patch_ring_halted", rid, halted_name, halted_alert_msg, _now_iso(ref))
            except Exception:
                pass

    return {"ok": True, "rollout": rec}


def promote_rollout(
    data_dir: Path,
    rollout_id: str,
    now: datetime | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        already_dispatched = bool((rec.get("prod_dispatch") or {}).get("dispatched_at"))
        prod_group = rec["prod_group_id"]
        patch_type = rec["patch_type"]
        if not already_dispatched:  # taken: a second click or the scheduler does not send it again
            rec["prod_dispatch"] = {"sent_agents": [], "command_ids": [], "skipped": 0, "dispatched_at": _now_iso(ref)}
            rec["status"] = "promoted"
            _save(data_dir, items)

    prod_disp = None
    if not already_dispatched:
        prod_disp = _dispatch_ring_updates(data_dir, prod_group, patch_type, actor=f"patch-ring:{actor}", now=ref)

    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        rec["status"] = "promoted"
        rec["promoted_at"] = _now_iso(ref)
        rec["halted_reason"] = ""
        rec["halted_reason_key"] = ""
        if prod_disp is not None:
            rec["prod_dispatch"] = prod_disp
        _save(data_dir, items)
    _audit(data_dir, actor, "patch_ring_promoted", rec, f"manual prod={prod_group} sent={len((rec.get('prod_dispatch') or {}).get('sent_agents') or [])}")
    return {"ok": True, "rollout": rec}


def halt_rollout(
    data_dir: Path,
    rollout_id: str,
    reason: str = "",
    now: datetime | None = None,
    notify_fn: Any = None,
    actor: str = "admin",
) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        rec["status"] = "halted"
        rec["halted_at"] = _now_iso(ref)
        rec["halted_reason"] = str(reason or "Manually halted by operator").strip()[:200]
        rec["halted_reason_key"] = "" if str(reason or "").strip() else "ringHaltManual"
        rec["halted_reason_params"] = {}
        _save(data_dir, items)
    msg = f"Canary patch rollout '{rec['name']}' halted: {rec['halted_reason']}"
    _audit(data_dir, actor, "patch_ring_halted", rec, msg)
    if callable(notify_fn):
        try:
            notify_fn("patch_ring_halted", rid, rec["name"], msg, _now_iso(ref))
        except Exception:
            pass
    return {"ok": True, "rollout": rec}


def evaluate_due_patch_rings(data_dir: Path, notify_fn: Any = None, now: datetime | None = None) -> list[dict[str, Any]]:
    """Background scheduler tick: evaluate every active soaking/pilot rollout against live endpoint health."""
    with _LOCK:
        active_ids = [str(r.get("id") or "") for r in _load(data_dir) if r.get("status") in ("pilot_running", "soaking") and r.get("id")]
    if not active_ids:
        return []
    from z9_rmm_agent import list_rmm_agents
    agents = list_rmm_agents(data_dir).get("agents") or []
    changed: list[dict[str, Any]] = []
    for rid in active_ids:
        res = evaluate_rollout_health(data_dir, rid, agents, now=now, notify_fn=notify_fn, actor="patch-ring-scheduler")
        if res.get("ok") and res["rollout"].get("status") in ("promoted", "halted"):
            changed.append(res["rollout"])
    return changed


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
def route_patch_rings_list(req: Any) -> None:
    from z9_rmm_endpoint_tools import scoped_agent_ids
    res, ids = list_rollouts(req.data_dir), scoped_agent_ids(req)
    if ids is not None:  # rings go across customers: only those that reached one of the caller's endpoints, and only these
        res["rollouts"] = only_theirs(res["rollouts"], ids)
    req.send(200, res)


def route_patch_rings_save(req: Any) -> None:
    from z9_rmm_endpoint_tools import confirmed_actor
    body = req.body(allow_empty=False)
    who = confirmed_actor(req, body)
    if not who:
        return
    req.send_result(create_rollout(req.data_dir, body, actor=who))


def route_patch_rings_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send_result(delete_rollout(req.data_dir, str(body.get("id") or "")), fail_status=404)


def route_patch_rings_evaluate(req: Any) -> None:
    from z9_rmm_agent import list_rmm_agents
    body = req.body(allow_empty=False)
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    req.send_result(
        evaluate_rollout_health(req.data_dir, str(body.get("id") or ""), ags, notify_fn=req.service("notify_alert"), actor=req.actor()),
        fail_status=404,
    )


def route_patch_rings_promote(req: Any) -> None:
    from z9_rmm_endpoint_tools import confirmed_actor
    body = req.body(allow_empty=False)
    who = confirmed_actor(req, body)
    if not who:
        return
    req.send_result(promote_rollout(req.data_dir, str(body.get("id") or ""), actor=who), fail_status=404)


def route_patch_rings_halt(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send_result(
        halt_rollout(req.data_dir, str(body.get("id") or ""), str(body.get("reason") or ""), notify_fn=req.service("notify_alert"), actor=req.actor()),
        fail_status=404,
    )


ROUTES = [
    ("GET", "/api/v56/rmm-agent/patch-rings", route_patch_rings_list, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/save", route_patch_rings_save, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/delete", route_patch_rings_delete, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/evaluate", route_patch_rings_evaluate, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/promote", route_patch_rings_promote, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/halt", route_patch_rings_halt, "patching"),
]
