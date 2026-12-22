"""Remote config editor: read and write a registry value, a sysctl key or a file under /etc, with snapshots to roll back."""
from __future__ import annotations

import base64
import difflib
import re
import secrets
from pathlib import Path
from typing import Any

from lannoc_rmm_agent import check_rmm_permission
from lannoc_rmm_endpoint_tools import (
    _LOCK, _audit, _load_agents, _now_iso, _queue_agent_cmd, _read_json,
    _validate_remote_path, _write_json, allowed, confirmed_actor, visible,
)


def _snapshots_path(data_dir: Path) -> Path:
    return data_dir / "rmm_config_snapshots.json"


def list_config_snapshots(data_dir: Path, agent_id: str = "") -> dict[str, Any]:
    rows = _read_json(_snapshots_path(data_dir), [])
    if not isinstance(rows, list):
        rows = []
    if agent_id:
        rows = [r for r in rows if r.get("agent_id") == agent_id]
    return {"ok": True, "snapshots": list(reversed(rows[-100:]))}


def queue_config_read(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    tk = str(target_kind or "").strip().lower()
    kp = _validate_remote_path(key_or_path)
    vn = str(value_name or "").strip()
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}
    if tk == "registry":
        if not re.match(r"^(HKLM|HKCU|HKCR|HKU):\\", kp, re.I):
            return {"ok": False, "error": "Registry path must start with HKLM:\\, HKCU:\\, HKCR:\\, or HKU:\\"}
        sq = kp.replace("'", "''")
        if vn:
            sv = vn.replace("'", "''")
            script = f"(Get-ItemProperty -LiteralPath '{sq}' -Name '{sv}').'{sv}'"
        else:
            script = f"Get-ItemProperty -LiteralPath '{sq}' | ConvertTo-Json -Compress"
        res = _queue_agent_cmd(data_dir, agent_id, f"Reg Read: {kp}", "powershell", script, actor=actor)
    elif tk == "sysctl":
        if not re.match(r"^[a-zA-Z0-9._-]+$", kp):
            return {"ok": False, "error": "Invalid sysctl key"}
        res = _queue_agent_cmd(data_dir, agent_id, f"Sysctl Read: {kp}", "bash", f"sysctl '{kp}'", actor=actor)
    elif tk == "etc_file":
        if not (kp.startswith("/etc/") or kp.startswith("/Library/Preferences/")):
            return {"ok": False, "error": "Config file path must be under /etc/ or /Library/Preferences/"}
        if ".." in kp:
            return {"ok": False, "error": "Path traversal not allowed"}
        sq = kp.replace("'", "'\\''")
        res = _queue_agent_cmd(data_dir, agent_id, f"Config Read: {kp}", "bash", f"cat '{sq}'", actor=actor)
    else:
        return {"ok": False, "error": "target_kind must be registry, sysctl, or etc_file"}
    _audit(data_dir, "rmm_config_read", actor=actor, agent_id=agent_id, detail=f"{tk}:{kp} {vn}".strip())
    return {**res, "target_kind": tk, "key_or_path": kp}


def queue_config_write(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str,
    new_value: str,
    old_value: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    tk = str(target_kind or "").strip().lower()
    kp = _validate_remote_path(key_or_path)
    vn = str(value_name or "").strip()
    nv = str(new_value if new_value is not None else "")
    ov = str(old_value if old_value is not None else "")
    store = _load_agents(data_dir)
    ag = (store.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return {"ok": False, "error": f"Agent '{agent_id}' not found"}

    if tk == "registry":
        if not re.match(r"^(HKLM|HKCU|HKCR|HKU):\\", kp, re.I):
            return {"ok": False, "error": "Registry path must start with HKLM:\\, HKCU:\\, HKCR:\\, or HKU:\\"}
        if not vn:
            return {"ok": False, "error": "value_name is required for Registry writes"}
        sq = kp.replace("'", "''")
        sv = vn.replace("'", "''")
        snv = nv.replace("'", "''")
        script = f"if (-not (Test-Path -LiteralPath '{sq}')) {{ New-Item -Path '{sq}' -Force | Out-Null }}; Set-ItemProperty -LiteralPath '{sq}' -Name '{sv}' -Value '{snv}'"
        shell = "powershell"
    elif tk == "sysctl":
        if not re.match(r"^[a-zA-Z0-9._-]+$", kp):
            return {"ok": False, "error": "Invalid sysctl key"}
        snv = nv.replace("'", "'\\''")
        script = f"sysctl -w '{kp}={snv}'"
        shell = "bash"
    elif tk == "etc_file":
        if not (kp.startswith("/etc/") or kp.startswith("/Library/Preferences/")) or ".." in kp:
            return {"ok": False, "error": "Config file path must be under /etc/ or /Library/Preferences/ without .."}
        b64 = base64.b64encode(nv.encode("utf-8")).decode("ascii")
        sq = kp.replace("'", "'\\''")
        script = f"cp -p '{sq}' '{sq}.lannoc.bak' 2>/dev/null || true; printf '%s' '{b64}' | base64 -d > '{sq}'"
        shell = "bash"
    else:
        return {"ok": False, "error": "target_kind must be registry, sysctl, or etc_file"}

    res = _queue_agent_cmd(data_dir, agent_id, f"Config Write ({tk}): {kp}", shell, script, actor=actor)
    if not res.get("ok"):
        return res  # nothing was sent, so there is no change to record

    diff_lines = list(difflib.unified_diff(ov.splitlines(), nv.splitlines(), fromfile="before", tofile="after", lineterm=""))
    snap = {
        "id": "cfg_" + secrets.token_hex(5),
        "agent_id": agent_id,
        "target_kind": tk,
        "key_or_path": kp,
        "value_name": vn,
        "old_value": ov,
        "new_value": nv,
        "diff": "\n".join(diff_lines[:80]),
        "actor": actor,
        "created_at": _now_iso(),
        "rolled_back": False,
    }
    with _LOCK:
        rows = _read_json(_snapshots_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(snap)
        _write_json(_snapshots_path(data_dir), rows[-250:])

    _audit(data_dir, "rmm_config_write", actor=actor, agent_id=agent_id, detail=f"{snap['id']} {tk}:{kp} {vn}")
    return {**res, "snapshot": snap}


def find_config_snapshot(data_dir: Path, snapshot_id: str) -> dict[str, Any] | None:
    rows = _read_json(_snapshots_path(data_dir), [])
    return next((r for r in rows if isinstance(r, dict) and r.get("id") == snapshot_id), None) if isinstance(rows, list) else None


def rollback_config_snapshot(data_dir: Path, snapshot_id: str, actor: str = "admin") -> dict[str, Any]:
    sid = str(snapshot_id or "").strip()
    target = find_config_snapshot(data_dir, sid)
    if not target:
        return {"ok": False, "error": f"Snapshot '{sid}' not found"}
    if not str(target.get("old_value") or ""):
        # The window sends what was typed as the previous value. Empty means unknown: writing it would empty the file.
        return {"ok": False, "error_key": "epErrNoOldValue",
                "error": "The value before this change was not entered, so it cannot be rolled back. Write the right value instead."}
    res = queue_config_write(
        data_dir,
        agent_id=str(target["agent_id"]),
        target_kind=str(target["target_kind"]),
        key_or_path=str(target["key_or_path"]),
        value_name=str(target.get("value_name") or ""),
        new_value=str(target.get("old_value") or ""),
        old_value=str(target.get("new_value") or ""),
        actor=actor,
    )
    if not res.get("ok"):
        return res
    with _LOCK:
        rows = _read_json(_snapshots_path(data_dir), [])
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and r.get("id") == sid:
                r["rolled_back"], r["rolled_back_at"] = True, _now_iso()
        _write_json(_snapshots_path(data_dir), rows)
    _audit(data_dir, "rmm_config_rollback", actor=actor, agent_id=str(target["agent_id"]), detail=f"rollback {sid}")
    return {**res, "rolled_back_snapshot_id": sid}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_snapshots(req: Any) -> None:
    aid = req.query("agent_id").strip()
    if allowed(req, "rmm_view", [aid]):
        res = list_config_snapshots(req.data_dir, agent_id=aid)
        rows = visible(req, res["snapshots"])
        if not check_rmm_permission(req.data_dir, req.group(), "rmm_remote_exec")[0]:
            # What stands in the files and keys is only for those who may read them on the endpoint.
            rows = [{k: v for k, v in r.items() if k not in ("old_value", "new_value", "diff")} for r in rows]
        req.send(200, {**res, "snapshots": rows})


def _target(body: dict[str, Any]) -> tuple[str, str, str, str]:
    return tuple(str(body.get(k) or "") for k in ("agent_id", "target_kind", "key_or_path", "value_name"))  # type: ignore[return-value]


def _route_read(req: Any) -> None:
    body = req.body()
    aid, kind, key, name = _target(body)
    if allowed(req, "rmm_remote_exec", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_config_read(req.data_dir, aid, kind, key, name, actor=who))


def _route_write(req: Any) -> None:
    body = req.body()
    aid, kind, key, name = _target(body)
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_config_write(req.data_dir, aid, kind, key, name, str(body.get("new_value") or ""), str(body.get("old_value") or ""), actor=who))


def _route_rollback(req: Any) -> None:
    body = req.body()
    sid = str(body.get("snapshot_id") or "").strip()
    snap = find_config_snapshot(req.data_dir, sid) or {}
    if allowed(req, "rmm_agent_admin", [snap.get("agent_id")]) and (who := confirmed_actor(req, body)):
        req.send_result(rollback_config_snapshot(req.data_dir, sid, actor=who))


ROUTES = [
    ("GET", "/api/v59/config-snapshots", _route_snapshots, "rmm"),
    ("POST", "/api/v59/config/read",      _route_read, "rmm"),
    ("POST", "/api/v59/config/write",     _route_write, "rmm"),
    ("POST", "/api/v59/config/rollback",  _route_rollback, "rmm"),
]
