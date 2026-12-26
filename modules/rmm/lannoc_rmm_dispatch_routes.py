"""Z9 Control Center: RMM dispatch and event API routes (/api/v56/rmm-agent/*).

Running a signed script on one endpoint or on a target (one agent or an asset group), restarting an endpoint, bulk
actions over several endpoints, the endpoint event log search and its live stream, and an endpoint's upcoming runs.
The functions behind them live in lannoc_rmm_*.py and are taken from lannoc_rmm_agent.py.

Sign-in and endpoint scope (agent_id / agent_ids in the request) are checked in serve_map before the router. The RMM
role, the customers of a target that is not named by agent_id, and step-up are checked here.
"""
from __future__ import annotations

import json
from typing import Any

import lannoc_rmm_agent as _rmm
from lannoc_warroom import lock_refusal
from lannoc_rmm_endpoint_tools import _load_agents


def _allowed(req: Any, permission: str) -> bool:
    """Answers 403 and returns False when the caller's RMM user group lacks the permission."""
    ok, err = _rmm.check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, _rmm.rmm_permission_error(err))
    return ok


def _step_up(req: Any, body: dict[str, Any], message: str, always: bool = False) -> tuple[bool, dict[str, Any] | None]:
    """(go on, step-up token). When a confirmation is needed and the request has no fresh token, answers 403."""
    if not (always or req.step_up_needed()):
        return True, None
    stp = req.check_step_up(body)
    if not stp:
        req.send(403, {"ok": False, "step_up_required": True, "error_key": "liveErrStepUp", "error": message})
        return False, None
    return True, stp


def _restart_step_up(req: Any, body: dict[str, Any]) -> tuple[bool, dict[str, Any] | None]:
    """Like _step_up, but always: a restart interrupts whoever works on that computer."""
    if not req.step_up_available():
        req.send(403, {"ok": False, "error_key": "v91ErrRestartStepUp",
                       "error": "Restarting an endpoint needs an Admin PIN or SSO for confirmation. Set one up under Settings first."})
        return False, None
    return _step_up(req, body, "Fresh Admin PIN or SSO step-up verification is required before restarting an endpoint.", always=True)


def _locked(req: Any, body: dict[str, Any], agent_ids: list[Any]) -> bool:
    """True after answering 409: somebody else has locked one of these endpoints in the war room."""
    agents = _load_agents(req.data_dir)["agents"]
    recs = [agents.get(str(a)) or {} for a in agent_ids]
    return lock_refusal(req, body, *agent_ids, *(r.get(k) for r in recs for k in ("hostname", "ip")))


def _route_dispatch(req: Any) -> None:
    body = req.body() or {}
    if not _allowed(req, "rmm_scripting"):
        return
    go, stp = _step_up(req, body, "Fresh Admin PIN step-up verification is required before running remote scripts.")
    if not go:
        return
    req.send_result(_rmm.dispatch_signed_command(
        req.data_dir,
        agent_id=str(body.get("agent_id") or ""),
        script=str(body.get("script") or ""),
        shell=str(body.get("shell") or ""),
        script_name=str(body.get("script_name") or ""),
        timeout_sec=int(body.get("timeout_sec") or 60),
        variables=body.get("variables") if isinstance(body.get("variables"), dict) else None,
        inject_sdk=bool(body.get("inject_sdk", True)),
        actor=req.actor(stp),
        log_as_script=True,
    ))


def _target_agent_ids(req: Any, target_type: str, target_id: str) -> list[str]:
    """The endpoints a target reaches: the agent in target_id, or every member of the asset group."""
    if target_type != "group":
        return [target_id]
    with _rmm._STATE_LOCK:
        st = _rmm._load_state(req.data_dir)
    grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == target_id), None)
    return _rmm.resolve_group_agent_ids(st, grp) if grp else []


def _route_dispatch_target(req: Any) -> None:
    body = req.body() or {}
    if not _allowed(req, "rmm_scripting"):
        return
    t_type, t_id = str(body.get("target_type") or "group"), str(body.get("target_id") or "")
    # The scope check before the router only sees agent_id / agent_ids: check the endpoints this target reaches.
    if _rmm.rmm_scope_agent_ids(req.data_dir, req.group()) is not None:
        why = _rmm.rmm_scope_refusal(req.data_dir, req.group(), _target_agent_ids(req, t_type, t_id))
        if why:
            req.send(403, {"ok": False, "error_key": "epErrScope", "error": why})
            return
    go, stp = _step_up(req, body, "Fresh Admin PIN or SSO step-up verification is required before running remote scripts.")
    if not go:
        return
    req.send_result(_rmm.dispatch_to_target(
        req.data_dir,
        target_type=t_type,
        target_id=t_id,
        script=str(body.get("script") or ""),
        shell=str(body.get("shell") or ""),
        script_name=str(body.get("script_name") or "Group Script"),
        actor=req.actor(stp),
    ))


def _route_reboot(req: Any) -> None:
    body = req.body() or {}
    if not _allowed(req, "rmm_scripting"):
        return
    go, stp = _restart_step_up(req, body)
    if not go:
        return
    if _locked(req, body, [body.get("agent_id")]):
        return
    req.send_result(_rmm.queue_agent_reboot(
        req.data_dir,
        str(body.get("agent_id") or ""),
        actor=req.actor(stp),
        delay_sec=int(body.get("delay_sec") or 60),
        allow_defer=bool(body.get("allow_defer", False)),
        max_snooze=int(body.get("max_snooze") or 3),
    ))


def _route_bulk_action(req: Any) -> None:
    body = req.body() or {}
    act = str(body.get("action") or "").strip().lower()
    if not _allowed(req, "rmm_agent_admin" if act in ("force_update", "assign_location") else "rmm_scripting"):
        return
    stp = None
    if act in ("reboot", "script"):
        go, stp = _restart_step_up(req, body) if act == "reboot" else _step_up(req, body, "Fresh Admin PIN or SSO step-up verification is required.")
        if not go:
            return
    if act == "reboot" and _locked(req, body, list(body.get("agent_ids") or [])):
        return
    req.send_result(_rmm.run_bulk_rmm_action(req.data_dir, body, actor=req.actor(stp)))


def _route_events(req: Any) -> None:
    # Event logs and the live stream are per endpoint: they need rmm_view, and a role limited to some customers only
    # gets those customers' endpoints.
    if not _allowed(req, "rmm_view"):
        return
    seen = _rmm.rmm_scope_agent_ids(req.data_dir, req.group())
    if "text/event-stream" in str(req.headers.get("Accept") or "").lower() or str(req.query("stream")) == "1":
        _stream_events(req, seen)
        return
    res = _rmm.query_agent_events(
        req.data_dir,
        agent_id=str(req.query("agent_id")),
        log_name=str(req.query("log")),
        level=str(req.query("level")),
        event_id=str(req.query("event_id")),
        source=str(req.query("source")),
        q=str(req.query("q")),
        only_agents=seen,
    )
    req.send(200, res)


def _stream_events(req: Any, seen: set[str] | None) -> None:
    """Server-Sent Events: RMM telemetry and command chunks after ?since=, or a keepalive after ~15 s. One batch, then the
    connection ends; the browser's EventSource comes back by itself and says what it had last (Last-Event-ID)."""
    try:
        since = int(req.headers.get("Last-Event-ID") or req.query("since", "0") or 0)
    except (TypeError, ValueError):
        since = 0
    http = req.http
    http.send_response(200)
    http.send_header("Content-Type", "text/event-stream; charset=utf-8")
    http.send_header("Cache-Control", "no-cache")
    http.send_header("Connection", "close")
    http.end_headers()
    http.close_connection = True
    try:
        evs = _rmm.wait_rmm_events(since_seq=since, timeout_sec=15.0)
        if seen is not None:
            evs = [ev for ev in evs if str((ev.get("data") or {}).get("agent_id") or "") in seen]
        if evs:
            for ev in evs:
                http.wfile.write(f"id: {ev['seq']}\nevent: {ev['kind']}\ndata: {json.dumps(ev['data'])}\n\n".encode("utf-8"))
        else:
            http.wfile.write(b": keepalive\n\n")
        http.wfile.flush()
    except Exception:
        pass


def _route_upcoming(req: Any) -> None:
    aid = str(req.query("agent_id")).strip()
    ok_p, err_p = _rmm.check_rmm_permission(req.data_dir, req.group(), "rmm_view")
    refusal = err_p if not ok_p else _rmm.rmm_scope_refusal(req.data_dir, req.group(), [aid])
    if refusal:
        req.send(403, _rmm.rmm_permission_error(refusal))
        return
    from lannoc_app_patching import get_app_patching_policy
    from lannoc_common import read_json
    raw_pol = read_json(req.data_dir / "v62_app_patching.json", {})
    pol = get_app_patching_policy(req.data_dir) if isinstance(raw_pol, dict) and raw_pol else {}
    req.send_result(_rmm.list_agent_upcoming_runs(req.data_dir, aid, app_patch_policy=pol))


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("POST", _R + "dispatch", _route_dispatch, "rmm"),
    ("POST", _R + "dispatch-target", _route_dispatch_target, "rmm"),
    ("POST", _R + "reboot", _route_reboot, "rmm"),
    ("POST", _R + "bulk-action", _route_bulk_action, "rmm"),
    ("GET", _R + "events", _route_events, "rmm"),
    ("GET", _R + "upcoming", _route_upcoming, "rmm"),
]
