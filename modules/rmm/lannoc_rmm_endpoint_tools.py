"""Shared by the endpoint tools (probe mode, remote files, config editor, app catalog, USB guard, FileVault).

The role check of their routes, and the helpers they use to read endpoints, queue a signed command and write the audit log.
"""
from __future__ import annotations

import json
import sys as _sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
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
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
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


def _validate_remote_path(raw_path: str) -> str:
    p = str(raw_path or "").strip()
    if not p or "\x00" in p or "\n" in p or "\r" in p:
        raise ValueError("Invalid remote path")
    if len(p) > 512:
        raise ValueError("Path too long")
    return p


def allowed(req: Any, permission: str, agent_ids: Any = ()) -> bool:
    """Answers 403 and returns False when the caller's RMM role lacks the permission, or may not touch one of these endpoints."""
    from lannoc_rmm_agent import check_rmm_permission, rmm_permission_error, rmm_scope_refusal
    ok, why_not = check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, rmm_permission_error(why_not))
        return False
    why = rmm_scope_refusal(req.data_dir, req.group(), [a for a in agent_ids if isinstance(a, str) and a.strip()])
    if why:
        req.send(403, {"ok": False, "error": why})
        return False
    return True
