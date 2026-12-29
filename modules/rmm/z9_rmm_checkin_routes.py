"""Z9 Control Center: RMM agent check-in API routes (/api/v56/rmm-agent/*).

What an enrolled agent sends in: the wake long-poll, telemetry, command output (chunks and the final result), script
callbacks, and its log, container and Windows Registry snapshots; plus the end user's support request. The functions
behind them live in z9_rmm_checkin.py and z9_rmm_registration.py, z9_endpoint_logs.py, z9_endpoint_containers.py, z9_registry_editor.py,
z9_security_ops.py, z9_quick_jobs.py and z9_endpoint_rules.py.

These routes are exempt from the sign-in check (LOGIN_GATE_EXEMPT_POST_PATHS in serve_map): each authenticates the
agent's Bearer token here. The support request (from the tray icon) has no token: the core files it as an alert on the
known endpoint it names by agent id or host name.
"""
from __future__ import annotations

import json
import sys
import traceback
from typing import Any

import z9_rmm_agent as _rmm


def _log_failure(what: str, agent_id: str) -> None:
    print(f"[rmm check-in: {what} of {agent_id}] {traceback.format_exc()}", file=sys.stderr, flush=True)


_AGENT_REFUSED = {"ok": False, "error": "Invalid or revoked agent token"}


def _body(req: Any, allow_empty: bool = False) -> dict[str, Any]:
    """What an agent sent. NaN and Infinity are not JSON: stored, they would come back in a list no browser can read."""
    return json.loads(json.dumps(req.body(allow_empty=allow_empty) or {}), parse_constant=lambda _c: None)


def _agent(req: Any) -> dict[str, Any] | None:
    """The agent of the Bearer token, or None after answering 401."""
    ag = _rmm.authenticate_rmm_agent(req.data_dir, str(req.headers.get("Authorization") or ""))
    if not ag:
        req.send(401, dict(_AGENT_REFUSED))
    return ag


def _route_wake(req: Any) -> None:
    # Long poll: answered as soon as work is queued for this agent, or with wake=false after ~25 s.
    ag = _agent(req)
    if ag:
        req.send(200, {"ok": True, "wake": _rmm.wait_for_agent_work(req.data_dir, ag["agent_id"])})


def _route_telemetry(req: Any) -> None:
    ag = _agent(req)
    if not ag:
        return
    body = _body(req, allow_empty=True)
    src_ip = str((req.http.client_address or ("", 0))[0])
    res = _rmm.ingest_agent_telemetry(req.data_dir, ag["agent_id"], body, source_ip=src_ip)
    # Three things that have nothing to do with each other: one that fails must not hold up the others.
    data_dir = req.data_dir
    try:
        import z9_security_ops as _sec
        rec = _rmm._load_state(req.data_dir).get("agents", {}).get(ag["agent_id"]) or ag
        _sec.record_device_snapshot_and_diff(req.data_dir, ag["agent_id"], str(rec.get("hostname") or ag["agent_id"]),
                                             {"os_version": rec.get("os_version"), "mac": rec.get("mac"), **body, "ip": rec.get("ip") or body.get("ip")})
    except Exception:
        _log_failure("the change log", ag["agent_id"])
    import z9_endpoint_rules as _rules
    import z9_quick_jobs as _jobs
    try:
        _jobs.flush_offline_quick_jobs(
            data_dir,
            ag["agent_id"],
            dispatch_fn=lambda a_id, job: _rmm.dispatch_signed_command(data_dir, a_id, job["script"], shell=job["shell"], script_name=f"[QuickJob] {job.get('name', '')}", timeout_sec=60, actor=job.get("created_by") or "quickjob"),
        )
    except Exception:
        _log_failure("the waiting Quick Jobs", ag["agent_id"])
    try:
        _rules.apply_rules_at_check_in(data_dir, _rmm._load_state(data_dir).get("agents", {}).get(ag["agent_id"]) or ag)
    except Exception:
        _log_failure("the rules", ag["agent_id"])
    try:
        from z9_honeypot_sensors import get_sensor_decoys
        res["decoy_ports"] = get_sensor_decoys(data_dir, ag["agent_id"])
    except Exception:
        res["decoy_ports"] = []
    req.send(200, res)
    _rmm.retry_pending_onboarding(req.data_dir, ag["agent_id"])


def _route_logs_callback(req: Any) -> None:
    ag = _agent(req)
    if not ag:
        return
    body = _body(req)
    import z9_endpoint_logs
    req.send(200, z9_endpoint_logs.store_log_snapshot(req.data_dir, str(ag.get("agent_id") or ""), str(body.get("channel") or "System"), body.get("entries") or []))


def _route_containers_callback(req: Any) -> None:
    ag = _agent(req)
    if not ag:
        return
    body = _body(req)
    import z9_endpoint_containers
    req.send(200, z9_endpoint_containers.store_container_snapshot(req.data_dir, str(ag.get("agent_id") or ""), str(body.get("runtime") or "docker"), body.get("containers") or [], body.get("stats") or []))


def _route_registry_callback(req: Any) -> None:
    ag = _agent(req)
    if not ag:
        return
    import z9_registry_editor as _rp
    req.send(200, _rp.store_registry_snapshot(req.data_dir, str(ag.get("agent_id") or ""), _body(req)))


def _route_usb_devices(req: Any) -> None:
    ag = _agent(req)
    if ag:
        import z9_rmm_usb_guard
        req.send(200, z9_rmm_usb_guard.store_usb_report(req.data_dir, ag, _body(req)))


def _route_command_chunk(req: Any) -> None:
    ag = _agent(req)
    if ag:
        req.send_result(_rmm.append_command_chunk(req.data_dir, ag["agent_id"], _body(req)))


def _route_command_result(req: Any) -> None:
    ag = _agent(req)
    if ag:
        req.send_result(_rmm.submit_command_result(req.data_dir, ag["agent_id"], _body(req)))


def _route_script_callback(req: Any) -> None:
    ag = _agent(req)
    if ag:
        req.send_result(_rmm.handle_script_callback(req.data_dir, ag["agent_id"], _body(req)))


def _route_support_request(req: Any) -> None:
    ag = _agent(req)
    if not ag:
        return
    body = dict(_body(req))
    body["agent_id"] = ag["agent_id"]
    res = _rmm.handle_support_request(req.data_dir, body)
    if res.pop("too_many", False):
        req.send(429, res)
    else:
        req.send_result(res)


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("POST", _R + "wake", _route_wake, "rmm"),
    ("POST", _R + "telemetry", _route_telemetry, "rmm"),
    ("POST", _R + "logs/callback", _route_logs_callback, "rmm"),
    ("POST", _R + "containers/callback", _route_containers_callback, "rmm"),
    ("POST", _R + "registry/callback", _route_registry_callback, "rmm"),
    ("POST", _R + "usb-devices", _route_usb_devices, "rmm"),
    ("POST", _R + "command-chunk", _route_command_chunk, "rmm"),
    ("POST", _R + "command-result", _route_command_result, "rmm"),
    ("POST", _R + "script-callback", _route_script_callback, "rmm"),
    ("POST", _R + "support-request", _route_support_request, "rmm"),
]
