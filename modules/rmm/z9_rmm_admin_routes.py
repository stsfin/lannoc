"""Z9 Control Center: RMM settings and fleet admin API routes (/api/v56/rmm-agent/*).

Scripts, asset groups, customers, onboarding rules, schedules, user groups, log alert rules, maintenance windows, the
agent update policy, per-endpoint settings and updates, command history, rolling runs, topology links, mass enrollment
tokens, the audit log and database stats. The functions behind them live in z9_rmm_*.py and are taken from z9_rmm_agent.py;
when that file is split (last, on its own, with a security review: docs/MODULE-SPLIT-PLAN.md), these routes move into
the pieces they belong to.

Sign-in, endpoint scope (agent_id / agent_ids in the request) and the RMM role checks of RMM_PERMISSION_POST_PATHS run in
serve_map before the router. The handlers that check a role themselves do it here, as they did there.
"""
from __future__ import annotations

from typing import Any

import z9_rmm_agent as _rmm
from z9_common import plain_reason, to_float
from z9_msp_fleet_data import customer_scope, fleet_customers
from z9_rmm_endpoint_tools import allowed, confirmed_actor, scoped_agent_ids, visible
from z9_rmm_roles import limit_role, user_limits
from z9_rmm_scope_gate import own_rows


def _allowed(req: Any, permission: str) -> bool:
    """Answers 403 and returns False when the caller's RMM user group lacks the permission."""
    ok, err = _rmm.check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, _rmm.rmm_permission_error(err))
    return ok


def _id(req: Any, key: str = "id") -> str:
    return str(req.body().get(key) or "")


def _list(fn: Any) -> Any:
    """Needs rmm_view: someone who is signed in but has no RMM role sees none of it."""
    def route(req: Any) -> None:
        if _allowed(req, "rmm_view"):
            req.send(200, fn(req.data_dir))
    return route


def _own_list(fn: Any, key: str, kind: str = "customer") -> Any:
    """Like _list, without the rows of customers the role is not for. Needs rmm_view: these can hold scripts."""
    def route(req: Any) -> None:
        if _allowed(req, "rmm_view"):
            res = fn(req.data_dir)
            req.send(200, {**res, key: own_rows(req, res.get(key) or [], kind)})
    return route


def _save(name: str) -> Any:
    """POST {...} -> _rmm.<name>(data_dir, body, actor); 200 when ok, else 400."""
    return lambda req: req.send_result(getattr(_rmm, name)(req.data_dir, req.body(), actor=req.actor()))


def _delete(name: str) -> Any:
    """POST {"id"} -> _rmm.<name>(data_dir, id, actor); 200 when ok, else 400."""
    return lambda req: req.send_result(getattr(_rmm, name)(req.data_dir, _id(req), actor=req.actor()))


def _delete_always_ok(name: str) -> Any:
    """POST {"id"} -> _rmm.<name>(data_dir, id, actor); always 200 (the answer says whether something was deleted)."""
    return lambda req: req.send(200, getattr(_rmm, name)(req.data_dir, _id(req), actor=req.actor()))


# --- read -------------------------------------------------------------------------------------------------------

def _route_audit(req: Any) -> None:
    """A role limited to some customers sees what happened on their endpoints, not the changes to roles and settings."""
    if not _allowed(req, "rmm_view"):
        return
    limited = customer_scope(req) is not None
    events = _rmm.read_rmm_audit(req.data_dir, limit=500 if limited else 80)
    req.send(200, {"ok": True, "events": visible(req, events)[:80]})


def _route_customers(req: Any) -> None:
    req.send(200, {"ok": True, "customers": fleet_customers(req.data_dir, customer_scope(req))})


def _route_compliance_csv(req: Any) -> None:
    req.send_bytes(200, "text/csv; charset=utf-8", _rmm.export_fleet_compliance_csv(req.data_dir, scoped_agent_ids(req)).encode("utf-8"))


def _route_topology_links(req: Any) -> None:
    res = _rmm.get_rmm_topology_links(req.data_dir, req.topology().get("nodes") or [])
    ids = scoped_agent_ids(req)
    if ids is not None:
        res["linked"] = {n: s for n, s in res["linked"].items() if s["agent_id"] in ids}
        res["suggestions"] = [s for s in res["suggestions"] if s["agent_id"] in ids]
    req.send(200, res)


def _route_warranty_digest(req: Any) -> None:
    days = int(req.query("days", "90") or 90)
    req.send(200, _rmm.get_warranty_expiry_digest(req.data_dir, within_days=max(1, min(365, days)), only_agents=scoped_agent_ids(req)))


def _route_db_stats(req: Any) -> None:
    if not _allowed(req, "rmm_view"):
        return
    import z9_rmm_db as _rmm_db
    req.send(200, _rmm_db.get_db_stats(req.data_dir))


def _route_signing_key(req: Any) -> None:
    from z9_ed25519 import get_ed25519_public_info
    req.send(200, get_ed25519_public_info(req.data_dir))


def _route_command_history(req: Any) -> None:
    """What was run on an endpoint, with its output: only for a role that may see that endpoint."""
    agent_id = req.query("agent_id").strip()
    if not allowed(req, "rmm_view", [agent_id]):
        return
    if req.query("cmd_id"):
        req.send(200, _rmm.agent_command(req.data_dir, agent_id, req.query("cmd_id").strip()))
        return
    req.send(200, _rmm.list_agent_command_history(
        req.data_dir,
        agent_id,
        page=int(to_float(req.query("page", "1")) or 1),
        per_page=int(to_float(req.query("per_page", "10")) or 10),
    ))


def _route_virtual_display_block(req: Any) -> None:
    # PowerShell that installs the Virtual Display Driver (Fix Headless Display in the RD window).
    from z9_virtual_display import virtual_display_install_block
    req.send(200, {"ok": True, "script": virtual_display_install_block()})


def _route_fleet_containers(req: Any) -> None:
    import z9_endpoint_containers as _flt
    ags = {a.get("agent_id"): a for a in (_rmm.list_rmm_agents(req.data_dir).get("agents") or []) if a.get("agent_id")}
    res = _flt.get_fleet_containers(req.data_dir, ags)
    rows = visible(req, res["containers"])
    req.send(200, {**res, "containers": rows, "total": len(rows), "running": sum(1 for r in rows if r.get("state") == "running"),
                   "restart_loops": sum(1 for r in rows if r.get("restart_loop"))})


# --- endpoint settings and updates --------------------------------------------------------------------------------

def _route_enroll_tokens_list(req: Any) -> None:
    res = _rmm.list_mass_enrollment_tokens(req.data_dir)
    req.send(200, {**res, "tokens": own_rows(req, res["tokens"])})


def _route_enroll_tokens_revoke(req: Any) -> None:
    res = _rmm.revoke_mass_enrollment_token(req.data_dir, str(req.body(allow_empty=True).get("token_id") or ""), actor=req.actor())
    req.send_result(res, 404)


def _route_capabilities(req: Any) -> None:
    body = req.body()
    remote_exec = bool(body.get("remote_exec", False))
    actor = confirmed_actor(req, body) if remote_exec else req.actor()
    if remote_exec and not actor:
        return
    req.send_result(_rmm.set_agent_capabilities(req.data_dir, str(body.get("agent_id") or ""), remote_exec, actor=actor))


def _route_disk_config(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.set_agent_disk_config(
        req.data_dir,
        str(body.get("agent_id") or ""),
        win_drives=body.get("win_drives") if "win_drives" in body else None,
        extra_mounts=body.get("extra_mounts") if "extra_mounts" in body else None,
        exclude_mounts=body.get("exclude_mounts") if "exclude_mounts" in body else None,
        actor=req.actor(),
    ))


def _route_backup_state(req: Any) -> None:
    body = req.body()
    raw_en = body.get("backup_enabled") if "backup_enabled" in body else None
    if isinstance(raw_en, str):
        low = raw_en.strip().lower()
        raw_en = True if low in ("true", "1", "yes", "on") else (False if low in ("false", "0", "no", "off") else None)
    req.send_result(_rmm.set_agent_backup_state(
        req.data_dir,
        str(body.get("agent_id") or ""),
        backup_enabled=raw_en,
        backup_provider=body.get("backup_provider") if "backup_provider" in body else None,
        actor=req.actor(),
    ))


def _route_notes(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.set_agent_notes(req.data_dir, str(body.get("agent_id") or ""), body.get("notes"), actor=req.actor()))


def _route_revoke(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.revoke_rmm_agent(
        req.data_dir,
        str(body.get("agent_id") or ""),
        delete=bool(body.get("delete", False)),
        uninstall=bool(body.get("uninstall", False)),
        force_delete=bool(body.get("force_delete", False)),
        actor=req.actor(),
    ))


def _route_alerts_clear(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.clear_agent_alert(req.data_dir, str(body.get("agent_id") or ""), str(body.get("alert_id") or ""), actor=req.actor()))


def _route_updates_block(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.set_agent_blocked_update(
        req.data_dir, str(body.get("agent_id") or ""), str(body.get("update_id") or ""), blocked=bool(body.get("blocked", True)), actor=req.actor()))


def _route_updates_scan(req: Any) -> None:
    req.send_result(_rmm.scan_agent_updates(req.data_dir, _id(req, "agent_id"), actor=req.actor()))


def _route_updates_install(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.install_agent_updates(
        req.data_dir,
        str(body.get("agent_id") or ""),
        update_ids=body.get("update_ids") if isinstance(body.get("update_ids"), list) else None,
        install_all_unblocked=bool(body.get("install_all_unblocked", False)),
        actor=req.actor(),
    ))


def _public_policy(res: dict[str, Any]) -> dict[str, Any]:
    return {**res, "policy": _rmm.public_update_policy(res["policy"])} if res.get("policy") else res


def _route_update_policy_save(req: Any) -> None:
    req.send_result(_public_policy(_rmm.save_update_policy(req.data_dir, req.body(), actor=req.actor())))


def _route_update_check_github(req: Any) -> None:
    body = req.body(allow_empty=True)
    repo = str(body.get("repo") or _rmm.get_update_policy(req.data_dir)["policy"].get("repo") or "stsfin/lannoc")
    try:
        req.send(200, _rmm.fetch_github_agent_release(req.data_dir, repo=repo))
    except Exception as exc:
        req.send(502, {"ok": False, "error": plain_reason(exc)})


# --- user groups, log alerts, commands, runs ----------------------------------------------------------------------

def _route_user_groups(req: Any) -> None:
    """The roles. An account with limits gets them with what its limits leave, so the page shows what it may do."""
    if _allowed(req, "rmm_view"):
        res, limits = _rmm.list_user_groups(req.data_dir), user_limits(req.group())
        req.send(200, {**res, "groups": [limit_role(g, limits) for g in res["groups"]]})


def _route_user_groups_signin_map(req: Any) -> None:
    body = req.body()
    if not _allowed(req, "settings_access"):
        return
    req.send_result(_rmm.set_group_signin_groups(req.data_dir, str(body.get("id") or ""), body.get("signin_groups"), actor=req.actor()))


def _route_log_alerts_scan(req: Any) -> None:
    body = req.body()
    if not _allowed(req, "rmm_scripting"):
        return
    req.send_result(_rmm.run_custom_log_scan_all(req.data_dir, str(body.get("rule_id") or ""), agent_id=str(body.get("agent_id") or ""), actor=req.actor()))


def _route_commands_cancel(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body(allow_empty=True)
    res = _rmm.cancel_queued_command(req.data_dir, cmd_id=str(body.get("cmd_id") or ""), agent_id=str(body.get("agent_id") or ""), actor=req.actor())
    req.send_result(res, 409)


def _route_commands_clear(req: Any) -> None:
    if not _allowed(req, "rmm_agent_admin"):
        return
    body = req.body(allow_empty=True)
    req.send(200, _rmm.clear_command_history(req.data_dir, agent_id=str(body.get("agent_id") or ""), actor=req.actor()))


def _route_topology_links_confirm(req: Any) -> None:
    links = req.body().get("links") or []
    on_map = {str(n.get("id")) for n in req.topology().get("nodes") or [] if isinstance(n, dict)}
    links = [x for x in links if isinstance(x, dict) and str(x.get("node_id") or "") in on_map] if isinstance(links, list) else []
    if not links:
        req.send(400, {"ok": False, "error_key": "commonErrGone", "error": "This no longer exists."})
        return
    req.send_result(_rmm.confirm_rmm_topology_links(req.data_dir, links, actor=req.actor()))


def _route_rolling_runs_abort(req: Any) -> None:
    if not _allowed(req, "rmm_scripting"):
        return
    body = req.body()
    req.send_result(_rmm.abort_rolling_run(req.data_dir, str(body.get("run_id") or ""), actor=req.actor(None)))


def _script_confirmed(req: Any, body: dict[str, Any], run_type: Any) -> tuple[bool, dict[str, Any] | None]:
    """A script by schedule or for new endpoints needs the same fresh confirmation as one that is run by hand: (go on, step-up token)."""
    if str(run_type or "script").strip().lower() != "script":
        return True, None
    return req.require_step_up(body, "Confirm with your PIN or password, a passkey or single sign-on first.", "commonStepUpNeeded")


def _save_confirmed(req: Any, body: dict[str, Any], row: dict[str, Any], what_runs: tuple[str, ...]) -> tuple[bool, dict[str, Any] | None]:
    """The same for saving one. row: as it is saved now, {} when it is new."""
    if row and not body.get("enabled", True) and all(body.get(k) == row.get(k) for k in what_runs):
        return True, None  # only pausing it: nothing runs because of that
    return _script_confirmed(req, body, body.get("run_type"))


def _schedule_row(req: Any, body: dict[str, Any]) -> dict[str, Any]:
    return next((s for s in _rmm.list_rmm_schedules(req.data_dir)["schedules"] if s.get("id") == str(body.get("id") or "")), {})


def _route_schedules_save(req: Any) -> None:
    body = req.body()
    go, stp = _save_confirmed(req, body, _schedule_row(req, body), ("run_type", "script", "shell", "target_type", "target_id"))
    if go:
        req.send_result(_rmm.save_rmm_schedule(req.data_dir, body, actor=req.actor(stp)))


def _route_onboarding_save(req: Any) -> None:
    body = req.body()
    row = next((r for r in _rmm.list_onboarding_rules(req.data_dir)["rules"] if r.get("id") == str(body.get("id") or "")), {})
    go, stp = _save_confirmed(req, body, row, ("run_type", "script", "shell"))
    if go:
        req.send_result(_rmm.save_onboarding_rule(req.data_dir, body, actor=req.actor(stp)))


def _route_schedules_run_now(req: Any) -> None:
    from z9_flow_engine import execute_flow
    body = req.body()
    row = _schedule_row(req, body)
    go, stp = _script_confirmed(req, body, row.get("run_type")) if row else (True, None)
    if not go:
        return

    def _run_fl(fid: str) -> dict[str, Any]:
        return execute_flow(req.settings(), req.topology(), req.data_dir, fid, dry_run=False)
    req.send_result(_rmm.run_rmm_schedule_now(req.data_dir, str(body.get("id") or ""), run_flow_fn=_run_fl, actor=req.actor(stp)))


_A = "/api/v56/rmm-agent/"
ROUTES = [
    ("GET",  _A + "scripts",               _list(lambda d: _rmm.list_script_library(d)),      "rmm"),
    ("GET",  _A + "audit",                 _route_audit,                                       "rmm"),
    ("GET",  _A + "update-policy",         _list(lambda d: _public_policy(_rmm.get_update_policy(d))),        "rmm"),
    ("GET",  _A + "groups",                _own_list(lambda d: _rmm.list_asset_groups(d), "groups", "group"), "rmm"),
    ("GET",  _A + "schedules",             _own_list(lambda d: _rmm.list_rmm_schedules(d), "schedules", "schedule"), "rmm"),
    ("GET",  _A + "customers",             _route_customers,                                   "rmm"),
    ("GET",  _A + "onboarding",            _own_list(lambda d: _rmm.list_onboarding_rules(d), "rules"), "rmm"),
    ("GET",  _A + "user-groups",           _route_user_groups,                                "rmm"),
    ("GET",  _A + "log-alerts",            _own_list(lambda d: _rmm.list_log_alert_rules(d), "rules"), "rmm"),
    ("GET",  _A + "maintenance-windows",   _own_list(lambda d: _rmm.list_maintenance_windows(d), "windows"), "rmm"),
    ("GET",  _A + "compliance.csv",        _route_compliance_csv,                              "rmm"),
    ("GET",  _A + "rolling-runs",          _own_list(lambda d: _rmm.list_rolling_runs(d), "runs", "run"), "rmm"),
    ("GET",  _A + "topology-links",        _route_topology_links,                              "rmm"),
    ("GET",  _A + "warranty-digest",       _route_warranty_digest,                             "rmm"),
    ("GET",  _A + "db-stats",              _route_db_stats,                                    "rmm"),
    ("GET",  _A + "signing-key",           _route_signing_key,                                 "rmm"),
    ("GET",  _A + "commands/history",      _route_command_history,                             "rmm"),
    ("GET",  _A + "virtual-display-block", _route_virtual_display_block,                       "remote_desktop"),
    ("GET",  _A + "fleet/containers",      _route_fleet_containers,                            "rmm"),
    ("POST", _A + "enroll-tokens/list",    _route_enroll_tokens_list,                          "rmm"),
    ("POST", _A + "enroll-tokens/revoke",  _route_enroll_tokens_revoke,                        "rmm"),
    ("POST", _A + "capabilities",          _route_capabilities,                                "rmm"),
    ("POST", _A + "disk-config",           _route_disk_config,                                 "rmm"),
    ("POST", _A + "backup-state",          _route_backup_state,                                "rmm"),
    ("POST", _A + "notes",                 _route_notes,                                       "rmm"),
    ("POST", _A + "revoke",                _route_revoke,                                      "rmm"),
    ("POST", _A + "alerts/clear",          _route_alerts_clear,                                "rmm"),
    ("POST", _A + "updates/block",         _route_updates_block,                               "patching"),
    ("POST", _A + "updates/scan",          _route_updates_scan,                                "patching"),
    ("POST", _A + "updates/install",       _route_updates_install,                             "patching"),
    ("POST", _A + "customers/save",        _save("save_customer"),       "rmm"),
    ("POST", _A + "customers/delete",      _delete("delete_customer"),   "rmm"),
    ("POST", _A + "onboarding/save",       _route_onboarding_save, "rmm"),
    ("POST", _A + "onboarding/delete",     _delete("delete_onboarding_rule"), "rmm"),
    ("POST", _A + "user-groups/signin-map", _route_user_groups_signin_map,                     "rmm"),
    ("POST", _A + "user-groups/save",      _save("save_user_group"),     "rmm"),
    ("POST", _A + "user-groups/delete",    _delete("delete_user_group"), "rmm"),
    ("POST", _A + "log-alerts/save",       _save("save_log_alert_rule"), "rmm"),
    ("POST", _A + "log-alerts/delete",     _delete("delete_log_alert_rule"), "rmm"),
    ("POST", _A + "log-alerts/scan",       _route_log_alerts_scan,                             "rmm"),
    ("POST", _A + "maintenance-windows/save",   _save("save_maintenance_window"),   "rmm"),
    ("POST", _A + "maintenance-windows/delete", _delete("delete_maintenance_window"), "rmm"),
    ("POST", _A + "scripts/save",          _save("save_custom_script"),  "rmm"),
    ("POST", _A + "scripts/delete",        _delete_always_ok("delete_custom_script"), "rmm"),
    ("POST", _A + "update-policy",         _route_update_policy_save,                          "rmm"),
    ("POST", _A + "update-check-github",   _route_update_check_github,                         "rmm"),
    ("POST", _A + "commands/cancel",       _route_commands_cancel,                             "rmm"),
    ("POST", _A + "commands/clear",        _route_commands_clear,                              "rmm"),
    ("POST", _A + "topology-links/confirm", _route_topology_links_confirm,                     "rmm"),
    ("POST", _A + "rolling-runs/abort",    _route_rolling_runs_abort,                          "rmm"),
    ("POST", _A + "groups/save",           _save("save_asset_group"),    "rmm"),
    ("POST", _A + "groups/delete",         _delete_always_ok("delete_asset_group"), "rmm"),
    ("POST", _A + "schedules/save",        _route_schedules_save,        "rmm"),
    ("POST", _A + "schedules/delete",      _delete_always_ok("delete_rmm_schedule"), "rmm"),
    ("POST", _A + "schedules/run-now",     _route_schedules_run_now,                           "rmm"),
]
