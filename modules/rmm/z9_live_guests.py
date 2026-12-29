"""Who is in a live session (Remote Desktop, web terminal): the technician who started it, and others who joined.

Everybody in a session has a key of their own, which each request names as "viewer". The role alone is not enough: the
session log shows the id of a session to everybody who may read it. Someone who joins only watches, until the technician
who started the session lets them use it too. The session ends with that technician's window.
"""
from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import Any

from z9_rmm_live_sessions import SESSION_NOT_ACTIVE
from z9_rmm_store import _append_audit

GONE_SEC = 90  # a page asks for news at least every 25 seconds, a tab in the background once a minute
MAX_GUESTS = 8
NOT_IN = {"ok": False, "error_key": "liveErrNotIn", "error": "You are not in this session. Join it from the session log."}
WATCHING = {"ok": False, "error_key": "liveErrWatching", "error": "You are watching. The technician who started the session can let you use it too."}


def add_owner(session: dict[str, Any]) -> str:
    """The key of the technician who starts a session."""
    session["owner_key"] = secrets.token_urlsafe(24)
    session["guests"] = {}
    return session["owner_key"]


def refusal(session: dict[str, Any] | None, key: str | None, use: bool = False, owner: bool = False) -> dict[str, Any] | None:
    """Why this key may not see the session (use: not control it; owner: not do what only its starter may), or None.
    The key None is the server itself."""
    if not session:
        return dict(SESSION_NOT_ACTIVE)
    if key is None:
        return None
    if key and secrets.compare_digest(key.encode(), str(session.get("owner_key") or "").encode()):
        return None
    guest = (session.get("guests") or {}).get(key)
    if not guest:
        return dict(NOT_IN)
    return dict(WATCHING) if owner or (use and not guest["control"]) else None


def is_owner(session: dict[str, Any], key: str | None) -> bool:
    return refusal(session, key, owner=True) is None


def seen(session: dict[str, Any], key: str | None) -> None:
    """Call it for each poll, under the lock of the session. Only the starter's own page keeps the session going."""
    now, guests = time.time(), session.get("guests") or {}
    if is_owner(session, key):
        session["operator_seen_ts"] = now
    elif key in guests:
        guests[key]["seen"] = now
    for k in [k for k, g in guests.items() if now - g["seen"] > GONE_SEC]:
        del guests[k]


def for_page(session: dict[str, Any], key: str | None) -> dict[str, Any]:
    """What the page of this technician is told about who is in the session."""
    guests = session.get("guests") or {}
    mine = guests.get(key or "")
    return {"people": [{"id": g["id"], "name": g["name"], "control": g["control"]} for g in guests.values()],
            "operator": session.get("operator") or "", "watching": bool(mine and not mine["control"]), "guest": bool(mine)}


def _store(kind: str) -> tuple[Any, Any, dict[str, Any]]:
    if kind == "rd":
        from z9_rmm_remote_desktop import _RD_COND, _RD_LOCK, _RD_SESSIONS
        return _RD_LOCK, _RD_COND, _RD_SESSIONS
    from z9_rmm_web_terminal import _PTY_COND, _PTY_LOCK, _PTY_SESSIONS
    return _PTY_LOCK, _PTY_COND, _PTY_SESSIONS


def join(data_dir: Path, kind: str, session_id: str, name: str) -> dict[str, Any]:
    lock, cond, store = _store(kind)
    with lock:
        s = store.get(session_id)
        if not s or s.get("stop") or s.get("ended_ts") or s.get("status") != "active":
            return dict(SESSION_NOT_ACTIVE)
        guests = s.setdefault("guests", {})
        if len(guests) >= MAX_GUESTS:
            return {"ok": False, "error_key": "liveErrFull", "error": "Too many technicians are in this session."}
        key = secrets.token_urlsafe(24)
        guests[key] = {"id": secrets.token_hex(4), "name": str(name)[:64], "control": False, "seen": time.time()}
        s["shared"] = True  # stays: from now on the picture comes through the server, which everybody can see
        out = {"session_id": session_id, "viewer": key, "agent_id": s["agent_id"], "hostname": s["hostname"], "require_consent": bool(s.get("require_consent")),
               "operator": s["operator"], "os": s.get("os") or ""}
        cond.notify_all()
    _append_audit(data_dir, {"action": f"{kind}_session_joined", "session_id": session_id, "agent_id": out["agent_id"], "hostname": out["hostname"], "actor": name})
    if kind == "rd":  # the user agreed to one technician
        from z9_rmm_remote_desktop import resolve_rd_ui_strings, rd_send_chat
        rd_send_chat(data_dir, session_id, "tech", "Z9", resolve_rd_ui_strings(s.get("lang") or "en", "", "")["joined"].replace("{name}", str(name)))
    return {"ok": True, "session": out}


def let(data_dir: Path, kind: str, session_id: str, key: str, guest_id: str, control: bool, remove: bool, actor: str) -> dict[str, Any]:
    """The technician who started the session lets a guest use it, takes that back, or sends them out."""
    lock, cond, store = _store(kind)
    with lock:
        s = store.get(session_id)
        why = refusal(s, key, owner=True)
        if why:
            return why
        found = next((k for k, g in s["guests"].items() if g["id"] == guest_id), None)
        if found:
            guest = s["guests"].pop(found) if remove else s["guests"][found]
            guest["control"] = control and not remove
        cond.notify_all()
    if found:
        _append_audit(data_dir, {"action": f"{kind}_session_guest", "session_id": session_id, "guest": guest["name"], "actor": actor,
                                 "may": "removed" if remove else "control" if control else "watch"})
    return {"ok": True}


def leave(kind: str, session_id: str, key: str) -> bool:
    """True when this was a guest, who is out now: the session goes on."""
    lock, cond, store = _store(kind)
    with lock:
        gone = ((store.get(session_id) or {}).get("guests") or {}).pop(str(key or ""), None)
        cond.notify_all()
    return gone is not None
