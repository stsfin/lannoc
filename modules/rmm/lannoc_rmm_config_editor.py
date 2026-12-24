"""Remote config editor: read and write a registry value, a sysctl key or a file under /etc, with snapshots to roll back."""
from __future__ import annotations

import base64
import difflib
import re
import secrets
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_rmm_agent import check_rmm_permission
from lannoc_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _audit, _now_iso, _queue_agent_cmd, _read_json,
    _validate_remote_path, _write_json, allowed, confirmed_actor, endpoint, quoted, scoped_agent_ids,
)

# A file goes back inside a signed command, as base64: a larger one could be read here but not written.
MAX_FILE_BYTES = 17000
_HIVES = {"HKLM": "HKEY_LOCAL_MACHINE", "HKCU": "HKEY_CURRENT_USER", "HKCR": "HKEY_CLASSES_ROOT", "HKU": "HKEY_USERS"}


def _snapshots_path(data_dir: Path) -> Path:
    return data_dir / "rmm_config_snapshots.json"


def list_config_snapshots(data_dir: Path, agent_id: str = "", agent_ids: set[str] | None = None) -> dict[str, Any]:
    """The newest 100 changes, of one endpoint or of the given ones (None: of all)."""
    rows = _read_json(_snapshots_path(data_dir), [])
    rows = [r for r in rows if isinstance(r, dict) and (not agent_id or r.get("agent_id") == agent_id)
            and (agent_ids is None or r.get("agent_id") in agent_ids)] if isinstance(rows, list) else []
    return {"ok": True, "snapshots": list(reversed(rows[-100:]))}


def _check_target(data_dir: Path, agent_id: str, target_kind: str, key_or_path: str) -> tuple[str, str, str]:
    """(kind, key or path, shell), or a KeyedError when the endpoint cannot have it."""
    tk, kp = str(target_kind or "").strip().lower(), _validate_remote_path(key_or_path)
    os_k = _agent_os_kind(endpoint(data_dir, agent_id))
    if tk not in ("registry", "sysctl", "etc_file"):
        raise KeyedError("epErrKindOs", "Choose what to edit: the registry, a sysctl key or a file under /etc.")
    if (tk == "registry") != (os_k == "windows"):
        raise KeyedError("epErrKindOs", "This endpoint has no such setting: the registry is on Windows, sysctl and /etc are on Linux and macOS.")
    if tk == "registry":
        if not re.match(r"^(HKLM|HKCU|HKCR|HKU):\\", kp, re.I):
            raise KeyedError("epErrRegPath", "A registry path starts with HKLM:\\, HKCU:\\, HKCR:\\ or HKU:\\.")
        hive, rest = kp.split(":", 1)
        return tk, f"Registry::{_HIVES[hive.upper()]}{rest}", "powershell"  # HKCR: and HKU: are no drives in PowerShell
    if tk == "sysctl" and not re.fullmatch(r"[a-zA-Z0-9._/-]+", kp):
        raise KeyedError("epErrSysctlKey", "This is not a sysctl key.")
    if tk == "etc_file" and (not kp.startswith(("/etc/", "/Library/Preferences/")) or ".." in kp.split("/")):
        raise KeyedError("epErrEtcPath", "The file must be under /etc/ or /Library/Preferences/.")
    return tk, kp, "bash"


def _registry_start(path: str, name: str) -> str:
    return f"$ErrorActionPreference='Stop'; $p={quoted(path, 'windows')}; $n={quoted(name, 'windows')}; $g=if ($n -eq '(default)') {{''}} else {{$n}}; "


def queue_config_read(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    vn, shown = str(value_name or "").strip(), str(key_or_path or "").strip()
    tk, kp, shell = _check_target(data_dir, agent_id, target_kind, key_or_path)
    q = quoted(kp, "linux")
    if tk == "registry" and vn:
        # Not expanded: %SystemRoot% written back as C:\Windows would be another value.
        script = (_registry_start(kp, vn) + "$k=Get-Item -LiteralPath $p; if ($k.GetValueNames() -notcontains $g) { throw 'There is no value with this name.' }; "
                  "$k.GetValue($g, $null, 'DoNotExpandEnvironmentNames')")
    elif tk == "registry":
        script = f"Get-ItemProperty -LiteralPath {quoted(kp, 'windows')} | Select-Object -Property * -ExcludeProperty PS* | Format-List | Out-String -Width 400"
    elif tk == "sysctl":
        script = f"sysctl -n {q}"
    else:
        script = (f"f={q}; sz=$(wc -c < \"$f\") || exit 1; if [ \"$sz\" -gt {MAX_FILE_BYTES} ]; then echo 'The file is larger than "
                  f"{MAX_FILE_BYTES // 1000} KB. Use the file manager on the page of the endpoint.' >&2; exit 1; fi; "
                  "if ! tr -d '\\000' < \"$f\" | cmp -s - \"$f\"; then echo 'This is not a text file.' >&2; exit 1; fi; cat \"$f\"")
    title = {"registry": "Reg Read", "sysctl": "Sysctl Read", "etc_file": "Config Read"}[tk]
    res = _queue_agent_cmd(data_dir, agent_id, f"{title}: {shown}", shell, script, actor=actor)
    _audit(data_dir, "rmm_config_read", actor=actor, agent_id=agent_id, detail=f"{tk}:{shown} {vn}".strip())
    return {**res, "target_kind": tk, "key_or_path": shown}


def queue_config_write(
    data_dir: Path,
    agent_id: str,
    target_kind: str,
    key_or_path: str,
    value_name: str,
    new_value: str,
    old_value: str = "",
    actor: str = "admin",
    undoes: str = "",
) -> dict[str, Any]:
    """undoes: the change this one takes back."""
    vn, shown = str(value_name or "").strip(), str(key_or_path or "").strip()
    nv, ov = ("" if v is None else str(v) for v in (new_value, old_value))
    tk, kp, shell = _check_target(data_dir, agent_id, target_kind, key_or_path)
    q = quoted(kp, "linux")
    if tk != "registry" and not nv:
        raise KeyedError("epErrNoNewValue", "Enter the new value: an empty one would empty the file.")
    if tk == "registry":
        if not vn:
            raise KeyedError("epErrValueName", "Enter the name of the registry value.")
        # The value keeps its type. Set-ItemProperty turns a list of lines into one line, and cannot write bytes from a text.
        script = (_registry_start(kp, vn) + f"$v={quoted(nv, 'windows')}; if (-not (Test-Path -LiteralPath $p)) {{ New-Item -Path $p -Force | Out-Null }}; "
                  "$k=Get-Item -LiteralPath $p; $t=if ($k.GetValueNames() -contains $g) { [string]$k.GetValueKind($g) } else { 'String' }; "
                  "if ($t -eq 'Binary') { throw 'This is a binary value: it cannot be changed here.' }; "
                  "if ($t -eq 'MultiString') { $v=[string[]]($v -split \"`r?`n\") }; Set-ItemProperty -LiteralPath $p -Name $n -Value $v")
    elif tk == "sysctl":
        script = f"sysctl -w {quoted(f'{kp}={nv}', 'linux')}"
    else:
        b64 = base64.b64encode(nv.encode("utf-8")).decode("ascii")
        # Unpacked first: a full disk or a missing base64 must not leave an empty file.
        script = (f"f={q}; t=$(mktemp) && printf '%s' '{b64}' | base64 -d > \"$t\" && [ -s \"$t\" ] || {{ rm -f \"$t\"; exit 1; }}; "
                  "cp -p \"$f\" \"$f.lannoc.bak\" 2>/dev/null; cat \"$t\" > \"$f\"; r=$?; rm -f \"$t\"; exit $r")

    snap = {
        "id": "cfg_" + secrets.token_hex(5),
        "agent_id": agent_id,
        "target_kind": tk,
        "key_or_path": shown,
        "value_name": vn,
        "old_value": ov,
        "new_value": nv,
        "diff": "\n".join(list(difflib.unified_diff(ov.splitlines(), nv.splitlines(), fromfile="before", tofile="after", lineterm=""))[:80]),
        "actor": actor,
        "created_at": _now_iso(),
        "state": "queued",
        "rolled_back": False,
    }
    _change_snapshots(data_dir, lambda rows: rows.append(snap))  # before the command: its result may come at once
    res = _queue_agent_cmd(data_dir, agent_id, f"Config Write ({tk}): {shown}", shell, script, actor=actor,
                           effect={"kind": "config", "snapshot": snap["id"], "undoes": undoes})
    if not res.get("ok"):  # nothing was sent, so there is no change to record
        _change_snapshots(data_dir, lambda rows: rows.remove(next(r for r in rows if r.get("id") == snap["id"])))
        return res
    _audit(data_dir, "rmm_config_write", actor=actor, agent_id=agent_id, detail=f"{snap['id']} {tk}:{shown} {vn}")
    return {**res, "snapshot": snap}


def _change_snapshots(data_dir: Path, change: Any) -> None:
    with _LOCK:
        rows = _read_json(_snapshots_path(data_dir), [])
        rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
        change(rows)
        _write_json(_snapshots_path(data_dir), rows[-250:])


def config_change_ended(data_dir: Path, snapshot_id: str, undoes: str, ok: bool) -> None:
    """The endpoint has made the change, or could not."""
    def mark(rows: list[dict[str, Any]]) -> None:
        for r in rows:
            if r.get("id") == snapshot_id:
                r["state"] = "applied" if ok else "failed"
            elif ok and undoes and r.get("id") == undoes:
                r["rolled_back"], r["rolled_back_at"] = True, _now_iso()
    _change_snapshots(data_dir, mark)


def find_config_snapshot(data_dir: Path, snapshot_id: str) -> dict[str, Any] | None:
    rows = _read_json(_snapshots_path(data_dir), [])
    return next((r for r in rows if isinstance(r, dict) and r.get("id") == snapshot_id), None) if isinstance(rows, list) else None


def rollback_config_snapshot(data_dir: Path, snapshot_id: str, actor: str = "admin") -> dict[str, Any]:
    sid = str(snapshot_id or "").strip()
    target = find_config_snapshot(data_dir, sid)
    if not target:
        raise KeyedError("epErrGone", "This change is no longer in the list.")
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
        undoes=sid,
    )
    if not res.get("ok"):
        return res
    _audit(data_dir, "rmm_config_rollback", actor=actor, agent_id=str(target["agent_id"]), detail=f"rollback {sid}")
    return {**res, "rolled_back_snapshot_id": sid}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_snapshots(req: Any) -> None:
    aid = req.query("agent_id").strip()
    if allowed(req, "rmm_view", [aid]):
        res = list_config_snapshots(req.data_dir, agent_id=aid, agent_ids=scoped_agent_ids(req))
        rows = res["snapshots"]
        if not check_rmm_permission(req.data_dir, req.group(), "rmm_scripting")[0]:
            # What stands in the files and keys is only for those who may read them on the endpoint.
            rows = [{k: v for k, v in r.items() if k not in ("old_value", "new_value", "diff")} for r in rows]
        req.send(200, {**res, "snapshots": rows})


def _target(body: dict[str, Any]) -> tuple[str, str, str, str]:
    return tuple(str(body.get(k) or "") for k in ("agent_id", "target_kind", "key_or_path", "value_name"))  # type: ignore[return-value]


def _route_read(req: Any) -> None:
    body = req.body()
    aid, kind, key, name = _target(body)
    if allowed(req, "rmm_scripting", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_config_read(req.data_dir, aid, kind, key, name, actor=who))


def _route_write(req: Any) -> None:
    body = req.body()
    aid, kind, key, name = _target(body)
    if allowed(req, "rmm_agent_admin", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(queue_config_write(req.data_dir, aid, kind, key, name, body.get("new_value"), body.get("old_value"), actor=who))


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
