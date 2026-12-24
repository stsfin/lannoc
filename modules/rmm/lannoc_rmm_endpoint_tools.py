"""Shared by the endpoint tools (probe mode, remote files, config editor, app catalog, USB guard, FileVault).

The role check of their routes, and the helpers they use to read endpoints, queue a signed command and write the audit log.
"""
from __future__ import annotations

import sys as _sys
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, now_iso as _now_iso, read_json as _read_json, write_json as _write_json  # noqa: F401

_LOCK = threading.Lock()


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    from lannoc_rmm_agent import _append_audit
    try:
        _append_audit(data_dir, {"action": action, "agent_id": agent_id, "actor": actor, "detail": detail})
    except OSError:
        pass


def _agents_lock() -> Any:
    """The lock of rmm_agents.json. Hold it from _load_agents to _save_agents: every check-in writes that file too."""
    from lannoc_rmm_agent import _STATE_LOCK
    return _STATE_LOCK


def _load_agents(data_dir: Path) -> dict[str, Any]:
    from lannoc_rmm_agent import _load_state
    with _agents_lock():
        return _load_state(data_dir)


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    from lannoc_rmm_agent import _save_state
    _save_state(data_dir, store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin",
                     timeout_sec: int = 300, effect: dict[str, Any] | None = None) -> dict[str, Any]:
    """effect: what changes on the server once the endpoint has done it (lannoc_rmm_command_effects.py)."""
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=timeout_sec,
            actor=actor,
            inject_sdk=False,
            effect=effect,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"


def last_check_in(agent: dict[str, Any]) -> dict[str, Any]:
    """What an endpoint said at its last check-in: online now, waiting updates, disk encryption and antivirus (None: not known)."""
    from lannoc_rmm_agent import ONLINE_GRACE_SEC
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    return {
        "online": not agent.get("revoked") and time.time() - float(agent.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC,
        "pending_updates": int(tel.get("pending_updates") or 0),
        "bitlocker_active": tel.get("bitlocker_active"),
        "av_active": tel.get("antivirus_active"),
    }


def _validate_remote_path(raw_path: str) -> str:
    p = str(raw_path or "").strip()
    if not p or len(p) > 512 or any(ord(c) < 32 for c in p):
        raise KeyedError("epErrPath", "Enter a path of at most 512 characters.")
    return p


def endpoint(data_dir: Path, agent_id: str) -> dict[str, Any]:
    """The endpoint, or a KeyedError when it is unknown or was removed."""
    ag = (_load_agents(data_dir).get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict) or ag.get("revoked"):
        raise KeyedError("v84ErrAgentNotFound", "Unknown or revoked agent")
    return ag


def quoted(text: Any, os_k: str) -> str:
    """The text as a string of the shell that runs on this system."""
    from lannoc_rmm_agent import _sh_quote
    from lannoc_rmm_fleet import ps_literal
    return ps_literal(text) if os_k == "windows" else _sh_quote(str(text))


def allowed(req: Any, permission: str, agent_ids: Any = ()) -> bool:
    """Answers 403 and returns False when the caller's RMM role lacks the permission, or may not touch one of these endpoints."""
    from lannoc_rmm_agent import check_rmm_permission, rmm_permission_error, rmm_scope_refusal
    ok, why_not = check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, rmm_permission_error(why_not))
        return False
    why = rmm_scope_refusal(req.data_dir, req.group(), [a for a in agent_ids if isinstance(a, str) and a.strip()])
    if why:
        req.send(403, {"ok": False, "error_key": "epErrScope", "error": why})
        return False
    return True


def visible(req: Any, rows: list[dict[str, Any]], key: str = "agent_id") -> list[dict[str, Any]]:
    """The rows about endpoints that the caller's role may see: a role can be limited to some customers."""
    ids = scoped_agent_ids(req)
    return rows if ids is None else [r for r in rows if isinstance(r, dict) and str(r.get(key) or "") in ids]


def scoped_agent_ids(req: Any) -> set[str] | None:
    """The endpoints of the customers the caller's role is limited to, or None when it sees every customer."""
    from lannoc_rmm_agent import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    if scope is None:
        return None
    return {aid for aid, a in (_load_agents(req.data_dir).get("agents") or {}).items() if str(a.get("customer_id") or "") in scope}


def confirmed_actor(req: Any, body: dict[str, Any]) -> str:
    """Who is acting, once the step-up for this request is there; "" after answering 403. What reaches into an endpoint
    needs a fresh confirmation, as scripts, the terminal and the file manager do."""
    ok, step_up = req.require_step_up(body, "Confirm with the Admin PIN, a passkey or single sign-on, and try again.", "v87StepUpNeeded")
    return req.actor(step_up) if ok else ""
