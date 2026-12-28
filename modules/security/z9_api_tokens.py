"""Scoped multi-API token management (/api/v65/api-tokens/*): hashed storage, area/customer scopes, expiry, IP allowlists, rate limits, and audit."""
from __future__ import annotations

import datetime
import hashlib
import hmac
import ipaddress
import os
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from z9_common import now_iso, read_json, write_json

VALID_AREAS = ("read", "map", "power", "scans", "rmm", "flows", "settings", "admin")
SELECTABLE_AREAS = ("map", "power", "scans", "rmm", "flows", "settings")
EXPIRY_WARN_DAYS = 14

_LOCK = threading.RLock()
_RATE_BUCKETS: dict[str, deque[float]] = {}
_LAST_FLUSH_TS: dict[str, float] = {}


def _tokens_path(data_dir: Path) -> Path:
    return data_dir / "api_tokens.json"


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.strip().encode("utf-8")).hexdigest()


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_tokens_path(data_dir), {})
    items = raw.get("tokens") if isinstance(raw, dict) else raw
    return [t for t in (items or []) if isinstance(t, dict) and t.get("id")]


def _save(data_dir: Path, tokens: list[dict[str, Any]]) -> None:
    p = _tokens_path(data_dir)
    write_json(p, {"tokens": tokens})
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _audit(data_dir: Path, actor: str, action: str, token_rec: dict[str, Any], detail: str = "") -> None:
    try:
        from z9_rmm_store import _append_audit
        _append_audit(data_dir, {
            "actor": actor,
            "action": action,
            "token_id": str(token_rec.get("id") or ""),
            "token_name": str(token_rec.get("name") or ""),
            "detail": detail[:240],
        })
    except Exception:
        pass


def _parse_expiry(raw: Any) -> tuple[str, str | None]:
    s = str(raw or "").strip()
    if not s:
        return "", None
    day = s[:10]
    try:
        datetime.date.fromisoformat(day)
    except ValueError:
        return "", f"Invalid expiry date: {s} (use YYYY-MM-DD)."
    return day, None


def _parse_ips(raw: Any) -> tuple[list[str], str | None]:
    if raw is None or raw == "":
        return [], None
    items = raw.split(",") if isinstance(raw, str) else (raw if isinstance(raw, list) else [])
    out: list[str] = []
    for item in items:
        s = str(item or "").strip()
        if not s:
            continue
        try:
            ipaddress.ip_network(s, strict=False)
        except ValueError:
            return [], f"Invalid IP address or CIDR: {s}"
        if s not in out:
            out.append(s)
    return out[:32], None


def _expiry_meta(expires_at: str) -> dict[str, Any]:
    if not expires_at:
        return {"expired": False, "expiring_soon": False, "days_left": None}
    try:
        d = datetime.date.fromisoformat(expires_at[:10])
        days = (d - datetime.date.today()).days
        return {"expired": days < 0, "expiring_soon": 0 <= days <= EXPIRY_WARN_DAYS, "days_left": days}
    except ValueError:
        return {"expired": False, "expiring_soon": False, "days_left": None}


def _public(rec: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in rec.items() if k != "token_hash"}
    out.update(_expiry_meta(str(rec.get("expires_at") or "")))
    return out


def migrate_legacy_api_key(data_dir: Path, key_hash: str, key_prefix: str = "lm_") -> None:
    """Import the legacy single API key from settings.json as the first full-admin token if not already present."""
    kh = str(key_hash or "").strip().lower()
    if not kh:
        return
    with _LOCK:
        tokens = _load(data_dir)
        if any(str(t.get("token_hash") or "").lower() == kh for t in tokens):
            return
        # Replace any previous legacy entry if the legacy key was regenerated
        tokens = [t for t in tokens if t.get("id") != "tok_legacy"]
        tokens.insert(0, {
            "id": "tok_legacy",
            "name": "Legacy Admin API Key",
            "note": "Migrated from the single API key setting",
            "prefix": str(key_prefix or "lm_")[:12],
            "token_hash": kh,
            "read_only": False,
            "areas": ["admin"],
            "customer_ids": [],
            "expires_at": "",
            "allowed_ips": [],
            "rate_limit_rpm": 0,
            "allow_step_up": True,
            "legacy": True,
            "created_at": now_iso(),
            "created_by": "migration",
            "revoked": False,
            "last_used_at": "",
            "last_used_ip": "",
            "last_used_route": "",
        })
        _save(data_dir, tokens)


def remove_legacy_api_key(data_dir: Path) -> None:
    with _LOCK:
        tokens = _load(data_dir)
        nxt = [t for t in tokens if t.get("id") != "tok_legacy"]
        if len(nxt) != len(tokens):
            _save(data_dir, nxt)


def required_area_for(method: str, path: str) -> str:
    """Return the token area required to call (method, path)."""
    m = str(method or "GET").upper()
    p = str(path or "").rstrip("*")
    if m == "GET":
        return "read"
    if p.startswith(("/api/save-topology", "/api/v24/racks", "/api/v40/assets", "/api/v38/ipam", "/api/v42/floorplan", "/api/v26/zones")):
        return "map"
    if p.startswith(("/api/wol", "/api/v1/devices/", "/api/v35/shutdown", "/api/v49/smart-plug", "/api/v24/docker", "/api/v24/proxmox", "/api/v44/poe", "/api/v55/switch")):
        return "power"
    if p.startswith(("/api/scan", "/api/v22/ping", "/api/v27/services/probe", "/api/v29/discover", "/api/v56/rmm-agent/log-alerts/scan")):
        return "scans"
    if p.startswith(("/api/v56/rmm-agent", "/api/v60/warranties", "/api/v62/app-patching", "/api/v63/", "/api/v59/agent-probe")):
        return "rmm"
    if p.startswith(("/api/v40/flows", "/api/v45/flows", "/api/v30/ansible", "/api/v61/green-energy", "/api/v64/git-library")):
        return "flows"
    return "settings"


def list_api_tokens(data_dir: Path, legacy_hash: str = "", legacy_prefix: str = "") -> dict[str, Any]:
    if legacy_hash:
        migrate_legacy_api_key(data_dir, legacy_hash, legacy_prefix)
    with _LOCK:
        tokens = [_public(t) for t in _load(data_dir) if not t.get("revoked")]
    expiring = [t for t in tokens if t.get("expiring_soon") or t.get("expired")]
    return {"ok": True, "tokens": tokens, "count": len(tokens), "expiring_count": len(expiring)}


def create_api_token(
    data_dir: Path,
    payload: dict[str, Any],
    actor: str = "admin",
    caller_is_admin: bool = True,
    caller_areas: set[str] | None = None,
    caller_customers: set[str] | None = None,
) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()[:80]
    if not name:
        return {"ok": False, "error_key": "tokErrName", "error": "Token name is required."}
    note = str(payload.get("note") or "").strip()[:240]
    read_only = bool(payload.get("read_only", False))
    raw_areas = payload.get("areas") if isinstance(payload.get("areas"), list) else []
    areas = ["read"] if read_only else [a for a in dict.fromkeys(str(x or "").strip().lower() for x in raw_areas) if a in VALID_AREAS]
    if not areas:
        areas = ["read"]
        read_only = True
    if not caller_is_admin:
        if "admin" in areas or "settings" in areas:
            return {"ok": False, "error_key": "tokErrCeiling", "error": "You cannot grant administrator or settings rights you do not have."}
        if caller_areas is not None and any(a not in caller_areas and a != "read" for a in areas):
            return {"ok": False, "error_key": "tokErrCeiling", "error": "A token cannot have more rights than the person who created it."}
    allow_step_up = bool(payload.get("allow_step_up", False))
    if allow_step_up and not caller_is_admin:
        return {"ok": False, "error_key": "tokErrCeiling", "error": "Only an administrator can allow a token to bypass fresh confirmation."}

    cust_ids = [str(c or "").strip()[:64] for c in (payload.get("customer_ids") or []) if str(c or "").strip()]
    cust_ids = list(dict.fromkeys(cust_ids))
    if caller_customers is not None:
        if not cust_ids or any(c not in caller_customers for c in cust_ids):
            return {"ok": False, "error_key": "tokErrCeiling", "error": "A token must stay within your own customer scope."}

    expires_at, exp_err = _parse_expiry(payload.get("expires_at"))
    if exp_err:
        return {"ok": False, "error_key": "tokErrExpiry", "error": exp_err}
    allowed_ips, ip_err = _parse_ips(payload.get("allowed_ips"))
    if ip_err:
        return {"ok": False, "error_key": "tokErrIp", "error": ip_err}
    try:
        rpm = max(0, min(10000, int(payload.get("rate_limit_rpm") or 0)))
    except (TypeError, ValueError):
        return {"ok": False, "error_key": "tokErrRate", "error": "Rate limit must be a number (0–10000)."}

    raw_secret = "z9t_" + secrets.token_urlsafe(28)
    rec = {
        "id": "tok_" + secrets.token_hex(6),
        "name": name,
        "note": note,
        "prefix": raw_secret[:12],
        "token_hash": hash_token(raw_secret),
        "read_only": read_only,
        "areas": areas,
        "customer_ids": cust_ids,
        "expires_at": expires_at,
        "allowed_ips": allowed_ips,
        "rate_limit_rpm": rpm,
        "allow_step_up": allow_step_up,
        "legacy": False,
        "created_at": now_iso(),
        "created_by": actor,
        "revoked": False,
        "last_used_at": "",
        "last_used_ip": "",
        "last_used_route": "",
    }
    with _LOCK:
        tokens = _load(data_dir)
        if len([t for t in tokens if not t.get("revoked")]) >= 100:
            return {"ok": False, "error_key": "tokErrLimit", "error": "At most 100 active API tokens are supported."}
        tokens.append(rec)
        _save(data_dir, tokens)
    _audit(data_dir, actor, "api_token_created", rec, f"areas={','.join(areas)} expires={expires_at or 'never'}")
    return {"ok": True, "token": raw_secret, "record": _public(rec)}


def rotate_api_token(data_dir: Path, token_id: str, actor: str = "admin") -> dict[str, Any]:
    tid = str(token_id or "").strip()
    raw_secret = "z9t_" + secrets.token_urlsafe(28)
    with _LOCK:
        tokens = _load(data_dir)
        rec = next((t for t in tokens if t.get("id") == tid and not t.get("revoked")), None)
        if not rec:
            return {"ok": False, "error_key": "epErrGone", "error": "Token not found."}
        rec["token_hash"] = hash_token(raw_secret)
        rec["prefix"] = raw_secret[:12]
        rec["rotated_at"] = now_iso()
        rec["legacy"] = False
        _save(data_dir, tokens)
    _audit(data_dir, actor, "api_token_rotated", rec)
    return {"ok": True, "token": raw_secret, "record": _public(rec)}


def revoke_api_token(data_dir: Path, token_id: str, actor: str = "admin") -> dict[str, Any]:
    tid = str(token_id or "").strip()
    with _LOCK:
        tokens = _load(data_dir)
        rec = next((t for t in tokens if t.get("id") == tid and not t.get("revoked")), None)
        if not rec:
            return {"ok": False, "error_key": "epErrGone", "error": "Token not found."}
        rec["revoked"] = True
        rec["revoked_at"] = now_iso()
        rec["revoked_by"] = actor
        _save(data_dir, tokens)
    _audit(data_dir, actor, "api_token_revoked", rec)
    return {"ok": True, "revoked": tid, "was_legacy": bool(rec.get("legacy") or tid == "tok_legacy")}


def _ip_allowed(client_ip: str, allowed_ips: list[str]) -> bool:
    if not allowed_ips:
        return True
    try:
        addr = ipaddress.ip_address(str(client_ip or "").strip())
    except ValueError:
        return False
    for entry in allowed_ips:
        try:
            if addr in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


def _rate_ok(token_id: str, rpm: int) -> bool:
    if rpm <= 0:
        return True
    now = time.monotonic()
    cutoff = now - 60.0
    with _LOCK:
        dq = _RATE_BUCKETS.setdefault(token_id, deque())
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= rpm:
            return False
        dq.append(now)
        return True


def verify_api_token(
    data_dir: Path,
    raw_token: str | None,
    method: str = "GET",
    path: str = "/",
    client_ip: str = "",
    legacy_hash: str = "",
    legacy_prefix: str = "",
    record_usage: bool = True,
) -> tuple[dict[str, Any] | None, int, dict[str, Any] | None]:
    """Verify a presented API token for (method, path, client_ip).

    Returns:
      - (token_record, 200, None) when valid and permitted
      - (None, 0, None) when no token was presented or token does not match any known API token
      - (None, 401/403/429, error_dict) when a matching token is expired, IP-blocked, rate-limited, or lacks scope.
    """
    raw = str(raw_token or "").strip()
    if not raw:
        return None, 0, None
    if legacy_hash:
        migrate_legacy_api_key(data_dir, legacy_hash, legacy_prefix)
    cand = hash_token(raw)
    matched: dict[str, Any] | None = None
    with _LOCK:
        tokens = _load(data_dir)
        for t in tokens:
            if t.get("revoked"):
                continue
            if t.get("id") == "tok_legacy" and not legacy_hash:
                continue
            th = str(t.get("token_hash") or "").lower()
            if th and hmac.compare_digest(th, cand):
                matched = t
                break
        if matched is None:
            return None, 0, None

        # Expiry check
        exp_meta = _expiry_meta(str(matched.get("expires_at") or ""))
        if exp_meta["expired"]:
            return None, 401, {"ok": False, "error_key": "tokErrExpired", "error": "API token has expired."}

        # IP allowlist check
        if not _ip_allowed(client_ip, matched.get("allowed_ips") or []):
            return None, 403, {"ok": False, "error_key": "tokErrIpDenied", "error": "API token is not allowed from this IP address."}

        # Rate limit check
        if not _rate_ok(str(matched["id"]), int(matched.get("rate_limit_rpm") or 0)):
            return None, 429, {"ok": False, "error_key": "tokErrRateLimit", "error": "API token rate limit exceeded."}

        # Scope / area check
        need = required_area_for(method, path)
        areas = set(matched.get("areas") or [])
        if need != "read":
            if matched.get("read_only") or ("admin" not in areas and need not in areas):
                return None, 403, {
                    "ok": False,
                    "error_key": "tokErrScope",
                    "error": f"API token '{matched.get('name')}' does not have '{need}' permission.",
                }

        # Record last used (throttled disk write every 15s or on route change)
        if record_usage:
            route_lbl = f"{str(method).upper()} {str(path)[:120]}"
            now_m = time.monotonic()
            tid = str(matched["id"])
            route_changed = matched.get("last_used_route") != route_lbl or matched.get("last_used_ip") != str(client_ip or "")
            matched["last_used_at"] = now_iso()
            matched["last_used_ip"] = str(client_ip or "")[:64]
            matched["last_used_route"] = route_lbl
            if route_changed or (now_m - _LAST_FLUSH_TS.get(tid, 0.0) >= 15.0):
                _LAST_FLUSH_TS[tid] = now_m
                _save(data_dir, tokens)
            if need != "read":
                _audit(data_dir, f"API Token: {matched.get('name')}", "api_token_write", matched, route_lbl)

        return _public(matched), 200, None


# --- HTTP routes ---------------------------------------------------------------------------------------------------

def _caller_context(req: Any) -> tuple[bool, bool, str, set[str] | None, set[str] | None]:
    """Returns (allowed, is_admin, actor, allowed_areas, allowed_customers)."""
    if req.is_admin():
        return True, True, req.actor(), None, None
    # Signed-in Business Mode user?
    bm_usr = getattr(req.http, "_bm_user", None)
    if isinstance(bm_usr, dict):
        perms = set(bm_usr.get("permissions") or [])
        areas: set[str] = {"read"}
        if "map:write" in perms:
            areas.add("map")
        if "devices:power" in perms:
            areas.add("power")
        if "settings:write" in perms:
            areas.update({"scans", "flows", "settings", "rmm"})
        if "ansible:run" in perms:
            areas.add("flows")
        from z9_rmm_endpoint_tools import scoped_agent_ids
        from z9_rmm_roles import rmm_group_customer_scope
        cscope = rmm_group_customer_scope(req.data_dir, req.group())
        return True, "settings:write" in perms, req.actor(), areas, (set(cscope) if cscope is not None else None)
    return False, False, "", None, None


def _legacy_key_info(req: Any) -> tuple[str, str]:
    sec = (req.settings().get("security") or {}) if isinstance(req.settings(), dict) else {}
    return str(sec.get("apiKeyHash") or ""), str(sec.get("apiKeyPrefix") or "")


def _route_list(req: Any) -> None:
    ok, is_adm, _, _, _ = _caller_context(req)
    if not ok or not is_adm:
        req.send(403, {"ok": False, "error_key": "tokErrAdmin", "error": "Administrator rights required to manage API tokens."})
        return
    lh, lp = _legacy_key_info(req)
    req.send(200, list_api_tokens(req.data_dir, legacy_hash=lh, legacy_prefix=lp))


def _route_create(req: Any) -> None:
    ok, is_adm, actor, areas, custs = _caller_context(req)
    if not ok:
        req.send(401, {"ok": False, "error_key": "apiKeyErrUnlock", "error": "Sign in first to create API tokens."})
        return
    body = req.body()
    res = create_api_token(req.data_dir, body, actor=actor, caller_is_admin=is_adm, caller_areas=areas, caller_customers=custs)
    req.send_result(res, fail_status=403 if res.get("error_key") == "tokErrCeiling" else 400)


def _route_rotate(req: Any) -> None:
    ok, is_adm, actor, _, _ = _caller_context(req)
    if not ok or not is_adm:
        req.send(403, {"ok": False, "error_key": "tokErrAdmin", "error": "Administrator rights required to rotate API tokens."})
        return
    body = req.body()
    res = rotate_api_token(req.data_dir, str(body.get("id") or ""), actor=actor)
    req.send_result(res)


def _route_revoke(req: Any) -> None:
    ok, is_adm, actor, _, _ = _caller_context(req)
    if not ok or not is_adm:
        req.send(403, {"ok": False, "error_key": "tokErrAdmin", "error": "Administrator rights required to revoke API tokens."})
        return
    body = req.body()
    res = revoke_api_token(req.data_dir, str(body.get("id") or ""), actor=actor)
    if res.get("ok") and res.get("was_legacy"):
        def _clr(cur: dict[str, Any]) -> None:
            sec = dict(cur["security"]) if isinstance(cur.get("security"), dict) else {}
            cur["security"] = {**sec, "apiKeyHash": "", "apiKeyPrefix": ""}
        req.service("update_and_apply_settings")(_clr)
    req.send_result(res)


ROUTES = [
    ("GET",  "/api/v65/api-tokens",        _route_list,   None),
    ("POST", "/api/v65/api-tokens/create", _route_create, None, "settings:write"),
    ("POST", "/api/v65/api-tokens/rotate", _route_rotate, None, "settings:write"),
    ("POST", "/api/v65/api-tokens/revoke", _route_revoke, None, "settings:write"),
]
