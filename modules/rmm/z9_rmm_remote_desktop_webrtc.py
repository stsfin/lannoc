"""Remote Desktop over WebRTC: its switch, the servers that help to connect, and passing the offers and answers on."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from z9_rmm_live_sessions import SESSION_NOT_ACTIVE
from z9_rmm_remote_desktop import _RD_COND, _RD_LOCK, _rd_over, _RD_SESSIONS
from z9_rmm_store import _now_iso


def get_rd_webrtc_config(data_dir: Path) -> dict[str, Any]:
    """WebRTC for Remote Desktop is off unless an admin turns it on: it makes the operator's browser
    contact the STUN servers, which then see its public IP address."""
    try:
        cfg = json.loads((Path(data_dir) / "rd_webrtc.json").read_text(encoding="utf-8"))
        return {"enabled": bool(cfg.get("enabled"))}
    except Exception:
        return {"enabled": False}


def set_rd_webrtc_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cfg = {"enabled": bool((body or {}).get("enabled"))}
    pth = Path(data_dir) / "rd_webrtc.json"
    tmp = pth.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg), encoding="utf-8")
    tmp.replace(pth)
    return cfg


def get_rd_ice_servers(data_dir: Path) -> list[dict[str, Any]]:
    """Phase 31.1: Return ICE servers (STUN/TURN) for WebRTC RD sessions."""
    try:
        sp = Path(data_dir) / "settings.json"
        if sp.exists():
            cfg = json.loads(sp.read_text(encoding="utf-8"))
            custom = cfg.get("rdIceServers") or (cfg.get("rmm") or {}).get("ice_servers")
            if isinstance(custom, list) and custom:
                return custom[:8]
    except Exception:
        pass
    return [{"urls": ["stun:stun.cloudflare.com:3478", "stun:stun.l.google.com:19302"]}]


def rd_rtc_signal(
    data_dir: Path,
    session_id: str,
    role: str,
    body: dict[str, Any],
    agent_id: str = "",
) -> dict[str, Any]:
    """Phase 31.1: Store WebRTC SDP offer/answer, ICE candidates, or fallback state for an active RD session."""
    sid = str(session_id or "").strip()
    r = "agent" if str(role or "").lower() == "agent" else "operator"
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    if not get_rd_webrtc_config(data_dir)["enabled"]:
        return {"ok": False, "disabled": True, "error": "WebRTC is turned off"}
    kind = str(body.get("kind") or "").strip().lower()
    if kind not in ("offer", "answer", "ice", "state"):
        return {"ok": False, "error": "kind must be offer, answer, ice, or state"}
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        if r == "agent" and agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent"}
        if (s.get("recording") or s.get("shared")) and kind != "state":
            return {"ok": False, "disabled": True, "error": "This session is recorded or shared, so its picture comes through the server"}
        if kind == "offer" and r == "operator":
            sdp = str(body.get("sdp") or "")[:65536]
            if not sdp:
                return {"ok": False, "error": "sdp is required"}
            s["rtc_offer"] = {"type": "offer", "sdp": sdp, "ts": _now_iso()}
            s["rtc_state"] = "offering"
            s.setdefault("inputs", []).append({"type": "rtc_offer", "sdp": sdp[:16384]})
        elif kind == "answer" and r == "agent":
            sdp = str(body.get("sdp") or "")[:65536]
            if not sdp:
                return {"ok": False, "error": "sdp is required"}
            s["rtc_answer"] = {"type": "answer", "sdp": sdp, "ts": _now_iso()}
            s["rtc_state"] = "answered"
        elif kind == "ice":
            cand = body.get("candidate")
            if not isinstance(cand, dict) or not cand.get("candidate"):
                return {"ok": False, "error": "candidate object is required"}
            lst_key = "rtc_ice_ag" if r == "agent" else "rtc_ice_op"
            seq_key = "rtc_ice_ag_seq" if r == "agent" else "rtc_ice_op_seq"
            seq = int(s.get(seq_key) or 0) + 1
            s[seq_key] = seq
            arr = s.setdefault(lst_key, [])
            arr.append({"seq": seq, "candidate": cand})
            if len(arr) > 100:
                del arr[:-100]
        elif kind == "state":
            st_val = str(body.get("state") or "").strip().lower()
            if st_val in ("connecting", "connected", "fallback_ws", "failed", "closed"):
                s["rtc_state"] = st_val
                if st_val == "connected":
                    s["transport_mode"] = "webrtc"
                elif st_val in ("fallback_ws", "failed"):
                    s["transport_mode"] = "ws"
        s["updated_ts"] = time.time()
        _RD_COND.notify_all()
        return {"ok": True, "rtc_state": s.get("rtc_state") or "idle", "ice_servers": get_rd_ice_servers(data_dir)}


def rd_rtc_poll(
    data_dir: Path,
    session_id: str,
    role: str,
    since_ice: int = 0,
    agent_id: str = "",
) -> dict[str, Any]:
    """Phase 31.1: Fetch peer SDP + ICE candidates for WebRTC RD negotiation."""
    sid = str(session_id or "").strip()
    r = "agent" if str(role or "").lower() == "agent" else "operator"
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    if not get_rd_webrtc_config(data_dir)["enabled"]:
        return {"ok": False, "disabled": True, "error": "WebRTC is turned off"}
    try:
        since = max(0, int(since_ice or 0))
    except (TypeError, ValueError):
        since = 0
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s:
            return {**SESSION_NOT_ACTIVE, "stop": True}
        if r == "agent" and agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent", "stop": True}
        if s.get("recording") or s.get("shared"):
            return {"ok": False, "disabled": True, "error": "This session is recorded or shared, so its picture comes through the server"}
        peer_ice_key = "rtc_ice_op" if r == "agent" else "rtc_ice_ag"
        peer_ice = [c for c in (s.get(peer_ice_key) or []) if int(c.get("seq") or 0) > since]
        return {
            "ok": True,
            "session_id": sid,
            "rtc_state": s.get("rtc_state") or "idle",
            "transport_mode": s.get("transport_mode") or "ws",
            "offer": s.get("rtc_offer") if r == "agent" else None,
            "answer": s.get("rtc_answer") if r == "operator" else None,
            "ice_candidates": peer_ice,
            "ice_servers": get_rd_ice_servers(data_dir),
            "stop": _rd_over(s),
        }
