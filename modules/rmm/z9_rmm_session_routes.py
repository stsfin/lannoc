"""Z9 Control Center: RMM live session API routes (/api/v56/rmm-agent/rd|pty|fs/*).

Remote Desktop (start, consent, frames by long-poll or WebSocket, input, chat, WebRTC signalling, stop), the web
terminal (start, output by long-poll or WebSocket, input, stop, installing Python on a Mac) and the file manager relay
(start, requests, status, stop), each with the agent's side (sync, signalling, chat). The session state lives in
z9_rmm_agent.py (Remote Desktop, terminal) and z9_file_relay.py (file manager).

Operator routes need a signed-in caller (serve_map checks that before the router), whose role could have started the
session: the session id alone is not enough, because the audit log and the session log show it. Agent routes authenticate the agent's Bearer token here, and the core checks that
the session belongs to that agent.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

import z9_file_relay
import z9_live_guests
import z9_rmm_agent as _rmm
from z9_api_tokens import token_in_use
from z9_rmm_scope_gate import session_allowed, session_refusal

_AGENT_REFUSED = {"ok": False, "error": "Invalid or revoked agent token"}
RIGHTS_EVERY_SEC = 20.0  # how often an open WebSocket checks that its caller is still signed in and still has the role
_SYNC_REFUSED = {"ok": False, "error": "Invalid agent Bearer token", "stop": True}


def _agent(req: Any) -> dict[str, Any] | None:
    return _rmm.authenticate_rmm_agent(req.data_dir, str(req.headers.get("Authorization") or ""))


def _rd_agent(req: Any, session_id: str = "") -> dict[str, Any] | None:
    """Accept either the single-session RD helper token (scoped to session_id) or the agent's own Bearer token."""
    auth = str(req.headers.get("Authorization") or "")
    scoped = _rmm.authenticate_rd_helper(auth, session_id=session_id)
    if scoped:
        return scoped
    return _rmm.authenticate_rmm_agent(req.data_dir, auth)


def _sid(req: Any) -> str:
    return str(req.query("session_id")).strip()


def _since_ice(req: Any) -> int:
    raw = str(req.query("since_ice", "0") or "0").strip()
    return int(raw) if raw.isdigit() else 0


def _step_up(req: Any, body: dict[str, Any], message: str) -> tuple[bool, dict[str, Any] | None]:
    """(go on, step-up token). When step-up is set up and the request has no fresh token, answers 403."""
    if not req.step_up_available():
        return True, None
    stp = req.check_step_up(body)
    if not stp:
        req.send(403, {"ok": False, "step_up_required": True, "error_key": "commonStepUpNeeded", "error": message})
        return False, None
    return True, stp


def _still_refused(req: Any, session: dict[str, Any] | None, permission: str) -> dict[str, Any] | None:
    """session_refusal, asked again: the handler remembers the role of a request, and this one goes on for hours."""
    req.http._rmm_group_cache = None
    tok = getattr(req.http, "_api_token", None)
    if isinstance(tok, dict) and token_in_use(req.data_dir, str(tok.get("id") or "")) is None:
        req.http._api_token, req.http._api_tok_state = None, (None, 0, None)
    return session_refusal(req, session, permission)


def _ws_relay(req: Any, sid: str, first: dict[str, Any], poll: Any, on_message: Any, name: str, session: dict[str, Any] | None,
              permission: str) -> None:
    """Serves one live session over a WebSocket: messages from the browser go to on_message, poll(last) is sent back
    until the session stops, either side closes, or the caller signs out or loses the role."""
    import z9_ws as _ws
    ws = _ws.accept_ws(req.http)
    if ws is None:
        return
    stop_ev = threading.Event()

    def _reader() -> None:
        try:
            while not stop_ev.is_set() and not ws.closed:
                msg = ws.recv_message(timeout=15.0)
                if msg is None:
                    continue
                op, data = msg
                if op == _ws.OP_TEXT and data:
                    try:
                        payload = json.loads(data.decode("utf-8", "replace"))
                        if isinstance(payload, dict):
                            on_message(payload)
                    except Exception:
                        pass
        except _ws.WebSocketClosed:
            pass
        finally:
            stop_ev.set()

    threading.Thread(target=_reader, daemon=True, name=f"{name}-{sid}").start()
    try:
        last = first
        if not ws.send_json(first):
            return
        checked = time.monotonic()
        while not stop_ev.is_set() and not ws.closed:
            if time.monotonic() - checked >= RIGHTS_EVERY_SEC:
                checked = time.monotonic()
                refusal = _still_refused(req, session, permission)
                if refusal:
                    ws.send_json({**refusal, "refused": True})
                    break
            p = poll(last)
            if not p.get("ok"):
                ws.send_json(p)
                break
            last = p
            if not ws.send_json(p):
                break
            if p.get("stop"):
                break
    finally:
        stop_ev.set()
        ws.close()


def _ws_refused(req: Any) -> bool:
    import z9_ws as _ws
    if not _ws.is_ws_upgrade(req.headers):
        req.send(426, {"ok": False, "error": "WebSocket upgrade required"})
        return True
    # A browser lets any page open a WebSocket to any address. The cookie goes along from other names of the same
    # site, so a page there could take part in a session: only this Control Center's own pages may.
    if not req.http._request_origin_allowed():
        req.send(403, {"ok": False, "error": "Cross-origin request refused"})
        return True
    return False


def _in_session(req: Any, session: dict[str, Any] | None, permission: str, key: str, **what: bool) -> bool:
    """Answers and returns False unless the role may have such a session and the key is of somebody in it."""
    if not session_allowed(req, session, permission):
        return False
    why = z9_live_guests.refusal(session, key, **what) if session else None
    if why:
        req.send(403, why)
    return not why


def _rd_ok(req: Any, sid: str, key: str, **what: bool) -> bool:
    return _in_session(req, _rmm._RD_SESSIONS.get(sid), "rmm_remote_desktop", key, **what)


def _pty_ok(req: Any, sid: str, key: str, **what: bool) -> bool:
    return _in_session(req, _rmm._PTY_SESSIONS.get(sid), "rmm_scripting", key, **what)


def _sent(req: Any) -> tuple[str, str]:
    """The session and the key of a POST."""
    body = req.body()
    return str(body.get("session_id") or ""), str(body.get("viewer") or "")


def _asked(req: Any) -> tuple[str, str]:
    return _sid(req), str(req.query("viewer"))


def _join_route(kind: str, permission: str) -> Any:
    def handler(req: Any) -> None:
        """Another technician joins a running session, to watch it."""
        body = req.body()
        sid = str(body.get("session_id") or "")
        store = _rmm._RD_SESSIONS if kind == "rd" else _rmm._PTY_SESSIONS
        if not session_allowed(req, store.get(sid), permission):
            return
        ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on before you join the session.")
        if ok:
            req.send_result(z9_live_guests.join(req.data_dir, kind, sid, req.actor(stp)))
    return handler


def _guest_route(kind: str, may: Any) -> Any:
    def handler(req: Any) -> None:
        """Whoever started the session lets a guest use it, takes that back, or sends them out."""
        body = req.body()
        sid, key = _sent(req)
        if may(req, sid, key, owner=True):
            req.send_result(z9_live_guests.let(req.data_dir, kind, sid, key, str(body.get("guest") or ""), bool(body.get("control")),
                                               bool(body.get("remove")), req.actor()))
    return handler


def _fs_ok(req: Any, sid: str) -> bool:
    return session_allowed(req, z9_file_relay._SESS.get(sid), "rmm_scripting")


# --- Remote Desktop: operator ------------------------------------------------------------------------------------

def _route_rd_ws(req: Any) -> None:
    sid, key = _asked(req)
    if not _rd_ok(req, sid, key):
        return
    if _ws_refused(req):
        return
    init_res = _rmm.rd_operator_poll(sid, since_frame=-1, since_clip=-1, wait=0.0, viewer=key)
    if not init_res.get("ok"):
        req.send(404, init_res)
        return
    seq = {"frame": int(init_res.get("frame_seq") or 0), "clip": int(init_res.get("clip_seq") or 0)}

    def poll(_last: dict[str, Any]) -> dict[str, Any]:
        p = _rmm.rd_operator_poll(sid, since_frame=seq["frame"], since_clip=seq["clip"], wait=8.0, viewer=key)
        if isinstance(p.get("frame_seq"), int):
            seq["frame"] = p["frame_seq"]
        if isinstance(p.get("clip_seq"), int):
            seq["clip"] = p["clip_seq"]
        return p

    def on_message(payload: dict[str, Any]) -> None:
        if payload.get("type") and not z9_live_guests.refusal(_rmm._RD_SESSIONS.get(sid), key, use=True):
            _rmm.rd_operator_input(sid, payload)

    _ws_relay(req, sid, init_res, poll, on_message, "rd-ws-in", _rmm._RD_SESSIONS.get(sid), "rmm_remote_desktop")


def _route_rd_poll(req: Any) -> None:
    sid, key = _asked(req)
    if not _rd_ok(req, sid, key):
        return
    try:
        since = int(req.query("since_frame", "-1") or -1)
        clip = int(req.query("since_clip", "-1") or -1)
        wait = float(req.query("wait", "0") or 0)
    except ValueError:
        since, clip, wait = -1, -1, 0.0
    res = _rmm.rd_operator_poll(sid, since_frame=since, since_clip=clip, wait=wait, viewer=key)
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_webrtc_config(req: Any) -> None:
    req.send(200, {"ok": True, **_rmm.get_rd_webrtc_config(req.data_dir)})


def _route_rd_webrtc_config_save(req: Any) -> None:
    req.send(200, {"ok": True, **_rmm.set_rd_webrtc_config(req.data_dir, req.body())})


def _route_rd_rtc_poll(req: Any) -> None:
    if not _rd_ok(req, *_asked(req), owner=True):
        return
    res = _rmm.rd_rtc_poll(req.data_dir, _sid(req), "operator", since_ice=_since_ice(req))
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_rtc_signal(req: Any) -> None:
    if not _rd_ok(req, *_sent(req), owner=True):
        return
    body = req.body()
    req.send_result(_rmm.rd_rtc_signal(req.data_dir, str(body.get("session_id") or ""), "operator", body))


def _route_rd_chat(req: Any) -> None:
    if not _rd_ok(req, *_asked(req)):
        return
    res = _rmm.rd_get_chat(_sid(req), since_seq=int(req.query("since", "0") or 0))
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_chat_send(req: Any) -> None:
    if not _rd_ok(req, *_sent(req)):
        return
    body = req.body()
    req.send_result(_rmm.rd_send_chat(req.data_dir, str(body.get("session_id") or ""), "tech",
                                      req.actor(), str(body.get("text") or "")))


def _route_rd_consent(req: Any) -> None:
    body = req.body()
    req.send_result(_rmm.set_agent_rd_consent(req.data_dir, str(body.get("agent_id") or ""), bool(body.get("require_consent", True)),
                                              group_id=req.group(), actor=req.actor()), fail_status=403)


def _route_rd_start(req: Any) -> None:
    body = req.body()
    ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on before starting Remote Desktop.")
    if not ok:
        return
    req.send_result(_rmm.start_rd_session(req.data_dir, str(body.get("agent_id") or ""), operator=req.actor(stp),
                                          reason=str(body.get("reason") or ""), group_id=req.group(),
                                          lang=str(body.get("lang") or req.headers.get("Accept-Language") or "en")), fail_status=403)


def _route_rd_input(req: Any) -> None:
    if not _rd_ok(req, *_sent(req), use=True):
        return
    body = req.body()
    req.send_result(_rmm.rd_operator_input(str(body.get("session_id") or ""), body))


def _route_rd_stop(req: Any) -> None:
    """Ends the session, or takes a guest out of it."""
    sid, key = _sent(req)
    if not _rd_ok(req, sid, key):
        return
    req.send(200, {"ok": True, "stopped": False} if z9_live_guests.leave("rd", sid, key) else _rmm.stop_rd_session(req.data_dir, sid, actor=req.actor()))


# --- Remote Desktop: agent ---------------------------------------------------------------------------------------

def _route_rd_agent_sync(req: Any) -> None:
    try:
        body = req.body()
        ag = _rd_agent(req, str(body.get("session_id") or ""))
        if not ag:
            req.send(401, _SYNC_REFUSED)
            return
        req.send_result(_rmm.rd_agent_sync(req.data_dir, str(ag["agent_id"]), body))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc), "stop": True})


def _route_rd_agent_ui(req: Any) -> None:
    """The texts for the user, in the language of their computer."""
    sid = _sid(req)
    if not _rd_agent(req, sid):
        req.send(401, _AGENT_REFUSED)
        return
    res = _rmm.rd_agent_ui(sid, str(req.query("lang"))[:20], other=req.query("other") == "1")
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_rtc_agent_poll(req: Any) -> None:
    sid = _sid(req)
    ag = _rd_agent(req, sid)
    if not ag:
        req.send(401, _AGENT_REFUSED)
        return
    res = _rmm.rd_rtc_poll(req.data_dir, sid, "agent", since_ice=_since_ice(req), agent_id=str(ag.get("agent_id") or ""))
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_rtc_agent_signal(req: Any) -> None:
    body = req.body()
    sid = str(body.get("session_id") or "")
    ag = _rd_agent(req, sid)
    if not ag:
        req.send(401, _AGENT_REFUSED)
        return
    req.send_result(_rmm.rd_rtc_signal(req.data_dir, sid, "agent", body, agent_id=str(ag.get("agent_id") or "")))


def _route_rd_agent_chat(req: Any) -> None:
    sid = _sid(req)
    ag = _rd_agent(req, sid)
    if not ag:
        req.send(401, _AGENT_REFUSED)
        return
    res = _rmm.rd_get_chat(sid, since_seq=int(req.query("since", "0") or 0), agent_id=str(ag.get("agent_id") or ""))
    req.send(200 if res.get("ok") else 404, res)


def _route_rd_agent_chat_send(req: Any) -> None:
    body = req.body()
    sid = str(body.get("session_id") or "")
    ag = _rd_agent(req, sid)
    if not ag:
        req.send(401, _AGENT_REFUSED)
        return
    req.send_result(_rmm.rd_send_chat(req.data_dir, sid, "user",
                                      str(body.get("author") or ag.get("hostname") or "User"), str(body.get("text") or ""),
                                      agent_id=str(ag.get("agent_id") or "")))


# --- web terminal ---------------------------------------------------------------------------------------------

def _route_pty_ws(req: Any) -> None:
    sid, key = _asked(req)
    if not _pty_ok(req, sid, key):
        return
    if _ws_refused(req):
        return
    init_res = _rmm.pty_operator_poll(sid, since_seq=0, wait=0.0, viewer=key)
    if not init_res.get("ok"):
        req.send(404, init_res)
        return
    seq = {"last": int(init_res.get("last_seq") or 0)}

    def poll(_last: dict[str, Any]) -> dict[str, Any]:
        p = _rmm.pty_operator_poll(sid, since_seq=seq["last"], wait=8.0, viewer=key)
        if isinstance(p.get("last_seq"), int):
            seq["last"] = p["last_seq"]
        return p

    def on_message(payload: dict[str, Any]) -> None:
        session = _rmm._PTY_SESSIONS.get(sid)
        if session and not z9_live_guests.refusal(session, key, use=True):
            _rmm.pty_operator_input(sid, str(payload.get("data") or ""), payload.get("resize") if z9_live_guests.is_owner(session, key) else None)

    _ws_relay(req, sid, init_res, poll, on_message, "pty-ws-in", _rmm._PTY_SESSIONS.get(sid), "rmm_scripting")


def _route_pty_poll(req: Any) -> None:
    sid, key = _asked(req)
    if not _pty_ok(req, sid, key):
        return
    try:
        since = int(req.query("since_seq", "0") or 0)
    except ValueError:
        since = 0
    try:
        wait = float(req.query("wait", "0") or 0)
    except ValueError:
        wait = 0.0
    res = _rmm.pty_operator_poll(sid, since_seq=since, wait=wait, viewer=key)
    req.send(200 if res.get("ok") else 404, res)


def _route_pty_start(req: Any) -> None:
    body = req.body()
    ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on before starting an interactive PTY terminal.")
    if not ok:
        return
    req.send_result(_rmm.start_pty_session(req.data_dir, str(body.get("agent_id") or ""), operator=req.actor(stp), group_id=req.group(),
                                           idle_timeout_sec=int(body.get("idle_timeout_sec") or 300), shell=str(body.get("shell") or "")),
                    fail_status=403)


def _route_pty_install_python(req: Any) -> None:
    body = req.body()
    ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on.")
    if not ok:
        return
    req.send_result(_rmm.install_python_on_mac(req.data_dir, str(body.get("agent_id") or ""), operator=req.actor(stp), group_id=req.group()),
                    fail_status=403)


def _route_pty_input(req: Any) -> None:
    sid, key = _sent(req)
    if not _pty_ok(req, sid, key, use=True):
        return
    body, session = req.body(), _rmm._PTY_SESSIONS.get(sid)
    size = body.get("resize") if session and z9_live_guests.is_owner(session, key) else None
    req.send_result(_rmm.pty_operator_input(sid, str(body.get("data") or ""), size))


def _route_pty_stop(req: Any) -> None:
    """Ends the session, or takes a guest out of it."""
    sid, key = _sent(req)
    if not _pty_ok(req, sid, key):
        return
    req.send(200, {"ok": True, "stopped": False} if z9_live_guests.leave("pty", sid, key) else _rmm.stop_pty_session(req.data_dir, sid, actor=req.actor()))


def _sync_route(fn: Any) -> Any:
    """Agent sync of a live session: Bearer token, and any failure tells the agent to stop."""
    def handler(req: Any) -> None:
        try:
            ag = _agent(req)
            if not ag:
                req.send(401, _SYNC_REFUSED)
                return
            req.send_result(fn(req, str(ag["agent_id"]), req.body()))
        except Exception as exc:
            req.send(400, {"ok": False, "error": str(exc), "stop": True})
    return handler


# --- file manager ---------------------------------------------------------------------------------------------

def _route_fs_status(req: Any) -> None:
    if not _fs_ok(req, str(req.query("session_id"))):
        return
    req.send(200, z9_file_relay.session_info(str(req.query("session_id"))))


def _route_fs_start(req: Any) -> None:
    body = req.body()
    ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on before opening the file manager.")
    if not ok:
        return
    req.send_result(z9_file_relay.start_session(req.data_dir, str(body.get("agent_id") or ""), req.actor(stp), req.group()),
                    fail_status=403)


def _route_fs_request(req: Any) -> None:
    if not _fs_ok(req, str(req.body().get("session_id") or "")):
        return
    body = req.body()
    req.send(200, z9_file_relay.request(str(body.get("session_id") or ""), str(body.get("op") or ""), body))


def _route_fs_stop(req: Any) -> None:
    if not _fs_ok(req, str(req.body().get("session_id") or "")):
        return
    req.send(200, z9_file_relay.stop_session(str(req.body().get("session_id") or "")))


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("GET", _R + "rd/ws", _route_rd_ws, "remote_desktop"),
    ("GET", _R + "rd/poll", _route_rd_poll, "remote_desktop"),
    ("GET", _R + "rd/webrtc-config", _route_rd_webrtc_config, "remote_desktop"),
    ("GET", _R + "rd/rtc/signal", _route_rd_rtc_poll, "remote_desktop"),
    ("GET", _R + "rd/rtc/agent-signal", _route_rd_rtc_agent_poll, "remote_desktop"),
    ("GET", _R + "rd/chat", _route_rd_chat, "remote_desktop"),
    ("GET", _R + "rd/agent-chat", _route_rd_agent_chat, "remote_desktop"),
    ("POST", _R + "rd/webrtc-config", _route_rd_webrtc_config_save, "remote_desktop"),
    ("POST", _R + "rd/rtc/signal", _route_rd_rtc_signal, "remote_desktop"),
    ("POST", _R + "rd/rtc/agent-signal", _route_rd_rtc_agent_signal, "remote_desktop"),
    ("POST", _R + "rd/chat", _route_rd_chat_send, "remote_desktop"),
    ("POST", _R + "rd/agent-chat", _route_rd_agent_chat_send, "remote_desktop"),
    ("POST", _R + "rd/consent", _route_rd_consent, "remote_desktop"),
    ("POST", _R + "rd/start", _route_rd_start, "remote_desktop"),
    ("POST", _R + "rd/input", _route_rd_input, "remote_desktop"),
    ("POST", _R + "rd/stop", _route_rd_stop, "remote_desktop"),
    ("POST", _R + "rd/join", _join_route("rd", "rmm_remote_desktop"), "remote_desktop"),
    ("POST", _R + "rd/guest", _guest_route("rd", _rd_ok), "remote_desktop"),
    ("GET", _R + "rd/agent-ui", _route_rd_agent_ui, "remote_desktop"),
    ("POST", _R + "rd/agent-sync", _route_rd_agent_sync, "remote_desktop"),
    ("GET", _R + "pty/ws", _route_pty_ws, "rmm"),
    ("GET", _R + "pty/poll", _route_pty_poll, "rmm"),
    ("POST", _R + "pty/start", _route_pty_start, "rmm"),
    ("POST", _R + "pty/install-python", _route_pty_install_python, "rmm"),
    ("POST", _R + "pty/input", _route_pty_input, "rmm"),
    ("POST", _R + "pty/stop", _route_pty_stop, "rmm"),
    ("POST", _R + "pty/join", _join_route("pty", "rmm_scripting"), "rmm"),
    ("POST", _R + "pty/guest", _guest_route("pty", _pty_ok), "rmm"),
    ("POST", _R + "pty/agent-sync", _sync_route(lambda req, aid, body: _rmm.pty_agent_sync(req.data_dir, aid, body)), "rmm"),
    ("GET", _R + "fs/status", _route_fs_status, "rmm"),
    ("POST", _R + "fs/start", _route_fs_start, "rmm"),
    ("POST", _R + "fs/request", _route_fs_request, "rmm"),
    ("POST", _R + "fs/stop", _route_fs_stop, "rmm"),
    ("POST", _R + "fs/agent-sync", _sync_route(lambda req, aid, body: z9_file_relay.agent_sync(aid, body)), "rmm"),
]
