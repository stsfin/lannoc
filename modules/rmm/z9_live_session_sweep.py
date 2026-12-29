"""Ends live sessions (Remote Desktop, web terminal, file manager) that nobody is behind any more.

The page ends its session when its window closes. A closed browser, a lost network or an endpoint that is switched off
says nothing, so serve_map calls sweep() once a minute. How a session ended is its status in the session log.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import z9_file_relay
import z9_rd_recording
import z9_rmm_agent as _rmm
import z9_sos

OPERATOR_GONE_SEC = 180  # the page asks for news at least every 25 seconds, a tab in the background once a minute
CONNECT_SEC = 300        # until the helper on the endpoint has answered for the first time
CONSENT_SEC = 900        # until the remote user has answered the question
AGENT_GONE_SEC = 900     # the page starts a new session by itself when the endpoint comes back from a restart
FORGET_SEC = 1800


def _silent_for(s: dict[str, Any], key: str, now: float) -> float:
    return now - float(s.get(key) or s.get("created_ts") or s.get("started_ts") or now)


def _why_over(s: dict[str, Any], now: float) -> str:
    """The status a running session ends with, or "" while it may go on."""
    if _silent_for(s, "operator_seen_ts", now) > OPERATOR_GONE_SEC:
        return "window_closed"
    if s.get("asked_ts") and s.get("status") == "pending_consent":  # the user of another Windows session
        return "no_answer" if now - s["asked_ts"] > CONSENT_SEC else ""
    if s.get("agent_seen_ts"):
        return "connection_lost" if _silent_for(s, "agent_seen_ts", now) > AGENT_GONE_SEC else ""
    age = _silent_for(s, "created_ts", now)
    if s.get("status") == "pending_consent":
        return "no_answer" if age > CONSENT_SEC else ""
    return "not_connected" if age > CONNECT_SEC else ""


def sweep(data_dir: Path, now: float | None = None) -> None:
    now = time.time() if now is None else now
    for lock, store, end in ((_rmm._RD_LOCK, _rmm._RD_SESSIONS, _rmm.stop_rd_session),
                             (_rmm._PTY_LOCK, _rmm._PTY_SESSIONS, _rmm.stop_pty_session)):
        over: list[tuple[str, str, Path]] = []
        with lock:
            for sid, s in list(store.items()):
                if s.get("ended_ts"):
                    if now - s["ended_ts"] > FORGET_SEC:
                        store.pop(sid)
                    continue
                why = _why_over(s, now)
                if why:
                    over.append((sid, why, Path(s.get("data_dir") or data_dir)))
        for sid, why, where in over:
            end(where, sid, actor="server", status=why)
    z9_file_relay.sweep_idle()
    z9_rd_recording.prune(data_dir)
    z9_sos.tick(data_dir)
