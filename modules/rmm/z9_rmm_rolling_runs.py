"""One endpoint after the other: the next one starts when the one before is done and has come back."""
from __future__ import annotations

import datetime
import secrets
import time
from pathlib import Path
from typing import Any

from z9_rmm_command_queue import _take_back, dispatch_signed_command, UPDATE_INSTALL_TIMEOUT_SEC
from z9_rmm_live_sessions import _sent_cmd_id
from z9_rmm_patch_policy import _build_scheduled_patch_script, _normalize_patch_policy
from z9_rmm_power import queue_agent_reboot
from z9_rmm_script_library import _script_too_long
from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK
from z9_rmm_updates import install_agent_updates


def _dispatch_rolling_step(data_dir: Path, run: dict[str, Any], aid: str) -> dict[str, Any]:
    """Dispatch the single current node of a rolling run."""
    action = str(run.get("action") or "updates")
    actor = str(run.get("actor") or "admin")
    if action == "reboot":
        return queue_agent_reboot(data_dir, aid, actor=actor)
    if action == "updates":
        return install_agent_updates(data_dir, aid, install_all_unblocked=True, actor=actor)
    if action == "patch":
        with _STATE_LOCK:
            st = _load_state(data_dir)
            ag = (st.get("agents") or {}).get(aid) or {}
            os_v = str(ag.get("os") or "linux")
            blk = list(ag.get("blocked_updates") or [])
        pol = _normalize_patch_policy(run.get("patch_policy") or {})
        sh, scr = _build_scheduled_patch_script(os_v, pol, blk)
        return dispatch_signed_command(
            data_dir, aid, scr, shell=sh,
            script_name=str(run.get("script_name") or "[Rolling Patch]"),
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC, actor=actor, inject_sdk=True,
        )
    if action == "script":
        return dispatch_signed_command(
            data_dir, aid, str(run.get("script") or ""),
            shell=str(run.get("shell") or "bash"),
            script_name=str(run.get("script_name") or "[Rolling Script]"),
            timeout_sec=300, actor=actor, inject_sdk=True,
        )
    return {"ok": False, "error": f"Unknown rolling action: {action}"}


_REBOOT_WAIT_SEC = 900  # a restart starts a minute after the command, and a server can take many minutes


def _roll_stop(st: dict[str, Any], run: dict[str, Any], step: dict[str, Any] | None, key: str, text: str, actor: str = "rolling run", **params: Any) -> None:
    """Ends a run: the step gets the reason, what the endpoint has not fetched yet is cancelled, the rest is not run."""
    if step:
        _take_back(st, (st.get("commands") or {}).get(step.get("command_id") or ""), actor)
        step.update(status="failed", note=text[:200], note_key=key, note_params=params)
    for s in run.get("steps") or []:
        if s.get("status") == "pending":
            s["status"] = "aborted"
    run.update(state="aborted", abort_reason=(f"{step.get('hostname') or step.get('agent_id')}: " if step else "") + text, updated_at=_now_iso(), finished_ts=time.time())


def _roll_first_answer(st: dict[str, Any], run: dict[str, Any], step: dict[str, Any], res: dict[str, Any]) -> None:
    """Notes whether the command for this step could be queued."""
    if run.get("state") != "running":  # stopped while the command was on its way
        _take_back(st, (st.get("commands") or {}).get(_sent_cmd_id(res)), str(run.get("actor") or "admin"))
    elif res.get("ok"):
        cmd = res.get("command") or {}
        step.update(status="running", command_id=str(res.get("cmd_id") or cmd.get("cmd_id") or ""), dispatched_ts=time.time())
        run["updated_at"] = _now_iso()
    else:
        _roll_stop(st, run, step, str(res.get("error_key") or ""), str(res.get("error") or "Dispatch failed"), **(res.get("error_params") or {}))


def _roll_restarted(ag: dict[str, Any], since: float) -> bool | None:
    """Whether the endpoint has started again after `since`. None when the agent does not tell its uptime."""
    tel = ag.get("telemetry") or {}
    if tel.get("uptime_sec") is None:
        return None
    try:
        told = datetime.datetime.fromisoformat(str(tel.get("reported_at") or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        told = float(ag.get("last_seen_ts") or 0)
    return told - float(tel["uptime_sec"]) > since


def _roll_back_after_restart(run: dict[str, Any], ag: dict[str, Any], done_ts: float) -> bool:
    """The endpoint is ready for the next one: restarted and checked in, or it needed no restart."""
    restarted = _roll_restarted(ag, done_ts)
    if restarted:
        return True
    settled = float(ag.get("last_seen_ts") or 0) > done_ts + 150  # it would have gone down by now
    if run.get("action") == "reboot":
        return settled and restarted is None
    return settled and (ag.get("telemetry") or {}).get("reboot_pending") is not True


def start_rolling_run(
    data_dir: Path,
    action: str,
    agent_ids: list[str],
    *,
    patch_policy: dict[str, Any] | None = None,
    script: str = "",
    shell: str = "bash",
    script_name: str = "",
    label: str = "",
    wait_timeout_sec: int = 300,
    actor: str = "admin",
    once_key: str = "",
) -> dict[str, Any]:
    """Starts a run over these endpoints, one at a time. "skipped" names those that cannot take part, with the reason.

    once_key: while a run with the same key is going on, no second one starts beside it."""
    aids = [str(a).strip() for a in (agent_ids or []) if str(a).strip()]
    aids = list(dict.fromkeys(aids))
    if not aids:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Select at least one endpoint"}
    if action not in ("patch", "updates", "reboot", "script"):
        return {"ok": False, "error": f"Unsupported rolling action: {action}"}
    if action == "script":
        too_long = _script_too_long(script, shell)
        if too_long:
            return too_long

    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        if once_key and any(r.get("once_key") == once_key and r.get("state") == "running" for r in st.get("rolling_runs") or []):
            return {"ok": False, "error": "The run before is still going on.", "skipped": [{"agent_id": a, "reason": "The run before is still going on."} for a in aids]}
        valid_steps = []
        skipped: list[dict[str, Any]] = []
        for aid in aids:
            ag = agents.get(aid)
            if not ag or ag.get("revoked"):
                skipped.append({"agent_id": aid, "error_key": "commonErrAgentNotFound", "reason": "Unknown or revoked"})
            elif not (ag.get("capabilities") or {}).get("remote_exec"):  # it takes no commands: that must not stop the others
                skipped.append({"agent_id": aid, "error_key": "commonErrRemoteExecDisabled", "reason": "Remote Exec is off for this agent"})
            else:
                valid_steps.append({
                    "agent_id": aid,
                    "hostname": str(ag.get("hostname") or aid),
                    "status": "pending",
                    "command_id": "",
                    "dispatched_ts": 0.0,
                    "pre_last_seen_ts": float(ag.get("last_seen_ts") or 0.0),
                    "note": "",
                })
        if not valid_steps:
            return {"ok": False, "error_key": skipped[0]["error_key"], "error": skipped[0]["reason"], "skipped": skipped}
        run_id = f"roll_{secrets.token_hex(5)}"
        now = time.time()
        expects_reboot = (
            action == "reboot"
            or (action == "patch" and (patch_policy or {}).get("shutdown_after_patch") != "shutdown" and bool((patch_policy or {}).get("linux_auto_reboot") or (patch_policy or {}).get("win_auto_reboot")))
        )
        run: dict[str, Any] = {
            "id": run_id,
            "action": action,
            "label": (label or f"Rolling {action} ({len(valid_steps)} hosts)")[:120],
            "state": "running",
            "current_idx": 0,
            "steps": valid_steps,
            "expects_reboot": expects_reboot,
            "wait_timeout_sec": max(60, min(1800, int(wait_timeout_sec or 300))),
            "patch_policy": _normalize_patch_policy(patch_policy) if patch_policy else None,
            "script": script if action == "script" else "",
            "shell": shell if action == "script" else "",
            "script_name": script_name[:120],
            "actor": actor,
            "started_at": _now_iso(),
            "started_ts": now,
            "updated_at": _now_iso(),
            "abort_reason": "",
            "once_key": once_key,
        }
        runs = st.setdefault("rolling_runs", [])
        runs.insert(0, run)
        st["rolling_runs"] = runs[:20]
        _save_state(data_dir, st)

    # Dispatch step 0 immediately
    first_aid = valid_steps[0]["agent_id"]
    d_res = _dispatch_rolling_step(data_dir, run, first_aid)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
        if cur:
            _roll_first_answer(st, cur, cur["steps"][0], d_res)
            _save_state(data_dir, st)
            run = cur
    return {"ok": bool(d_res.get("ok")), "run": run, "skipped": skipped, "error": str(d_res.get("error") or ""), **{k: d_res[k] for k in ("error_key", "error_params") if k in d_res}}


def tick_rolling_runs(data_dir: Path) -> None:
    """Advance active rolling cluster runs once the current node completes and checks back in healthy."""
    to_dispatch: list[tuple[str, int, str, dict[str, Any]]] = []
    now = time.time()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        runs = st.get("rolling_runs") or []
        if not any(r.get("state") == "running" for r in runs):
            return
        agents = st.get("agents") or {}
        cmds = st.get("commands") or {}
        changed = False
        for run in runs:
            if run.get("state") != "running":
                continue
            idx = int(run.get("current_idx") or 0)
            steps = run.get("steps") or []
            if idx >= len(steps):
                run["state"] = "completed"
                run["updated_at"] = _now_iso()
                changed = True
                continue
            step = steps[idx]
            aid = step.get("agent_id") or ""
            ag = agents.get(aid) or {}
            cid = step.get("command_id") or ""
            cmd = cmds.get(cid) if cid else None
            dispatched_ts = float(step.get("dispatched_ts") or run.get("started_ts") or now)
            timeout_s = float(run.get("wait_timeout_sec") or 300)

            cst = str((cmd or {}).get("status") or "").lower()
            fin_ts = float((cmd or {}).get("finished_ts") or dispatched_ts)

            def _no_result() -> None:
                _roll_stop(st, run, step, "rmmWordRollNoResult", "No result in time")

            if cst == "completed" and int(cmd.get("exit_code") or 0) == 0:
                if run.get("expects_reboot") and not _roll_back_after_restart(run, ag, fin_ts):
                    if now - fin_ts > max(timeout_s, _REBOOT_WAIT_SEC):
                        _roll_stop(st, run, step, "rollingRollNoReturn", "Did not come back after the restart")
                    elif step.get("status") != "waiting_online":
                        step["status"] = "waiting_online"
                    else:
                        continue
                    changed = True
                    continue
            elif cst in ("dispatched", "running"):
                # It is at work: its own time limit counts, not the wait for the next check-in.
                if run.get("expects_reboot") and _roll_restarted(ag, dispatched_ts):
                    pass  # it went down before it could answer
                elif now - dispatched_ts > max(timeout_s, float(cmd.get("timeout_sec") or 0) + 300):
                    _no_result()
                    changed = True
                    continue
                else:
                    continue
            elif cst in ("failed", "error", "completed"):
                code = cmd.get("exit_code")
                _roll_stop(st, run, step, "rollingRollFailed", f"The command failed (exit {code})", code=str(code))
                changed = True
                continue
            elif cst in ("timed_out", "cancelled") or now - dispatched_ts > timeout_s:
                _no_result()
                changed = True
                continue
            else:
                continue
            step.update(status="done", note="Completed")
            run["current_idx"] = idx + 1
            run["updated_at"] = _now_iso()
            changed = True
            if idx + 1 >= len(steps):
                run.update(state="completed", finished_ts=now)
            else:
                steps[idx + 1]["dispatched_ts"] = now  # another check may come before the command is queued
                to_dispatch.append((run["id"], idx + 1, steps[idx + 1]["agent_id"], dict(run)))
        if changed:
            _save_state(data_dir, st)

    for run_id, next_idx, next_aid, run_snap in to_dispatch:
        d_res = _dispatch_rolling_step(data_dir, run_snap, next_aid)
        with _STATE_LOCK:
            st = _load_state(data_dir)
            cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
            if cur and next_idx < len(cur.get("steps") or []):
                _roll_first_answer(st, cur, cur["steps"][next_idx], d_res)
                _save_state(data_dir, st)


def list_rolling_runs(data_dir: Path) -> dict[str, Any]:
    tick_rolling_runs(data_dir)
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "runs": _private_copy(st.get("rolling_runs") or [])}


def abort_rolling_run(data_dir: Path, run_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
        if not cur:
            return {"ok": False, "error_key": "commonErrGone", "error": "Rolling run not found"}
        if cur.get("state") == "running":
            steps = cur.get("steps") or []
            step = steps[int(cur.get("current_idx") or 0)] if int(cur.get("current_idx") or 0) < len(steps) else None
            if step and _take_back(st, (st.get("commands") or {}).get(step.get("command_id") or ""), actor):
                step["status"] = "aborted"
            _roll_stop(st, cur, None, "rollingRollStoppedBy", f"Stopped by {actor}")
            cur.update(abort_key="rollingRollStoppedBy", abort_params={"who": actor})
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "rolling_run_aborted", "run_id": run_id, "actor": actor})
        return {"ok": True, "run": cur}
