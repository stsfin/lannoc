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
        same = next((t for t in tokens if str(t.get("token_hash") or "").lower() == kh), None)
        if same is not None:
            if same.get("id") == "tok_legacy" and same.get("allow_step_up"):  # an earlier build let it skip the confirmation
                same["allow_step_up"] = False
                _save(data_dir, tokens)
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
            "allow_step_up": False,  # nobody has chosen this for the old key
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


# What a token needs for a POST, by the start of the path; the longest one that fits wins. Everything else needs "settings".
_AREA_PREFIXES: dict[str, tuple[str, ...]] = {
    # Who may sign in, and what replaces all data or the program: only a full administrator token, not one for the settings.
    "admin": (
        "/api/v65/api-tokens", "/api/auth/", "/api/v34/business/users", "/api/v34/business/groups", "/api/v34/business/sessions",
        "/api/v34/business/config", "/api/v34/business/migrate", "/api/v35/oidc/config", "/api/v37/security/", "/api/v37/totp/",
        "/api/v60/stepup/", "/api/v62/ca/", "/api/v43/secrets/", "/api/v46/federation/sso", "/api/v53/plugins/",
        "/api/v56/rmm-agent/user-groups", "/api/backups/restore", "/api/backups/offsite-restore", "/api/import-bundle",
        "/api/v26/bundle/import", "/api/v36/git-backup/restore", "/api/v39/update/apply",
    ),
    "map": (
        "/api/save-topology", "/api/v24/racks", "/api/v40/assets", "/api/v38/ipam", "/api/v29/annotations", "/api/v43/risers",
        "/api/v45/cable-book", "/api/cmdb/", "/api/itam/", "/api/noc/saved-views", "/api/images", "/api/v39/lldp/apply", "/api/v42/inbox",
    ),
    "power": (
        "/api/wol", "/api/power-action", "/api/v1/devices/", "/api/v24/wol-automation", "/api/v33/power-cycle", "/api/v41/wol/",
        "/api/v41/boot-seq", "/api/v45/shutdown-seqs", "/api/docker-containers", "/api/noc/proxmox", "/api/v52/switch/port-action",
    ),
    "scans": (
        "/api/quick-scan", "/api/v1/scan", "/api/service-check", "/api/discover-services", "/api/node-metrics", "/api/diagnostics",
        "/api/lldp/discover", "/api/isp-speedtest", "/api/noc/deep-ports", "/api/noc/ups-probe", "/api/noc/vendor-probe",
        "/api/v24/perf/", "/api/v42/path-trace", "/api/v42/speedtest/run", "/api/v45/proxy-routes/probe", "/api/v46/ping-matrix/run",
        "/api/v52/isp-sla/probe", "/api/v55/multi-wan/probe", "/api/v56/tls-radar/scan", "/api/v56/wan-speedtest/run",
        "/api/v62/wan-trace/run", "/api/v86/cve/scan", "/api/security/cis-benchmark/scan", "/api/security/threat-radar/scan",
    ),
    "rmm": (
        "/api/v56/rmm-agent/", "/api/v56/policies/", "/api/v56/maintenance-windows/", "/api/v59/agent-probe/", "/api/v59/agent/",
        "/api/v59/files/", "/api/v59/software/", "/api/v59/macos/", "/api/v59/usb/", "/api/v60/mdm/assign", "/api/v60/warranties/",
        "/api/v62/app-patching/", "/api/v63/golden-templates/", "/api/v63/rmm/", "/api/v65/truenas-hosts/", "/api/proxmox-hosts/", "/api/v82/comstore/",
        "/api/v82/config-compliance/", "/api/v82/patch-", "/api/v86/laps/", "/api/v86/cve/patch",
    ),
    "flows": (
        "/api/v30/ansible", "/api/v41/flows", "/api/v43/flow-webhooks", "/api/v61/green-energy", "/api/v82/flow-blocks/",
        "/api/automation/git-library",
    ),
    "settings": ("/api/itam/options",),
}
_AREA_OF_PREFIX = sorted(((prefix, area) for area, prefixes in _AREA_PREFIXES.items() for prefix in prefixes), key=lambda x: -len(x[0]))


def required_area_for(method: str, path: str) -> str:
    """The token area that (method, path) needs."""
    if str(method or "GET").upper() == "GET" or path == "/api/mcp":  # an AI's questions (z9_mcp_server.py) come as POST, and only read
        return "read"
    p = str(path or "").rstrip("*")
    return next((area for prefix, area in _AREA_OF_PREFIX if p.startswith(prefix)), "settings")


# --- the RMM role of a token ---------------------------------------------------------------------------------------
# Every RMM route asks for the role of the caller. A token that is no full administrator has one of its own, made from its
# areas and customers, so that all those checks hold for it too. z9_rmm_roles looks it up here.

ROLE_PREFIX = "apitok:"


def is_full_admin(tok: dict[str, Any]) -> bool:
    return "admin" in (tok.get("areas") or []) and not tok.get("read_only") and not tok.get("customer_ids")


def sees_admin_details(tok: dict[str, Any]) -> bool:
    """Whether a token counts as an administrator where a page shows more to one: as a user who may change settings does."""
    return is_full_admin(tok) or ("settings" in (tok.get("areas") or []) and not tok.get("read_only") and not tok.get("customer_ids"))


def role_id(tok: dict[str, Any]) -> str:
    return ROLE_PREFIX + str(tok.get("id") or "")


def token_in_use(data_dir: Path, token_id: str) -> dict[str, Any] | None:
    """The token, unless it was revoked or has expired since."""
    with _LOCK:
        rec = next((t for t in _load(data_dir) if t.get("id") == token_id and not t.get("revoked")), None)
    return rec if rec and not _expiry_meta(str(rec.get("expires_at") or ""))["expired"] else None


def token_role(data_dir: Path, group_id: str) -> dict[str, Any] | None:
    """The RMM role behind role_id(), in the shape of a user group; None when the token is gone."""
    from z9_rmm_roles import RMM_PERMISSIONS
    tok = token_in_use(data_dir, group_id[len(ROLE_PREFIX):])
    if tok is None:
        return None
    areas = set() if tok.get("read_only") else set(tok.get("areas") or [])
    perms = {p: bool(areas & {"rmm", "admin"}) for p in RMM_PERMISSIONS}
    perms["rmm_view"] = True
    perms["ansible_adhoc"] = bool(areas & {"flows", "admin"})
    perms["settings_access"] = bool(areas & {"settings", "admin"}) and not tok.get("customer_ids")
    return {"id": group_id, "name": str(tok.get("name") or "API Token"), "permissions": perms, "customer_ids": list(tok.get("customer_ids") or [])}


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
    allow_step_up = bool(payload.get("allow_step_up", False))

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
        was_legacy = tid == "tok_legacy"
        if was_legacy:  # "tok_legacy" is tied to the key in the settings, which would replace the new secret again
            rec.update(id="tok_" + secrets.token_hex(6), legacy=False)
        _save(data_dir, tokens)
    _audit(data_dir, actor, "api_token_rotated", rec)
    return {"ok": True, "token": raw_secret, "record": _public(rec), "was_legacy": was_legacy}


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

def _may_manage(req: Any) -> bool:
    """Tokens are managed by an administrator, or with a token that is one. Answers 403 otherwise."""
    tok = getattr(req.http, "_api_token", None)
    if is_full_admin(tok) if isinstance(tok, dict) else req.is_admin():
        return True
    req.send(403, {"ok": False, "error_key": "tokErrAdmin", "error": "Administrator rights required to manage API tokens."})
    return False


def _own_customers(req: Any) -> set[str] | None:
    """The customers that the caller's own role is limited to: a token must not reach further."""
    from z9_rmm_roles import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    return None if scope is None else set(scope)


def _forget_legacy_key(req: Any) -> None:
    def _clr(cur: dict[str, Any]) -> None:
        sec = dict(cur["security"]) if isinstance(cur.get("security"), dict) else {}
        cur["security"] = {**sec, "apiKeyHash": "", "apiKeyPrefix": ""}
    req.service("update_and_apply_settings")(_clr)
    remove_legacy_api_key(req.data_dir)


def _legacy_key_info(req: Any) -> tuple[str, str]:
    sec = (req.settings().get("security") or {}) if isinstance(req.settings(), dict) else {}
    return str(sec.get("apiKeyHash") or ""), str(sec.get("apiKeyPrefix") or "")


def _route_list(req: Any) -> None:
    if _may_manage(req):
        lh, lp = _legacy_key_info(req)
        req.send(200, list_api_tokens(req.data_dir, legacy_hash=lh, legacy_prefix=lp))


def _route_create(req: Any) -> None:
    if _may_manage(req):
        res = create_api_token(req.data_dir, req.body(), actor=req.actor(), caller_customers=_own_customers(req))
        req.send_result(res, fail_status=403 if res.get("error_key") == "tokErrCeiling" else 400)


def _route_rotate(req: Any) -> None:
    if not _may_manage(req):
        return
    res = rotate_api_token(req.data_dir, str(req.body().get("id") or ""), actor=req.actor())
    if res.get("ok") and res.pop("was_legacy"):
        _forget_legacy_key(req)
    req.send_result(res)


def _route_revoke(req: Any) -> None:
    if not _may_manage(req):
        return
    res = revoke_api_token(req.data_dir, str(req.body().get("id") or ""), actor=req.actor())
    if res.get("ok") and res.get("was_legacy"):
        _forget_legacy_key(req)
    req.send_result(res)


ROUTES = [
    ("GET",  "/api/v65/api-tokens",        _route_list,   None),
    ("POST", "/api/v65/api-tokens/create", _route_create, None, "settings:write"),
    ("POST", "/api/v65/api-tokens/rotate", _route_rotate, None, "settings:write"),
    ("POST", "/api/v65/api-tokens/revoke", _route_revoke, None, "settings:write"),
]
