"""Step-Up confirmation: the policy, and the passkeys and YubiKeys that can confirm (WebAuthn, checked in z9_webauthn.py)."""
from __future__ import annotations

import base64
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from z9_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from z9_rmm_endpoint_tools import _audit

_LOCK = threading.Lock()

# What an administrator may let run without a fresh confirmation. Exact routes on purpose: whatever is not listed here
# always asks (Remote Desktop, terminal, files, recovery keys, accounts, restarts, bundles, the step-up settings ...).
STEPUP_ACTIONS: dict[str, frozenset[str]] = {
    "rmm_commands": frozenset({
        "/api/security/cis-benchmark/fix-safe",
        "/api/security/cis-benchmark/scan",
        "/api/v56/noc/quick-jobs/create",
        "/api/v56/rmm-agent/apps/uninstall",
        "/api/v56/rmm-agent/bulk-action",  # a restart asks anyway
        "/api/v56/rmm-agent/dispatch",
        "/api/v56/rmm-agent/dispatch-target",
        "/api/v56/rmm-agent/onboarding/save",
        "/api/v56/rmm-agent/schedules/run-now",
        "/api/v56/rmm-agent/schedules/save",
        "/api/v59/software/deploy",
        "/api/v62/app-patching/run",
        "/api/v63/golden-templates/remediate",
        "/api/v82/comstore/install",
        "/api/v82/comstore/policies/delete",
        "/api/v82/comstore/policies/enforce",
        "/api/v82/comstore/policies/save",
        "/api/v82/patch-enterprise/auto-install",
        "/api/v82/patch-enterprise/evaluate-now",
    }),
    "secrets_and_laps": frozenset({
        "/api/v60/wiki/reveal",
        "/api/v62/ca/export-key",
        "/api/v62/ca/import-key",
        "/api/v62/ca/init",
        "/api/v62/ca/issue",
        "/api/v62/ca/revoke",
        "/api/v86/laps/reveal",
        "/api/v86/laps/rotate",
    }),
    "dns_and_certs": frozenset({"/api/v87/dns/acme/renew", "/api/v87/dns/push"}),
    "switch_and_power": frozenset({"/api/v52/switch/port-action"}),
    "backups_and_restore": frozenset({"/api/backups/offsite-restore"}),
}


def routes_without_stepup(data_dir: Path) -> list[str]:
    """The routes whose group is switched off: they run without a fresh confirmation."""
    actions = get_stepup_policy(data_dir)["policy"]["actions"]
    return sorted(path for group, paths in STEPUP_ACTIONS.items() if not actions[group] for path in paths)


def _stepup_path(data_dir: Path) -> Path:
    return data_dir / "security_stepup_v60.json"


def get_stepup_policy(data_dir: Path) -> dict[str, Any]:
    """Which methods (PIN, SSO, passkey) can confirm, and which action groups ask for confirmation."""
    cfg = _read_json(_stepup_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    keys = cfg.get("passkeys") if isinstance(cfg.get("passkeys"), list) else []
    raw_actions = cfg.get("actions") if isinstance(cfg.get("actions"), dict) else {}
    actions = {k: (raw_actions.get(k, True) is not False) for k in STEPUP_ACTIONS}
    return {"ok": True, "policy": {
        "allow_pin": cfg.get("allow_pin", True) is not False,
        "allow_sso": cfg.get("allow_sso", True) is not False,
        "allow_passkey": cfg.get("allow_passkey", True) is not False,
        "actions": actions,
        "passkeys": keys,
        **({"updated_at": cfg["updated_at"]} if cfg.get("updated_at") else {}),
    }}


def save_stepup_policy(
    data_dir: Path,
    payload: dict[str, Any],
    actor: str = "admin",
    available_methods: dict[str, bool] | None = None,
) -> dict[str, Any]:
    with _LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        for mk in ("allow_pin", "allow_sso", "allow_passkey"):
            if mk in payload:
                cur[mk] = payload[mk] is True
        if isinstance(payload.get("actions"), dict):
            acts = dict(cur["actions"])
            for k in STEPUP_ACTIONS:
                if k in payload["actions"]:
                    acts[k] = payload["actions"][k] is True
            cur["actions"] = acts
        if not (cur["allow_pin"] or cur["allow_sso"] or cur["allow_passkey"]):
            return {"ok": False, "error": "At least one Step-Up confirmation method must stay enabled."}
        if isinstance(available_methods, dict):
            usable = (
                (cur["allow_pin"] and bool(available_methods.get("pin")))
                or (cur["allow_sso"] and bool(available_methods.get("sso")))
                or (cur["allow_passkey"] and bool(available_methods.get("passkey")))
            )
            if any(available_methods.values()) and not usable:
                return {"ok": False, "error": "Cannot disable all configured Step-Up methods (would lock out confirmations)."}
        cur["updated_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), cur)
    _audit(data_dir, "stepup_policy_save", actor=actor,
           detail=f"pin={cur['allow_pin']} sso={cur['allow_sso']} passkey={cur['allow_passkey']} actions={cur['actions']}")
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
    from z9_webauthn import WebAuthnError, verify_registration

    rp = str(rp_id or "").strip().lower()
    if not rp or not str(credential_id or "").strip():
        return {"ok": False, "error": "credential_id is required", "error_key": "stepUpSetPkErrRegister"}
    try:
        reg = verify_registration(attestation_object, client_data_json, credential_id, rp)
    except WebAuthnError as exc:
        return {"ok": False, "error": f"The passkey registration could not be verified ({exc}).", "error_key": "stepUpSetPkErrRegister"}
    if not _consume_webauthn_challenge(reg["challenge"], "create"):
        return {"ok": False, "error": "The passkey registration could not be verified (challenge missing, expired or already used).",
                "error_key": "stepUpSetPkErrRegister"}
    cid = reg["credential_id"]
    with _LOCK:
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
    _audit(data_dir, "passkey_registered", actor=user, detail=f"{rec['label']} ({rec['id']})")
    return {"ok": True, "passkey": rec}


def delete_passkey(data_dir: Path, passkey_id: str, actor: str = "admin") -> dict[str, Any]:
    with _LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        before = len(cur.get("passkeys") or [])
        cur["passkeys"] = [p for p in (cur.get("passkeys") or []) if isinstance(p, dict) and p.get("id") != passkey_id]
        _write_json(_stepup_path(data_dir), cur)
    _audit(data_dir, "passkey_deleted", actor=actor, detail=passkey_id)
    return {"ok": True, "deleted": len(cur["passkeys"]) < before}


_WEBAUTHN_CHALLENGES: dict[str, dict[str, Any]] = {}


def hand_over(data_dir: Path, old: str, new: str) -> None:
    """The passkeys that old registered belong to new."""
    with _LOCK:
        cur = get_stepup_policy(data_dir)["policy"]
        if any(p.get("user") == old for p in cur["passkeys"]):
            cur["passkeys"] = [{**p, "user": new} if p.get("user") == old else p for p in cur["passkeys"]]
            _write_json(_stepup_path(data_dir), cur)


def _b64url_decode(s: str) -> bytes:
    raw = str(s or "").strip()
    pad = "=" * ((4 - len(raw) % 4) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def create_webauthn_challenge(purpose: str = "create") -> dict[str, Any]:
    """Single-use challenge for registering ("create") or using ("get") a passkey; valid for 2 minutes."""
    ch = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")
    now = time.time()
    with _LOCK:
        for k in [k for k, v in _WEBAUTHN_CHALLENGES.items() if now > float(v.get("exp") or 0)]:
            _WEBAUTHN_CHALLENGES.pop(k, None)
        if len(_WEBAUTHN_CHALLENGES) > 500:  # unused challenges from a busy or abusive client
            _WEBAUTHN_CHALLENGES.pop(next(iter(_WEBAUTHN_CHALLENGES)), None)
        _WEBAUTHN_CHALLENGES[ch] = {"exp": now + 120.0, "purpose": purpose}
    return {"ok": True, "challenge": ch, "expires_in_sec": 120}


def _consume_webauthn_challenge(ch: str, purpose: str) -> bool:
    with _LOCK:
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
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "stepUpSetPkErrDisabled"}
    rp = str(rp_id or "").strip().lower()
    pks = _usable_passkeys(pol, rp)
    if not pks:
        return {"ok": False, "error": f"No passkey or YubiKey is registered for {rp}. Register one under Settings -> Security.",
                "error_key": "stepUpSetPkErrNoneForHost", "error_params": {"host": rp}}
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
    from z9_webauthn import WebAuthnError, verify_assertion

    fail = {"ok": False, "error": "The passkey or YubiKey signature could not be verified.", "error_key": "stepUpSetPkErrVerify"}
    cid = str(payload.get("credential_id") or payload.get("id") or "").strip()
    cd_raw = str(payload.get("client_data_json") or payload.get("clientDataJSON") or "").strip()
    ad_raw = str(payload.get("authenticator_data") or payload.get("authenticatorData") or "").strip()
    sig_raw = str(payload.get("signature") or "").strip()
    if not (cid and cd_raw and ad_raw and sig_raw):
        return fail
    pol = get_stepup_policy(data_dir)["policy"]
    if not pol.get("allow_passkey", True):
        return {"ok": False, "error": "Passkey / YubiKey step-up is disabled in Step-Up policy.", "error_key": "stepUpSetPkErrDisabled"}
    matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
    if not matched:
        return fail
    if not isinstance(matched.get("public_key"), dict):
        return {"ok": False, "error": "This passkey was registered before Z9 stored its public key. Remove it and register it again.",
                "error_key": "stepUpSetPkErrReRegister"}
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

    with _LOCK:
        pol = get_stepup_policy(data_dir)["policy"]
        matched = next((p for p in (pol.get("passkeys") or []) if isinstance(p, dict) and str(p.get("credential_id") or "") == cid), None)
        if not matched:
            return fail
        prev_cnt = int(matched.get("sign_count") or 0)
        if (sign_count or prev_cnt) and sign_count <= prev_cnt:
            return {"ok": False, "error": "Passkey signCount did not advance (possible cloned authenticator)", "error_key": "stepUpSetPkErrVerify"}
        matched["sign_count"] = sign_count
        matched["last_used_at"] = _now_iso()
        _write_json(_stepup_path(data_dir), pol)

    _audit(data_dir, "stepup_passkey_verified", actor=str(matched.get("user") or "admin"), detail=f"{matched.get('label')} ({matched.get('id')})")
    return {
        "ok": True,
        "passkey_id": matched.get("id"),
        "label": matched.get("label"),
        "user": matched.get("user") or "admin",
        "sign_count": sign_count,
    }


def _route_policy(req: Any) -> None:
    req.send(200, get_stepup_policy(req.data_dir))


def _route_challenge(req: Any) -> None:
    req.send(200, create_webauthn_challenge("create"))


def _confirmed(req: Any, body: dict[str, Any]) -> str:
    """Who is acting, after a Step-Up; "" after answering 403. Without it a session left open could add its own passkey,
    and Step-Up would protect nothing any more. The first passkey needs none while no PIN or SSO is set up."""
    ok, step_up = req.require_step_up(body, "Confirm with your PIN or password, a passkey or single sign-on, and try again.", "commonStepUpNeeded")
    return req.actor(step_up) if ok else ""


def _route_policy_save(req: Any) -> None:
    from business_mode import accounts_on
    body = req.body()
    if who := _confirmed(req, body):
        avail = {
            "pin": bool(req.service("is_pin_enabled")) or accounts_on(req.settings()),
            "sso": bool(req.service("oidc_enabled")),
            "passkey": bool(get_stepup_policy(req.data_dir)["policy"].get("passkeys")),
        }
        req.send_result(save_stepup_policy(req.data_dir, body, actor=who, available_methods=avail))


def _route_register(req: Any) -> None:
    body = req.body()
    if who := _confirmed(req, body):
        req.send_result(register_passkey(
            req.data_dir,
            str(body.get("label") or "Passkey"),
            str(body.get("attestation_object") or ""),
            str(body.get("client_data_json") or ""),
            str(body.get("credential_id") or ""),
            # The RP ID is this server's host name as the browser reached it, never a value from the body.
            rp_id=str(urllib.parse.urlsplit("//" + str(req.headers.get("Host") or "").strip()).hostname or ""),
            user=who,
        ))


def _route_delete(req: Any) -> None:
    body = req.body()
    if who := _confirmed(req, body):
        req.send_result(delete_passkey(req.data_dir, str(body.get("id") or ""), actor=who))


ROUTES = [
    ("GET", "/api/v60/stepup/policy",            _route_policy, None),
    ("POST", "/api/v60/stepup/policy",            _route_policy_save, None),
    ("GET", "/api/v60/stepup/challenge",         _route_challenge, None),
    ("POST", "/api/v60/stepup/passkeys/register", _route_register, None),
    ("POST", "/api/v60/stepup/passkeys/delete",   _route_delete, None),
]
