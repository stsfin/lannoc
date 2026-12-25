"""Quick Jobs: one script on several endpoints. An endpoint that is offline runs it at its next check-in."""
from __future__ import annotations

import secrets
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError
from lannoc_custom_probes import _probe_shown
from lannoc_noc_store import _LOCK, _agents, _load, _now_iso, _save


# A command id whose command has left the RMM command history can no longer be followed.
_UNTRACKABLE_AFTER_SEC = 24 * 3600
_JOB_ENDPOINTS, _JOB_SCRIPT = 200, 20000


def _dispatched_cmd_id(res: dict[str, Any]) -> str:
    """dispatch_signed_command returns {"ok": True, "command": {"cmd_id": ...}}."""
    cmd = res.get("command") if isinstance(res.get("command"), dict) else {}
    return str(cmd.get("cmd_id") or res.get("cmd_id") or res.get("command_id") or "")


def _iso_age_sec(ts: str) -> float:
    try:
        return time.time() - datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def sync_quick_job_results(
    data_dir: Path,
    command_lookup: Callable[[list[str]], dict[str, dict[str, Any]]],
) -> int:
    """Move `running` Quick Job targets to succeeded/failed from their RMM command's result."""
    changed = 0
    with _LOCK:
        st = _load(data_dir)
        running = [
            t for job in st.get("quick_jobs", []) for t in (job.get("targets") or {}).values()
            if t.get("status") == "running" and t.get("command_id")
        ]
        if not running:
            return 0
        found = command_lookup([t["command_id"] for t in running]) or {}
        for t in running:
            c = found.get(t["command_id"])
            if c is None:
                if _iso_age_sec(t.get("updated_at") or "") > _UNTRACKABLE_AFTER_SEC:
                    t.update(status="failed", error="Command result is no longer in the command history", updated_at=_now_iso())
                    changed += 1
                continue
            cst = str(c.get("status") or "")
            if cst == "completed":
                t.update(status="succeeded", exit_code=c.get("exit_code"), updated_at=_now_iso())
            elif cst in ("failed", "timed_out", "cancelled"):
                t.update(status="failed", exit_code=c.get("exit_code"), error=cst, updated_at=_now_iso())
            else:
                continue
            changed += 1
        if changed:
            _save(data_dir, st)
    return changed


def _sent(res: dict[str, Any]) -> dict[str, Any]:
    ok = bool(res.get("ok"))
    return {"status": "running" if ok else "failed", "command_id": _dispatched_cmd_id(res) if ok else "", "updated_at": _now_iso(),
            **({} if ok else {"error": str(res.get("error") or "")[:300]})}


def _dispatch(fn: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
    """One endpoint that fails with an error must not lose the job of the others, which already run it."""
    try:
        return _sent(fn(*args))
    except Exception as exc:
        return _sent({"ok": False, "error": str(exc) or type(exc).__name__})


def _unfinished(job: dict[str, Any]) -> bool:
    return any(t.get("status") in ("queued_offline", "running") for t in (job.get("targets") or {}).values())


def create_quick_job(
    data_dir: Path,
    name: str,
    script: str,
    shell: str,
    target_agent_ids: list[str],
    agents_by_id: dict[str, dict[str, Any]],
    queue_offline: bool = True,
    dispatch_fn: Callable[[str, str, str], dict[str, Any]] | None = None,
    created_by: str = "",
) -> dict[str, Any]:
    nm = str(name or "").strip()[:96]
    scr = str(script or "").strip()
    target_agent_ids = list(dict.fromkeys(target_agent_ids))
    if not nm or not scr or not target_agent_ids or any(a not in agents_by_id for a in target_agent_ids):
        return KeyedError("v89JobNeeds", "Enter a name and a script, and pick endpoints from the list.").refusal()
    if len(target_agent_ids) > _JOB_ENDPOINTS or len(scr) > _JOB_SCRIPT:
        return KeyedError("v89JobLimit", f"One job holds at most {_JOB_ENDPOINTS} endpoints and {_JOB_SCRIPT} characters of script.",
                          {"n": _JOB_ENDPOINTS, "m": _JOB_SCRIPT}).refusal()
    sh = shell if shell in ("powershell", "bash", "sh") else "bash"
    jid = f"qj_{secrets.token_hex(5)}"
    targets: dict[str, dict[str, Any]] = {}
    for aid in target_agent_ids:
        ag = agents_by_id[aid]
        hn = str(ag.get("hostname") or aid)
        online = bool(ag.get("online"))
        if online:
            targets[aid] = {"agent_id": aid, "hostname": hn, **(_dispatch(dispatch_fn, aid, scr, sh) if dispatch_fn else _sent({"ok": True}))}
        elif queue_offline:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "queued_offline", "command_id": "", "updated_at": _now_iso()}
        else:
            targets[aid] = {"agent_id": aid, "hostname": hn, "status": "skipped_offline", "command_id": "", "updated_at": _now_iso()}
    rec = {
        "id": jid,
        "name": nm,
        "shell": sh,
        "script": scr,
        "created_by": str(created_by or "")[:80],
        "queue_offline": bool(queue_offline),
        "created_at": _now_iso(),
        "targets": targets,
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("quick_jobs", []).insert(0, rec)
        st["quick_jobs"] = [j for i, j in enumerate(st["quick_jobs"]) if i < 100 or _unfinished(j)]
        _save(data_dir, st)
    return {"ok": True, "job": _summarize_job(rec)}


def flush_offline_quick_jobs(
    data_dir: Path,
    agent_id: str,
    dispatch_fn: Callable[[str, dict[str, Any]], dict[str, Any]],
) -> int:
    """Sends the Quick Jobs that waited for this endpoint: dispatch_fn(agent id, job)."""
    flushed = 0
    with _LOCK:
        st = _load(data_dir)
        for job in reversed(st["quick_jobs"]):  # the oldest first
            tgt = (job.get("targets") or {}).get(agent_id)
            if tgt and tgt.get("status") == "queued_offline":
                tgt.update(_dispatch(dispatch_fn, agent_id, job))
                flushed += 1
        if flushed:
            _save(data_dir, st)
    return flushed


def quick_job_targets(data_dir: Path, job_id: str) -> list[str]:
    with _LOCK:
        return next((list(j.get("targets") or {}) for j in _load(data_dir)["quick_jobs"] if j.get("id") == job_id), [])


def cancel_quick_job(data_dir: Path, job_id: str) -> dict[str, Any]:
    """Endpoints that still wait for the job will not run it."""
    with _LOCK:
        st = _load(data_dir)
        job = next((j for j in st["quick_jobs"] if j.get("id") == job_id), {})
        waiting = [t for t in (job.get("targets") or {}).values() if t.get("status") == "queued_offline"]
        for t in waiting:
            t.update(status="cancelled", updated_at=_now_iso())
        if waiting:
            _save(data_dir, st)
    return {"ok": True, "cancelled": len(waiting)}


def _summarize_job(job: dict[str, Any]) -> dict[str, Any]:
    tgts = list((job.get("targets") or {}).values())
    counts = {
        "total": len(tgts),
        "succeeded": sum(1 for x in tgts if x.get("status") == "succeeded"),
        "running": sum(1 for x in tgts if x.get("status") == "running"),
        "failed": sum(1 for x in tgts if x.get("status") == "failed"),
        "queued_offline": sum(1 for x in tgts if x.get("status") == "queued_offline"),
    }
    return {**job, "counts": counts}


def get_noc_pro_summary(
    data_dir: Path,
    command_lookup: Callable[[list[str]], dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    if command_lookup:
        sync_quick_job_results(data_dir, command_lookup)
    with _LOCK:
        st = _load(data_dir)
    return {
        "ok": True,
        "auto_rules": st.get("auto_rules", []),
        "custom_probes": [_probe_shown(p) for p in st.get("custom_probes", [])],
        "quick_jobs": [_summarize_job(j) for j in st.get("quick_jobs", [])],
    }


def _route_pro_summary(req: Any) -> None:
    from lannoc_rmm_agent import get_command_statuses
    from lannoc_rmm_endpoint_tools import scoped_agent_ids
    res, ids = get_noc_pro_summary(req.data_dir, command_lookup=lambda ids: get_command_statuses(req.data_dir, ids)), scoped_agent_ids(req)
    if ids is not None:  # a role limited to some customers
        res["quick_jobs"] = [j for j in res["quick_jobs"] if set(j.get("targets") or {}) <= ids]
    res["quick_jobs"] = res["quick_jobs"][:30]
    req.send(200, res)


def _route_quick_jobs_create(req: Any) -> None:
    from lannoc_rmm_agent import dispatch_signed_command
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    body = req.body()
    targets = [str(a) for a in body["target_agent_ids"]] if isinstance(body.get("target_agent_ids"), list) else []
    if not allowed(req, "rmm_scripting", targets) or not (who := confirmed_actor(req, body)):  # runs a script, like the terminal
        return
    ags = {a.get("agent_id"): a for a in _agents(req) if a.get("agent_id")}
    res = create_quick_job(
        req.data_dir,
        str(body.get("name") or ""),
        str(body.get("script") or ""),
        str(body.get("shell") or "bash"),
        targets,
        ags,
        queue_offline=bool(body.get("queue_offline", True)),
        dispatch_fn=lambda a_id, scr, sh: dispatch_signed_command(req.data_dir, a_id, scr, shell=sh, script_name=f"[QuickJob] {body.get('name','')}", timeout_sec=60, actor=who),
        created_by=who,
    )
    req.send_result(res)


def _route_quick_jobs_cancel(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    job_id = str(req.body().get("id") or "")
    if allowed(req, "rmm_scripting", quick_job_targets(req.data_dir, job_id)):
        req.send_result(cancel_quick_job(req.data_dir, job_id))


ROUTES = [
    ("GET",  "/api/v56/noc/pro-summary",       _route_pro_summary,       "rmm"),
    ("POST", "/api/v56/noc/quick-jobs/create", _route_quick_jobs_create, "rmm"),
    ("POST", "/api/v56/noc/quick-jobs/cancel", _route_quick_jobs_cancel, "rmm"),
]
