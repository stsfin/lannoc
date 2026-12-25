"""Registration of an endpoint: an agent trades its enrollment token for its own token and signing key."""
from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_rmm_inventory import collect_agent_inventory_and_health
from lannoc_rmm_onboarding import run_onboarding_automations_for_agent
from lannoc_rmm_signing import _server_ed25519_pubkey
from lannoc_rmm_store import _append_audit, _load_state, _now_iso, _save_state, _sha256_hex, _STATE_LOCK, os_kind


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
