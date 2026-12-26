"""Step-up tokens: a short proof that somebody has just confirmed who they are, before a protected action."""
from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_rmm_store import _append_audit


_STEP_UP_TOKENS: dict[str, dict[str, Any]] = {}
_PUSH_REQUESTS: dict[str, dict[str, Any]] = {}
_STEP_UP_LOCK = threading.Lock()


def issue_step_up_token(data_dir: Path, operator: str = "admin", group_id: str = "ugrp_admins", ttl_sec: int = 300,
                        user: str = "Admin PIN") -> dict[str, Any]:
    """user: who is signed in, as req.actor() names them ("Admin PIN" without a user account). Only they can use the token.
    operator is for the logs and can be the name of a passkey."""
    now = time.time()
    tok = "lnstp_" + secrets.token_urlsafe(24)
    exp = now + max(30, min(int(ttl_sec or 300), 1800))
    with _STEP_UP_LOCK:
        for k in [k for k, v in _STEP_UP_TOKENS.items() if float(v.get("expires_at", 0)) < now]:
            _STEP_UP_TOKENS.pop(k, None)
        _STEP_UP_TOKENS[tok] = {
            "user": user,
            "operator": (operator or "admin")[:64],
            "group_id": (group_id or "ugrp_admins")[:64],
            "expires_at": exp,
        }
    _append_audit(data_dir, {"action": "rmm_step_up_verified", "operator": operator, "group_id": group_id})
    return {"ok": True, "step_up_token": tok, "expires_in_sec": int(exp - now)}


def verify_step_up_token(token: str, user: str) -> dict[str, Any] | None:
    """The token's record, or None when it is unknown, expired, or was given to somebody else than user."""
    tok = str(token or "").strip()
    if not tok:
        return None
    now = time.time()
    with _STEP_UP_LOCK:
        rec = _STEP_UP_TOKENS.get(tok)
        if not rec or float(rec.get("expires_at", 0)) < now:
            _STEP_UP_TOKENS.pop(tok, None)
            return None
        return dict(rec) if rec["user"] == user else None


def create_push_step_up(data_dir: Path, user: str, group_id: str = "ugrp_admins", action_label: str = "") -> dict[str, Any]:
    """Start a phone Web Push step-up confirmation request (valid 120s, single-use)."""
    now = time.time()
    req_id = "stp_" + secrets.token_urlsafe(12)
    rec = {
        "id": req_id,
        "user": str(user or "Admin PIN"),
        "group_id": str(group_id or "ugrp_admins")[:64],
        "action_label": str(action_label or "Protected action")[:160],
        "status": "pending",
        "result": None,
        "expires_at": now + 120,
    }
    with _STEP_UP_LOCK:
        for k in [k for k, v in _PUSH_REQUESTS.items() if float(v.get("expires_at", 0)) < now]:
            _PUSH_REQUESTS.pop(k, None)
        _PUSH_REQUESTS[req_id] = rec
    from lannoc_webpush import notify_step_up_request
    sent = notify_step_up_request(data_dir, rec)
    return {"ok": True, "request_id": req_id, "expires_in_sec": 120, "sent": sent.get("sent", 0), "failed": sent.get("failed", 0)}


def answer_push_step_up(data_dir: Path, req_id: str, decision: str, approver_actor: str = "Admin PIN") -> dict[str, Any]:
    """Record Approve/Deny from a signed phone Web Push notification."""
    if decision not in ("approve", "deny"):
        return {"ok": False, "error": "Invalid decision"}
    now = time.time()
    with _STEP_UP_LOCK:
        rec = _PUSH_REQUESTS.get(str(req_id or "").strip())
        if not rec or float(rec.get("expires_at", 0)) < now:
            _PUSH_REQUESTS.pop(str(req_id or "").strip(), None)
            return {"ok": False, "error": "Step-up request expired or unknown"}
        if rec["user"] != approver_actor:
            return {"ok": False, "error": "Only the person who asked can confirm this"}
        if rec["status"] != "pending":
            return {"ok": False, "error": f"Step-up request already {rec['status']}"}
        if decision == "deny":
            rec["status"] = "denied"
            _append_audit(data_dir, {"action": "rmm_step_up_push_denied", "operator": approver_actor, "target": rec["action_label"]})
            return {"ok": True, "status": "denied"}
        user, gid, label = rec["user"], rec["group_id"], rec["action_label"]
        rec["status"] = "answering"  # not "approved" before there is a token: the page asks every second
    tok = issue_step_up_token(data_dir, operator=f"Push:{approver_actor}", group_id=gid, user=user)
    with _STEP_UP_LOCK:
        if req_id in _PUSH_REQUESTS:
            _PUSH_REQUESTS[req_id].update({"status": "approved", "result": tok})
    _append_audit(data_dir, {"action": "rmm_step_up_push_approved", "operator": approver_actor, "target": label})
    return {"ok": True, "status": "approved"}


def poll_push_step_up(req_id: str, user: str) -> dict[str, Any]:
    """Return status (and consume token once approved) for the user who initiated the push step-up."""
    now = time.time()
    rid = str(req_id or "").strip()
    with _STEP_UP_LOCK:
        rec = _PUSH_REQUESTS.get(rid)
        if not rec or rec["user"] != user:
            return {"ok": True, "status": "expired", "pending": False, "result": None}
        if float(rec.get("expires_at", 0)) < now and rec["status"] == "pending":
            _PUSH_REQUESTS.pop(rid, None)
            return {"ok": True, "status": "expired", "pending": False, "result": None}
        st = rec["status"]
        if st in ("pending", "answering"):
            return {"ok": True, "status": "pending", "pending": True, "result": None}
        result = rec.get("result")
        _PUSH_REQUESTS.pop(rid, None)
        return {"ok": True, "status": st, "pending": False, "result": result}
