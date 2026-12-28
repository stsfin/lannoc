"""Recorded steps of a remote session, to look at later.

Nothing in Z9 records into this store yet: the sessions people see in the console (Web Terminal, scripts, Remote Desktop,
files) are in the session log, z9_session_log.py. It is here for tools that report steps of their own through the API.
Reading and writing need the role permission to manage endpoints, and a role limited to some customers stays within them.
"""
from __future__ import annotations

import json
import secrets
import threading
import urllib.parse
from pathlib import Path
from typing import Any

from z9_common import now_iso, read_json, write_json
from z9_rmm_endpoint_tools import _load_agents, allowed, scoped_agent_ids

_LOCK = threading.Lock()
_MAX_STEP = 64 * 1024
_MAX_EVENTS = 40
_MAX_SESSIONS = 50


def _replays_path(data_dir: Path) -> Path:
    return data_dir / "rmm_session_replays.json"


def _sessions(data_dir: Path) -> dict[str, dict[str, Any]]:
    store = read_json(_replays_path(data_dir), {})
    rows = store.get("sessions") if isinstance(store, dict) else None
    return {k: v for k, v in rows.items() if isinstance(v, dict)} if isinstance(rows, dict) else {}


def _gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "commonErrGone", "error": "Session replay not found"}


def record_session_replay_event(data_dir: Path, session_id: str, kind: str = "rd", agent_id: str = "", operator: str = "Admin",
                                payload: dict[str, Any] | None = None) -> dict[str, Any]:
    sid = str(session_id or "").strip()[:120] or f"sess_{secrets.token_hex(6)}"
    aid = str(agent_id or "").strip()
    step = payload if isinstance(payload, dict) else {}
    if len(json.dumps(step, ensure_ascii=False)) > _MAX_STEP:
        return {"ok": False, "error_key": "replayErrStepSize", "error": "A step can be at most 64 KB."}
    with _LOCK:
        sessions = _sessions(data_dir)
        now = now_iso()
        sess = sessions.pop(sid, None) or {"session_id": sid, "kind": "pty" if str(kind).lower() == "pty" else "rd", "agent_id": aid,
                                           "operator": str(operator or "Admin")[:80], "started_at": now, "events": []}
        if str(sess.get("agent_id") or "") != aid:
            return {"ok": False, "error_key": "replayErrStepEndpoint", "error": "This session belongs to another endpoint."}
        sess["updated_at"] = now
        sess["events"] = [*(sess.get("events") or []), {**step, "ts": now}][-_MAX_EVENTS:]
        sessions[sid] = sess  # last in the file: the newest are kept
        write_json(_replays_path(data_dir), {"sessions": dict(list(sessions.items())[-_MAX_SESSIONS:])})
    return {"ok": True, "session_id": sid, "event_count": len(sess["events"])}


def list_session_replays(data_dir: Path, agent_ids: set[str] | None = None) -> dict[str, Any]:
    """agent_ids: only sessions of these endpoints, None for all."""
    rows = [{**{k: s.get(k, "") for k in ("session_id", "kind", "agent_id", "operator", "started_at", "updated_at")}, "event_count": len(s.get("events") or [])}
            for s in _sessions(data_dir).values() if agent_ids is None or s.get("agent_id") in agent_ids]
    return {"ok": True, "sessions": rows[::-1]}


def get_session_replay(data_dir: Path, session_id: str, agent_ids: set[str] | None = None) -> dict[str, Any]:
    sess = _sessions(data_dir).get(str(session_id or "").strip())
    if sess is None or (agent_ids is not None and sess.get("agent_id") not in agent_ids):
        return _gone()
    return {"ok": True, "session": sess}


def _route_list(req: Any) -> None:
    if allowed(req, "rmm_agent_admin"):
        req.send(200, list_session_replays(req.data_dir, scoped_agent_ids(req)))


def _route_get(req: Any) -> None:
    if allowed(req, "rmm_agent_admin"):
        sid = urllib.parse.unquote(req.path.split("/api/v63/replays/", 1)[1])
        req.send_result(get_session_replay(req.data_dir, sid, scoped_agent_ids(req)), fail_status=404)


def _route_record(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "").strip()
    if not allowed(req, "rmm_agent_admin", [aid]):
        return
    if aid not in (_load_agents(req.data_dir).get("agents") or {}):
        req.send(400, {"ok": False, "error_key": "epMergeErrNoEndpoint", "error": f"Endpoint '{aid}' is not enrolled.", "error_params": {"id": aid}})
        return
    # Who recorded it is who is signed in, whatever the body says.
    req.send_result(record_session_replay_event(req.data_dir, str(body.get("session_id") or ""), kind=str(body.get("kind") or "rd"), agent_id=aid,
                                                operator=req.actor(), payload=body.get("payload")))


ROUTES = [
    ("GET",  "/api/v63/replays",        _route_list,   None),
    ("GET",  "/api/v63/replays/*",      _route_get,    None),
    ("POST", "/api/v63/replays/record", _route_record, None),
]
