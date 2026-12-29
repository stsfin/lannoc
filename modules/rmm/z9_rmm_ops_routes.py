"""Z9 Control Center: RMM endpoint operations API routes (/api/v56/rmm-agent/*).

The agent list, process snapshots and actions, service and app operations, reports and inventory, location, Wake-on-LAN
relay, forced updates, live logs and their AI explanation, local accounts, the Windows Registry, host isolation, the
ransomware canary, containers, Safe Mode, Identify, file integrity checks, the BitLocker escrow key and the session log.
The functions behind them live in z9_rmm_agent.py (which passes the RMM names on), z9_endpoint_logs.py, z9_local_admins.py, z9_endpoint_containers.py, z9_rmm_services.py,
z9_registry_editor.py, z9_security_ops.py and z9_session_log.py.

Sign-in, endpoint scope (agent_id / agent_ids in the request) and the RMM role checks of RMM_PERMISSION_POST_PATHS run in
serve_map before the router. The handlers that check a role or ask for step-up themselves do it here, as they did there.
"""
from __future__ import annotations

import shlex
from typing import Any

import z9_rmm_agent as _rmm
from z9_common import ps_literal, to_float
from z9_rmm_endpoint_tools import allowed, scoped_agent_ids, visible
from z9_rmm_roles import in_scope
import z9_session_log


def _allowed(req: Any, permission: str) -> bool:
    """Answers 403 and returns False when the caller's RMM user group lacks the permission."""
    ok, err = _rmm.check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, _rmm.rmm_permission_error(err))
    return ok


def _agent(req: Any, aid: str) -> dict[str, Any] | None:
    return next((a for a in (_rmm.list_rmm_agents(req.data_dir).get("agents") or []) if a.get("agent_id") == aid), None)


def _agent_or_404(req: Any, aid: str) -> dict[str, Any] | None:
    ag = _agent(req, aid)
    if not ag or ag.get("revoked"):
        req.send(404, {"ok": False, "error": "Agent not found", "error_key": "commonErrAgentNotFound"})
        return None
    return ag


def _whole(value: Any, default: int) -> int:
    """A number from the request, or the default when it is none."""
    return int(to_float(value) or default)


def _refuse(req: Any, why: dict[str, Any]) -> None:
    req.send(400, {"ok": False, **why})


def _aid(body: dict[str, Any]) -> str:
    return str(body.get("agent_id") or "").strip()


def _step_up_refused(req: Any, body: dict[str, Any], message: str) -> bool:
    """When step-up is set up and the request has no fresh token, answers 403 and returns True."""
    if req.step_up_available() and not req.check_step_up(body):
        req.send(403, {"ok": False, "step_up_required": True, "error_key": "commonStepUpNeeded", "error": message})
        return True
    return False


def _step_up_or_pin_refused(req: Any, body: dict[str, Any], message: str, error_key: str = "") -> bool:
    """As _step_up_refused, but the PIN or password in the body also passes."""
    if req.step_up_available() and not req.check_step_up(body, allow_pin=True):
        res: dict[str, Any] = {"ok": False, "error": message, "step_up_required": True}
        if error_key:
            res["error_key"] = error_key
        req.send(403, res)
        return True
    return False


# --- read -------------------------------------------------------------------------------------------------------

def _route_list(req: Any) -> None:
    # The signed-in user's RMM role decides what is listed: it needs rmm_view, and a role limited to some customers only
    # sees those customers' agents and their commands.
    gid = req.group()
    if not _allowed(req, "rmm_view"):
        return
    res = _rmm.list_rmm_agents(req.data_dir)
    scope = _rmm.rmm_group_customer_scope(req.data_dir, gid)
    if scope is not None:
        res["agents"] = [a for a in res.get("agents") or [] if in_scope(scope, a.get("customer_id"), a.get("site"))]
        ids = {str(a.get("agent_id") or "") for a in res["agents"]}
        res["commands"] = [c for c in res.get("commands") or [] if str(c.get("agent_id") or "") in ids]
    req.send(200, res)


def _route_processes(req: Any) -> None:
    # Latest process snapshot of one agent (task-manager / top panel next to Remote Desktop and the terminal).
    if not _allowed(req, "rmm_view"):
        return
    aid = str(req.query("agent_id"))
    ag = _agent_or_404(req, aid)
    if not ag:
        return
    req.send(200, {"ok": True, "agent_id": aid, "os": ag.get("os"), "online": ag.get("online"),
                   "processes": ag.get("live_processes") or [], "summary": ag.get("live_process_summary") or {},
                   "at": ag.get("processes_at") or ""})


def _route_session_log(req: Any) -> None:
    # Recordings and script output can contain anything that was on screen: agent admins only.
    if not _allowed(req, "rmm_agent_admin"):
        return
    q1 = lambda k, d="": str(req.query(k, d)).strip()  # noqa: E731
    req.send(200, z9_session_log.list_entries(
        req.data_dir, kind=q1("kind"), agent_id=q1("agent_id"), query=q1("q"),
        page=_whole(q1("page"), 1), per_page=_whole(q1("per_page"), 25), only_agents=scoped_agent_ids(req)))


def _route_session_log_entry(req: Any) -> None:
    if not _allowed(req, "rmm_agent_admin"):
        return
    res = z9_session_log.get_entry(req.data_dir, str(req.query("id")).strip())
    if res.get("ok") and not allowed(req, "rmm_agent_admin", [str(res["entry"].get("agent_id") or "")]):
        return
    req.send(200 if res.get("ok") else 404, res)


def _route_log_snapshot(req: Any) -> None:
    import z9_endpoint_logs
    if not _allowed(req, "rmm_view"):
        return
    req.send(200, z9_endpoint_logs.get_log_snapshot(req.data_dir, str(req.query("agent_id")).strip()))


def _route_admin_drift(req: Any) -> None:
    import z9_local_admins
    if not _allowed(req, "rmm_view"):
        return
    aid = str(req.query("agent_id")).strip()
    ag = _agent_or_404(req, aid) if aid else None
    if aid and not ag:
        return
    res = z9_local_admins.get_admin_drift_status(req.data_dir, ag)
    req.send(200, {**res, "alerts": visible(req, res.get("alerts") or [])})


def _route_registry_snapshot(req: Any) -> None:
    import z9_registry_editor as _rp
    if not _allowed(req, "rmm_view"):
        return
    req.send(200, _rp.get_registry_snapshot(req.data_dir, str(req.query("agent_id")).strip()))


def _route_security_ops(req: Any) -> None:
    import z9_security_ops as _sec
    if not _allowed(req, "rmm_view"):
        return
    aid = str(req.query("agent_id")).strip()
    res, ids = _sec.get_security_ops_status(req.data_dir, aid), scoped_agent_ids(req)
    if aid:
        from z9_rmm_command_effects import pending_effects
        res["pending"] = sorted(pending_effects(_rmm._load_state(req.data_dir), aid))
    if ids is not None and "isolated_agents" in res:
        res["isolated_agents"] = {a: v for a, v in res["isolated_agents"].items() if a in ids}
        res["canary_events"] = visible(req, res["canary_events"])
    req.send(200, res)


# --- agent callback -------------------------------------------------------------------------------------------

def _route_services_callback(req: Any) -> None:
    import z9_rmm_services as _rmm_svc
    ag = _rmm.authenticate_rmm_agent(req.data_dir, str(req.headers.get("Authorization") or ""))
    if not ag:
        req.send(401, {"ok": False, "error": "Invalid or revoked agent token"})
        return
    req.send_result(_rmm_svc.ingest_service_inventory(req.data_dir, str(ag.get("agent_id") or ""), req.body()))


# --- actions --------------------------------------------------------------------------------------------------

def _route_location(req: Any) -> None:
    body = req.body()
    scope = _rmm.rmm_group_customer_scope(req.data_dir, req.group())
    if scope is not None and ("customer_id" in body or "site" in body):
        # Who is limited to some customers or sites may not move an endpoint out of them.
        now = next((a for a in _rmm.list_rmm_agents(req.data_dir).get("agents") or [] if a.get("agent_id") == body.get("agent_id")), {})
        if not in_scope(scope, body.get("customer_id", now.get("customer_id")), body.get("site", now.get("site"))):
            req.send(403, {"ok": False, "error_key": "rmmOpsErrRoleCustomer", "error": "Your role cannot manage this customer's endpoints."})
            return
    req.send_result(_rmm.set_agent_location(req.data_dir, str(body.get("agent_id") or ""), body, actor=req.actor()))


def _route_session_summarize(req: Any) -> None:
    body = req.body()
    if not _allowed(req, "rmm_agent_admin"):
        return
    seen = z9_session_log.get_entry(req.data_dir, str(body.get("id") or ""))
    if seen.get("ok") and not allowed(req, "rmm_agent_admin", [str(seen["entry"].get("agent_id") or "")]):
        return
    req.send_result(z9_session_log.summarize_entry(req.data_dir, str(body.get("id") or ""), req.service("session_summary_ai"),
                                                       requested_by=req.actor()))


def _route_collect_processes(req: Any) -> None:
    body = req.body()
    if not _allowed(req, "rmm_view"):
        return
    req.send_result(_rmm.collect_agent_processes(req.data_dir, str(body.get("agent_id") or ""), actor=req.actor()))


def _route_process_action(req: Any) -> None:
    body = req.body()
    if not _allowed(req, "rmm_scripting"):
        return
    req.send_result(_rmm.run_agent_service_or_kill(req.data_dir, str(body.get("agent_id") or ""), str(body.get("action") or ""),
                                                   str(body.get("target") or ""), actor=req.actor()))


def _route_report_now(req: Any) -> None:
    body = req.body()
    what = body.get("what") if isinstance(body.get("what"), list) else None
    req.send_result(_rmm.request_agent_report(req.data_dir, str(body.get("agent_id") or ""), what, actor=req.actor()))


def _route_inventory(req: Any) -> None:
    req.send_result(_rmm.collect_agent_inventory_and_health(req.data_dir, str(req.body().get("agent_id") or ""), actor=req.actor()))


def _route_app_auto_update(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.set_agent_app_patch_skip(req.data_dir, str(body.get("agent_id") or ""), bool(body.get("skip")), actor=req.actor()))


def _route_app_uninstall(req: Any) -> None:
    body = req.body()
    stp = None
    if req.step_up_needed():
        stp = req.check_step_up(body)
        if not stp:
            req.send(403, {"ok": False, "step_up_required": True, "error_key": "commonStepUpNeeded", "error": "Confirm with your PIN or password, a passkey or single sign-on to uninstall software."})
            return
    req.send_result(_rmm.uninstall_agent_app(req.data_dir, str(body.get("agent_id") or ""), str(body.get("uid") or ""),
                                             actor=req.actor(stp), group_id=req.group()))


def _route_escrow_key(req: Any) -> None:
    body = req.body()
    if _step_up_refused(req, body, "Confirm with your PIN or password, a passkey or single sign-on to reveal BitLocker recovery key."):
        return
    req.send_result(_rmm.reveal_escrow_recovery_key(req.data_dir, str(body.get("agent_id") or ""), actor=req.actor()))


def _route_wol(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.relay_wol_via_agent(req.data_dir, str(body.get("relay_agent_id") or ""), str(body.get("mac") or ""),
                                             actor=req.actor()))


def _route_force_update(req: Any) -> None:
    if not _allowed(req, "rmm_agent_admin"):
        return
    req.send_result(_rmm.request_force_agent_update(req.data_dir, str(req.body().get("agent_id") or ""), actor=req.actor()))


def _route_service_op(req: Any) -> None:
    import z9_rmm_services as _rmm_svc
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm_svc.queue_service_operation(
        req.data_dir, _aid(body), str(body.get("action") or "").strip(),
        service_name=str(body.get("service_name") or "").strip(), startup=str(body.get("startup") or "").strip(), actor=req.actor()))


def _route_service_watchlist(req: Any) -> None:
    import z9_rmm_services as _rmm_svc
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm_svc.save_service_watchlist(
        req.data_dir, str(body.get("target_type") or "agent").strip(), str(body.get("target_id") or body.get("agent_id") or "").strip(),
        body.get("watched") if "watched" in body else body.get("watched_services"),
        body.get("ignored") if "ignored" in body else body.get("ignored_services"), actor=req.actor()))


def _route_log_tail(req: Any) -> None:
    import z9_endpoint_logs
    body = req.body()
    aid = _aid(body)
    ag = _agent_or_404(req, aid)
    if not ag:
        return
    interp, script = z9_endpoint_logs.build_log_tail_script(str(ag.get("os") or "linux"), channel=str(body.get("channel") or "System"),
                                                level=str(body.get("level") or "all"), lines=_whole(body.get("lines"), 50),
                                                unit=str(body.get("unit") or ""))
    req.send_result(_rmm.dispatch_signed_command(req.data_dir, aid, script, shell=interp, script_name="[Logs] Live Log Tail",
                                                 timeout_sec=45, actor=req.actor()))


def _route_log_explain(req: Any) -> None:
    import z9_endpoint_logs
    from z9_local_ai import _call_local_llm
    body = req.body()
    saved = req.settings()
    req.send_result(z9_endpoint_logs.explain_log_entry_ai(body.get("entry") if isinstance(body.get("entry"), dict) else body,
                                              ask=lambda rules, question: _call_local_llm(saved, rules, question, timeout=60),
                                              os_kind=str(body.get("os") or "")))


def _route_account_action(req: Any) -> None:
    import z9_local_admins
    body = req.body()
    aid = _aid(body)
    action = str(body.get("action") or "").strip().lower()
    ag = _agent_or_404(req, aid)
    if not ag:
        return
    if action == "accept_baseline":
        req.send_result(_rmm.accept_admin_baseline(req.data_dir, aid, actor=req.actor(), seen=body.get("seen")))
        return
    if _step_up_or_pin_refused(req, body, "Confirm with your PIN or password, a passkey or single sign-on for account actions.", "commonStepUpNeeded"):
        return
    pw = str(body.get("new_password") or "")
    interp, script_or_err = z9_local_admins.build_account_action_script(str(ag.get("os") or ""), action, str(body.get("username") or ""), pw)
    if not interp:
        _refuse(req, script_or_err)
        return
    # The password stands quoted in the script: the command lists must hide it as it is written there.
    hide = sorted({pw, ps_literal(pw)[1:-1], shlex.quote(pw)}, key=len, reverse=True) if pw and action == "reset_password" else None
    req.send_result(_rmm.dispatch_signed_command(req.data_dir, aid, script_or_err, shell=interp, secret_values=hide,
                                                 script_name=f"[Account] {action}: {str(body.get('username') or '').strip()}",
                                                 timeout_sec=30, actor=req.actor()))


def _route_registry(req: Any) -> None:
    import z9_registry_editor as _rp
    body = req.body()
    act = str(body.get("action") or "list").strip().lower()
    if act in ("set", "delete_value") and _step_up_or_pin_refused(
            req, body, "Confirm with your PIN or password, a passkey or single sign-on to edit Windows Registry.", "commonStepUpNeeded"):
        return
    ag = _agent_or_404(req, _aid(body))
    if not ag:
        return
    if _rmm.os_kind(ag.get("os")) != "windows":
        _refuse(req, {"error_key": "rmmOpsErrWinOnly", "error": "This works only on Windows endpoints."})
        return
    interp, script_or_err = _rp.build_registry_op_script(act, str(body.get("hive") or "HKLM"), str(body.get("subkey") or ""),
                                                         str(body.get("name") or ""), str("" if body.get("value") is None else body["value"]),
                                                         str(body.get("reg_type") or "String"))
    if not interp:
        _refuse(req, script_or_err)
        return
    req.send_result(_rmm.dispatch_signed_command(req.data_dir, _aid(body), script_or_err, shell=interp,
                                                 script_name=f"[Registry] {act} {body.get('hive', 'HKLM')}\\{body.get('subkey', '')}",
                                                 timeout_sec=30, actor=req.actor()))


def _route_isolate(req: Any) -> None:
    from z9_rmm_endpoint_checks import queue_isolation
    body = req.body()
    if _step_up_or_pin_refused(req, body, "Confirm with your PIN or password, a passkey or single sign-on to isolate/un-isolate a host.", "commonStepUpNeeded"):
        return
    ag = _agent_or_404(req, _aid(body))
    if ag:
        req.send_result(queue_isolation(req.data_dir, ag, bool(body.get("isolate", True)), str(body.get("reason") or "").strip(), actor=req.actor()))


def _route_canary_deploy(req: Any) -> None:
    import z9_security_ops as _sec
    ag = _agent_or_404(req, _aid(req.body()))
    if not ag:
        return
    os_name = str(ag.get("os") or "linux")
    interp, scr = _sec.build_canary_deploy_script(os_name)
    req.send_result(_rmm.dispatch_signed_command(req.data_dir, ag["agent_id"], scr, shell=interp, script_name="[Security] Deploy Ransomware Canary",
                                                 timeout_sec=30, actor=req.actor(), effect={"kind": "canary", "os": os_name}))


def _route_containers(req: Any) -> None:
    import z9_endpoint_containers
    body = req.body()
    aid = _aid(body)
    act = str(body.get("action") or "list").strip().lower()
    ag = _agent_or_404(req, aid)
    if not ag:
        return
    cid = str(body.get("container_id") or "").strip()
    interp, script_or_err = z9_endpoint_containers.build_container_op_script(str(ag.get("os") or ""), action=act, container_id=cid)
    if not interp:
        _refuse(req, script_or_err)
        return
    req.send_result(_rmm.dispatch_signed_command(req.data_dir, aid, script_or_err, shell=interp, script_name=f"[Containers] {act} {cid if act != 'list' else ''}".strip(),
                                                 timeout_sec=900 if act == "pull_update" else 90, actor=req.actor()))


def _route_safe_mode(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    act = str(body.get("action") or "").strip().lower()
    actor = req.actor()
    if act in ("enter", "exit"):
        if not req.step_up_available():
            req.send(403, {"ok": False, "error_key": "authSetupRequired", "error": "Set up this server first."})
            return
        stp = req.check_step_up(body)
        if not stp:
            req.send(403, {"ok": False, "step_up_required": True, "error_key": "commonStepUpNeeded", "error": "Confirm with your PIN or password, a passkey or single sign-on before rebooting into/out of Safe Mode."})
            return
        actor = req.actor(stp)
    req.send_result(_rmm.queue_agent_safe_mode(req.data_dir, _aid(body), act, delay_sec=_whole(body.get("delay_sec"), 15), actor=actor))


def _route_identify(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm.identify_rmm_host(req.data_dir, _aid(body), _whole(body.get("duration_sec"), 30), actor=req.actor()))


def _route_fim_scan(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm.run_fim_check(req.data_dir, _aid(body), body.get("paths"), actor=req.actor()))


def _route_fim_paths(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm.save_fim_paths(req.data_dir, agent_id=_aid(body), paths=body.get("paths"), actor=req.actor(),
                                        group_id=str(body.get("group_id") or "").strip()))


def _route_fim_accept(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm.accept_fim_baseline(req.data_dir, _aid(body), str(body.get("path") or "").strip(), actor=req.actor()))


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("GET", _R + "list", _route_list, "rmm"),
    ("GET", _R + "ops/processes", _route_processes, "rmm"),
    ("GET", _R + "session-log", _route_session_log, "rmm"),
    ("GET", _R + "session-log/entry", _route_session_log_entry, "rmm"),
    ("GET", _R + "ops/logs", _route_log_snapshot, "rmm"),
    ("GET", _R + "ops/admin-drift", _route_admin_drift, "rmm"),
    ("GET", _R + "ops/registry", _route_registry_snapshot, "rmm"),
    ("GET", _R + "ops/security-ops", _route_security_ops, "rmm"),
    ("POST", _R + "services/callback", _route_services_callback, "rmm"),
    ("POST", _R + "location", _route_location, "rmm"),
    ("POST", _R + "session-log/summarize", _route_session_summarize, "rmm"),
    ("POST", _R + "ops/processes", _route_collect_processes, "rmm"),
    ("POST", _R + "ops/action", _route_process_action, "rmm"),
    ("POST", _R + "ops/report-now", _route_report_now, "rmm"),
    ("POST", _R + "ops/inventory", _route_inventory, "rmm"),
    ("POST", _R + "apps/auto-update", _route_app_auto_update, "patching"),
    ("POST", _R + "apps/uninstall", _route_app_uninstall, "rmm"),
    ("POST", _R + "ops/escrow-key", _route_escrow_key, "rmm"),
    ("POST", _R + "ops/wol", _route_wol, "rmm"),
    ("POST", _R + "force-update", _route_force_update, "rmm"),
    ("POST", _R + "ops/services", _route_service_op, "rmm"),
    ("POST", _R + "services/watchlist", _route_service_watchlist, "rmm"),
    ("POST", _R + "ops/logs", _route_log_tail, "rmm"),
    ("POST", _R + "ops/logs/explain", _route_log_explain, "rmm"),
    ("POST", _R + "ops/account-action", _route_account_action, "rmm"),
    ("POST", _R + "ops/registry", _route_registry, "rmm"),
    ("POST", _R + "ops/isolate", _route_isolate, "rmm"),
    ("POST", _R + "ops/canary-deploy", _route_canary_deploy, "rmm"),
    ("POST", _R + "ops/containers", _route_containers, "rmm"),
    ("POST", _R + "ops/safe-mode", _route_safe_mode, "rmm"),
    ("POST", _R + "ops/identify", _route_identify, "rmm"),
    ("POST", _R + "ops/fim-scan", _route_fim_scan, "rmm"),
    ("POST", _R + "ops/fim-paths", _route_fim_paths, "rmm"),
    ("POST", _R + "ops/fim-accept", _route_fim_accept, "rmm"),
]
