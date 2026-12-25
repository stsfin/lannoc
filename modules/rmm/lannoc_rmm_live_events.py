"""Live events for open pages: what happens on the endpoints, passed on at once."""
from __future__ import annotations

import threading
from typing import Any

from lannoc_rmm_store import _now_iso


_SSE_LOCK = threading.Lock()
_SSE_COND = threading.Condition(_SSE_LOCK)
_SSE_SEQ: int = 0
_SSE_EVENTS: list[dict[str, Any]] = []


def emit_rmm_event(kind: str, payload: dict[str, Any]) -> int:
    global _SSE_SEQ
    with _SSE_COND:
        _SSE_SEQ += 1
        _SSE_EVENTS.append({"seq": _SSE_SEQ, "kind": str(kind), "data": payload, "ts": _now_iso()})
        if len(_SSE_EVENTS) > 200:
            del _SSE_EVENTS[:-200]
        _SSE_COND.notify_all()
        return _SSE_SEQ


def wait_rmm_events(since_seq: int = 0, timeout_sec: float = 20.0) -> list[dict[str, Any]]:
    with _SSE_COND:
        if since_seq > _SSE_SEQ:  # numbered before the server restarted
            since_seq = 0
        items = [e for e in _SSE_EVENTS if e["seq"] > since_seq]
        if items:
            return items
        _SSE_COND.wait(timeout=max(0.5, min(30.0, float(timeout_sec or 20.0))))
        return [e for e in _SSE_EVENTS if e["seq"] > since_seq]
