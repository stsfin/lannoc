"""Recorded steps of a remote session, to look at later."""
from __future__ import annotations

import secrets
import urllib.parse
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def _replays_path(data_dir: Path) -> Path:
    return data_dir / "rmm_session_replays.json"


def record_session_replay_event(
    data_dir: Path,
    session_id: str,
    kind: str = "rd",
    agent_id: str = "",
    operator: str = "Admin",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sid = str(session_id or "").strip() or f"sess_{secrets.token_hex(6)}"
    kind_clean = "pty" if str(kind).lower() == "pty" else "rd"
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    if not isinstance(store, dict):
        store = {"enabled": True, "sessions": {}}
    sessions = store.setdefault("sessions", {})
    if not isinstance(sessions, dict):
        sessions = {}
        store["sessions"] = sessions
    sess = sessions.get(sid)
    if not isinstance(sess, dict):
        sess = {
            "session_id": sid,
            "kind": kind_clean,
            "agent_id": str(agent_id or ""),
            "operator": str(operator or "Admin"),
            "started_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
            "events": [],
        }
    sess["updated_at"] = utc_now_iso()
    if agent_id:
        sess["agent_id"] = str(agent_id)
    ev = {"ts": utc_now_iso(), **(payload if isinstance(payload, dict) else {})}
    # Keep bounded ring buffer (max 40 keyframes/chunks per session)
    events = sess.get("events") if isinstance(sess.get("events"), list) else []
    events.append(ev)
    if len(events) > 40:
        events = events[-40:]
    sess["events"] = events
    sessions[sid] = sess
    # Keep at most 50 newest sessions
    if len(sessions) > 50:
        ordered = sorted(sessions.items(), key=lambda kv: str((kv[1] or {}).get("updated_at", "")))
        for old_k, _ in ordered[:-50]:
            sessions.pop(old_k, None)
    atomic_write_json(_replays_path(data_dir), store)
    return {"ok": True, "session_id": sid, "event_count": len(events)}


def list_session_replays(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    items = []
    for sid, s in (sessions.items() if isinstance(sessions, dict) else []):
        if not isinstance(s, dict):
            continue
        evs = s.get("events") if isinstance(s.get("events"), list) else []
        items.append({
            "session_id": sid,
            "kind": s.get("kind", "rd"),
            "agent_id": s.get("agent_id", ""),
            "operator": s.get("operator", "Admin"),
            "started_at": s.get("started_at", ""),
            "updated_at": s.get("updated_at", ""),
            "event_count": len(evs),
        })
    items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return {"ok": True, "enabled": bool(store.get("enabled", True)) if isinstance(store, dict) else True, "sessions": items}


def get_session_replay(data_dir: Path, session_id: str) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    sess = sessions.get(str(session_id or "").strip()) if isinstance(sessions, dict) else None
    if not isinstance(sess, dict):
        return {"ok": False, "error": "Session replay not found"}
    return {"ok": True, "session": sess}


def _route_list(req: Any) -> None:
    req.send(200, list_session_replays(req.data_dir))


def _route_get(req: Any) -> None:
    req.send_result(get_session_replay(req.data_dir, urllib.parse.unquote(req.path.split("/api/v63/replays/", 1)[1])), fail_status=404)


def _route_record(req: Any) -> None:
    body = req.body()
    req.send_result(record_session_replay_event(
        req.data_dir, str(body.get("session_id") or ""), kind=str(body.get("kind") or "rd"), agent_id=str(body.get("agent_id") or ""),
        operator=str(body.get("operator") or "Admin"), payload=body.get("payload") if isinstance(body.get("payload"), dict) else {}))


ROUTES = [
    ("GET",  "/api/v63/replays",        _route_list,   None),
    ("GET",  "/api/v63/replays/*",      _route_get,    None),
    ("POST", "/api/v63/replays/record", _route_record, None),
]
