"""Signed commands to the agents: sending, waking the agent, cancelling, the history, the results and the live output."""
from __future__ import annotations

import datetime
import math
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_session_log as _slog
from z9_common import KeyedError
from z9_rmm_live_events import emit_rmm_event
from z9_rmm_script_sdk import _fill_custom_field_placeholders, build_script_preamble
from z9_rmm_store import _age_sec, _append_audit, _load_state, _load_state_ro, _now_iso, _save_state, _sha256_hex, _STATE_LOCK, os_kind


MAX_SCRIPT_CHARS = 24000

# How long a command waits for an endpoint that is switched off. After that it is not sent any more: a script somebody
# started weeks ago would come as a surprise.
COMMAND_WAIT_SEC = 7 * 86400
RESTART_WAIT_SEC = 3600

# These say how an endpoint has to be, not what to do once: they wait until it is back.
_LASTING_EFFECTS = ("isolate", "restore", "isolate_again", "usb")


def _wait_sec(cmd: dict[str, Any]) -> float:
    """How long this command waits to be fetched (inf: as long as it takes)."""
    if (cmd.get("effect") or {}).get("kind") in _LASTING_EFFECTS:
        return math.inf
    sec = cmd.get("wait_sec")
    return COMMAND_WAIT_SEC if sec is None else float(sec) or math.inf


def _overdue(cmd: dict[str, Any], now: float) -> bool:
    if cmd.get("status") == "queued":
        wait = _wait_sec(cmd)
        return wait != math.inf and _age_sec(cmd.get("created_at"), now) > wait
    if cmd.get("status") in ("dispatched", "running"):
        return _age_sec(cmd.get("dispatched_at") or cmd.get("created_at"), now) > _answer_sec(cmd)
    return False


def _answer_sec(cmd: dict[str, Any]) -> int:
    """How long the answer of a command that was sent may take: its own time limit + 5 min, at least 10 min. Also when it
    already sent some output ("running"): the agent stops a script at its limit, so later nothing comes any more."""
    return max(600, int(cmd.get("timeout_sec") or 0) + 300)


def end_overdue_commands(data_dir: Path, agent_id: str = "") -> int:
    """Ends the commands that waited too long for their endpoint ("never_sent") or for its answer; of one endpoint or of
    all. Returns how many."""
    from z9_rmm_inventory import _drop_uninstalling
    now = time.time()
    with _STATE_LOCK:
        if not any(_overdue(c, now) for c in (_load_state_ro(data_dir).get("commands") or {}).values() if agent_id in ("", c.get("agent_id"))):
            return 0
        st = _load_state(data_dir)
        ended = [c for c in st["commands"].values() if agent_id in ("", c.get("agent_id")) and _overdue(c, now)]
        for c in ended:
            if c["status"] == "queued":
                c["never_sent"] = True
                _append_audit(data_dir, {"action": "command_never_sent", "cmd_id": c.get("cmd_id"), "agent_id": c.get("agent_id"),
                                         "hostname": c.get("hostname", ""), "script_name": c.get("script_name")})
            elif not c.get("stderr"):
                c["stderr"] = f"No response from agent within {_answer_sec(c) // 60} minutes (agent may have restarted during execution)."
            c["status"] = "timed_out"
            _drop_uninstalling(st, c)
        _save_state(data_dir, st)
    from z9_rmm_command_effects import command_ended
    for c in ended:
        _slog.log_update(data_dir, str(c.get("cmd_id") or ""), ended=True, status="timed_out")
        command_ended(data_dir, c, False, str(c.get("stderr") or ""))
    return len(ended)


def dispatch_signed_command(
    data_dir: Path,
    agent_id: str,
    script: str,
    shell: str = "",
    script_name: str = "",
    timeout_sec: int = 60,
    actor: str = "admin",
    variables: dict[str, Any] | None = None,
    inject_sdk: bool = True,
    log_as_script: bool = False,
    secret_values: list[str] | None = None,
    effect: dict[str, Any] | None = None,
    background: bool = False,
    wait_sec: int | None = None,
    once_key: str = "",
) -> dict[str, Any]:
    """Queues a script for an endpoint, signed when the agent fetches it.

    wait_sec: how long it waits for an endpoint that is off (None: COMMAND_WAIT_SEC, 0: as long as it takes). once_key: a
    command with the same key that still waits is replaced, so that a schedule does not pile up.

    effect: what its success changes on the server (see z9_rmm_command_effects.py). background: a check that repeats
    by itself; it is not queued twice, and only a failed one stays in the command history and the audit log."""
    script_s = (script or "").strip()
    if not script_s:
        return {"ok": False, "error": "Script content is required", "error_key": "commonErrScriptReq"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "error_key": "commonErrAgentNotFound"}
        if ag.get("demo"):
            return {"ok": False, "error": "This endpoint belongs to the demo. No computer is behind it.", "error_key": "rmmErrDemo"}
        if not ag.get("capabilities", {}).get("remote_exec"):
            return {
                "ok": False,
                "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first.",
                "error_key": "commonErrRemoteExecDisabled",
            }
        sh = (shell or ("powershell" if os_kind(ag.get("os")) == "windows" else "bash")).strip().lower()
        if sh not in ("bash", "powershell", "sh"):
            return {"ok": False, "error": f"Unsupported shell '{sh}'", "error_key": "rmmCmdErrUnsupportedShell", "error_params": {"shell": sh}}

        if background:
            same = [c for c in (st.get("commands") or {}).values()
                    if c.get("agent_id") == agent_id and c.get("background") and c.get("script_name") == script_name[:100]
                    and c.get("status") in ("queued", "dispatched", "running")]
            if same:
                return {"ok": True, "skipped": True, "command": dict(same[0])}
        try:
            script_run, used_secret = _fill_custom_field_placeholders(data_dir, agent_id, str(ag.get("customer_id") or ""), script_s)
        except KeyedError as exc:
            return exc.refusal()
        full_script = (build_script_preamble(sh, variables) + script_run) if inject_sdk else script_run
        if len(full_script) > MAX_SCRIPT_CHARS:
            # Cutting it off would run a different script than the one sent (a dropped file arrives broken).
            return {"ok": False, "error": f"Script is too long: the limit is {MAX_SCRIPT_CHARS} characters.",
                    "error_key": "scriptLibErrTooLong", "error_params": {"max": MAX_SCRIPT_CHARS}}
        waiting = next((cid for cid, c in (st.get("commands") or {}).items() if once_key and c.get("once_key") == once_key
                        and c.get("agent_id") == agent_id and c.get("status") == "queued"), "")
        if waiting:
            st["commands"].pop(waiting)
        cmd_id = waiting or "cmd_" + secrets.token_hex(8)
        cmd_rec = {
            "cmd_id": cmd_id,
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "shell": sh,
            "script_name": (script_name or "Ad-Hoc Script")[:100],
            "script": full_script,
            "timeout_sec": max(5, min(int(timeout_sec or 60), MAX_COMMAND_TIMEOUT_SEC)),
            "status": "queued",
            "created_at": _now_iso(),
            "actor": actor,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "duration_ms": None,
        }
        if effect:
            cmd_rec["effect"] = dict(effect)
        if background:
            cmd_rec["background"] = True
        if wait_sec is not None:
            cmd_rec["wait_sec"] = wait_sec
        if once_key:
            cmd_rec["once_key"] = once_key
        if used_secret:
            # Command lists show this copy: the script with the secret placeholders as typed, not their values.
            cmd_rec["script_shown"] = ((build_script_preamble(sh, variables) + script_s) if inject_sdk else script_s)[:MAX_SCRIPT_CHARS]
        hidden = [str(v) for v in (secret_values or []) if str(v or "")]
        if hidden:
            # Secrets the caller put in the script itself (a LAPS password): lists show "********" in their place.
            shown = cmd_rec.get("script_shown") or full_script
            for v in hidden:
                shown = shown.replace(v, "********")
            cmd_rec["script_shown"] = shown
        log_script = script_s
        for v in hidden:
            log_script = log_script.replace(v, "********")
        st.setdefault("commands", {})[cmd_id] = cmd_rec
        _trim_command_history(st["commands"])
        _save_state(data_dir, st)
        if not background and not waiting:
            _append_audit(data_dir, {
                "action": "command_queued",
                "cmd_id": cmd_id,
                "agent_id": agent_id,
                "hostname": ag.get("hostname", ""),
                "shell": sh,
                "script_name": cmd_rec["script_name"],
                "script_sha256": _sha256_hex(log_script),
                "actor": actor,
            })
        res_ok = {"ok": True, "command": ({**cmd_rec, "script": cmd_rec["script_shown"]} if cmd_rec.get("script_shown") else dict(cmd_rec))}
    if log_as_script and waiting:
        _slog.log_update(data_dir, cmd_id, script_name=cmd_rec["script_name"], shell=sh, script=log_script[:MAX_SCRIPT_CHARS])
    elif log_as_script:
        # Session log: who ran which script where (the script as typed, without the SDK preamble).
        _slog.log_start(data_dir, cmd_id, "script", agent_id, cmd_rec["hostname"], actor,
                        status="queued", script_name=cmd_rec["script_name"], shell=sh, script=log_script[:MAX_SCRIPT_CHARS])
    wake_agent(agent_id)
    return res_ok


# Wake channel: agents (5.10.8+) keep one long-poll request open on /wake; queuing work for an agent answers it,
# so the agent checks in at once instead of at its next 30-second poll.
_WAKE_COND = threading.Condition()
_WAKE_SEQ: dict[str, int] = {}
WAKE_WAIT_SEC = 25.0


def wake_agent(agent_id: str) -> None:
    with _WAKE_COND:
        _WAKE_SEQ[agent_id] = _WAKE_SEQ.get(agent_id, 0) + 1
        _WAKE_COND.notify_all()


def wait_for_agent_work(data_dir: Path, agent_id: str, timeout: float = WAKE_WAIT_SEC) -> bool:
    """True as soon as something is waiting for this agent (now or within `timeout` seconds)."""
    with _WAKE_COND:
        start = _WAKE_SEQ.get(agent_id, 0)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if any(c.get("agent_id") == agent_id and c.get("status") == "queued" for c in (st.get("commands") or {}).values()):
            return True
        if ((st.get("agents") or {}).get(agent_id) or {}).get("report_now"):
            return True
    with _WAKE_COND:
        return _WAKE_COND.wait_for(lambda: _WAKE_SEQ.get(agent_id, 0) != start, timeout=max(1.0, min(float(timeout), 30.0)))


# Agents run commands in the background (5.10.8+), so a long job no longer stops their check-ins.
MAX_COMMAND_TIMEOUT_SEC = 4 * 3600
UPDATE_INSTALL_TIMEOUT_SEC = 3600
CMD_HISTORY_PER_AGENT = 100
CMD_HISTORY_TOTAL = 5000


def _trim_command_history(cmds: dict[str, Any]) -> None:
    """Keep the newest CMD_HISTORY_PER_AGENT commands of every endpoint (and CMD_HISTORY_TOTAL overall),
    so a busy endpoint cannot push the history of the others out. Queued commands are never dropped."""
    per_agent: dict[str, int] = {}
    keep: set[str] = set()
    for cid in reversed(list(cmds.keys())):  # newest first (insertion order)
        c = cmds[cid]
        aid = str(c.get("agent_id") or "")
        per_agent[aid] = per_agent.get(aid, 0) + 1
        if c.get("status") == "queued" or (per_agent[aid] <= CMD_HISTORY_PER_AGENT and len(keep) < CMD_HISTORY_TOTAL):
            keep.add(cid)
    for cid in [k for k in cmds if k not in keep]:
        cmds.pop(cid, None)


def _quiet(cmd: dict[str, Any]) -> bool:
    """A background check that has not failed: the command lists leave it out."""
    return bool(cmd.get("background")) and cmd.get("status") not in ("failed", "timed_out")


def agent_command(data_dir: Path, agent_id: str, cmd_id: str) -> dict[str, Any]:
    """How one command is doing, also a background one. None once a background check has worked: it leaves the history."""
    with _STATE_LOCK:
        c = _load_state(data_dir).get("commands", {}).get(cmd_id)
    if not c or c.get("agent_id") != agent_id:
        return {"ok": True, "command": None}
    return {"ok": True, "command": {k: c.get(k) for k in ("cmd_id", "script_name", "status", "exit_code", "stdout", "stderr", "created_at", "completed_at")}}


def list_agent_command_history(data_dir: Path, agent_id: str, page: int = 1, per_page: int = 10) -> dict[str, Any]:
    """One page of an endpoint's command history, newest first."""
    per_page = max(1, min(int(per_page or 10), 100))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        items = [c for c in st.get("commands", {}).values() if c.get("agent_id") == agent_id and not _quiet(c)]
    items.reverse()
    total = len(items)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(int(page or 1), pages))
    chunk = items[(page - 1) * per_page: page * per_page]
    now = time.time()
    out = [{k: v for k, v in c.items() if k not in ("script", "script_shown")} for c in chunk]
    for c in out:
        if c.get("status") == "queued" and _wait_sec(c) != math.inf:
            left = _wait_sec(c) - _age_sec(c.get("created_at"), now)
            if left > 0:
                c["waits_until"] = datetime.datetime.fromtimestamp(now + left, datetime.timezone.utc).isoformat(timespec="seconds")
    return {
        "ok": True,
        "agent_id": agent_id,
        "commands": out,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "total": total,
        "queued": sum(1 for c in items if c.get("status") == "queued"),
    }


def get_command_statuses(data_dir: Path, cmd_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Status and exit code of the given commands (only those still in the command history)."""
    wanted = {str(c) for c in (cmd_ids or []) if c}
    if not wanted:
        return {}
    with _STATE_LOCK:
        cmds = _load_state(data_dir).get("commands", {}) or {}
        return {
            cid: {"status": str(c.get("status") or ""), "exit_code": c.get("exit_code"), "completed_at": c.get("completed_at") or "",
                  "never_sent": bool(c.get("never_sent"))}
            for cid, c in cmds.items()
            if cid in wanted and isinstance(c, dict)
        }


def _last_part(text: Any, limit: int) -> str:
    """The end of a long output: that is where a script says how it went."""
    s = str(text or "")
    return s if len(s) <= limit else "[…]\n" + s[-(limit - 4):]


def submit_command_result(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    from z9_rmm_inventory import _app_uninstall_finished
    from z9_rmm_rolling_runs import tick_rolling_runs
    from z9_rmm_live_sessions import _live_launch_failed
    from z9_rmm_script_library import _maybe_auto_remediate
    cmd_id = str(body.get("cmd_id") or "").strip()
    if not cmd_id:
        return {"ok": False, "error": "Missing cmd_id"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmd = st.get("commands", {}).get(cmd_id)
        if not cmd or cmd.get("agent_id") != agent_id:
            return {"ok": False, "error": "Command not found for this agent"}
        if cmd.get("status") in ("completed", "failed", "cancelled"):
            # Sent again because our first answer got lost: what follows from a result happens once.
            return {"ok": True, "cmd_id": cmd_id, "status": cmd["status"], "ignored": True}
        exit_code = int(body.get("exit_code") if body.get("exit_code") is not None else -1)
        cmd["status"] = "completed" if exit_code == 0 else "failed"
        cmd["exit_code"] = exit_code
        cmd["stdout"] = _last_part(body.get("stdout"), 32000)
        cmd["stderr"] = _last_part(body.get("stderr"), 16000)
        cmd["duration_ms"] = int(body.get("duration_ms") or 0)
        cmd["completed_at"] = _now_iso()
        cmd["finished_ts"] = time.time()
        if cmd.get("script_shown"):
            # The agent has run it: keep only the copy without the secret values.
            cmd["script"] = cmd["script_shown"]
        known_failure = False
        if cmd.get("background"):
            # Of a repeating check only the last failure stays, and none once it works again.
            for cid in [cid for cid, c in st["commands"].items() if cid != cmd_id and c.get("background") and c.get("agent_id") == agent_id
                        and c.get("script_name") == cmd.get("script_name") and c.get("status") in ("failed", "timed_out")]:
                st["commands"].pop(cid)
                known_failure = True
            if exit_code == 0:
                st["commands"].pop(cmd_id)
        _save_state(data_dir, st)
        if not cmd.get("background") or (exit_code != 0 and not known_failure):
            _append_audit(data_dir, {
                "action": "command_completed",
                "cmd_id": cmd_id,
                "agent_id": agent_id,
                "exit_code": exit_code,
                "duration_ms": cmd["duration_ms"],
            })
        result = {"ok": True, "cmd_id": cmd_id, "status": cmd["status"]}
        log_fields = {"status": cmd["status"], "exit_code": exit_code, "stdout": cmd["stdout"], "stderr": cmd["stderr"], "duration_ms": cmd["duration_ms"]}
    _slog.log_update(data_dir, cmd_id, ended=True, **log_fields)
    try:
        from z9_rmm_command_effects import command_ended
        command_ended(data_dir, cmd, exit_code == 0, cmd["stderr"] or cmd["stdout"])
    except Exception as exc:
        _append_audit(data_dir, {"action": "command_effect_failed", "cmd_id": cmd_id, "agent_id": agent_id, "error": str(exc)[:300]})
    if exit_code != 0:
        _live_launch_failed(data_dir, cmd_id, cmd["stderr"] or cmd["stdout"])
    _app_uninstall_finished(data_dir, agent_id, cmd_id, exit_code, cmd.get("stderr") or cmd.get("stdout") or "")
    try:
        _maybe_auto_remediate(data_dir, agent_id, cmd, exit_code)
    except Exception:
        pass
    try:
        tick_rolling_runs(data_dir)
    except Exception:
        pass
    return result


def clear_command_history(data_dir: Path, agent_id: str = "", actor: str = "admin") -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmds = st.get("commands") or {}
        before = len(cmds)
        # What still waits or runs is no history: it would vanish without being run, or its result would have no place.
        st["commands"] = {cid: c for cid, c in cmds.items() if c.get("status") in ("queued", "dispatched", "running") or (aid and c.get("agent_id") != aid)}
        removed = before - len(st["commands"])
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_command_history_cleared", "agent_id": aid or "all", "removed": removed, "actor": actor})
    return {"ok": True, "removed": removed}


def _take_back(st: dict[str, Any], cmd: dict[str, Any] | None, actor: str) -> bool:
    """Cancels a command that the agent has not fetched yet (call under _STATE_LOCK and save)."""
    from z9_rmm_inventory import _drop_uninstalling
    if not cmd or cmd.get("status") != "queued":
        return False
    cmd.update(status="cancelled", cancelled_at=_now_iso(), cancelled_by=actor)
    _drop_uninstalling(st, cmd)
    return True


def cancel_queued_command(data_dir: Path, cmd_id: str = "", agent_id: str = "", actor: str = "admin") -> dict[str, Any]:
    """Cancel commands that are still waiting for the agent's next check-in: one by cmd_id, or all of an
    agent's queued commands. A command already sent to the agent cannot be recalled (it is signed and may
    be running), so only status "queued" is cancelled."""
    cid = str(cmd_id or "").strip()
    aid = str(agent_id or "").strip()
    if not cid and not aid:
        return {"ok": False, "error": "Missing cmd_id or agent_id"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmds = st.get("commands") or {}
        if cid:
            c = cmds.get(cid)
            if not c:
                return {"ok": False, "error_key": "commonErrGone", "error": "Unknown command"}
            if c.get("status") != "queued":
                return {"ok": False, "error_key": "epActCmdCancelTooLate", "error": "Already sent to the agent, it can no longer be cancelled", "status": c.get("status")}
            targets = [c]
        else:
            targets = [c for c in cmds.values() if c.get("agent_id") == aid and c.get("status") == "queued"]
        for c in targets:
            _take_back(st, c, actor)
        if targets:
            _save_state(data_dir, st)
    for c in targets:
        _slog.log_update(data_dir, str(c.get("cmd_id") or ""), ended=True, status="cancelled", cancelled_by=actor)
        _append_audit(data_dir, {"action": "rmm_command_cancelled", "cmd_id": c.get("cmd_id"), "agent_id": c.get("agent_id"), "script_name": c.get("script_name"), "actor": actor})
    return {"ok": True, "cancelled": len(targets)}


def append_command_chunk(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Append partial stdout/stderr from a still-running signed command (capped at 64 KB)."""
    cid = str(body.get("cmd_id") or "").strip()
    if not cid:
        return {"ok": False, "error": "cmd_id is required"}
    out_c = str(body.get("stdout_chunk") or "")
    err_c = str(body.get("stderr_chunk") or "")
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmd = (st.get("commands") or {}).get(cid)
        if not cmd or cmd.get("agent_id") != agent_id:
            return {"ok": False, "error_key": "commonErrGone", "error": "Unknown command"}
        if cmd.get("status") in ("completed", "failed", "cancelled", "timed_out"):
            return {"ok": True, "ignored": True}
        cmd["status"] = "running"
        if out_c:
            cmd["stdout"] = (str(cmd.get("stdout") or "") + out_c)[-65536:]
        if err_c:
            cmd["stderr"] = (str(cmd.get("stderr") or "") + err_c)[-65536:]
        cmd["streamed_at"] = _now_iso()
        _save_state(data_dir, st)
    emit_rmm_event("command_chunk", {"cmd_id": cid, "agent_id": agent_id, "stdout_len": len(out_c), "stderr_len": len(err_c)})
    return {"ok": True, "cmd_id": cid}
