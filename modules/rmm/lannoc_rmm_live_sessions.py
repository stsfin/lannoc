"""What Remote Desktop, the web terminal and the file manager share: the oldest agent that can do it, and how their start command is sent, taken back or fails."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_rmm_command_queue import cancel_queued_command
from lannoc_rmm_store import _load_state_ro, _STATE_LOCK


def _live_launch_failed(data_dir: Path, cmd_id: str, detail: str) -> None:
    """The helper of a live session could not start on the endpoint: end the waiting session and say why."""
    from lannoc_rmm_remote_desktop import _RD_LOCK, _rd_over, _RD_SESSIONS, stop_rd_session
    from lannoc_rmm_web_terminal import _pty_launch_failed
    _pty_launch_failed(cmd_id, detail)
    with _RD_LOCK:
        rd = [sid for sid, s in _RD_SESSIONS.items() if s.get("launch_cmd_id") == cmd_id and not s.get("agent_seen_ts") and not _rd_over(s)]
    for sid in rd:
        stop_rd_session(data_dir, sid, actor="agent", status="failed", error=(detail or "").strip()[-1500:])
    from lannoc_file_relay import launch_failed
    launch_failed(cmd_id, detail)


SESSION_NOT_ACTIVE = {"ok": False, "error_key": "liveErrNotActive", "error": "This session has ended. Open it again."}


def _dispatch_refusal(res: dict[str, Any]) -> dict[str, Any]:
    """The answer when the command that starts a session could not be queued."""
    return {"ok": False, "error": "Could not send the start command to the agent.",
            **{k: res[k] for k in ("error", "error_key", "error_params") if res.get(k)}}


def _sent_cmd_id(res: dict[str, Any]) -> str:
    return str(res.get("cmd_id") or (res.get("command") or {}).get("cmd_id") or "")


# Oldest agent that may run remote desktop or the web terminal. Older Windows agents start the helper in
# the wrong session (black or blue picture) and cannot send Ctrl+Alt+Del; keep in step with lannoc-rmm-endpoint-facts.js.
MIN_INTERACTIVE_AGENT_VERSION = "5.10.7"


def _agent_version_tuple(v: str) -> tuple[int, ...]:
    parts = []
    for p in str(v or "0").strip().lstrip("vV").split("-")[0].split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts or [0])


def agent_too_old_for_interactive(ag: dict[str, Any]) -> bool:
    """True when the agent is older than MIN_INTERACTIVE_AGENT_VERSION (unknown counts as too old)."""
    cur = _agent_version_tuple(str(ag.get("agent_version") or "0"))
    need = _agent_version_tuple(MIN_INTERACTIVE_AGENT_VERSION)
    width = max(len(cur), len(need))
    return cur + (0,) * (width - len(cur)) < need + (0,) * (width - len(need))


def _agent_outdated_error(ag: dict[str, Any], what: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error_code": "agent_outdated",
        "min_agent_version": MIN_INTERACTIVE_AGENT_VERSION,
        "error_key": "liveErrOutdated",
        "error_params": {"have": str(ag.get("agent_version") or "?"), "need": MIN_INTERACTIVE_AGENT_VERSION},
        "error": (
            f"{what} is disabled for this endpoint: its agent is v{ag.get('agent_version') or '?'}, "
            f"and {what.lower()} needs agent v{MIN_INTERACTIVE_AGENT_VERSION} or newer. Update the agent first."
        ),
    }


def _take_back_launch(data_dir: Path, cmd_id: str, actor: str) -> None:
    """An endpoint that was offline would otherwise start the helper (and ask its user) when it comes back."""
    with _STATE_LOCK:
        cmd = (_load_state_ro(data_dir).get("commands") or {}).get(cmd_id)
        waiting = bool(cmd) and cmd.get("status") == "queued"
    if waiting:
        cancel_queued_command(data_dir, cmd_id=cmd_id, actor=actor)
