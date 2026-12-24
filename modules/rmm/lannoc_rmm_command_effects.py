"""Z9 Control Center: what a finished command changes on the server.

Isolating a host, deploying the canary or starting Safe Mode is a signed command that the endpoint runs at its next
check-in, or never. The command carries an "effect", and only its result changes what the console shows: a queued,
cancelled or failed command leaves the state as it was.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def command_ended(data_dir: Path, cmd: dict[str, Any], ok: bool, detail: str = "") -> None:
    """Called once a command has its result, or was cancelled or timed out (ok=False)."""
    eff = cmd.get("effect")
    if not isinstance(eff, dict):
        return
    kind, aid, actor = str(eff.get("kind") or ""), str(cmd.get("agent_id") or ""), str(cmd.get("actor") or "admin")
    if kind in ("isolate", "restore", "isolate_again"):
        import lannoc_security_ops as _sec
        if not ok:
            _sec.set_isolation_error(data_dir, aid, kind, detail)
        elif kind == "isolate_again":
            _sec.note_isolation_applied(data_dir, aid)
        else:
            _sec.set_isolation_state(data_dir, aid, kind == "isolate", str(eff.get("reason") or ""), actor=actor)
    elif kind == "canary" and ok:
        import lannoc_security_ops as _sec
        _sec.mark_canary_deployed(data_dir, aid, str(eff.get("os") or ""))
    elif kind == "config":
        from lannoc_rmm_config_editor import config_change_ended
        config_change_ended(data_dir, str(eff.get("snapshot") or ""), str(eff.get("undoes") or ""), ok)
    elif kind == "usb" and ok:
        from lannoc_rmm_usb_guard import usb_policy_applied
        usb_policy_applied(data_dir, aid, str(eff.get("mode") or ""), actor)
    elif kind == "safe_mode" and ok:
        import lannoc_rmm_agent as _rmm
        with _rmm._STATE_LOCK:
            st = _rmm._load_state(data_dir)
            ag = (st.get("agents") or {}).get(aid)
            if ag:
                ag["safe_mode_requested"] = bool(eff.get("value"))
                ag.setdefault("telemetry", {})["safe_mode"] = str(eff.get("value") or "")
                _rmm._save_state(data_dir, st)


def pending_effects(state: dict[str, Any], agent_id: str) -> set[str]:
    """The effects of this endpoint's commands that are queued or running."""
    return {str((c.get("effect") or {}).get("kind") or "") for c in (state.get("commands") or {}).values()
            if c.get("agent_id") == agent_id and c.get("status") in ("queued", "dispatched", "running")} - {""}