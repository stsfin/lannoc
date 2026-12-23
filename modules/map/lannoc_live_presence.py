"""Who has Z9 open right now, and the live event stream that tells browsers about a map saved by someone else
(Business Mode)."""
from __future__ import annotations

import json
import threading
import time
from typing import Any

import business_mode

ONLINE_SECONDS = 45
_LOCK = threading.Lock()
_CLIENTS: dict[str, dict[str, Any]] = {}
_LAST_SAVE: dict[str, Any] = {"pgVersion": 0, "updatedBy": "", "ts": 0.0}


def map_saved(version: int, username: str) -> None:
    """Tells the open browsers that the map in the database has a new version."""
    _LAST_SAVE.update({"pgVersion": version, "updatedBy": username, "ts": time.time()})


def _route_presence(req: Any) -> None:
    cid = req.query("clientId").strip()[:64]
    tab = req.query("tab", "map").strip()[:32]
    usr = business_mode.get_session_user(req.settings(), req.headers.get("X-LanMap-Token")) or {}
    now = time.time()
    with _LOCK:
        if cid:
            _CLIENTS[cid] = {"username": usr.get("username") or "", "displayName": usr.get("displayName") or "", "admin": req.is_admin(), "tab": tab, "lastSeen": now}
        for k in [k for k, v in _CLIENTS.items() if now - v["lastSeen"] > ONLINE_SECONDS]:
            _CLIENTS.pop(k, None)
        users = list(_CLIENTS.values())
    req.send(200, {"ok": True, "count": len(users), "users": users, "lastUpdate": _LAST_SAVE})


def _route_events_stream(req: Any) -> None:
    http = req.http
    http.send_response(200)
    http.send_header("Content-Type", "text/event-stream")
    http.send_header("Cache-Control", "no-cache")
    http.send_header("Connection", "close")  # the end of the stream; the browser connects again
    http.end_headers()

    def event(name: str, data: dict[str, Any]) -> None:
        http.wfile.write(f"event: {name}\ndata: {json.dumps(data)}\n\n".encode("utf-8"))
        http.wfile.flush()

    try:
        last = dict(_LAST_SAVE)  # what was saved between two connections
        event("topology_updated", last)
        for _ in range(18):
            time.sleep(2.5)
            cur = dict(_LAST_SAVE)
            if cur["ts"] > last["ts"]:
                last = cur
                event("topology_updated", cur)
            else:
                event("ping", {"ts": time.time()})
    except Exception:
        pass  # the browser went away


ROUTES = [
    ("GET", "/api/v35/presence", _route_presence, None),
    ("GET", "/api/v35/events", _route_events_stream, None),
]
