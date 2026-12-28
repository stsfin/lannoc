"""The library of scripts: the built-in ones, the saved ones, and scripts that run by themselves on an alert."""
from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import dispatch_signed_command, MAX_SCRIPT_CHARS
from z9_rmm_script_sdk import build_script_preamble
from z9_rmm_scripts import BUILTIN_RMM_SCRIPTS
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _private_copy, _save_state, _STATE_LOCK


def list_script_library(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        custom = st.get("custom_scripts") or []
        return {"ok": True, "scripts": BUILTIN_RMM_SCRIPTS + _private_copy(custom)}


def _script_too_long(script: str, shell: str) -> dict[str, Any] | None:
    """The refusal when a saved script would not fit a command together with the scripting helpers. Cutting it off
    would run half of it."""
    room = MAX_SCRIPT_CHARS - len(build_script_preamble("powershell" if shell == "powershell" else "bash"))
    if len(script) <= room:
        return None
    return {"ok": False, "error_key": "scriptLibErrTooLong", "error_params": {"max": room}, "error": f"Script is too long: the limit is {room} characters."}


def save_custom_script(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    script = str(body.get("script") or "").strip()
    if not name:
        return {"ok": False, "error_key": "commonErrName", "error": "Enter a name."}
    if not script:
        return {"ok": False, "error_key": "commonErrScriptReq", "error": "Script content is required"}
    too_long = _script_too_long(script, str(body.get("shell") or "bash").strip().lower())
    if too_long:
        return too_long
    with _STATE_LOCK:
        st = _load_state(data_dir)
        custom = st.setdefault("custom_scripts", [])
        sid = str(body.get("id") or ("custom_" + secrets.token_hex(6))).strip()
        rec = {
            "id": sid,
            "name": name,
            "os": str(body.get("os") or "linux").strip().lower(),
            "shell": str(body.get("shell") or "bash").strip().lower(),
            "category": str(body.get("category") or "custom").strip().lower()[:32],
            "description": str(body.get("description") or "").strip()[:240],
            "script": script,
            "builtin": False,
        }
        custom[:] = [c for c in custom if c.get("id") != sid]
        custom.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "custom_script_saved", "script_id": sid, "name": name, "actor": actor})
        return {"ok": True, "script": rec}


def delete_custom_script(data_dir: Path, script_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("custom_scripts", []))
        st["custom_scripts"] = [c for c in st.get("custom_scripts", []) if c.get("id") != script_id]
        gone = len(st["custom_scripts"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "custom_script_deleted", "script_id": script_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def _maybe_auto_remediate(data_dir: Path, agent_id: str, cmd: dict[str, Any], exit_code: int) -> dict[str, Any] | None:
    """When a monitored script exits non-zero or prints Z9_STATUS:DRIFT/FAIL, dispatch its paired remediation script."""
    rem_id = str(cmd.get("remediation_script_id") or "").strip()
    if not rem_id or cmd.get("is_remediation"):
        return None
    out_txt = str(cmd.get("stdout") or "")
    needs_fix = (exit_code != 0) or any(f"{p}_STATUS:{s}" in out_txt for p in ("Z9", "LANNOC") for s in ("DRIFT", "FAIL"))
    if not needs_fix:
        return None
    now_ts = time.time()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return None
        cd_map = ag.setdefault("remediation_cooldowns", {})
        if (now_ts - float(cd_map.get(rem_id) or 0)) < 900.0:
            return None
        scripts = list(BUILTIN_RMM_SCRIPTS) + list(st.get("custom_scripts") or [])
        rem_scr = next((s for s in scripts if str(s.get("id") or "") == rem_id), None)
        if not rem_scr:
            return None
        cd_map[rem_id] = now_ts
        _save_state(data_dir, st)
    disp = dispatch_signed_command(
        data_dir,
        agent_id,
        str(rem_scr.get("script") or ""),
        shell=str(rem_scr.get("shell") or "bash"),
        script_name=f"[Auto-Remediate] {rem_scr.get('name') or rem_id}",
        timeout_sec=300,
        actor="auto-remediate",
        inject_sdk=True,
    )
    if disp.get("ok") and disp.get("command", {}).get("cmd_id"):
        with _STATE_LOCK:
            st2 = _load_state(data_dir)
            c2 = (st2.get("commands") or {}).get(disp["command"]["cmd_id"])
            if c2:
                c2["is_remediation"] = True
                c2["triggered_by_cmd_id"] = str(cmd.get("cmd_id") or "")
                _save_state(data_dir, st2)
        _append_audit(data_dir, {
            "action": "rmm_auto_remediation_triggered",
            "agent_id": agent_id,
            "source_cmd_id": str(cmd.get("cmd_id") or ""),
            "remediation_script_id": rem_id,
        })
    return disp
