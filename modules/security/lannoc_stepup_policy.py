"""Customer self-service portal and SSO/OIDC/SAML + WebAuthn hardware passkeys.
Extracted from modules/rmm/lannoc_rmm_features.py.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import html as _html
import html as html_lib
import ipaddress
import json
import math
import re
import secrets
import socket
import sys as _sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"



# ============================================================================
# LAN NOC v6.0 — Phase 19.13 to 19.24 Backend Features (Zero External Dependencies).
#   Implements:
#   - 19.13 Customer-Facing Self-Service Portal (/portal/<slug>) + Hybrid Ticket & ITIL Change-Request Submit
#   - 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + Configurable RMM Destructive-Task Step-Up Policy
#   - 19.15 Hardware Warranty & Lifecycle Tracker (Dell / HP / Lenovo Serial Lookup + Manual Entry in RMM)
#   - 19.16 Runbook & Knowledge Base Wiki Linked to Devices & Customers
#   - 19.17 Automated Firewall & Port-Exposure Drift Audit
#   - 19.18 Time-Machine Topology Diff & Historical Replay Snapshots
#   - 19.19 Physical Cable & Patch-Panel Labeling + Inline SVG QR Code Generator
#   - 19.20 Interactive Floorplan Wall-Drawing & Real RF Propagation Attenuation Sim
#   - 19.21 Natural-Language Search & "Ask My Network" Bar (with Explicit Language-Support Notice)
#   - 19.22 Mobile Push Notifications (ntfy / Gotify / Web Push PWA) + Approval Gate Actions
#   - 19.23 Broadcast / Multicast Packet Storm Detection & Approval-Gated Port Isolation Hook
#   - 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Integration
# ============================================================================

_PORTAL_LOCK = threading.Lock()


def _audit_portal(data_dir: Path, action: str, actor: str = "admin", detail: str = "") -> None:
    try:
        p = data_dir / "rmm_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": _now_iso(), "action": action, "actor": actor, "detail": detail}, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# 19.13 Customer-Facing Self-Service Portal + Hybrid Ticket & ITIL Link
# ---------------------------------------------------------------------------

def _portals_path(data_dir: Path) -> Path:
    return data_dir / "customer_portals.json"


def _hash_pw(raw: str) -> str:
    salt = secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt.encode("ascii"), 120_000).hex()
    return f"pbkdf2${salt}${dk}"


def _verify_pw(raw: str, stored: str) -> bool:
    if not stored:
        return True
    parts = stored.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), parts[1].encode("ascii"), 120_000).hex()
    return secrets.compare_digest(dk, parts[2])


def list_customer_portals(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    safe = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        item = {k: v for k, v in r.items() if k != "password_hash"}
        item["has_password"] = bool(r.get("password_hash"))
        safe.append(item)
    return {"ok": True, "portals": safe}


def save_customer_portal(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    slug = re.sub(r"[^a-z0-9-]+", "-", str(payload.get("slug") or payload.get("customer_name") or "").strip().lower()).strip("-")
    if not slug:
        return {"ok": False, "error": "Portal slug is required"}
    with _PORTAL_LOCK:
        rows = _read_json(_portals_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), {})
        pw_raw = str(payload.get("password") or "")
        pw_hash = _hash_pw(pw_raw) if (pw_raw and pw_raw != "__KEEP__") else str(prev.get("password_hash") or "")
        rec = {
            "slug": slug,
            "customer_id": str(payload.get("customer_id") or prev.get("customer_id") or "").strip(),
            "brand_name": str(payload.get("brand_name") or payload.get("customer_name") or slug).strip(),
            "brand_color": str(payload.get("brand_color") or "#38bdf8").strip(),
            "enabled": bool(payload.get("enabled", True)),
            "allow_ticket_submit": bool(payload.get("allow_ticket_submit", True)),
            "password_hash": pw_hash,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("slug") != slug]
        rows.append(rec)
        _write_json(_portals_path(data_dir), rows)
    safe = {k: v for k, v in rec.items() if k != "password_hash"}
    safe["has_password"] = bool(rec["password_hash"])
    return {"ok": True, "portal": safe}


def get_customer_portal_data(data_dir: Path, slug: str, password: str = "") -> dict[str, Any]:
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled"):
        return {"ok": False, "error": "Customer portal not found or disabled"}
    if rec.get("password_hash") and not _verify_pw(password, rec["password_hash"]):
        return {"ok": False, "auth_required": True, "error": "Portal password required"}

    cid = str(rec.get("customer_id") or "")
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    all_agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []
    scoped_agents = [
        {
            "agent_id": a.get("agent_id"),
            "hostname": a.get("hostname"),
            "os": a.get("os"),
            "online": bool(a.get("online")),
            "pending_updates": len(a.get("available_updates") or []),
            "bitlocker_active": a.get("bitlocker_active"),
            "av_active": a.get("av_active"),
        }
        for a in all_agents
        if isinstance(a, dict) and (not cid or str(a.get("customer_id") or "") == cid)
    ]
    total_a = len(scoped_agents)
    up_to_date = sum(1 for a in scoped_agents if (a.get("pending_updates") or 0) == 0)
    patch_pct = round((up_to_date / total_a) * 100.0, 1) if total_a else 100.0
    online_a = sum(1 for a in scoped_agents if a.get("online"))
    uptime_pct = round((online_a / total_a) * 100.0, 1) if total_a else 100.0

    tickets_raw = _read_json(data_dir / "tickets_v57.json", [])
    scoped_tickets = [
        t for t in (tickets_raw if isinstance(tickets_raw, list) else [])
        if isinstance(t, dict) and (not cid or str(t.get("customer_id") or "") == cid or str(t.get("portal_slug") or "") == slug)
    ]
    return {
        "ok": True,
        "portal": {"slug": slug, "brand_name": rec["brand_name"], "brand_color": rec["brand_color"], "allow_ticket_submit": rec["allow_ticket_submit"]},
        "summary": {"asset_count": total_a, "online_count": online_a, "uptime_pct": uptime_pct, "patch_compliance_pct": patch_pct},
        "assets": scoped_agents,
        "tickets": list(reversed(scoped_tickets[-50:])),
    }


def submit_portal_ticket_hybrid(
    data_dir: Path,
    saved_settings: dict[str, Any],
    slug: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Hybrid ticket submit: forwards to external PSA when configured, and always tracks in Ticketing Lite (plus optional ITIL change-request link)."""
    rows = _read_json(_portals_path(data_dir), [])
    rec = next((r for r in rows if isinstance(r, dict) and r.get("slug") == slug), None)
    if not rec or not rec.get("enabled") or not rec.get("allow_ticket_submit"):
        return {"ok": False, "error": "Ticket submission is disabled for this portal"}
    subj = str(payload.get("subject") or "").strip()
    desc = str(payload.get("description") or "").strip()
    if not subj:
        return {"ok": False, "error": "Ticket subject is required"}
    prio = str(payload.get("priority") or "medium").strip().lower()
    kind = str(payload.get("kind") or "incident").strip().lower()  # incident | change_request

    lite_res = None
    try:
        from lannoc_msp import create_ticket as _create_lite  # type: ignore
        lite_res = _create_lite(data_dir, {
            "subject": f"[{rec['brand_name']}] {subj}",
            "description": desc,
            "priority": prio,
            "customer_id": rec.get("customer_id") or "",
            "portal_slug": slug,
            "kind": kind,
            "source": "customer_portal",
        })
    except Exception:
        pass

    psa_res = None
    try:
        from lannoc_msp import create_psa_ticket as _create_psa  # type: ignore
        if (saved_settings.get("helpdesk") or {}).get("enabled") or (saved_settings.get("psa") or {}).get("enabled"):
            psa_res = _create_psa(saved_settings, data_dir, f"[{rec['brand_name']}] {subj}", desc, priority=prio, source="customer_portal")
    except Exception:
        pass

    return {
        "ok": True,
        "routed": "hybrid_psa_and_lite" if psa_res else "ticketing_lite",
        "ticket": (lite_res or {}).get("ticket") or (psa_res or {}).get("ticket") or {"subject": subj, "priority": prio},
        "psa_synced": bool(psa_res and psa_res.get("ok")),
    }


# ---------------------------------------------------------------------------
# 19.14 SSO / OIDC / SAML 2.0 + Hardware Passkeys (WebAuthn / YubiKey) + RMM Step-Up Policy
# ---------------------------------------------------------------------------

DEFAULT_STEPUP_ACTIONS = [
    "remote_desktop",
    "pty_terminal",
    "script_exec",
    "usb_disable_all",
    "uninstall_agent",
    "filevault_reveal",
    "bitlocker_reveal",
    "mdm_wipe",
]


def _stepup_path(data_dir: Path) -> Path:
    return data_dir / "security_stepup_v60.json"


def get_stepup_policy(data_dir: Path) -> dict[str, Any]:
    cfg = _read_json(_stepup_path(data_dir), {
        "allow_pin": True,
        "allow_passkey": True,
        "allow_sso": True,
        "require_stepup_for": list(DEFAULT_STEPUP_ACTIONS),
        "sso_provider": "entra_id",
        "sso_protocol": "oidc",
        "sso_issuer_url": "",
        "sso_client_id": "",
        "saml_entity_id": "",
        "saml_sso_url": "",
        "passkeys": [],
    })
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("allow_pin", True)
    cfg.setdefault("allow_passkey", True)
    cfg.setdefault("allow_sso", True)
    cfg.setdefault("require_stepup_for", list(DEFAULT_STEPUP_ACTIONS))
    cfg.setdefault("passkeys", [])
    return {"ok": True, "policy": cfg}


def save_stepup_policy(data_dir: Path, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        for k in ("allow_pin", "allow_passkey", "allow_sso"):
            if k in payload:
                cur[k] = bool(payload[k])
        if not (cur["allow_pin"] or cur["allow_passkey"] or cur["allow_sso"]):
            return {"ok": False, "error": "At least one Step-Up confirmation method (PIN, Passkey/YubiKey, or SSO) must remain enabled."}
        if "require_stepup_for" in payload and isinstance(payload["require_stepup_for"], list):
            cur["require_stepup_for"] = [str(x).strip() for x in payload["require_stepup_for"] if str(x).strip()]
        for k in ("sso_provider", "sso_protocol", "sso_issuer_url", "sso_client_id", "saml_entity_id", "saml_sso_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        cur["updated_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "stepup_policy_save", actor=actor, detail=f"pin={cur['allow_pin']} passkey={cur['allow_passkey']} sso={cur['allow_sso']}")
    return {"ok": True, "policy": cur}


def register_passkey(
    data_dir: Path,
    label: str,
    attestation_object: str,
    client_data_json: str,
    credential_id: str,
    rp_id: str,
    user: str = "admin",
) -> dict[str, Any]:
    """Enroll a passkey / YubiKey from a navigator.credentials.create() result.

    The attestation is checked (challenge issued here, origin, RP ID hash, user presence) and the
    credential's public key is stored, so Step-Up can verify every later signature against it.
    """
    from lannoc_webauthn import WebAuthnError, verify_registration

    rp = str(rp_id or "").strip().lower()
    if not rp or not str(credential_id or "").strip():
        return {"ok": False, "error": "credential_id is required", "error_key": "v87PkErrRegister"}
    try:
        reg = verify_registration(attestation_object, client_data_json, credential_id, rp)
    except WebAuthnError as exc:
        return {"ok": False, "error": f"The passkey registration could not be verified ({exc}).", "error_key": "v87PkErrRegister"}
    if not _consume_webauthn_challenge(reg["challenge"], "create"):
        return {"ok": False, "error": "The passkey registration could not be verified (challenge missing, expired or already used).",
                "error_key": "v87PkErrRegister"}
    cid = reg["credential_id"]
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        pks = [p for p in (cur.get("passkeys") or []) if isinstance(p, dict) and p.get("credential_id") != cid]
        rec = {
            "id": "pk_" + secrets.token_hex(4),
            "label": str(label or "Hardware Passkey / YubiKey").strip()[:80],
            "credential_id": cid,
            "public_key": reg["public_key"],
            "rp_id": rp,
            "sign_count": int(reg["sign_count"]),
            "user": str(user or "admin"),
            "registered_at": _now_iso(),
        }
        pks.append(rec)
        cur["passkeys"] = pks
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "passkey_registered", actor=user, detail=f"{rec['label']} ({rec['id']})")
    return {"ok": True, "passkey": rec}


def delete_passkey(data_dir: Path, passkey_id: str, actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        before = len(cur.get("passkeys") or [])
        cur["passkeys"] = [p for p in (cur.get("passkeys") or []) if isinstance(p, dict) and p.get("id") != passkey_id]
        _write_json(_stepup_path(data_dir), cur)
    _audit_portal(data_dir, "passkey_deleted", actor=actor, detail=passkey_id)
    return {"ok": True, "deleted": len(cur["passkeys"]) < before}


_WEBAUTHN_CHALLENGES: dict[str, dict[str, Any]] = {}


def _b64url_decode(s: str) -> bytes:
    raw = str(s or "").strip()
    pad = "=" * ((4 - len(raw) % 4) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def create_webauthn_challenge(purpose: str = "create") -> dict[str, Any]:
    """Single-use challenge for registering ("create") or using ("get") a passkey; valid for 2 minutes."""
    ch = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    now = time.time()
    with _PORTAL_LOCK:
        for k in [k for k, v in _WEBAUTHN_CHALLENGES.items() if now > float(v.get("exp") or 0)]:
            _WEBAUTHN_CHALLENGES.pop(k, None)
        if len(_WEBAUTHN_CHALLENGES) > 500:  # unused challenges from a busy or abusive client
            _WEBAUTHN_CHALLENGES.pop(next(iter(_WEBAUTHN_CHALLENGES)), None)
        _WEBAUTHN_CHALLENGES[ch] = {"exp": now + 120.0, "purpose": purpose}
    return {"ok": True, "challenge": ch, "expires_in_sec": 120}


def _consume_webauthn_challenge(ch: str, purpose: str) -> bool:
    with _PORTAL_LOCK:
        rec = _WEBAUTHN_CHALLENGES.pop(str(ch or ""), None)
    return bool(rec) and rec.get("purpose") == purpose and time.time() <= float(rec.get("exp") or 0)


def _usable_passkeys(pol: dict[str, Any], rp_id: str = "") -> list[dict[str, Any]]:
    rp = str(rp_id or "").strip().lower()
    return [p for p in (pol.get("passkeys") or [])
            if isinstance(p, dict) and p.get("credential_id") and isinstance(p.get("public_key"), dict)
            and (not rp or p.get("rp_id") == rp)]


def passkey_stepup_available(data_dir: Path) -> bool:
    pol = get_stepup_policy(data_dir)["policy"]
    return bool(pol.get("allow_passkey", True) and _usable_passkeys(pol))


def issue_webauthn_stepup_challenge(data_dir: Path, rp_id: str = "") -> dict[str, Any]:
    """Issue a single-use WebAuthn step-up challenge and the passkeys registered for this host."""
    pol = get_stepup_policy(data_dir)["policy"]
    if not pol.get("allow_passkey", True):
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "v87PkErrDisabled"}
    rp = str(rp_id or "").strip().lower()
    pks = _usable_passkeys(pol, rp)
    if not pks:
        return {"ok": False, "error": f"No passkey or YubiKey is registered for {rp}. Register one under Settings -> Security.",
                "error_key": "v87PkErrNoneForHost", "error_params": {"host": rp}}
    ch_rec = create_webauthn_challenge("get")
    return {
        "ok": True,
        "challenge": ch_rec["challenge"],
        "expires_in_sec": ch_rec["expires_in_sec"],
        "rp_id": rp,
        "allow_credentials": [{"type": "public-key", "id": str(p["credential_id"])} for p in pks],
    }


def verify_webauthn_stepup_assertion(
    data_dir: Path,
    payload: dict[str, Any],
    expected_rp_id: str = "",
) -> dict[str, Any]:
    """Verify a WebAuthn assertion: single-use challenge, origin, RP ID hash, user presence,
    the signature against the enrolled public key, and a sign count that moves forward."""
    from lannoc_webauthn import WebAuthnError, verify_assertion

    fail = {"ok": False, "error": "The passkey or YubiKey signature could not be verified.", "error_key": "v87PkErrVerify"}
    cid = str(payload.get("credential_id") or payload.get("id") or "").strip()
    cd_raw = str(payload.get("client_data_json") or payload.get("clientDataJSON") or "").strip()
    ad_raw = str(payload.get("authenticator_data") or payload.get("authenticatorData") or "").strip()
    sig_raw = str(payload.get("signature") or "").strip()
    if not (cid and cd_raw and ad_raw and sig_raw):
        return fail
    pol = get_stepup_policy(data_dir)["policy"]
    if not pol.get("allow_passkey", True):
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "v87PkErrDisabled"}
    matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
    if not matched:
        return fail
    if not isinstance(matched.get("public_key"), dict):
        return {"ok": False, "error": "This passkey was registered before Z9 stored its public key. Remove it and register it again.",
                "error_key": "v87PkErrReRegister"}
    rp = str(matched.get("rp_id") or "")
    if expected_rp_id and expected_rp_id.strip().lower() != rp:
        return fail
    try:
        res = verify_assertion(matched["public_key"], rp, cd_raw, ad_raw, sig_raw)
    except WebAuthnError:
        return fail
    if not _consume_webauthn_challenge(res["challenge"], "get"):
        return fail
    sign_count = int(res["sign_count"])

    with _PORTAL_LOCK:
        pol = get_stepup_policy(data_dir)["policy"]
        matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
        if not matched:
            return fail
        prev_cnt = int(matched.get("sign_count") or 0)
        if (sign_count or prev_cnt) and sign_count <= prev_cnt:
            return {"ok": False, "error": "Passkey signCount did not advance (possible cloned authenticator)", "error_key": "v87PkErrVerify"}
        matched["sign_count"] = sign_count
        matched["last_used_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), pol)

    _audit_portal(data_dir, "stepup_passkey_verified", actor=str(matched.get("user") or "admin"), detail=f"{matched.get('label')} ({matched.get('id')})")
    return {
        "ok": True,
        "passkey_id": matched.get("id"),
        "label": matched.get("label"),
        "user": matched.get("user") or "admin",
        "sign_count": sign_count,
    }


