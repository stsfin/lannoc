#!/usr/bin/env python3
"""Z9 Control Center — Cross-Platform Native Rust RMM Agent Control Plane.

Implements the Zero-Trust outbound-only RMM agent model:
- Short-lived, single-use enrollment tokens (TTL default 15 min)
- Unique per-agent Bearer token + per-agent HMAC-SHA256 command signing key
- Instant 1-click server-side agent revocation
- Default least-privilege mode: read_only_telemetry (zero remote execution unless opted in)
- Signed, anti-replay (<= 60s TTL + nonce) Bash/PowerShell remote command dispatch
- Reusable Bash & PowerShell remediation script library (8 built-in + custom scripts)
- Immutable JSONL audit log (rmm_audit.jsonl)
- Linux systemd 1-line installer & Windows GPO/Intune silent installer generators
"""
from __future__ import annotations

import datetime
import functools
import hashlib
import hmac
import json
import math
import pickle
import re
import secrets
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

import lannoc_rmm_event_log as _event_log
import lannoc_session_log as _slog
from lannoc_rmm_intel import _OS_EOL_RULES, evaluate_os_eol, record_disk_trend_and_forecast  # noqa: F401
from lannoc_rmm_scripts import BUILTIN_RMM_SCRIPTS

from lannoc_common import KeyedError, load_json, write_json

try:
    from re import _parser as _re_parser  # type: ignore[attr-defined]
except ImportError:  # Python before 3.11
    import sre_parse as _re_parser  # type: ignore[no-redef]

_STATE_LOCK = threading.RLock()
# Automatic scans on endpoints with remote exec on (queued at check-in when due).
AUTO_UPDATE_SCAN_SEC = 4 * 3600      # available OS / app updates
AUTO_INVENTORY_SCAN_SEC = 8 * 3600   # installed software, disk health, encryption, OS build
MAX_COMMAND_TTL_SEC = 60
ONLINE_GRACE_SEC = 180


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha256_hex(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_agents.json"


def _audit_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_audit.jsonl"


_TRAY_PALETTES: dict[str, dict[str, str]] = {
    "midnight": {"bg_color": "#0f172a", "card_color": "#1e293b", "accent_color": "#38bdf8", "text_color": "#f8fafc"},
    "arctic": {"bg_color": "#f8fafc", "card_color": "#ffffff", "accent_color": "#2563eb", "text_color": "#0f172a"},
    "emerald": {"bg_color": "#06201a", "card_color": "#0b3329", "accent_color": "#10b981", "text_color": "#ecfdf5"},
    "amber": {"bg_color": "#1c1409", "card_color": "#2e2110", "accent_color": "#f59e0b", "text_color": "#fffbeb"},
}


def _default_tray_theme() -> dict[str, Any]:
    return {
        "brand_name": "Z9 Control Center",
        "subtitle": "Managed Endpoint & Helpdesk",
        "palette": "midnight",
        "bg_color": "#0f172a",
        "card_color": "#1e293b",
        "accent_color": "#38bdf8",
        "text_color": "#f8fafc",
        "logo_url": "",
        "show_copy_ip": True,
        "show_support": True,
        "show_netcheck": True,
        "show_reboot_banner": True,
        "custom_links": [],
    }


def _sanitize_hex_color(val: Any, fallback: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.lower()
    return fallback


def _sanitize_tray_theme(raw: Any) -> dict[str, Any]:
    base = _default_tray_theme()
    if not isinstance(raw, dict):
        return base
    pal = str(raw.get("palette") or base["palette"]).strip().lower()
    if pal not in ("midnight", "arctic", "emerald", "amber", "custom"):
        pal = "midnight"
    base["palette"] = pal
    pal_defaults = _TRAY_PALETTES.get(pal, _TRAY_PALETTES["midnight"])
    base["brand_name"] = str(raw.get("brand_name") or base["brand_name"]).strip()[:64] or base["brand_name"]
    base["subtitle"] = str(raw.get("subtitle") or base["subtitle"]).strip()[:96]
    base["bg_color"] = _sanitize_hex_color(raw.get("bg_color"), pal_defaults["bg_color"])
    base["card_color"] = _sanitize_hex_color(raw.get("card_color"), pal_defaults["card_color"])
    base["accent_color"] = _sanitize_hex_color(raw.get("accent_color"), pal_defaults["accent_color"])
    base["text_color"] = _sanitize_hex_color(raw.get("text_color"), pal_defaults["text_color"])
    logo = str(raw.get("logo_url") or "").strip()[:512]
    if logo and not re.match(r"^(https?://|data:image/(png|jpeg|svg\+xml|webp);base64,)", logo, re.I):
        logo = ""
    base["logo_url"] = logo
    for k in ("show_copy_ip", "show_support", "show_netcheck", "show_reboot_banner"):
        if k in raw:
            base[k] = bool(raw.get(k))
    links_in = raw.get("custom_links")
    links_out: list[dict[str, str]] = []
    if isinstance(links_in, list):
        for item in links_in[:8]:
            if not isinstance(item, dict):
                continue
            lbl = str(item.get("label") or "").strip()[:48]
            url = str(item.get("url") or "").strip()[:512]
            if lbl and re.match(r"^(https?://|mailto:)", url, re.I):
                links_out.append({"label": lbl, "url": url})
    base["custom_links"] = links_out
    return base


def _default_update_policy() -> dict[str, Any]:
    return {
        "enabled": True,
        "target_version": "",
        "repo": "stsfin/lannoc",
        "last_checked_at": "",
        "win_show_tray_icon": True,
        "win_tray_icon_path": r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico",
        "win_tray_theme": _default_tray_theme(),
        "win_uninstall_pin_hash": "",
        "win_uninstall_pin_set": False,
        "binaries": {
            "linux-x86_64": {"url": "", "sha256": ""},
            "linux-aarch64": {"url": "", "sha256": ""},
            "windows-x86_64": {"url": "", "sha256": ""},
            "windows-aarch64": {"url": "", "sha256": ""},
        },
    }


_STATE_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}


def _base_state() -> dict[str, Any]:
    return {
        "enroll_tokens": [],
        "agents": {},
        "commands": {},
        "custom_scripts": [],
        "asset_groups": [],
        "schedules": [],
        "auto_update": _default_update_policy(),
    }


def _load_state_ro(data_dir: Path) -> dict[str, Any]:
    """Read-only cached loader for rmm_agents.json (must be called under _STATE_LOCK).

    Keyed by (path, mtime_ns, size) so any write — internal or external — invalidates it.
    Callers MUST NOT mutate the returned dict; use _load_state() for write paths. What a caller hands out goes
    through _private_copy(), so nobody outside can change what later reads see.
    """
    p = _state_path(data_dir)
    key = str(p)
    try:
        st_stat = p.stat()
        sig = (st_stat.st_mtime_ns, st_stat.st_size)
    except FileNotFoundError:
        _STATE_CACHE.pop(key, None)
        return _base_state()
    cached = _STATE_CACHE.get(key)
    if cached is not None and cached[0] == sig[0] and cached[1] == sig[1]:
        return cached[2]
    base = _base_state()
    base.update(load_json(p, {}, dict))
    if not isinstance(base.get("auto_update"), dict):
        base["auto_update"] = _default_update_policy()
    _STATE_CACHE[key] = (sig[0], sig[1], base)
    return base


def _private_copy(value: Any) -> Any:
    """A deep copy of plain JSON-like data from the cached state (pickle: several times faster than copy.deepcopy)."""
    return pickle.loads(pickle.dumps(value, pickle.HIGHEST_PROTOCOL))


def _load_state(data_dir: Path) -> dict[str, Any]:
    """The RMM data, to change and save. Raises a KeyedError while the file cannot be opened: without its endpoints every agent
    would count as revoked."""
    base = _base_state()
    base.update(load_json(_state_path(data_dir), {}, dict))
    if not isinstance(base.get("auto_update"), dict):
        base["auto_update"] = _default_update_policy()
    return base


def _save_state(data_dir: Path, state: dict[str, Any]) -> None:
    p = _state_path(data_dir)
    write_json(p, state, compact=True)
    # Not cached here: the caller goes on using its dict, and agents save far more often than anyone reads.
    # The next read parses the file once and caches exactly what is on disk.
    _STATE_CACHE.pop(str(p), None)


def keep_spare_copy(data_dir: Path) -> bool:
    """Once a day a copy of the RMM file, rmm_agents.spare.json, to go back to by hand. Never of an empty one: that may be
    what is left after the file was damaged."""
    spare = Path(data_dir) / "rmm_agents.spare.json"
    if spare.exists() and time.time() - spare.stat().st_mtime < 86400:
        return False
    with _STATE_LOCK:
        state = _load_state_ro(data_dir)
        if not state.get("agents"):
            return False
        write_json(spare, state, compact=True)
    return True


def _append_audit(data_dir: Path, event: dict[str, Any]) -> None:
    ap = _audit_path(data_dir)
    ap.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": _now_iso(), **event}
    with ap.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _alert_i18n(title_key: str, title_params: dict[str, Any], message_key: str = "", message_params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Translation keys for an alert. `title` / `message` stay English for e-mail, webhooks and the API;
    the console shows ui.<key> from the viewer's language pack with {name} placeholders filled from the params."""
    out: dict[str, Any] = {"title_key": title_key, "title_params": dict(title_params or {})}
    if message_key:
        out["message_key"] = message_key
        out["message_params"] = dict(message_params or {})
    return out


def sign_command_payload(signing_key: str, cmd_body: dict[str, Any]) -> str:
    """Compute canonical HMAC-SHA256 hex signature for a command payload."""
    # Must be byte-identical to the agent's serde_json::to_string(), which writes non-ASCII as raw
    # UTF-8. Python's default ensure_ascii=True would emit "ä" instead, so every script with
    # non-ASCII text (e.g. Finnish comments, "ä"/"ö" in paths) failed verification. ASCII-only
    # payloads serialize identically either way, so existing signatures are unaffected.
    canonical = json.dumps(cmd_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(signing_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def _attach_ed25519_sig(data_dir: Path, payload: dict[str, Any], env: dict[str, Any]) -> dict[str, Any]:
    """Attach asymmetric Ed25519 signature alongside HMAC-SHA256 for zero-trust verification."""
    try:
        from lannoc_ed25519 import sign_canonical_json_ed25519
        ed_sig, _ = sign_canonical_json_ed25519(data_dir, payload)
        env["ed25519_sig"] = ed_sig
        env["alg"] = "Ed25519+HMAC-SHA256"
    except Exception:
        pass
    return env


def _server_ed25519_pubkey(data_dir: Path) -> str:
    try:
        from lannoc_ed25519 import get_or_create_ed25519_keypair
        return get_or_create_ed25519_keypair(data_dir)["public_hex"]
    except Exception:
        return ""


def verify_command_signature(signing_key: str, cmd_body: dict[str, Any], signature: str, now_ts: float | None = None) -> tuple[bool, str]:
    """Verify HMAC-SHA256 signature and anti-replay TTL (<= 60s)."""
    now = float(now_ts if now_ts is not None else time.time())
    exp = float(cmd_body.get("expires_at") or 0)
    iss = float(cmd_body.get("issued_at") or 0)
    if exp < now:
        return False, "Command expired (anti-replay window exceeded)"
    if (exp - iss) > (MAX_COMMAND_TTL_SEC + 5):
        return False, "Command TTL exceeds maximum 60s anti-replay window"
    expected = sign_command_payload(signing_key, cmd_body)
    if not hmac.compare_digest(expected, str(signature or "")):
        return False, "Invalid HMAC-SHA256 command signature"
    return True, ""


# ---------------------------------------------------------------------------
# Enrollment & Registration
# ---------------------------------------------------------------------------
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


MASS_TOKEN_MAX_TTL_SEC = 7 * 86400
# "Never expires" (until revoked): 1 January 2100, so every expiry comparison keeps working.
UNLIMITED_TOKEN_EXPIRES_AT = 4102444800.0


def enrollment_token_valid(data_dir: Path, raw_token: str) -> bool:
    """Whether a device could enrol with this token now. Does not use it up."""
    tok_hash, now = _sha256_hex(str(raw_token or "").strip()), time.time()
    with _STATE_LOCK:
        return any(t.get("token_hash") == tok_hash and float(t.get("expires_at", 0)) >= now
                   and not (t.get("max_uses") and int(t.get("uses") or 0) >= int(t["max_uses"]))
                   for t in _load_state_ro(data_dir).get("enroll_tokens", []))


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
            return {"ok": False, "error_key": "v63ErrGone", "error": "Unknown or expired token"}
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "enroll_token_revoked", "token_id": token_id, "actor": actor})
    return {"ok": True}


def register_rmm_agent(data_dir: Path, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    enroll_tok = str(body.get("enroll_token") or "").strip()
    if not enroll_tok:
        return {"ok": False, "error": "Missing enroll_token"}

    tok_hash = _sha256_hex(enroll_tok)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        now = time.time()
        matched = None
        remaining = []
        for t in st.get("enroll_tokens", []):
            if t.get("token_hash") == tok_hash and float(t.get("expires_at", 0)) >= now and matched is None:
                matched = t
            elif float(t.get("expires_at", 0)) >= now:
                remaining.append(t)
        if matched is None:
            return {"ok": False, "error": "Invalid or expired enrollment token"}
        if matched.get("multi_use"):
            # Reusable mass-deployment token: stays valid until it expires, is revoked or hits max_uses.
            if matched.get("max_uses") and int(matched.get("uses") or 0) >= int(matched["max_uses"]):
                return {"ok": False, "error": "Enrollment token has reached its device limit"}
            matched["uses"] = int(matched.get("uses") or 0) + 1
            remaining.append(matched)

        # Single-use tokens are consumed here
        st["enroll_tokens"] = remaining
        agent_id = "agt_" + secrets.token_hex(8)
        agent_token = "lnrmm_agt_" + secrets.token_urlsafe(32)
        signing_key = secrets.token_hex(32)

        hostname = str(body.get("hostname") or matched.get("label") or f"host-{agent_id[-4:]}").strip()[:120]
        os_name = str(body.get("os") or "linux").strip().lower()[:32]
        arch = str(body.get("arch") or "x86_64").strip().lower()[:32]
        # Remote execution is only enabled if BOTH enrollment token AND agent explicitly opt in
        agent_exec_optin = bool(body.get("allow_remote_exec", False))
        remote_exec_enabled = bool(matched.get("allow_remote_exec")) and agent_exec_optin

        device_role = str(matched.get("device_role") or "workstation").strip().lower()
        if device_role not in ("workstation", "server"):
            device_role = "workstation"
        allow_unattended_rd = bool(matched.get("allow_unattended_rd", False)) if device_role == "server" else False

        agent_rec = {
            "agent_id": agent_id,
            "hostname": hostname,
            "customer_id": str(matched.get("customer_id") or "").strip()[:64],
            "customer_name": str(matched.get("customer_name") or "").strip()[:100],
            "site": str(body.get("site") or matched.get("site") or "").strip()[:64],
            "device_role": device_role,
            "os": os_name,
            "os_version": str(body.get("os_version") or "").strip()[:120],
            "arch": arch,
            "agent_version": str(body.get("agent_version") or "1.0.0-rust").strip()[:32],
            "ip": str(body.get("ip") or source_ip or "").strip()[:64],
            "serial": str(body.get("serial") or "").strip()[:120],
            "manufacturer": str(body.get("manufacturer") or "").strip()[:120],
            "model": str(body.get("model") or "").strip()[:120],
            "form_factor": str(body.get("form_factor") or "").strip()[:40],
            "token_hash": _sha256_hex(agent_token),
            "signing_key": signing_key,
            "revoked": False,
            "capabilities": {
                "read_only_telemetry": True,
                "remote_exec": remote_exec_enabled,
                "allow_unattended_rd": allow_unattended_rd,
            },
            "rd_require_consent": True,
            "disk_config": {
                "win_drives": [],
                "extra_mounts": [],
                "exclude_mounts": [],
            },
            "custom_fields": {},
            "alerts": [],
            "artifacts": [],
            "activity_log": [],
            "blocked_updates": [],
            "onboarded_rules": [],
            "registered_at": _now_iso(),
            "enrolled_via": str(matched.get("token_id") or "single-use token"),
            "last_seen_ts": now,
            "last_seen": _now_iso(),
            "telemetry": {},
        }
        st.setdefault("agents", {})[agent_id] = agent_rec
        tok_gid = str(matched.get("group_id") or "")
        if tok_gid:
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == tok_gid), None)
            if grp is not None and agent_id not in (grp.get("agent_ids") or []):
                grp.setdefault("agent_ids", []).append(agent_id)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_registered",
            "agent_id": agent_id,
            "hostname": hostname,
            "customer_id": agent_rec["customer_id"],
            "site": agent_rec["site"],
            "device_role": device_role,
            "os": os_name,
            "arch": arch,
            "remote_exec": remote_exec_enabled,
            "source_ip": source_ip,
        })

    # Fire any matching Agent Onboarding Automations outside _STATE_LOCK
    onboard_res = run_onboarding_automations_for_agent(data_dir, agent_id)
    # First scan of every new endpoint: installed software, disks and encryption status, so the inventory is
    # filled in right away. Recovery keys are not escrowed here; that stays a deliberate admin action.
    if remote_exec_enabled and os_kind(os_name) in ("windows", "linux", "macos"):
        try:
            collect_agent_inventory_and_health(data_dir, agent_id, actor="onboarding", escrow_recovery_key=False,
                                               script_name="[Onboarding] Scan software inventory")
        except Exception:
            pass
    return {
        "ok": True,
        "agent_id": agent_id,
        "agent_token": agent_token,
        "signing_key": signing_key,
        "ed25519_pubkey": _server_ed25519_pubkey(data_dir),
        "capabilities": agent_rec["capabilities"],
        "device_role": device_role,
        "onboarded_count": int(onboard_res.get("dispatched_count") or 0),
        "poll_interval_sec": 30,
    }


def authenticate_rmm_agent(data_dir: Path, bearer_token: str) -> dict[str, Any] | None:
    tok = (bearer_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok:
        return None
    h = _sha256_hex(tok)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for ag in st.get("agents", {}).values():
            if not ag.get("revoked") and hmac.compare_digest(str(ag.get("token_hash") or ""), h):
                return ag
    return None


_SERVICE_ACCOUNT_EXACT = {
    "defaultaccount", "wdagutilityaccount", "wsiaccount", "system", "local service",
    "network service", "anonymous logon", "iusr", "iwam", "aspnet",
    "sqldebugger", "sshd", "inteltelemetryagent", "defaultapppool",
    "iis_iusrs", "nobody", "daemon",
}
_SERVICE_ACCOUNT_PREFIXES = (
    "dwm-", "umfd-", "iusr_", "iwam_", "nt authority\\", "nt service\\",
    "font driver host\\", "window manager\\", "healthmailbox", "sm_",
    "mssql", "sql", "sshd_", "__vmware", "inteltelemetry",
)


def _is_service_account(name: str) -> bool:
    n = str(name or "").strip()
    if not n or n.endswith("$"):
        return True
    low = n.lower()
    return low in _SERVICE_ACCOUNT_EXACT or low.startswith(_SERVICE_ACCOUNT_PREFIXES)


def _clean_user_accounts(raw_accounts: Any, raw_logged_in: Any) -> tuple[list[str], list[dict[str, Any]]]:
    """Strip Windows/Linux service & machine accounts, deduplicate, and preserve disabled flags."""
    accounts: list[dict[str, Any]] = []
    seen: set[str] = set()
    if isinstance(raw_accounts, list):
        for item in raw_accounts[:32]:
            if isinstance(item, dict):
                name = str(item.get("name") or item.get("user") or "").strip()[:80]
                if not name or _is_service_account(name) or name.lower() in seen:
                    continue
                seen.add(name.lower())
                accounts.append({
                    "name": name,
                    "disabled": bool(item.get("disabled")),
                    "signed_in": bool(item.get("signed_in")),
                })
    if isinstance(raw_logged_in, list):
        for u in raw_logged_in[:32]:
            if isinstance(u, dict):
                name = str(u.get("name") or u.get("user") or "").strip()[:80]
                dis = bool(u.get("disabled"))
            else:
                name = str(u or "").strip()[:80]
                dis = False
            if not name or _is_service_account(name) or name.lower() in seen:
                continue
            seen.add(name.lower())
            accounts.append({"name": name, "disabled": dis, "signed_in": True})
    accounts = accounts[:24]
    return [a["name"] for a in accounts[:16]], accounts


def sync_agent_warranty(data_dir: Path, agent_id: str, item: dict[str, Any]) -> None:
    """Persist an updated warranty record back onto the matching RMM agent."""
    if not agent_id or not isinstance(item, dict):
        return
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if isinstance(ag, dict):
            ag["warranty"] = item
            ag["warranty_auto_checked"] = _now_iso()
            _save_state(data_dir, st)


# ---------------------------------------------------------------------------
# Telemetry Ingestion & Pending Signed Command Delivery
# ---------------------------------------------------------------------------
# Lists of a check-in: anything else in their place is ignored.
_TELEMETRY_LISTS = ("critical_events", "disks", "services", "containers", "event_logs", "arp_neighbors", "reboot_reasons",
                    "logged_in_users", "user_accounts")
MAX_TELEMETRY_ENTRY_CHARS = 4000


def _short_entry(entry: Any) -> Any:
    """One entry of a check-in's list, cut to MAX_TELEMETRY_ENTRY_CHARS: it is stored with every endpoint."""
    left = MAX_TELEMETRY_ENTRY_CHARS

    def cut(v: Any, depth: int) -> Any:
        nonlocal left
        left -= 8
        if left <= 0 or depth > 5:
            return None
        if isinstance(v, str):
            v = v[:left]
            left -= len(v)
            return v
        if isinstance(v, list):
            return [cut(x, depth + 1) for x in v[:100] if left > 0]
        if isinstance(v, dict):
            return {cut(k, depth + 1): cut(x, depth + 1) for k, x in list(v.items())[:100] if left > 0}
        return v if v is None or isinstance(v, (bool, float)) or (isinstance(v, int) and abs(v) < 2**63) else None

    return cut(entry, 0)


def _age_sec(iso: Any, now: float) -> float:
    """Seconds since an ISO time; very old when it cannot be read."""
    try:
        return now - datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return math.inf


def _look_up_warranty(data_dir: Path, agent_id: str, vendor: str, serial: str, hostname: str, manufacturer: str) -> None:
    """Asks the maker for the warranty, on a thread of its own: that takes seconds, and neither the check-in nor the
    lock on the RMM store may wait for it."""
    try:
        from lannoc_hardware_warranty import lookup_hardware_warranty
        res = lookup_hardware_warranty(data_dir, vendor, serial, device_id=agent_id, hostname=hostname, manufacturer=manufacturer)
    except Exception:
        return
    if not (isinstance(res, dict) and res.get("ok") and isinstance(res.get("item"), dict)):
        return
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if ag:
            ag["warranty"] = res["item"]
            _save_state(data_dir, st)


def ingest_agent_telemetry(data_dir: Path, agent_id: str, body: dict[str, Any], source_ip: str = "") -> dict[str, Any]:
    end_overdue_commands(data_dir, agent_id)  # first: what waited too long must not be sent now
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}

        now = time.time()
        ag["last_seen_ts"] = now
        ag["last_seen"] = _now_iso()
        if source_ip:
            ag["source_ip"] = source_ip
        if "local_remote_exec" in body:
            ag["local_remote_exec"] = bool(body.get("local_remote_exec"))
        for k in ("hostname", "os", "os_version", "arch", "agent_version", "ip", "serial", "manufacturer", "model", "form_factor", "bios"):
            if body.get(k):
                ag[k] = str(body[k])[:160]

        if body.get("serial_number"):  # the Rust agent's name for it; the UI shows ag["serial"]
            ag["serial"] = str(body["serial_number"])[:160]
        # The macOS agent sends FileVault and battery status as "critical events": they are status notes,
        # not alerts (every Mac used to count as an endpoint with alerts).
        body = {**body, **{k: [_short_entry(x) for x in v[:500]] if isinstance(v := body.get(k), list) else [] for k in _TELEMETRY_LISTS if k in body}}
        _raw_ev = [str(x)[:300] for x in (body.get("critical_events") or [])[:40]]
        _notes = [e for e in _raw_ev if e.startswith(("FileVault:", "Battery:"))]
        _crit_ev = [e for e in _raw_ev if e not in _notes][:25]
        _fv = next((e for e in _notes if e.startswith("FileVault:")), "")

        def _num(v: Any) -> Any:
            try:
                n = float(v) if v is not None and v != "" else math.nan
                return round(n, 1) if math.isfinite(n) else None
            except (TypeError, ValueError, OverflowError):
                return None

        prev_tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        raw_avail = body.get("available_updates")
        # Windows agents up to 5.10.3 always sent an empty list (they cannot list updates themselves), which
        # wiped the results of the "Scan Available Updates" script on the next heartbeat. An empty list only
        # counts when the agent says it scanned, or for agents that list updates themselves (Linux/macOS).
        is_win_rep = str(body.get("os") or ag.get("os") or "").lower().startswith("win")
        if isinstance(raw_avail, list) and not raw_avail and body.get("updates_scanned") is not True and (is_win_rep or "updates_scanned" in body):
            raw_avail = None
        if isinstance(raw_avail, list):
            avail_updates = _normalize_available_updates(raw_avail)
        else:
            avail_updates = prev_tel.get("available_updates") or []
        open_updates = [u for u in avail_updates if u.get("id") not in (ag.get("blocked_updates") or [])]

        serial_num = str(body.get("serial_number") or body.get("serial") or ag.get("serial_number") or "").strip()[:80]
        mfg_now = str(body.get("manufacturer") or ag.get("manufacturer") or "").strip()[:120]
        agent_w_end = str(body.get("warranty_end") or "").strip()[:10]
        agent_w_tier = str(body.get("warranty_tier") or "").strip()[:120]
        if agent_w_end and re.match(r"^20\d{2}-\d{2}-\d{2}$", agent_w_end):
            had = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else {}
            same_machine = had.get("warranty_end") and str(had.get("serial") or "") == serial_num.upper()
            # At every check-in: nothing to write when it says the same, and what a person entered stays.
            if not (same_machine and (had.get("source") == "manual" or had["warranty_end"] == agent_w_end)):
                try:
                    from lannoc_hardware_warranty import save_hardware_warranty
                    w_saved = save_hardware_warranty(data_dir, {
                        "device_id": agent_id,
                        "hostname": str(ag.get("hostname") or ""),
                        "vendor": mfg_now or "Apple",
                        "model": str(ag.get("model") or ""),
                        "serial": serial_num,
                        "warranty_end": agent_w_end,
                        "support_tier": agent_w_tier or "AppleCare / Limited Warranty",
                        "source": "macos_local_applecare",
                        "portal_url": "https://checkcoverage.apple.com/",
                        "needs_api_key": False,
                    })
                    if isinstance(w_saved, dict) and w_saved.get("ok") and isinstance(w_saved.get("item"), dict):
                        ag["warranty"] = w_saved["item"]
                        ag["warranty_auto_checked"] = _now_iso()
                except Exception:
                    pass
        elif serial_num:
            prev_serial = str(ag.get("serial_number") or "")
            prev_mfg = str(ag.get("_warranty_vendor_checked") or "")
            ag["serial_number"] = serial_num
            prev_w = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else {}
            should_check = (
                serial_num != prev_serial
                or (mfg_now and mfg_now != prev_mfg)
                or not ag.get("warranty_auto_checked")
                # With the key now entered; if the maker still refuses it, not again at every check-in.
                or (prev_w.get("needs_api_key") is True and _age_sec(ag.get("warranty_auto_checked"), now) > 3600)
            )
            if should_check:
                try:
                    from lannoc_hardware_warranty import detect_warranty_vendor, get_warranty_api_config
                    w_vendor = detect_warranty_vendor(mfg_now, serial_num, allow_serial_guess=(not mfg_now))
                    if w_vendor:
                        # Avoid re-hitting remote API on every heartbeat when key is still missing
                        api_cfg = get_warranty_api_config(data_dir, redact=True)
                        has_key = (
                            (w_vendor == "dell" and (api_cfg.get("dell_has_api_key") or (api_cfg.get("dell_client_id") and api_cfg.get("dell_has_secret"))))
                            or (w_vendor == "hp" and api_cfg.get("hp_has_api_key") and api_cfg.get("hp_has_api_secret"))
                            or (w_vendor == "lenovo" and api_cfg.get("lenovo_has_api_key"))
                        )
                        if not (prev_w.get("needs_api_key") and not has_key and ag.get("warranty_auto_checked") and serial_num == prev_serial and mfg_now == prev_mfg):
                            ag["warranty_auto_checked"] = _now_iso()
                            ag["_warranty_vendor_checked"] = mfg_now
                            threading.Thread(target=_look_up_warranty, daemon=True, args=(
                                data_dir, agent_id, w_vendor, serial_num, str(ag.get("hostname") or ""), mfg_now)).start()
                    else:
                        ag["warranty_auto_checked"] = _now_iso()
                        ag["_warranty_vendor_checked"] = mfg_now
                except Exception:
                    pass

        cleaned_users, cleaned_accounts = _clean_user_accounts(
            body.get("user_accounts"), body.get("logged_in_users")
        )
        ag["telemetry"] = {
            "cpu_pct": _num(body.get("cpu_pct")),
            "mem_pct": _num(body.get("mem_pct")),
            "mem_used_mb": _num(body.get("mem_used_mb")),
            "mem_total_mb": _num(body.get("mem_total_mb")),
            "load_1m": _num(body.get("load_1m")),
            "uptime_sec": _num(body.get("uptime_sec")),
            "disks": _apply_disk_config(body.get("disks"), ag.get("disk_config"), is_win_rep),
            # Every mount the agent found, before the "Choose drives" filter (the drive picker marks these).
            "disks_found": [str(d.get("mount") or "")[:240] for d in (body.get("disks") or [])[:16] if isinstance(d, dict)],
            "services": (body.get("services") or [])[:64],
            # From the list when there is one, so that blocked updates stay out; else what the agent counted.
            "pending_updates": len(open_updates) if avail_updates else int(_num(body.get("pending_updates") if raw_avail is not None else None) or 0),
            "security_updates": sum(1 for u in open_updates if u.get("severity") in ("security", "critical")) if avail_updates else int(_num(body.get("security_updates")) or 0),
            "available_updates": avail_updates,
            "updates_scanned_at": _now_iso() if isinstance(raw_avail, list) and (body.get("updates_scanned") is True or not prev_tel.get("updates_scanned_at")) else str(prev_tel.get("updates_scanned_at") or ""),
            "containers": (body.get("containers") or [])[:32],
            "logged_in_users": cleaned_users,
            "user_accounts": cleaned_accounts,
            "critical_events": _crit_ev,
            "status_notes": _notes[:6],
            # The agent reads its event log every couple of minutes, and sends it only then.
            "event_logs_at": _now_iso() if "event_logs" in body else prev_tel.get("event_logs_at"),
            "arp_neighbors": (body.get("arp_neighbors") or [])[:128],
            "antivirus_active": body.get("antivirus_active") if "antivirus_active" in body else prev_tel.get("antivirus_active"),
            "bitlocker_active": body.get("bitlocker_active") if "bitlocker_active" in body else (("is On" in _fv) if _fv else prev_tel.get("bitlocker_active")),
            "reboot_pending": (body.get("reboot_pending") if body.get("reboot_pending") in (True, False) else None) if "reboot_pending" in body else prev_tel.get("reboot_pending"),
            "reboot_reasons": [str(x)[:80] for x in (body.get("reboot_reasons") or [])[:6]] if "reboot_pending" in body else (prev_tel.get("reboot_reasons") or []),
            "safe_mode": (str(body.get("safe_mode") or "").strip().lower()[:16] if "safe_mode" in body else ("network" if ag.get("safe_mode_requested") else str(prev_tel.get("safe_mode") or ""))),
            "serial_number": serial_num,
            "reported_at": _now_iso(),
        }
        try:
            import lannoc_rmm_services as _rmm_svc
            _rmm_svc.note_telemetry_services(data_dir, st, agent_id)
        except Exception:
            pass
        if "safe_mode" in body:
            ag["safe_mode_requested"] = bool(ag["telemetry"]["safe_mode"])
        try:
            record_disk_trend_and_forecast(ag, ag["telemetry"].get("disks") or [], now)
        except Exception:
            pass
        try:
            import lannoc_rmm_db as _rmm_db
            _rmm_db.record_heartbeat(
                data_dir,
                agent_id,
                cpu_pct=ag["telemetry"].get("cpu_pct"),
                mem_pct=ag["telemetry"].get("mem_pct"),
                disks=ag["telemetry"].get("disks") or [],
                pending_updates=int(ag["telemetry"].get("pending_updates") or 0),
                ts=now,
            )
        except Exception:
            pass
        _release_held_tickets(data_dir, ag)
        emit_rmm_event("telemetry", {"agent_id": agent_id, "hostname": ag.get("hostname", ""), "cpu_pct": ag["telemetry"].get("cpu_pct"), "mem_pct": ag["telemetry"].get("mem_pct")})
        if isinstance(body.get("features"), list):
            ag["features"] = [str(x)[:40] for x in body["features"][:32]]
        if isinstance(body.get("package_managers"), list):
            ag["package_managers"] = [str(x)[:32] for x in body["package_managers"][:16] if str(x).strip()]

        # Automatic scans: the update list every AUTO_UPDATE_SCAN_SEC, the software / disk / encryption
        # inventory every AUTO_INVENTORY_SCAN_SEC. With remote exec on they run as signed scripts; a
        # read-only agent that has the scans built in ("report-now") is asked to run its own copy.
        kind_now = os_kind(ag.get("os"))
        exec_on = bool(ag.get("capabilities", {}).get("remote_exec"))
        builtin = "report-now" in (ag.get("features") or [])
        for what, every, ts_key in (("inventory", AUTO_INVENTORY_SCAN_SEC, "last_auto_inventory_ts"),
                                    ("updates", AUTO_UPDATE_SCAN_SEC, "last_auto_update_scan_ts")):
            if now - float(ag.get(ts_key) or 0) < every:
                continue
            if exec_on:
                # A recovery key is first collected when an administrator asks (the scan button); then it is kept up to date.
                sh_a, scr_a, to_a, name_a = builtin_report_script(kind_now, what, escrow_recovery_key=bool(ag.get("escrow_recovery_key")))
                if any(c.get("agent_id") == agent_id and c.get("script_name") == name_a and c.get("status") in ("queued", "dispatched")
                       for c in st.get("commands", {}).values()):
                    continue
                cid_a = f"cmd_{secrets.token_hex(6)}"
                st.setdefault("commands", {})[cid_a] = {
                    "cmd_id": cid_a, "agent_id": agent_id, "hostname": ag.get("hostname") or agent_id,
                    "script_name": name_a, "shell": sh_a, "script": scr_a[:24000], "timeout_sec": to_a,
                    "status": "queued", "created_at": _now_iso(), "actor": "schedule",
                }
            elif builtin:
                ag["report_now"] = sorted(set(ag.get("report_now") or []) | {what})
            else:
                continue
            ag[ts_key] = now

        # Collect queued commands for this agent and freshly sign them with a <= 60s anti-replay window!
        pending_signed: list[dict[str, Any]] = []
        if ag.get("capabilities", {}).get("remote_exec"):
            for cid, cmd in st.get("commands", {}).items():
                if cmd.get("agent_id") == agent_id and cmd.get("status") == "queued":
                    issued_at = int(now)
                    expires_at = issued_at + MAX_COMMAND_TTL_SEC
                    nonce = secrets.token_hex(16)
                    payload = {
                        "cmd_id": cid,
                        "agent_id": agent_id,
                        "shell": cmd["shell"],
                        "script": cmd["script"],
                        "timeout_sec": int(cmd.get("timeout_sec") or 60),
                        "issued_at": issued_at,
                        "expires_at": expires_at,
                        "nonce": nonce,
                    }
                    sig = sign_command_payload(ag["signing_key"], payload)
                    cmd["status"] = "dispatched"
                    cmd["dispatched_at"] = _now_iso()
                    cmd["nonce"] = nonce
                    pending_signed.append(_attach_ed25519_sig(data_dir, payload, {"payload": payload, "signature": sig, "alg": "HMAC-SHA256"}))

        # Signed Zero-Trust Uninstall envelope (triggered by Delete & Uninstall)
        signed_uninstall: dict[str, Any] | None = None
        if ag.get("pending_uninstall"):
            issued_at = int(now)
            un_payload = {
                "action": "uninstall",
                "agent_id": agent_id,
                "expires_at": issued_at + MAX_COMMAND_TTL_SEC,
                "issued_at": issued_at,
                "nonce": secrets.token_hex(16),
            }
            signed_uninstall = _attach_ed25519_sig(data_dir, un_payload, {
                "payload": un_payload,
                "signature": sign_command_payload(ag["signing_key"], un_payload),
                "alg": "HMAC-SHA256",
            })
            # The answer may get lost on the way. The endpoint stays, and gets the order again, until it no longer
            # checks in (see _drop_uninstalled); removed at once, the agent would be left running for good.
            if not ag.get("uninstall_delivered_at"):
                _append_audit(data_dir, {
                    "action": "agent_uninstall_delivered",
                    "agent_id": agent_id,
                    "hostname": ag.get("hostname", ""),
                })
            ag["uninstall_delivered_at"] = _now_iso()

        _save_state(data_dir, st)

        # Evaluate Phase 16.3 Custom Log & Event Alert Rules against freshly ingested telemetry
        if "event_logs" in body:
            _event_log.save(data_dir, agent_id, body["event_logs"])
        _evaluate_log_alerts_in_lock(data_dir, st, agent_id, ag)

        # Signed Zero-Trust Auto-Update envelope (if enabled OR force-update requested & agent is behind target_version)
        signed_update: dict[str, Any] | None = None
        upd_pol = st.get("auto_update") or {}
        tgt_ver = str(upd_pol.get("target_version") or "").strip().lstrip("v")
        cur_ver = str(ag.get("agent_version") or "").strip().lstrip("v")
        py_info = python_agent_info() if cur_ver.endswith("-py") else {}
        if cur_ver.endswith("-py"):
            # The Python edition updates from this server's copy: never hand it a native binary.
            tgt_ver = py_info.get("version", "")
        force_req = bool(ag.get("force_update_requested"))
        def _vt(v: str) -> tuple[int, ...]:
            parts = []
            for p in str(v or "0").split("-")[0].split("."):
                try:
                    parts.append(int(p))
                except Exception:
                    parts.append(0)
            return tuple(parts or [0])
        # A force update may reinstall the target version, but never downgrades a newer agent (a test
        # build, or an agent updated before this server learned about the new release).
        needs_upd = bool(tgt_ver) and (
            _vt(cur_ver) < _vt(tgt_ver) or (force_req and cur_ver != tgt_ver and _vt(cur_ver) <= _vt(tgt_ver))
        )
        if force_req and not needs_upd and _vt(cur_ver) >= _vt(tgt_ver or "0"):
            # Already up to date: clear the request so it cannot fire later when the version changes.
            ag["force_update_requested"] = False
            _save_state(data_dir, st)
        if (upd_pol.get("enabled") or force_req) and needs_upd:
            os_n = str(ag.get("os") or "").lower()
            arch_n = str(ag.get("arch") or "").lower()
            if arch_n in ("amd64", "x64"):
                arch_n = "x86_64"
            elif arch_n == "arm64":
                arch_n = "aarch64"
            elif arch_n in ("armv6l", "armv7l", "armv8l", "armhf"):
                arch_n = "arm"
            plat_key = f"{os_n}-{arch_n}"
            binfo = (upd_pol.get("binaries") or {}).get(plat_key) or {}
            if cur_ver.endswith("-py"):
                binfo = {"url": PY_AGENT_URL_PATH, "sha256": py_info.get("sha256", "")}
            dl_url = str(binfo.get("url") or "").strip()
            dl_sha = str(binfo.get("sha256") or "").strip().lower()
            # Loop guard: an agent that keeps reporting an old version after installing this exact binary
            # (e.g. one built without its version stamped) is not sent it again and again.
            recently_sent = (
                not force_req
                and ag.get("update_sent_sha256") == dl_sha
                and now - float(ag.get("update_sent_ts") or 0) < 6 * 3600
            )
            if dl_url and len(dl_sha) == 64 and not recently_sent:
                ag["update_sent_sha256"] = dl_sha
                ag["update_sent_ts"] = now
                _save_state(data_dir, st)
                issued_at = int(now)
                upd_payload = {
                    "agent_id": agent_id,
                    "download_url": dl_url,
                    "expires_at": issued_at + MAX_COMMAND_TTL_SEC,
                    "issued_at": issued_at,
                    "nonce": secrets.token_hex(16),
                    "sha256": dl_sha,
                    "version": tgt_ver,
                }
                signed_update = _attach_ed25519_sig(data_dir, upd_payload, {
                    "payload": upd_payload,
                    "signature": sign_command_payload(ag["signing_key"], upd_payload),
                    "alg": "HMAC-SHA256",
                })
                if force_req:
                    ag["force_update_requested"] = False
                    ag["force_update_dispatched_at"] = _now_iso()
                    _save_state(data_dir, st)

        report_now = [w for w in (ag.pop("report_now", None) or []) if w in REPORT_KINDS]
        if report_now:
            _save_state(data_dir, st)
        resp_out = {
            "ok": True,
            "agent_id": agent_id,
            "ed25519_pubkey": _server_ed25519_pubkey(data_dir),
            "capabilities": ag["capabilities"],
            "commands": pending_signed,
            "report_now": report_now,
            "update": signed_update,
            "uninstall": signed_uninstall,
            "windows_tray": {
                "show_tray_icon": bool(upd_pol.get("win_show_tray_icon", True)),
                "icon_path": str(upd_pol.get("win_tray_icon_path") or r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico"),
                "theme": _sanitize_tray_theme(upd_pol.get("win_tray_theme")),
            },
            "windows_policy": {
                "uninstall_pin_sha256": str(upd_pol.get("win_uninstall_pin_hash") or ""),
            },
            "disk_config": ag.get("disk_config") or {"win_drives": [], "extra_mounts": [], "exclude_mounts": []},
        }
    try:
        tick_rolling_runs(data_dir)
    except Exception:
        pass
    return resp_out


# ---------------------------------------------------------------------------
# Capabilities, Revocation & Signed Command Dispatch
# ---------------------------------------------------------------------------
def set_agent_capabilities(data_dir: Path, agent_id: str, remote_exec: bool, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        ag.setdefault("capabilities", {})["remote_exec"] = bool(remote_exec)
        ag["capabilities"]["read_only_telemetry"] = True
        if not remote_exec:
            # Nothing is sent to it any more: what waits would run whenever remote control is turned on again.
            for c in (st.get("commands") or {}).values():
                if c.get("agent_id") == agent_id:
                    _take_back(st, c, actor)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_capability_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "remote_exec": bool(remote_exec),
        })
        return {"ok": True, "agent_id": agent_id, "capabilities": ag["capabilities"]}


def set_agent_location(data_dir: Path, agent_id: str, body: dict[str, Any], actor: str = "") -> dict[str, Any]:
    """Site, building, room/zone and floor/level of an endpoint, set in RMM. Empty values fall back to the
    linked map device in the console; only the keys present in `body` change."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        loc = dict(ag.get("location") or {}) if isinstance(ag.get("location"), dict) else {}
        if "customer_id" in body:
            cid = str(body.get("customer_id") or "").strip()[:64]
            if cid:
                cust = next((c for c in (st.get("customers") or []) if str(c.get("id") or "") == cid), None)
                if cust is None:
                    return {"ok": False, "error": "Unknown customer"}
                ag["customer_id"], ag["customer_name"] = cid, str(cust.get("name") or "")
            else:
                ag["customer_id"], ag["customer_name"] = "", ""
        if "site" in body:
            ag["site"] = str(body.get("site") or "").strip()[:64]
        for key in ("building", "room", "floor"):
            if key in body:
                val = str(body.get(key) or "").strip()[:64]
                if val:
                    loc[key] = val
                else:
                    loc.pop(key, None)
        ag["location"] = loc
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_location_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "actor": actor,
            "site": ag.get("site", ""),
            "customer_id": ag.get("customer_id", ""),
            "location": loc,
        })
        return {"ok": True, "agent_id": agent_id, "customer_id": ag.get("customer_id", ""), "customer_name": ag.get("customer_name", ""),
                "site": ag.get("site", ""), "location": loc}


def _mount_key(mount: Any) -> str:
    """A mount path compared loosely: "/srv/" == "/srv", and on Windows "c:\\" == "C:"."""
    m = str(mount or "").strip().replace("\\", "/")
    if len(m) in (2, 3) and m[1] == ":" and m[0].isalpha() and m[2:] in ("", "/"):
        return m[0].upper() + ":"
    return m.rstrip("/") or "/"


def _apply_disk_config(disks: Any, dc: Any, is_windows: bool) -> list[dict[str, Any]]:
    """Applies an endpoint's "Choose drives" setting to the disks its agent reported: excluded mounts are
    dropped, and on Windows only the chosen drive letters stay (none chosen = every drive the agent found).
    Agents add the extra mount paths themselves, since only they can measure them."""
    out = [d for d in (disks if isinstance(disks, list) else []) if isinstance(d, dict)][:16]
    if not isinstance(dc, dict):
        return out
    excl = {_mount_key(m) for m in (dc.get("exclude_mounts") or []) if str(m).strip()}
    if excl:
        out = [d for d in out if _mount_key(d.get("mount")) not in excl]
    if is_windows:
        pick = {_mount_key(m) for m in (dc.get("win_drives") or []) if str(m).strip()}
        if pick:
            out = [d for d in out if _mount_key(d.get("mount")) in pick]
    return out


def set_agent_disk_config(
    data_dir: Path,
    agent_id: str,
    win_drives: list[str] | None = None,
    extra_mounts: list[str] | None = None,
    exclude_mounts: list[str] | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        dc = ag.get("disk_config") if isinstance(ag.get("disk_config"), dict) else {}
        if win_drives is not None:
            clean_drv = sorted({
                f"{str(d).strip().upper()[0]}:"
                for d in win_drives
                if str(d).strip() and str(d).strip()[0].isalpha()
            })
            dc["win_drives"] = clean_drv
        if extra_mounts is not None:
            dc["extra_mounts"] = [str(m).strip()[:240] for m in extra_mounts if str(m).strip()][:32]
        if exclude_mounts is not None:
            dc["exclude_mounts"] = [str(m).strip()[:240] for m in exclude_mounts if str(m).strip()][:32]
        ag["disk_config"] = {
            "win_drives": dc.get("win_drives") or [],
            "extra_mounts": dc.get("extra_mounts") or [],
            "exclude_mounts": dc.get("exclude_mounts") or [],
        }
        # Show the change at once instead of after the next heartbeat.
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else None
        if tel is not None and isinstance(tel.get("disks"), list):
            tel["disks"] = _apply_disk_config(tel["disks"], ag["disk_config"], str(ag.get("os") or "").lower().startswith("win"))
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_disk_config_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "disk_config": ag["disk_config"],
        })
        return {"ok": True, "agent_id": agent_id, "disk_config": ag["disk_config"]}


# Linux (systemd, OpenWrt procd, cron @reboot / Python agent) and macOS (launchd). Files are removed first and
# the service is stopped last: stopping it kills this script with it. No nohup: it fails under launchd.
# Keep in step with spawn_signed_self_uninstall in agent-rust/src/main.rs. [.] keeps pkill from finding and stopping the script itself.
_LINUX_UNINSTALL_SCRIPT = r"""( trap '' HUP; sleep 2
  if [ "$(uname -s)" = Darwin ]; then
    tccutil reset Accessibility com.stsfin.lannoc-agent 2>/dev/null || true
    tccutil reset ScreenCapture com.stsfin.lannoc-agent 2>/dev/null || true
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /Library/LaunchDaemons/io.lannoc.rmm-agent.plist
    rm -rf "/Library/Application Support/LAN-NOC"
    launchctl bootout system/io.lannoc.rmm-agent 2>/dev/null || true
  else
    systemctl disable lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
    [ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable 2>/dev/null
    crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l 2>/dev/null | grep -v lannoc-agent.py | crontab - 2>/dev/null)
    rm -f /etc/systemd/system/lannoc-agent.service /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm
    rm -f /usr/local/bin/lannoc-agent /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py
    rm -rf /etc/lannoc-agent /etc/lannoc-rmm /var/lib/lannoc-agent
    systemctl daemon-reload 2>/dev/null || true
    pkill -f 'lannoc-agent[.]py run' 2>/dev/null
    systemctl stop lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
  fi
) </dev/null >/dev/null 2>&1 &
echo 'LAN NOC agent uninstall scheduled.'"""

_WINDOWS_UNINSTALL_SCRIPT = (
    "$u = 'C:\\Program Files\\LAN-NOC-Agent\\Uninstall-LanNocAgent.ps1'\n"
    "if (Test-Path $u) {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -ExecutionPolicy Bypass -File `\"$u`\" -ForceSigned\"\n"
    "} else {\n"
    "  Start-Process powershell.exe -WindowStyle Hidden -ArgumentList \"-NoProfile -Command Start-Sleep 2; Stop-Service LANNOCAgent -Force -EA SilentlyContinue; sc.exe delete LANNOCAgent; Unregister-ScheduledTask -TaskName LANNOCAgent -Confirm:`$false -EA SilentlyContinue; Remove-Item 'C:\\Program Files\\LAN-NOC-Agent','C:\\ProgramData\\LAN-NOC-Agent' -Recurse -Force -EA SilentlyContinue; Remove-Item 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent','HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent' -Recurse -Force -EA SilentlyContinue\"\n"
    "}\n"
    "Write-Output 'LAN NOC Windows agent uninstall scheduled.'"
)


def revoke_rmm_agent(
    data_dir: Path,
    agent_id: str,
    delete: bool = False,
    uninstall: bool = False,
    force_delete: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    queue_uninstall_os = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        hostname = ag.get("hostname", "")
        if delete and uninstall and not force_delete and not ag.get("revoked"):
            if ag.get("pending_uninstall"):
                # Asked for before: removed now, the agent would never get the order and stay on the computer.
                return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}
            ag["pending_uninstall"] = True
            ag["uninstall_requested_at"] = _now_iso()
            if ag.get("capabilities", {}).get("remote_exec"):
                queue_uninstall_os = str(ag.get("os") or "linux").lower()
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_uninstall_queued",
                "agent_id": agent_id,
                "hostname": hostname,
            })
        elif delete:
            st["agents"].pop(agent_id, None)
            _event_log.forget(data_dir, agent_id)
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_deleted",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": True, "pending_uninstall": False}
        else:
            ag["revoked"] = True
            ag["revoked_at"] = _now_iso()
            _save_state(data_dir, st)
            _append_audit(data_dir, {
            "actor": actor,
                "action": "agent_revoked",
                "agent_id": agent_id,
                "hostname": hostname,
            })
            return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": False}

    if queue_uninstall_os:
        is_win = os_kind(queue_uninstall_os) == "windows"
        dispatch_signed_command(
            data_dir,
            agent_id,
            _WINDOWS_UNINSTALL_SCRIPT if is_win else _LINUX_UNINSTALL_SCRIPT,
            shell="powershell" if is_win else "bash",
            script_name="Uninstall LAN NOC Agent",
            timeout_sec=30,
            actor=actor,
            inject_sdk=False,
            wait_sec=0,
        )
    return {"ok": True, "agent_id": agent_id, "deleted": False, "pending_uninstall": True}


# Certificate pin helpers for scripts that call back to the server (self-signed HTTPS, see lannoc_tls):
# a pin is the SHA-256 of the whole certificate or of its public key (SubjectPublicKeyInfo).
_WIN_PIN_CS = r"""using System; using System.Net; using System.Net.Security; using System.Security.Cryptography; using System.Security.Cryptography.X509Certificates; using System.Text;
public static class LanNocPin {
  static string pin = "";
  static int[] Tl(byte[] d, int i) { int n = d[i + 1], h = 2; if ((n & 0x80) != 0) { int k = n & 0x7f; n = 0; for (int j = 0; j < k; j++) n = (n << 8) | d[i + 2 + j]; h = 2 + k; } return new int[] { i + h, i + h + n }; }
  static string Hex(byte[] b) { StringBuilder s = new StringBuilder(); foreach (byte x in b) s.Append(x.ToString("x2")); return s.ToString(); }
  // A certificate the system trusts is accepted as before; one it does not trust only when it matches the pin.
  public static bool Ok(object o, X509Certificate c, X509Chain ch, SslPolicyErrors e) {
    if (e == SslPolicyErrors.None) return true;
    if (c == null || pin.Length != 64) return false;
    byte[] d = c.GetRawCertData();
    using (SHA256 sha = SHA256.Create()) {
      if (Hex(sha.ComputeHash(d)) == pin) return true;
      try { int s = Tl(d, Tl(d, 0)[0])[0]; if (d[s] == 0xA0) s = Tl(d, s)[1]; for (int i = 0; i < 5; i++) s = Tl(d, s)[1]; int t = Tl(d, s)[1]; byte[] k = new byte[t - s]; Array.Copy(d, s, k, 0, t - s); return Hex(sha.ComputeHash(k)) == pin; } catch { return false; }
    }
  }
  public static void Install(string p) { pin = (p ?? "").ToLowerInvariant(); ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; ServicePointManager.ServerCertificateValidationCallback = Ok; }
}"""

# Python callback poster for bash scripts: payload as argv[1], or on stdin when argv[1] is "-" (large inventories).
# Written without single quotes: it is passed to python3 -c inside single quotes.
_SH_CALLBACK_PY = (
    "import hashlib, http.client, json, os, re, ssl, sys, urllib.parse\n"
    "p = next((x for x in (\"/etc/lannoc-agent/config.json\", \"/etc/lannoc-rmm/config.json\", \"/Library/Application Support/LAN-NOC/agent.json\") if os.path.exists(x)), \"\")\n"
    "if not p: sys.exit(0)\n"
    "c = json.load(open(p))\n"
    "data = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == \"-\" else sys.argv[1]\n"
    "def pin_ok(d, q):\n"
    "    def tl(i):\n"
    "        n = d[i + 1]; h = 2\n"
    "        if n & 128: k = n & 127; n = int.from_bytes(d[i + 2:i + 2 + k], \"big\"); h = 2 + k\n"
    "        return i + h, i + h + n\n"
    "    if hashlib.sha256(d).hexdigest() == q: return True\n"
    "    try:\n"
    "        s = tl(tl(0)[0])[0]\n"
    "        if d[s] == 160: s = tl(s)[1]\n"
    "        for _ in range(5): s = tl(s)[1]\n"
    "        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest() == q\n"
    "    except Exception:\n"
    "        return False\n"
    "u = urllib.parse.urlparse(c[\"server\"].rstrip(\"/\") + (os.environ.get(\"LANNOC_CB_PATH\") or \"/api/v56/rmm-agent/script-callback\"))\n"
    "pin = re.sub(\"[^0-9a-f]\", \"\", str(c.get(\"pin_sha256\") or \"\").lower())\n"
    "if u.scheme == \"https\":\n"
    "    ctx = ssl.create_default_context()\n"
    "    if len(pin) == 64: ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n"
    "    k = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)\n"
    "else:\n"
    "    k = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)\n"
    "k.connect()\n"
    "if u.scheme == \"https\" and len(pin) == 64 and not pin_ok(k.sock.getpeercert(True), pin): sys.exit(\"TLS pin mismatch\")\n"
    "k.request(\"POST\", u.path, data.encode(), {\"Content-Type\": \"application/json\", \"Authorization\": \"Bearer \" + (c.get(\"agent_token\") or c.get(\"token\") or \"\")})\n"
    "r = k.getresponse(); r.read()\n"
    "if r.status >= 300: sys.exit(\"callback HTTP %d\" % r.status)\n"
)

# The shell SDK helpers on macOS: a stock Mac has no working python3 (its /usr/bin/python3 only offers to
# install the developer tools, with a dialog on the user's screen), so build the JSON in shell and send it
# with curl, pinned to the agent's certificate like the other macOS scripts. Variables are _LM_-prefixed so
# they don't clash with the user's script. Opens the `if` that the generic (python3) helpers close.
_SH_SDK_MAC = r"""if [ "$(uname -s 2>/dev/null)" = Darwin ]; then
_LM_CFG="/Library/Application Support/LAN-NOC/agent.json"; [ -f "$_LM_CFG" ] || _LM_CFG="/etc/lannoc-rmm/config.json"
_LM_SRV="$(plutil -extract server raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_TOK="$(plutil -extract agent_token raw -o - "$_LM_CFG" 2>/dev/null || plutil -extract token raw -o - "$_LM_CFG" 2>/dev/null)"
_LM_PIN="$(plutil -extract pin_sha256 raw -o - "$_LM_CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
_LM_CURLPIN=""; [ "${#_LM_PIN}" = 64 ] && _LM_CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$_LM_PIN" | xxd -r -p | base64)"
_lm_js() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e "s/$(printf '\t')/\\\\t/g" | awk 'NR>1{printf "\\n"}{printf "%s",$0}' | tr -d '\000-\010\013-\037'; }
_lannoc_cb() { _lm_b="${1:--}"; [ "$_lm_b" = "-" ] && _lm_b="$(cat)"; [ -n "$_LM_SRV" ] || return 0; curl -fsS -m 20 $_LM_CURLPIN -H "Authorization: Bearer $_LM_TOK" -H 'Content-Type: application/json' --data-binary "$_lm_b" "${_LM_SRV%/}${LANNOC_CB_PATH:-/api/v56/rmm-agent/script-callback}" >/dev/null; }
rmm_alert() { _lannoc_cb "{\"action\":\"alert\",\"title\":\"$(_lm_js "$1")\",\"message\":\"$(_lm_js "${2:-}")\",\"severity\":\"$(_lm_js "${3:-warn}")\"}"; }
rmm_log() { _lannoc_cb "{\"action\":\"log\",\"message\":\"$(_lm_js "$1")\"}"; }
rmm_set_field() { _lannoc_cb "{\"action\":\"set_field\",\"name\":\"$(_lm_js "$1")\",\"value\":\"$(_lm_js "$2")\"}"; }
rmm_create_ticket() { _lannoc_cb "{\"action\":\"create_ticket\",\"subject\":\"$(_lm_js "$1")\",\"description\":\"$(_lm_js "${2:-}")\",\"priority\":\"$(_lm_js "${3:-normal}")\"}"; }
rmm_upload_artifact() { _lannoc_cb "{\"action\":\"upload_artifact\",\"name\":\"$(_lm_js "$1")\",\"content\":\"$(_lm_js "$2")\"}"; }
"""

# macOS shell scripts (no python): curl flags for the server, with the agent's public-key pin when it has one.
_MAC_CFG_SH = r"""CFG="/Library/Application Support/LAN-NOC/agent.json"
[ -f "$CFG" ] || CFG="/etc/lannoc-rmm/config.json"
SERVER="$(plutil -extract server raw -o - "$CFG" 2>/dev/null)"
TOKEN="$(plutil -extract agent_token raw -o - "$CFG" 2>/dev/null)"
PINHEX="$(plutil -extract pin_sha256 raw -o - "$CFG" 2>/dev/null | tr -cd '0-9a-fA-F')"
CURLPIN=""
if [ "${#PINHEX}" = 64 ]; then CURLPIN="-k --pinnedpubkey sha256//$(printf '%s' "$PINHEX" | xxd -r -p | base64)"; fi
"""


def build_script_preamble(shell: str, variables: dict[str, Any] | None = None) -> str:
    """Build zero-dependency RMM Scripting SDK helper preamble + sanitized runtime variables."""
    sh = (shell or "bash").strip().lower()
    vars_dict = variables if isinstance(variables, dict) else {}
    safe_vars: list[tuple[str, str]] = []
    for k, v in list(vars_dict.items())[:32]:
        kn = re.sub(r"[^A-Za-z0-9_]", "_", str(k or "").strip()).upper()[:48]
        if kn and kn[0].isalpha():
            safe_vars.append((kn, str(v if v is not None else "")[:512]))

    if sh == "powershell":
        var_lines = []
        for kn, kv in safe_vars:
            esc_v = kv.replace("'", "''")
            var_lines.append(f"$env:LANNOC_VAR_{kn} = '{esc_v}'; ${kn} = '{esc_v}'")
        vars_block = "\n".join(var_lines)
        return (
            "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\n"
            "$script:_lmCfg = $null\n"
            "foreach ($_lmP in @('C:\\ProgramData\\LAN-NOC-Agent\\config.json','C:\\ProgramData\\LAN-NOC\\agent.json')) { if (Test-Path $_lmP) { $script:_lmCfg = Get-Content $_lmP -Raw | ConvertFrom-Json; break } }\n"
            "$script:_lmPin = if ($script:_lmCfg) { ('' + $script:_lmCfg.pin_sha256) -replace '[^0-9a-fA-F]', '' } else { '' }\n"
            "if ($script:_lmPin.Length -eq 64) { try { if (-not ('LanNocPin' -as [type])) { Add-Type -TypeDefinition @'\n" + _WIN_PIN_CS + "\n'@ }; [LanNocPin]::Install($script:_lmPin) } catch {} }\n"
            # $Path lets built-in tools (log tail, containers, registry) post to their own callback with the same config and pin.
            "function Invoke-RmmCallback([hashtable]$Payload, [string]$Path = '/api/v56/rmm-agent/script-callback') {\n"
            "  if (-not $script:_lmCfg) { return }\n"
            "  Invoke-RestMethod -Uri (('' + $script:_lmCfg.server).TrimEnd('/') + $Path) -Method Post -Headers @{ Authorization = \"Bearer $($script:_lmCfg.agent_token)\" } -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes(($Payload | ConvertTo-Json -Depth 6 -Compress))) -TimeoutSec 25 | Out-Null\n"
            "}\n"
            "function Rmm-Alert([string]$Title, [string]$Message='', [string]$Severity='warn', [switch]$Clear) { Invoke-RmmCallback @{ action = $(if($Clear){'clear_alert'}else{'alert'}); title=$Title; message=$Message; severity=$Severity } }\n"
            "function Rmm-Log([string]$Message) { Invoke-RmmCallback @{ action='log'; message=$Message } }\n"
            "function Rmm-SetCustomField([string]$Name, [string]$Value) { Invoke-RmmCallback @{ action='set_field'; name=$Name; value=$Value } }\n"
            "function Rmm-CreateTicket([string]$Subject, [string]$Description='', [string]$Priority='normal') { Invoke-RmmCallback @{ action='create_ticket'; subject=$Subject; description=$Description; priority=$Priority } }\n"
            "function Rmm-UploadArtifact([string]$Name, [string]$Content) { Invoke-RmmCallback @{ action='upload_artifact'; name=$Name; content=$Content } }\n"
            + (vars_block + "\n" if vars_block else "")
            + "# --- User Script ---\n"
        )

    # Bash / sh helper preamble
    var_lines = []
    for kn, kv in safe_vars:
        esc_v = kv.replace("'", "'\"'\"'")
        var_lines.append(f"export LANNOC_VAR_{kn}='{esc_v}'; {kn}='{esc_v}'")
    vars_block = "\n".join(var_lines)
    return (
        "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\n"
        # Linux (Rust agent) and the Python agent: python3, which honours the certificate pin. Macs: curl (_SH_SDK_MAC). `_lannoc_cb -` reads stdin.
        + _SH_SDK_MAC +
        "else\n"
        "_LANNOC_CB_PY='" + _SH_CALLBACK_PY + "'\n"
        "_lannoc_cb() { python3 -c \"$_LANNOC_CB_PY\" \"${1:--}\"; }\n"
        "rmm_alert() { _lannoc_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"alert\",\"title\":sys.argv[1],\"message\":sys.argv[2],\"severity\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-warn}\")\"; }\n"
        "rmm_log() { _lannoc_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"log\",\"message\":sys.argv[1]}))' \"$1\")\"; }\n"
        "rmm_set_field() { _lannoc_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"set_field\",\"name\":sys.argv[1],\"value\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\n"
        "rmm_create_ticket() { _lannoc_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"create_ticket\",\"subject\":sys.argv[1],\"description\":sys.argv[2],\"priority\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-normal}\")\"; }\n"
        "rmm_upload_artifact() { _lannoc_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"upload_artifact\",\"name\":sys.argv[1],\"content\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\n"
        "fi\n"
        + (vars_block + "\n" if vars_block else "")
        + "# --- User Script ---\n"
    )


def asset_group_ids_of(state: dict[str, Any], agent_id: str) -> list[str]:
    """The asset groups an endpoint is in. Groups hold their members; the endpoint itself does not know them."""
    return [str(g.get("id")) for g in state.get("asset_groups") or [] if agent_id in resolve_group_agent_ids(state, g)]


def _in_maintenance(data_dir: Path, ag: dict[str, Any]) -> bool:
    import lannoc_maintenance as _mw
    if not _mw.get_active_windows(data_dir):
        return False
    groups = asset_group_ids_of(_load_state_ro(data_dir), str(ag.get("agent_id") or ""))
    return _mw.is_endpoint_in_maintenance(data_dir, {**ag, "group_ids": groups}) is not None


def _release_held_tickets(data_dir: Path, ag: dict[str, Any]) -> None:
    """Opens the tickets a maintenance window held back, for the alerts that are still there once it is over."""
    held = [a for a in ag.get("alerts") or [] if isinstance(a, dict) and a.get("ticket_held")]
    if not held or _in_maintenance(data_dir, ag):
        return
    for a in held:
        a.pop("ticket_held", None)
        _psa_alert_ticket(data_dir, ag, str(a.get("title") or ""), str(a.get("severity") or "warn"), a)


def _psa_alert_ticket(data_dir: Path, ag: dict[str, Any], title: str, severity: str, alert: dict[str, Any] | None = None) -> None:
    """Endpoint alerts open or group into a PSA ticket (27.6); a PSA failure never blocks the alert itself.
    A maintenance window that mutes alerts holds the ticket back (see _release_held_tickets), but not for critical alerts
    or a user asking for help."""
    try:
        if isinstance(alert, dict) and severity != "critical" and not str(alert.get("id") or "").startswith("sup_") and _in_maintenance(data_dir, ag):
            alert["ticket_held"] = True
            return
        import lannoc_psa_ext as _psa
        i18n = {k: alert[k] for k in ("title_key", "title_params") if isinstance(alert, dict) and k in alert}
        _psa.endpoint_alert_ticket(data_dir, str(ag.get("agent_id") or ""), title, severity, str(ag.get("customer_id") or ""), i18n)
    except Exception:
        pass


def drop_alerts(data_dir: Path, ag: dict[str, Any], title_key: str) -> None:
    """Removes the endpoint's alerts of one kind, whose cause is gone, and closes their tickets."""
    gone = [a for a in ag.get("alerts") or [] if isinstance(a, dict) and a.get("title_key") == title_key]
    if gone:
        ag["alerts"] = [a for a in ag["alerts"] if a not in gone]
        for a in gone:
            _psa_close_alert_tickets(data_dir, str(ag.get("agent_id") or ""), str(a.get("title") or ""))


def _psa_close_alert_tickets(data_dir: Path, agent_id: str, title: str = "") -> None:
    try:
        import lannoc_psa_ext as _psa
        _psa.close_endpoint_alert_tickets(data_dir, agent_id, title)
    except Exception:
        pass


def handle_script_callback(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Process an authenticated outbound RMM Scripting SDK callback from a running agent script."""
    action = str(body.get("action") or "").strip().lower()
    if action not in ("alert", "clear_alert", "log", "set_field", "create_ticket", "upload_artifact", "report_updates", "report_inventory", "report_processes", "report_fim", "report_canary"):
        return {"ok": False, "error": f"Unsupported callback action '{action}'"}
    news = True
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}

        if action == "alert":
            title = str(body.get("title") or "Script Alert").strip()[:140]
            alerts = ag.setdefault("alerts", [])
            rec = {
                "id": "alrt_" + secrets.token_hex(5),
                "title": title,
                "message": str(body.get("message") or "").strip()[:500],
                "severity": str(body.get("severity") or "warn").strip().lower()[:16],
                "created_at": _now_iso(),
            }
            alerts[:] = [a for a in alerts if a.get("title") != title]
            alerts.insert(0, rec)
            del alerts[30:]
            _psa_alert_ticket(data_dir, ag, title, rec["severity"], rec)
        elif action == "clear_alert":
            title = str(body.get("title") or "").strip()
            aid_clr = str(body.get("alert_id") or "").strip()
            if aid_clr and not title:
                title = next((str(a.get("title") or "") for a in (ag.get("alerts") or []) if a.get("id") == aid_clr), "")
            if title or not aid_clr:
                _psa_close_alert_tickets(data_dir, agent_id, title)
            ag["alerts"] = [
                a for a in (ag.get("alerts") or [])
                if (title and a.get("title") != title) or (aid_clr and a.get("id") != aid_clr)
            ] if (title or aid_clr) else []
        elif action == "log":
            logs = ag.setdefault("activity_log", [])
            logs.insert(0, {"ts": _now_iso(), "message": str(body.get("message") or "").strip()[:500]})
            del logs[50:]
        elif action == "set_field":
            fname = str(body.get("name") or "").strip()[:64]
            if not fname:
                return {"ok": False, "error": "Field name is required"}
            fields = ag.setdefault("custom_fields", {})
            val = str(body.get("value") if body.get("value") is not None else "").strip()[:400]
            if val:
                fields[fname] = val
            else:
                fields.pop(fname, None)
        elif action == "upload_artifact":
            aname = str(body.get("name") or "artifact.txt").strip()[:100]
            arts = ag.setdefault("artifacts", [])
            rec = {
                "id": "art_" + secrets.token_hex(5),
                "name": aname,
                "content": str(body.get("content") or "")[:65536],
                "created_at": _now_iso(),
            }
            arts.insert(0, rec)
            del arts[20:]
        elif action == "create_ticket":
            logs = ag.setdefault("activity_log", [])
            subj = str(body.get("subject") or "RMM Script Incident").strip()[:160]
            logs.insert(0, {"ts": _now_iso(), "message": f"[Ticket:{body.get('priority','normal')}] {subj}"})
            del logs[50:]
            # rmm_create_ticket used to only write this log line; it now opens (or groups into) a PSA ticket.
            _psa_alert_ticket(data_dir, ag, subj, str(body.get("priority") or "normal"))
        elif action == "report_updates":
            avail = _normalize_available_updates(body.get("updates") or [])
            blocked = set(ag.get("blocked_updates") or [])
            tel = ag.setdefault("telemetry", {})
            tel["available_updates"] = avail
            tel["updates_scanned_at"] = _now_iso()
            tel["pending_updates"] = sum(1 for u in avail if u.get("id") not in blocked)
            tel["security_updates"] = sum(1 for u in avail if u.get("id") not in blocked and u.get("severity") in ("security", "critical"))
        elif action == "report_inventory":
            inv = ag.setdefault("inventory", {})
            if isinstance(body.get("software"), list):
                inv["software"] = _clean_software_list(body["software"])
                inv["software_scanned_at"] = _now_iso()
            if isinstance(body.get("os_build"), str) and body["os_build"].strip():
                inv["os_build"] = re.sub(r"[\x00-\x1f]", "", body["os_build"]).strip()[:160]
            if isinstance(body.get("encryption"), dict):
                enc = body["encryption"]
                inv["encryption"] = {
                    "status": str(enc.get("status") or "unknown")[:48],
                    "method": str(enc.get("method") or "")[:64],
                    "has_recovery_key": bool(enc.get("recovery_key")),
                }
                if enc.get("recovery_key"):
                    ag["escrow_recovery_key"] = str(enc["recovery_key"])[:256]
            if isinstance(body.get("hardware_health"), dict):
                hw = body["hardware_health"]
                disks_h = (hw.get("disks") or [])[:16]
                inv["hardware_health"] = {
                    "disks": disks_h,
                    "battery_pct": hw.get("battery_pct"),
                    "battery_health": str(hw.get("battery_health") or "")[:48],
                }
                # Phase 23.3: Immediate S.M.A.R.T. health degradation alert
                bad_disks = [
                    d for d in disks_h
                    if isinstance(d, dict) and re.search(r"unhealthy|warning|degraded|fail|pred|bad|error", str(d.get("health") or ""), re.I)
                ]
                if bad_disks:
                    alerts = ag.setdefault("alerts", [])
                    for bd in bad_disks[:4]:
                        title = f"S.M.A.R.T. Disk Warning: {str(bd.get('model') or 'Disk')[:60]}"
                        if not any(a.get("title") == title for a in alerts[-10:]):
                            alerts.append({
                                "id": "smart_" + secrets.token_hex(4),
                                "title": title,
                                "message": f"Disk health reported as '{bd.get('health')}' ({bd.get('media') or 'storage'}).",
                                **_alert_i18n("v85AlertSmartTitle", {"model": str(bd.get("model") or "—")[:60]},
                                              "v85AlertSmartMsg", {"health": str(bd.get("health") or "")[:60]}),
                                "severity": "err",
                                "ts": _now_iso(),
                            })
                            _psa_alert_ticket(data_dir, ag, title, "err", alerts[-1])
                    ag["alerts"] = alerts[-40:]
            if isinstance(body.get("local_admins"), list):
                import lannoc_rmm_fleet as _flt
                _flt.take_local_admins(data_dir, ag, body["local_admins"])
            inv["collected_at"] = _now_iso()
        elif action == "report_processes":
            ag["live_processes"] = [
                {
                    "pid": int(p.get("pid") or 0),
                    "name": str(p.get("name") or "")[:80],
                    "cpu": p.get("cpu"),
                    "mem_mb": p.get("mem_mb"),
                }
                for p in (body.get("processes") or [])[:60] if isinstance(p, dict)
            ]
            for p_rec, p_src in zip(ag["live_processes"], [x for x in (body.get("processes") or [])[:60] if isinstance(x, dict)]):
                if p_src.get("user") is not None:
                    p_rec["user"] = str(p_src.get("user") or "")[:40]
                if isinstance(p_src.get("mem_pct"), (int, float)):
                    p_rec["mem_pct"] = p_src.get("mem_pct")
            summ = body.get("summary") if isinstance(body.get("summary"), dict) else {}
            keep = ("load", "uptime_sec", "tasks", "cpu_pct", "mem_total_mb", "mem_used_mb", "swap_total_mb", "swap_used_mb", "cores")
            ag["live_process_summary"] = {k: summ.get(k) for k in keep if k in summ}
            ag["processes_at"] = _now_iso()
            news = False
        elif action == "report_fim":
            import lannoc_rmm_file_integrity as _fim
            news = _fim.take_report(data_dir, ag, body)
        elif action == "report_canary":
            import lannoc_security_ops as _sec
            res_c = _sec.evaluate_canary_report(data_dir, agent_id, str(ag.get("hostname") or agent_id), body)
            news = bool(res_c.get("new_trip"))
            if news:
                alerts = ag.setdefault("alerts", [])
                alerts.insert(0, {
                    "id": "alrt_" + secrets.token_hex(5),
                    "title": "Ransomware canary tripped",
                    "message": f"The canary file was {res_c['event']['file_path']}. Check this endpoint now and isolate it if needed."[:500],
                    **_alert_i18n("v83AlertCanaryTitle", {},
                                  "v83AlertCanaryMissing" if res_c.get("kind") == "missing" else "v83AlertCanaryModified",
                                  {"path": str(res_c.get("path") or "")}),
                    "severity": "critical",
                    "created_at": _now_iso(),
                })
                del alerts[30:]
                _psa_alert_ticket(data_dir, ag, "Ransomware canary tripped", "critical", alerts[0])

        _save_state(data_dir, st)
        if not news:  # reports that repeat by themselves and found nothing new
            return {"ok": True, "action": action}
        _append_audit(data_dir, {
            "action": f"script_cb_{action}",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "detail": str(body.get("title") or body.get("name") or body.get("subject") or body.get("message") or "")[:160],
        })
        return {"ok": True, "action": action}


def accept_admin_baseline(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    """The administrators the last scan found are right: no longer reported as new."""
    import lannoc_rmm_fleet as _flt
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id) or {}
        res = _flt.accept_admin_baseline(data_dir, ag)
        if res.get("ok"):
            drop_alerts(data_dir, ag, "v90AlertAdminTitle")
            _save_state(data_dir, st)
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_admin_baseline_accepted", "agent_id": agent_id, "admins": res["baseline"][:50], "actor": actor})
    return res


def clear_agent_alert(data_dir: Path, agent_id: str, alert_id: str = "", actor: str = "admin") -> dict[str, Any]:
    res = handle_script_callback(data_dir, agent_id, {"action": "clear_alert", "alert_id": alert_id})
    if res.get("ok"):
        _append_audit(data_dir, {"action": "agent_alert_cleared", "agent_id": agent_id, "alert_id": alert_id or "all", "actor": actor})
    return res


_SAFE_PKG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+:~-]{0,127}$")


def _normalize_available_updates(raw_list: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_list, list):
        return []
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in raw_list[:250]:
        if not isinstance(item, dict):
            continue
        uid = str(item.get("id") or item.get("kb") or item.get("name") or "").strip()[:128]
        if not uid or uid in seen:
            continue
        seen.add(uid)
        sev = str(item.get("severity") or "recommended").strip().lower()[:24]
        if sev not in ("security", "critical", "important", "recommended", "optional", "moderate", "low"):
            sev = "recommended"
        out.append({
            "id": uid,
            "name": str(item.get("name") or uid).strip()[:200],
            "current_version": str(item.get("current_version") or "").strip()[:64],
            "available_version": str(item.get("available_version") or "").strip()[:64],
            "severity": sev,
            "source": str(item.get("source") or "os").strip().lower()[:32],
            "kb": str(item.get("kb") or "").strip()[:32],
        })
    return out


def set_agent_blocked_update(
    data_dir: Path,
    agent_id: str,
    update_id: str,
    blocked: bool = True,
    actor: str = "admin",
) -> dict[str, Any]:
    uid = str(update_id or "").strip()[:128]
    if not uid:
        return {"ok": False, "error": "update_id is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        cur = set(ag.get("blocked_updates") or [])
        if blocked:
            cur.add(uid)
        else:
            cur.discard(uid)
        ag["blocked_updates"] = sorted(cur)[:250]
        tel = ag.setdefault("telemetry", {})
        avail = tel.get("available_updates") or []
        if avail:
            tel["pending_updates"] = sum(1 for u in avail if u.get("id") not in cur)
            tel["security_updates"] = sum(
                1 for u in avail
                if u.get("id") not in cur and u.get("severity") in ("security", "critical")
            )
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "agent_update_blocked" if blocked else "agent_update_unblocked",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "update_id": uid,
        })
        return {"ok": True, "agent_id": agent_id, "blocked_updates": ag["blocked_updates"]}


_LINUX_SCAN_UPDATES_SCRIPT = r"""python3 - <<'PYSCAN' | _lannoc_cb -
import json, re, shutil, subprocess, sys
updates = []
if shutil.which("apt"):
    subprocess.run(["apt-get", "update", "-qq"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
    out = subprocess.check_output(["apt", "list", "--upgradable"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        if "/" not in line or line.startswith("Listing"):
            continue
        m = re.match(r"^([^/\s]+)/(\S+)\s+(\S+)\s+\S+\s+\[upgradable from:\s*([^\]]+)\]", line)
        if m:
            pkg, repo, avail_v, cur_v = m.groups()
            sev = "security" if "security" in repo.lower() else "recommended"
            updates.append({"id": pkg, "name": pkg, "current_version": cur_v, "available_version": avail_v, "severity": sev, "source": "apt"})
elif shutil.which("dnf") or shutil.which("yum"):
    pm = "dnf" if shutil.which("dnf") else "yum"
    p = subprocess.run([pm, "-q", "check-update"], text=True, capture_output=True, timeout=90)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 3 and "." in parts[0] and not parts[0].startswith(("Obsoleting", "Security")):
            pkg = parts[0].rsplit(".", 1)[0]
            updates.append({"id": pkg, "name": pkg, "current_version": "", "available_version": parts[1], "severity": "recommended", "source": pm})
elif shutil.which("apk"):
    subprocess.run(["apk", "update"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    out = subprocess.check_output(["apk", "list", "-u"], text=True, stderr=subprocess.DEVNULL, timeout=60)
    for line in out.splitlines():
        parts = line.split()
        if parts:
            pkg = re.sub(r"-[0-9].*$", "", parts[0])
            updates.append({"id": pkg, "name": parts[0], "current_version": "", "available_version": parts[0], "severity": "recommended", "source": "apk"})
elif shutil.which("zypper"):
    out = subprocess.check_output(["zypper", "--non-interactive", "list-updates"], text=True, stderr=subprocess.DEVNULL, timeout=90)
    for line in out.splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) >= 5 and cols[0] == "v":
            updates.append({"id": cols[2], "name": cols[2], "current_version": cols[3], "available_version": cols[4], "severity": "recommended", "source": "zypper"})
elif shutil.which("pacman"):
    cmd = ["checkupdates"] if shutil.which("checkupdates") else ["pacman", "-Qu"]
    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[2] == "->":
            updates.append({"id": parts[0], "name": parts[0], "current_version": parts[1], "available_version": parts[3], "severity": "recommended", "source": "pacman"})
if shutil.which("flatpak"):
    p = subprocess.run(["flatpak", "remote-ls", "--updates", "--columns=application,version"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines():
        cols = line.split("\t")
        if cols and cols[0].strip():
            app = cols[0].strip()
            updates.append({"id": "flatpak:" + app, "name": app, "current_version": "", "available_version": cols[1].strip() if len(cols) > 1 else "", "severity": "recommended", "source": "flatpak"})
if shutil.which("snap"):
    p = subprocess.run(["snap", "refresh", "--list"], text=True, capture_output=True, timeout=60)
    for line in (p.stdout or "").splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 2:
            updates.append({"id": "snap:" + cols[0], "name": cols[0], "current_version": "", "available_version": cols[1], "severity": "recommended", "source": "snap"})
print(json.dumps({"action": "report_updates", "updates": updates[:250]}))
sys.stderr.write(f"Found {len(updates)} available update(s).\n")
PYSCAN
"""

# macOS: Apple updates via softwareupdate, Homebrew formulae/casks via brew (run as the Homebrew owner).
# No python3 needed: the agent config is read with plutil and the report is posted with curl.
_MACOS_SCAN_UPDATES_SCRIPT = _MAC_CFG_SH + r"""jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"id\":\"$(jesc "$1")\",\"name\":\"$(jesc "$2")\",\"current_version\":\"$(jesc "$3")\",\"available_version\":\"$(jesc "$4")\",\"severity\":\"$5\",\"source\":\"$6\"}"; }
SU="$(softwareupdate -l 2>&1)"
LABEL=""
while IFS= read -r line; do
  case "$line" in
    *"* Label: "*) LABEL="${line#*Label: }" ;;
    *"Title: "*)
      if [ -n "$LABEL" ]; then
        TITLE="$(printf '%s' "$line" | sed -E 's/^[[:space:]]*Title: ([^,]*).*/\1/')"
        VER="$(printf '%s' "$line" | sed -nE 's/.*Version: ([^,]*).*/\1/p')"
        case "$line" in *"Recommended: YES"*) SEV=recommended ;; *) SEV=optional ;; esac
        case "$TITLE" in *Security*|*XProtect*|*"Background Task"*) SEV=security ;; esac
        add "$LABEL" "$TITLE" "" "$VER" "$SEV" "softwareupdate"
        LABEL=""
      fi ;;
  esac
done <<EOF_SU
$SU
EOF_SU
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  OUTDATED="$($RUN "$BREW" outdated --verbose 2>/dev/null)"
  while IFS= read -r line; do
    # "name (1.2.3) < 1.2.4"  or  "name (1.0, 1.1) != 2.0"
    PKG="${line%% *}"; CUR="$(printf '%s' "$line" | sed -nE 's/^[^ ]+ \(([^)]*)\).*/\1/p')"; NEW="${line##* }"
    [ -n "$PKG" ] && add "$PKG" "$PKG" "$CUR" "$NEW" "recommended" "brew"
  done <<EOF_BREW
$OUTDATED
EOF_BREW
fi
N="$(printf '%s' "$ITEMS" | grep -o '"id":' | wc -l | tr -d ' ')"
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_updates","updates":[%s]}' "$ITEMS" | curl -fsS -m 20 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || echo "Could not report updates to LAN NOC"
fi
echo "Found $N available update(s)."
"""

# softwareupdate labels contain spaces and brackets ("macOS Sonoma 14.6-23G80").
_SAFE_MAC_UPDATE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+:~()@/-]{0,127}$")

_WINDOWS_SCAN_UPDATES_SCRIPT = r"""$updates = @()
try {
  $sess = New-Object -ComObject Microsoft.Update.Session
  $searcher = $sess.CreateUpdateSearcher()
  $searcher.Online = $true
  $job = $searcher.BeginSearch("IsInstalled=0 and Type='Software' and IsHidden=0", $null, $null)
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  while (-not $job.IsCompleted -and $sw.Elapsed.TotalSeconds -lt 75) { Start-Sleep -Milliseconds 500 }
  if ($job.IsCompleted) {
    $res = $searcher.EndSearch($job)
  } else {
    try { $job.RequestAbort() } catch {}
    Write-Output "Online WUA search >75s; falling back to local Windows Update cache."
    $searcher.Online = $false
    $res = $searcher.Search("IsInstalled=0 and Type='Software' and IsHidden=0")
  }
  foreach ($u in $res.Updates) {
    $kb = if ($u.KBArticleIDs.Count -gt 0) { "KB" + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }
    $sev = if ($u.MsrcSeverity) { $u.MsrcSeverity.ToLower() } elseif ($u.Title -match 'Security|Defender') { 'security' } else { 'recommended' }
    $updates += @{ id = $kb; name = [string]$u.Title; current_version = ""; available_version = $kb; severity = $sev; source = "windows_update"; kb = $kb }
  }
} catch { Write-Output "WUA scan note: $($_.Exception.Message)" }
$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source
if (-not $wg) { $wg = (Get-ChildItem 'C:\Program Files\WindowsApps\Microsoft.DesktopAppInstaller_*\winget.exe' -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }
if ($wg) {
  try {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $wg
    $psi.Arguments = "upgrade --source winget --accept-source-agreements --disable-interactivity"
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $proc = [System.Diagnostics.Process]::Start($psi)
    if ($proc.WaitForExit(20000)) {
      $wgOut = $proc.StandardOutput.ReadToEnd() -split "`r?`n"
      foreach ($ln in $wgOut) {
        if ($ln -match '^\S.+\s{2,}([A-Za-z0-9._-]+(?:\.[A-Za-z0-9._-]+)+)\s+(\S+)\s+(\S+)\s+winget\s*$') {
          $updates += @{ id = $Matches[1]; name = $Matches[1]; current_version = $Matches[2]; available_version = $Matches[3]; severity = "recommended"; source = "winget"; kb = "" }
        }
      }
    } else {
      try { $proc.Kill() } catch {}
      Write-Output "winget upgrade check timed out after 20s (skipped)."
    }
  } catch {}
}
Invoke-RmmCallback @{ action = "report_updates"; updates = $updates }
Write-Output ("Found " + $updates.Count + " available update(s).")
"""


def scan_agent_updates(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "linux").lower()
    sh, scr, to, inject = _update_scan_command(os_kind(os_name))
    return dispatch_signed_command(data_dir, agent_id, scr, shell=sh, script_name="Scan Available Updates",
                                   timeout_sec=to, actor=actor, inject_sdk=inject)


def _all_blocked() -> dict[str, Any]:
    return {"ok": False, "error_key": "v90ErrAllBlocked", "error": "All of these updates are blocked on this endpoint."}


def install_agent_updates(
    data_dir: Path,
    agent_id: str,
    update_ids: list[str] | None = None,
    install_all_unblocked: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "linux").lower()
        blocked = set(ag.get("blocked_updates") or [])
        avail_map = {str(u.get("id") or ""): u for u in ((ag.get("telemetry") or {}).get("available_updates") or []) if isinstance(u, dict)}

    if install_all_unblocked:
        selected = [uid for uid in avail_map.keys() if uid not in blocked]
        if avail_map and not selected:
            return _all_blocked()
    else:
        raw_ids = [str(x or "").strip() for x in (update_ids or []) if str(x or "").strip()]
        selected = [uid for uid in raw_ids if uid not in blocked]
        if raw_ids and not selected:
            return _all_blocked()

    if not selected and not install_all_unblocked:
        return {"ok": False, "error": "Select at least one update to install."}

    is_mac = os_kind(os_name) == "macos"
    id_re = _SAFE_MAC_UPDATE_RE if is_mac else _SAFE_PKG_RE
    for uid in selected:
        if not id_re.fullmatch(uid):
            return {"ok": False, "error": f"Invalid update identifier '{uid}'"}
    for buid in list(blocked):
        if buid and not id_re.fullmatch(buid):
            blocked.discard(buid)

    if is_mac:
        if install_all_unblocked and not selected:
            return {"ok": False, "error_key": "v90ErrScanFirst", "error": "Scan for updates first: there is no update list for this endpoint yet."}
        def _q(x: str) -> str:
            return "'" + x.replace("'", "'\\''") + "'"
        apple = [u for u in selected if avail_map.get(u, {}).get("source") != "brew"]
        brew = [u for u in selected if avail_map.get(u, {}).get("source") == "brew"]
        lines = ["rc=0"]
        for u in apple:
            # --agree-to-license for major upgrades; restart-required updates still need a reboot (the pill shows it).
            lines.append(f"softwareupdate -i {_q(u)} --agree-to-license || rc=1")
        if brew:
            lines.append(brew_as_owner_sh("upgrade " + " ".join(_q(b) for b in brew)) + " || rc=1")
        lines.append(_MACOS_SCAN_UPDATES_SCRIPT)
        lines.append("exit $rc")
        label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
        return dispatch_signed_command(
            data_dir, agent_id, "\n".join(lines), shell="bash", script_name=label,
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC, actor=actor, inject_sdk=False,
        )

    if os_name == "windows":
        wu_ids = [uid for uid in selected if (avail_map.get(uid, {}).get("source") != "winget")]
        wg_ids = [uid for uid in selected if (avail_map.get(uid, {}).get("source") == "winget")]
        lines = ["$ErrorActionPreference = 'Continue'", "$rc = 0"]
        if wu_ids or (install_all_unblocked and not selected):
            if wu_ids:
                arr_lit = ",".join(f"'{u}'" for u in wu_ids)
                lines.append(f"$wanted = @({arr_lit})")
            else:
                lines.append("$wanted = @()")
            blk_lit = ",".join(f"'{b}'" for b in sorted(blocked))
            lines.append(f"$blocked = @({blk_lit})")
            lines.append(
                "$sess = New-Object -ComObject Microsoft.Update.Session\n"
                "$searcher = $sess.CreateUpdateSearcher()\n"
                # Same filter as the scan: software updates only, never drivers the user was not shown.
                "$res = $searcher.Search(\"IsInstalled=0 and Type='Software' and IsHidden=0\")\n"
                "$toInstall = New-Object -ComObject Microsoft.Update.UpdateColl\n"
                "foreach ($u in $res.Updates) {\n"
                "  $kb = if ($u.KBArticleIDs.Count -gt 0) { 'KB' + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }\n"
                "  if ($blocked -contains $kb) { continue }\n"
                "  if ($wanted.Count -eq 0 -or $wanted -contains $kb -or $wanted -contains $u.Identity.UpdateID) {\n"
                "    if (-not $u.EulaAccepted) { $u.AcceptEula() }\n"
                "    $toInstall.Add($u) | Out-Null\n"
                "  }\n"
                "}\n"
                "if ($toInstall.Count -gt 0) {\n"
                "  $dl = $sess.CreateUpdateDownloader(); $dl.Updates = $toInstall; $dl.Download() | Out-Null\n"
                "  $inst = $sess.CreateUpdateInstaller(); $inst.Updates = $toInstall; $ir = $inst.Install()\n"
                "  Write-Output \"Windows Update Install ResultCode=$($ir.ResultCode) RebootRequired=$($ir.RebootRequired) Count=$($toInstall.Count)\"\n"
                # 2 = succeeded, 3 = succeeded with errors, 4 = failed, 5 = aborted.
                "  if ($ir.ResultCode -ge 3) { $rc = 1 }\n"
                "} else { Write-Output 'No matching Windows Updates to install.' }"
            )
        if wg_ids:
            lines.append(WINGET_RESOLVE_PS)
            lines.append("if (-not $wg) { Write-Output 'winget is not available on this host.'; $rc = 1 }")
        for wid in wg_ids:
            lines.append(f"if ($wg) {{ & $wg upgrade --id '{wid}' --exact --silent --accept-package-agreements --accept-source-agreements; if ($LASTEXITCODE -ne 0) {{ $rc = 1 }} }}")
        lines.append(_WINDOWS_SCAN_UPDATES_SCRIPT)
        # The rescan above refreshes the list; the job still fails when an install failed.
        lines.append("exit $rc")
        script = "\n".join(lines)
        label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
        return dispatch_signed_command(
            data_dir,
            agent_id,
            script,
            shell="powershell",
            script_name=label,
            timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC,
            actor=actor,
            inject_sdk=True,
        )

    # Linux install script
    if isinstance(ag.get("package_managers"), list) and len(ag["package_managers"]) == 0:
        return {"ok": False, "error_key": "v90ErrNoPkgMgr", "error": "No package manager was found on this endpoint, so updates cannot be installed."}
    flatpak_sel = [p[8:] for p in selected if p.startswith("flatpak:")]
    snap_sel = [p[5:] for p in selected if p.startswith("snap:")]
    sys_sel = [p for p in selected if not p.startswith(("flatpak:", "snap:"))]
    pkgs_str = " ".join(sys_sel)
    blocked_str = " ".join(sorted(blocked))
    _dpkg_opts = "-o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'"
    if selected:
        parts_sh = ["set -e"]
        if sys_sel:
            parts_sh.append(
                "if command -v apt-get >/dev/null 2>&1; then\n"
                "  DEBIAN_FRONTEND=noninteractive apt-get update -qq\n"
                f"  DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade {_dpkg_opts} {pkgs_str} || DEBIAN_FRONTEND=noninteractive apt-get install -y {_dpkg_opts} {pkgs_str}\n"
                "elif command -v dnf >/dev/null 2>&1; then\n"
                f"  dnf upgrade -y {pkgs_str}\n"
                "elif command -v yum >/dev/null 2>&1; then\n"
                f"  yum update -y {pkgs_str}\n"
                "elif command -v apk >/dev/null 2>&1; then\n"
                f"  apk upgrade {pkgs_str}\n"
                "elif command -v zypper >/dev/null 2>&1; then\n"
                f"  zypper --non-interactive update {pkgs_str}\n"
                "elif command -v pacman >/dev/null 2>&1; then\n"
                f"  pacman -Sy --noconfirm {pkgs_str}\n"
                "else\n"
                "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
                "fi"
            )
        if flatpak_sel:
            parts_sh.append("if command -v flatpak >/dev/null 2>&1; then flatpak update -y " + " ".join(flatpak_sel) + "; fi")
        if snap_sel:
            parts_sh.append("if command -v snap >/dev/null 2>&1; then snap refresh " + " ".join(snap_sel) + "; fi")
        install_cmd = "\n".join(parts_sh) + "\n"
    else:
        excl_dnf = " ".join(f"--exclude={b}" for b in sorted(blocked))
        others = _update_all_sh(sorted(blocked))
        hold_apt = _apt_hold_sh(sorted(blocked), indent="")
        install_cmd = (
            "set -e\n"
            "if command -v apt-get >/dev/null 2>&1; then\n"
            f"  {hold_apt}"
            f"  DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y {_dpkg_opts}\n"
            "elif command -v dnf >/dev/null 2>&1; then\n"
            f"  dnf upgrade -y {excl_dnf}\n"
            "elif command -v yum >/dev/null 2>&1; then\n"
            f"  yum update -y {excl_dnf}\n"
            "elif command -v zypper >/dev/null 2>&1; then\n"
            f"  {others['zypper']}\n"
            "elif command -v apk >/dev/null 2>&1; then\n"
            f"  {others['apk']}\n"
            "elif command -v pacman >/dev/null 2>&1; then\n"
            f"  {others['pacman']}\n"
            "elif command -v flatpak >/dev/null 2>&1 || command -v snap >/dev/null 2>&1; then\n"
            "  true\n"
            "else\n"
            "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
            "fi\n"
            f"if command -v flatpak >/dev/null 2>&1; then {others['flatpak']}; fi\n"
            f"if command -v snap >/dev/null 2>&1; then {others['snap']}; fi\n"
        )
    script = install_cmd + "\n" + _LINUX_SCAN_UPDATES_SCRIPT
    label = "Install All Unblocked Updates" if install_all_unblocked else f"Install {len(selected)} Update(s)"
    return dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="bash",
        script_name=label,
        timeout_sec=UPDATE_INSTALL_TIMEOUT_SEC,
        actor=actor,
        inject_sdk=True,
    )


def _fill_custom_field_placeholders(data_dir: Path, agent_id: str, customer_id: str, script: str) -> tuple[str, bool]:
    """Replace {{asset.<key>}} / {{customer.<key>}} with the endpoint's and its customer's custom field values (27.5).

    Returns the filled script and whether a secret field was used, so the console can show the script as typed."""
    if "{{asset." not in script and "{{customer." not in script:
        return script, False
    try:
        import lannoc_psa_ext as _psa
        a_res = _psa.get_custom_field_values(data_dir, "asset", agent_id, redact_secrets=False)
        c_res = _psa.get_custom_field_values(data_dir, "customer", customer_id, redact_secrets=False) if customer_id else {}
        _psa.refuse_unreadable(script, a_res, c_res)
        asset_vals = a_res.get("values") or {}
        cust_vals = c_res.get("values") or {}
        secret_keys = {("asset", d.get("key")) for d in (a_res.get("defs") or []) if d.get("field_type") == "secret"}
        secret_keys |= {("customer", d.get("key")) for d in (c_res.get("defs") or []) if d.get("field_type") == "secret"}
        used_secret = any(f"{{{{{sc}.{k}}}}}" in script for sc, k in secret_keys)
        return _psa.substitute_script_variables(script, {}, asset_vals, cust_vals), used_secret
    except KeyedError:
        raise
    except Exception:
        return script, False


MAX_SCRIPT_CHARS = 24000


# How long a command waits for an endpoint that is switched off. After that it is not sent any more: a script somebody
# started weeks ago would come as a surprise.
COMMAND_WAIT_SEC = 7 * 86400
RESTART_WAIT_SEC = 3600
# These say how an endpoint has to be, not what to do once: they wait until it is back.
_LASTING_EFFECTS = ("isolate", "restore", "isolate_again", "usb")


def _wait_sec(cmd: dict[str, Any]) -> float:
    """How long this command waits to be fetched (inf: as long as it takes)."""
    if (cmd.get("effect") or {}).get("kind") in _LASTING_EFFECTS:
        return math.inf
    sec = cmd.get("wait_sec")
    return COMMAND_WAIT_SEC if sec is None else float(sec) or math.inf


def _overdue(cmd: dict[str, Any], now: float) -> bool:
    if cmd.get("status") == "queued":
        wait = _wait_sec(cmd)
        return wait != math.inf and _age_sec(cmd.get("created_at"), now) > wait
    if cmd.get("status") in ("dispatched", "running"):
        return _age_sec(cmd.get("dispatched_at") or cmd.get("created_at"), now) > _answer_sec(cmd)
    return False


def _answer_sec(cmd: dict[str, Any]) -> int:
    """How long the answer of a command that was sent may take: its own time limit + 5 min, at least 10 min. Also when it
    already sent some output ("running"): the agent stops a script at its limit, so later nothing comes any more."""
    return max(600, int(cmd.get("timeout_sec") or 0) + 300)


def end_overdue_commands(data_dir: Path, agent_id: str = "") -> int:
    """Ends the commands that waited too long for their endpoint ("never_sent") or for its answer; of one endpoint or of
    all. Returns how many."""
    now = time.time()
    with _STATE_LOCK:
        if not any(_overdue(c, now) for c in (_load_state_ro(data_dir).get("commands") or {}).values() if agent_id in ("", c.get("agent_id"))):
            return 0
        st = _load_state(data_dir)
        ended = [c for c in st["commands"].values() if agent_id in ("", c.get("agent_id")) and _overdue(c, now)]
        for c in ended:
            if c["status"] == "queued":
                c["never_sent"] = True
                _append_audit(data_dir, {"action": "command_never_sent", "cmd_id": c.get("cmd_id"), "agent_id": c.get("agent_id"),
                                         "hostname": c.get("hostname", ""), "script_name": c.get("script_name")})
            elif not c.get("stderr"):
                c["stderr"] = f"No response from agent within {_answer_sec(c) // 60} minutes (agent may have restarted during execution)."
            c["status"] = "timed_out"
            _drop_uninstalling(st, c)
        _save_state(data_dir, st)
    from lannoc_rmm_command_effects import command_ended
    for c in ended:
        _slog.log_update(data_dir, str(c.get("cmd_id") or ""), ended=True, status="timed_out")
        command_ended(data_dir, c, False, str(c.get("stderr") or ""))
    return len(ended)


def dispatch_signed_command(
    data_dir: Path,
    agent_id: str,
    script: str,
    shell: str = "",
    script_name: str = "",
    timeout_sec: int = 60,
    actor: str = "admin",
    variables: dict[str, Any] | None = None,
    inject_sdk: bool = True,
    log_as_script: bool = False,
    secret_values: list[str] | None = None,
    effect: dict[str, Any] | None = None,
    background: bool = False,
    wait_sec: int | None = None,
    once_key: str = "",
) -> dict[str, Any]:
    """Queues a script for an endpoint, signed when the agent fetches it.

    wait_sec: how long it waits for an endpoint that is off (None: COMMAND_WAIT_SEC, 0: as long as it takes). once_key: a
    command with the same key that still waits is replaced, so that a schedule does not pile up.

    effect: what its success changes on the server (see lannoc_rmm_command_effects.py). background: a check that repeats
    by itself; it is not queued twice, and only a failed one stays in the command history and the audit log."""
    script_s = (script or "").strip()
    if not script_s:
        return {"ok": False, "error": "Script content is required", "error_key": "v84ErrScriptReq"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "error_key": "v84ErrAgentNotFound"}
        if not ag.get("capabilities", {}).get("remote_exec"):
            return {
                "ok": False,
                "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first.",
                "error_key": "v84ErrRemoteExecDisabled",
            }
        sh = (shell or ("powershell" if ag.get("os") == "windows" else "bash")).strip().lower()
        if sh not in ("bash", "powershell", "sh"):
            return {"ok": False, "error": f"Unsupported shell '{sh}'", "error_key": "v84ErrUnsupportedShell", "error_params": {"shell": sh}}

        if background:
            same = [c for c in (st.get("commands") or {}).values()
                    if c.get("agent_id") == agent_id and c.get("background") and c.get("script_name") == script_name[:100]
                    and c.get("status") in ("queued", "dispatched", "running")]
            if same:
                return {"ok": True, "skipped": True, "command": dict(same[0])}
        try:
            script_run, used_secret = _fill_custom_field_placeholders(data_dir, agent_id, str(ag.get("customer_id") or ""), script_s)
        except KeyedError as exc:
            return exc.refusal()
        full_script = (build_script_preamble(sh, variables) + script_run) if inject_sdk else script_run
        if len(full_script) > MAX_SCRIPT_CHARS:
            # Cutting it off would run a different script than the one sent (a dropped file arrives broken).
            return {"ok": False, "error": f"Script is too long: the limit is {MAX_SCRIPT_CHARS} characters.",
                    "error_key": "v86ErrScriptTooLong", "error_params": {"max": MAX_SCRIPT_CHARS}}
        waiting = next((cid for cid, c in (st.get("commands") or {}).items() if once_key and c.get("once_key") == once_key
                        and c.get("agent_id") == agent_id and c.get("status") == "queued"), "")
        if waiting:
            st["commands"].pop(waiting)
        cmd_id = waiting or "cmd_" + secrets.token_hex(8)
        cmd_rec = {
            "cmd_id": cmd_id,
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "shell": sh,
            "script_name": (script_name or "Ad-Hoc Script")[:100],
            "script": full_script,
            "timeout_sec": max(5, min(int(timeout_sec or 60), MAX_COMMAND_TIMEOUT_SEC)),
            "status": "queued",
            "created_at": _now_iso(),
            "actor": actor,
            "exit_code": None,
            "stdout": "",
            "stderr": "",
            "duration_ms": None,
        }
        if effect:
            cmd_rec["effect"] = dict(effect)
        if background:
            cmd_rec["background"] = True
        if wait_sec is not None:
            cmd_rec["wait_sec"] = wait_sec
        if once_key:
            cmd_rec["once_key"] = once_key
        if used_secret:
            # Command lists show this copy: the script with the secret placeholders as typed, not their values.
            cmd_rec["script_shown"] = ((build_script_preamble(sh, variables) + script_s) if inject_sdk else script_s)[:MAX_SCRIPT_CHARS]
        hidden = [str(v) for v in (secret_values or []) if str(v or "")]
        if hidden:
            # Secrets the caller put in the script itself (a LAPS password): lists show "********" in their place.
            shown = cmd_rec.get("script_shown") or full_script
            for v in hidden:
                shown = shown.replace(v, "********")
            cmd_rec["script_shown"] = shown
        log_script = script_s
        for v in hidden:
            log_script = log_script.replace(v, "********")
        st.setdefault("commands", {})[cmd_id] = cmd_rec
        _trim_command_history(st["commands"])
        _save_state(data_dir, st)
        if not background and not waiting:
            _append_audit(data_dir, {
                "action": "command_queued",
                "cmd_id": cmd_id,
                "agent_id": agent_id,
                "hostname": ag.get("hostname", ""),
                "shell": sh,
                "script_name": cmd_rec["script_name"],
                "script_sha256": _sha256_hex(log_script),
                "actor": actor,
            })
        res_ok = {"ok": True, "command": ({**cmd_rec, "script": cmd_rec["script_shown"]} if cmd_rec.get("script_shown") else dict(cmd_rec))}
    if log_as_script and waiting:
        _slog.log_update(data_dir, cmd_id, script_name=cmd_rec["script_name"], shell=sh, script=log_script[:MAX_SCRIPT_CHARS])
    elif log_as_script:
        # Session log: who ran which script where (the script as typed, without the SDK preamble).
        _slog.log_start(data_dir, cmd_id, "script", agent_id, cmd_rec["hostname"], actor,
                        status="queued", script_name=cmd_rec["script_name"], shell=sh, script=log_script[:MAX_SCRIPT_CHARS])
    wake_agent(agent_id)
    return res_ok


# Wake channel: agents (5.10.8+) keep one long-poll request open on /wake; queuing work for an agent answers it,
# so the agent checks in at once instead of at its next 30-second poll.
_WAKE_COND = threading.Condition()
_WAKE_SEQ: dict[str, int] = {}
WAKE_WAIT_SEC = 25.0


def wake_agent(agent_id: str) -> None:
    with _WAKE_COND:
        _WAKE_SEQ[agent_id] = _WAKE_SEQ.get(agent_id, 0) + 1
        _WAKE_COND.notify_all()


def wait_for_agent_work(data_dir: Path, agent_id: str, timeout: float = WAKE_WAIT_SEC) -> bool:
    """True as soon as something is waiting for this agent (now or within `timeout` seconds)."""
    with _WAKE_COND:
        start = _WAKE_SEQ.get(agent_id, 0)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if any(c.get("agent_id") == agent_id and c.get("status") == "queued" for c in (st.get("commands") or {}).values()):
            return True
        if ((st.get("agents") or {}).get(agent_id) or {}).get("report_now"):
            return True
    with _WAKE_COND:
        return _WAKE_COND.wait_for(lambda: _WAKE_SEQ.get(agent_id, 0) != start, timeout=max(1.0, min(float(timeout), 30.0)))


# Agents run commands in the background (5.10.8+), so a long job no longer stops their check-ins.
MAX_COMMAND_TIMEOUT_SEC = 4 * 3600
UPDATE_INSTALL_TIMEOUT_SEC = 3600
CMD_HISTORY_PER_AGENT = 100
CMD_HISTORY_TOTAL = 5000


def _trim_command_history(cmds: dict[str, Any]) -> None:
    """Keep the newest CMD_HISTORY_PER_AGENT commands of every endpoint (and CMD_HISTORY_TOTAL overall),
    so a busy endpoint cannot push the history of the others out. Queued commands are never dropped."""
    per_agent: dict[str, int] = {}
    keep: set[str] = set()
    for cid in reversed(list(cmds.keys())):  # newest first (insertion order)
        c = cmds[cid]
        aid = str(c.get("agent_id") or "")
        per_agent[aid] = per_agent.get(aid, 0) + 1
        if c.get("status") == "queued" or (per_agent[aid] <= CMD_HISTORY_PER_AGENT and len(keep) < CMD_HISTORY_TOTAL):
            keep.add(cid)
    for cid in [k for k in cmds if k not in keep]:
        cmds.pop(cid, None)


def _quiet(cmd: dict[str, Any]) -> bool:
    """A background check that has not failed: the command lists leave it out."""
    return bool(cmd.get("background")) and cmd.get("status") not in ("failed", "timed_out")


def agent_command(data_dir: Path, agent_id: str, cmd_id: str) -> dict[str, Any]:
    """How one command is doing, also a background one. None once a background check has worked: it leaves the history."""
    with _STATE_LOCK:
        c = _load_state(data_dir).get("commands", {}).get(cmd_id)
    if not c or c.get("agent_id") != agent_id:
        return {"ok": True, "command": None}
    return {"ok": True, "command": {k: c.get(k) for k in ("cmd_id", "script_name", "status", "exit_code", "stdout", "stderr", "created_at", "completed_at")}}


def list_agent_command_history(data_dir: Path, agent_id: str, page: int = 1, per_page: int = 10) -> dict[str, Any]:
    """One page of an endpoint's command history, newest first."""
    per_page = max(1, min(int(per_page or 10), 100))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        items = [c for c in st.get("commands", {}).values() if c.get("agent_id") == agent_id and not _quiet(c)]
    items.reverse()
    total = len(items)
    pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(int(page or 1), pages))
    chunk = items[(page - 1) * per_page: page * per_page]
    now = time.time()
    out = [{k: v for k, v in c.items() if k not in ("script", "script_shown")} for c in chunk]
    for c in out:
        if c.get("status") == "queued" and _wait_sec(c) != math.inf:
            left = _wait_sec(c) - _age_sec(c.get("created_at"), now)
            if left > 0:
                c["waits_until"] = datetime.datetime.fromtimestamp(now + left, datetime.timezone.utc).isoformat(timespec="seconds")
    return {
        "ok": True,
        "agent_id": agent_id,
        "commands": out,
        "page": page,
        "pages": pages,
        "per_page": per_page,
        "total": total,
        "queued": sum(1 for c in items if c.get("status") == "queued"),
    }


def build_reboot_script(os_name: str, operator: str, delay_sec: int = 60) -> tuple[str, str]:
    """(shell, script) that schedules a restart after `delay_sec`, so the agent can still report back."""
    delay = max(10, min(int(delay_sec or 60), 3600))
    who = "".join(ch for ch in str(operator or "admin") if ch.isalnum() or ch in " ._-@")[:40] or "admin"
    if str(os_name or "").lower() == "windows":
        return "powershell", (
            f"shutdown.exe /r /t {delay} /d p:4:1 /c \"LAN NOC: restart requested by {who}\"\n"
            "if ($LASTEXITCODE -ne 0) { Write-Output \"shutdown.exe failed with $LASTEXITCODE\"; exit $LASTEXITCODE }\n"
            f"Write-Output 'Restart scheduled in {delay} seconds.'\n"
        )
    minutes = max(1, (delay + 59) // 60)
    return "sh", (
        f"if command -v shutdown >/dev/null 2>&1 && shutdown -r +{minutes} 'LAN NOC: restart requested by {who}' >/dev/null 2>&1; then\n"
        f"  echo 'Restart scheduled in {minutes} minute(s).'\n"
        "else\n"
        f"  (sleep {delay}; reboot || /sbin/reboot) >/dev/null 2>&1 &\n"
        f"  echo 'Restart scheduled in {delay} seconds (reboot).'\n"
        "fi\n"
    )


def queue_agent_safe_mode(
    data_dir: Path,
    agent_id: str,
    action: str,
    delay_sec: int = 15,
    actor: str = "admin",
) -> dict[str, Any]:
    """Register LANNOCAgent for Windows Safe Mode with Networking, or reboot into/out of Safe Mode."""
    act = str(action or "").strip().lower()
    if act not in ("register", "enter", "exit"):
        return {"ok": False, "error": "action must be register, enter, or exit"}
    delay = max(5, min(300, int(delay_sec or 15)))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st["agents"].get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if os_kind(ag.get("os")) != "windows":
            return {"ok": False, "error_key": "v90ErrWinOnly", "error": "This works only on Windows endpoints."}
        if not bool(ag.get("capabilities", {}).get("remote_exec")):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Endpoint is in Read-Only Telemetry mode — enable Remote Exec first"}
    reg_cmd = (
        'reg.exe add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent" '
        '/ve /t REG_SZ /d "Service" /f'
    )
    if act == "register":
        script = f"{reg_cmd}; Write-Output '[LAN NOC] LANNOCAgent registered for Windows Safe Mode with Networking.'"
        name = "Enable Safe Mode with Networking Support"
    elif act == "enter":
        script = (
            f"{reg_cmd}; "
            "bcdedit /set '{current}' safeboot network; "
            "if ($LASTEXITCODE -ne 0) { Write-Error 'bcdedit failed — aborting reboot'; exit 1 }; "
            f"shutdown /r /t {delay} /c 'LAN NOC: Rebooting into Safe Mode with Networking for maintenance'; "
            f"Write-Output '[LAN NOC] Safe Mode with Networking enabled — rebooting in {delay}s.'"
        )
        name = "Reboot into Safe Mode (Networking)"
    else:
        script = (
            "bcdedit /deletevalue '{current}' safeboot; "
            # It also fails when Safe Mode is not set, and then a plain restart is all it takes.
            "if ($LASTEXITCODE -ne 0 -and (bcdedit /enum '{current}' | Out-String) -match '(?m)^safeboot') { Write-Error 'bcdedit failed — aborting reboot'; exit 1 }; "
            f"shutdown /r /t {delay} /c 'LAN NOC: Returning to Normal Boot mode'; "
            f"Write-Output '[LAN NOC] Safe Mode cleared — rebooting into Normal mode in {delay}s.'"
        )
        name = "Exit Safe Mode (Normal Boot)"
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="powershell",
        script_name=name,
        timeout_sec=60,
        actor=actor,
        inject_sdk=False,
        effect={"kind": "safe_mode", "value": "network" if act == "enter" else ""} if act != "register" else None,
        wait_sec=RESTART_WAIT_SEC if act != "register" else None,
    )
    if res.get("ok"):
        res["action"] = act
        res["delay_sec"] = delay
        _append_audit(data_dir, {"action": f"rmm_safe_mode_{act}", "agent_id": agent_id, "actor": actor, "delay_sec": delay})
    return res


def queue_agent_reboot(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    delay_sec: int = 60,
    allow_defer: bool = False,
    max_snooze: int = 3,
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_name = str(ag.get("os") or "")
    if allow_defer and os_kind(os_name) == "windows":
        ms = max(1, min(5, int(max_snooze or 3)))
        shell = "powershell"
        script = (
            "$rp = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'\n"
            "if (-not (Test-Path $rp)) { New-Item -Path $rp -Force | Out-Null }\n"
            "Set-ItemProperty -Path $rp -Name PendingReboot -Type DWord -Value 1\n"
            "Set-ItemProperty -Path $rp -Name RebootAfterEpoch -Type QWord -Value ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds())\n"
            "Set-ItemProperty -Path $rp -Name RebootSnoozeCount -Type DWord -Value 0\n"
            f"Set-ItemProperty -Path $rp -Name RebootMaxSnooze -Type DWord -Value {ms}\n"
            f"Write-Output 'Workstation reboot deferral prompt armed (max {ms} snoozes).'\n"
        )
    else:
        shell, script = build_reboot_script(os_name, actor, delay_sec)
    res = dispatch_signed_command(
        data_dir, agent_id, script, shell=shell, script_name="Restart computer (deferrable)" if allow_defer else "Restart computer", timeout_sec=60, actor=actor, inject_sdk=False,
        wait_sec=RESTART_WAIT_SEC,
    )
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_reboot_queued", "agent_id": agent_id, "actor": actor, "delay_sec": delay_sec, "allow_defer": bool(allow_defer)})
    return res


def get_command_statuses(data_dir: Path, cmd_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Status and exit code of the given commands (only those still in the command history)."""
    wanted = {str(c) for c in (cmd_ids or []) if c}
    if not wanted:
        return {}
    with _STATE_LOCK:
        cmds = _load_state(data_dir).get("commands", {}) or {}
        return {
            cid: {"status": str(c.get("status") or ""), "exit_code": c.get("exit_code"), "completed_at": c.get("completed_at") or "",
                  "never_sent": bool(c.get("never_sent"))}
            for cid, c in cmds.items()
            if cid in wanted and isinstance(c, dict)
        }


def _last_part(text: Any, limit: int) -> str:
    """The end of a long output: that is where a script says how it went."""
    s = str(text or "")
    return s if len(s) <= limit else "[…]\n" + s[-(limit - 4):]


def submit_command_result(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    cmd_id = str(body.get("cmd_id") or "").strip()
    if not cmd_id:
        return {"ok": False, "error": "Missing cmd_id"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmd = st.get("commands", {}).get(cmd_id)
        if not cmd or cmd.get("agent_id") != agent_id:
            return {"ok": False, "error": "Command not found for this agent"}
        if cmd.get("status") in ("completed", "failed", "cancelled"):
            # Sent again because our first answer got lost: what follows from a result happens once.
            return {"ok": True, "cmd_id": cmd_id, "status": cmd["status"], "ignored": True}
        exit_code = int(body.get("exit_code") if body.get("exit_code") is not None else -1)
        cmd["status"] = "completed" if exit_code == 0 else "failed"
        cmd["exit_code"] = exit_code
        cmd["stdout"] = _last_part(body.get("stdout"), 32000)
        cmd["stderr"] = _last_part(body.get("stderr"), 16000)
        cmd["duration_ms"] = int(body.get("duration_ms") or 0)
        cmd["completed_at"] = _now_iso()
        cmd["finished_ts"] = time.time()
        if cmd.get("script_shown"):
            # The agent has run it: keep only the copy without the secret values.
            cmd["script"] = cmd["script_shown"]
        known_failure = False
        if cmd.get("background"):
            # Of a repeating check only the last failure stays, and none once it works again.
            for cid in [cid for cid, c in st["commands"].items() if cid != cmd_id and c.get("background") and c.get("agent_id") == agent_id
                        and c.get("script_name") == cmd.get("script_name") and c.get("status") in ("failed", "timed_out")]:
                st["commands"].pop(cid)
                known_failure = True
            if exit_code == 0:
                st["commands"].pop(cmd_id)
        _save_state(data_dir, st)
        if not cmd.get("background") or (exit_code != 0 and not known_failure):
            _append_audit(data_dir, {
                "action": "command_completed",
                "cmd_id": cmd_id,
                "agent_id": agent_id,
                "exit_code": exit_code,
                "duration_ms": cmd["duration_ms"],
            })
        result = {"ok": True, "cmd_id": cmd_id, "status": cmd["status"]}
        log_fields = {"status": cmd["status"], "exit_code": exit_code, "stdout": cmd["stdout"], "stderr": cmd["stderr"], "duration_ms": cmd["duration_ms"]}
    _slog.log_update(data_dir, cmd_id, ended=True, **log_fields)
    try:
        from lannoc_rmm_command_effects import command_ended
        command_ended(data_dir, cmd, exit_code == 0, cmd["stderr"] or cmd["stdout"])
    except Exception as exc:
        _append_audit(data_dir, {"action": "command_effect_failed", "cmd_id": cmd_id, "agent_id": agent_id, "error": str(exc)[:300]})
    if exit_code != 0:
        _live_launch_failed(data_dir, cmd_id, cmd["stderr"] or cmd["stdout"])
    _app_uninstall_finished(data_dir, agent_id, cmd_id, exit_code, cmd.get("stderr") or cmd.get("stdout") or "")
    try:
        _maybe_auto_remediate(data_dir, agent_id, cmd, exit_code)
    except Exception:
        pass
    try:
        tick_rolling_runs(data_dir)
    except Exception:
        pass
    return result


def _live_launch_failed(data_dir: Path, cmd_id: str, detail: str) -> None:
    """The helper of a live session could not start on the endpoint: end the waiting session and say why."""
    _pty_launch_failed(cmd_id, detail)
    with _RD_LOCK:
        rd = [sid for sid, s in _RD_SESSIONS.items() if s.get("launch_cmd_id") == cmd_id and not s.get("agent_seen_ts") and not _rd_over(s)]
    for sid in rd:
        stop_rd_session(data_dir, sid, actor="agent", status="failed", error=(detail or "").strip()[-1500:])
    from lannoc_file_relay import launch_failed
    launch_failed(cmd_id, detail)


def _pty_launch_failed(cmd_id: str, detail: str) -> None:
    with _PTY_LOCK:
        for s in _PTY_SESSIONS.values():
            if s.get("launch_cmd_id") != cmd_id or s.get("stop") or s.get("next_seq", 1) > 1:
                continue
            s["stop"] = True
            s["status"] = "failed"
            s["error"] = (detail or "").strip()[-1500:] or "The terminal relay could not start on the endpoint."
            _PTY_COND.notify_all()
            _pty_log_end(s)


# ---------------------------------------------------------------------------
# Queries, Script Library & Installers
# ---------------------------------------------------------------------------
def known_rmm_sites(data_dir: Path, allowed_customers: set[str] | None = None) -> list[tuple[str, str]]:
    """(site, source) pairs from RMM customers and endpoints, limited to the customers a role may see."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
    out: list[tuple[str, str]] = []
    for c in st.get("customers") or []:
        if not isinstance(c, dict) or (allowed_customers is not None and str(c.get("id") or "") not in allowed_customers):
            continue
        for s in c.get("sites") or []:
            out.append((str(s or ""), "rmm_customer"))
    for ag in (st.get("agents") or {}).values():
        if not isinstance(ag, dict) or (allowed_customers is not None and str(ag.get("customer_id") or "") not in allowed_customers):
            continue
        out.append((str(ag.get("site") or ""), "rmm_endpoint"))
    return out


def is_agent_online(ag: dict[str, Any], now: float | None = None) -> bool:
    return not ag.get("revoked") and (time.time() if now is None else now) - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC


UNINSTALL_QUIET_SEC = 150  # agents check in every 30 seconds


def _drop_uninstalled(data_dir: Path, st: dict[str, Any], now: float) -> bool:
    """Removes endpoints that got their uninstall order and have not checked in since (call under _STATE_LOCK and save)."""
    gone = [aid for aid, ag in (st.get("agents") or {}).items()
            if ag.get("uninstall_delivered_at") and now - float(ag.get("last_seen_ts") or 0) > UNINSTALL_QUIET_SEC]
    for aid in gone:
        ag = st["agents"].pop(aid)
        _event_log.forget(data_dir, aid)
        _append_audit(data_dir, {"action": "agent_uninstalled", "agent_id": aid, "hostname": ag.get("hostname", "")})
    return bool(gone)


def list_rmm_agents(data_dir: Path) -> dict[str, Any]:
    end_overdue_commands(data_dir)
    with _STATE_LOCK:
        # Its own copy, not the cache: the answer holds most of the state, and copying that out costs more than parsing it.
        st = _load_state(data_dir)
        now = time.time()
        if _drop_uninstalled(data_dir, st, now):
            _save_state(data_dir, st)
        out: list[dict[str, Any]] = []
        for ag in st.get("agents", {}).values():
            online = is_agent_online(ag, now)
            # Strip sensitive token_hash, signing_key & escrow_recovery_key from API output
            safe = {k: v for k, v in ag.items() if k not in ("token_hash", "signing_key", "escrow_recovery_key")}
            pend = (ag.get("inventory") or {}).get("uninstalling")
            if isinstance(pend, dict) and pend:
                # Only uninstalls whose command is still on its way count (older cancelled ones were left behind).
                live = {cid: v for cid, v in pend.items()
                        if str(((st.get("commands") or {}).get(cid) or {}).get("status") or "") in ("queued", "dispatched", "running")}
                if len(live) != len(pend):
                    safe["inventory"] = {**(ag.get("inventory") or {}), "uninstalling": live}
            safe["has_escrow_key"] = bool(ag.get("escrow_recovery_key"))
            safe["online"] = online
            if isinstance(safe.get("warranty"), dict) and safe["warranty"]:
                from lannoc_hardware_warranty import with_status
                safe["warranty"] = with_status(safe["warranty"])
            safe["os_eol"] = evaluate_os_eol(str(ag.get("os") or ""), str((ag.get("inventory") or {}).get("os_build") or ""))
            if isinstance(safe.get("fim_baseline"), dict):
                safe["fim_baseline"] = {
                    fp: {"sha256": str(meta.get("sha256") or ""), "updated_at": str(meta.get("accepted_at") or meta.get("ts") or ""), "missing": bool(meta.get("missing"))}
                    for fp, meta in safe["fim_baseline"].items()
                    if isinstance(meta, dict)
                }
            if safe.get("fim_events"):  # the file's whole text is only kept for accepting the change
                safe["fim_events"] = [{k: v for k, v in e.items() if k != "new_content"} for e in safe["fim_events"] if isinstance(e, dict)]
            safe["fim_default_paths"] = list(_DEFAULT_FIM_PATHS_WIN if os_kind(str(ag.get("os") or "")) == "windows" else _DEFAULT_FIM_PATHS_POSIX)
            eff_fim, eff_src = _resolve_fim_paths_for_agent(st, str(ag.get("agent_id") or ""), ag)
            safe["fim_effective_paths"] = eff_fim
            safe["fim_paths_source"] = eff_src
            try:
                import lannoc_rmm_services as _rmm_svc
                wl = _rmm_svc.get_effective_service_watchlist(st, str(ag.get("agent_id") or ""), data_dir)
                safe["service_watchlist"] = wl
            except Exception:
                safe["service_watchlist"] = {"watched": [], "ignored": [], "effective_watched": [], "effective_ignored": []}
            safe["service_inventory"] = ag.get("service_inventory") if isinstance(ag.get("service_inventory"), dict) else {}
            safe["watched_services_down"] = ag.get("watched_services_down") if isinstance(ag.get("watched_services_down"), list) else []
            out.append(safe)
        out.sort(key=lambda x: (not x["online"], str(x.get("hostname") or "").lower()))
        recent_cmds = [
            {**{k: v for k, v in c.items() if k != "script_shown"}, "script": c["script_shown"]} if c.get("script_shown") else c
            for c in [c for c in st.get("commands", {}).values() if not _quiet(c)][-40:]
        ]
        recent_cmds.reverse()
        pol_out = st.get("auto_update") or _default_update_policy()
    if pol_out.get("enabled", True):
        _maybe_auto_refresh_release(data_dir)
    return {"ok": True, "agents": out, "commands": recent_cmds, "auto_update": public_update_policy(pol_out)}


_LAST_AUTO_REFRESH_TS: float = 0.0


def _maybe_auto_refresh_release(data_dir: Path, min_interval_sec: float = 1800.0) -> None:
    """Refresh auto_update.target_version & SHA256SUMS from GitHub Releases automatically every 30m."""
    global _LAST_AUTO_REFRESH_TS
    now = time.time()
    if now - _LAST_AUTO_REFRESH_TS < min_interval_sec:
        return
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        pol = st.get("auto_update") or _default_update_policy()
        if not pol.get("enabled", True):
            return
        repo = str(pol.get("repo") or "stsfin/lannoc")
    _LAST_AUTO_REFRESH_TS = now
    import threading

    def _refresh() -> None:
        try:
            fetch_github_agent_release(data_dir, repo=repo)
        except Exception as exc:  # network/GitHub errors must not kill the caller; record them
            _append_audit(data_dir, {"action": "rmm_release_refresh_failed", "repo": repo, "error": str(exc)[:300], "actor": "system"})

    threading.Thread(target=_refresh, name="lannoc-rmm-release-refresh", daemon=True).start()


def clear_command_history(data_dir: Path, agent_id: str = "", actor: str = "admin") -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmds = st.get("commands") or {}
        before = len(cmds)
        # What still waits or runs is no history: it would vanish without being run, or its result would have no place.
        st["commands"] = {cid: c for cid, c in cmds.items() if c.get("status") in ("queued", "dispatched", "running") or (aid and c.get("agent_id") != aid)}
        removed = before - len(st["commands"])
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_command_history_cleared", "agent_id": aid or "all", "removed": removed, "actor": actor})
    return {"ok": True, "removed": removed}


def _drop_uninstalling(st: dict[str, Any], cmd: dict[str, Any]) -> None:
    """An app uninstall that was cancelled or timed out is no longer "Uninstalling…" in the apps list."""
    ag = (st.get("agents") or {}).get(str(cmd.get("agent_id") or ""))
    pend = ((ag or {}).get("inventory") or {}).get("uninstalling")
    if isinstance(pend, dict):
        pend.pop(str(cmd.get("cmd_id") or ""), None)


def _take_back(st: dict[str, Any], cmd: dict[str, Any] | None, actor: str) -> bool:
    """Cancels a command that the agent has not fetched yet (call under _STATE_LOCK and save)."""
    if not cmd or cmd.get("status") != "queued":
        return False
    cmd.update(status="cancelled", cancelled_at=_now_iso(), cancelled_by=actor)
    _drop_uninstalling(st, cmd)
    return True


def cancel_queued_command(data_dir: Path, cmd_id: str = "", agent_id: str = "", actor: str = "admin") -> dict[str, Any]:
    """Cancel commands that are still waiting for the agent's next check-in: one by cmd_id, or all of an
    agent's queued commands. A command already sent to the agent cannot be recalled (it is signed and may
    be running), so only status "queued" is cancelled."""
    cid = str(cmd_id or "").strip()
    aid = str(agent_id or "").strip()
    if not cid and not aid:
        return {"ok": False, "error": "Missing cmd_id or agent_id"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmds = st.get("commands") or {}
        if cid:
            c = cmds.get(cid)
            if not c:
                return {"ok": False, "error_key": "v63ErrGone", "error": "Unknown command"}
            if c.get("status") != "queued":
                return {"ok": False, "error_key": "v64CmdCancelTooLate", "error": "Already sent to the agent, it can no longer be cancelled", "status": c.get("status")}
            targets = [c]
        else:
            targets = [c for c in cmds.values() if c.get("agent_id") == aid and c.get("status") == "queued"]
        for c in targets:
            _take_back(st, c, actor)
        if targets:
            _save_state(data_dir, st)
    for c in targets:
        _slog.log_update(data_dir, str(c.get("cmd_id") or ""), ended=True, status="cancelled", cancelled_by=actor)
        _append_audit(data_dir, {"action": "rmm_command_cancelled", "cmd_id": c.get("cmd_id"), "agent_id": c.get("agent_id"), "script_name": c.get("script_name"), "actor": actor})
    return {"ok": True, "cancelled": len(targets)}


def request_force_agent_update(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        pol = st.get("auto_update") or _default_update_policy()
        has_bins = bool(pol.get("target_version") and (pol.get("binaries") or {}))
    # Refresh latest GitHub release metadata if binaries aren't cached yet
    if not has_bins:
        try:
            fetch_github_agent_release(data_dir)
        except Exception:
            pass
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        pol = st.get("auto_update") or _default_update_policy()
        tgt = str(pol.get("target_version") or "").strip().lstrip("v")
        ag["force_update_requested"] = True
        ag["force_update_requested_at"] = _now_iso()
        _save_state(data_dir, st)
        hostname = str(ag.get("hostname") or agent_id)
    _append_audit(data_dir, {"action": "rmm_force_update_requested", "agent_id": agent_id, "hostname": hostname, "target_version": tgt, "actor": actor})
    return {"ok": True, "agent_id": agent_id, "target_version": tgt, "message_key": "v58ForceUpdQueued", "message": f"Signed force-update queued for {hostname} (target v{tgt or 'latest'}) on next heartbeat."}


def get_update_policy(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "policy": _private_copy(st.get("auto_update") or _default_update_policy())}


def public_update_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """The policy for the console: whether an uninstall PIN is set, not its hash (a short PIN is quickly guessed from it)."""
    return {**{k: v for k, v in policy.items() if k != "win_uninstall_pin_hash"}, "win_uninstall_pin_set": bool(policy.get("win_uninstall_pin_hash"))}


def save_update_policy(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        pol = _default_update_policy()
        pol.update(st.get("auto_update") or {})
        if "enabled" in body:
            pol["enabled"] = bool(body.get("enabled"))
        if "target_version" in body:
            pol["target_version"] = str(body.get("target_version") or "").strip().lstrip("v")[:32]
        if "repo" in body and str(body.get("repo") or "").strip():
            repo = str(body.get("repo")).strip()
            if not re.fullmatch(r"[A-Za-z0-9-]{1,39}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}", repo):
                return {"ok": False, "error_key": "v90ErrRepo", "error": "Write the GitHub repository as owner/name."}
            pol["repo"] = repo
        if "win_show_tray_icon" in body:
            pol["win_show_tray_icon"] = bool(body.get("win_show_tray_icon"))
        if "win_tray_icon_path" in body:
            pol["win_tray_icon_path"] = str(body.get("win_tray_icon_path") or r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico").strip()[:260]
        if "win_tray_theme" in body and isinstance(body.get("win_tray_theme"), dict):
            pol["win_tray_theme"] = _sanitize_tray_theme(body.get("win_tray_theme"))
        else:
            pol["win_tray_theme"] = _sanitize_tray_theme(pol.get("win_tray_theme"))
        if body.get("clear_win_uninstall_pin"):
            pol["win_uninstall_pin_hash"] = ""
        elif str(body.get("win_uninstall_pin") or "").strip():
            raw_pin = str(body.get("win_uninstall_pin")).strip()[:64]
            pol["win_uninstall_pin_hash"] = _sha256_hex(raw_pin)
        pol["win_uninstall_pin_set"] = bool(pol.get("win_uninstall_pin_hash"))
        if isinstance(body.get("binaries"), dict):
            bins = pol.setdefault("binaries", {})
            for plat in ("linux-x86_64", "linux-aarch64", "linux-arm", "windows-x86_64", "windows-aarch64", "macos-x86_64", "macos-aarch64"):
                if isinstance(body["binaries"].get(plat), dict):
                    b = body["binaries"][plat]
                    bins[plat] = {
                        "url": str(b.get("url") or "").strip()[:512],
                        "sha256": str(b.get("sha256") or "").strip().lower()[:64],
                    }
        st["auto_update"] = pol
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "auto_update_policy_saved",
            "enabled": pol["enabled"],
            "target_version": pol["target_version"],
        })
        return {"ok": True, "policy": pol}


_AGENT_PLATFORM_SUFFIXES: dict[str, str] = {
    "linux-x86_64": "linux-x86_64",
    "linux-aarch64": "linux-aarch64",
    "linux-arm": "linux-armv6",
    "windows-x86_64": "windows-x86_64.exe",
    "windows-aarch64": "windows-aarch64.exe",
    "macos-x86_64": "macos-x86_64",
    "macos-aarch64": "macos-aarch64",
}
_AGENT_NAME_PREFIXES: tuple[str, ...] = ("z9-agent-", "lannoc-agent-")
_AGENT_SUMS_FILES: tuple[str, ...] = ("z9-agent-SHA256SUMS.txt", "lannoc-agent-SHA256SUMS.txt")


def _resolve_release_binaries(
    clean_repo: str,
    tag: str,
    assets: dict[str, str],
    sha_map: dict[str, str],
) -> dict[str, dict[str, str]]:
    """Map each platform to its download URL and SHA-256, preferring z9-agent-* over lannoc-agent-*."""
    bins: dict[str, dict[str, str]] = {}
    for plat, suffix in _AGENT_PLATFORM_SUFFIXES.items():
        candidates = [f"{prefix}{suffix}" for prefix in _AGENT_NAME_PREFIXES]
        # A program without a checksum cannot be installed, so one that has it goes first.
        chosen = next((c for c in candidates if c in assets and c in sha_map), "") or next((c for c in candidates if c in assets or c in sha_map), candidates[-1])
        bins[plat] = {
            "url": assets.get(chosen, f"https://github.com/{clean_repo}/releases/download/{tag}/{chosen}" if tag else ""),
            "sha256": sha_map.get(chosen, ""),
        }
    return bins


def fetch_github_agent_release(data_dir: Path, repo: str = "", timeout: float = 12.0) -> dict[str, Any]:
    """Fetch latest GitHub Release tag and z9-agent / lannoc-agent SHA256SUMS.txt to populate signed auto-update hashes."""
    clean_repo = (repo or str(get_update_policy(data_dir)["policy"].get("repo") or "stsfin/lannoc")).strip().strip("/")
    api_url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(api_url, headers={"User-Agent": "LAN-NOC-RMM/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rel = json.loads(r.read().decode("utf-8"))
    tag = str(rel.get("tag_name") or "").strip()
    ver = tag.lstrip("v")
    assets = {str(a.get("name") or ""): str(a.get("browser_download_url") or "") for a in (rel.get("assets") or [])}
    sha_map: dict[str, str] = {}
    # Read legacy sums first, then z9-agent sums so z9-agent entries take precedence if both exist.
    for sums_name in reversed(_AGENT_SUMS_FILES):
        sums_url = assets.get(sums_name, "")
        if not sums_url:
            continue
        sreq = urllib.request.Request(sums_url, headers={"User-Agent": "LAN-NOC-RMM/1.0"})
        with urllib.request.urlopen(sreq, timeout=timeout) as sr:
            for line in sr.read().decode("utf-8", "replace").splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and len(parts[0]) == 64:
                    sha_map[parts[1].lstrip("*")] = parts[0].lower()

    bins = _resolve_release_binaries(clean_repo, tag, assets, sha_map)

    with _STATE_LOCK:
        st = _load_state(data_dir)
        pol = _default_update_policy()
        pol.update(st.get("auto_update") or {})
        pol["repo"] = clean_repo
        if ver:
            pol["target_version"] = ver
        pol["last_checked_at"] = _now_iso()
        pol["binaries"] = bins
        st["auto_update"] = pol
        _save_state(data_dir, st)
        return {"ok": True, "tag": tag, "policy": public_update_policy(pol), "found_checksums": len(sha_map)}


def list_script_library(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        custom = st.get("custom_scripts") or []
        return {"ok": True, "scripts": BUILTIN_RMM_SCRIPTS + _private_copy(custom)}


def _script_too_long(script: str, shell: str) -> dict[str, Any] | None:
    """The refusal when a saved script would not fit a command together with the scripting helpers. Cutting it off
    would run half of it."""
    room = MAX_SCRIPT_CHARS - len(build_script_preamble("powershell" if shell == "powershell" else "bash"))
    if len(script) <= room:
        return None
    return {"ok": False, "error_key": "v86ErrScriptTooLong", "error_params": {"max": room}, "error": f"Script is too long: the limit is {room} characters."}


def save_custom_script(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    script = str(body.get("script") or "").strip()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
    if not script:
        return {"ok": False, "error_key": "v84ErrScriptReq", "error": "Script content is required"}
    too_long = _script_too_long(script, str(body.get("shell") or "bash").strip().lower())
    if too_long:
        return too_long
    with _STATE_LOCK:
        st = _load_state(data_dir)
        custom = st.setdefault("custom_scripts", [])
        sid = str(body.get("id") or ("custom_" + secrets.token_hex(6))).strip()
        rec = {
            "id": sid,
            "name": name,
            "os": str(body.get("os") or "linux").strip().lower(),
            "shell": str(body.get("shell") or "bash").strip().lower(),
            "category": str(body.get("category") or "custom").strip().lower()[:32],
            "description": str(body.get("description") or "").strip()[:240],
            "script": script,
            "builtin": False,
        }
        custom[:] = [c for c in custom if c.get("id") != sid]
        custom.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "custom_script_saved", "script_id": sid, "name": name, "actor": actor})
        return {"ok": True, "script": rec}


def delete_custom_script(data_dir: Path, script_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("custom_scripts", []))
        st["custom_scripts"] = [c for c in st.get("custom_scripts", []) if c.get("id") != script_id]
        gone = len(st["custom_scripts"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "custom_script_deleted", "script_id": script_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def read_rmm_audit(data_dir: Path, limit: int = 80) -> list[dict[str, Any]]:
    ap = _audit_path(data_dir)
    if not ap.exists():
        return []
    lines = ap.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[dict[str, Any]] = []
    for ln in reversed(lines[-max(1, min(limit, 500)):]):
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def query_agent_events(
    data_dir: Path,
    agent_id: str = "",
    log_name: str = "",
    level: str = "",
    event_id: str = "",
    source: str = "",
    q: str = "",
    limit: int = 100,
    only_agents: set[str] | None = None,
) -> dict[str, Any]:
    """Events of one or all endpoints, newest first. only_agents: the endpoints the caller may see (None = all)."""
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        agents = st.get("agents") or {}
        ln_f = (log_name or "").strip().lower()
        lv_f = (level or "").strip().lower()
        eid_f = str(event_id or "").strip()
        src_f = (source or "").strip().lower()
        q_f = (q or "").strip().lower()

        matched: list[dict[str, Any]] = []
        for aid, ag in agents.items():
            if agent_id and aid != agent_id and str(ag.get("hostname") or "").lower() != agent_id.lower():
                continue
            if only_agents is not None and aid not in only_agents:
                continue
            tel = ag.get("telemetry") or {}
            raw_evts = _event_log.read(data_dir, aid, tel)
            if raw_evts is None:
                raw_evts = []
                # Agents that send no event log: rows from their short list of errors. It has no times, and the time of the
                # check-in would make every old error look new at each one.
                for s in tel.get("critical_events") or []:
                    txt = str(s)
                    eid_m = txt.split(":", 1)[0].strip() if ":" in txt else ""
                    raw_evts.append({
                        "time": "",
                        "log": "System",
                        "level": "Error",
                        "event_id": eid_m if eid_m.isdigit() else "",
                        "source": txt.split(":", 1)[1].split(" - ", 1)[0].strip()[:60] if ":" in txt else "",
                        "message": txt,
                    })
            for ev in raw_evts:
                if not isinstance(ev, dict):
                    continue
                ev_log = str(ev.get("log") or "System")
                ev_lvl = str(ev.get("level") or "Error")
                ev_id = str(ev.get("event_id") or "")
                ev_src = str(ev.get("source") or "")
                ev_msg = str(ev.get("message") or "")
                if ln_f and ln_f != "all" and ev_log.lower() != ln_f:
                    continue
                if lv_f and lv_f != "all" and ev_lvl.lower() != lv_f:
                    continue
                if eid_f and ev_id != eid_f:
                    continue
                if src_f and src_f not in ev_src.lower():
                    continue
                if q_f and q_f not in f"{ev_id} {ev_src} {ev_msg} {ev_log}".lower():
                    continue
                matched.append({
                    "agent_id": aid,
                    "hostname": ag.get("hostname") or aid,
                    "time": str(ev.get("time") or ""),
                    "log": ev_log,
                    "level": ev_lvl,
                    "event_id": ev_id,
                    "source": ev_src,
                    "message": ev_msg[:500],
                })
        matched.sort(key=lambda e: e["time"], reverse=True)
        return {"ok": True, "events": matched[:max(1, min(int(limit or 100), 300))], "total": len(matched)}


# ---------------------------------------------------------------------------
# Asset Groups & Scheduled Script / Flow Runs (Single Asset or Asset Group)
# ---------------------------------------------------------------------------
def os_kind(os_name: Any) -> str:
    """windows / macos / linux. The Rust agent reports "macos", the Python agent sys.platform ("darwin")."""
    o = str(os_name or "").strip().lower()
    if "mac" in o or "darwin" in o:
        return "macos"
    if o.startswith("win"):
        return "windows"
    return "linux" if o else ""


def shell_fits_os(shell: str, os_name: Any) -> bool:
    """A PowerShell script only on Windows, a bash/sh script only off Windows (the agent has no other mapping)."""
    sh = str(shell or "").strip().lower()
    if not sh:
        return True
    is_win = os_kind(os_name) == "windows"
    return is_win if sh in ("powershell", "pwsh", "cmd") else not is_win


def resolve_group_agent_ids(state: dict[str, Any], group: dict[str, Any]) -> list[str]:
    agents = state.get("agents") or {}
    ids: set[str] = set()
    for aid in group.get("agent_ids") or []:
        ag = agents.get(aid)
        if ag and not ag.get("revoked"):
            ids.add(aid)
    os_f = str(group.get("os_filter") or "").strip().lower()
    site_f = str(group.get("site_filter") or "").strip().lower()
    cust_f = str(group.get("customer_id") or "").strip()
    role_f = str(group.get("role_filter") or "").strip().lower()
    if os_f or site_f or cust_f or role_f:
        for aid, ag in agents.items():
            if ag.get("revoked"):
                continue
            if os_f and os_kind(ag.get("os")) != os_kind(os_f):
                continue
            if site_f and str(ag.get("site") or "").lower() != site_f:
                continue
            if cust_f and str(ag.get("customer_id") or "") != cust_f:
                continue
            if role_f and str(ag.get("device_role") or "workstation").lower() != role_f:
                continue
            ids.add(aid)
    return sorted(ids)


def list_asset_groups(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        groups = []
        for g in st.get("asset_groups") or []:
            g_copy = dict(g)
            g_copy["resolved_agent_ids"] = resolve_group_agent_ids(st, g)
            g_copy["member_count"] = len(g_copy["resolved_agent_ids"])
            groups.append(g_copy)
        return {"ok": True, "groups": _private_copy(groups)}


def save_asset_group(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Group name is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = st.setdefault("asset_groups", [])
        gid = str(body.get("id") or ("grp_" + secrets.token_hex(6))).strip()
        existing_grp = next((g for g in groups if g.get("id") == gid), None)
        rec = {
            "id": gid,
            "name": name,
            "description": str(body.get("description") or "").strip()[:240],
            "os_filter": str(body.get("os_filter") or "").strip().lower()[:24],
            "site_filter": str(body.get("site_filter") or "").strip()[:64],
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "role_filter": str(body.get("role_filter") or "").strip().lower()[:24],
            "agent_ids": [str(x).strip() for x in (body.get("agent_ids") or []) if str(x).strip()],
            "fim_paths": [str(p).strip()[:260] for p in ((body if "fim_paths" in body else existing_grp or {}).get("fim_paths") or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20],
            # Set in the Services window, not in the group form: keep them.
            **{k: existing_grp[k] for k in ("watched_services", "ignored_services") if existing_grp and k in existing_grp},
            "updated_at": _now_iso(),
        }
        groups[:] = [g for g in groups if g.get("id") != gid]
        groups.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "asset_group_saved", "group_id": gid, "name": name})
        rec_out = dict(rec)
        rec_out["resolved_agent_ids"] = resolve_group_agent_ids(st, rec)
        rec_out["member_count"] = len(rec_out["resolved_agent_ids"])
        return {"ok": True, "group": rec_out}


def delete_asset_group(data_dir: Path, group_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("asset_groups") or [])
        st["asset_groups"] = [g for g in (st.get("asset_groups") or []) if g.get("id") != group_id]
        gone = len(st["asset_groups"]) < before
        if gone:
            # A schedule without its group has nothing to run on.
            for s in st.get("schedules") or []:
                if s.get("target_type") == "group" and s.get("target_id") == group_id:
                    s["enabled"] = False
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "asset_group_deleted", "group_id": group_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def _target_gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "v90SchedGone", "error": "The group or endpoint no longer exists."}


def dispatch_to_target(
    data_dir: Path,
    target_type: str,
    target_id: str,
    script: str,
    shell: str = "",
    script_name: str = "",
    actor: str = "admin",
    once_key: str = "",
) -> dict[str, Any]:
    """Dispatch a signed script to either a single agent or every opted-in member of an Asset Group."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if target_type == "group":
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == target_id), None)
            if not grp:
                return _target_gone()
            aids = resolve_group_agent_ids(st, grp)
        else:
            aids = [target_id]
        if target_type != "group" and target_id not in (st.get("agents") or {}):
            return _target_gone()
        os_by_id = {aid: (st.get("agents", {}).get(aid) or {}).get("os") for aid in aids}

    dispatched: list[str] = []
    skipped: list[dict[str, str]] = []
    for aid in aids:
        # A mixed-OS group gets the script only on members that can run its shell.
        if not shell_fits_os(shell, os_by_id.get(aid)):
            skipped.append({"agent_id": aid, "reason": f"{shell} script skipped on {os_kind(os_by_id.get(aid)) or 'unknown OS'}"})
            continue
        r = dispatch_signed_command(data_dir, aid, script, shell=shell, script_name=script_name, actor=actor, log_as_script=True, once_key=once_key)
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped")})
    return {"ok": len(dispatched) > 0 or len(aids) == 0, "dispatched": dispatched, "skipped": skipped, "count": len(dispatched)}


def _normalize_patch_policy(raw: Any) -> dict[str, Any]:
    p = raw if isinstance(raw, dict) else {}

    def _clean_list(val: Any) -> list[str]:
        if isinstance(val, str):
            items = [x.strip() for x in re.split(r"[,\r\n]+", val) if x.strip()]
        elif isinstance(val, list):
            items = [str(x or "").strip() for x in val if str(x or "").strip()]
        else:
            items = []
        return sorted({x[:128] for x in items if _SAFE_PKG_RE.fullmatch(x[:128])})[:100]

    lmode = str(p.get("linux_mode") or "all").strip().lower()
    if lmode not in ("all", "security_only"):
        lmode = "all"
    return {
        "win_exclude_service_packs": bool(p.get("win_exclude_service_packs", True)),
        "win_exclude_feature_updates": bool(p.get("win_exclude_feature_updates", True)),
        "win_exclude_drivers": bool(p.get("win_exclude_drivers", True)),
        "win_exclude_firmware": bool(p.get("win_exclude_firmware", True)),
        "win_exclude_previews": bool(p.get("win_exclude_previews", True)),
        "win_exclude_kbs": _clean_list(p.get("win_exclude_kbs")),
        "win_auto_reboot": bool(p.get("win_auto_reboot", False)),
        "win_reboot_defer": bool(p.get("win_reboot_defer", False)),
        "win_max_snooze": max(1, min(5, int(p.get("win_max_snooze") or 3))),
        "linux_mode": lmode,
        "linux_exclude_packages": _clean_list(p.get("linux_exclude_packages")),
        "linux_exclude_kernel": bool(p.get("linux_exclude_kernel", False)),
        "linux_auto_reboot": bool(p.get("linux_auto_reboot", False)),
        "rolling": bool(p.get("rolling", False)),
        "rolling_wait_sec": max(60, min(1800, int(p.get("rolling_wait_sec") or 300))),
        "wake_before_patch": bool(p.get("wake_before_patch", False)),
        "shutdown_after_patch": str(p.get("shutdown_after_patch") or "").strip().lower()
        if str(p.get("shutdown_after_patch") or "").strip().lower() in ("", "shutdown", "sleep") else "",
    }


def _apt_hold_sh(exact: list[str], kernel: bool = False, indent: str = "  ") -> str:
    """apt-mark hold the excluded packages and unhold the ones LAN NOC held earlier that are no longer
    excluded (holds used to stay forever). LAN NOC's own holds are remembered in /var/lib/lannoc-agent."""
    pkgs = " ".join(p for p in exact if p and "*" not in p and ":" not in p)
    lines = [
        "HF=/var/lib/lannoc-agent/apt-holds; mkdir -p /var/lib/lannoc-agent",
        f"NEW='{pkgs}'",
    ]
    if kernel:
        lines.append("NEW=\"$NEW $(dpkg -l 'linux-image-*' 'linux-headers-*' 2>/dev/null | awk '/^ii/{print $2}' | tr '\\n' ' ')\"")
    lines += [
        "for p in $(cat \"$HF\" 2>/dev/null); do case \" $NEW \" in *\" $p \"*) ;; *) apt-mark unhold \"$p\" >/dev/null 2>&1 || true ;; esac; done",
        # One by one: apt-mark holds none of them when it does not know one of the names.
        "for p in $NEW; do apt-mark hold \"$p\" >/dev/null 2>&1 || true; done",
        "printf '%s\\n' $NEW > \"$HF\"",
    ]
    return "".join(indent + ln + "\n" for ln in lines)


def _update_all_sh(blocked: list[str], security_only: bool = False) -> dict[str, str]:
    """Shell lines that update everything but the blocked packages, for the managers without an option for that on
    the command line. Ids are the ones of the update scan: flatpak apps and snaps carry their kind in front."""
    apps = {kind: [b[len(kind) + 1:] for b in blocked if b.startswith(kind + ":")] for kind in ("flatpak", "snap")}
    pkgs = [b for b in blocked if ":" not in b]
    skip = "|".join(pkgs)  # checked by _SAFE_PKG_RE, plus our own kernel patterns with a *
    zyp = "zypper --non-interactive patch --category security" if security_only else "zypper --non-interactive update"
    out = {
        "apk": "apk update && apk upgrade",
        "zypper": zyp,
        "pacman": "pacman -Syu --noconfirm" + (" --ignore '" + ",".join(pkgs) + "'" if pkgs else ""),
        "flatpak": "flatpak update -y || true",
        "snap": "snap refresh || true",
    }
    if pkgs:
        out["apk"] = ("apk update; K=''; for p in $(apk version -q -l '<'); do case \"$p\" in " + skip + ") ;; *) K=\"$K $p\" ;; esac; done; "
                      "if [ -n \"$K\" ]; then apk upgrade $K; fi")
        # Only locks that were not there before are taken off again.
        out["zypper"] = ("L=''; set -f; for p in " + " ".join(pkgs) + "; do zypper --non-interactive locks 2>/dev/null | grep -qF \" $p \" || L=\"$L $p\"; done; "
                         "for p in $L; do zypper --non-interactive addlock \"$p\" >/dev/null 2>&1 || true; done; Z=0; " + zyp + " || Z=$?; "
                         "for p in $L; do zypper --non-interactive removelock \"$p\" >/dev/null 2>&1 || true; done; set +f; [ \"$Z\" = 0 ] || exit \"$Z\"")
    if apps["flatpak"]:
        out["flatpak"] = ("for p in $(flatpak remote-ls --updates --columns=application 2>/dev/null); do case \"$p\" in "
                          + "|".join(apps["flatpak"]) + ") ;; *) flatpak update -y \"$p\" || true ;; esac; done")
    if apps["snap"]:
        out["snap"] = ("for p in $(snap refresh --list 2>/dev/null | awk 'NR>1{print $1}'); do case \"$p\" in "
                       + "|".join(apps["snap"]) + ") ;; *) snap refresh \"$p\" || true ;; esac; done")
    return out


def _build_scheduled_patch_script(os_name: str, policy: dict[str, Any], agent_blocked: list[str]) -> tuple[str, str]:
    """Generate an OS-specific signed patch script enforcing Windows/Linux exclusion policies."""
    pol = _normalize_patch_policy(policy)
    safe_agent_blk = [b for b in (agent_blocked or []) if _SAFE_PKG_RE.fullmatch(str(b or ""))]

    if os_kind(os_name) == "macos":
        # Apple updates (blocked labels skipped) and Homebrew upgrades; restart only with auto-reboot on.
        blk = [b for b in (agent_blocked or []) if _SAFE_MAC_UPDATE_RE.fullmatch(str(b or ""))]
        blk_case = "|".join("'" + b.replace("'", "'\\''") + "'" for b in blk) or "'__none__'"
        restart = "--restart" if pol["linux_auto_reboot"] else ""
        script = (
            "rc=0\n"
            "LABELS=\"$(softwareupdate -l 2>&1 | sed -nE 's/^[[:space:]]*\\* Label: (.*)$/\\1/p')\"\n"
            "while IFS= read -r L; do\n"
            "  [ -n \"$L\" ] || continue\n"
            f"  case \"$L\" in {blk_case}) echo \"Skipped (blocked): $L\"; continue ;; esac\n"
            f"  softwareupdate -i \"$L\" --agree-to-license {restart} || rc=1\n"
            "done <<EOF_SU_L\n$LABELS\nEOF_SU_L\n"
            "if [ -x /opt/homebrew/bin/brew ] || [ -x /usr/local/bin/brew ]; then\n"
            + brew_as_owner_sh("upgrade") + " || rc=1\n"
            "fi\n"
            + _MACOS_SCAN_UPDATES_SCRIPT
            + "\nexit $rc\n"
        )
        return ("bash", script)

    if str(os_name or "").lower() == "windows":
        all_kbs = sorted(set(pol["win_exclude_kbs"]) | set(safe_agent_blk))
        kb_lit = ",".join(f"'{k}'" for k in all_kbs)
        ex_sp = "$true" if pol["win_exclude_service_packs"] else "$false"
        ex_feat = "$true" if pol["win_exclude_feature_updates"] else "$false"
        ex_drv = "$true" if pol["win_exclude_drivers"] else "$false"
        ex_fw = "$true" if pol["win_exclude_firmware"] else "$false"
        ex_prev = "$true" if pol["win_exclude_previews"] else "$false"
        auto_rb = "$true" if pol["win_auto_reboot"] else "$false"
        script = (
            "$ErrorActionPreference = 'Continue'\n"
            f"$exSP = {ex_sp}; $exFeat = {ex_feat}; $exDrv = {ex_drv}; $exFW = {ex_fw}; $exPrev = {ex_prev}; $autoReboot = {auto_rb}\n"
            f"$blockedKBs = @({kb_lit})\n"
            "$sess = New-Object -ComObject Microsoft.Update.Session\n"
            "$searcher = $sess.CreateUpdateSearcher()\n"
            "$res = $searcher.Search('IsInstalled=0 and IsHidden=0')\n"
            "$toInstall = New-Object -ComObject Microsoft.Update.UpdateColl\n"
            "$skipped = 0; $rc = 0\n"
            "foreach ($u in $res.Updates) {\n"
            "  $title = [string]$u.Title\n"
            "  $cats = @(); foreach ($c in $u.Categories) { $cats += [string]$c.Name }\n"
            "  $catStr = ($cats -join ' ')\n"
            "  $kb = if ($u.KBArticleIDs.Count -gt 0) { 'KB' + $u.KBArticleIDs.Item(0) } else { $u.Identity.UpdateID }\n"
            "  $skip = $false\n"
            "  if ($blockedKBs -contains $kb -or $blockedKBs -contains $u.Identity.UpdateID) { $skip = $true }\n"
            "  if ($exDrv -and ($u.Type -eq 2 -or $catStr -match 'Driver')) { $skip = $true }\n"
            "  if ($exSP -and ($catStr -match 'Service Pack' -or $title -match 'Service Pack')) { $skip = $true }\n"
            "  if ($exFeat -and ($catStr -match 'Upgrades' -or $title -match 'Feature update')) { $skip = $true }\n"
            "  if ($exFW -and ($catStr -match 'Firmware' -or $title -match 'Firmware|BIOS|UEFI')) { $skip = $true }\n"
            "  if ($exPrev -and ($title -match 'Preview|Insider' -or $u.BrowseOnly)) { $skip = $true }\n"
            "  if ($skip) { $skipped++; continue }\n"
            "  if (-not $u.EulaAccepted) { $u.AcceptEula() }\n"
            "  $toInstall.Add($u) | Out-Null\n"
            "}\n"
            "if ($toInstall.Count -gt 0) {\n"
            "  $dl = $sess.CreateUpdateDownloader(); $dl.Updates = $toInstall; $dl.Download() | Out-Null\n"
            "  $inst = $sess.CreateUpdateInstaller(); $inst.Updates = $toInstall; $ir = $inst.Install()\n"
            "  Write-Output \"Scheduled Windows Patch: Installed=$($toInstall.Count) Skipped=$skipped ResultCode=$($ir.ResultCode) RebootRequired=$($ir.RebootRequired)\"\n"
            "  if ($ir.ResultCode -ge 3) { $rc = 1 }\n"
            "  if ($autoReboot -and $ir.RebootRequired) { shutdown /r /t 60 /c 'LAN NOC Scheduled Patch Reboot' }\n"
            "} else { Write-Output \"Scheduled Windows Patch: 0 updates to install (Skipped=$skipped).\" }\n"
            + _WINDOWS_SCAN_UPDATES_SCRIPT
            + "\nexit $rc\n"
        )
        return ("powershell", script)

    # Linux (APT: Debian/Ubuntu/RPi OS, RPM: RHEL/Rocky/Alma/Fedora/CentOS via dnf/yum, APK: Alpine, Zypper: openSUSE/SLES)
    excl_pkgs = set(pol["linux_exclude_packages"]) | set(safe_agent_blk)
    if pol["linux_exclude_kernel"]:
        excl_pkgs.update({"linux-image-*", "linux-headers-*", "kernel", "kernel-core", "kernel-modules"})
    safe_excl = sorted(excl_pkgs)
    apt_excl_exact = [p for p in safe_excl if "*" not in p]
    dnf_excl_flags = " ".join(f"--exclude='{p}'" for p in safe_excl)
    sec_only = pol["linux_mode"] == "security_only"
    rb_cmd = (
        "if [ -f /var/run/reboot-required ] || (command -v needs-restarting >/dev/null 2>&1 && ! needs-restarting -r >/dev/null 2>&1); then\n"
        "  echo '[LAN NOC] Reboot required — scheduling reboot in 1 minute...'\n"
        "  shutdown -r +1 'LAN NOC Scheduled Patch Reboot' || reboot\n"
        "fi\n"
    ) if pol["linux_auto_reboot"] else ""

    apt_hold_line = _apt_hold_sh(apt_excl_exact, kernel=bool(pol["linux_exclude_kernel"]))

    _dpkg_opts = "-o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'"
    if sec_only:
        apt_run = (
            "  DEBIAN_FRONTEND=noninteractive apt-get update -qq\n"
            "  SEC_PKGS=$(apt list --upgradable 2>/dev/null | awk -F/ '/security/{print $1}' | tr '\\n' ' ')\n"
            f"  if [ -n \"$SEC_PKGS\" ]; then DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade {_dpkg_opts} $SEC_PKGS || DEBIAN_FRONTEND=noninteractive apt-get install -y {_dpkg_opts} $SEC_PKGS; else echo 'No security updates pending.'; fi\n"
        )
        dnf_run = f"  dnf upgrade -y --security {dnf_excl_flags}\n"
        yum_run = f"  yum update -y --security {dnf_excl_flags}\n"
    else:
        apt_run = f"  DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y {_dpkg_opts}\n"
        dnf_run = f"  dnf upgrade -y {dnf_excl_flags}\n"
        yum_run = f"  yum update -y {dnf_excl_flags}\n"

    others = _update_all_sh(safe_excl, sec_only)
    script = (
        "set -e\n"
        "if command -v apt-get >/dev/null 2>&1; then\n"
        f"{apt_hold_line}{apt_run}"
        "elif command -v dnf >/dev/null 2>&1; then\n"
        f"{dnf_run}"
        "elif command -v yum >/dev/null 2>&1; then\n"
        f"{yum_run}"
        "elif command -v apk >/dev/null 2>&1; then\n"
        f"  {others['apk']}\n"
        "elif command -v zypper >/dev/null 2>&1; then\n"
        f"  {others['zypper']}\n"
        "elif command -v pacman >/dev/null 2>&1; then\n"
        f"  {others['pacman']}\n"
        "else\n"
        "  echo 'No usable package managers found — patch management not available.' >&2; exit 1\n"
        "fi\n"
        f"if command -v flatpak >/dev/null 2>&1; then {others['flatpak']}; fi\n"
        f"if command -v snap >/dev/null 2>&1; then {others['snap']}; fi\n"
        + _LINUX_SCAN_UPDATES_SCRIPT
        + "\n"
        + rb_cmd
    )
    after_act = pol.get("shutdown_after_patch") or ""
    if after_act == "shutdown":
        script += "\nshutdown -h +1 'LAN NOC post-patch shutdown' || true\n"
    elif after_act == "sleep":
        script += "\nsystemctl suspend || pm-suspend || true\n"
    return ("bash", script)


def dispatch_patch_policy_to_target(
    data_dir: Path,
    target_type: str,
    target_id: str,
    patch_policy: dict[str, Any],
    script_name: str = "[Scheduled Patch]",
    actor: str = "scheduler",
    once_key: str = "",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if target_type == "group":
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == target_id), None)
            if not grp:
                return {**_target_gone(), "count": 0, "skipped": []}
            aids = resolve_group_agent_ids(st, grp)
        else:
            aids = [target_id]
        if target_type != "group" and target_id not in (st.get("agents") or {}):
            return {**_target_gone(), "count": 0, "skipped": []}
        agent_meta = {
            aid: {
                "os": (st.get("agents") or {}).get(aid, {}).get("os", "linux"),
                "blocked": list((st.get("agents") or {}).get(aid, {}).get("blocked_updates") or []),
            }
            for aid in aids
        }

    if patch_policy.get("rolling") and len(aids) > 1:
        rr = start_rolling_run(
            data_dir,
            "patch",
            aids,
            patch_policy=patch_policy,
            script_name=script_name,
            label=f"Rolling Patch: {script_name}",
            wait_timeout_sec=int(patch_policy.get("rolling_wait_sec") or 300),
            actor=actor,
        )
        return {
            "ok": bool(rr.get("ok")),
            "dispatched": aids[:1] if rr.get("ok") else [],
            "skipped": [],
            "count": 1 if rr.get("ok") else 0,
            "rolling_run": rr.get("run"),
            "error": rr.get("error", ""),
        }

    dispatched: list[str] = []
    skipped: list[dict[str, str]] = []
    woke: list[str] = []
    # Phase 22.8: Wake offline targets via WoL before patching when enabled
    if patch_policy.get("wake_before_patch"):
        with _STATE_LOCK:
            st_w = _load_state(data_dir)
            all_ags = st_w.get("agents") or {}
            online_relays = [a for a in all_ags.values() if isinstance(a, dict) and is_agent_online(a) and (a.get("capabilities") or {}).get("remote_exec")]
            offline_macs = []
            for aid in aids:
                ag_w = all_ags.get(aid) or {}
                mac_w = str(ag_w.get("mac") or "").strip()
                if not is_agent_online(ag_w) and _MAC_RE.match(mac_w):
                    offline_macs.append((aid, mac_w, str(ag_w.get("customer_id") or "")))
        for aid, mac_w, cid_w in offline_macs:
            try:
                # Try local UDP WoL broadcast first
                import socket as _sock
                mb = bytes.fromhex(re.sub(r"[:-]", "", mac_w))
                pkt = b"\xff" * 6 + mb * 16
                with _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM) as s:
                    s.setsockopt(_sock.SOL_SOCKET, _sock.SO_BROADCAST, 1)
                    s.sendto(pkt, ("255.255.255.255", 9))
                woke.append(aid)
            except Exception:
                pass
            relay = next((r for r in online_relays if str(r.get("customer_id") or "") == cid_w), None) or (online_relays[0] if online_relays else None)
            if relay:
                try:
                    relay_wol_via_agent(data_dir, str(relay.get("agent_id")), mac_w, actor=actor)
                    if aid not in woke:
                        woke.append(aid)
                except Exception:
                    pass
    for aid in aids:
        meta = agent_meta.get(aid) or {"os": "linux", "blocked": []}
        sh, scr = _build_scheduled_patch_script(meta["os"], patch_policy, meta["blocked"])
        after_act = str(patch_policy.get("shutdown_after_patch") or "").strip().lower()
        if sh == "powershell":
            if after_act == "shutdown":
                scr += "\nStart-Sleep -Seconds 5; shutdown.exe /s /t 60 /c 'LAN NOC post-patch shutdown'\n"
            elif after_act == "sleep":
                scr += "\nStart-Sleep -Seconds 5; rundll32.exe powrprof.dll,SetSuspendState 0,1,0\n"
        elif os_kind(meta["os"]) == "macos":
            if after_act == "shutdown":
                scr += "\nshutdown -h +1 || true\n"
            elif after_act == "sleep":
                scr += "\npmset sleepnow || true\n"
        r = dispatch_signed_command(
            data_dir,
            aid,
            scr,
            shell=sh,
            script_name=script_name,
            timeout_sec=600,
            actor=actor,
            inject_sdk=True,
            once_key=once_key,
        )
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped")})
    return {"ok": len(dispatched) > 0 or len(aids) == 0, "dispatched": dispatched, "skipped": skipped, "woke": woke, "count": len(dispatched)}


def list_rmm_schedules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "schedules": _private_copy(st.get("schedules") or [])}


def save_rmm_schedule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    target_type = str(body.get("target_type") or "group").strip().lower()
    target_id = str(body.get("target_id") or "").strip()
    run_type = str(body.get("run_type") or "script").strip().lower()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
    if not target_id:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Pick an endpoint or a group"}
    if target_type not in ("agent", "group") or run_type not in ("script", "flow", "patch"):
        return {"ok": False, "error": "Invalid target_type or run_type"}
    script = str(body.get("script") or "").strip()
    if run_type == "script":
        if not script:
            return {"ok": False, "error_key": "v84ErrScriptReq", "error": "Script content is required"}
        too_long = _script_too_long(script, str(body.get("shell") or "").strip().lower())
        if too_long:
            return too_long
    if run_type == "flow" and not str(body.get("flow_id") or "").strip():
        return {"ok": False, "error_key": "v90ErrFlow", "error": "Pick an automation flow."}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        scheds = st.setdefault("schedules", [])
        sid = str(body.get("id") or ("sch_" + secrets.token_hex(6))).strip()
        existing = next((s for s in scheds if s.get("id") == sid), {})
        interval_min = max(5, min(int(body.get("interval_min") or 1440), 43200))
        # First run: the time the browser picked (epoch, so the user's own time zone applies), else one
        # interval from now. A new schedule used to run on the next 30 s scheduler tick.
        now = time.time()
        try:
            first = float(body.get("first_run_ts") or 0)
        except (TypeError, ValueError):
            first = 0.0
        if first > now - 60:
            next_run = first
        elif existing.get("next_run_ts") and int(existing.get("interval_min") or 0) == interval_min:
            next_run = float(existing["next_run_ts"])
            while next_run < now - 60:  # paused for a while: go on at the usual time, not at once
                next_run += interval_min * 60
        else:
            next_run = now + interval_min * 60
        rec = {
            "id": sid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "target_type": target_type,
            "target_id": target_id,
            "run_type": run_type,
            "shell": str(body.get("shell") or "").strip().lower(),
            "script": script,
            "flow_id": str(body.get("flow_id") or "").strip()[:80],
            "patch_policy": _normalize_patch_policy(body.get("patch_policy")) if run_type == "patch" else None,
            "interval_min": interval_min,
            "next_run_ts": next_run,
            "last_run_ts": float(existing.get("last_run_ts") or 0),
            "last_run_at": str(existing.get("last_run_at") or ""),
            "last_run_summary": str(existing.get("last_run_summary") or ""),
            "last_run_key": str(existing.get("last_run_key") or ""),
            "last_run_params": existing.get("last_run_params") or {},
        }
        scheds[:] = [s for s in scheds if s.get("id") != sid]
        scheds.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "rmm_schedule_saved", "schedule_id": sid, "name": name, "target_type": target_type, "target_id": target_id})
        return {"ok": True, "schedule": rec}


def list_agent_upcoming_runs(data_dir: Path, agent_id: str, app_patch_policy: dict[str, Any] | None = None,
                             horizon_days: int = 14) -> dict[str, Any]:
    """Scheduled work that will touch one endpoint in the next `horizon_days`: RMM schedules (scripts, flows,
    patch runs) aimed at it or at a group it is in, third-party app patching, custom log-file scans and the
    maintenance windows of its customer. Each item: kind, name, next run (epoch), repeat interval, target."""
    now = time.time()
    end = now + horizon_days * 86400
    items: list[dict[str, Any]] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        groups = {str(g.get("id")): g for g in (st.get("asset_groups") or [])}
        my_groups = {gid for gid, g in groups.items() if agent_id in resolve_group_agent_ids(st, g)}
        for sch in st.get("schedules") or []:
            if not sch.get("enabled"):
                continue
            tt, tid = str(sch.get("target_type") or ""), str(sch.get("target_id") or "")
            if not ((tt == "agent" and tid == agent_id) or (tt == "group" and tid in my_groups)):
                continue
            interval = max(300, int(sch.get("interval_min") or 1440) * 60)
            nxt = float(sch.get("next_run_ts") or now)
            while nxt < now:
                nxt += interval
            items.append({
                "kind": str(sch.get("run_type") or "script"), "name": str(sch.get("name") or ""), "id": sch.get("id"),
                "next_ts": nxt, "interval_min": interval // 60,
                "via": "" if tt == "agent" else str((groups.get(tid) or {}).get("name") or tid),
                "last_run_at": sch.get("last_run_at") or "", "last_run_summary": sch.get("last_run_summary") or "", "last_run_key": sch.get("last_run_key") or "", "last_run_params": sch.get("last_run_params") or {},
            })
        exec_on = bool((ag.get("capabilities") or {}).get("remote_exec"))
        for r in st.get("log_alert_rules") or []:
            if not (r.get("enabled") and r.get("source_type") == "custom_file" and exec_on):
                continue
            if agent_id not in _log_rule_targets({"agents": {agent_id: {**ag, "last_seen_ts": now}}}, r):
                continue
            every = max(5, int(r.get("cooldown_min") or 15)) * 60
            try:
                last = datetime.datetime.fromisoformat(str(r.get("last_scan_at") or "").replace("Z", "+00:00")).timestamp()
            except ValueError:
                last = 0.0
            items.append({"kind": "log_scan", "name": str(r.get("name") or ""), "id": r.get("id"),
                          "next_ts": max(now, last + every), "interval_min": every // 60, "via": ""})
        cust = str(ag.get("customer_id") or "")
        # Maintenance windows from the one store (modules/rmm/lannoc_maintenance.py) that cover this agent.
        import lannoc_maintenance as _mw
        in_groups = asset_group_ids_of(st, agent_id)
        for w in _mw.list_windows(data_dir).get("windows") or []:
            if not w.get("enabled", True) or not _mw._window_matches_agent(w, {**ag, "customer_id": cust, "group_ids": in_groups}):
                continue
            nxt = _mw.next_start(w, horizon_days=7)
            if nxt is None:
                continue
            try:
                dur_min = max(5, int(w.get("duration_min") or 60)) if str(w.get("recurrence") or "once") != "once" else 0
            except (TypeError, ValueError):
                dur_min = 60
            end_dt = (nxt + datetime.timedelta(minutes=dur_min)) if dur_min else (_mw._parse_iso(w.get("end_iso") or "") or nxt)
            items.append({"kind": "maintenance", "name": str(w.get("name") or ""), "id": w.get("id"), "next_ts": nxt.timestamp(),
                          "interval_min": 0, "via": "", "until_hour": end_dt.astimezone().hour})
        skip = bool(ag.get("app_patch_skip"))
    pol = app_patch_policy or {}
    if pol.get("enabled") and exec_on and not skip:
        try:
            from lannoc_app_patching import _app_patch_last_window
            last_start = _app_patch_last_window(str(pol.get("maintenance_window") or ""), str(pol.get("cadence") or "weekly"), datetime.datetime.now())
            if last_start:
                step = datetime.timedelta(days=1 if pol.get("cadence") == "daily" else 7)
                nxt_dt = last_start if last_start.timestamp() > now else last_start + step
                items.append({"kind": "app_patch", "name": "Third-party app updates", "id": "app_patching",
                              "next_ts": nxt_dt.timestamp(), "interval_min": int(step.total_seconds() // 60), "via": ""})
        except Exception:
            pass
    items = [i for i in items if i["next_ts"] <= end]
    items.sort(key=lambda i: i["next_ts"])
    return {"ok": True, "items": items, "horizon_days": horizon_days}


def delete_rmm_schedule(data_dir: Path, sched_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("schedules") or [])
        st["schedules"] = [s for s in (st.get("schedules") or []) if s.get("id") != sched_id]
        gone = len(st["schedules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "rmm_schedule_deleted", "sched_id": sched_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def run_rmm_schedule_now(
    data_dir: Path,
    sched_id: str,
    run_flow_fn: Any = None,
    actor: str = "admin",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        sch = next((s for s in (st.get("schedules") or []) if s.get("id") == sched_id), None)
        if not sch:
            return {"ok": False, "error_key": "v63ErrGone", "error": "Schedule not found"}
        sch_copy = dict(sch)

    if sch_copy["run_type"] == "flow":
        if callable(run_flow_fn) and sch_copy.get("flow_id"):
            r = run_flow_fn(sch_copy["flow_id"])
        else:
            r = {"ok": False}
        summary, key, params = ("The flow was run.", "v90SchedFlowOk", {}) if r.get("ok") and not r.get("failed") else ("The flow failed.", "v90SchedFlowFail", {})
    elif sch_copy["run_type"] == "patch":
        r = dispatch_patch_policy_to_target(
            data_dir,
            sch_copy["target_type"],
            sch_copy["target_id"],
            sch_copy.get("patch_policy") or {},
            script_name=f"[Patch Schedule] {sch_copy['name']}",
            actor=actor,
            once_key=f"schedule:{sched_id}",
        )
    else:
        r = dispatch_to_target(
            data_dir,
            sch_copy["target_type"],
            sch_copy["target_id"],
            sch_copy.get("script") or "",
            shell=sch_copy.get("shell") or "",
            script_name=f"[Scheduled] {sch_copy['name']}",
            actor=actor,
            once_key=f"schedule:{sched_id}",
        )
    if sch_copy["run_type"] != "flow":
        if r.get("error_key") == "v90SchedGone":
            summary, key, params = r["error"], "v90SchedGone", {}
        else:
            params = {"n": int(r.get("count") or 0), "s": len(r.get("skipped") or [])}
            summary, key = f"Sent to {params['n']} endpoint(s), skipped {params['s']}", "v90SchedSent"
    failed = key in ("v90SchedGone", "v90SchedFlowFail")

    with _STATE_LOCK:
        st = _load_state(data_dir)
        for s in st.get("schedules") or []:
            if s.get("id") == sched_id:
                s["last_run_ts"] = time.time()
                s["last_run_at"] = _now_iso()
                s["last_run_summary"], s["last_run_key"], s["last_run_params"] = summary, key, params
                break
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_schedule_executed", "schedule_id": sched_id, "name": sch_copy["name"], "summary": summary, "actor": actor})
    out = {"ok": not failed, "schedule_id": sched_id, "summary": summary, "summary_key": key, "summary_params": params}
    return {**out, "error_key": key, "error": summary} if failed else out


_FLOW_SCHEDULES_RUNNING: set[str] = set()


def _run_flow_schedule_aside(data_dir: Path, sched_id: str, run_flow_fn: Any) -> None:
    """In a thread: a flow can wait for minutes. While one is still running, its schedule starts no second one."""
    with _STATE_LOCK:
        if sched_id in _FLOW_SCHEDULES_RUNNING:
            return
        _FLOW_SCHEDULES_RUNNING.add(sched_id)

    def _go() -> None:
        try:
            run_rmm_schedule_now(data_dir, sched_id, run_flow_fn=run_flow_fn, actor="scheduler")
        except Exception as exc:
            print(f"[rmm schedule] {sched_id}: {exc}", flush=True)
        finally:
            with _STATE_LOCK:
                _FLOW_SCHEDULES_RUNNING.discard(sched_id)

    threading.Thread(target=_go, name="lannoc-rmm-flow-schedule", daemon=True).start()


def evaluate_due_rmm_schedules(data_dir: Path, run_flow_fn: Any = None, flows_in_background: bool = False) -> list[dict[str, Any]]:
    now = time.time()
    due_ids: list[str] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for s in st.get("schedules") or []:
            if not s.get("enabled"):
                continue
            interval_sec = max(300, int(s.get("interval_min") or 1440) * 60)
            nxt = s.get("next_run_ts")
            if nxt is None:  # schedules saved before next_run_ts existed
                last_ts = float(s.get("last_run_ts") or 0)
                if last_ts == 0 or (now - last_ts) >= interval_sec:
                    due_ids.append(str(s["id"]))
                    s["next_run_ts"] = now + interval_sec
                continue
            nxt = float(nxt)
            if now >= nxt:
                due_ids.append(str(s["id"]))
                # Keep the time of day: step whole intervals forward, skipping runs missed while offline.
                while nxt <= now:
                    nxt += interval_sec
                s["next_run_ts"] = nxt
        if due_ids:
            _save_state(data_dir, st)
        flow_ids = {str(s["id"]) for s in st.get("schedules") or [] if s.get("run_type") == "flow"}
    fired: list[dict[str, Any]] = []
    for sid in due_ids:
        if flows_in_background and sid in flow_ids:
            _run_flow_schedule_aside(data_dir, sid, run_flow_fn)
            continue
        fired.append(run_rmm_schedule_now(data_dir, sid, run_flow_fn=run_flow_fn, actor="scheduler"))
    return fired


# ---------------------------------------------------------------------------
# Phase 16.2: Multi-Customer MSP & Agent Onboarding Automations
# ---------------------------------------------------------------------------
def list_customers(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        now = time.time()
        agents = st.get("agents") or {}
        out: list[dict[str, Any]] = []
        for c in st.get("customers") or []:
            cid = str(c.get("id") or "")
            c_ags = [a for a in agents.values() if not a.get("revoked") and str(a.get("customer_id") or "") == cid]
            c_on = sum(1 for a in c_ags if is_agent_online(a, now))
            rec = dict(c)
            rec["agent_count"] = len(c_ags)
            rec["online_count"] = c_on
            out.append(rec)
        out.sort(key=lambda x: str(x.get("name") or "").lower())
        return {"ok": True, "customers": _private_copy(out)}


def save_customer(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Customer name is required"}
    raw_sites = body.get("sites")
    if isinstance(raw_sites, str):
        sites = [s.strip()[:64] for s in re.split(r"[,\r\n]+", raw_sites) if s.strip()]
    elif isinstance(raw_sites, list):
        sites = [str(s or "").strip()[:64] for s in raw_sites if str(s or "").strip()]
    else:
        sites = []
    sites = list(dict.fromkeys(sites))[:32]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        custs = st.setdefault("customers", [])
        cid = str(body.get("id") or ("cust_" + secrets.token_hex(6))).strip()
        rec = {
            "id": cid,
            "name": name,
            "sites": sites,
            "contact": str(body.get("contact") or "").strip()[:160],
            "notes": str(body.get("notes") or "").strip()[:400],
            "updated_at": _now_iso(),
        }
        custs[:] = [c for c in custs if c.get("id") != cid]
        custs.append(rec)
        # Keep existing agent customer_name in sync on rename
        for ag in (st.get("agents") or {}).values():
            if ag.get("customer_id") == cid:
                ag["customer_name"] = name
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "msp_customer_saved", "customer_id": cid, "name": name, "sites": sites})
        return {"ok": True, "customer": rec}


def delete_customer(data_dir: Path, customer_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("customers") or [])
        st["customers"] = [c for c in (st.get("customers") or []) if c.get("id") != customer_id]
        for ag in (st.get("agents") or {}).values():
            if ag.get("customer_id") == customer_id:
                ag["customer_id"] = ""
                ag["customer_name"] = ""
        # Tokens would keep enrolling new agents into the deleted customer.
        for tok in st.get("enroll_tokens") or []:
            if isinstance(tok, dict) and tok.get("customer_id") == customer_id:
                tok["customer_id"] = ""
                tok["customer_name"] = ""
        # Rules scoped to it are switched off, not unscoped (an empty customer would match every agent).
        # Roles keep the id for the same reason: an empty customer list means "all customers".
        for r in st.get("onboarding_rules") or []:
            if isinstance(r, dict) and r.get("customer_id") == customer_id:
                r["enabled"] = False
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "msp_customer_deleted", "customer_id": customer_id})
        return {"ok": True, "deleted": len(st["customers"]) < before}


def list_onboarding_rules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "rules": _private_copy(st.get("onboarding_rules") or [])}


# Install-list package IDs (winget/choco/apt/brew) may contain "@" and "/" (brew taps, scoped names),
# so they get their own pattern. It must NOT reuse the name _SAFE_PKG_RE: redefining that name here
# used to replace the stricter update-ID pattern above for every caller in this module.
# First character may not be "-" so an ID can never be parsed as a command-line option.
_SAFE_INSTALL_PKG_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9._+@:/-]{0,119}$")

# The Windows agent runs as LocalSystem, where the winget alias is usually not on PATH: find winget.exe.
WINGET_RESOLVE_PS = (
    "$wg = (Get-Command winget -ErrorAction SilentlyContinue).Source; "
    "if (-not $wg) { $wg = (Get-ChildItem 'C:\\Program Files\\WindowsApps\\Microsoft.DesktopAppInstaller_*\\winget.exe' "
    "-ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1).FullName }"
)


def brew_as_owner_sh(args: str) -> str:
    """Shell lines that run `brew <args>` on a Mac. The agent is a root LaunchDaemon: launchd's PATH has no
    Homebrew and Homebrew refuses to run as root, so run it as the user who owns the Homebrew install."""
    return (
        'BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done\n'
        'if [ -z "$BREW" ]; then echo "Homebrew is not installed on this Mac" >&2; exit 1; fi\n'
        'OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"\n'
        'if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then\n'
        f'  sudo -u "$OWNER" -H "$BREW" {args}\n'
        f'else\n  "$BREW" {args}\nfi'
    )


_WINGET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$")


def build_app_patch_script(kind: str, apps: list[dict[str, Any]]) -> tuple[str, str] | None:
    """Update the given third-party apps where they are installed (winget/choco, brew, apt/dnf/pacman/zypper/apk/flatpak/snap); None if none apply."""
    if kind == "windows":
        wg_ids = [str(a.get("winget") or "") for a in apps if _WINGET_ID_RE.match(str(a.get("winget") or ""))]
        ch_ids = [str(a.get("choco") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("choco") or ""))]
        if not wg_ids and not ch_ids:
            return None
        lines = [
            WINGET_RESOLVE_PS,
            "$ch = (Get-Command choco -ErrorAction SilentlyContinue).Source",
            "if (-not $wg -and -not $ch) { [Console]::Error.WriteLine('Neither winget nor choco is installed on this endpoint'); exit 1 }",
            "$up = 0; $fail = 0",
        ]
        if wg_ids:
            lst = ",".join("'" + i + "'" for i in wg_ids)
            lines.append(
                "if ($wg) {\n"
                f"  foreach ($id in @({lst})) {{\n"
                "    $out = & $wg upgrade --id $id --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | Out-String\n"
                # -1978335189: no update available; -1978335212: not installed. Neither is a failure.
                "    if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"winget updated: $id\" } elseif ($LASTEXITCODE -in -1978335189, -1978335212) { } else { $fail++; Write-Output \"winget failed: $id ($LASTEXITCODE)\" }\n"
                "  }\n"
                "}"
            )
        if ch_ids:
            clst = ",".join("'" + i + "'" for i in ch_ids)
            lines.append(
                "if ($ch) {\n"
                "  $cInst = @(& $ch list --id-only 2>$null | ForEach-Object { $_.Trim().ToLowerInvariant() })\n"
                f"  foreach ($cid in @({clst})) {{\n"
                "    if ($cInst -contains $cid.ToLowerInvariant()) {\n"
                "      $cout = & $ch upgrade $cid -y --no-progress 2>&1 | Out-String\n"
                "      if ($LASTEXITCODE -eq 0) { $up++; Write-Output \"choco updated: $cid\" } else { $fail++; Write-Output \"choco failed: $cid ($LASTEXITCODE)\" }\n"
                "    }\n"
                "  }\n"
                "}"
            )
        lines.append("Write-Output \"$up app(s) updated, $fail failed.\"")
        lines.append("if ($fail) { exit 1 }")
        return "powershell", "\n".join(lines) + "\n"
    if kind == "macos":
        names = [str(a.get("brew") or "") for a in apps if _SAFE_INSTALL_PKG_RE.match(str(a.get("brew") or ""))]
        if not names:
            return None
        # brew upgrade fails as a whole on a name that is not installed: only pass the installed ones.
        return "bash", "INST=\"$(\n" + brew_as_owner_sh("list --versions 2>/dev/null || true") + "\n)\" || exit 1\n" + (
            "INST=\"$(printf '%s\\n' \"$INST\" | awk '{print $1}')\"\n"
            "HAVE=\"\"; for n in " + " ".join(names) + "; do printf '%s\\n' \"$INST\" | grep -qx \"$n\" && HAVE=\"$HAVE $n\"; done\n"
            "if [ -z \"$HAVE\" ]; then echo 'None of the apps are installed with Homebrew.'; exit 0; fi\n"
        ) + brew_as_owner_sh("upgrade $HAVE") + "\nRC=$?; [ $RC -eq 0 ] || { echo \"Homebrew could not update everything:$HAVE\" >&2; exit $RC; }\necho \"Updated where needed:$HAVE\""
    if kind == "linux":
        apt_pk = [str(a.get("apt") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apt") or ""))]
        dnf_pk = [str(a.get("dnf") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("dnf") or ""))]
        pac_pk = [str(a.get("pacman") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("pacman") or ""))]
        zyp_pk = [str(a.get("zypper") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("zypper") or ""))]
        apk_pk = [str(a.get("apk") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("apk") or ""))]
        flp_pk = [str(a.get("flatpak") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("flatpak") or ""))]
        snp_pk = [str(a.get("snap") or "") for a in apps if _SAFE_INSTALL_PKG_RE.fullmatch(str(a.get("snap") or ""))]
        if not any((apt_pk, dnf_pk, pac_pk, zyp_pk, apk_pk, flp_pk, snp_pk)):
            return None
        # Only what is installed is named: apt and dnf update nothing at all when they do not know one of the names.
        def update(tool: str, names: list[str], installed: str, run: str, first: str = "") -> str:
            return (f"if command -v {tool} >/dev/null 2>&1; then\n  RAN=1; HAVE=\"\"\n"
                    f"  for p in {' '.join(names)}; do {installed} && HAVE=\"$HAVE $p\"; done\n"
                    f"  if [ -n \"$HAVE\" ]; then ALL=\"$ALL$HAVE\"; {first}{run} || FAIL=1; fi\nfi")
        sh = ['RAN=0; FAIL=0; ALL=""']
        rpm = 'rpm -q "$p" >/dev/null 2>&1'
        if apt_pk:
            sh.append(update("apt-get", apt_pk, "dpkg-query -W -f='${Status}' \"$p\" 2>/dev/null | grep -q 'ok installed'",
                             "apt-get install -y -qq --only-upgrade $HAVE", "export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; "))
        if dnf_pk:
            sh.append(update("dnf", dnf_pk, rpm, "dnf upgrade -y -q $HAVE"))
            sh.append("if ! command -v dnf >/dev/null 2>&1; then\n" + update("yum", dnf_pk, rpm, "yum update -y -q $HAVE") + "\nfi")
        if pac_pk:
            sh.append(update("pacman", pac_pk, 'pacman -Qq "$p" >/dev/null 2>&1', "pacman -Sy --noconfirm --needed $HAVE"))
        if zyp_pk:  # 100 and up are remarks, such as "restart needed"
            sh.append(update("zypper", zyp_pk, rpm, "{ zypper --non-interactive update $HAVE || [ $? -ge 100 ]; }"))
        if apk_pk:
            sh.append(update("apk", apk_pk, 'apk info -e "$p" >/dev/null 2>&1', "apk upgrade --no-cache $HAVE"))
        if flp_pk:
            sh.append(update("flatpak", flp_pk, 'flatpak info "$p" >/dev/null 2>&1', "flatpak update -y --noninteractive $HAVE"))
        if snp_pk:
            sh.append(update("snap", snp_pk, 'snap list "$p" >/dev/null 2>&1', "snap refresh $HAVE"))
        sh.append('if [ "$RAN" -eq 0 ]; then echo "No package manager here that these apps are known for: nothing to do."; exit 0; fi')
        sh.append('if [ "$FAIL" -ne 0 ]; then echo "Not everything could be updated:$ALL" >&2; exit 1; fi')
        sh.append('if [ -n "$ALL" ]; then echo "Updated where needed:$ALL"; else echo "None of the apps are installed."; fi')
        return "bash", "\n".join(sh) + "\n"
    return None


def set_agent_app_patch_skip(data_dir: Path, agent_id: str, skip: bool, actor: str = "admin") -> dict[str, Any]:
    """Leave one endpoint out of third-party app auto-updates (e.g. a server with pinned versions)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        ag["app_patch_skip"] = bool(skip)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "app_patch_skip_set", "agent_id": agent_id, "skip": bool(skip), "actor": actor})
    return {"ok": True, "app_patch_skip": bool(skip)}


def dispatch_app_patching(data_dir: Path, apps: list[dict[str, Any]], actor: str = "app-patching", agent_ids: set[str] | None = None) -> dict[str, Any]:
    """Send the third-party app update script to every online endpoint that allows remote execution (of agent_ids, when given)."""
    with _STATE_LOCK:
        agents = [dict(a) for a in _load_state(data_dir).get("agents", {}).values()]
    sent, skipped = [], 0
    for ag in agents:
        if agent_ids is not None and str(ag.get("agent_id")) not in agent_ids:
            continue
        # A queued command would run whenever the endpoint comes back, also outside the maintenance window.
        online = time.time() - float(ag.get("last_seen_ts") or 0) <= ONLINE_GRACE_SEC
        if ag.get("revoked") or not online or not (ag.get("capabilities") or {}).get("remote_exec") or ag.get("app_patch_skip"):
            skipped += 1
            continue
        built = build_app_patch_script(os_kind(ag.get("os")), apps)
        if not built:
            skipped += 1
            continue
        shell, script = built
        r = dispatch_signed_command(data_dir, str(ag.get("agent_id")), script, shell=shell, script_name="[App patching] Update third-party apps",
                                    timeout_sec=3600, actor=actor, inject_sdk=False)
        if r.get("ok"):
            sent.append(str(ag.get("hostname") or ag.get("agent_id")))
        else:
            skipped += 1
    return {"ok": True, "sent": len(sent), "skipped": skipped, "endpoints": sent[:50]}


def _normalize_pkg_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        items = [x.strip() for x in re.split(r"[\r\n,;]+", raw) if x.strip()]
    elif isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        items = []
    out: list[str] = []
    seen: set[str] = set()
    for it in items:
        if _SAFE_INSTALL_PKG_RE.fullmatch(it) and ".." not in it and it not in seen:
            seen.add(it)
            out.append(it)
        if len(out) >= 50:
            break
    return out


def _build_onboarding_apps_script(data_dir: Path, ag_os: str, rule: dict[str, Any]) -> tuple[str, str]:
    """Build an OS-appropriate silent package installation script for an 'apps' onboarding rule."""
    os_l = str(ag_os or "linux").strip().lower()
    is_win, is_mac = os_kind(os_l) == "windows", os_kind(os_l) == "macos"
    pkg_mgr = str(rule.get("pkg_manager") or "winget").strip().lower()
    raw_pkgs = _normalize_pkg_list(rule.get("packages") or [])
    cat_ids = [str(x).strip() for x in (rule.get("catalog_app_ids") or []) if str(x).strip()][:50]

    winget_pkgs: list[str] = []
    choco_pkgs: list[str] = []
    apt_pkgs: list[str] = []
    brew_pkgs: list[str] = []

    if cat_ids:
        try:
            import lannoc_rmm_app_catalog as _v59
            cat = _v59.list_software_catalog(data_dir).get("catalog") or []
            by_id = {str(a.get("id") or ""): a for a in cat if isinstance(a, dict)}
            for cid in cat_ids:
                app = by_id.get(cid)
                if not app:
                    continue
                if is_win:
                    if pkg_mgr == "choco" and app.get("choco"):
                        choco_pkgs.append(str(app["choco"]))
                    elif app.get("winget"):
                        winget_pkgs.append(str(app["winget"]))
                    elif app.get("choco"):
                        choco_pkgs.append(str(app["choco"]))
                elif is_mac:
                    if app.get("brew"):
                        brew_pkgs.append(str(app["brew"]))
                else:
                    if app.get("apt"):
                        apt_pkgs.append(str(app["apt"]))
        except Exception:
            pass

    for p in raw_pkgs:
        if pkg_mgr == "winget":
            if is_win:
                winget_pkgs.append(p)
        elif pkg_mgr == "choco":
            if is_win:
                choco_pkgs.append(p)
        elif pkg_mgr == "apt":
            if not is_win and not is_mac:
                apt_pkgs.append(p)
        elif pkg_mgr == "brew":
            if is_mac:
                brew_pkgs.append(p)

    # Deduplicate preserving order
    winget_pkgs = list(dict.fromkeys(winget_pkgs))
    choco_pkgs = list(dict.fromkeys(choco_pkgs))
    apt_pkgs = list(dict.fromkeys(apt_pkgs))
    brew_pkgs = list(dict.fromkeys(brew_pkgs))

    if is_win:
        lines: list[str] = ["$ErrorActionPreference = 'Continue'", "$rc = 0"]
        if choco_pkgs:
            lines.append(
                "if (-not (Get-Command choco -ErrorAction SilentlyContinue)) { "
                "Write-Output 'Installing Chocolatey...'; "
                "Set-ExecutionPolicy Bypass -Scope Process -Force; "
                "[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072; "
                "iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1')); "
                "$env:Path = [System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User') "
                "}"
            )
            for p in choco_pkgs:
                sq = p.replace("'", "''")
                lines.append(f"Write-Output 'choco install {sq}'; choco install '{sq}' -y --no-progress; if ($LASTEXITCODE -notin 0,1641,3010) {{ $rc = 1 }}")
        if winget_pkgs:
            lines.append(WINGET_RESOLVE_PS)
            for p in winget_pkgs:
                sq = p.replace("'", "''")
                lines.append(
                    f"if ($wg) {{ Write-Output 'winget install {sq}'; & $wg install --id '{sq}' -e --silent --accept-package-agreements --accept-source-agreements; if ($LASTEXITCODE -notin 0,-1978335189,-1978335135) {{ $rc = 1 }} }} "
                    f"else {{ Write-Output 'winget not available for {sq}'; $rc = 1 }}"
                )
        if len(lines) == 2:
            return ("", "")
        lines.append("exit $rc")  # winget: "already installed" and "no newer version" are fine
        return ("powershell", "\n".join(lines))

    if is_mac:
        if not brew_pkgs:
            return ("", "")
        quoted = " ".join("'" + p.replace("'", "'\\''") + "'" for p in brew_pkgs)
        return ("bash", brew_as_owner_sh(f"install {quoted}"))

    if not apt_pkgs:
        return ("", "")
    quoted = " ".join("'" + p.replace("'", "'\\''") + "'" for p in apt_pkgs)
    return ("bash", f"export DEBIAN_FRONTEND=noninteractive\napt-get update -qq\napt-get install -y {quoted}")


def save_onboarding_rule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    run_type = str(body.get("run_type") or "script").strip().lower()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Onboarding rule name is required"}
    if run_type not in ("script", "patch", "apps"):
        return {"ok": False, "error": "run_type must be 'script', 'patch', or 'apps'"}
    script = str(body.get("script") or "").strip()
    if run_type == "script" and not script:
        return {"ok": False, "error_key": "v84ErrScriptReq", "error": "Script content is required"}
    too_long = _script_too_long(script, str(body.get("shell") or "").strip().lower())
    if too_long:
        return too_long
    pkg_manager = str(body.get("pkg_manager") or "winget").strip().lower()
    if pkg_manager not in ("winget", "choco", "apt", "brew"):
        pkg_manager = "winget"
    raw_packages = body.get("packages") or []
    packages = _normalize_pkg_list(raw_packages)
    if run_type == "apps":
        for p in re.split(r"[\r\n,;]+", raw_packages) if isinstance(raw_packages, str) else raw_packages:
            if str(p).strip() and not _normalize_pkg_list([p]):
                return {"ok": False, "error_key": "v90ErrPackage", "error_params": {"id": str(p).strip()[:80]}, "error": f"This is not a package ID: {str(p).strip()[:80]}"}
    catalog_app_ids = [str(x).strip()[:64] for x in (body.get("catalog_app_ids") or []) if str(x).strip()][:50]
    if run_type == "apps" and not packages and not catalog_app_ids:
        return {"ok": False, "error_key": "v90ErrNoApps", "error": "Pick an app or enter a package ID."}
    role_f = str(body.get("role_filter") or "").strip().lower()
    if role_f not in ("", "server", "workstation"):
        role_f = ""
    os_f = str(body.get("os_filter") or "").strip().lower()
    if os_f not in ("", "linux", "windows", "macos"):
        os_f = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rules = st.setdefault("onboarding_rules", [])
        rid = str(body.get("id") or ("onb_" + secrets.token_hex(6))).strip()
        rec = {
            "id": rid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "site_filter": str(body.get("site_filter") or "").strip()[:64],
            "role_filter": role_f,
            "os_filter": os_f,
            "run_type": run_type,
            "shell": str(body.get("shell") or "").strip().lower(),
            "script": script,
            "pkg_manager": pkg_manager if run_type == "apps" else "",
            "packages": packages if run_type == "apps" else [],
            "catalog_app_ids": catalog_app_ids if run_type == "apps" else [],
            "patch_policy": _normalize_patch_policy(body.get("patch_policy")) if run_type == "patch" else None,
            "created_at": str(next((r.get("created_at") or r.get("updated_at") for r in rules if r.get("id") == rid), "") or _now_iso()),
            "updated_at": _now_iso(),
        }
        rules[:] = [r for r in rules if r.get("id") != rid]
        rules.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "onboarding_rule_saved", "rule_id": rid, "name": name, "customer_id": rec["customer_id"], "role_filter": role_f, "run_type": run_type})
        return {"ok": True, "rule": rec}


def delete_onboarding_rule(data_dir: Path, rule_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("onboarding_rules") or [])
        st["onboarding_rules"] = [r for r in (st.get("onboarding_rules") or []) if r.get("id") != rule_id]
        gone = len(st["onboarding_rules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "onboarding_rule_deleted", "rule_id": rule_id, "actor": actor})
        return {"ok": True, "deleted": gone}


_ONBOARD_RETRY_AT: dict[str, float] = {}


def retry_pending_onboarding(data_dir: Path, agent_id: str, every_sec: int = 600) -> None:
    """Called on agent check-ins (at most every 10 min per agent): rules that could not run at enrolment,
    e.g. Remote Exec was off or the customer/site was set afterwards, run once they can. Only rules that
    already existed when the agent enrolled: a new rule is not pushed to the whole existing fleet."""
    now = time.time()
    if now - _ONBOARD_RETRY_AT.get(agent_id, 0) < every_sec:
        return
    _ONBOARD_RETRY_AT[agent_id] = now
    try:
        run_onboarding_automations_for_agent(data_dir, agent_id, retry=True)
    except Exception:
        pass


def run_onboarding_automations_for_agent(data_dir: Path, agent_id: str, retry: bool = False) -> dict[str, Any]:
    """Evaluate and dispatch all matching Agent Onboarding Automations once per agent (idempotent)."""
    to_run: list[dict[str, Any]] = []
    ag_os = "linux"
    ag_blocked: list[str] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "dispatched_count": 0}
        if not ag.get("capabilities", {}).get("remote_exec"):
            return {"ok": True, "dispatched_count": 0, "skipped_reason": "read_only_telemetry"}
        already = set(ag.get("onboarded_rules") or [])
        ag_cust = str(ag.get("customer_id") or "")
        ag_site = str(ag.get("site") or "").lower()
        ag_role = str(ag.get("device_role") or "workstation").lower()
        ag_os = str(ag.get("os") or "linux").lower()
        ag_blocked = list(ag.get("blocked_updates") or [])
        ag_enrolled = str(ag.get("registered_at") or "")
        for r in st.get("onboarding_rules") or []:
            if not r.get("enabled"):
                continue
            rid = str(r.get("id") or "")
            if not rid or rid in already:
                continue
            if retry and str(r.get("created_at") or r.get("updated_at") or "9") > ag_enrolled:
                continue
            if r.get("customer_id") and str(r["customer_id"]) != ag_cust:
                continue
            if r.get("site_filter") and str(r["site_filter"]).lower() != ag_site:
                continue
            if r.get("role_filter") and str(r["role_filter"]).lower() != ag_role:
                continue
            if r.get("os_filter") and os_kind(r["os_filter"]) != os_kind(ag_os):
                continue
            to_run.append(dict(r))

    dispatched: list[str] = []
    for r in to_run:
        rid = str(r["id"])
        rt = r.get("run_type")
        timeout_s = 300
        if rt == "patch":
            sh, scr = _build_scheduled_patch_script(ag_os, r.get("patch_policy") or {}, ag_blocked)
        elif rt == "apps":
            sh, scr = _build_onboarding_apps_script(data_dir, ag_os, r)
            timeout_s = 600
            if not scr:
                continue
        else:
            sh = r.get("shell") or ("powershell" if os_kind(ag_os) == "windows" else "bash")
            scr = r.get("script") or ""
            if not shell_fits_os(sh, ag_os):
                continue  # a PowerShell rule on a Linux/Mac agent (or bash on Windows) cannot run
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            scr,
            shell=sh,
            script_name=f"[Onboarding] {r['name']}",
            timeout_sec=timeout_s,
            actor="onboarding",
            inject_sdk=True,
        )
        if res.get("ok"):
            dispatched.append(rid)

    if dispatched:
        with _STATE_LOCK:
            st = _load_state(data_dir)
            ag = st.get("agents", {}).get(agent_id)
            if ag:
                done = list(dict.fromkeys(list(ag.get("onboarded_rules") or []) + dispatched))
                ag["onboarded_rules"] = done
                _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "agent_onboarded", "agent_id": agent_id, "rules": dispatched})
    return {"ok": True, "dispatched_count": len(dispatched), "rules": dispatched}


# ---------------------------------------------------------------------------
# Phase 16.2 + 17.7: Granular User-Group RBAC, Step-Up Auth, Dynamic Tab/Sidebar/Script Permissions & Windows Remote Desktop
# ---------------------------------------------------------------------------
RMM_PERMISSIONS = (
    "rmm_view",
    "rmm_remote_desktop",
    "rmm_remote_unattended",
    "rmm_scripting",
    "scheduled_scripts",
    "ansible_adhoc",
    "rmm_updates",
    "rmm_update_scheduler",
    "rmm_agent_admin",
    "settings_access",
)

ALL_UI_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "campus", "stats", "audit", "rmm", "tools")
ALL_SIDEBAR_PANELS = ("diagnostics", "ansible", "docker", "ups", "rmm_quick", "device_edit")


def _default_user_groups() -> list[dict[str, Any]]:
    return [
        {
            "id": "ugrp_admins",
            "signin_groups": ["Administrators"],
            "name": "Admins",
            "builtin": True,
            "description": "Full RMM, Settings, Remote Desktop (including Unattended Servers), Scripting, Patch Scheduler & Agent Admin.",
            "permissions": {p: True for p in RMM_PERMISSIONS},
            "visible_tabs": list(ALL_UI_TABS),
            "sidebar_panels": list(ALL_SIDEBAR_PANELS),
            "customer_ids": [],
        },
        {
            "id": "ugrp_tech",
            "signin_groups": ["Network Engineers"],
            "name": "Tech",
            "builtin": True,
            "description": "RMM monitoring, consent-based Remote Desktop, Scripting & Endpoint Updates (no Settings, Unattended Server override, or Agent Admin).",
            "permissions": {
                "rmm_view": True,
                "rmm_remote_desktop": True,
                "rmm_remote_unattended": False,
                "rmm_scripting": True,
                "scheduled_scripts": True,
                "ansible_adhoc": True,
                "rmm_updates": True,
                "rmm_update_scheduler": False,
                "rmm_agent_admin": False,
                "settings_access": False,
            },
            "visible_tabs": ["map", "table", "rack", "ipam", "services", "campus", "stats", "audit", "rmm", "tools"],
            "sidebar_panels": ["diagnostics", "ansible", "docker", "ups", "rmm_quick", "device_edit"],
            "customer_ids": [],
        },
        {
            "id": "ugrp_support",
            "signin_groups": ["Operators"],
            "name": "Support",
            "builtin": True,
            "description": "Read-only RMM telemetry and consent-required Remote Access only (no Settings or Script Runner).",
            "permissions": {
                "rmm_view": True,
                "rmm_remote_desktop": True,
                "rmm_remote_unattended": False,
                "rmm_scripting": False,
                "scheduled_scripts": False,
                "ansible_adhoc": False,
                "rmm_updates": False,
                "rmm_update_scheduler": False,
                "rmm_agent_admin": False,
                "settings_access": False,
            },
            "visible_tabs": ["map", "table", "services", "stats", "rmm"],
            "sidebar_panels": ["diagnostics", "rmm_quick"],
            "customer_ids": [],
        },
        {
            "id": "ugrp_viewer",
            "signin_groups": ["Viewers"],
            "name": "Viewer",
            "builtin": True,
            "description": "Read-only topology, stats & RMM telemetry (no Settings, Remote Access, or Scripting).",
            "permissions": {p: (p == "rmm_view") for p in RMM_PERMISSIONS},
            "visible_tabs": ["map", "table", "stats", "rmm"],
            "sidebar_panels": [],
            "customer_ids": [],
        },
    ]


_DEFAULT_SIGNIN_GROUPS = {"ugrp_admins": ["Administrators"], "ugrp_tech": ["Network Engineers"], "ugrp_support": ["Operators"], "ugrp_viewer": ["Viewers"]}
# Returned for a signed-in user whose account is not mapped to any RMM role: every RMM permission is denied.
RMM_NO_ROLE = "ugrp_none"
# A request with no valid admin token, API key or signed-in user (decided by the server, see _rmm_group).
RMM_UNAUTHENTICATED = "__unauth__"


def _clean_signin_groups(raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else str(raw or "").split(",")
    out: list[str] = []
    for x in items:
        v = str(x).strip()[:80]
        if v and v.lower() not in [o.lower() for o in out]:
            out.append(v)
    return out[:32]


def _normalize_group(g: dict[str, Any]) -> dict[str, Any]:
    gid = str(g.get("id") or "")
    if "signin_groups" not in g:
        g["signin_groups"] = list(_DEFAULT_SIGNIN_GROUPS.get(gid, []))
    g["signin_groups"] = _clean_signin_groups(g.get("signin_groups"))
    perms = dict(g.get("permissions") or {})
    for p in RMM_PERMISSIONS:
        if p not in perms:
            perms[p] = (gid == "ugrp_admins")
    perms["rmm_view"] = True
    # Hard invariant: Admins group can NEVER disable settings_access
    if gid == "ugrp_admins":
        perms["settings_access"] = True
    g["permissions"] = perms
    vtabs = g.get("visible_tabs")
    if not isinstance(vtabs, list) or not vtabs:
        g["visible_tabs"] = list(ALL_UI_TABS)
    else:
        clean_tabs = [t for t in vtabs if t in ALL_UI_TABS]
        if "map" not in clean_tabs:
            clean_tabs.insert(0, "map")
        g["visible_tabs"] = clean_tabs
    panels = g.get("sidebar_panels")
    if not isinstance(panels, list):
        g["sidebar_panels"] = list(ALL_SIDEBAR_PANELS) if gid in ("ugrp_admins", "ugrp_tech") else []
    else:
        g["sidebar_panels"] = [p for p in panels if p in ALL_SIDEBAR_PANELS]
    return g


def _ensure_user_groups(st: dict[str, Any]) -> list[dict[str, Any]]:
    groups = st.get("user_groups")
    if not isinstance(groups, list) or not groups:
        groups = _default_user_groups()
        st["user_groups"] = groups
    else:
        for g in groups:
            _normalize_group(g)
    return groups


def _read_user_groups(data_dir: Path) -> list[dict[str, Any]]:
    """The user groups with their defaults filled in, as a private copy (call under _STATE_LOCK)."""
    return _ensure_user_groups({"user_groups": _private_copy(_load_state_ro(data_dir).get("user_groups"))})


def list_user_groups(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        groups = _read_user_groups(data_dir)
        return {
            "ok": True,
            "groups": groups,
            "permissions": list(RMM_PERMISSIONS),
            "all_tabs": list(ALL_UI_TABS),
            "all_sidebar_panels": list(ALL_SIDEBAR_PANELS),
        }


def save_user_group(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:80]
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "User group name is required"}
    gid = str(body.get("id") or ("ugrp_" + secrets.token_hex(5))).strip()
    raw_perms = body.get("permissions") if isinstance(body.get("permissions"), dict) else {}
    perms = {p: bool(raw_perms.get(p, False)) for p in RMM_PERMISSIONS}
    perms["rmm_view"] = True  # All RMM groups can at least view
    # Hard security/anti-lockout guard: Admins group can NEVER disable settings_access
    if gid == "ugrp_admins":
        perms["settings_access"] = True
    raw_cids = body.get("customer_ids")
    cids = [str(x).strip()[:64] for x in (raw_cids if isinstance(raw_cids, list) else []) if str(x).strip()][:64]
    raw_tabs = body.get("visible_tabs")
    vtabs = [str(t).strip() for t in (raw_tabs if isinstance(raw_tabs, list) else list(ALL_UI_TABS)) if str(t).strip() in ALL_UI_TABS]
    if "map" not in vtabs:
        vtabs.insert(0, "map")
    raw_panels = body.get("sidebar_panels")
    spanels = [str(p).strip() for p in (raw_panels if isinstance(raw_panels, list) else list(ALL_SIDEBAR_PANELS)) if str(p).strip() in ALL_SIDEBAR_PANELS]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        existing = next((g for g in groups if g.get("id") == gid), None)
        rec = {
            "id": gid,
            "name": name,
            "builtin": bool(existing.get("builtin")) if existing else False,
            "description": str(body.get("description") or (existing.get("description") if existing else "") or "").strip()[:240],
            "permissions": perms,
            "visible_tabs": vtabs,
            "sidebar_panels": spanels,
            "customer_ids": cids,
            "signin_groups": _clean_signin_groups(body["signin_groups"]) if "signin_groups" in body else list((existing or {}).get("signin_groups") or []),
            "updated_at": _now_iso(),
        }
        if existing:
            groups[groups.index(existing)] = rec
        else:
            groups.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "rmm_user_group_saved", "group_id": gid, "name": name, "permissions": perms})
        return {"ok": True, "group": rec}


def set_group_signin_groups(data_dir: Path, group_id: str, signin_groups: Any, actor: str = "admin") -> dict[str, Any]:
    """Which Business Mode / SSO groups may use this RMM role (only these signed-in users get it)."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        g = next((x for x in groups if x.get("id") == group_id), None)
        if not g:
            return {"ok": False, "error_key": "v63ErrGone", "error": "User group not found"}
        g["signin_groups"] = _clean_signin_groups(signin_groups)
        g["updated_at"] = _now_iso()
        _save_state(data_dir, st)
    _append_audit(data_dir, {"actor": actor, "action": "rmm_user_group_signin_mapped", "group_id": group_id, "signin_groups": g["signin_groups"]})
    return {"ok": True, "group": g}


def resolve_rmm_group_for_user(data_dir: Path, user_groups: list[str], requested: str = "") -> tuple[str, list[str]]:
    """The RMM role a signed-in user acts as, and the roles open to them. A requested role is used only if the
    user's sign-in groups are mapped to it; otherwise the strongest role they are mapped to, or RMM_NO_ROLE."""
    mine = {str(x).strip().lower() for x in (user_groups or []) if str(x).strip()}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        mapped = [g for g in groups if mine & {x.lower() for x in (g.get("signin_groups") or [])}]
    # Administrators, then who may do most; of two alike the one that sees every customer. Not the order of the list.
    mapped.sort(key=lambda g: (g["id"] != "ugrp_admins", -sum(map(bool, (g.get("permissions") or {}).values())), bool(g.get("customer_ids"))))
    allowed = [g["id"] for g in mapped]
    req = str(requested or "").strip()
    if req in allowed:
        return req, allowed
    return (allowed[0] if allowed else RMM_NO_ROLE), allowed


def delete_user_group(data_dir: Path, group_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = _ensure_user_groups(st)
        target = next((g for g in groups if g.get("id") == group_id), None)
        if not target:
            return {"ok": False, "error_key": "v63ErrGone", "error": "User group not found"}
        if target.get("builtin"):
            return {"ok": False, "error_key": "v90ErrBuiltinRole", "error": "Built-in roles cannot be deleted. Change their permissions instead."}
        st["user_groups"] = [g for g in groups if g.get("id") != group_id]
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "rmm_user_group_deleted", "group_id": group_id, "name": target.get("name"), "actor": actor})
        return {"ok": True, "deleted": True}


def rmm_group_customer_scope(data_dir: Path, group_id: str) -> list[str] | None:
    """The customers a role is limited to, or None when it may see every customer."""
    gid = str(group_id or "").strip()
    if gid == "ugrp_admins":
        return None
    if gid in ("", RMM_NO_ROLE, RMM_UNAUTHENTICATED):
        return []
    with _STATE_LOCK:
        grp = next((g for g in _read_user_groups(data_dir) if g.get("id") == gid), None)
    if grp is None:
        # An unknown (e.g. deleted) role sees no customer, not every customer.
        return []
    cids = [str(c) for c in (grp.get("customer_ids") or []) if str(c)]
    return cids or None


# The refusals of check_rmm_permission, by error_key. rmm_permission_error() turns one back into an answer with its
# error_key and error_params, so the screens show it in the user's language (lang/*: same keys).
RMM_PERMISSION_ERRORS: dict[str, str] = {
    "rmmErrSignInRequired": "Unlock Z9 Control Center with the Admin PIN (or sign in) to use RMM.",
    "rmmErrNoRole": "Your account is not linked to an RMM role. Ask an administrator to map your sign-in group to one under RMM > User Groups.",
    "rmmErrUnknownGroup": "Unknown user group '{group}'",
    "rmmErrNoPermission": "User group '{group}' does not have '{perm}' permission.",
    "rmmErrNotCustomer": "User group '{group}' is not assigned to this customer.",
}


def _rmm_refusal(key: str, **params: str) -> str:
    return RMM_PERMISSION_ERRORS[key].format(**params)


def rmm_scope_agent_ids(data_dir: Path, group_id: str) -> set[str] | None:
    """The agent ids a role limited to some customers may see, or None when the role sees every customer."""
    scope = rmm_group_customer_scope(data_dir, group_id)
    if scope is None:
        return None
    allowed = set(scope)
    return {str(a.get("agent_id") or "") for a in (list_rmm_agents(data_dir).get("agents") or [])
            if str(a.get("customer_id") or "") in allowed}


def rmm_scope_refusal(data_dir: Path, group_id: str, agent_ids: list[str]) -> str:
    """A role limited to some customers may only act on those customers' agents: the refusal text, or "" to go on.
    Unknown agent ids pass (the action itself then fails)."""
    ids = [str(a).strip() for a in agent_ids if str(a or "").strip()]
    if not ids:
        return ""
    scope = rmm_group_customer_scope(data_dir, group_id)
    if scope is None:
        return ""
    allowed = set(scope)
    agents = {str(a.get("agent_id") or ""): a for a in (list_rmm_agents(data_dir).get("agents") or [])}
    for aid in ids:
        ag = agents.get(aid)
        if ag is not None and str(ag.get("customer_id") or "") not in allowed:
            return "Your role cannot manage this customer's endpoints."
    return ""


def rmm_permission_error(err: str) -> dict[str, Any]:
    """{"ok": False, "error": err}, plus error_key / error_params when err is one of RMM_PERMISSION_ERRORS."""
    out: dict[str, Any] = {"ok": False, "error": err}
    for key, tpl in RMM_PERMISSION_ERRORS.items():
        parts = re.split(r"\{(\w+)\}", tpl)
        rx = "".join(re.escape(x) if i % 2 == 0 else f"(?P<{x}>.*)" for i, x in enumerate(parts))
        m = re.fullmatch(rx, str(err or ""), re.S)
        if m:
            out["error_key"] = key
            if m.groupdict():
                out["error_params"] = m.groupdict()
            break
    return out


def check_rmm_permission(data_dir: Path, group_id: str, perm: str, customer_id: str = "") -> tuple[bool, str]:
    """Verify whether the active User Group is permitted to execute `perm` (optionally scoped to `customer_id`)."""
    gid = str(group_id or "").strip()
    if gid == RMM_UNAUTHENTICATED:
        return False, _rmm_refusal("rmmErrSignInRequired")
    if gid in ("", RMM_NO_ROLE):
        return False, _rmm_refusal("rmmErrNoRole")
    if gid == "ugrp_admins":
        return True, ""
    with _STATE_LOCK:
        groups = _read_user_groups(data_dir)
        grp = next((g for g in groups if g.get("id") == gid), None)
    if not grp:
        return False, _rmm_refusal("rmmErrUnknownGroup", group=gid)
    if not bool((grp.get("permissions") or {}).get(perm, False)):
        return False, _rmm_refusal("rmmErrNoPermission", group=str(grp.get("name", gid)), perm=perm)
    allowed_c = grp.get("customer_ids") or []
    if allowed_c and customer_id and customer_id not in allowed_c:
        return False, _rmm_refusal("rmmErrNotCustomer", group=str(grp.get("name", gid)))
    return True, ""


_STEP_UP_TOKENS: dict[str, dict[str, Any]] = {}
_STEP_UP_LOCK = threading.Lock()


def issue_step_up_token(data_dir: Path, operator: str = "admin", group_id: str = "ugrp_admins", ttl_sec: int = 300) -> dict[str, Any]:
    now = time.time()
    tok = "lnstp_" + secrets.token_urlsafe(24)
    exp = now + max(30, min(int(ttl_sec or 300), 1800))
    with _STEP_UP_LOCK:
        for k in [k for k, v in _STEP_UP_TOKENS.items() if float(v.get("expires_at", 0)) < now]:
            _STEP_UP_TOKENS.pop(k, None)
        _STEP_UP_TOKENS[tok] = {
            "operator": (operator or "admin")[:64],
            "group_id": (group_id or "ugrp_admins")[:64],
            "expires_at": exp,
        }
    _append_audit(data_dir, {"action": "rmm_step_up_verified", "operator": operator, "group_id": group_id})
    return {"ok": True, "step_up_token": tok, "expires_in_sec": int(exp - now)}


def verify_step_up_token(token: str) -> dict[str, Any] | None:
    tok = str(token or "").strip()
    if not tok:
        return None
    now = time.time()
    with _STEP_UP_LOCK:
        rec = _STEP_UP_TOKENS.get(tok)
        if not rec or float(rec.get("expires_at", 0)) < now:
            _STEP_UP_TOKENS.pop(tok, None)
            return None
        return dict(rec)


_RD_SESSIONS: dict[str, dict[str, Any]] = {}
_RD_LOCK = threading.Lock()
_RD_COND = threading.Condition(_RD_LOCK)

SESSION_NOT_ACTIVE = {"ok": False, "error_key": "liveErrNotActive", "error": "This session has ended. Open it again."}
_RD_REFUSED = ("denied", "locked")


def _rd_over(s: dict[str, Any]) -> bool:
    """Ended for good: nothing the endpoint or the page sends later brings it back."""
    return bool(s.get("stop") or s.get("ended_ts")) or s.get("status") in (*_RD_REFUSED, "ended")


def _dispatch_refusal(res: dict[str, Any]) -> dict[str, Any]:
    """The answer when the command that starts a session could not be queued."""
    return {"ok": False, "error": "Could not send the start command to the agent.",
            **{k: res[k] for k in ("error", "error_key", "error_params") if res.get(k)}}


def _sent_cmd_id(res: dict[str, Any]) -> str:
    return str(res.get("cmd_id") or (res.get("command") or {}).get("cmd_id") or "")


def set_agent_rd_consent(data_dir: Path, agent_id: str, require_consent: bool, group_id: str = "ugrp_admins") -> dict[str, Any]:
    if not require_consent:
        ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_remote_unattended")
        if not ok_p:
            return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        role = str(ag.get("device_role") or "workstation").lower()
        unatt_cap = bool((ag.get("capabilities") or {}).get("allow_unattended_rd", False))
        # STRICT ZERO-TRUST GUARD: Workstations NEVER allow disabling user consent remotely!
        if not require_consent and (role != "server" or not unatt_cap):
            return {
                "ok": False,
                "error_key": "rdErrUnattended",
                "error": "Unattended Remote Desktop override is only permitted on Server agents enrolled with allow_unattended_rd enabled. Workstation consent is hard-enforced ON.",
            }
        ag["rd_require_consent"] = bool(require_consent)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_rd_consent_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "rd_require_consent": ag["rd_require_consent"],
        })
        return {"ok": True, "agent_id": agent_id, "rd_require_consent": ag["rd_require_consent"]}


# Oldest agent that may run remote desktop or the web terminal. Older Windows agents start the helper in
# the wrong session (black or blue picture) and cannot send Ctrl+Alt+Del; keep in step with lannoc-rmm-console.js.
MIN_INTERACTIVE_AGENT_VERSION = "5.10.7"


def _agent_version_tuple(v: str) -> tuple[int, ...]:
    parts = []
    for p in str(v or "0").strip().lstrip("vV").split("-")[0].split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts or [0])


def agent_too_old_for_interactive(ag: dict[str, Any]) -> bool:
    """True when the agent is older than MIN_INTERACTIVE_AGENT_VERSION (unknown counts as too old)."""
    cur = _agent_version_tuple(str(ag.get("agent_version") or "0"))
    need = _agent_version_tuple(MIN_INTERACTIVE_AGENT_VERSION)
    width = max(len(cur), len(need))
    return cur + (0,) * (width - len(cur)) < need + (0,) * (width - len(need))


def _agent_outdated_error(ag: dict[str, Any], what: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error_code": "agent_outdated",
        "min_agent_version": MIN_INTERACTIVE_AGENT_VERSION,
        "error_key": "liveErrOutdated",
        "error_params": {"have": str(ag.get("agent_version") or "?"), "need": MIN_INTERACTIVE_AGENT_VERSION},
        "error": (
            f"{what} is disabled for this endpoint: its agent is v{ag.get('agent_version') or '?'}, "
            f"and {what.lower()} needs agent v{MIN_INTERACTIVE_AGENT_VERSION} or newer. Update the agent first."
        ),
    }


def _build_windows_rd_relay_script(session_id: str, operator: str, reason: str, require_consent: bool, pass_pin: bool = False) -> str:
    """Launch native compiled `lannoc-agent.exe rd-helper` inside the active interactive user desktop session.
    Zero PowerShell screen capture / Invoke-RestMethod -> never blocked by Windows Defender AMSI.
    """
    op_esc = str(operator or "LAN NOC Admin").replace("'", "''").replace('"', '')[:80]
    rsn_esc = str(reason or "Remote support session").replace("'", "''").replace('"', '')[:160]
    req_flag = " --require-consent" if require_consent else ""
    # The fallback helper runs as the signed-in user, who may not read config.json (SYSTEM and
    # Administrators only), so it gets the TLS pin on its command line (agents reporting "rd-pin-arg").
    pin_flag = "$(if ($cfg.pin_sha256) { ' --pin-sha256 ' + (($cfg.pin_sha256 -replace '[^0-9a-fA-F]', '')) })" if pass_pin else ""
    return (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        "$cfgRaw = [IO.File]::ReadAllText('C:\\ProgramData\\LAN-NOC-Agent\\config.json').TrimStart([char]0xFEFF)\n"
        "$cfg = $cfgRaw | ConvertFrom-Json\n"
        "if (-not $cfg) { exit 1 }\n"
        "$exe = 'C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.exe'\n"
        "$targetUser = ''\n"
        "try {\n"
        "  $q = (query user 2>$null) | Select-Object -Skip 1\n"
        "  foreach ($ln in $q) {\n"
        "    if ($ln -match 'Active') {\n"
        "      $u = (($ln -replace '^>', '').Trim() -split '\\s+')[0]\n"
        "      if ($u) { $targetUser = $u; break }\n"
        "    }\n"
        "  }\n"
        "} catch {}\n"
        "if (-not $targetUser) { try { $targetUser = (Get-CimInstance Win32_ComputerSystem).UserName } catch {} }\n"
        "if (-not $targetUser) {\n"
        "  try {\n"
        "    $exp = Get-CimInstance Win32_Process -Filter \"Name='explorer.exe'\" | Select-Object -First 1\n"
        "    if ($exp) { $o = Invoke-CimMethod -InputObject $exp -MethodName GetOwner; if ($o.User) { $targetUser = if ($o.Domain) { \"$($o.Domain)\\$($o.User)\" } else { $o.User } } }\n"
        "  } catch {}\n"
        "}\n"
        f"$spawnArgs = \"rd-spawn --server `\"$($cfg.server)`\" --token `\"$($cfg.agent_token)`\" --session-id {session_id} --operator `\"{op_esc}`\" --reason `\"{rsn_esc}`\"{req_flag}\"\n"
        # Not Start-Process -Wait: it puts the child in a job object, and a process in that job may not
        # start the helper in the user's session (ERROR_ACCESS_DENIED -> black or no picture).
        "$p = $null; $spMsg = ''\n"
        "try {\n"
        "  $psi = New-Object System.Diagnostics.ProcessStartInfo $exe, $spawnArgs\n"
        "  $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true\n"
        "  $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true\n"
        "  $p = [Diagnostics.Process]::Start($psi)\n"
        "  $errTask = $p.StandardError.ReadToEndAsync()\n"
        "  $spMsg = $p.StandardOutput.ReadToEnd()\n"
        "  if (-not $p.WaitForExit(60000)) { try { $p.Kill() } catch {} }\n"
        "  $spMsg = ($spMsg + ' ' + $errTask.Result).Trim()\n"
        "} catch { $spMsg = $_.Exception.Message }\n"
        "if ($p -and $p.ExitCode -eq 0) { Write-Output \"Launched SYSTEM rd-helper in active session (lock-screen & UAC enabled). $spMsg\"; exit 0 }\n"
        "Write-Output \"SYSTEM rd-spawn failed (exit $(if ($p) { $p.ExitCode } else { 'n/a' })): $spMsg -- falling back to a helper running as the signed-in user (no lock screen).\"\n"
        "if (-not $targetUser) { Write-Output 'No active desktop user session found.'; exit 1 }\n"
        f"$argsStr = \"rd-helper --server `\"$($cfg.server)`\" --token `\"$($cfg.agent_token)`\" --session-id {session_id} --operator `\"{op_esc}`\" --reason `\"{rsn_esc}`\"{req_flag}{pin_flag}\"\n"
        f"$taskName = 'LANNOC-RD-{session_id}'\n"
        "$act = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument ('--headless \"' + $exe + '\" ' + $argsStr) -WorkingDirectory 'C:\\Program Files\\LAN-NOC-Agent'\n"
        "$prin = New-ScheduledTaskPrincipal -UserId $targetUser -LogonType Interactive -RunLevel Highest\n"
        "$set = New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)\n"
        "Register-ScheduledTask -TaskName $taskName -Action $act -Principal $prin -Settings $set -Force | Out-Null\n"
        "Start-ScheduledTask -TaskName $taskName\n"
        "Start-Sleep -Seconds 2\n"
        "Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue\n"
        "Write-Output \"Launched native lannoc-agent rd-helper in interactive session for $targetUser\"\n"
    )


def _build_macos_rd_relay_script(session_id: str, operator: str, reason: str, require_consent: bool) -> str:
    """Start `lannoc-agent rd-helper` in the signed-in user's GUI session. The agent is a root LaunchDaemon,
    which cannot see the screen; `launchctl asuser` + `sudo -u` puts the helper in the user's session.
    With nobody signed in (login window) the helper runs as root and only reports that (status "locked")."""
    import shlex as _shlex
    op = _shlex.quote(str(operator or "LAN NOC Admin").replace("\n", " ")[:80])
    rsn = _shlex.quote(str(reason or "Remote support session").replace("\n", " ")[:160])
    sid = _shlex.quote(session_id)
    req = " --require-consent" if require_consent else ""
    return (
        'CFG="/Library/Application Support/LAN-NOC/agent.json"\n'
        'BIN="/Library/Application Support/LAN-NOC/LAN NOC Agent.app/Contents/MacOS/lannoc-agent"\n'
        '[ -x "$BIN" ] || BIN=/usr/local/bin/lannoc-agent\n'
        '[ -r "$CFG" ] || { echo "Agent config not found: $CFG" >&2; exit 1; }\n'
        # The config is JSON; read two string values without needing python or jq.
        'jv() { /usr/bin/sed -n "s/.*\\"$1\\"[[:space:]]*:[[:space:]]*\\"\\([^\\"]*\\)\\".*/\\1/p" "$CFG" | head -n 1; }\n'
        # The helper runs as the signed-in user, who may not read the config: hand over the certificate pin too.
        'SRV="$(jv server)"; TOK="$(jv agent_token)"; PIN="$(jv pin_sha256 | tr -cd 0-9a-fA-F)"\n'
        '[ -n "$SRV" ] && [ -n "$TOK" ] || { echo "server or agent_token missing in $CFG" >&2; exit 1; }\n'
        'U="$(/usr/bin/stat -f %Su /dev/console 2>/dev/null)"\n'
        'if [ -z "$U" ] || [ "$U" = root ] || [ "$U" = loginwindow ] || [ "$U" = _mbsetupuser ]; then\n'
        '  echo "Nobody is signed in on this Mac (login window)."\n'
        f'  "$BIN" rd-helper --server "$SRV" --token "$TOK" --session-id {sid} --operator {op} --reason {rsn} --pin-sha256 "$PIN"{req} </dev/null >/dev/null 2>&1\n'
        '  exit 0\n'
        'fi\n'
        'UIDN="$(/usr/bin/id -u "$U")"\n'
        # No nohup: under launchd it fails with "can't detach from console". Output goes to a file so the
        # agent's script runner does not wait for the helper (it runs as long as the session).
        'LOG="$(mktemp /tmp/lannoc-rd.XXXXXX)" || exit 1\n'
        f'/bin/launchctl asuser "$UIDN" /usr/bin/sudo -u "$U" "$BIN" rd-helper --server "$SRV" --token "$TOK" --session-id {sid} --operator {op} --reason {rsn} --pin-sha256 "$PIN"{req} </dev/null >"$LOG" 2>&1 &\n'
        'RP=$!; sleep 2\n'
        'if ! kill -0 "$RP" 2>/dev/null; then echo "The remote desktop helper stopped right after it started:" >&2; tail -n 15 "$LOG" >&2; rm -f "$LOG"; exit 1; fi\n'
        'rm -f "$LOG"\n'
        'echo "Remote desktop helper started in the session of $U (pid $RP)"\n'
    )


def start_rd_session(
    data_dir: Path,
    agent_id: str,
    operator: str = "admin",
    reason: str = "",
    group_id: str = "ugrp_admins",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_k = os_kind(str(ag.get("os") or ""))
        if os_k == "macos":
            if "mac-rd" not in (ag.get("features") or []):
                return {"ok": False, "error_code": "agent_outdated", "error_key": "rmmErrMacRdAgentOutdated",
                        "error": "Remote Desktop on a Mac needs the native Z9 Control Center agent v5.13.1 or newer. Update the agent first."}
        elif os_k != "windows":
            return {"ok": False, "error_key": "rdErrOs", "error": "Remote Desktop works on Windows and macOS. Use the Web Terminal for this endpoint."}
        if agent_too_old_for_interactive(ag):
            return _agent_outdated_error(ag, "Remote Desktop")
        cust_id = str(ag.get("customer_id") or "")
        hostname = str(ag.get("hostname") or agent_id)
        role = str(ag.get("device_role") or "workstation").lower()
        unatt_cap = bool((ag.get("capabilities") or {}).get("allow_unattended_rd", False))
        # Hard-enforce consent ON unless Server + allow_unattended_rd + explicitly disabled
        require_consent = True if (role != "server" or not unatt_cap) else bool(ag.get("rd_require_consent", True))

    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_remote_desktop", customer_id=cust_id)
    if not ok_p:
        return rmm_permission_error(err_p)
    if not require_consent:
        ok_u, err_u = check_rmm_permission(data_dir, group_id, "rmm_remote_unattended", customer_id=cust_id)
        if not ok_u:
            return rmm_permission_error(err_u)

    sid = "rd_" + secrets.token_hex(8)
    now = time.time()
    rec = {
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": (operator or "admin")[:64],
        "group_id": group_id,
        "reason": (reason or "Remote support")[:160],
        "require_consent": require_consent,
        "status": "pending_consent" if require_consent else "connecting",
        "created_at": _now_iso(),
        "created_ts": now,
        "updated_ts": now,
        "operator_seen_ts": now,
        "agent_seen_ts": 0.0,
        "data_dir": str(data_dir),
        "width": 0,
        "height": 0,
        "frame_b64": "",
        "frame_seq": 0,
        "inputs": [],
        "clipboard": "",
        "clip_seq": 0,
        "stop": False,
    }
    is_mac = os_k == "macos"
    if is_mac:
        scr = _build_macos_rd_relay_script(sid, rec["operator"], rec["reason"], require_consent)
    else:
        scr = _build_windows_rd_relay_script(sid, rec["operator"], rec["reason"], require_consent,
                                             pass_pin="rd-pin-arg" in (ag.get("features") or []))
    disp = dispatch_signed_command(
        data_dir,
        agent_id,
        scr,
        shell="bash" if is_mac else "powershell",
        script_name=f"[Remote Desktop] {rec['operator']} ({'consent' if require_consent else 'unattended'})",
        timeout_sec=600,
        actor=rec["operator"],
        inject_sdk=False,
    )
    if not disp.get("ok"):
        return _dispatch_refusal(disp)
    rec["launch_cmd_id"] = _sent_cmd_id(disp)

    with _RD_LOCK:
        _RD_SESSIONS[sid] = rec
    _slog.log_start(data_dir, sid, "rd", agent_id, hostname, rec["operator"], status=rec["status"],
                    reason=rec["reason"], require_consent=require_consent)
    _append_audit(data_dir, {
        "action": "rd_session_started",
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": rec["operator"],
        "require_consent": require_consent,
    })
    return {"ok": True, "session": {k: v for k, v in rec.items() if k not in ("frame_b64", "inputs", "clipboard", "data_dir")}}


def rd_agent_sync(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """The rd-helper on the endpoint. Frame posts send `no_inputs`; a separate input thread long-polls
    with `wait` (seconds). Older helpers do both in one request, which still works."""
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id required", "stop": True}
    try:
        wait = max(0.0, min(25.0, float(body.get("wait") or 0)))
    except (TypeError, ValueError):
        wait = 0.0
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s or s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Unknown session", "stop": True}
        if _rd_over(s):  # a frame that was still on its way
            return {"ok": True, "inputs": [], "stop": True}
        s["agent_seen_ts"] = time.time()
        changed = False
        st_in = str(body.get("status") or "").strip().lower()
        st_changed = ""
        if st_in in ("active", "denied", "locked", "ended") and s["status"] != st_in:
            s["status"] = st_in
            st_changed = st_in
            changed = True
            if st_in != "active":
                s["ended_ts"] = time.time()
                s["inputs"] = []
        # A picture is the last whole one (a JPEG or a video keyframe) and the parts that changed since. Each part keeps
        # the number of its update, so a page that missed some updates gets what it does not have yet.
        if body.get("frame_b64"):
            s["frame_b64"] = str(body["frame_b64"])[:4_000_000]
            s["frame_kind"] = "full"
            s["tiles"] = {}
            s["video_chunk_b64"] = ""
            s["base_seq"] = s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
            changed = True
        elif isinstance(body.get("tiles"), list) and body["tiles"]:
            clean_tiles = [
                {
                    "x": int(tl.get("x") or 0),
                    "y": int(tl.get("y") or 0),
                    "w": int(tl.get("w") or 0),
                    "h": int(tl.get("h") or 0),
                    "b64": str(tl["b64"])[:200_000],
                }
                for tl in body["tiles"][:128]
                if isinstance(tl, dict) and tl.get("b64")
            ]
            if clean_tiles:
                s["frame_kind"] = "tiles"
                s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
                parts = s["tiles"] if isinstance(s.get("tiles"), dict) else {}
                for tl in clean_tiles:
                    parts[(tl["x"], tl["y"])] = (s["frame_seq"], tl)
                s["tiles"] = dict(list(parts.items())[-4096:])
                changed = True
        elif body.get("video_chunk_b64"):
            s["frame_kind"] = "video"
            s["video_codec"] = str(body.get("video_codec") or "h264")[:16]
            s["video_keyframe"] = bool(body.get("video_keyframe"))
            s["video_chunk_b64"] = str(body["video_chunk_b64"])[:2_000_000]
            s["tiles"] = {}
            s["frame_b64"] = ""
            s["base_seq"] = s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
            changed = True
        if body.get("width"):
            s["width"] = int(body["width"])
        if body.get("height"):
            s["height"] = int(body["height"])
        if body.get("out_width"):
            s["out_width"] = int(body["out_width"])
        if body.get("out_height"):
            s["out_height"] = int(body["out_height"])
        for k in ("capture_ok", "as_system"):
            if isinstance(body.get(k), bool) and s.get(k) != body[k]:
                s[k] = body[k]
                changed = True
        if isinstance(body.get("desktop"), str):
            s["desktop"] = body["desktop"][:32]
        if isinstance(body.get("capture_error"), str):
            s["capture_error"] = body["capture_error"][:120]
        if isinstance(body.get("monitors"), list):
            mons = []
            for m in body["monitors"][:16]:
                if isinstance(m, dict):
                    mons.append({
                        "index": int(m.get("index") or len(mons)),
                        "width": int(m.get("width") or 0),
                        "height": int(m.get("height") or 0),
                        "primary": bool(m.get("primary")),
                    })
            s["monitors"] = mons
        if body.get("active_monitor") is not None:
            try:
                s["active_monitor"] = max(0, min(15, int(body.get("active_monitor") or 0)))
            except (TypeError, ValueError):
                pass
        if isinstance(body.get("privacy_curtain"), bool):
            if s.get("privacy_curtain") != body["privacy_curtain"]:
                s["privacy_curtain"] = body["privacy_curtain"]
                changed = True
        if isinstance(body.get("wts_sessions"), list):
            wlist = []
            for ws in body["wts_sessions"][:32]:
                if isinstance(ws, dict):
                    try:
                        ws_id = int(ws.get("id"))
                    except (TypeError, ValueError):
                        continue
                    wlist.append({
                        "id": ws_id,
                        "user": str(ws.get("user") or "")[:64],
                        "station": str(ws.get("station") or "")[:48],
                        "state": str(ws.get("state") or "")[:24],
                        "active": bool(ws.get("active")),
                    })
            if wlist != s.get("wts_sessions"):
                s["wts_sessions"] = wlist
                changed = True
        if body.get("active_wts_session") is not None:
            try:
                s["active_wts_session"] = int(body.get("active_wts_session"))
            except (TypeError, ValueError):
                pass
        if body.get("actual_fps") is not None:
            try:
                s["actual_fps"] = round(max(0.0, min(120.0, float(body.get("actual_fps") or 0))), 1)
            except (TypeError, ValueError):
                pass
        if isinstance(body.get("hw_encoder"), str):
            s["hw_encoder"] = body["hw_encoder"][:48]
        if isinstance(body.get("transport_mode"), str) and body["transport_mode"] in ("webrtc", "ws", "http"):
            s["transport_mode"] = body["transport_mode"]
        if isinstance(body.get("clipboard"), str):
            s["clipboard"] = body["clipboard"][:100_000]
            s["clip_seq"] = int(s.get("clip_seq") or 0) + 1
            changed = True
        s["updated_ts"] = time.time()
        if changed:
            _RD_COND.notify_all()
        out_inputs: list[dict[str, Any]] = []
        if not body.get("no_inputs"):
            if wait and not s.get("inputs") and not s.get("stop"):
                _RD_COND.wait_for(lambda: bool(s.get("inputs")) or bool(s.get("stop")), timeout=wait)
            out_inputs = list(s.get("inputs") or [])
            s["inputs"] = []
        s["agent_seen_ts"] = time.time()
        stop_flag = _rd_over(s)
    if st_changed == "active":
        _slog.log_update(data_dir, sid, status="active", connected_at=_now_iso())
    elif st_changed in ("denied", "locked", "ended"):
        _slog.log_update(data_dir, sid, ended=True, status=st_changed)
    if st_in in ("denied", "ended"):
        _append_audit(data_dir, {"action": f"rd_session_{st_in}", "session_id": sid, "agent_id": agent_id})
    return {"ok": True, "inputs": out_inputs, "stop": stop_flag}


def rd_operator_poll(session_id: str, since_frame: int = -1, since_clip: int = -1, wait: float = 0) -> dict[str, Any]:
    """Latest frame. With `since_frame` the frame is only sent when it is newer; with `wait` the call
    returns as soon as there is a new frame, clipboard text or status (long-poll)."""
    wait = max(0.0, min(25.0, float(wait or 0)))
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s:
            return dict(SESSION_NOT_ACTIVE)
        s["operator_seen_ts"] = time.time()
        st0 = s["status"]
        eff_wait = min(wait, 8.0) if st0 == "active" else wait
        if eff_wait and since_frame >= 0 and s["frame_seq"] <= since_frame and not s["stop"]:
            _RD_COND.wait_for(
                lambda: s["frame_seq"] > since_frame or s["stop"] or s["status"] != st0
                or (since_clip >= 0 and int(s.get("clip_seq") or 0) > since_clip),
                timeout=eff_wait,
            )
        s["operator_seen_ts"] = time.time()
        try:
            last_sync_ts = float(s.get("updated_ts") or s.get("created_ts") or time.time())
        except (TypeError, ValueError):
            last_sync_ts = time.time()
        parts = s["tiles"] if isinstance(s.get("tiles"), dict) else {}
        whole = int(s.get("base_seq") or 0) > since_frame
        out = {
            "ok": True,
            "session_id": s["session_id"],
            "status": s["status"],
            "agent_sync_age_sec": round(max(0.0, time.time() - last_sync_ts), 1),
            "require_consent": s["require_consent"],
            "width": s["width"],
            "height": s["height"],
            "out_width": int(s.get("out_width") or s["width"] or 0),
            "out_height": int(s.get("out_height") or s["height"] or 0),
            "frame_seq": s["frame_seq"],
            "frame_kind": s.get("frame_kind") or "full",
            "frame_b64": s["frame_b64"] if whole else "",
            "tiles": [tl for n, tl in parts.values() if n > since_frame],
            "video_chunk_b64": (s.get("video_chunk_b64") or "") if whole else "",
            "video_codec": str(s.get("video_codec") or ""),
            "video_keyframe": bool(s.get("video_keyframe")),
            "clip_seq": int(s.get("clip_seq") or 0),
            "stop": s["stop"],
            "error": s.get("error") or "",
            "capture_ok": s.get("capture_ok"),
            "as_system": s.get("as_system"),
            "desktop": s.get("desktop") or "",
            "capture_error": s.get("capture_error") or "",
            "monitors": s.get("monitors") or [],
            "active_monitor": int(s.get("active_monitor") or 0),
            "privacy_curtain": bool(s.get("privacy_curtain")),
            "wts_sessions": s.get("wts_sessions") or [],
            "active_wts_session": s.get("active_wts_session"),
            "chat_seq": int(s.get("chat_seq") or 0),
            "chat_messages": list(s.get("chat_messages") or [])[-100:],
            "target_fps": int(s.get("target_fps") or 30),
            "actual_fps": float(s.get("actual_fps") or 0.0),
            "hw_encoder": str(s.get("hw_encoder") or ""),
            "transport_mode": str(s.get("transport_mode") or "ws"),
            "rtc_state": str(s.get("rtc_state") or "idle"),
        }
        if since_clip >= 0 and out["clip_seq"] > since_clip:
            out["clipboard"] = s.get("clipboard") or ""
        return out


def rd_send_chat(
    data_dir: Path,
    session_id: str,
    sender: str,
    author: str,
    text: str,
    agent_id: str = "",
) -> dict[str, Any]:
    """Phase 25.16: Append a Technician <-> End-User live support chat message to an active RD session."""
    sid = str(session_id or "").strip()
    snd = "user" if str(sender or "").strip().lower() == "user" else "tech"
    msg_txt = str(text or "").strip()[:1000]
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    if not msg_txt:
        return {"ok": False, "error": "Message text is required"}
    auth_lbl = str(author or ("User" if snd == "user" else "Technician")).strip()[:64]
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        if snd == "user" and agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent"}
        seq = int(s.get("chat_seq") or 0) + 1
        s["chat_seq"] = seq
        rec = {
            "seq": seq,
            "sender": snd,
            "author": auth_lbl,
            "text": msg_txt,
            "ts": _now_iso(),
        }
        msgs = s.setdefault("chat_messages", [])
        msgs.append(rec)
        if len(msgs) > 200:
            del msgs[:-200]
        if snd == "tech":
            s.setdefault("inputs", []).append({
                "type": "chat",
                "seq": seq,
                "author": auth_lbl,
                "text": msg_txt,
                "ts": rec["ts"],
            })
        s["updated_ts"] = time.time()
        _RD_COND.notify_all()
        aid = str(s.get("agent_id") or "")
    _append_audit(data_dir, {"action": "rd_chat", "session_id": sid, "agent_id": aid, "sender": snd, "author": auth_lbl})
    return {"ok": True, "message": rec, "chat_seq": seq}


def rd_get_chat(session_id: str, since_seq: int = 0, agent_id: str = "") -> dict[str, Any]:
    """Phase 25.16: Fetch live support chat messages for an RD session (since `since_seq`)."""
    sid = str(session_id or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    try:
        since = max(0, int(since_seq or 0))
    except (TypeError, ValueError):
        since = 0
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s:
            return {**SESSION_NOT_ACTIVE, "stop": True}
        if agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent", "stop": True}
        msgs = [m for m in (s.get("chat_messages") or []) if int(m.get("seq") or 0) > since]
        stop_flag = _rd_over(s)
        return {
            "ok": True,
            "session_id": sid,
            "chat_seq": int(s.get("chat_seq") or 0),
            "messages": msgs,
            "stop": stop_flag,
        }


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


_RD_INPUT_TYPES = ("click", "dblclick", "rclick", "mousedown", "mouseup", "move", "wheel", "text", "key", "cad", "paste", "quality", "monitor", "codec", "fps", "transport", "privacy", "session")
_RD_SETTINGS = ("quality", "codec", "fps", "transport")  # how the picture is sent: may be chosen before the session runs


def rd_operator_input(session_id: str, body: dict[str, Any]) -> dict[str, Any]:
    ev_type = str(body.get("type") or "").strip().lower()
    if ev_type not in _RD_INPUT_TYPES:
        return {"ok": False, "error": f"Unsupported input type '{ev_type}'"}
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        if s.get("status") != "active" and ev_type not in _RD_SETTINGS:
            # It would be kept and then played on the remote computer the moment its user agrees.
            return {"ok": False, "error_key": "liveErrWaiting", "error": "The remote computer has not started the session yet."}
        ev: dict[str, Any] = {"type": ev_type}
        if ev_type == "text":
            ev["text"] = str(body.get("text") or "")[:2000]
        elif ev_type == "quality":
            lvl = str(body.get("level") or "").strip().lower()
            if lvl not in ("low", "balanced", "high", "full"):
                return {"ok": False, "error": "level must be low, balanced, high or full"}
            ev["level"] = lvl
            s["quality"] = lvl
        elif ev_type == "monitor":
            try:
                idx = max(0, min(15, int(body.get("index") or 0)))
            except (TypeError, ValueError):
                return {"ok": False, "error": "index must be an integer 0..15"}
            ev["index"] = idx
            s["active_monitor"] = idx
        elif ev_type == "codec":
            c = str(body.get("codec") or "tiles").strip().lower()
            if c not in ("tiles", "h264", "vp8", "vp9", "jpeg", "auto"):
                return {"ok": False, "error": "codec must be tiles, h264, vp8, vp9, jpeg or auto"}
            ev["codec"] = c
            s["preferred_codec"] = c
        elif ev_type == "fps":
            try:
                fps_v = max(8, min(60, int(body.get("fps") or 30)))
            except (TypeError, ValueError):
                return {"ok": False, "error": "fps must be an integer 8..60"}
            ev["fps"] = fps_v
            s["target_fps"] = fps_v
        elif ev_type == "transport":
            tr = str(body.get("transport") or "auto").strip().lower()
            if tr not in ("auto", "webrtc", "ws"):
                return {"ok": False, "error": "transport must be auto, webrtc, or ws"}
            ev["transport"] = tr
            if tr == "ws":
                s["transport_mode"] = "ws"
        elif ev_type == "privacy":
            en = bool(body.get("enabled"))
            ev["enabled"] = en  # shown as on when the endpoint reports it
        elif ev_type == "session":
            try:
                ws_id = max(0, min(65535, int(body.get("wts_session_id"))))
            except (TypeError, ValueError):
                return {"ok": False, "error": "wts_session_id must be an integer"}
            ev["wts_session_id"] = ws_id
            s["active_wts_session"] = ws_id
        elif ev_type == "paste":
            ev["text"] = str(body.get("text") or "")[:100_000]
        elif ev_type == "key":
            ev["key"] = str(body.get("key") or "")[:24]
            ev["ctrl"] = bool(body.get("ctrl", False))
            ev["alt"] = bool(body.get("alt", False))
            ev["shift"] = bool(body.get("shift", False))
            ev["meta"] = bool(body.get("meta", False))
        elif ev_type == "wheel":
            ev["x"] = max(0, min(int(body.get("x") or 0), 8192))
            ev["y"] = max(0, min(int(body.get("y") or 0), 8192))
            ev["delta"] = max(-1200, min(1200, int(body.get("delta") or 0)))
        elif ev_type in ("click", "dblclick", "rclick", "move", "mousedown", "mouseup"):
            ev["x"] = max(0, min(int(body.get("x") or 0), 8192))
            ev["y"] = max(0, min(int(body.get("y") or 0), 8192))
            if ev_type in ("mousedown", "mouseup"):
                ev["btn"] = max(0, min(2, int(body.get("btn") or 0)))
        q = s.setdefault("inputs", [])
        if ev_type == "move" and q and q[-1].get("type") == "move":
            q[-1] = ev  # only the newest pointer position matters
        else:
            q.append(ev)
        del q[:-500]
        _RD_COND.notify_all()
        return {"ok": True}


def stop_rd_session(data_dir: Path, session_id: str, actor: str = "admin", status: str = "ended", error: str = "") -> dict[str, Any]:
    """Ends a session. status: how it ended, for the session log (the page shows its own words for each)."""
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s:
            return {"ok": True, "stopped": False}
        s["stop"] = True
        if not s.get("ended_ts"):
            s["ended_ts"] = time.time()
            s["status"] = status
            s["error"] = error
        s["inputs"] = []
        _RD_COND.notify_all()
        dur = round(time.time() - float(s.get("created_ts") or time.time()), 1)
        aid, cmd_id = s.get("agent_id", ""), str(s.get("launch_cmd_id") or "")
    _take_back_launch(data_dir, cmd_id, actor)
    _slog.log_update(data_dir, session_id, ended=True, status=status, ended_by=actor)
    _append_audit(data_dir, {"action": "rd_session_stopped", "session_id": session_id, "agent_id": aid, "actor": actor, "duration_sec": dur, "status": status})
    return {"ok": True, "stopped": True, "duration_sec": dur}


def _take_back_launch(data_dir: Path, cmd_id: str, actor: str) -> None:
    """An endpoint that was offline would otherwise start the helper (and ask its user) when it comes back."""
    with _STATE_LOCK:
        cmd = (_load_state_ro(data_dir).get("commands") or {}).get(cmd_id)
        waiting = bool(cmd) and cmd.get("status") == "queued"
    if waiting:
        cancel_queued_command(data_dir, cmd_id=cmd_id, actor=actor)


# ---------------------------------------------------------------------------
# Phase 16.3: Custom Log & Event Alert Rules (Event Viewer / Syslog / Custom Log)
# ---------------------------------------------------------------------------
MAX_LOG_LINE_SEARCHED = 4000


@functools.lru_cache(maxsize=512)
def _pattern_too_slow(pattern: str) -> bool:
    """Whether a search text can take for ever on some line: a repeat inside a repeat, like (a+)+, choices inside one, or
    wildcards side by side. The search runs while the whole RMM waits, and Python cannot stop it."""
    try:
        parsed = _re_parser.parse(pattern, re.IGNORECASE)
    except re.error:
        return False
    many = 5

    def parts(av: Any) -> list[Any]:
        if isinstance(av, _re_parser.SubPattern):
            return [av]
        return [p for x in av for p in parts(x)] if isinstance(av, (list, tuple)) else []

    def varies(seq: Any) -> bool:
        return any(str(op) == "BRANCH" or ("REPEAT" in str(op) and av[0] != av[1]) or any(varies(p) for p in parts(av)) for op, av in seq)

    def long_repeat(seq: Any) -> bool:
        return any(("REPEAT" in str(op) and av[1] - av[0] > many) or any(long_repeat(p) for p in parts(av)) for op, av in seq)

    def slow(seq: Any) -> bool:
        side_by_side = wildcards = 0
        for op, av in seq:
            if "REPEAT" in str(op):
                low, high, inner = av
                if (high > many and varies(inner)) or (high > 1 and long_repeat(inner)):
                    return True
                side_by_side += high - low > many
                wildcards += high - low > many and str(inner[0][0]) == "ANY"
                if side_by_side > 3 or wildcards > 1:
                    return True
            else:
                side_by_side = wildcards = 0
            if any(slow(p) for p in parts(av)):
                return True
        return False

    return slow(parsed)


def list_log_alert_rules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        rules = _private_copy(_load_state_ro(data_dir).get("log_alert_rules") or [])
    for r in rules:
        if _pattern_too_slow(str(r.get("pattern") or "")):
            r["too_slow"] = True
    return {"ok": True, "rules": rules}


def save_log_alert_rule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    source_type = str(body.get("source_type") or "windows_event").strip().lower()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Alert rule name is required"}
    if source_type not in ("windows_event", "syslog", "custom_file"):
        return {"ok": False, "error": "source_type must be 'windows_event', 'syslog', or 'custom_file'"}
    pattern = str(body.get("pattern") or "").strip()[:240]
    event_id = str(body.get("event_id") or "").strip()[:32]
    log_path = str(body.get("log_path") or "").strip()[:260]
    if source_type == "custom_file" and not log_path:
        return {"ok": False, "error_key": "v90ErrLogPath", "error": "Enter the path of the log file."}
    if not pattern and (not event_id or source_type == "custom_file"):  # a log file has no event IDs
        return {"ok": False, "error_key": "v90ErrPattern", "error": "Enter the text to look for."}
    # Validate regex syntax safely
    if pattern:
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            return {"ok": False, "error_key": "v90ErrRegex", "error_params": {"why": str(exc)}, "error": f"The search text is not a valid pattern: {exc}"}
        if _pattern_too_slow(pattern):
            return {"ok": False, "error_key": "epErrRegexSlow", "error": "This search text could take for ever on some lines, so it is not used. Leave out repeats inside repeats, such as (a+)+."}
    sev = str(body.get("severity") or "warn").strip().lower()
    if sev not in ("info", "warn", "critical"):
        sev = "warn"
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rules = st.setdefault("log_alert_rules", [])
        rid = str(body.get("id") or ("lgr_" + secrets.token_hex(6))).strip()
        rec = {
            "id": rid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "source_type": source_type,
            "log_name": str(body.get("log_name") or "").strip()[:64],
            "event_id": event_id,
            "level": str(body.get("level") or "").strip()[:32],
            "log_path": log_path,
            "pattern": pattern,
            "severity": sev,
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "role_filter": str(body.get("role_filter") or "").strip().lower()[:24],
            "cooldown_min": max(1, min(int(body.get("cooldown_min") or 15), 1440)),
            "updated_at": _now_iso(),
        }
        prev = next((r for r in rules if r.get("id") == rid), None)
        if prev and prev.get("last_scan_at"):
            rec["last_scan_at"], rec["last_scan_sent"] = prev["last_scan_at"], prev.get("last_scan_sent", 0)
        rules[:] = [r for r in rules if r.get("id") != rid]
        rules.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "log_alert_rule_saved", "rule_id": rid, "name": name, "source_type": source_type})
        return {"ok": True, "rule": rec}


def delete_log_alert_rule(data_dir: Path, rule_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("log_alert_rules") or [])
        st["log_alert_rules"] = [r for r in (st.get("log_alert_rules") or []) if r.get("id") != rule_id]
        gone = len(st["log_alert_rules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "log_alert_rule_deleted", "rule_id": rule_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def _evaluate_log_alerts_in_lock(data_dir: Path, st: dict[str, Any], agent_id: str, ag: dict[str, Any]) -> int:
    """Match enabled windows_event / syslog rules against incoming agent telemetry with cooldown dedup."""
    rules = st.get("log_alert_rules") or []
    if not rules or ag.get("revoked"):
        return 0
    tel = ag.get("telemetry") or {}
    ev_logs = _event_log.read(data_dir, agent_id, tel)
    crit_ev = tel.get("critical_events") or []
    if not ev_logs and not crit_ev:
        return 0
    now = time.time()
    ag_cust = str(ag.get("customer_id") or "")
    ag_role = str(ag.get("device_role") or "workstation").lower()
    ag_os = str(ag.get("os") or "linux").lower()
    last_fired = ag.setdefault("log_rule_last_fired", {})
    # The agent sends the same recent events at every check-in: each one counts once per rule.
    counted = ag.setdefault("log_rule_seen", {})
    for gone in set(counted) - {str(r.get("id") or "") for r in rules}:
        counted.pop(gone)
    fired = 0

    for r in rules:
        if not r.get("enabled"):
            continue
        stype = str(r.get("source_type") or "")
        if stype == "custom_file" or _pattern_too_slow(str(r.get("pattern") or "")):
            continue  # the list of rules says that it is too slow
        if stype == "windows_event" and ag_os != "windows":
            continue
        if stype == "syslog" and ag_os == "windows":
            continue
        if r.get("customer_id") and str(r["customer_id"]) != ag_cust:
            continue
        if r.get("role_filter") and str(r["role_filter"]).lower() != ag_role:
            continue
        rid = str(r.get("id") or "")
        cd_sec = max(60, int(r.get("cooldown_min") or 15) * 60)
        if (now - float(last_fired.get(rid) or 0)) < cd_sec:
            continue

        pat_re = re.compile(r["pattern"], re.IGNORECASE) if r.get("pattern") else None
        want_eid = str(r.get("event_id") or "").strip()
        want_log = str(r.get("log_name") or "").strip().lower()
        want_lvl = str(r.get("level") or "").strip().lower()

        seen, matches = set(counted.get(rid) or []), []
        for ev in ev_logs or []:
            if want_log and want_log != "all" and str(ev.get("log") or "").lower() != want_log:
                continue
            if want_lvl and want_lvl != "all" and str(ev.get("level") or "").lower() != want_lvl:
                continue
            if want_eid and str(ev.get("event_id") or "") != want_eid:
                continue
            hay = f"{ev.get('event_id', '')} {ev.get('source', '')} {ev.get('message', '')}"
            if pat_re and not pat_re.search(hay[:MAX_LOG_LINE_SEARCHED]):
                continue
            matches.append((_sha256_hex(f"{ev.get('time')}|{ev.get('log')}|{hay}")[:16], f"[{ev.get('log', stype)} ID:{ev.get('event_id', '-')}] {str(ev.get('message') or '')[:220]}"))
        # On Windows the short list holds errors of the System log; it only counts when the agent sends no event log.
        win = stype == "windows_event"
        if ev_logs is None and (not win or (want_log in ("", "all", "system") and want_lvl in ("", "all", "error"))):
            for line in crit_ev:
                s = str(line)
                if want_eid and (s.split(":", 1)[0].strip() != want_eid if win else want_eid not in s):
                    continue
                if pat_re and not pat_re.search(s):
                    continue
                matches.append((_sha256_hex(s)[:16], s[:240]))

        matched_msg = next((msg for key, msg in matches if key not in seen), "")
        if matched_msg:
            alerts = ag.setdefault("alerts", [])
            title = f"[Log Rule] {r['name']}"
            rec = {
                "id": "alrt_" + secrets.token_hex(5),
                "title": title[:140],
                "message": matched_msg[:500],
                "severity": r.get("severity") or "warn",
                **_alert_i18n("v85AlertLogRuleTitle", {"name": str(r["name"])[:120]}),
                "rule_id": rid,
                "created_at": _now_iso(),
            }
            alerts[:] = [a for a in alerts if a.get("title") != rec["title"]]
            alerts.insert(0, rec)
            del alerts[30:]
            _psa_alert_ticket(data_dir, ag, rec["title"], str(rec["severity"]), rec)
            last_fired[rid] = now
            counted[rid] = [key for key, _ in matches]
            fired += 1

    if fired:
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "log_alert_rules_triggered", "agent_id": agent_id, "count": fired})
    return fired


def run_custom_log_scan_on_agent(data_dir: Path, agent_id: str, rule_id: str, actor: str = "admin", only_new: bool = False) -> dict[str, Any]:
    """Dispatch a signed custom log file tail/pattern scan onto an agent; raises Rmm-Alert if matched. only_new: what was
    written since the last scan (the endpoint remembers how far it got); else the last 400 lines."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        rule = next((r for r in (st.get("log_alert_rules") or []) if r.get("id") == rule_id), None)
        if not rule:
            return {"ok": False, "error_key": "v63ErrGone", "error": "Log alert rule not found"}
        os_name = str(ag.get("os") or "linux").lower()
    lpath = str(rule.get("log_path") or "").strip()
    pat = str(rule.get("pattern") or "").strip()
    if not lpath or not pat:
        return {"ok": False, "error_key": "v90ErrPattern", "error": "Enter the text to look for."}
    title = f"[Log Rule] {rule['name']}"
    sev = str(rule.get("severity") or "warn")
    mark = "logscan-" + re.sub(r"[^A-Za-z0-9_]", "", str(rule_id))[:40]

    if os_name == "windows":
        p_esc = lpath.replace("'", "''")
        pat_esc = pat.replace("'", "''")
        t_esc = title.replace("'", "''")
        scr = (
            f"$p = '{p_esc}'; $pat = '{pat_esc}'\n"
            "if (-not (Test-Path $p)) { Write-Output \"Log file not found: $p\"; exit 0 }\n"
            f"$mk = 'C:\\ProgramData\\LAN-NOC-Agent\\{mark}'; $onlyNew = {'$true' if only_new else '$false'}\n"
            "New-Item -ItemType Directory -Force (Split-Path $mk) | Out-Null\n"
            "$born = (Get-Item $p).CreationTimeUtc.Ticks\n"
            "$was = @(); if (Test-Path $mk) { $was = ([string](Get-Content $mk -First 1)).Split(' ') }\n"
            "$fs = [IO.File]::Open($p, 'Open', 'Read', [IO.FileShare]'ReadWrite, Delete')\n"
            "try {\n"
            "  $len = $fs.Length\n"
            "  if ($onlyNew -and $was.Count -eq 2 -and $was[0] -eq [string]$born -and [int64]$was[1] -le $len) {\n"
            "    $enc = [Text.Encoding]::UTF8; if ($fs.ReadByte() -eq 255 -and $fs.ReadByte() -eq 254) { $enc = [Text.Encoding]::Unicode }\n"
            "    $fs.Position = [int64]$was[1]\n"
            "    $lines = (New-Object IO.StreamReader($fs, $enc)).ReadToEnd() -split \"`r?`n\"; $len = $fs.Position\n"
            "  } else { $lines = Get-Content -Path $p -Tail 400 }\n"
            "} finally { $fs.Close() }\n"
            "Set-Content -Path $mk -Value \"$born $len\" -Encoding ASCII\n"
            "$hits = @($lines | Select-String -Pattern $pat | Select-Object -Last 5)\n"
            "if ($hits) {\n"
            "  $msg = ($hits | ForEach-Object { $_.Line }) -join ' | '\n"
            f"  Rmm-Alert '{t_esc}' $msg '{sev}'\n"
            "  Write-Output \"Matched $($hits.Count) line(s) in $p\"\n"
            "} else { Write-Output \"0 matches in $p\" }\n"
        )
        return dispatch_signed_command(data_dir, agent_id, scr, shell="powershell", script_name=f"[Log Scan] {rule['name']}", timeout_sec=60, actor=actor, inject_sdk=True)

    p_esc = lpath.replace("'", "'\"'\"'")
    pat_esc = pat.replace("'", "'\"'\"'")
    t_esc = title.replace("'", "'\"'\"'")
    scr = (
        f"LOGP='{p_esc}'; PAT='{pat_esc}'\n"
        "if [ ! -f \"$LOGP\" ]; then echo \"Log file not found: $LOGP\"; exit 0; fi\n"
        "D=/var/lib/lannoc-agent; [ \"$(uname -s)\" = Darwin ] && D='/Library/Application Support/LAN-NOC'\n"
        f"mkdir -p \"$D\"; MARK=\"$D/{mark}\"; ONLY_NEW={int(only_new)}\n"
        "INODE=$(ls -i \"$LOGP\" | awk '{print $1}'); SIZE=$(wc -c < \"$LOGP\" | tr -d ' '); WAS=$(cat \"$MARK\" 2>/dev/null || true)\n"
        "FROM=${WAS#* }; case \"$FROM\" in ''|*[!0-9]*) FROM=-1 ;; esac\n"
        "if [ \"$ONLY_NEW\" = 1 ] && [ \"${WAS%% *}\" = \"$INODE\" ] && [ \"$FROM\" -ge 0 ] && [ \"$SIZE\" -ge \"$FROM\" ]; then NEW_LINES() { tail -c +$((FROM+1)) \"$LOGP\" | head -c $((SIZE-FROM)); }\n"
        "else NEW_LINES() { tail -n 400 \"$LOGP\"; }; fi\n"
        # -P knows \d and \w like the rule's own check does; some systems only have -E.
        "G=-E; echo x | grep -P x >/dev/null 2>&1 && G=-P\n"
        "HITS=$(NEW_LINES | grep -i $G -e \"$PAT\" | tail -n 5 || true)\n"
        "printf '%s %s\\n' \"$INODE\" \"$SIZE\" > \"$MARK\"\n"
        "if [ -n \"$HITS\" ]; then\n"
        f"  rmm_alert '{t_esc}' \"$(echo \"$HITS\" | tr '\\n' ' ' | cut -c1-450)\" '{sev}'\n"
        "  echo \"Matched lines in $LOGP\"\n"
        "else echo \"0 matches in $LOGP\"; fi\n"
    )
    return dispatch_signed_command(data_dir, agent_id, scr, shell="bash", script_name=f"[Log Scan] {rule['name']}", timeout_sec=60, actor=actor, inject_sdk=True)


def _log_rule_targets(st: dict[str, Any], rule: dict[str, Any]) -> list[str]:
    """Online endpoints with remote execution that a custom-file rule applies to (customer / role filters)."""
    out = []
    for aid, ag in (st.get("agents") or {}).items():
        if not is_agent_online(ag) or not (ag.get("capabilities") or {}).get("remote_exec"):
            continue
        if rule.get("customer_id") and str(rule["customer_id"]) != str(ag.get("customer_id") or ""):
            continue
        if rule.get("role_filter") and str(rule["role_filter"]).lower() != str(ag.get("device_role") or "workstation").lower():
            continue
        out.append(str(aid))
    return out


def run_custom_log_scan_all(data_dir: Path, rule_id: str, actor: str = "admin", agent_id: str = "", only_new: bool = False) -> dict[str, Any]:
    """Scan a custom-file rule on one endpoint, or on every endpoint it applies to."""
    if agent_id:
        r = run_custom_log_scan_on_agent(data_dir, agent_id, rule_id, actor=actor)
        return {**r, "sent": 1 if r.get("ok") else 0}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rule = next((r for r in (st.get("log_alert_rules") or []) if r.get("id") == rule_id), None)
        if not rule:
            return {"ok": False, "error_key": "v63ErrGone", "error": "Log alert rule not found"}
        targets = _log_rule_targets(st, rule)
    if not targets:
        return {"ok": False, "error_key": "v90ErrNoLogTargets", "error": "No endpoint that is online and allows remote control matches this rule."}
    sent = sum(1 for aid in targets if run_custom_log_scan_on_agent(data_dir, aid, rule_id, actor=actor, only_new=only_new).get("ok"))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        for r in st.get("log_alert_rules") or []:
            if r.get("id") == rule_id:
                r["last_scan_at"] = _now_iso()
                r["last_scan_sent"] = sent
        _save_state(data_dir, st)
    return {"ok": True, "sent": sent, "targets": len(targets)}


def evaluate_due_log_file_scans(data_dir: Path) -> int:
    """Scheduler loop: custom-file rules scan their endpoints again once their cooldown has passed."""
    now = datetime.datetime.now(datetime.timezone.utc)
    with _STATE_LOCK:
        rules = [dict(r) for r in (_load_state(data_dir).get("log_alert_rules") or [])
                 if r.get("enabled") and r.get("source_type") == "custom_file"]
    ran = 0
    for r in rules:
        every = datetime.timedelta(minutes=max(5, int(r.get("cooldown_min") or 15)))
        try:
            last = datetime.datetime.fromisoformat(str(r.get("last_scan_at") or "").replace("Z", "+00:00"))
        except ValueError:
            last = None
        if last and now - last < every:
            continue
        res = run_custom_log_scan_all(data_dir, str(r.get("id")), actor="log-alert schedule", only_new=True)
        if not res.get("ok"):
            # Nothing to scan right now: still note the attempt so the loop does not retry every minute.
            with _STATE_LOCK:
                st = _load_state(data_dir)
                for x in st.get("log_alert_rules") or []:
                    if x.get("id") == r.get("id"):
                        x["last_scan_at"] = _now_iso()
                _save_state(data_dir, st)
        ran += 1
    return ran


# ---------------------------------------------------------------------------
# Phase 16.5: Task Manager, Inventory/S.M.A.R.T./BitLocker Escrow, WoL & Maintenance Windows
# ---------------------------------------------------------------------------
_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}$")


_PROCS_PS = (
    "$cores = [Environment]::ProcessorCount\n"
    "$perf = @{}\n"
    "Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -ErrorAction SilentlyContinue | Where-Object { $_.IDProcess -gt 0 } | "
    "ForEach-Object { $perf[[int]$_.IDProcess] = [double]$_.PercentProcessorTime }\n"
    "$procs = @(Get-Process | ForEach-Object { [pscustomobject]@{ pid=$_.Id; name=$_.ProcessName; cpu=[math]::Round(([double]$perf[[int]$_.Id] / $cores),1); "
    "mem_mb=[math]::Round($_.WorkingSet64/1MB,1) } } | Sort-Object cpu, mem_mb -Descending | Select-Object -First 50)\n"
    "$os = Get-CimInstance Win32_OperatingSystem\n"
    "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average\n"
    "$summary = @{ tasks=(Get-Process).Count; cores=$cores; cpu_pct=[math]::Round([double]$cpu,1); "
    "mem_total_mb=[math]::Round($os.TotalVisibleMemorySize/1KB,0); mem_used_mb=[math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1KB,0); "
    "uptime_sec=[int]((Get-Date)-$os.LastBootUpTime).TotalSeconds }\n"
    "$ErrorActionPreference='Stop'; if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
    "Invoke-RmmCallback @{ action='report_processes'; processes=$procs; summary=$summary }\n"
    "Write-Output \"Reported $($procs.Count) processes.\"\n"
)

# macOS in plain shell: a stock Mac has no working python3.
_PROCS_MAC = r"""export LC_ALL=C
CORES=$(sysctl -n hw.ncpu)
OUT=$(ps -Aro pid=,user=,%cpu=,%mem=,rss=,comm= | awk '{ p=$1; u=$2; c=$3; m=$4; r=$5; $1=$2=$3=$4=$5=""; n=$0; sub(/^ +/,"",n); sub(/.*\//,"",n); gsub(/[\001-\037]/,"",n); gsub(/[\\"]/,"\\\\&",n)
  t++; s+=c; if (t<=50) printf "%s{\"pid\":%d,\"user\":\"%s\",\"cpu\":%.1f,\"mem_pct\":%.1f,\"mem_mb\":%.1f,\"name\":\"%s\"}", (t>1 ? "," : ""), p, u, c, m, r/1024, substr(n,1,80) } END { printf "\n%d %.1f", t, s }') || exit 1
TOTALS=${OUT##*$'\n'}
BOOT=$(sysctl -n kern.boottime | sed 's/.*sec = \([0-9][0-9]*\),.*/\1/')
MEM=$(( $(sysctl -n hw.memsize) / 1048576 ))
FREE=$(vm_stat | awk '/page size of/ { for (i=1;i<=NF;i++) if ($i=="of") pg=$(i+1) } /^Pages (free|inactive|speculative)/ { gsub(/\./,"",$NF); f+=$NF } END { printf "%d", f*pg/1048576 }')
CPU=$(awk -v s="${TOTALS#* }" -v c="$CORES" 'BEGIN { v=s/c; printf "%.1f", (v>100 ? 100 : v) }')
_lannoc_cb "{\"action\":\"report_processes\",\"processes\":[${OUT%$'\n'*}],\"summary\":{\"cores\":$CORES,\"tasks\":${TOTALS% *},\"cpu_pct\":$CPU,\"load\":[$(sysctl -n vm.loadavg | awk '{ print $2","$3","$4 }')],\"uptime_sec\":$(( $(date +%s) - BOOT )),\"mem_total_mb\":$MEM,\"mem_used_mb\":$(( MEM - FREE ))}}" && echo "Reported processes."
"""

# Linux: what `top` shows (load, uptime, tasks, CPU, memory) plus the busiest processes. Reports through the SDK
# helper, which finds the config of the Rust and Python agents.
_PROCS_LINUX = r"""_lannoc_procs() {
python3 - <<'PYPR'
import json, os, time
rows = []
summ = {"cores": os.cpu_count() or 1}

def proc_ticks():
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            raw = open("/proc/%s/stat" % d).read()
            name = raw[raw.index("(") + 1:raw.rindex(")")]
            f = raw[raw.rindex(")") + 2:].split()
            out[int(d)] = (name, int(f[11]) + int(f[12]), int(f[21]))
        except (OSError, ValueError, IndexError):
            pass
    return out

def cpu_line():
    return [int(x) for x in open("/proc/stat").readline().split()[1:]]

# Like top: CPU use over a short interval, not ps's lifetime average (busybox ps has no %cpu at all).
hz = os.sysconf("SC_CLK_TCK")
page_kb = os.sysconf("SC_PAGE_SIZE") // 1024
c0, p0, t0 = cpu_line(), proc_ticks(), time.time()
time.sleep(0.5)
c1, p1, dt = cpu_line(), proc_ticks(), max(0.05, time.time() - t0)
d = [y - x for x, y in zip(c0, c1)]
summ["cpu_pct"] = round(100.0 * (1 - (d[3] + (d[4] if len(d) > 4 else 0)) / max(1, sum(d))), 1)
mem_total_kb = 0
for l in open("/proc/meminfo"):
    if l.startswith("MemTotal:"):
        mem_total_kb = int(l.split()[1])
try:
    import pwd
except ImportError:
    pwd = None
users = {}
for pid, (name, ticks, _) in p1.items():
    prev = p0.get(pid)
    cpu = 100.0 * (ticks - prev[1]) / hz / dt if prev else 0.0
    rss_kb = 0
    uid = None
    try:
        for l in open("/proc/%d/status" % pid):
            if l.startswith("VmRSS:"):
                rss_kb = int(l.split()[1])
            elif l.startswith("Uid:"):
                uid = int(l.split()[1])
    except (OSError, ValueError):
        continue
    user = ""
    if uid is not None:
        if uid not in users:
            try:
                users[uid] = pwd.getpwuid(uid).pw_name if pwd else str(uid)
            except KeyError:
                users[uid] = str(uid)
        user = users[uid]
    rows.append({"pid": pid, "user": user[:32], "cpu": round(cpu, 1), "mem_mb": round(rss_kb / 1024.0, 1),
                 "mem_pct": round(100.0 * rss_kb / mem_total_kb, 1) if mem_total_kb else None, "name": name[:80]})
rows.sort(key=lambda r: (r["cpu"], r["mem_mb"]), reverse=True)
summ["tasks"] = len(rows)
try:
    summ["load"] = [round(x, 2) for x in os.getloadavg()]
except OSError:
    pass
try:
    summ["uptime_sec"] = int(float(open("/proc/uptime").read().split()[0]))
    mi = {}
    for l in open("/proc/meminfo"):
        p = l.split()
        if len(p) >= 2 and p[1].isdigit():
            mi[p[0].rstrip(":")] = int(p[1])
    avail = mi.get("MemAvailable", mi.get("MemFree", 0) + mi.get("Buffers", 0) + mi.get("Cached", 0))
    summ.update(mem_total_mb=mi.get("MemTotal", 0) // 1024, mem_used_mb=(mi.get("MemTotal", 0) - avail) // 1024,
                swap_total_mb=mi.get("SwapTotal", 0) // 1024, swap_used_mb=(mi.get("SwapTotal", 0) - mi.get("SwapFree", 0)) // 1024)
except Exception:
    pass
print(json.dumps({"action": "report_processes", "processes": rows[:50], "summary": summ}))
PYPR
}
P=$(_lannoc_procs) || exit 1
_lannoc_cb "$P" && echo "Reported processes."
"""


def collect_agent_processes(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
    script = {"windows": _PROCS_PS, "macos": _PROCS_MAC}.get(kind, _PROCS_LINUX)
    return dispatch_signed_command(data_dir, agent_id, script, shell="powershell" if kind == "windows" else "bash",
                                   script_name="Refresh Process List", timeout_sec=45, actor=actor, background=True)


def run_agent_service_or_kill(
    data_dir: Path,
    agent_id: str,
    action: str,
    target: str,
    actor: str = "admin",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    tgt = str(target or "").strip()
    if act in ("start", "stop", "restart"):
        import lannoc_rmm_services as _svc
        return _svc.queue_service_operation(data_dir, agent_id, act, service_name=tgt, actor=actor)
    if act != "kill_pid":
        return {"ok": False, "error": f"Unsupported action '{act}'"}
    if not (tgt.isascii() and tgt.isdigit()) or int(tgt) <= 1:
        return {"ok": False, "error_key": "v90ErrPid", "error": "This is not a process that can be ended."}
    with _STATE_LOCK:
        ag = _load_state(data_dir).get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        win = os_kind(ag.get("os")) == "windows"
    scr = f"Stop-Process -Id {int(tgt)} -Force -ErrorAction Stop; Write-Output 'Ended PID {int(tgt)}'" if win else f"kill -9 {int(tgt)} && echo 'Ended PID {int(tgt)}'"
    return dispatch_signed_command(data_dir, agent_id, scr, shell="powershell" if win else "bash", script_name=f"[TaskMgr] {act} {int(tgt)}",
                                   timeout_sec=45, actor=actor, inject_sdk=False)


_SW_UID_RE = re.compile(r"^(reg64|reg32|regu|dpkg|rpm|apk|pacman|flatpak|snap|brew|cask|app):[^\x00-\x1f]{1,300}$")
_SW_SOURCES = {"registry", "registry_user", "dpkg", "rpm", "apk", "pacman", "flatpak", "snap", "brew", "cask", "app"}
_SW_MAX = 1500


def _clean_software_list(raw: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in raw[:_SW_MAX]:
        if not isinstance(s, dict) or not s.get("name"):
            continue
        uid = str(s.get("uid") or "")[:320]
        src = str(s.get("source") or "")
        out.append({
            "name": str(s.get("name") or "")[:160],
            "version": str(s.get("version") or "")[:64],
            "publisher": str(s.get("publisher") or "")[:100],
            "installed": str(s.get("installed") or "")[:32],
            "source": src if src in _SW_SOURCES else "",
            "uid": uid if _SW_UID_RE.match(uid) else "",
            # The LAN NOC agent itself has its own uninstall (Agent Settings); removing it here would cut the endpoint off.
            "uninstallable": bool(s.get("uninstallable", True)) and bool(_SW_UID_RE.match(uid))
            and not re.search(r"(?i):LANNOCAgent$|lannoc-rmm-agent|lannoc-agent", uid) and not str(s.get("name") or "").startswith(("LAN NOC RMM Agent", "Z9 Control Center RMM Agent")),
        })
    return out


_WIN_INVENTORY_PS = r"""$sw = New-Object System.Collections.ArrayList
foreach ($r in @(@('64','HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall'), @('32','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'))) {
  Get-ChildItem -LiteralPath $r[1] -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    # Same list as Settings > Apps: no hidden system components and no updates of other products.
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry'; uid=('reg' + $r[0] + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
# Phase 23.7: Also scan loaded per-user hives (HKU\*\Software\...\Uninstall) for VS Code User, Discord, Teams, Spotify, etc.
Get-ChildItem -LiteralPath 'Registry::HKEY_USERS' -EA SilentlyContinue | Where-Object { $_.PSChildName -match '^S-1-5-21-' -and $_.PSChildName -notlike '*_Classes' } | ForEach-Object {
  $sid = $_.PSChildName
  $uPath = "Registry::HKEY_USERS\$sid\Software\Microsoft\Windows\CurrentVersion\Uninstall"
  Get-ChildItem -LiteralPath $uPath -EA SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty -LiteralPath $_.PSPath -EA SilentlyContinue
    if (-not $p.DisplayName -or $p.SystemComponent -eq 1 -or $p.ParentKeyName -or $p.ReleaseType) { return }
    [void]$sw.Add(@{ name=[string]$p.DisplayName; version=[string]$p.DisplayVersion; publisher=[string]$p.Publisher; installed=[string]$p.InstallDate; source='registry_user'; uid=('regu:' + $sid + ':' + $_.PSChildName); uninstallable=[bool]($p.UninstallString -or $p.QuietUninstallString) })
  }
}
$sw = @($sw | Sort-Object { $_.name } | Select-Object -First 1500)
$enc = @{ status='unknown'; method='BitLocker'; recovery_key='' }
try {
  $bl = Get-BitLockerVolume -MountPoint 'C:' -EA Stop
  $enc.status = [string]$bl.ProtectionStatus
  $kp = $bl.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1
  if ($kp) { $enc.recovery_key = [string]$kp.RecoveryPassword }
} catch {}
$disks = @()
try {
  Get-PhysicalDisk -EA Stop | ForEach-Object {
    $rc = $null
    try { $rc = $_ | Get-StorageReliabilityCounter -EA SilentlyContinue } catch {}
    $wear = if ($rc -and $null -ne $rc.Wear) { [int]$rc.Wear } else { $null }
    $temp = if ($rc -and $null -ne $rc.Temperature -and [int]$rc.Temperature -gt 0) { [int]$rc.Temperature } else { $null }
    $poh = if ($rc -and $null -ne $rc.PowerOnHours) { [int]$rc.PowerOnHours } else { $null }
    $rErr = if ($rc -and $null -ne $rc.ReadErrorsTotal) { [int]$rc.ReadErrorsTotal } else { $null }
    $wErr = if ($rc -and $null -ne $rc.WriteErrorsTotal) { [int]$rc.WriteErrorsTotal } else { $null }
    $szGb = if ($_.Size) { [math]::Round([double]$_.Size / 1GB, 1) } else { $null }
    $disks += @{
      model=[string]$_.FriendlyName; serial=([string]$_.SerialNumber).Trim();
      health=[string]$_.HealthStatus; media=[string]$_.MediaType; bus=[string]$_.BusType;
      size_gb=$szGb; wear_pct=$wear; temp_c=$temp; power_on_hours=$poh;
      read_errors=$rErr; write_errors=$wErr
    }
  }
} catch {}
$batPct = $null; $batH = ''
try { $b = Get-CimInstance Win32_Battery -EA Stop | Select-Object -First 1; if ($b) { $batPct = [int]$b.EstimatedChargeRemaining; $batH = [string]$b.Status } } catch {}
$osb = ''
try {
  $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -EA Stop
  $cap = (Get-CimInstance Win32_OperatingSystem -EA SilentlyContinue).Caption
  if (-not $cap) { $cap = [string]$cv.ProductName }
  $osb = ('{0} {1} (build {2}.{3})' -f $cap, [string]$cv.DisplayVersion, [string]$cv.CurrentBuild, [string]$cv.UBR) -replace '\s+', ' '
} catch {}
$adm = $null
try {
  $gn = (New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544').Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
  $adm = @(([ADSI]"WinNT://$env:COMPUTERNAME/$gn,group").psbase.Invoke('Members') | ForEach-Object {
    $w = @(([string]([ADSI]$_).Path -replace '^WinNT://', '') -split '/')
    if ($w.Count -lt 2 -or $w[-2] -eq $env:COMPUTERNAME) { $w[-1] } else { $w[-2] + '\' + $w[-1] }
  } | Sort-Object -Unique)
} catch {}
Invoke-RmmCallback @{ action='report_inventory'; software=$sw; local_admins=$adm; encryption=$enc; os_build=$osb; hardware_health=@{ disks=$disks; battery_pct=$batPct; battery_health=$batH } }
Write-Output "Collected $($sw.Count) apps, encryption=$($enc.status), disks=$($disks.Count)."
"""

# Linux: the packages someone installed (apt-mark showmanual / apk world), not every library dependency.
_LINUX_INVENTORY_SH = r"""python3 - <<'PYINV' | _lannoc_cb -
import glob, json, os, shutil, subprocess, sys
def run(cmd):
    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
    except Exception: return ""
sw = []
if shutil.which("dpkg-query"):
    manual = set(run(["apt-mark", "showmanual"]).split()) if shutil.which("apt-mark") else set()
    for ln in run(["dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Abbrev}\t${Maintainer}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 3 or not p[2].startswith("ii") or (manual and p[0] not in manual): continue
        sw.append({"name": p[0], "version": p[1], "publisher": (p[3] if len(p) > 3 else "").split("<")[0].strip(), "source": "dpkg", "uid": "dpkg:" + p[0]})
elif shutil.which("rpm"):
    user = set(run(["dnf", "repoquery", "--userinstalled", "--qf", "%{name}"]).split()) if shutil.which("dnf") else set()
    for ln in run(["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\t%{VENDOR}\t%{INSTALLTIME:date}\n"]).splitlines():
        p = ln.split("\t")
        if len(p) < 2 or (user and p[0] not in user) or p[0].startswith("gpg-pubkey"): continue
        sw.append({"name": p[0], "version": p[1], "publisher": p[2] if len(p) > 2 and p[2] != "(none)" else "", "installed": p[3] if len(p) > 3 else "", "source": "rpm", "uid": "rpm:" + p[0]})
elif shutil.which("apk"):
    world = set(open("/etc/apk/world").read().split()) if os.path.exists("/etc/apk/world") else set()
    for ln in run(["apk", "info", "-v"]).splitlines():
        m = ln.rsplit("-", 2)
        if len(m) == 3 and (not world or m[0] in world):
            sw.append({"name": m[0], "version": m[1] + "-" + m[2], "source": "apk", "uid": "apk:" + m[0]})
elif shutil.which("pacman"):
    for ln in run(["pacman", "-Qe"]).splitlines():
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "pacman", "uid": "pacman:" + p[0]})
if shutil.which("flatpak"):
    for ln in run(["flatpak", "list", "--app", "--columns=application,version"]).splitlines():
        p = ln.split("\t")
        if p and p[0].strip():
            app = p[0].strip()
            sw.append({"name": app, "version": p[1].strip() if len(p) > 1 else "", "source": "flatpak", "uid": "flatpak:" + app})
if shutil.which("snap"):
    for ln in run(["snap", "list"]).splitlines()[1:]:
        p = ln.split()
        if len(p) >= 2:
            sw.append({"name": p[0], "version": p[1], "source": "snap", "uid": "snap:" + p[0]})
sw.sort(key=lambda x: x["name"].lower())
enc = {"status": "unencrypted", "method": "LUKS"}
if "crypto_LUKS" in run(["lsblk", "-o", "FSTYPE"]): enc["status"] = "encrypted"
bat_pct = None
for cap in glob.glob("/sys/class/power_supply/BAT*/capacity"):
    try: bat_pct = int(open(cap).read().strip()); break
    except Exception: pass
osb = ""
try:
    for ln in open("/etc/os-release"):
        if ln.startswith("PRETTY_NAME="): osb = ln.split("=", 1)[1].strip().strip(chr(34))
except Exception: pass
osb = (osb + " · kernel " + os.uname().release).strip(" ·")
disks = []
if shutil.which("smartctl"):
    try:
        sc = json.loads(run(["smartctl", "--scan-open", "-j"]) or "{}")
        for dev in (sc.get("devices") or [])[:12]:
            dname = dev.get("name") or ""
            if not dname: continue
            raw = run(["smartctl", "-j", "-H", "-A", "-i", dname])
            if not raw: continue
            info = json.loads(raw)
            passed = (info.get("smart_status") or {}).get("passed")
            health = "Healthy" if passed is True else ("Failed" if passed is False else "Unknown")
            nvme = info.get("nvme_smart_health_information_log") or {}
            wear = nvme.get("percentage_used")
            temp = (info.get("temperature") or {}).get("current") or nvme.get("temperature")
            poh = (info.get("power_on_time") or {}).get("hours") or nvme.get("power_on_hours")
            errs = nvme.get("media_errors")
            if wear is None:
                for a in ((info.get("ata_smart_attributes") or {}).get("table") or []):
                    aid = a.get("id")
                    if aid in (177, 231, 233) and isinstance(a.get("value"), int):
                        wear = max(0, min(100, 100 - int(a["value"])))
                    elif aid == 5 and isinstance((a.get("raw") or {}).get("value"), int):
                        errs = int(a["raw"]["value"])
            sz = (info.get("user_capacity") or {}).get("bytes")
            rot = info.get("rotation_rate")
            media = "HDD" if (isinstance(rot, int) and rot > 0) else ("SSD" if (rot == 0 or "nvme" in dname) else "")
            disks.append({
                "model": str(info.get("model_name") or dname)[:80],
                "serial": str(info.get("serial_number") or "")[:48],
                "health": health, "media": media,
                "bus": "NVMe" if "nvme" in dname else str((info.get("device") or {}).get("protocol") or "")[:16],
                "size_gb": round(float(sz) / (1024**3), 1) if sz else None,
                "wear_pct": wear, "temp_c": temp, "power_on_hours": poh, "read_errors": errs,
            })
    except Exception: pass
def admins():
    # root, and everyone a sudo rule names, with the members of the groups in those rules.
    import grp, pwd, re
    users = pwd.getpwall()
    found, groups, alias, text = set(u.pw_name for u in users if u.pw_uid == 0), set(), {}, ""
    for f in ["/etc/sudoers"] + sorted(x for x in glob.glob("/etc/sudoers.d/*") if "." not in os.path.basename(x) and not x.endswith("~")):
        try: text += open(f, errors="replace").read() + "\n"
        except OSError: pass
    if not text: groups = {"sudo", "wheel", "admin"}
    for ln in text.replace("\\\n", " ").splitlines():
        ln = re.sub(r"(^|\s)#(?!\d).*", "", ln).strip()
        m = re.match(r"User_Alias\s+(.*)", ln)
        if m:
            for part in m.group(1).split(":"):
                k, _, v = part.partition("=")
                alias[k.strip()] = [x.strip() for x in v.split(",")]
        elif "=" in ln and not re.match(r"(Defaults|\w+_Alias)\b", ln):
            who = re.match(r"((?:\\.|[^\s,\\])+(?:\s*,\s*(?:\\.|[^\s,\\])+)*)\s", ln)
            for w in (re.split(r"\s*,\s*", who.group(1)) if who else []):
                for x in alias.get(w, [w]):
                    x = re.sub(r"\\(.)", r"\1", x)
                    if x.startswith("%"): groups.add(x[1:])
                    elif x and not x.startswith("!"): found.add(x)
    for g in groups:
        try: e = grp.getgrnam(g)
        except KeyError:
            if text: found.add("%" + g)
            continue
        found.update(e.gr_mem)
        found.update(u.pw_name for u in users if u.pw_gid == e.gr_gid)
    return sorted(found)
try: adm = admins()
except Exception: adm = None
print(json.dumps({"action": "report_inventory", "local_admins": adm, "software": sw[:1500], "encryption": enc, "os_build": osb, "hardware_health": {"disks": disks, "battery_pct": bat_pct, "battery_health": "ok" if bat_pct is not None else ""}}))
sys.stderr.write("Collected %d packages, encryption=%s.\n" % (len(sw), enc["status"]))
PYINV
"""

# macOS without python: apps in /Applications (+ subfolders), Homebrew formulae and casks, FileVault, battery.
_MACOS_INVENTORY_SH = _MAC_CFG_SH + r"""jesc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\000-\037'; }
ITEMS=""; N=0
add() { [ -n "$ITEMS" ] && ITEMS="$ITEMS,"; ITEMS="$ITEMS{\"name\":\"$(jesc "$1")\",\"version\":\"$(jesc "$2")\",\"publisher\":\"$(jesc "$3")\",\"source\":\"$4\",\"uid\":\"$(jesc "$5")\"}"; N=$((N+1)); }
for app in /Applications/*.app /Applications/*/*.app; do
  [ -d "$app" ] || continue
  case "$app" in */Contents/*) continue ;; esac
  PL="$app/Contents/Info.plist"
  NAME="$(plutil -extract CFBundleName raw -o - "$PL" 2>/dev/null)"; [ -n "$NAME" ] || NAME="$(basename "$app" .app)"
  VER="$(plutil -extract CFBundleShortVersionString raw -o - "$PL" 2>/dev/null)"
  BID="$(plutil -extract CFBundleIdentifier raw -o - "$PL" 2>/dev/null)"
  PUB=""; case "$BID" in com.apple.*) PUB="Apple" ;; esac
  add "$NAME" "$VER" "$PUB" app "app:$app"
done
BREW=""; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
if [ -n "$BREW" ]; then
  OWNER="$(stat -f %Su "$(dirname "$BREW")" 2>/dev/null)"
  if [ "$(id -u)" = 0 ] && [ -n "$OWNER" ] && [ "$OWNER" != root ]; then RUN="sudo -u $OWNER -H"; else RUN=""; fi
  L="$($RUN "$BREW" list --formula --installed-on-request --versions 2>/dev/null)" || L="$($RUN "$BREW" list --formula --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew" brew "brew:$P"; done <<EOF_F
$L
EOF_F
  L="$($RUN "$BREW" list --cask --versions 2>/dev/null)"
  while read -r P V _; do [ -n "$P" ] && add "$P" "$V" "Homebrew cask" cask "cask:$P"; done <<EOF_C
$L
EOF_C
fi
FV="$(fdesetup status 2>/dev/null | head -n 1)"
case "$FV" in *"is On"*) ENC=encrypted ;; *"is Off"*) ENC=unencrypted ;; *) ENC=unknown ;; esac
BAT="$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | head -n 1 | tr -d '%')"
[ -n "$BAT" ] || BAT=null
OSB="$(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null))"
OSB="$(printf '%s' "$OSB" | tr -cd 'A-Za-z0-9 .()_-')"
ADM=""; for u in $(dscl . -read /Groups/admin GroupMembership 2>/dev/null | sed 's/^GroupMembership://'); do ADM="${ADM:+$ADM,}\"$(jesc "$u")\""; done
if [ -n "$ADM" ]; then ADM="[$ADM]"; else ADM=null; fi
if [ -n "$SERVER" ] && [ -n "$TOKEN" ]; then
  printf '{"action":"report_inventory","local_admins":%s,"software":[%s],"encryption":{"status":"%s","method":"FileVault"},"os_build":"%s","hardware_health":{"disks":[],"battery_pct":%s,"battery_health":""}}' "$ADM" "$ITEMS" "$ENC" "$OSB" "$BAT" \
    | curl -fsS -m 30 $CURLPIN -X POST -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" --data-binary @- "$SERVER/api/v56/rmm-agent/script-callback" >/dev/null || { echo "Could not report the inventory to LAN NOC" >&2; exit 1; }
fi
echo "Collected $N apps, FileVault=$ENC."
"""


# The lines of _WIN_INVENTORY_PS that read the BitLocker recovery key.
_WIN_RECOVERY_KEY_PS = r"""  $kp = $bl.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1
  if ($kp) { $enc.recovery_key = [string]$kp.RecoveryPassword }
"""


def _inventory_command(kind: str, escrow_recovery_key: bool = True) -> tuple[str, str, str, bool]:
    """(shell, script, name, inject_sdk) of the software / disk health / encryption inventory for this OS."""
    if kind == "windows":
        scr = _WIN_INVENTORY_PS
        if not escrow_recovery_key:
            scr = scr.replace(_WIN_RECOVERY_KEY_PS, "")
            if "RecoveryPassword" in scr:
                raise RuntimeError("_WIN_RECOVERY_KEY_PS no longer matches _WIN_INVENTORY_PS: the scan would collect the recovery key")
        return "powershell", scr, "Collect Software, S.M.A.R.T. & BitLocker", True
    if kind == "macos":
        return "bash", _MACOS_INVENTORY_SH, "Collect Apps & FileVault", False
    return "bash", _LINUX_INVENTORY_SH, "Collect Software, S.M.A.R.T. & LUKS", True


def _update_scan_command(kind: str) -> tuple[str, str, int, bool]:
    """(shell, script, timeout_sec, inject_sdk) of the available-updates scan for this OS."""
    if kind == "macos":
        return "bash", _MACOS_SCAN_UPDATES_SCRIPT, 300, False
    if kind == "windows":
        return "powershell", _WINDOWS_SCAN_UPDATES_SCRIPT, 240, True
    return "bash", _LINUX_SCAN_UPDATES_SCRIPT, 180, True


REPORT_KINDS = ("inventory", "updates")


def builtin_report_script(kind: str, what: str, escrow_recovery_key: bool = False) -> tuple[str, str, int, str]:
    """(shell, full script, timeout_sec, name) of a scan, SDK preamble included, ready to run as is.

    The agents ship these exact texts (agent-rust/scripts/, the Python agent's _BUILTIN_SCRIPTS) and run
    them when the server asks for a report, also in read-only mode: the server only names the scan, it
    never sends the code. Without remote exec the BitLocker recovery key is not collected."""
    if what == "inventory":
        sh, scr, name, inject = _inventory_command(kind, escrow_recovery_key)
        to = 180
    elif what == "updates":
        sh, scr, to, inject = _update_scan_command(kind)
        name = "Scan Available Updates"
    else:
        raise ValueError(what)
    return sh, (build_script_preamble(sh) + scr) if inject else scr, to, name


def builtin_script_files() -> dict[str, str]:
    """Agent-side copies of the built-in scans: file name -> content (see packaging/gen_agent_scripts.py)."""
    out = {}
    for kind, ext in (("windows", "ps1"), ("linux", "sh"), ("macos", "sh")):
        for what in REPORT_KINDS:
            out[f"{kind}-{what}.{ext}"] = builtin_report_script(kind, what)[1]
    return out


def request_agent_report(data_dir: Path, agent_id: str, what: list[str] | None = None, actor: str = "admin") -> dict[str, Any]:
    """Ask an agent to run its built-in inventory / update scans now (works in read-only mode)."""
    kinds = [w for w in (what or list(REPORT_KINDS)) if w in REPORT_KINDS]
    if not kinds:
        return {"ok": False, "error": "Nothing to report"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if "report-now" not in (ag.get("features") or []):
            return {"ok": False, "error_key": "v90ErrAgentOld", "error": "This agent is too old to report on request. Update the agent first."}
        ag["report_now"] = sorted(set(ag.get("report_now") or []) | set(kinds))
        ag["warranty_auto_checked"] = ""
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "report_requested", "agent_id": agent_id, "hostname": ag.get("hostname", ""), "what": kinds, "actor": actor})
    wake_agent(agent_id)
    return {"ok": True, "requested": kinds}


def collect_agent_inventory_and_health(data_dir: Path, agent_id: str, actor: str = "admin", escrow_recovery_key: bool = True, script_name: str = "") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
    sh, scr, name, inject = _inventory_command(kind, escrow_recovery_key)
    return dispatch_signed_command(data_dir, agent_id, scr, shell=sh, script_name=script_name or name, timeout_sec=180, actor=actor, inject_sdk=inject)


def _ps_quote(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def _sh_quote(v: str) -> str:
    return "'" + str(v).replace("'", "'\"'\"'") + "'"


def build_app_uninstall_script(kind: str, uid: str, name: str) -> tuple[str, str] | None:
    """(shell, script) that removes one installed app, built only from the uid the endpoint itself reported."""
    if not _SW_UID_RE.match(uid or ""):
        return None
    src, _, ref = uid.partition(":")
    if kind == "windows" and src in ("reg64", "reg32"):
        base = "HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" if src == "reg64" else "HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
        if "\\" in ref:
            return None
        scr = (
            f"$k = {_ps_quote(base + ref)}\n"
            "$p = Get-ItemProperty -LiteralPath $k -EA SilentlyContinue\n"
            "if (-not $p) { Write-Output 'Already removed.'; exit 0 }\n"
            "$u = [string]$p.UninstallString; $q = [string]$p.QuietUninstallString\n"
            "function Done([int]$c) { if ($c -eq 3010 -or $c -eq 1641) { Write-Output 'Removed; a restart finishes it.'; exit 0 }; if ($c -eq 0) { Write-Output 'Removed.' }; exit $c }\n"
            # Windows Installer: msiexec /x {product code}, silent.
            "if ($u -match '(?i)msiexec' -and $u -match '(\\{[0-9A-Fa-f-]{36}\\})') { $pr = Start-Process msiexec.exe -ArgumentList ('/x ' + $Matches[1] + ' /qn /norestart') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            "if ($q) { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $q + '\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            # Inno Setup (unins000.exe) and NSIS (/S) uninstallers have well-known silent switches.
            "if ($u -match '(?i)unins\\d{3}\\.exe') { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $u + ' /VERYSILENT /SUPPRESSMSGBOXES /NORESTART\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            "if ($p.NSIS -or $u -match '(?i)uninst(all)?\\.exe\"?$') { $pr = Start-Process cmd.exe -ArgumentList ('/c \"' + $u + ' /S\"') -Wait -PassThru -WindowStyle Hidden; Done $pr.ExitCode }\n"
            + WINGET_RESOLVE_PS + "\n"
            f"if ($wg) {{ & $wg uninstall --name {_ps_quote(name)} --exact --silent --accept-source-agreements --disable-interactivity; if ($LASTEXITCODE -eq 0) {{ Write-Output 'Removed with winget.'; exit 0 }} }}\n"
            "[Console]::Error.WriteLine('NO_SILENT_UNINSTALL: this app has no silent uninstaller. Remove it over Remote Desktop.')\n"
            "exit 1\n"
        )
        return "powershell", scr
    if kind == "linux" and src in ("dpkg", "rpm", "apk", "pacman", "flatpak", "snap"):
        if not _SAFE_INSTALL_PKG_RE.match(ref):
            return None
        q = _sh_quote(ref)
        cmd = {
            "dpkg": f"DEBIAN_FRONTEND=noninteractive apt-get remove -y {q}",
            "rpm": f"if command -v dnf >/dev/null 2>&1; then dnf remove -y {q}; elif command -v zypper >/dev/null 2>&1; then zypper --non-interactive rm {q}; else yum remove -y {q}; fi",
            "apk": f"apk del {q}",
            "pacman": f"pacman -Rns --noconfirm {q}",
            "flatpak": f"flatpak uninstall -y {q}",
            "snap": f"snap remove {q}",
        }[src]
        return "bash", f"set -e\n{cmd}\necho Removed."
    if kind == "macos":
        if src in ("brew", "cask"):
            if not _SAFE_INSTALL_PKG_RE.match(ref):
                return None
            return "bash", brew_as_owner_sh(("uninstall --cask " if src == "cask" else "uninstall ") + _sh_quote(ref)) + "\necho Removed."
        if src == "app":
            # Only an app bundle directly in /Applications or one folder below it.
            if not re.fullmatch(r"/Applications/(?:[^/\x00-\x1f]+/)?[^/\x00-\x1f]+\.app", ref) or "/.." in ref:
                return None
            q = _sh_quote(ref)
            return "bash", (
                f"APP={q}\n"
                "[ -d \"$APP\" ] || { echo 'Already removed.'; exit 0; }\n"
                "BID=\"$(plutil -extract CFBundleIdentifier raw -o - \"$APP/Contents/Info.plist\" 2>/dev/null)\"\n"
                "case \"$BID\" in com.apple.*) echo 'NO_SILENT_UNINSTALL: apps that come with macOS cannot be removed.' >&2; exit 1 ;; esac\n"
                "osascript -e \"tell application id \\\"$BID\\\" to quit\" >/dev/null 2>&1 || true\n"
                "rm -rf \"$APP\" && echo Removed."
            )
    return None


def uninstall_agent_app(data_dir: Path, agent_id: str, uid: str, actor: str = "admin", group_id: str = "ugrp_admins") -> dict[str, Any]:
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
        inv = ag.get("inventory") or {}
        app = next((x for x in (inv.get("software") or []) if x.get("uid") == uid), None)
        if not app:
            return {"ok": False, "error": "This app is not in the endpoint's last inventory scan. Scan again first."}
        if not app.get("uninstallable") or not _clean_software_list([app])[0]["uninstallable"]:  # re-check: older scans predate newer rules
            return {"ok": False, "error": "This app has no uninstaller."}
        kind = os_kind(ag.get("os"))
        name = str(app.get("name") or uid)
    built = build_app_uninstall_script(kind, uid, name)
    if not built:
        return {"ok": False, "error_key": "rmmErrAppNotRemovable", "error": "This app cannot be removed from Z9 Control Center."}
    shell, script = built
    res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name=f"[Apps] Uninstall {name}"[:100],
                                  timeout_sec=900, actor=actor, inject_sdk=False)
    if not res.get("ok"):
        return res
    cmd_id = str(res.get("cmd_id") or (res.get("command") or {}).get("cmd_id") or "")
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if ag is not None:
            inv = ag.setdefault("inventory", {})
            pend = inv.setdefault("uninstalling", {})
            pend[cmd_id] = {"uid": uid, "name": name, "at": _now_iso()}
            inv.setdefault("uninstall_errors", {}).pop(uid, None)
            _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "app_uninstall_queued", "agent_id": agent_id, "app": name, "uid": uid, "actor": actor, "cmd_id": cmd_id})
    return {"ok": True, "cmd_id": cmd_id}


def _app_uninstall_finished(data_dir: Path, agent_id: str, cmd_id: str, exit_code: int, output: str) -> None:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        inv = (ag or {}).get("inventory") or {}
        pend = inv.get("uninstalling") or {}
        job = pend.pop(cmd_id, None)
        if not job:
            return
        if exit_code == 0:
            inv["software"] = [x for x in (inv.get("software") or []) if x.get("uid") != job.get("uid")]
        else:
            msg = str(output or "").strip().splitlines()
            inv.setdefault("uninstall_errors", {})[job.get("uid")] = (msg[-1] if msg else f"exit code {exit_code}")[:300]
        _save_state(data_dir, st)


def reveal_escrow_recovery_key(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Agent not found"}
        key = str(ag.get("escrow_recovery_key") or "")
        if not key:
            return {"ok": False, "error_key": "v90ErrNoEscrow", "error": "No recovery key escrowed for this endpoint."}
    _append_audit(data_dir, {"action": "escrow_recovery_key_revealed", "agent_id": agent_id, "hostname": ag.get("hostname", ""), "actor": actor})
    return {"ok": True, "recovery_key": key}


def relay_wol_via_agent(data_dir: Path, relay_agent_id: str, target_mac: str, actor: str = "admin") -> dict[str, Any]:
    mac = str(target_mac or "").strip()
    if not _MAC_RE.fullmatch(mac):
        return {"ok": False, "error_key": "v90ErrMac", "error": "Invalid MAC address (expected AA:BB:CC:DD:EE:FF)"}
    mac_hex = re.sub(r"[:-]", "", mac).upper()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(relay_agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked relay agent"}
        kind = os_kind(ag.get("os"))
    if kind == "windows":
        scr = (
            f"$mac = [byte[]]@(0..5 | ForEach-Object {{ [Convert]::ToByte('{mac_hex}'.Substring($_*2,2),16) }})\n"
            "$pkt = ([byte[]](,0xFF * 6)) + ($mac * 16)\n"
            "$u = New-Object System.Net.Sockets.UdpClient; $u.EnableBroadcast = $true; $u.Send($pkt, $pkt.Length, '255.255.255.255', 9) | Out-Null; $u.Close()\n"
            f"Write-Output 'Sent WoL Magic Packet to {mac}'\n"
        )
        return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="powershell", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)
    if kind == "macos":  # a stock Mac has perl, but no working python3
        scr = (f"perl -MSocket -e 'socket(S,PF_INET,SOCK_DGRAM,17) or die $!; setsockopt(S,SOL_SOCKET,SO_BROADCAST,1) or die $!; "
               f"send(S,(\"\\xff\" x 6).(pack(\"H12\",\"{mac_hex}\") x 16),0,sockaddr_in(9,INADDR_BROADCAST)) or die $!; print \"Sent WoL Magic Packet to {mac}\\n\"'")
        return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="bash", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)
    scr = f"python3 -c \"import socket; m=bytes.fromhex('{mac_hex}'); s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1); s.sendto(b'\\xff'*6+m*16,('255.255.255.255',9)); print('Sent WoL Magic Packet to {mac}')\""
    return dispatch_signed_command(data_dir, relay_agent_id, scr, shell="bash", script_name=f"[WoL Relay] {mac}", timeout_sec=30, actor=actor, inject_sdk=False)


# Weekly agent maintenance windows live in the one store (modules/rmm/lannoc_maintenance.py); this API keeps
# its old shape (days / start_hour / end_hour / customer_id). No screen calls it.

def list_maintenance_windows(data_dir: Path) -> dict[str, Any]:
    import lannoc_maintenance as _mw
    return {"ok": True, "windows": _mw.agent_view(data_dir)}


def save_maintenance_window(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    res = _mw.save_agent_window(data_dir, body)
    if res.get("ok"):
        _append_audit(data_dir, {"action": "maintenance_window_saved", "window_id": (res.get("window") or {}).get("id"), "actor": actor})
    return res


def delete_maintenance_window(data_dir: Path, win_id: str, actor: str = "admin") -> dict[str, Any]:
    import lannoc_maintenance as _mw
    gone = bool(_mw.delete_window(data_dir, str(win_id or "")).get("ok"))
    if gone:
        _append_audit(data_dir, {"action": "maintenance_window_deleted", "window_id": str(win_id), "actor": actor})
    return {"ok": True, "deleted": gone}


def migrate_agent_maintenance_windows(data_dir: Path) -> int | None:
    """Move RMM state "maintenance_windows" into the one store once. None when there is nothing to move."""
    import lannoc_maintenance as _mw
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if "maintenance_windows" not in st:
            return None
        rows = st.pop("maintenance_windows")
        n = _mw.migrate_agent_windows(data_dir, rows if isinstance(rows, list) else [])
        _save_state(data_dir, st)
        return n


def export_fleet_compliance_csv(data_dir: Path, only_agents: set[str] | None = None) -> str:
    """only_agents: the endpoints the caller's role may see, None for all."""
    import csv, io
    from lannoc_common import csv_cell
    res = list_rmm_agents(data_dir)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "Hostname", "Customer", "Site", "Role", "Manufacturer", "Model", "Device Type",
        "Serial", "OS", "Online", "Package Managers", "Pending Updates", "Security Updates",
        "Encryption", "Warranty End", "Warranty Status", "Software Count", "Last Seen",
    ])
    for a in res.get("agents") or []:
        if only_agents is not None and str(a.get("agent_id") or "") not in only_agents:
            continue
        tel = a.get("telemetry") or {}
        inv = a.get("inventory") or {}
        war = a.get("warranty") if isinstance(a.get("warranty"), dict) else {}
        pms = ", ".join(a.get("package_managers") or []) if isinstance(a.get("package_managers"), list) else ""
        w.writerow(csv_cell(v) for v in [
            a.get("hostname", ""),
            a.get("customer_name", ""),
            a.get("site", ""),
            a.get("device_role", "workstation"),
            a.get("manufacturer", ""),
            a.get("model", ""),
            a.get("form_factor", ""),
            a.get("serial_number") or a.get("serial") or "",
            a.get("os", ""),
            "Online" if a.get("online") else "Offline",
            pms,
            int(tel.get("pending_updates") or 0),
            int(tel.get("security_updates") or 0),
            (inv.get("encryption") or {}).get("status", "unknown"),
            war.get("warranty_end", ""),
            war.get("status", ""),
            len(inv.get("software") or []),
            a.get("last_seen", ""),
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Phase 22.2 & 22.3: Bulk RMM Actions & Rolling Cluster Execution
# ---------------------------------------------------------------------------

def _dispatch_rolling_step(data_dir: Path, run: dict[str, Any], aid: str) -> dict[str, Any]:
    """Dispatch the single current node of a rolling run."""
    action = str(run.get("action") or "updates")
    actor = str(run.get("actor") or "admin")
    if action == "reboot":
        return queue_agent_reboot(data_dir, aid, actor=actor)
    if action == "updates":
        return install_agent_updates(data_dir, aid, install_all_unblocked=True, actor=actor)
    if action == "patch":
        with _STATE_LOCK:
            st = _load_state(data_dir)
            ag = (st.get("agents") or {}).get(aid) or {}
            os_v = str(ag.get("os") or "linux")
            blk = list(ag.get("blocked_updates") or [])
        pol = _normalize_patch_policy(run.get("patch_policy") or {})
        sh, scr = _build_scheduled_patch_script(os_v, pol, blk)
        return dispatch_signed_command(
            data_dir, aid, scr, shell=sh,
            script_name=str(run.get("script_name") or "[Rolling Patch]"),
            timeout_sec=600, actor=actor, inject_sdk=True,
        )
    if action == "script":
        return dispatch_signed_command(
            data_dir, aid, str(run.get("script") or ""),
            shell=str(run.get("shell") or "bash"),
            script_name=str(run.get("script_name") or "[Rolling Script]"),
            timeout_sec=300, actor=actor, inject_sdk=True,
        )
    return {"ok": False, "error": f"Unknown rolling action: {action}"}


_REBOOT_WAIT_SEC = 900  # a restart starts a minute after the command, and a server can take many minutes


def _roll_stop(st: dict[str, Any], run: dict[str, Any], step: dict[str, Any] | None, key: str, text: str, actor: str = "rolling run", **params: Any) -> None:
    """Ends a run: the step gets the reason, what the endpoint has not fetched yet is cancelled, the rest is not run."""
    if step:
        _take_back(st, (st.get("commands") or {}).get(step.get("command_id") or ""), actor)
        step.update(status="failed", note=text[:200], note_key=key, note_params=params)
    for s in run.get("steps") or []:
        if s.get("status") == "pending":
            s["status"] = "aborted"
    run.update(state="aborted", abort_reason=(f"{step.get('hostname') or step.get('agent_id')}: " if step else "") + text, updated_at=_now_iso(), finished_ts=time.time())


def _roll_first_answer(st: dict[str, Any], run: dict[str, Any], step: dict[str, Any], res: dict[str, Any]) -> None:
    """Notes whether the command for this step could be queued."""
    if run.get("state") != "running":  # stopped while the command was on its way
        _take_back(st, (st.get("commands") or {}).get(_sent_cmd_id(res)), str(run.get("actor") or "admin"))
    elif res.get("ok"):
        cmd = res.get("command") or {}
        step.update(status="running", command_id=str(res.get("cmd_id") or cmd.get("cmd_id") or ""), dispatched_ts=time.time())
        run["updated_at"] = _now_iso()
    else:
        _roll_stop(st, run, step, str(res.get("error_key") or ""), str(res.get("error") or "Dispatch failed"), **(res.get("error_params") or {}))


def _roll_restarted(ag: dict[str, Any], since: float) -> bool | None:
    """Whether the endpoint has started again after `since`. None when the agent does not tell its uptime."""
    tel = ag.get("telemetry") or {}
    if tel.get("uptime_sec") is None:
        return None
    try:
        told = datetime.datetime.fromisoformat(str(tel.get("reported_at") or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        told = float(ag.get("last_seen_ts") or 0)
    return told - float(tel["uptime_sec"]) > since


def _roll_back_after_restart(run: dict[str, Any], ag: dict[str, Any], done_ts: float) -> bool:
    """The endpoint is ready for the next one: restarted and checked in, or it needed no restart."""
    restarted = _roll_restarted(ag, done_ts)
    if restarted:
        return True
    settled = float(ag.get("last_seen_ts") or 0) > done_ts + 150  # it would have gone down by now
    if run.get("action") == "reboot":
        return settled and restarted is None
    return settled and (ag.get("telemetry") or {}).get("reboot_pending") is not True


def start_rolling_run(
    data_dir: Path,
    action: str,
    agent_ids: list[str],
    *,
    patch_policy: dict[str, Any] | None = None,
    script: str = "",
    shell: str = "bash",
    script_name: str = "",
    label: str = "",
    wait_timeout_sec: int = 300,
    actor: str = "admin",
) -> dict[str, Any]:
    """Start a rolling one-at-a-time execution across a list of endpoints."""
    aids = [str(a).strip() for a in (agent_ids or []) if str(a).strip()]
    aids = list(dict.fromkeys(aids))
    if not aids:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Select at least one endpoint"}
    if action not in ("patch", "updates", "reboot", "script"):
        return {"ok": False, "error": f"Unsupported rolling action: {action}"}
    if action == "script":
        too_long = _script_too_long(script, shell)
        if too_long:
            return too_long

    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        valid_steps = []
        for aid in aids:
            ag = agents.get(aid)
            if ag and not ag.get("revoked"):
                valid_steps.append({
                    "agent_id": aid,
                    "hostname": str(ag.get("hostname") or aid),
                    "status": "pending",
                    "command_id": "",
                    "dispatched_ts": 0.0,
                    "pre_last_seen_ts": float(ag.get("last_seen_ts") or 0.0),
                    "note": "",
                })
        if not valid_steps:
            return {"ok": False, "error_key": "epErrNoTargets", "error": "No valid active endpoints selected"}
        run_id = f"roll_{secrets.token_hex(5)}"
        now = time.time()
        expects_reboot = (
            action == "reboot"
            or (action == "patch" and bool((patch_policy or {}).get("linux_auto_reboot") or (patch_policy or {}).get("win_auto_reboot")))
        )
        run: dict[str, Any] = {
            "id": run_id,
            "action": action,
            "label": (label or f"Rolling {action} ({len(valid_steps)} hosts)")[:120],
            "state": "running",
            "current_idx": 0,
            "steps": valid_steps,
            "expects_reboot": expects_reboot,
            "wait_timeout_sec": max(60, min(1800, int(wait_timeout_sec or 300))),
            "patch_policy": _normalize_patch_policy(patch_policy) if patch_policy else None,
            "script": script if action == "script" else "",
            "shell": shell if action == "script" else "",
            "script_name": script_name[:120],
            "actor": actor,
            "started_at": _now_iso(),
            "started_ts": now,
            "updated_at": _now_iso(),
            "abort_reason": "",
        }
        runs = st.setdefault("rolling_runs", [])
        runs.insert(0, run)
        st["rolling_runs"] = runs[:20]
        _save_state(data_dir, st)

    # Dispatch step 0 immediately
    first_aid = valid_steps[0]["agent_id"]
    d_res = _dispatch_rolling_step(data_dir, run, first_aid)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
        if cur:
            _roll_first_answer(st, cur, cur["steps"][0], d_res)
            _save_state(data_dir, st)
            run = cur
    return {"ok": bool(d_res.get("ok")), "run": run, "error": str(d_res.get("error") or ""), **{k: d_res[k] for k in ("error_key", "error_params") if k in d_res}}


def tick_rolling_runs(data_dir: Path) -> None:
    """Advance active rolling cluster runs once the current node completes and checks back in healthy."""
    to_dispatch: list[tuple[str, int, str, dict[str, Any]]] = []
    now = time.time()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        runs = st.get("rolling_runs") or []
        if not any(r.get("state") == "running" for r in runs):
            return
        agents = st.get("agents") or {}
        cmds = st.get("commands") or {}
        changed = False
        for run in runs:
            if run.get("state") != "running":
                continue
            idx = int(run.get("current_idx") or 0)
            steps = run.get("steps") or []
            if idx >= len(steps):
                run["state"] = "completed"
                run["updated_at"] = _now_iso()
                changed = True
                continue
            step = steps[idx]
            aid = step.get("agent_id") or ""
            ag = agents.get(aid) or {}
            cid = step.get("command_id") or ""
            cmd = cmds.get(cid) if cid else None
            dispatched_ts = float(step.get("dispatched_ts") or run.get("started_ts") or now)
            timeout_s = float(run.get("wait_timeout_sec") or 300)

            cst = str((cmd or {}).get("status") or "").lower()
            fin_ts = float((cmd or {}).get("finished_ts") or dispatched_ts)

            def _no_result() -> None:
                _roll_stop(st, run, step, "v90RollNoResult", "No result in time")

            if cst == "completed" and int(cmd.get("exit_code") or 0) == 0:
                if run.get("expects_reboot") and not _roll_back_after_restart(run, ag, fin_ts):
                    if now - fin_ts > max(timeout_s, _REBOOT_WAIT_SEC):
                        _roll_stop(st, run, step, "v90RollNoReturn", "Did not come back after the restart")
                    elif step.get("status") != "waiting_online":
                        step["status"] = "waiting_online"
                    else:
                        continue
                    changed = True
                    continue
            elif cst in ("dispatched", "running"):
                # It is at work: its own time limit counts, not the wait for the next check-in.
                if run.get("expects_reboot") and _roll_restarted(ag, dispatched_ts):
                    pass  # it went down before it could answer
                elif now - dispatched_ts > max(timeout_s, float(cmd.get("timeout_sec") or 0) + 300):
                    _no_result()
                    changed = True
                    continue
                else:
                    continue
            elif cst in ("failed", "error", "completed"):
                code = cmd.get("exit_code")
                _roll_stop(st, run, step, "v90RollFailed", f"The command failed (exit {code})", code=str(code))
                changed = True
                continue
            elif cst in ("timed_out", "cancelled") or now - dispatched_ts > timeout_s:
                _no_result()
                changed = True
                continue
            else:
                continue
            step.update(status="done", note="Completed")
            run["current_idx"] = idx + 1
            run["updated_at"] = _now_iso()
            changed = True
            if idx + 1 >= len(steps):
                run.update(state="completed", finished_ts=now)
            else:
                steps[idx + 1]["dispatched_ts"] = now  # another check may come before the command is queued
                to_dispatch.append((run["id"], idx + 1, steps[idx + 1]["agent_id"], dict(run)))
        if changed:
            _save_state(data_dir, st)

    for run_id, next_idx, next_aid, run_snap in to_dispatch:
        d_res = _dispatch_rolling_step(data_dir, run_snap, next_aid)
        with _STATE_LOCK:
            st = _load_state(data_dir)
            cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
            if cur and next_idx < len(cur.get("steps") or []):
                _roll_first_answer(st, cur, cur["steps"][next_idx], d_res)
                _save_state(data_dir, st)


def list_rolling_runs(data_dir: Path) -> dict[str, Any]:
    tick_rolling_runs(data_dir)
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "runs": _private_copy(st.get("rolling_runs") or [])}


def abort_rolling_run(data_dir: Path, run_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cur = next((r for r in (st.get("rolling_runs") or []) if r.get("id") == run_id), None)
        if not cur:
            return {"ok": False, "error_key": "v63ErrGone", "error": "Rolling run not found"}
        if cur.get("state") == "running":
            steps = cur.get("steps") or []
            step = steps[int(cur.get("current_idx") or 0)] if int(cur.get("current_idx") or 0) < len(steps) else None
            if step and _take_back(st, (st.get("commands") or {}).get(step.get("command_id") or ""), actor):
                step["status"] = "aborted"
            _roll_stop(st, cur, None, "v90RollStoppedBy", f"Stopped by {actor}")
            cur.update(abort_key="v90RollStoppedBy", abort_params={"who": actor})
        _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "rolling_run_aborted", "run_id": run_id, "actor": actor})
        return {"ok": True, "run": cur}


BULK_MAX_AGENTS = 500
_WRONG_SHELL = {"error_key": "v91ErrShellOs", "reason": "Wrong shell for its system",
                "error": "PowerShell scripts run only on Windows, Bash scripts only on Linux and macOS."}


def _bulk_answer(action: str, dispatched: list[str], skipped: list[dict[str, Any]]) -> dict[str, Any]:
    """What was sent where. When nothing was, the answer is an error with the reason of the first endpoint."""
    out = {"ok": bool(dispatched), "action": action, "count": len(dispatched), "dispatched": dispatched, "skipped": skipped}
    if not dispatched and skipped:
        out.update({"error": skipped[0]["reason"], **{k: skipped[0][k] for k in ("error_key", "error_params") if k in skipped[0]}})
    return out


def run_bulk_rmm_action(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    """Execute a bulk action across multiple RMM endpoints (with optional rolling mode)."""
    action = str(body.get("action") or "").strip().lower()
    ids = body.get("agent_ids")
    agent_ids = list(dict.fromkeys(str(x).strip() for x in (ids if isinstance(ids, list) else []) if str(x).strip()))
    rolling = bool(body.get("rolling", False))
    if not agent_ids:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Select at least one endpoint"}
    if len(agent_ids) > BULK_MAX_AGENTS:
        return {"ok": False, "error_key": "v91ErrBulkMax", "error_params": {"n": BULK_MAX_AGENTS}, "error": f"Select at most {BULK_MAX_AGENTS} endpoints at a time."}
    if action not in ("updates", "script", "force_update", "assign_location", "reboot"):
        return {"ok": False, "error": f"Unknown bulk action: {action}"}

    skipped: list[dict[str, Any]] = []
    if action == "script":
        with _STATE_LOCK:
            os_by_id = {aid: ag.get("os") for aid, ag in (_load_state_ro(data_dir).get("agents") or {}).items()}
        shell = str(body.get("shell") or "bash")
        wrong = [a for a in agent_ids if a in os_by_id and not shell_fits_os(shell, os_by_id[a])]
        skipped = [{"agent_id": a, **_WRONG_SHELL} for a in wrong]
        agent_ids = [a for a in agent_ids if a not in set(wrong)]
        if not agent_ids:
            return {"ok": False, **_WRONG_SHELL, "action": action, "count": 0, "dispatched": [], "skipped": skipped}

    if rolling and action in ("updates", "reboot", "script") and len(agent_ids) > 1:
        rr = start_rolling_run(
            data_dir,
            action,
            agent_ids,
            script=str(body.get("script") or ""),
            shell=str(body.get("shell") or "bash"),
            script_name=str(body.get("script_name") or f"[Bulk Rolling {action}]"),
            label=f"Rolling {action} ({len(agent_ids)} endpoints)",
            wait_timeout_sec=int(body.get("rolling_wait_sec") or 300),
            actor=actor,
        )
        steps = [s["agent_id"] for s in (rr.get("run") or {}).get("steps") or []]
        skipped += [{"agent_id": a, "error_key": "v84ErrAgentNotFound", "reason": "Unknown or revoked"} for a in agent_ids if a not in steps]
        return {**rr, "action": action, "rolling": True, "count": len(steps), "skipped": skipped}

    dispatched: list[str] = []
    if action == "assign_location":
        cust_id = str(body.get("customer_id") or "").strip()[:64]
        site = str(body.get("site") or "").strip()[:64]
        with _STATE_LOCK:
            st = _load_state(data_dir)
            cust = next((c for c in st.get("customers") or [] if c.get("id") == cust_id), None)
            if cust_id and not cust:
                return {"ok": False, "error_key": "v63ErrGone", "error": "Unknown customer"}
            cust_name = str((cust or {}).get("name") or "")[:100]
            agents = st.get("agents") or {}
            for aid in agent_ids:
                ag = agents.get(aid)
                if not ag or ag.get("revoked"):
                    skipped.append({"agent_id": aid, "error_key": "v84ErrAgentNotFound", "reason": "Unknown or revoked"})
                    continue
                if "customer_id" in body:
                    ag["customer_id"] = cust_id
                    ag["customer_name"] = cust_name
                if "site" in body:
                    ag["site"] = site
                    loc = ag.get("location") if isinstance(ag.get("location"), dict) else {}
                    loc["site"] = site
                    ag["location"] = loc
                dispatched.append(aid)
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "bulk_assign_location", "count": len(dispatched), "customer": cust_name, "site": site, "actor": actor})
        return _bulk_answer(action, dispatched, skipped)

    for aid in agent_ids:
        if action == "updates":
            r = install_agent_updates(data_dir, aid, install_all_unblocked=True, actor=actor)
        elif action == "reboot":
            r = queue_agent_reboot(data_dir, aid, actor=actor)
        elif action == "force_update":
            r = request_force_agent_update(data_dir, aid, actor=actor)
        elif action == "script":
            r = dispatch_signed_command(
                data_dir, aid, str(body.get("script") or ""),
                shell=str(body.get("shell") or "bash"),
                script_name=str(body.get("script_name") or "[Bulk Script]"),
                timeout_sec=int(body.get("timeout_sec") or 180),
                actor=actor, inject_sdk=True,
            )
        else:
            r = {"ok": False, "error": "Unsupported"}
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped"), **{k: r[k] for k in ("error_key", "error_params") if k in r}})
    return _bulk_answer(action, dispatched, skipped)


# The Python edition of the agent (lannoc-rmm-agent.py) for Linux devices without a native build.
# serve_map points this at APP_DIR; the default covers running from a checkout.
PY_AGENT_PATH = Path(__file__).resolve().parent / "lannoc-rmm-agent.py"
PY_AGENT_URL_PATH = "/api/v56/rmm-agent/python-agent.py"


def python_agent_info() -> dict[str, str]:
    """SHA-256 and version of the Python agent this server hands out ({} if the file is missing)."""
    try:
        raw = PY_AGENT_PATH.read_bytes()
    except OSError:
        return {}
    m = re.search(rb'^AGENT_VERSION = "([^"]+)"', raw, re.M)
    return {"sha256": hashlib.sha256(raw).hexdigest(), "version": m.group(1).decode() if m else ""}


def generate_linux_python_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
) -> str:
    """One-liner installer for the Python agent: any Linux with Python 3.6+ (MIPS/PowerPC/RISC-V,
    old distros, routers). POSIX sh so it also runs under busybox ash. Uses systemd when present,
    else OpenWrt procd, else a cron @reboot entry."""
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    info = python_agent_info()
    sha = info.get("sha256", "")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    # The download is checked against the SHA-256 below, so a self-signed server is fine to fetch from.
    insecure_curl = " -k" if srv.startswith("https://") and cert_sha256 else ""
    insecure_wget = " --no-check-certificate" if srv.startswith("https://") and cert_sha256 else ""
    return f"""#!/bin/sh
# Z9 Control Center RMM Agent (Python edition) - 1-line installer for Linux devices without a native agent build
set -eu
[ "$(id -u)" = "0" ] || {{ echo "Run as root (sudo)."; exit 1; }}
PY="$(command -v python3 || true)"
[ -n "$PY" ] || {{ echo "python3 is required (apt install python3 / opkg install python3 / apk add python3)."; exit 1; }}
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' || {{ echo "Python 3.6 or newer is required."; exit 1; }}

BIN_DIR=/usr/local/bin
[ -d "$BIN_DIR" ] || mkdir -p "$BIN_DIR" 2>/dev/null || BIN_DIR=/usr/bin
AGENT="$BIN_DIR/lannoc-agent.py"
CFG_DIR=/etc/lannoc-rmm
TMP="$(mktemp)"
URL='{srv}{PY_AGENT_URL_PATH}'
echo "[Z9] Downloading the Python agent from $URL"
if command -v curl >/dev/null 2>&1; then curl -fsSL{insecure_curl} "$URL" -o "$TMP"
elif command -v wget >/dev/null 2>&1; then wget -q{insecure_wget} -O "$TMP" "$URL"
else "$PY" -c 'import sys,urllib.request,ssl; c=ssl._create_unverified_context() if sys.argv[3]=="1" else None; open(sys.argv[2],"wb").write(urllib.request.urlopen(sys.argv[1],context=c).read())' "$URL" "$TMP" "{'1' if insecure_curl else '0'}"
fi
GOT="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TMP")"
if [ "$GOT" != "{sha}" ]; then echo "[Z9] Download check failed (SHA-256 mismatch)."; rm -f "$TMP"; exit 1; fi

# Enroll first: when that fails (an expired token, no connection), the agent that runs now stays as it is.
mkdir -p "$CFG_DIR"; chmod 700 "$CFG_DIR"
"$PY" "$TMP" enroll --server '{srv}' --token '{enroll_token}' --config "$CFG_DIR/config.json"{pin_flag}{exec_flag} || {{ rm -f "$TMP"; exit 1; }}

# Stop an existing agent of either kind so the device does not run two.
if command -v systemctl >/dev/null 2>&1; then
  systemctl disable --now lannoc-agent.service lannoc-rmm.service 2>/dev/null || true
fi
[ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm stop 2>/dev/null || true
pkill -f "lannoc-agent[.]py run" 2>/dev/null || true

mv -f "$TMP" "$AGENT"; chmod 755 "$AGENT"
RUN="$PY $AGENT run --config $CFG_DIR/config.json"

if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
  cat > /etc/systemd/system/lannoc-rmm.service <<UNIT
[Unit]
Description=Z9 Control Center RMM Agent (Python edition)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=$RUN
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  systemctl enable --now lannoc-rmm.service
  echo "[Z9] Python agent enrolled and running (systemd: lannoc-rmm.service)."
elif [ -f /etc/rc.common ] && command -v procd >/dev/null 2>&1 || [ -x /sbin/procd ]; then
  cat > /etc/init.d/lannoc-rmm <<INIT
#!/bin/sh /etc/rc.common
START=99
USE_PROCD=1
start_service() {{
  procd_open_instance
  procd_set_param command $RUN
  procd_set_param respawn
  procd_close_instance
}}
INIT
  chmod 755 /etc/init.d/lannoc-rmm
  /etc/init.d/lannoc-rmm enable
  /etc/init.d/lannoc-rmm start
  echo "[Z9] Python agent enrolled and running (procd: /etc/init.d/lannoc-rmm)."
else
  nohup $RUN >/dev/null 2>&1 &
  if (crontab -l 2>/dev/null | grep -v lannoc-agent.py; echo "@reboot $RUN >/dev/null 2>&1") | crontab - 2>/dev/null; then
    echo "[Z9] Python agent enrolled and running (started now and from cron @reboot)."
  else
    echo "[Z9] Python agent enrolled and running, but it will not start after a reboot: there is no systemd, procd or cron here."
    echo "[Z9] Have your system start this at boot: $RUN"
  fi
fi
"""


def _failover_flag(urls: list[str] | None) -> str:
    """The enroll option with the standby servers, or nothing. The callers pass checked addresses only."""
    from lannoc_standby_servers import SERVER_URL_RE
    csv_urls = ",".join(u.strip().rstrip("/") for u in urls or [] if SERVER_URL_RE.fullmatch(str(u).strip()))
    return f" --failover-urls '{csv_urls}'" if csv_urls else ""


_AGENT_RELEASE_BASE = "https://github.com/stsfin/lannoc/releases/latest/download"
_AGENT_SUMS_URL = f"{_AGENT_RELEASE_BASE}/lannoc-agent-SHA256SUMS.txt"
_AGENT_Z9_SUMS_URL = f"{_AGENT_RELEASE_BASE}/z9-agent-SHA256SUMS.txt"


def _download_agent_sh(file: str) -> str:
    """Download z9-agent-$SUFFIX when present in the release, falling back to lannoc-agent-$SUFFIX."""
    return f"""BIN="z9-agent-$SUFFIX"
echo "[Z9] Downloading $BIN from GitHub Releases..."
if ! curl -fsSL "{_AGENT_RELEASE_BASE}/$BIN" -o "{file}" 2>/dev/null; then
  BIN="lannoc-agent-$SUFFIX"
  echo "[Z9] Falling back to $BIN..."
  curl -fsSL "{_AGENT_RELEASE_BASE}/$BIN" -o "{file}"
fi"""


def _download_agent_ps(folder: str) -> str:
    """The same for Windows, with the check: downloads the program for $WinArch to $NewExe. The list goes to `folder` for a moment."""
    return r"""$BinName = "z9-agent-windows-$WinArch.exe"
Write-Host "[Z9] Downloading $BinName..."
try {
    Invoke-WebRequest -UseBasicParsing -Uri "@BASE@/$BinName" -OutFile $NewExe
} catch {
    $BinName = "lannoc-agent-windows-$WinArch.exe"
    Write-Host "[Z9] Falling back to $BinName..."
    Invoke-WebRequest -UseBasicParsing -Uri "@BASE@/$BinName" -OutFile $NewExe
}
$SumsFile = Join-Path @FOLDER@ 'lannoc-agent-sums.txt'
$SumsLoaded = $false
if ($BinName -like 'z9-agent-*') {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri '@Z9SUMS@' -OutFile $SumsFile
        $SumsLoaded = $true
    } catch {}
}
if (-not $SumsLoaded) {
    Invoke-WebRequest -UseBasicParsing -Uri '@SUMS@' -OutFile $SumsFile
}
$SumLine = @(Get-Content -Path $SumsFile) -match ('^[0-9a-fA-F]{64}\s+\*?' + [regex]::Escape($BinName) + '$') | Select-Object -First 1
Remove-Item -Path $SumsFile -Force -ErrorAction SilentlyContinue
if (-not $SumLine -or (Get-FileHash -Path $NewExe -Algorithm SHA256).Hash -ne $SumLine.Substring(0, 64)) {
    Remove-Item -Path $NewExe -Force -ErrorAction SilentlyContinue
    throw 'Download check failed (SHA-256 mismatch). Nothing was installed. Run the command again.'
}""".replace("@BASE@", _AGENT_RELEASE_BASE).replace("@Z9SUMS@", _AGENT_Z9_SUMS_URL).replace("@SUMS@", _AGENT_SUMS_URL).replace("@FOLDER@", folder)


def _check_download_sh(file: str, sha_cmd: str) -> str:
    """Shell lines that stop the installer when $BIN, downloaded to `file`, is not the file its release lists."""
    return f"""SUMS=""
if [ "${{BIN#z9-agent-}}" != "$BIN" ]; then
  SUMS="$(curl -fsSL "{_AGENT_Z9_SUMS_URL}" 2>/dev/null || true)"
fi
if [ -z "$SUMS" ]; then
  SUMS="$(curl -fsSL "{_AGENT_SUMS_URL}")"
fi
WANT="$(printf '%s\\n' "$SUMS" | awk -v f="$BIN" '{{ sub(/^[*]/, "", $2); if ($2 == f) print $1 }}')"
GOT="$({sha_cmd} "{file}" | awk '{{ print $1 }}')"
if [ -z "$WANT" ] || [ "$GOT" != "$WANT" ]; then echo "[Z9] Download check failed (SHA-256 mismatch). Nothing was installed. Run the command again."; exit 1; fi"""


def generate_linux_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    systemd_hardening = (
        "PrivateTmp=yes"
        if allow_remote_exec
        else "NoNewPrivileges=yes\nProtectSystem=full\nPrivateTmp=yes"
    )
    return f"""#!/usr/bin/env bash
set -euo pipefail
# Z9 Control Center Native Rust RMM Agent — 1-Line Linux systemd Installer
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64) SUFFIX="linux-x86_64" ;;
  aarch64|arm64) SUFFIX="linux-aarch64" ;;
  armv6l|armv7l|armv8l|armhf|arm) SUFFIX="linux-armv6" ;;  # 32-bit Raspberry Pi OS (Zero/1/2/3/4)
  *) echo "Unsupported architecture: $ARCH"; exit 1 ;;
esac

# Next to its final place, then moved there: a program that is running cannot be written to. An agent that runs now
# stays as it is until the download and the enrollment have worked.
mkdir -p /usr/local/bin
NEW="$(mktemp /usr/local/bin/.lannoc-agent.XXXXXX)"
trap 'rm -f "$NEW"' EXIT
{_download_agent_sh("$NEW")}
{_check_download_sh("$NEW", "sha256sum")}
chmod 0755 "$NEW"

mkdir -p /etc/lannoc-agent
chmod 0700 /etc/lannoc-agent
"$NEW" enroll --server '{srv}' --token '{enroll_token}' --config /etc/lannoc-agent/config.json{pin_flag}{exec_flag}{_failover_flag(failover_urls)}
chmod 0600 /etc/lannoc-agent/config.json
mv -f "$NEW" /usr/local/bin/lannoc-agent

# Replace the legacy Python agent if it is installed, so the device does not run two agents.
if systemctl list-unit-files lannoc-rmm.service >/dev/null 2>&1; then
  systemctl disable --now lannoc-rmm.service 2>/dev/null || true
  rm -f /etc/systemd/system/lannoc-rmm.service /usr/local/bin/lannoc-agent.py
fi

cat >/etc/systemd/system/lannoc-agent.service <<'UNIT'
[Unit]
Description=Z9 Control Center RMM Agent
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/usr/local/bin/lannoc-agent run --config /etc/lannoc-agent/config.json
Restart=always
RestartSec=10
{systemd_hardening.rstrip()}

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable lannoc-agent.service
systemctl restart lannoc-agent.service  # also an agent that was running: it has a new program and a new config
echo "[Z9] Agent enrolled and running via systemd."
"""


def generate_windows_installer_ps1(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    uninstall_pin_hash: str = "",
    virtual_display: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_arg = f' --pin-sha256 "{cert_sha256}"' if cert_sha256 else ""
    vdd_block = ""
    if virtual_display:
        from lannoc_virtual_display import virtual_display_install_block

        vdd_block = (
            "\n# Option: virtual screen for computers without a monitor (Virtual Display Driver)\n"
            "Write-Host '[Z9] Installing the virtual display (option)...'\n"
            + virtual_display_install_block().replace("Write-Output", "Write-Host")
        )
    exec_arg = " --allow-remote-exec" if allow_remote_exec else ""
    pin_reg_line = (
        f"Set-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -Value '{uninstall_pin_hash}' -Type String"
        if uninstall_pin_hash
        else "Remove-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -ErrorAction SilentlyContinue"
    )
    return f"""# Z9 Control Center Native Rust RMM Agent — Windows Service / GPO / Intune Silent Installer
$ErrorActionPreference = 'Stop'
# Installing a service needs administrator rights (GPO, Intune and RMM runs are SYSTEM, which passes).
# Stop with a clear message instead of failing later on a confusing download or access error.
# `throw`, not `exit`: the script usually runs through `irm ... | iex`, where exit would close the window.
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {{
    Write-Host '[Z9] This installer needs an administrator PowerShell.' -ForegroundColor Red
    Write-Host '[Z9] Right-click PowerShell (or Windows Terminal), choose "Run as administrator", and run the command again.' -ForegroundColor Yellow
    throw 'Z9 Control Center agent not installed: PowerShell is not running as administrator.'
}}
$InstallDir = 'C:\\Program Files\\LAN-NOC-Agent'
$DataDir    = 'C:\\ProgramData\\LAN-NOC-Agent'
New-Item -ItemType Directory -Force -Path $InstallDir, $DataDir | Out-Null
# config.json holds the agent token: only SYSTEM and Administrators may read it (SIDs: group names are localized).
& icacls.exe $DataDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null

$ProgressPreference = 'SilentlyContinue'
try {{ [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor 3072 }} catch {{}}
$WinArch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') {{ 'aarch64' }} else {{ 'x86_64' }}
$ExePath = Join-Path $InstallDir 'lannoc-agent.exe'
$NewExe = Join-Path $InstallDir 'lannoc-agent-new.exe'
$CfgPath = Join-Path $DataDir 'config.json'
# Download and enroll first: when that fails (an expired token, no connection), the agent that runs now stays as it is.
{_download_agent_ps("$InstallDir")}
& $NewExe enroll --server '{srv}' --token '{enroll_token}' --config $CfgPath{pin_arg}{exec_arg}{_failover_flag(failover_urls)}
# A native command's exit code does not trip $ErrorActionPreference: check it, or an expired token would
# still install and start a service without a config.
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $CfgPath)) {{
    $code = $LASTEXITCODE
    Remove-Item -Path $NewExe -Force -ErrorAction SilentlyContinue
    throw "Enrollment failed (exit $code). Check that the token is valid and not expired."
}}

# Stop any existing native or legacy PowerShell agent process/task/service before replacing binary
Stop-ScheduledTask -TaskName 'LANNOCAgent' -ErrorAction SilentlyContinue
Stop-Service -Name 'LANNOCAgent' -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {{ $_.CommandLine -like '*lannoc-rmm-agent.ps1*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}
Get-Process -Name 'lannoc-agent' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Remove-Item -Path (Join-Path $InstallDir 'lannoc-rmm-agent.ps1') -Force -ErrorAction SilentlyContinue
foreach ($try in 1..10) {{  # Windows frees the file of a stopped program a moment later
    Start-Sleep -Milliseconds 600
    try {{ Move-Item -Path $NewExe -Destination $ExePath -Force; break }} catch {{ if ($try -eq 10) {{ throw }} }}
}}
$IconFile = Join-Path $InstallDir 'lannoc-agent.ico'
try {{ Invoke-WebRequest -UseBasicParsing -Uri '{srv}/lannoc-agent.ico' -OutFile $IconFile -TimeoutSec 10 }} catch {{}}

# Lock down config.json ACL to SYSTEM and Administrators only
icacls $CfgPath /inheritance:r /grant:r '*S-1-5-18:(F)' '*S-1-5-32-544:(F)' | Out-Null

# Write Windows System Tray, Icon & Uninstall PIN settings to Registry (HKLM:\\SOFTWARE\\LAN-NOC\\Agent)
$RegPath = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'
New-Item -Path $RegPath -Force | Out-Null
Set-ItemProperty -Path $RegPath -Name 'ShowTrayIcon' -Value 1 -Type DWord
Set-ItemProperty -Path $RegPath -Name 'IconPath' -Value (Join-Path $InstallDir 'lannoc-agent.ico') -Type String
Set-ItemProperty -Path $RegPath -Name 'ServerUrl' -Value '{srv}' -Type String
{pin_reg_line}

# Install PIN-aware Windows Uninstaller (allows self-removal if UninstallPinHash is unset; requires PIN or server -ForceSigned otherwise)
$UninstPath = Join-Path $InstallDir 'Uninstall-LanNocAgent.ps1'
@'
param([switch]$ForceSigned)
$ErrorActionPreference = 'SilentlyContinue'
$RegPath = 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent'
$expectedHash = (Get-ItemProperty -Path $RegPath -Name 'UninstallPinHash' -EA SilentlyContinue).UninstallPinHash
if (-not $ForceSigned -and $expectedHash -and $expectedHash.Length -eq 64) {{
    $entered = ''
    try {{
        Add-Type -AssemblyName Microsoft.VisualBasic -EA Stop
        $entered = [Microsoft.VisualBasic.Interaction]::InputBox('Enter the Z9 Control Center Agent Uninstall PIN to remove this agent:', 'Z9 Control Center Agent Uninstall PIN', '')
    }} catch {{
        $sec = Read-Host 'Enter Z9 Control Center Agent Uninstall PIN' -AsSecureString
        $entered = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    }}
    if (-not $entered) {{ Write-Error 'Uninstall cancelled: PIN required.'; exit 2 }}
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $actualHash = ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($entered.Trim()))) -replace '-','').ToLower()
    if ($actualHash -ne $expectedHash.ToLower()) {{
        Write-Error 'Invalid Uninstall PIN. Removal blocked.'
        exit 3
    }}
}}
Start-Sleep -Seconds 1
Stop-ScheduledTask -TaskName 'LANNOCAgent' -EA SilentlyContinue
Stop-Service -Name 'LANNOCAgent' -Force -EA SilentlyContinue
Get-CimInstance Win32_Process -EA SilentlyContinue | Where-Object {{ $_.CommandLine -like '*lannoc-rmm-agent.ps1*' }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -EA SilentlyContinue }}
Get-Process -Name 'lannoc-agent' -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
sc.exe delete LANNOCAgent | Out-Null
Unregister-ScheduledTask -TaskName 'LANNOCAgent' -Confirm:$false -EA SilentlyContinue
Remove-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run' -Name 'LANNOCAgentTray' -EA SilentlyContinue
Remove-Item -Path 'HKLM:\\SOFTWARE\\LAN-NOC\\Agent','HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent','HKLM:\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent' -Recurse -Force -EA SilentlyContinue
Start-Process cmd.exe -WindowStyle Hidden -ArgumentList '/c ping 127.0.0.1 -n 3 >nul & rmdir /s /q "C:\\Program Files\\LAN-NOC-Agent" & rmdir /s /q "C:\\ProgramData\\LAN-NOC-Agent"'
Write-Host '[Z9] Agent uninstalled.'
'@ | Set-Content -Path $UninstPath -Encoding UTF8

# Register in Windows Add/Remove Programs
$ArpPath = 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\LANNOCAgent'
New-Item -Path $ArpPath -Force | Out-Null
Set-ItemProperty -Path $ArpPath -Name 'DisplayName' -Value 'Z9 Control Center RMM Agent' -Type String
Set-ItemProperty -Path $ArpPath -Name 'Publisher' -Value 'Z9 Control Center' -Type String
Set-ItemProperty -Path $ArpPath -Name 'DisplayIcon' -Value (Join-Path $InstallDir 'lannoc-agent.ico') -Type String
Set-ItemProperty -Path $ArpPath -Name 'UninstallString' -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$UninstPath`"" -Type String
Set-ItemProperty -Path $ArpPath -Name 'NoModify' -Value 1 -Type DWord
Set-ItemProperty -Path $ArpPath -Name 'NoRepair' -Value 1 -Type DWord

# Run the agent as the LANNOCAgent Windows service (LocalSystem, automatic start, restart on failure).
# Agents up to 5.10.6 used a SYSTEM scheduled task: remove it.
Unregister-ScheduledTask -TaskName 'LANNOCAgent' -Confirm:$false -ErrorAction SilentlyContinue
$BinPath = "`"$ExePath`" run --config `"$CfgPath`""
$SvcKey = 'HKLM:\\SYSTEM\\CurrentControlSet\\Services\\LANNOCAgent'
if (Get-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue) {{
    # Set the path in the registry: sc.exe config mangles the quotes when called from PowerShell 5.1
    Set-ItemProperty -Path $SvcKey -Name 'ImagePath' -Value $BinPath -Type ExpandString
    Set-ItemProperty -Path $SvcKey -Name 'ObjectName' -Value 'LocalSystem' -Type String
    Set-Service -Name 'LANNOCAgent' -StartupType Automatic -DisplayName 'Z9 Control Center RMM Agent'
}} else {{
    New-Service -Name 'LANNOCAgent' -BinaryPathName $BinPath -DisplayName 'Z9 Control Center RMM Agent' -StartupType Automatic -Description 'Z9 Control Center RMM agent: outbound-only telemetry, signed scripts, updates and remote desktop.' | Out-Null
}}
sc.exe failure LANNOCAgent reset= 86400 actions= restart/5000/restart/10000/restart/30000 | Out-Null
sc.exe failureflag LANNOCAgent 1 | Out-Null
# Register LANNOCAgent under SafeBoot\\Network so the service starts in Safe Mode with Networking for server maintenance
reg.exe add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\SafeBoot\\Network\\LANNOCAgent" /ve /t REG_SZ /d "Service" /f | Out-Null
Start-Service -Name 'LANNOCAgent'

# Register & launch Windows System Tray status icon in interactive user sessions (reads HKLM:\\SOFTWARE\\LAN-NOC\\Agent)
$RunKey = 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run'
Set-ItemProperty -Path $RunKey -Name 'LANNOCAgentTray' -Value "conhost.exe --headless `"$ExePath`" tray" -Type String -ErrorAction SilentlyContinue
if ([System.Diagnostics.Process]::GetCurrentProcess().SessionId -gt 0) {{
    try {{ Start-Process -FilePath 'conhost.exe' -ArgumentList "--headless `"$ExePath`" tray" -WorkingDirectory $InstallDir -WindowStyle Hidden }} catch {{}}
}}
{vdd_block}
Start-Sleep -Seconds 2
$svc = Get-Service -Name 'LANNOCAgent' -ErrorAction SilentlyContinue
if ($svc -and $svc.Status -eq 'Running') {{
    Write-Host '[Z9] Windows RMM Agent enrolled and running as the Z9 Control Center RMM Agent service.'
}} else {{
    Write-Host "[Z9] Agent enrolled, but the Z9 Control Center RMM Agent service (LANNOCAgent) is $($svc.Status). Check: Get-Service LANNOCAgent"
}}
"""


_MACOS_PYTHON_SH = r"""
# python3 is needed on the Mac for the Web Terminal and the file manager (short-lived relays).
LANNOC_PYTHON="${LANNOC_PYTHON:-}"   # clt | brew | skip; empty = ask the technician (or clt without a terminal)
py_ok() {
  if xcode-select -p >/dev/null 2>&1 && /usr/bin/python3 -c 'import pty' >/dev/null 2>&1; then return 0; fi
  for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    [ -x "$c" ] && "$c" -c 'import pty' >/dev/null 2>&1 && return 0
  done
  return 1
}
BREW=""
for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && BREW="$b" && break; done
install_clt() {
  echo "    Installing Apple Command Line Tools (includes python3; a few minutes)..."
  touch /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
  LABEL="$(softwareupdate -l 2>/dev/null | grep -E '^[[:space:]]*\* (Label: )?Command Line Tools' | sed -E 's/^[[:space:]]*\* (Label: )?//' | sort -V | tail -n 1 || true)"
  if [ -n "$LABEL" ]; then sudo softwareupdate -i "$LABEL" --verbose || true; fi
  rm -f /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
}
install_brew_python() {
  OWNER="$(stat -f %Su "$(dirname "$(dirname "$BREW")")" 2>/dev/null || echo "${SUDO_USER:-}")"
  echo "    Installing Python with Homebrew (as $OWNER)..."
  sudo -u "$OWNER" "$BREW" install python || true
}
echo "[2/4] Checking python3 (needed for the Web Terminal and the file manager)..."
if py_ok; then
  echo "    python3 found."
else
  CHOICE="$LANNOC_PYTHON"
  if [ -z "$CHOICE" ] && (: </dev/tty >/dev/tty) 2>/dev/null; then   # a real terminal, not MDM / Jamf
    {
      echo "    python3 is not installed. Z9 Control Center's Web Terminal and file manager need it on this Mac."
      echo "      1) Install Apple Command Line Tools (recommended)"
      [ -n "$BREW" ] && echo "      2) Install Python with Homebrew ($BREW)"
      echo "      3) Skip (the Web Terminal and file manager will not work until python3 is installed)"
      printf "    Choose [1]: "
    } >/dev/tty
    read -r ANS </dev/tty || ANS=""
    case "$ANS" in 2) CHOICE=brew ;; 3) CHOICE=skip ;; *) CHOICE=clt ;; esac
  fi
  [ -z "$CHOICE" ] && CHOICE=clt
  [ "$CHOICE" = brew ] && [ -z "$BREW" ] && CHOICE=clt
  case "$CHOICE" in
    brew) install_brew_python ;;
    skip) echo "    Skipped. Install later with: xcode-select --install" ;;
    *) install_clt ;;
  esac
  if [ "$CHOICE" != skip ]; then
    if py_ok; then echo "    python3 installed."; else echo "    WARNING: python3 is still missing. Install it with: xcode-select --install (the agent works without it, except the Web Terminal and file manager)."; fi
  fi
fi
"""


def generate_macos_installer_sh(
    server_url: str,
    enroll_token: str,
    cert_sha256: str = "",
    allow_remote_exec: bool = False,
    failover_urls: list[str] | None = None,
) -> str:
    """Phase 17.5: 1-Line macOS launchd Installer for Apple Silicon (arm64) & Intel (x86_64)."""
    srv = (server_url or "http://127.0.0.1:8765").rstrip("/")
    pin_flag = f" --pin-sha256 '{cert_sha256}'" if cert_sha256 else ""
    exec_flag = " --allow-remote-exec" if allow_remote_exec else ""
    ha_flag = _failover_flag(failover_urls)
    return f"""#!/usr/bin/env bash
set -euo pipefail
# Z9 Control Center Native Rust RMM Agent — 1-Line macOS launchd Installer (Apple Silicon + Intel)
ARCH="$(uname -m)"
case "$ARCH" in
  arm64|aarch64) SUFFIX="macos-aarch64" ;;
  x86_64)        SUFFIX="macos-x86_64" ;;
  *) echo "Unsupported macOS architecture: $ARCH"; exit 1 ;;
esac

INSTALL_DIR="/usr/local/bin"
CONFIG_DIR="/Library/Application Support/LAN-NOC"
APP_BUNDLE="$CONFIG_DIR/LAN NOC Agent.app"
APP_BIN="$APP_BUNDLE/Contents/MacOS/lannoc-agent"
PLIST="/Library/LaunchDaemons/io.lannoc.rmm-agent.plist"

sudo mkdir -p "$INSTALL_DIR" "$CONFIG_DIR" "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"
echo "[1/4] Downloading Z9 RMM Agent & packaging LAN NOC Agent.app..."
# A folder of its own: root installs what is in it, so no other user may be able to put a file there.
DL="$(mktemp -d /tmp/lannoc.XXXXXX)"
trap 'rm -rf "$DL"' EXIT
{_download_agent_sh("$DL/lannoc-agent")}
{_check_download_sh("$DL/lannoc-agent", "shasum -a 256")}
sudo install -m 0755 "$DL/lannoc-agent" "$APP_BIN"
sudo ln -sf "$APP_BIN" "$INSTALL_DIR/lannoc-agent"

# Build LAN NOC .icns icon for macOS System Settings (Privacy & Security) & dialogs
if curl -fsSL "{srv}/lannoc-icon.png" -o "$DL/icon.png" 2>/dev/null || curl -fsSL "https://raw.githubusercontent.com/stsfin/lannoc/main/lannoc-icon.png" -o "$DL/icon.png" 2>/dev/null; then
  ICONSET="$DL/lannoc.iconset"
  mkdir -p "$ICONSET"
  for sz in 16 32 64 128 256 512; do
    sips -z $sz $sz "$DL/icon.png" --out "$ICONSET/icon_${{sz}}x${{sz}}.png" >/dev/null 2>&1 || true
  done
  iconutil -c icns "$ICONSET" -o "$DL/lannoc.icns" >/dev/null 2>&1 && sudo install -m 0644 "$DL/lannoc.icns" "$APP_BUNDLE/Contents/Resources/lannoc.icns" || true
fi

sudo tee "$APP_BUNDLE/Contents/Info.plist" >/dev/null <<'INFOEOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleDisplayName</key><string>LAN NOC Agent</string>
  <key>CFBundleExecutable</key><string>lannoc-agent</string>
  <key>CFBundleIconFile</key><string>lannoc</string>
  <key>CFBundleIdentifier</key><string>com.stsfin.lannoc-agent</string>
  <key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
  <key>CFBundleName</key><string>LAN NOC Agent</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>5.17</string>
  <key>LSBackgroundOnly</key><false/>
  <key>LSUIElement</key><true/>
</dict>
</plist>
INFOEOF

sudo codesign --force --deep --sign - --identifier com.stsfin.lannoc-agent "$APP_BUNDLE" >/dev/null 2>&1 || true
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP_BUNDLE" >/dev/null 2>&1 || true
{_MACOS_PYTHON_SH}
echo "[3/4] Enrolling endpoint with Z9 Control Center ({srv})..."
sudo "$APP_BIN" enroll \\
  --server '{srv}' \\
  --token '{enroll_token}' \\
  --config "$CONFIG_DIR/agent.json"{pin_flag}{exec_flag}{ha_flag}
sudo chmod 0600 "$CONFIG_DIR/agent.json"  # it holds the agent's token

echo "[4/4] Installing & starting launchd daemon..."
sudo tee "$PLIST" >/dev/null <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>io.lannoc.rmm-agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Library/Application Support/LAN-NOC/LAN NOC Agent.app/Contents/MacOS/lannoc-agent</string>
    <string>run</string>
    <string>--config</string>
    <string>/Library/Application Support/LAN-NOC/agent.json</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/var/log/lannoc-agent.log</string>
  <key>StandardErrorPath</key><string>/var/log/lannoc-agent.err.log</string>
</dict>
</plist>
EOF
sudo chown root:wheel "$PLIST"
sudo chmod 0644 "$PLIST"
sudo launchctl bootout system "$PLIST" 2>/dev/null || true
# An agent that was running takes a moment to end, and until then launchd refuses the new one.
for try in 1 2 3 4 5 6 7 8 9; do
  sudo launchctl bootstrap system "$PLIST" 2>/dev/null && break
  sleep 1
done
sudo launchctl print system/io.lannoc.rmm-agent >/dev/null 2>&1 || sudo launchctl bootstrap system "$PLIST"
echo "Z9 Control Center macOS RMM Agent installed and running!"
"""


# ---------------------------------------------------------------------------
# Phase 18.2: Ephemeral Outbound Agent PTY Web Terminal (Linux & macOS, Zero Stored SSH Keys)
# ---------------------------------------------------------------------------
_PTY_LOCK = threading.RLock()
_PTY_SESSIONS: dict[str, dict[str, Any]] = {}


_PTY_RELAY_PY = r"""
import codecs,fcntl,hashlib,http.client,json,os,pty,re,select,ssl,struct,subprocess,sys,termios,threading,time,urllib.parse
cfg=None
for cp in ('/etc/lannoc-agent/config.json','/etc/lannoc-rmm/config.json','/Library/Application Support/LAN-NOC/agent.json'):
    if os.path.exists(cp):
        cfg=json.loads(open(cp).read().lstrip('\ufeff')); break
if not cfg: raise SystemExit(1)
u=urllib.parse.urlparse(cfg['server'].rstrip('/')+'/api/v56/rmm-agent/pty/agent-sync')
tok=cfg.get('agent_token') or cfg.get('token') or ''
sid='__SID__'
def _pin_ok(d,p):
    # pin = SHA-256 of the whole certificate, or of its public key (SubjectPublicKeyInfo: survives LAN NOC renewing a self-signed certificate)
    def tl(i):
        n=d[i+1]; h=2
        if n&128: k=n&127; n=int.from_bytes(d[i+2:i+2+k],'big'); h=2+k
        return i+h, i+h+n
    if hashlib.sha256(d).hexdigest()==p: return True
    try:
        s=tl(tl(0)[0])[0]
        if d[s]==160: s=tl(s)[1]
        for _ in range(5): s=tl(s)[1]
        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest()==p
    except Exception:
        return False
pin=re.sub('[^0-9a-f]','',str(cfg.get('pin_sha256') or cfg.get('tls_pin') or '').lower())
ctx=ssl.create_default_context()
if len(pin)==64:
    ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE  # the pinned fingerprint is checked on every connection below
else:
    pin=''
def post(body,timeout):
    body['session_id']=sid
    if u.scheme=='https': c=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=timeout,context=ctx)
    else: c=http.client.HTTPConnection(u.hostname,u.port or 80,timeout=timeout)
    try:
        c.connect()
        if pin and not _pin_ok(c.sock.getpeercert(True),pin): raise RuntimeError('TLS fingerprint mismatch')
        c.request('POST',u.path,json.dumps(body),{'Content-Type':'application/json','Authorization':'Bearer '+tok})
        return json.loads(c.getresponse().read().decode() or '{}')
    finally:
        c.close()
m,s=pty.openpty()
def setsize(r,c):
    try: fcntl.ioctl(m,termios.TIOCSWINSZ,struct.pack('HHHH',max(5,min(200,int(r))),max(20,min(400,int(c))),0,0))
    except Exception: pass
setsize(24,80)
if sys.platform=='darwin' and os.path.exists('/bin/zsh'): sh='/bin/zsh'
elif os.path.exists('/bin/bash'): sh='/bin/bash'
else: sh='/bin/sh'
env=dict(os.environ,TERM='xterm-256color',COLORTERM='truecolor')
env.setdefault('LANG','en_US.UTF-8' if sys.platform=='darwin' else 'C.UTF-8')
default_home=('/var/root' if sys.platform=='darwin' and os.path.isdir('/var/root') else ('/root' if os.path.isdir('/root') else '/tmp')) if os.geteuid()==0 else '/tmp'
if not env.get('HOME') or not os.path.isdir(env['HOME']): env['HOME']=default_home
def _child():
    os.setsid()
    try: fcntl.ioctl(0,termios.TIOCSCTTY,0)
    except Exception: pass
p=subprocess.Popen([sh,'-i'],stdin=s,stdout=s,stderr=s,close_fds=True,env=env,cwd=env['HOME'],preexec_fn=_child)
os.close(s)
stop=threading.Event()
wlock=threading.Lock()
def handle(j):
    if j.get('stop'): stop.set()
    for inp in (j.get('inputs') or []):
        try:
            if isinstance(inp,dict):
                if inp.get('resize'): setsize(*inp['resize'][:2])
            else:
                with wlock: os.write(m,str(inp).encode('utf-8'))
        except Exception: pass
def input_loop():
    fails=0
    while not stop.is_set():
        try:
            handle(post({'wait':20},40)); fails=0
        except Exception:
            fails+=1
            if fails>10: stop.set()
            time.sleep(1)
threading.Thread(target=input_loop,daemon=True).start()
dec=codecs.getincrementaldecoder('utf-8')('replace')
hard_end=time.time()+12*3600
fails=0
try:
    while not stop.is_set() and time.time()<hard_end:
        out=''; eof=False
        if select.select([m],[],[],0.5)[0]:
            t_end=time.time()+0.015
            while True:
                try: ch=os.read(m,65536)
                except OSError: ch=b''
                if not ch: eof=True; break
                out+=dec.decode(ch)
                if len(out)>16000 or time.time()>t_end or not select.select([m],[],[],0.004)[0]: break
        exited=eof or p.poll() is not None
        if out or exited:
            try:
                handle(post({'output':out,'exited':exited},15)); fails=0
            except Exception:
                fails+=1
                if fails>5: break
                time.sleep(0.5)
        if exited: break
finally:
    stop.set()
    try: p.terminate()
    except Exception: pass
    try: os.close(m)
    except Exception: pass
"""


def install_python_on_mac(data_dir: Path, agent_id: str, operator: str = "admin", group_id: str = "ugrp_admins") -> dict[str, Any]:
    """For a Mac enrolled before the installer set up python3: install Apple's Command Line Tools through the agent."""
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        ag = _load_state(data_dir).get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if str(ag.get("os") or "").lower() not in ("macos", "darwin"):
            return {"ok": False, "error": "Only for macOS endpoints."}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script="LANNOC_PYTHON=clt\n" + _MACOS_PYTHON_SH,
        shell="bash",
        script_name="Install python3 (Apple Command Line Tools)",
        timeout_sec=1800,
        actor=operator,
        inject_sdk=False,
        log_as_script=True,
    )
    if not res.get("ok"):
        return _dispatch_refusal(res)
    cmd_id = _sent_cmd_id(res)
    _append_audit(data_dir, {"action": "python_install_queued", "agent_id": agent_id, "operator": operator, "cmd_id": cmd_id})
    return {"ok": True, "cmd_id": cmd_id}


def start_pty_session(
    data_dir: Path,
    agent_id: str,
    operator: str = "admin",
    group_id: str = "ugrp_admins",
    idle_timeout_sec: int = 300,
    shell: str = "",
) -> dict[str, Any]:
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_l = str(ag.get("os") or "").lower()
        is_win = os_l.startswith("win")
        if not is_win and os_l not in ("linux", "macos", "darwin"):
            return {"ok": False, "error": f"The web terminal is for Windows, Linux and macOS endpoints (agent OS is '{os_l}')."}
        if agent_too_old_for_interactive(ag):
            return _agent_outdated_error(ag, "Web Terminal")
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
        hostname = str(ag.get("hostname") or agent_id)
    idle_sec = max(60, min(1800, int(idle_timeout_sec or 300)))
    sid = "pty_" + secrets.token_hex(8)
    now_ts = time.time()
    sess = {
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": str(operator or "admin")[:64],
        "group_id": group_id,
        "status": "active",
        "stop": False,
        "started_ts": now_ts,
        "last_activity_ts": now_ts,
        "operator_seen_ts": now_ts,
        "agent_seen_ts": 0.0,
        "idle_timeout_sec": idle_sec,
        "input_queue": [],
        "line_buf": "",
        "chunks": [],  # [{"seq": int, "data": str, "ts": float}]
        "next_seq": 1,
        "transcript": [],
        "data_dir": str(data_dir),
        "pw_prompt": False,
        "shell": ("powershell" if shell == "powershell" else "cmd") if is_win else "sh",
    }
    with _PTY_LOCK:
        _PTY_SESSIONS[sid] = sess
    if is_win:
        # Windows: a ConPTY relay (cmd.exe or powershell.exe) in its own process; same agent-sync protocol.
        from lannoc_win_pty import build_windows_pty_launcher
        win_res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=build_windows_pty_launcher(sid, sess["shell"]),
            shell="powershell",
            script_name=f"Web Terminal {sess['shell']} ({sid})",
            timeout_sec=60,
            actor=sess["operator"],
            inject_sdk=False,
        )
        if not win_res.get("ok"):
            with _PTY_LOCK:
                _PTY_SESSIONS.pop(sid, None)
            return _dispatch_refusal(win_res)
        with _PTY_LOCK:
            sess["launch_cmd_id"] = _sent_cmd_id(win_res)
        _slog.log_start(data_dir, sid, "pty", agent_id, hostname, sess["operator"], status="active")
        _append_audit(data_dir, {"action": "pty_session_started", "session_id": sid, "agent_id": agent_id, "hostname": hostname,
                                 "operator": sess["operator"], "idle_timeout_sec": idle_sec, "shell": sess["shell"]})
        return {"ok": True, "session_id": sid, "hostname": hostname, "idle_timeout_sec": idle_sec, "shell": sess["shell"]}
    # Dispatch the PTY relay to the Linux/macOS agent; it connects outbound to /pty/agent-sync.
    pty_py = _PTY_RELAY_PY.replace("__SID__", sid)
    import base64 as _b64
    b64_py = _b64.b64encode(pty_py.encode("utf-8")).decode("ascii")
    relay_sh = (
        "PY=''; "
        "for c in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do "
        "  if command -v \"$c\" >/dev/null 2>&1 && \"$c\" -c 'import pty' >/dev/null 2>&1; then PY=\"$c\"; break; fi; "
        "done; "
        "if [ -z \"$PY\" ]; then "
        "  if [ \"$(uname -s)\" = Darwin ]; then echo 'NO_PYTHON_MAC: the Web Terminal needs python3 on this Mac. Install the Command Line Tools (xcode-select --install) or Python from python.org, then try again.' >&2; "
        "  else echo 'NO_PYTHON: the Web Terminal needs python3 on this endpoint (for example: apt install python3), then try again.' >&2; fi; "
        "  exit 1; "
        "fi; "
        # No nohup: under launchd (the macOS agent) it fails with "can't detach from console". The relay
        # ignores SIGHUP itself, which is all nohup did.
        "LOG=\"$(mktemp /tmp/lannoc-pty.XXXXXX)\" || exit 1; "
        f"\"$PY\" -c \"import signal; signal.signal(signal.SIGHUP, signal.SIG_IGN); import base64; exec(base64.b64decode('{b64_py}').decode())\" </dev/null >\"$LOG\" 2>&1 & "
        # A relay that stops at once (no config access, no route to the server, ...) would leave the operator
        # waiting forever: report its log instead.
        "RP=$!; sleep 3; "
        "if ! kill -0 \"$RP\" 2>/dev/null; then echo 'RELAY_EXITED: the terminal relay stopped right after it started:' >&2; tail -n 15 \"$LOG\" >&2; rm -f \"$LOG\"; exit 1; fi; rm -f \"$LOG\"; "
        "echo \"PTY relay running with $PY (pid $RP)\""
    )
    dispatch_res = dispatch_signed_command(
        data_dir,
        agent_id,
        script=relay_sh,
        shell="bash",
        script_name=f"PTY Web Terminal ({sid})",
        timeout_sec=30,
        actor=sess["operator"],
        inject_sdk=False,
    )
    if not dispatch_res.get("ok"):
        with _PTY_LOCK:
            _PTY_SESSIONS.pop(sid, None)
        return _dispatch_refusal(dispatch_res)
    with _PTY_LOCK:
        sess["launch_cmd_id"] = _sent_cmd_id(dispatch_res)
    _slog.log_start(data_dir, sid, "pty", agent_id, hostname, sess["operator"], status="active")
    _append_audit(data_dir, {
        "action": "pty_session_started",
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": sess["operator"],
        "idle_timeout_sec": idle_sec,
    })
    return {"ok": True, "session_id": sid, "hostname": hostname, "idle_timeout_sec": idle_sec}


_PTY_COND = threading.Condition(_PTY_LOCK)
_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()*+#%][0-9A-Za-z@]|[ -~])|\r")
# Keystrokes: drop escape sequences (arrow keys, ...) but keep \r, which is the Enter key.
_ANSI_INPUT_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()*+#%][0-9A-Za-z@]|O.|[ -~])")


def _pty_session_live(s: dict[str, Any] | None) -> bool:
    if not s or s.get("stop") or s.get("status") != "active":
        return False
    if (time.time() - s["last_activity_ts"]) > s["idle_timeout_sec"]:
        s["stop"] = True
        s["status"] = "idle_timeout"
        _PTY_COND.notify_all()
        _pty_log_end(s)
        return False
    return True


def _pty_log_end(s: dict[str, Any]) -> None:
    s.setdefault("ended_ts", time.time())
    if s.get("logged_end") or not s.get("data_dir"):
        return
    s["logged_end"] = True
    cmds = sum(1 for ln in (s.get("transcript") or []) if str(ln).startswith("> "))
    _slog.log_update(Path(s["data_dir"]), s["session_id"], ended=True, status=s.get("status") or "ended", commands=cmds)


def _pty_record_input(s: dict[str, Any], txt: str) -> None:
    """Keystrokes arrive one by one: rebuild whole command lines for the audit transcript."""
    buf = s.get("line_buf", "")
    for ch in _ANSI_INPUT_RE.sub("", txt):
        if ch in "\r\n":
            if buf.strip() or s.get("pw_prompt"):
                # Typed at a password prompt (sudo, ssh, ...): never store what was typed.
                line = "••••••••" if s.get("pw_prompt") else buf.strip()[:200]
                s["pw_prompt"] = False
                s["transcript"].append(f"> {line}")
                if s.get("data_dir"):
                    _slog.rec_append(Path(s["data_dir"]), s["session_id"], s["started_ts"], typed=line)
            buf = ""
        elif ch in "\x7f\x08":
            buf = buf[:-1]
        elif ch == "\x15":  # Ctrl+U
            buf = ""
        elif ch >= " ":
            buf += ch
    s["line_buf"] = buf[-400:]
    s["transcript"] = s["transcript"][-200:]


def pty_operator_input(session_id: str, data_str: str, resize: Any = None) -> dict[str, Any]:
    txt = str(data_str or "")[:8192]
    size = None
    if isinstance(resize, dict):
        try:
            size = [max(5, min(200, int(resize.get("rows")))), max(20, min(400, int(resize.get("cols"))))]
        except (TypeError, ValueError):
            size = None
    if not txt and not size:
        return {"ok": False, "error": "Input data is required"}
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not _pty_session_live(s):
            if s and s.get("status") == "idle_timeout":
                return {"ok": False, "error_key": "v56PtyIdle", "error": "PTY session expired due to inactivity"}
            return dict(SESSION_NOT_ACTIVE)
        if txt:
            s["last_activity_ts"] = time.time()
            s["input_queue"].append(txt)
            _pty_record_input(s, txt)
        if size:
            s["input_queue"] = [i for i in s["input_queue"] if not isinstance(i, dict)]  # only the latest size matters
            s["input_queue"].append({"resize": size})
        _PTY_COND.notify_all()
    return {"ok": True, "queued": len(txt)}


def pty_agent_sync(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """The relay on the endpoint: posts shell output, and long-polls (wait=N s) for keystrokes."""
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id required", "stop": True}
    try:
        wait = max(0.0, min(25.0, float(body.get("wait") or 0)))
    except (TypeError, ValueError):
        wait = 0.0
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(sid)
        if not s or s.get("agent_id") != agent_id:
            return {"ok": False, "error": "PTY session not found", "stop": True}
        now_ts = s["agent_seen_ts"] = time.time()
        _pty_session_live(s)
        out_txt = str(body.get("output") or "")[:65536]
        if out_txt:
            s["last_activity_ts"] = now_ts
            seq = s["next_seq"]
            s["next_seq"] = seq + 1
            s["chunks"].append({"seq": seq, "data": out_txt, "ts": now_ts})
            s["chunks"] = s["chunks"][-400:]
            if not s.get("rec_full"):
                s["rec_full"] = not _slog.rec_append(data_dir, sid, s["started_ts"], output=out_txt)
            clean = _ANSI_RE.sub("", out_txt).strip()
            if clean:
                s["pw_prompt"] = _slog.looks_like_password_prompt(clean)
                s["transcript"].append(clean[:200])
                s["transcript"] = s["transcript"][-200:]
        if body.get("exited") and not s.get("stop"):
            s["stop"] = True
            s["status"] = "ended"
            _pty_log_end(s)
        if out_txt or body.get("exited"):
            _PTY_COND.notify_all()
        if wait and not s["input_queue"] and not s.get("stop"):
            _PTY_COND.wait_for(lambda: bool(s["input_queue"]) or bool(s.get("stop")), timeout=wait)
        inputs = list(s["input_queue"])
        s["input_queue"].clear()
        stop = bool(s.get("stop"))
        status = s["status"]
    return {"ok": True, "inputs": inputs, "stop": stop, "status": status}


def pty_operator_poll(session_id: str, since_seq: int = 0, wait: float = 0) -> dict[str, Any]:
    """Output since `since_seq`; with wait > 0 the call returns as soon as there is new output (long-poll)."""
    wait = max(0.0, min(25.0, float(wait or 0)))
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not s:
            return dict(SESSION_NOT_ACTIVE)
        s["operator_seen_ts"] = time.time()
        _pty_session_live(s)
        if wait and (s["next_seq"] - 1) <= since_seq and not s["stop"]:
            _PTY_COND.wait_for(lambda: (s["next_seq"] - 1) > since_seq or bool(s["stop"]), timeout=wait)
            s["operator_seen_ts"] = time.time()
            _pty_session_live(s)
        elapsed_idle = time.time() - s["last_activity_ts"]
        chunks = [c for c in s["chunks"] if c["seq"] > since_seq]
        rem = max(0, int(s["idle_timeout_sec"] - elapsed_idle))
        return {
            "ok": True,
            "session_id": session_id,
            "status": s["status"],
            "stop": bool(s["stop"]),
            "error": s.get("error") or "",
            "idle_remaining_sec": rem,
            "chunks": chunks,
            "last_seq": s["next_seq"] - 1,
        }


def stop_pty_session(data_dir: Path, session_id: str, actor: str = "admin", status: str = "ended") -> dict[str, Any]:
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not s:
            return {"ok": True, "stopped": False}
        s["stop"] = True
        if s.get("status") == "active":
            s["status"] = status
        _PTY_COND.notify_all()
        _pty_log_end(s)
        dur = round(time.time() - s["started_ts"], 1)
        transcript_tail = "\n".join(s.get("transcript") or [])[-2000:]
        meta = {
            "action": "pty_session_ended",
            "session_id": session_id,
            "agent_id": s["agent_id"],
            "hostname": s["hostname"],
            "operator": s["operator"],
            "duration_sec": dur,
            "transcript_lines": len(s.get("transcript") or []),
            "transcript_tail": transcript_tail,
        }
        cmd_id = str(s.get("launch_cmd_id") or "")
    _take_back_launch(data_dir, cmd_id, actor)
    _append_audit(data_dir, meta)
    return {"ok": True, "stopped": True, "duration_sec": dur, "transcript_lines": meta["transcript_lines"]}


# ---------------------------------------------------------------------------
# Phase 22.9: OS Lifecycle & EOL Radar (_OS_EOL_RULES, evaluate_os_eol) moved to lannoc_rmm_intel.py (Phase 24.4).


# ---------------------------------------------------------------------------
# Phase 22.5: Auto-Link RMM Endpoints <-> LAN Map Devices
# ---------------------------------------------------------------------------
def _norm_mac_hex(v: Any) -> str:
    return re.sub(r"[^0-9a-f]", "", str(v or "").lower())


def _topology_nodes(topology_path: Path) -> list[dict[str, Any]] | None:
    """The devices on the map, None when it cannot be read."""
    try:
        topo = json.loads(topology_path.read_text(encoding="utf-8"))
        return [n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    except (OSError, ValueError, AttributeError):
        return None


def get_rmm_topology_links(data_dir: Path, topology_path: Path) -> dict[str, Any]:
    """Return linked node->RMM summaries plus suggested auto-matches for unlinked endpoints."""
    nodes = _topology_nodes(topology_path) or []
    on_map = {str(n["id"]) for n in nodes}

    res = list_rmm_agents(data_dir)
    agents = [a for a in (res.get("agents") or []) if isinstance(a, dict) and not a.get("revoked")]
    linked: dict[str, dict[str, Any]] = {}
    used_nodes: set[str] = set()

    def _summary(ag: dict[str, Any]) -> dict[str, Any]:
        m = ag.get("telemetry") or {}
        blocked = ag.get("blocked_updates") or []
        inv = ag.get("inventory") or {}
        war = ag.get("warranty") or {}
        return {
            "agent_id": str(ag.get("agent_id") or ""),
            "hostname": str(ag.get("hostname") or ""),
            "online": bool(ag.get("online")),
            "os": str(ag.get("os") or ""),
            "os_eol": ag.get("os_eol") or {},
            "ip": str(ag.get("ip") or ""),
            "cpu_pct": m.get("cpu_pct"),
            "mem_pct": m.get("mem_pct"),
            "updates_count": sum(1 for u in m.get("available_updates") or [] if u.get("id") not in blocked),
            "reboot_required": m.get("reboot_pending") is True,
            "warranty_status": str(war.get("status") or ""),
            "warranty_end_date": str(war.get("warranty_end") or ""),
            "manufacturer": str(ag.get("manufacturer") or ""),
            "model": str(ag.get("model") or ""),
            "os_build": str(inv.get("os_build") or ""),
        }

    for ag in agents:
        nid = str(ag.get("linked_topology_node_id") or "").strip()
        if nid in on_map:
            linked[nid] = _summary(ag)
            used_nodes.add(nid)

    # Index topology nodes for fast matching
    suggestions: list[dict[str, Any]] = []
    node_mac_idx: dict[str, dict[str, Any]] = {}
    node_ip_idx: dict[str, dict[str, Any]] = {}
    node_host_idx: dict[str, dict[str, Any]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        if nid in used_nodes:
            continue
        mh = _norm_mac_hex(n.get("mac"))
        if len(mh) == 12:
            node_mac_idx[mh] = n
        for ip in ([n.get("ip")] + list(n.get("ips") or [])):
            ips = str(ip or "").strip()
            if ips:
                node_ip_idx[ips] = n
        for nm in (n.get("hostname"), n.get("label"), n.get("name"), n.get("dhcpName")):
            ns = str(nm or "").strip().lower()
            if ns and len(ns) >= 2:
                node_host_idx[ns] = n
                short = ns.split(".")[0]
                if len(short) >= 2:
                    node_host_idx.setdefault(short, n)

    suggested_nodes: set[str] = set()
    for ag in agents:
        if str(ag.get("linked_topology_node_id") or "") in on_map:
            continue
        match_node = None
        reason = ""
        conf = ""
        # 1. MAC match
        for mc in ([ag.get("mac")] + list(ag.get("merged_macs") or [])):
            mh = _norm_mac_hex(mc)
            if len(mh) == 12 and mh in node_mac_idx and str(node_mac_idx[mh].get("id")) not in suggested_nodes:
                match_node = node_mac_idx[mh]
                reason = "MAC"
                conf = "high"
                break
        # 2. IP match
        if not match_node:
            aip = str(ag.get("ip") or "").strip()
            if aip and aip in node_ip_idx and str(node_ip_idx[aip].get("id")) not in suggested_nodes:
                match_node = node_ip_idx[aip]
                reason = "IP"
                conf = "high"
        # 3. Hostname match
        if not match_node:
            ah = str(ag.get("hostname") or "").strip().lower()
            for cand in (ah, ah.split(".")[0] if "." in ah else ""):
                if cand and cand in node_host_idx and str(node_host_idx[cand].get("id")) not in suggested_nodes:
                    match_node = node_host_idx[cand]
                    reason = "Hostname"
                    conf = "medium"
                    break
        if match_node:
            nid = str(match_node.get("id"))
            suggested_nodes.add(nid)
            suggestions.append({
                "agent_id": str(ag.get("agent_id") or ""),
                "hostname": str(ag.get("hostname") or ""),
                "ip": str(ag.get("ip") or ""),
                "node_id": nid,
                "node_label": str(match_node.get("label") or match_node.get("name") or nid),
                "match_reason": reason,
                "confidence": conf,
                "summary": _summary(ag),
            })

    return {"ok": True, "linked": linked, "suggestions": suggestions}


def confirm_rmm_topology_links(data_dir: Path, links: list[dict[str, Any]], actor: str = "admin") -> dict[str, Any]:
    """Confirm one or more RMM endpoint <-> LAN Map node links (idempotent)."""
    if not isinstance(links, list) or not links:
        return {"ok": False, "error": "links list is required"}
    confirmed: list[dict[str, str]] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        for item in links[:200]:
            if not isinstance(item, dict):
                continue
            aid = str(item.get("agent_id") or "").strip()
            nid = str(item.get("node_id") or "").strip()
            nlbl = str(item.get("node_label") or nid).strip()[:120]
            if not aid or not nid or aid not in agents:
                continue
            ag = agents[aid]
            if ag.get("revoked"):
                continue
            ag["linked_topology_node_id"] = nid
            ag["linked_topology_node_label"] = nlbl
            confirmed.append({"agent_id": aid, "node_id": nid, "node_label": nlbl})
        if confirmed:
            _save_state(data_dir, st)
    if confirmed:
        _append_audit(data_dir, {"action": "rmm_topology_links_confirmed", "count": len(confirmed), "links": confirmed[:20], "actor": actor})
    return {"ok": True, "confirmed": len(confirmed), "links": confirmed}


# ---------------------------------------------------------------------------
# Phase 22.7: 1-Click "Identify Host" (Blink Chassis / NIC LED on Linux)
# ---------------------------------------------------------------------------
def identify_rmm_host(data_dir: Path, agent_id: str, duration_sec: int = 30, actor: str = "admin") -> dict[str, Any]:
    """Blink Raspberry Pi / SBC chassis LEDs (/sys/class/leds) and/or flash primary NIC LED via ethtool -p."""
    dur = max(5, min(120, int(duration_sec or 30)))
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "error_key": "v84ErrAgentNotFound"}
        if os_kind(str(ag.get("os") or "")) != "linux":
            return {"ok": False, "error": "Identify Host (LED blink) works only on Linux endpoints, such as a Raspberry Pi.",
                    "error_key": "rmmErrIdentifyLinuxOnly"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error": "Remote execution must be enabled on this endpoint", "error_key": "v84ErrRemoteExecDisabled"}
    script = (
        f"DUR={dur}\n"
        "BLINKED=''\n"
        "for led in /sys/class/leds/ACT /sys/class/leds/led0 /sys/class/leds/PWR /sys/class/leds/status; do\n"
        "  if [ -w \"$led/trigger\" ]; then\n"
        "    ORIG=$(sed -n 's/.*\\[\\([^]]*\\)\\].*/\\1/p' \"$led/trigger\" 2>/dev/null)\n"
        "    if echo timer > \"$led/trigger\" 2>/dev/null; then\n"
        "      [ -w \"$led/delay_on\" ] && echo 150 > \"$led/delay_on\" 2>/dev/null\n"
        "      [ -w \"$led/delay_off\" ] && echo 150 > \"$led/delay_off\" 2>/dev/null\n"
        "      BLINKED=\"$BLINKED $(basename \"$led\")\"\n"
        "      ( sleep \"$DUR\"; echo \"${ORIG:-none}\" > \"$led/trigger\" 2>/dev/null ) &\n"
        "    fi\n"
        "  fi\n"
        "done\n"
        "NIC=$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i==\"dev\"){print $(i+1); exit}}')\n"
        "if [ -n \"$NIC\" ] && command -v ethtool >/dev/null 2>&1; then\n"
        "  ethtool -p \"$NIC\" \"$DUR\" >/dev/null 2>&1 &\n"
        # Many drivers cannot blink the port light: ethtool then ends at once.
        "  sleep 1; kill -0 $! 2>/dev/null && BLINKED=\"$BLINKED nic:$NIC\"\n"
        "fi\n"
        "if [ -z \"$BLINKED\" ]; then echo 'No controllable chassis LED or ethtool NIC found on this host.'; exit 1; fi\n"
        "echo \"Identifying host for ${DUR}s via:$BLINKED\"\n"
        "wait\n"
    )
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell="bash",
        script_name=f"Identify Host ({dur}s LED blink)",
        timeout_sec=dur + 30,
        actor=actor,
        inject_sdk=False,
    )
    if res.get("ok"):
        _append_audit(data_dir, {"action": "rmm_identify_host", "agent_id": agent_id, "duration_sec": dur, "actor": actor})
    return res


# ---------------------------------------------------------------------------
# Phase 22.6: Live Streaming Output for Long RMM Commands
# ---------------------------------------------------------------------------
def append_command_chunk(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Append partial stdout/stderr from a still-running signed command (capped at 64 KB)."""
    cid = str(body.get("cmd_id") or "").strip()
    if not cid:
        return {"ok": False, "error": "cmd_id is required"}
    out_c = str(body.get("stdout_chunk") or "")
    err_c = str(body.get("stderr_chunk") or "")
    with _STATE_LOCK:
        st = _load_state(data_dir)
        cmd = (st.get("commands") or {}).get(cid)
        if not cmd or cmd.get("agent_id") != agent_id:
            return {"ok": False, "error_key": "v63ErrGone", "error": "Unknown command"}
        if cmd.get("status") in ("completed", "failed", "cancelled", "timed_out"):
            return {"ok": True, "ignored": True}
        cmd["status"] = "running"
        if out_c:
            cmd["stdout"] = (str(cmd.get("stdout") or "") + out_c)[-65536:]
        if err_c:
            cmd["stderr"] = (str(cmd.get("stderr") or "") + err_c)[-65536:]
        cmd["streamed_at"] = _now_iso()
        _save_state(data_dir, st)
    emit_rmm_event("command_chunk", {"cmd_id": cid, "agent_id": agent_id, "stdout_len": len(out_c), "stderr_len": len(err_c)})
    return {"ok": True, "cmd_id": cid}


# ---------------------------------------------------------------------------
# Phase 22.10: Lightweight File Integrity Monitor (FIM-Lite)
# ---------------------------------------------------------------------------
_DEFAULT_FIM_PATHS_POSIX = ["/etc/ssh/sshd_config", "/root/.ssh/authorized_keys", "/etc/hosts", "/etc/sudoers"]
_DEFAULT_FIM_PATHS_WIN = [r"C:\Windows\System32\drivers\etc\hosts"]


def _resolve_fim_paths_for_agent(st: dict[str, Any], agent_id: str, ag: dict[str, Any]) -> tuple[list[str], str]:
    """Resolve FIM watched file paths: endpoint override -> matching Asset Group(s) -> OS defaults."""
    own = [str(p).strip()[:260] for p in (ag.get("fim_paths") or []) if str(p).strip()][:20]
    if own:
        return own, "endpoint"
    grp_paths: list[str] = []
    seen: set[str] = set()
    for g in (st.get("asset_groups") or []):
        gp = g.get("fim_paths") or []
        if not gp:
            continue
        if agent_id in resolve_group_agent_ids(st, g):
            for p in gp:
                ps = str(p).strip()[:260]
                if ps and ps not in seen:
                    seen.add(ps)
                    grp_paths.append(ps)
                    if len(grp_paths) >= 20:
                        break
    if grp_paths:
        return grp_paths, "group"
    kind = os_kind(str(ag.get("os") or ""))
    return list(_DEFAULT_FIM_PATHS_WIN if kind == "windows" else _DEFAULT_FIM_PATHS_POSIX), "default"


def save_fim_paths(
    data_dir: Path,
    agent_id: str = "",
    paths: list[str] | None = None,
    actor: str = "admin",
    group_id: str = "",
) -> dict[str, Any]:
    """Persist custom FIM-Lite watched file paths on an endpoint or Asset Group (empty resets to inherited/defaults)."""
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if group_id:
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == group_id), None)
            if not grp:
                return {"ok": False, "error_key": "v90ErrGroupGone", "error": "Unknown asset group"}
            if clean_paths:
                grp["fim_paths"] = clean_paths
            else:
                grp.pop("fim_paths", None)
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "rmm_fim_group_paths_saved", "group_id": group_id, "count": len(clean_paths), "actor": actor})
            return {"ok": True, "group_id": group_id, "paths": clean_paths}
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if clean_paths:
            ag["fim_paths"] = clean_paths
        else:
            ag.pop("fim_paths", None)
        eff, src = _resolve_fim_paths_for_agent(st, agent_id, ag)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_paths_saved", "agent_id": agent_id, "count": len(clean_paths), "actor": actor})
    return {"ok": True, "paths": eff, "source": src}


def run_fim_check(data_dir: Path, agent_id: str, paths: list[str] | None = None, actor: str = "admin", background: bool = False) -> dict[str, Any]:
    """Dispatch a signed FIM-Lite check hashing watched config files and reporting via report_fim."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "v84ErrRemoteExecDisabled", "error": "Remote execution must be enabled on this endpoint"}
        kind = os_kind(str(ag.get("os") or ""))
        resolved_paths, _ = _resolve_fim_paths_for_agent(st, agent_id, ag)
    clean_paths = [str(p).strip()[:260] for p in (paths or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20]
    if not clean_paths:
        clean_paths = resolved_paths
    from lannoc_rmm_file_integrity import build_check_script
    shell, script = build_check_script(kind, clean_paths)
    return dispatch_signed_command(
        data_dir,
        agent_id,
        script,
        shell=shell,
        script_name="FIM-Lite Integrity Check",
        timeout_sec=60,
        actor=actor,
        inject_sdk=True,
        background=background,
    )


def accept_fim_baseline(data_dir: Path, agent_id: str, path: str = "", actor: str = "admin") -> dict[str, Any]:
    """Accept current FIM drift event(s) as the new trusted baseline."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown agent"}
        from lannoc_rmm_file_integrity import accept
        accepted = accept(data_dir, ag, path)
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_fim_baseline_accepted", "agent_id": agent_id, "path": path or "all", "count": accepted, "actor": actor})
    return {"ok": True, "accepted": accepted}


# ---------------------------------------------------------------------------
# Phase 23.2: End-User Self-Service Tray Support Requests
# ---------------------------------------------------------------------------
SUPPORT_WINDOW_SEC = 600
SUPPORT_MAX_PER_AGENT = 5
SUPPORT_MAX_ALL = 40


def handle_support_request(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Receive an end-user 'Request Remote Support' submission from the Windows/macOS tray icon."""
    aid = str(body.get("agent_id") or "").strip()
    hostname = str(body.get("hostname") or "").strip()[:120]
    user = str(body.get("user") or "").strip()[:80]
    message = str(body.get("message") or "User requested remote support").strip()[:500]
    if not aid and not hostname:
        return {"ok": False, "error": "agent_id or hostname is required"}
    now_iso = _now_iso()
    matched_id = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents = st.get("agents") or {}
        ag = agents.get(aid) if aid else None
        if not ag and hostname:
            # A computer enrolled again is in the list twice: the one that checked in last.
            same = [a for a in agents.values() if isinstance(a, dict) and not a.get("revoked") and str(a.get("hostname") or "").lower() == hostname.lower()]
            ag = max(same, key=lambda a: float(a.get("last_seen_ts") or 0), default=None)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown endpoint"}
        matched_id = str(ag.get("agent_id") or "")
        # Anybody who can reach the server may send these, and each makes an alert and perhaps a helpdesk ticket.
        now = time.time()
        recent = [r for r in st.get("support_requests") or [] if _age_sec(r.get("ts"), now) < SUPPORT_WINDOW_SEC]
        if len(recent) >= SUPPORT_MAX_ALL or sum(r.get("agent_id") == matched_id for r in recent) >= SUPPORT_MAX_PER_AGENT:
            return {"ok": False, "too_many": True, "error_key": "authTooManyAttempts", "error_params": {"s": SUPPORT_WINDOW_SEC},
                    "error": "Too many support requests. Try again later."}
        req_id = "sup_" + secrets.token_hex(4)
        alerts = ag.setdefault("alerts", [])
        alerts.append({
            "id": req_id,
            "title": f"Support Request from {user or hostname or matched_id}"[:140],
            "message": message,
            # The message is the end user's own text, so only the title is translated.
            **_alert_i18n("v83AlertSupportTitle", {"who": str(user or hostname or matched_id)[:120]}),
            "severity": "warn",
            "ts": now_iso,
        })
        ag["alerts"] = alerts[-40:]
        _psa_alert_ticket(data_dir, ag, alerts[-1]["title"], "warn", alerts[-1])
        reqs = st.setdefault("support_requests", [])
        reqs.append({
            "id": req_id,
            "agent_id": matched_id,
            "hostname": str(ag.get("hostname") or hostname),
            "user": user,
            "message": message,
            "ts": now_iso,
        })
        st["support_requests"] = reqs[-100:]
        _save_state(data_dir, st)
    _append_audit(data_dir, {"action": "rmm_support_request", "agent_id": matched_id, "user": user, "message": message[:160]})
    return {"ok": True, "request_id": req_id}


# ---------------------------------------------------------------------------
# Phase 23.3: Predictive "Days Until Disk Full" Forecast (record_disk_trend_and_forecast) moved to lannoc_rmm_intel.py (Phase 24.4).


# ---------------------------------------------------------------------------
# Phase 23.6: Monitor -> Auto-Remediate Script Chaining
# ---------------------------------------------------------------------------
def _maybe_auto_remediate(data_dir: Path, agent_id: str, cmd: dict[str, Any], exit_code: int) -> dict[str, Any] | None:
    """When a monitored script exits non-zero or emits LANNOC_STATUS:DRIFT/FAIL, dispatch its paired remediation script."""
    rem_id = str(cmd.get("remediation_script_id") or "").strip()
    if not rem_id or cmd.get("is_remediation"):
        return None
    out_txt = str(cmd.get("stdout") or "")
    needs_fix = (exit_code != 0) or ("LANNOC_STATUS:DRIFT" in out_txt) or ("LANNOC_STATUS:FAIL" in out_txt)
    if not needs_fix:
        return None
    now_ts = time.time()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return None
        cd_map = ag.setdefault("remediation_cooldowns", {})
        if (now_ts - float(cd_map.get(rem_id) or 0)) < 900.0:
            return None
        scripts = list(BUILTIN_RMM_SCRIPTS) + list(st.get("custom_scripts") or [])
        rem_scr = next((s for s in scripts if str(s.get("id") or "") == rem_id), None)
        if not rem_scr:
            return None
        cd_map[rem_id] = now_ts
        _save_state(data_dir, st)
    disp = dispatch_signed_command(
        data_dir,
        agent_id,
        str(rem_scr.get("script") or ""),
        shell=str(rem_scr.get("shell") or "bash"),
        script_name=f"[Auto-Remediate] {rem_scr.get('name') or rem_id}",
        timeout_sec=300,
        actor="auto-remediate",
        inject_sdk=True,
    )
    if disp.get("ok") and disp.get("command", {}).get("cmd_id"):
        with _STATE_LOCK:
            st2 = _load_state(data_dir)
            c2 = (st2.get("commands") or {}).get(disp["command"]["cmd_id"])
            if c2:
                c2["is_remediation"] = True
                c2["triggered_by_cmd_id"] = str(cmd.get("cmd_id") or "")
                _save_state(data_dir, st2)
        _append_audit(data_dir, {
            "action": "rmm_auto_remediation_triggered",
            "agent_id": agent_id,
            "source_cmd_id": str(cmd.get("cmd_id") or ""),
            "remediation_script_id": rem_id,
        })
    return disp


# ---------------------------------------------------------------------------
# Phase 23.10: Scheduled Weekly Warranty Refresh & Expiry Digest
# ---------------------------------------------------------------------------
def get_warranty_expiry_digest(data_dir: Path, within_days: int = 90, only_agents: set[str] | None = None) -> dict[str, Any]:
    """Return expired and expiring-soon hardware warranties across all active RMM endpoints (only_agents: of these)."""
    today = datetime.date.today()
    expired: list[dict[str, Any]] = []
    expiring_soon: list[dict[str, Any]] = []
    tracked = 0
    for ag in (list_rmm_agents(data_dir).get("agents") or []):
        if ag.get("revoked") or (only_agents is not None and str(ag.get("agent_id") or "") not in only_agents):
            continue
        w = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else None
        w_end = str((w or {}).get("warranty_end") or "").strip()[:10]
        if not w_end or not re.match(r"^\d{4}-\d{2}-\d{2}$", w_end):
            continue
        tracked += 1
        try:
            d_end = datetime.date.fromisoformat(w_end)
            days_left = (d_end - today).days
        except Exception:
            continue
        item = {
            "agent_id": str(ag.get("agent_id") or ""),
            "hostname": str(ag.get("hostname") or ""),
            "manufacturer": str(ag.get("manufacturer") or (w or {}).get("vendor") or ""),
            "model": str(ag.get("model") or ""),
            "serial": str(ag.get("serial") or ""),
            "warranty_end": w_end,
            "days_left": days_left,
            "customer_name": str(ag.get("customer_name") or ""),
        }
        if days_left < 0:
            expired.append(item)
        elif days_left <= within_days:
            expiring_soon.append(item)
    expired.sort(key=lambda x: x["days_left"])
    expiring_soon.sort(key=lambda x: x["days_left"])
    return {
        "ok": True,
        "within_days": within_days,
        "total_tracked": tracked,
        "expired": expired,
        "expiring_soon": expiring_soon,
        "generated_at": _now_iso(),
    }


def tick_weekly_warranty_refresh(data_dir: Path, max_per_tick: int = 10) -> int:
    """Looks up the warranties that end within 90 days or are unknown, each endpoint once per 7 days and a few per call."""
    now = time.time()
    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents: list[dict[str, Any]] = []
        for a in (st.get("agents") or {}).values():
            if len(agents) < max_per_tick and isinstance(a, dict) and not a.get("revoked") and now - float(a.get("warranty_refresh_ts") or 0) >= 7 * 86400.0:
                a["warranty_refresh_ts"] = now
                agents.append(dict(a))
        if not agents:
            return 0
        _save_state(data_dir, st)
    today = datetime.date.today()
    refreshed = 0
    for ag in agents:
        ser = str(ag.get("serial_number") or ag.get("serial") or "").strip()
        mfg = str(ag.get("manufacturer") or "").strip()
        if not ser or not mfg:
            continue
        w = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else {}
        w_end = str(w.get("warranty_end") or "").strip()[:10]
        due = not w_end
        if w_end and re.match(r"^\d{4}-\d{2}-\d{2}$", w_end):
            try:
                if (datetime.date.fromisoformat(w_end) - today).days <= 90:
                    due = True
            except Exception:
                pass
        if not due:
            continue
        try:
            from lannoc_hardware_warranty import lookup_hardware_warranty
            aid = str(ag.get("agent_id") or "")
            res = lookup_hardware_warranty(data_dir, "auto", ser, device_id=aid, hostname=str(ag.get("hostname") or ""), manufacturer=mfg)
            if res.get("ok"):
                sync_agent_warranty(data_dir, aid, res["item"])
                refreshed += 1
        except Exception:
            pass
    return refreshed


# ---------------------------------------------------------------------------
# Phase 24.5: Server-Sent Events (SSE) Live Event Bus for RMM Telemetry & Commands
# ---------------------------------------------------------------------------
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
