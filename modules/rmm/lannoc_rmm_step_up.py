"""Step-up tokens: a short proof that somebody has just confirmed who they are, before a protected action."""
from __future__ import annotations

import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_rmm_store import _append_audit


_STEP_UP_TOKENS: dict[str, dict[str, Any]] = {}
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
