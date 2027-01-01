"""How an endpoint proves itself: enrolment tokens, for one endpoint or many, and the sign-in of agents."""
from __future__ import annotations

import hmac
import secrets
import time
from pathlib import Path
from typing import Any

from z9_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _save_state, _sha256_hex, _STATE_LOCK


def create_enrollment_token(
    data_dir: Path,
    label: str = "",
    site: str = "",
    allow_remote_exec: bool = False,
    ttl_sec: int = 900,
    customer_id: str = "",
    device_role: str = "workstation",
    allow_unattended_rd: bool = False,
    multi_use: bool = False,
    max_uses: int = 0,
    unlimited: bool = False,
    group_id: str = "",
) -> dict[str, Any]:
    role = str(device_role or "workstation").strip().lower()
    # A token without expiry is only for images and MDM / Autopilot profiles; it must be a reusable token.
    unlimited = bool(unlimited and multi_use)
    if role not in ("workstation", "server"):
        role = "workstation"
    # Zero-Trust rule: only Server installers may opt in to unattended remote desktop capability
    unattended_ok = bool(allow_unattended_rd) if role == "server" else False
    with _STATE_LOCK:
        st = _load_state(data_dir)
        now = time.time()
        # Prune expired unused tokens
        st["enroll_tokens"] = [t for t in st.get("enroll_tokens", []) if float(t.get("expires_at", 0)) > now]
        cid = str(customer_id or "").strip()[:64]
        cname = ""
        if cid:
            cust = next((c for c in (st.get("customers") or []) if c.get("id") == cid), None)
            if cust:
                cname = str(cust.get("name") or "")[:100]
            else:
                cid = ""
        raw_tok = "lnrmm_enr_" + secrets.token_urlsafe(24)
        rec = {
            "token_hash": _sha256_hex(raw_tok),
            "label": (label or "").strip()[:80],
            "customer_id": cid,
            "customer_name": cname,
            # Asset group the installer was generated for: new agents join it on enrolment.
            "group_id": gid if (gid := str(group_id or "").strip()[:64]) and any(g.get("id") == gid for g in (st.get("asset_groups") or [])) else "",
            "site": (site or "").strip()[:64],
            "device_role": role,
            "allow_remote_exec": bool(allow_remote_exec),
            "allow_unattended_rd": unattended_ok,
            "created_at": _now_iso(),
            # Single-use tokens live up to 24 h; reusable mass-deployment tokens up to 7 days.
            "expires_at": UNLIMITED_TOKEN_EXPIRES_AT if unlimited else now + max(60, min(int(ttl_sec), MASS_TOKEN_MAX_TTL_SEC if multi_use else 86400)),
        }
        if unlimited:
            rec["unlimited"] = True
        # Every token gets an id and hint so it can be listed and revoked (never the token itself).
        rec["token_id"] = "enr_" + secrets.token_hex(5)
        rec["token_hint"] = raw_tok[-4:]
        if multi_use:
            rec.update({
                "multi_use": True,
                "max_uses": max(0, min(int(max_uses or 0), 100000)),
                "uses": 0,
            })
        st["enroll_tokens"].append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "enroll_token_created",
            "label": rec["label"],
            "customer_id": cid,
            "site": rec["site"],
            "device_role": role,
            "allow_remote_exec": rec["allow_remote_exec"],
            "allow_unattended_rd": unattended_ok,
            "multi_use": bool(multi_use),
            "unlimited": unlimited,
        })
        return {
            "ok": True,
            "enroll_token": raw_tok,
            "token": raw_tok,
            "customer_id": cid,
            "customer_name": cname,
            "site": rec["site"],
            "device_role": role,
            "allow_remote_exec": rec["allow_remote_exec"],
            "allow_unattended_rd": unattended_ok,
            "expires_in_sec": int(rec["expires_at"] - now),
            "multi_use": bool(multi_use),
            "unlimited": unlimited,
            "token_id": rec.get("token_id", ""),
        }


def token_allows_remote_exec(data_dir: Path, token: str) -> bool:
    """Whether this enrollment token was created with Remote Exec, for an install link that does not say."""
    if not token:
        return False
    h, now = _sha256_hex(token), time.time()
    with _STATE_LOCK:
        for t in _load_state_ro(data_dir).get("enroll_tokens", []):
            if hmac.compare_digest(str(t.get("token_hash") or ""), h):
                return bool(t.get("allow_remote_exec")) and float(t.get("expires_at", 0)) > now
    return False


MASS_TOKEN_MAX_TTL_SEC = 7 * 86400

# "Never expires" (until revoked): 1 January 2100, so every expiry comparison keeps working.
UNLIMITED_TOKEN_EXPIRES_AT = 4102444800.0


def list_mass_enrollment_tokens(data_dir: Path) -> dict[str, Any]:
    """Active, unused enrollment tokens (reusable and single-use), without the token itself."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        now = time.time()
        out = []
        changed = False
        for t in st.get("enroll_tokens", []):
            if float(t.get("expires_at", 0)) <= now:
                continue
            if not t.get("token_id"):  # created before tokens had ids
                t["token_id"] = "enr_" + secrets.token_hex(5)
                changed = True
            out.append({k: t.get(k) for k in ("token_id", "label", "customer_id", "customer_name", "site", "device_role", "allow_remote_exec", "uses", "max_uses", "created_at", "token_hint")}
                       | {"expires_in_sec": int(float(t.get("expires_at", 0)) - now), "unlimited": bool(t.get("unlimited")), "multi_use": bool(t.get("multi_use"))})
        if changed:
            _save_state(data_dir, st)
    return {"ok": True, "tokens": out}


def revoke_mass_enrollment_token(data_dir: Path, token_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("enroll_tokens", []))
        st["enroll_tokens"] = [t for t in st.get("enroll_tokens", []) if t.get("token_id") != token_id]
        if len(st["enroll_tokens"]) == before:
            return {"ok": False, "error_key": "commonErrGone", "error": "Unknown or expired token"}
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "enroll_token_revoked", "token_id": token_id, "actor": actor})
    return {"ok": True}


def authenticate_rmm_agent(data_dir: Path, bearer_token: str) -> dict[str, Any] | None:
    tok = (bearer_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok:
        return None
    h = _sha256_hex(tok)
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        for ag in st.get("agents", {}).values():
            if not ag.get("revoked") and hmac.compare_digest(str(ag.get("token_hash") or ""), h):
                return dict(ag)
    return None
