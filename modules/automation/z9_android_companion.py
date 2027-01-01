"""Z9 Android Companion App backend (/api/v64/android-companion/*).

Provides direct self-hosted alerts and Approve/Decline actions without any third-party push service:
  - QR-code pairing with server URL, the fingerprint of a certificate that phones don't trust by themselves, and a single-use 5-minute code
  - Per-device bearer tokens (stored only as SHA-256 hashes in android_companion_devices.json), revocable individually
  - Persistent Server-Sent Events (SSE) stream that sends what was missed in the last 15 minutes and ends when the device or its admin loses access
  - Approve/Decline actions for both automation flow approvals and step-up confirmations (same-actor check for step-up)
  - An account that is no administrator can pair a phone too. It confirms the sign-ins of that account ("signInOnly")
    and reads the map as far as the account may (z9_companion_scan.py)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import queue
import re
import secrets
import ssl
import socket
import threading
import time
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

from z9_common import KeyedError, make_ssl_ctx, no_permission, now_iso, read_json, same_secret, write_json
from z9_compliance_log import append_compliance_audit
from z9_p256_certs import p256_spki_sha256_b64

_LOCK = threading.RLock()
_PAIR_CODES: dict[str, dict[str, Any]] = {}
_SIGN_IN_CHALLENGES: dict[str, dict[str, Any]] = {}
_STREAMS: dict[str, list[queue.Queue[dict[str, Any] | None]]] = {}  # device_id -> list of active SSE queues
_RECENT_EVENTS: list[dict[str, Any]] = []  # rolling 15-minute replay buffer
_MAX_DEVICES = 50
_PAIR_TTL_SEC = 300
_REPLAY_TTL_SEC = 900
_STEP_UP_SEC = 120  # as long as a confirmation waits (z9_rmm_step_up.create_push_step_up)
_SIGN_IN_TTL_SEC = 120
_SIGN_IN_WINDOW_SEC = 600  # in this time an account's phone is asked _SIGN_IN_MAX times, and not again after a "no"
_SIGN_IN_MAX = 5
_SIGN_IN_ASKED: dict[str, list[float]] = {}
_SIGN_IN_PAUSED: dict[str, float] = {}  # account -> until when only the 6-digit code works


def _devices_path(data_dir: Path) -> Path:
    return Path(data_dir) / "android_companion_devices.json"


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()


def _load_devices(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_devices_path(data_dir), {"devices": []})
    arr = raw.get("devices") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
    return [d for d in (arr or []) if isinstance(d, dict) and d.get("id") and d.get("tokenHash")]


def _save_devices(data_dir: Path, devices: list[dict[str, Any]]) -> None:
    write_json(_devices_path(data_dir), {"devices": devices[:_MAX_DEVICES]})


def has_android_companions(data_dir: Path, actor: str | None = None, confirms_only: bool = False) -> bool:
    devs = _load_devices(data_dir)
    want = actor.lower() if actor is not None else None
    for d in devs:
        if d.get("signInOnly") or want is not None and str(d.get("actor") or "").lower() != want:
            continue
        if confirms_only and not d.get("confirms"):
            continue
        return True
    return False


def alert_owners(data_dir: Path) -> set[str]:
    return {str(d.get("actor") or "") for d in _load_devices(data_dir)}


def can_confirm_companion(data_dir: Path, actor: str) -> bool:
    return has_android_companions(data_dir, actor=actor, confirms_only=True)


def certificate_pin(server: tuple[str, int], host: str) -> str:
    """SHA-256 of the key (or the certificate) this server shows to who asks for host. "" when phones trust it by themselves.

    A trusted certificate is not pinned: Let's Encrypt gives a new one every few weeks, and every phone would refuse it.
    The key of the self-signed one stays the same when it is renewed, so the pin is of the key where it can be read."""
    def shake(ctx: ssl.SSLContext) -> bytes:
        with socket.create_connection(server, timeout=5) as raw, ctx.wrap_socket(raw, server_hostname=host) as tls:
            return tls.getpeercert(binary_form=True) or b""
    try:
        shake(make_ssl_ctx(False))
        return ""
    except (ssl.SSLError, ValueError):
        pass
    except OSError:
        return ""
    der = shake(make_ssl_ctx(True))
    key = p256_spki_sha256_b64(ssl.DER_cert_to_PEM_cert(der))  # "" for an imported certificate with another kind of key
    return base64.b64decode(key).hex() or hashlib.sha256(der).hexdigest()


def _instance_name(saved: dict[str, Any] | None) -> str:
    br = (saved or {}).get("branding") if isinstance(saved, dict) else None
    if isinstance(br, dict) and str(br.get("brandName") or "").strip():
        return str(br["brandName"]).strip()[:48]
    return "Z9 Control Center"


def _still_administrator(saved: dict[str, Any], actor: str) -> bool:
    if actor == "Admin PIN":  # a server from before accounts, until its PIN is deleted
        return bool((saved.get("security") or {}).get("pinHash"))
    from business_mode import account_may, accounts_on
    if not accounts_on(saved):
        return False
    return account_may(saved, actor, "settings:write")


def _still_allowed(saved: dict[str, Any], dev: dict[str, Any]) -> bool:
    """Whether the owner of this phone may still use it: an administrator, or for a sign-in phone an account that is switched on."""
    actor = str(dev.get("actor") or "")
    if not dev.get("signInOnly"):
        return _still_administrator(saved, actor)
    from business_mode import account_active, accounts_on
    if not accounts_on(saved):
        return False
    return account_active(saved, actor)


def start_pairing(
    data_dir: Path,
    saved: dict[str, Any],
    *,
    actor: str,
    base_url: str,
    confirms: bool = True,
    cert_sha256_override: str = "",
    sign_in_only: bool = False,
) -> dict[str, Any]:
    """Create a single-use 5-minute QR pairing payload containing server URL, TLS cert SHA-256 pin, and one-time code."""
    clean_url = str(base_url or "").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(clean_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return {"ok": False, "error": "A valid http:// or https:// server URL is required."}
    cert_pin = re.sub(r"[^0-9a-f]", "", str(cert_sha256_override or "").lower())
    if cert_pin and len(cert_pin) != 64:
        return {"ok": False, "error": "certSha256 must be a 64-character SHA-256 hex fingerprint."}
    code = "z9p_" + secrets.token_urlsafe(16)
    now = time.time()
    name = _instance_name(saved)
    with _LOCK:
        for k in [k for k, v in _PAIR_CODES.items() if float(v.get("exp", 0)) < now]:
            _PAIR_CODES.pop(k, None)
        _PAIR_CODES[code] = {
            "actor": str(actor),
            "confirms": bool(confirms) and not sign_in_only,
            "signInOnly": bool(sign_in_only),
            "url": clean_url,
            "name": name,
            "certSha256": cert_pin,
            "exp": now + _PAIR_TTL_SEC,
        }
    qr_obj = {"v": 1, "n": name, "u": clean_url, "p": cert_pin, "c": code}
    return {
        "ok": True,
        "code": code,
        "expiresInSec": _PAIR_TTL_SEC,
        "name": name,
        "url": clean_url,
        "certSha256": cert_pin,
        "qrPayload": json.dumps(qr_obj, separators=(",", ":"), ensure_ascii=False),
    }


def complete_pairing(data_dir: Path, saved: dict[str, Any], code: str, device_name: str = "") -> dict[str, Any]:
    """Consume a one-time pairing code and issue a dedicated revocable per-device bearer token."""
    raw_code = str(code or "").strip()
    now = time.time()
    with _LOCK:
        for k in [k for k, v in _PAIR_CODES.items() if float(v.get("exp", 0)) < now]:
            _PAIR_CODES.pop(k, None)
        rec = _PAIR_CODES.pop(raw_code, None)
        if not rec or float(rec.get("exp", 0)) < now:
            return {"ok": False, "error": "Pairing code is invalid or expired.", "_status": 403}
        devs = _load_devices(data_dir)
        if len(devs) >= _MAX_DEVICES:
            return {"ok": False, "error": f"Maximum number of paired Android devices ({_MAX_DEVICES}) reached.", "_status": 400}
        dev_id = "and_" + secrets.token_hex(6)
        raw_tok = "z9m_" + secrets.token_urlsafe(32)
        clean_name = str(device_name or "Android Phone").strip()[:80] or "Android Phone"
        entry = {
            "id": dev_id,
            "name": clean_name,
            "actor": rec["actor"],
            "confirms": bool(rec.get("confirms", False)),
            "tokenHash": _hash_token(raw_tok),
            "createdAt": now_iso(),
            "lastSeenAt": now_iso(),
        }
        if rec.get("signInOnly"):
            entry["signInOnly"] = True
        devs.append(entry)
        _save_devices(data_dir, devs)
    append_compliance_audit(data_dir, rec["actor"], "android_companion.pair", clean_name, details={"deviceId": dev_id, "confirms": entry["confirms"]})
    return {
        "ok": True,
        "deviceId": dev_id,
        "token": raw_tok,
        "instanceName": rec.get("name") or _instance_name(saved),
        "certSha256": rec.get("certSha256") or "",
        "confirms": entry["confirms"],
    }


def authenticate_device(data_dir: Path, saved: dict[str, Any], bearer_token: str) -> dict[str, Any] | None:
    """Validate a per-device bearer token and verify that who paired it may still use it."""
    tok = str(bearer_token or "").strip()
    if tok.lower().startswith("bearer "):
        tok = tok[7:].strip()
    if not tok.startswith("z9m_"):
        return None
    digest = _hash_token(tok)
    with _LOCK:
        devs = _load_devices(data_dir)
        dev = next((d for d in devs if hmac.compare_digest(str(d.get("tokenHash") or ""), digest)), None)
        if not dev:
            return None
        if not _still_allowed(saved, dev):
            return None
        dev["lastSeenAt"] = now_iso()
        _save_devices(data_dir, devs)
        return dict(dev)


def _may_listen(data_dir: Path, saved: dict[str, Any], device_id: str) -> bool:
    """Whether an open connection may go on: the device is still paired and its owner may still use it."""
    dev = next((d for d in _load_devices(data_dir) if str(d["id"]) == device_id), None)
    return bool(dev) and _still_allowed(saved, dev)


def _is_for(ev: dict[str, Any], dev: dict[str, Any]) -> bool:
    actor = str(ev.get("forActor") or "")
    if actor and actor.lower() != str(dev.get("actor") or "").lower():
        return False
    if "_for" in ev and dev.get("actor") not in ev["_for"]:
        return False
    if dev.get("signInOnly"):
        return bool(actor) and ev.get("kind") in ("sign_in", "alert") or ev.get("kind") == "alert" and "_for" in ev  # never what is for everybody
    return ev.get("kind") not in ("step_up", "sign_in") or bool(dev.get("confirms"))


def _sent_ms(event_id: Any) -> int:
    m = re.match(r"ev_(\d{1,16})_", str(event_id or ""))
    return int(m[1]) if m else 0


def _missed(events: list[dict[str, Any]], last_id: str, dev: dict[str, Any]) -> list[dict[str, Any]]:
    """What came after last_id and is still worth telling. last_id itself may have left the buffer long ago."""
    last_ms = _sent_ms(last_id)
    if not last_ms:
        return []
    now = time.time()
    ids = [e.get("id") for e in events]
    later = events[ids.index(last_id) + 1:] if last_id in ids else [e for e in events if _sent_ms(e.get("id")) > last_ms]
    return [e for e in later if float(e.get("_exp", 0)) > now and _is_for(e, dev)
            and (e.get("kind") not in ("step_up", "sign_in") or now - _sent_ms(e.get("id")) / 1000 < _STEP_UP_SEC)]


def list_devices(data_dir: Path, actor: str | None = None) -> list[dict[str, Any]]:
    """All paired phones, or those of one account."""
    with _LOCK:
        out = []
        for d in _load_devices(data_dir):
            if actor is not None and str(d.get("actor") or "").lower() != actor.lower():
                continue
            did = str(d["id"])
            out.append({
                "id": did,
                "name": str(d.get("name") or "Android Phone"),
                "actor": str(d.get("actor") or ""),
                "confirms": bool(d.get("confirms", False)),
                "signInOnly": bool(d.get("signInOnly", False)),
                "createdAt": str(d.get("createdAt") or ""),
                "lastSeenAt": str(d.get("lastSeenAt") or ""),
                "connected": bool(_STREAMS.get(did)),
            })
        return out


def revoke_device(data_dir: Path, device_id: str, actor: str = "admin") -> dict[str, Any]:
    did = str(device_id or "").strip()
    with _LOCK:
        devs = _load_devices(data_dir)
        kept = [d for d in devs if str(d.get("id")) != did]
        if len(kept) == len(devs):
            return {"ok": False, "error": "Device not found", "_status": 404}
        _save_devices(data_dir, kept)
        # Immediately disconnect any open SSE stream(s) for this device
        for q in _STREAMS.pop(did, []):
            try:
                q.put_nowait(None)
            except Exception:
                pass
    append_compliance_audit(data_dir, actor, "android_companion.revoke", did)
    return {"ok": True, "revoked": did}


def revoke_devices_of(data_dir: Path, account: str, actor: str = "admin") -> int:
    """The phones of an account that was switched off or deleted: neither it nor a new one with the same name finds them paired."""
    want = str(account or "").strip().lower()
    gone = [str(d["id"]) for d in _load_devices(data_dir) if str(d.get("actor") or "").strip().lower() == want]
    for did in gone:
        revoke_device(data_dir, did, actor=actor)
    return len(gone)


def hand_over(data_dir: Path, old: str, new: str) -> None:
    """The phones of old get the alerts of new from now on. They confirm nothing until they are paired again."""
    with _LOCK:
        devs = _load_devices(data_dir)
        if any(d.get("actor") == old for d in devs):
            _save_devices(data_dir, [{**d, "actor": new, "confirms": False} if d.get("actor") == old else d for d in devs])


def publish_companion_event(data_dir: Path, kind: str, payload: dict[str, Any], listens: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """Send an alert, flow_approval, or step_up event to the connected phones. listens: whether a person wants it, everybody without it."""
    devs = _load_devices(data_dir)
    if not devs:
        return {"ok": True, "delivered": 0, "paired": 0}
    now = time.time()
    ev = {
        "id": f"ev_{int(now * 1000)}_{secrets.token_hex(3)}",
        "kind": str(kind or "alert"),
        "ts": now_iso(),
        "_exp": now + _REPLAY_TTL_SEC,
        **({} if listens is None else {"_for": {a for a in alert_owners(data_dir) if listens(a)}}),
        **payload,
    }
    delivered = 0
    with _LOCK:
        _RECENT_EVENTS[:] = [e for e in _RECENT_EVENTS if float(e.get("_exp", 0)) > now][-100:]
        _RECENT_EVENTS.append(ev)
        for d in devs:
            if not _is_for(ev, d):
                continue
            for q in _STREAMS.get(str(d["id"]), []):
                try:
                    q.put_nowait(ev)
                    delivered += 1
                except Exception:
                    pass
    return {"ok": True, "delivered": delivered, "paired": len(devs), "eventId": ev["id"]}


def _prune_sign_in_challenges(now: float) -> None:
    for k in [k for k, v in _SIGN_IN_CHALLENGES.items() if float(v.get("exp", 0)) < now]:
        _SIGN_IN_CHALLENGES.pop(k, None)


def create_sign_in_approval(
    data_dir: Path,
    saved: dict[str, Any],
    username: str,
    *,
    ip_addr: str = "",
    user_agent: str = "",
    no_password: bool = False,
) -> dict[str, Any] | None:
    """Create a 2-digit number-matching 2FA sign-in push for a user's paired Android Companion phone. None when the phone is not
    asked: no phone that may confirm it, a "no" a moment ago, or too many questions. Whoever has the password could otherwise
    ask until the owner taps the wrong thing. no_password: anybody who knows the name can ask, and the PIN comes after it. That is
    counted apart, so a stranger cannot use up the questions of a sign-in with the password."""
    uname = str(username or "").strip()
    phones = [d for d in _load_devices(data_dir) if str(d.get("actor") or "").lower() == uname.lower() and (d.get("confirms") or d.get("signInOnly"))]
    if not uname or not any(_still_allowed(saved, d) for d in phones):
        return None
    who, asked_at = ("no-password:" if no_password else "") + uname.lower(), time.time()
    with _LOCK:
        recent = [ts for ts in _SIGN_IN_ASKED.get(who, []) if asked_at - ts < _SIGN_IN_WINDOW_SEC]
        if _SIGN_IN_PAUSED.get(who, 0) > asked_at or len(recent) >= _SIGN_IN_MAX:
            return None
        _SIGN_IN_ASKED[who] = [*recent, asked_at]
        for old in _SIGN_IN_CHALLENGES.values():  # one question at a time: the newest
            if old.get("who") == who and old.get("status") == "pending":
                old["exp"] = 0
    cid = "sin_" + secrets.token_hex(8)
    secret = secrets.token_urlsafe(24)
    correct = f"{10 + secrets.randbelow(90):02d}"
    opts = {correct}
    while len(opts) < 3:
        opts.add(f"{10 + secrets.randbelow(90):02d}")
    options = list(opts)
    # Cryptographic shuffle using secrets
    for i in range(len(options) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        options[i], options[j] = options[j], options[i]
    now = time.time()
    with _LOCK:
        _prune_sign_in_challenges(now)
        _SIGN_IN_CHALLENGES[cid] = {
            "id": cid,
            "secret": secret,
            "username": uname,
            "who": who,
            "number": correct,
            "options": options,
            "ip": str(ip_addr or "")[:64],
            "userAgent": str(user_agent or "")[:120],
            "status": "pending",
            "exp": now + _SIGN_IN_TTL_SEC,
        }
    where = str(ip_addr or "").strip() or "browser"
    publish_companion_event(data_dir, "sign_in", {
        "approvalId": cid,
        "forActor": uname,
        "title": "Approve this sign-in?",
        "body": f"{uname} · {where}",
        "options": options,
    })
    return {"id": cid, "secret": secret, "number": correct, "expiresInSec": _SIGN_IN_TTL_SEC}


def pretend_sign_in_approval() -> dict[str, Any]:
    """Looks like a question to a phone, but no phone gets it: nobody learns this way which accounts exist."""
    cid, secret, now = "sin_" + secrets.token_hex(8), secrets.token_urlsafe(24), time.time()
    with _LOCK:
        _prune_sign_in_challenges(now)
        _SIGN_IN_CHALLENGES[cid] = {"id": cid, "secret": secret, "username": "", "who": "", "number": "", "status": "pretended", "exp": now + _SIGN_IN_TTL_SEC}
    return {"id": cid, "secret": secret, "number": f"{10 + secrets.randbelow(90):02d}", "expiresInSec": _SIGN_IN_TTL_SEC}


def is_paired(data_dir: Path, device_id: str) -> bool:
    return any(str(d.get("id")) == device_id for d in _load_devices(data_dir))


def has_phones(data_dir: Path) -> bool:
    return any(d.get("confirms") or d.get("signInOnly") for d in _load_devices(data_dir))


def try_sign_in_approval(approval_id: str, secret: str) -> tuple[str, int]:
    """The account whose phone said yes, for a try with its PIN, and how many tries are left. ("", 0) when there is none."""
    with _LOCK:
        _prune_sign_in_challenges(time.time())
        ch = _SIGN_IN_CHALLENGES.get(approval_id)
        if not ch or ch["status"] != "approved" or not same_secret(secret, ch["secret"]) or ch.get("tries", 0) >= 5:
            return "", 0
        ch["tries"] = ch.get("tries", 0) + 1
        return str(ch["username"]), 5 - ch["tries"]


def answer_sign_in_approval(
    data_dir: Path,
    approval_id: str,
    decision: str,
    actor: str,
    *,
    number: str = "",
) -> dict[str, Any]:
    """Record the paired phone's Approve (with matching 2-digit number) or Deny decision."""
    cid = str(approval_id or "").strip()
    now = time.time()
    with _LOCK:
        _prune_sign_in_challenges(now)
        ch = _SIGN_IN_CHALLENGES.get(cid)
        if not ch:
            return {"ok": False, "error": "Sign-in request expired or not found.", "_status": 404}
        if ch.get("status") != "pending":
            return {"ok": False, "error": "Sign-in request was already answered.", "_status": 409}
        if str(actor or "").strip().lower() != str(ch.get("username") or "").lower():
            return {"ok": False, "error": "This device belongs to a different account.", "_status": 403}
        if decision == "deny":
            ch["status"] = "denied"
            _SIGN_IN_PAUSED[ch["who"]] = now + _SIGN_IN_WINDOW_SEC
            append_compliance_audit(data_dir, actor, "android_companion.sign_in_denied", ch["username"], details={"id": cid})
            return {"ok": True, "status": "denied"}
        picked = str(number or "").strip()
        if not same_secret(picked, ch["number"]):
            ch["status"] = "denied"
            _SIGN_IN_PAUSED[ch["who"]] = now + _SIGN_IN_WINDOW_SEC
            append_compliance_audit(data_dir, actor, "android_companion.sign_in_mismatch", ch["username"], details={"id": cid})
            return {"ok": False, "error": "The selected number did not match.", "_status": 400}
        ch["status"] = "approved"
        ch["exp"] = now + _SIGN_IN_TTL_SEC  # the PIN may still have to be typed
    append_compliance_audit(data_dir, actor, "android_companion.sign_in_approved", ch["username"], details={"id": cid})
    return {"ok": True, "status": "approved"}


def get_sign_in_approval_status(approval_id: str, secret: str) -> dict[str, Any]:
    cid = str(approval_id or "").strip()
    sec = str(secret or "").strip()
    now = time.time()
    with _LOCK:
        _prune_sign_in_challenges(now)
        ch = _SIGN_IN_CHALLENGES.get(cid)
        if not ch or not same_secret(sec, ch.get("secret")):
            return {"ok": False, "status": "expired", "error": "Sign-in request expired or not found.", "_status": 404}
        return {"ok": True, "status": "pending" if ch["status"] == "pretended" else str(ch["status"])}


def consume_sign_in_approval(approval_id: str, secret: str, username: str) -> bool:
    """Single-use verification that the paired phone approved this exact user's sign-in."""
    cid = str(approval_id or "").strip()
    sec = str(secret or "").strip()
    uname = str(username or "").strip().lower()
    now = time.time()
    with _LOCK:
        _prune_sign_in_challenges(now)
        ch = _SIGN_IN_CHALLENGES.get(cid)
        if not ch or ch.get("status") != "approved":
            return False
        if not same_secret(sec, ch.get("secret")):
            return False
        if str(ch.get("username") or "").lower() != uname:
            return False
        _SIGN_IN_CHALLENGES.pop(cid, None)
        return True


def _format_sse(ev: dict[str, Any]) -> bytes:
    pub = {k: v for k, v in ev.items() if not k.startswith("_")}
    return f"id: {pub['id']}\nevent: {pub['kind']}\ndata: {json.dumps(pub, ensure_ascii=False)}\n\n".encode("utf-8")


# ── HTTP route handlers ──────────────────────────────────────────────────────

def _own_account(req: Any) -> str:
    """The Business Mode account that asks, "" for everybody else."""
    return str(req.service("caller")(req.headers)["username"] or "")


def _route_devices(req: Any) -> None:
    own = _own_account(req)
    if req.is_admin():
        devices = list_devices(req.data_dir)
        me = own or req.actor()
    else:
        devices = list_devices(req.data_dir, own) if own else []
        me = own
    req.send(200, {"ok": True, "devices": [{**d, "mine": bool(me) and d["actor"].lower() == me.lower()} for d in devices]})


def _route_pair_start(req: Any) -> None:
    body = req.body(allow_empty=True) or {}
    admin, own = req.is_admin(), _own_account(req)
    if admin:
        ok, _stp = req.require_step_up(body, "Fresh confirmation is required to pair an Android Companion device.", "commonStepUpNeeded")
        if not ok:
            return
    elif own:  # a second step for the own sign-in: an open browser alone must not add one
        from z9_my_account import check_own_password
        from z9_totp import check_login_code, is_user_totp_enabled
        saved = req.settings()
        check_own_password(req, saved, own, body.get("currentPassword"))
        if not is_user_totp_enabled(saved, own):
            raise KeyedError("acctPhoneNeedsCode", "Turn on two-factor sign-in with an authenticator app first.")
        check_login_code(saved, own, str(body.get("code") or "").strip())
    else:
        req.send(401, {"ok": False, "error_key": "authLoginRequired", "error": "Sign in first."})
        return
    actor = req.actor()
    host = str(req.headers.get("Host") or "").strip()
    direct_tls = isinstance(req.http.connection, ssl.SSLSocket)
    proto = str(req.headers.get("X-Forwarded-Proto") or "").strip().lower()
    if proto not in ("http", "https"):
        proto = "https" if direct_tls else "http"
    default_url = f"{proto}://{host}" if host else "http://127.0.0.1:8088"
    url = str(body.get("url") or default_url).strip()
    pin = str(body.get("certSha256") or "")
    if not pin and direct_tls and url.lower().startswith("https://"):
        # Behind a proxy the phone sees the proxy's certificate, which this server doesn't know.
        try:
            pin = certificate_pin(req.http.connection.getsockname()[:2], urllib.parse.urlsplit(url).hostname or "")
        except (OSError, ValueError):
            pin = ""
    res = start_pairing(
        req.data_dir,
        req.settings(),
        actor=actor,
        base_url=url,
        confirms=True,
        cert_sha256_override=pin,
        sign_in_only=not admin,
    )
    req.send(200 if res.get("ok") else 400, res)


def _route_pair(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = complete_pairing(req.data_dir, req.settings(), str(body.get("code") or ""), str(body.get("deviceName") or ""))
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def _route_revoke(req: Any) -> None:
    did = str(req.body(allow_empty=False).get("id") or "").strip()
    if not req.is_admin():
        own = _own_account(req)
        if not own or did not in [d["id"] for d in list_devices(req.data_dir, own)]:
            req.send(403, no_permission("settings:write"))
            return
    res = revoke_device(req.data_dir, did, actor=req.actor())
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def _route_test(req: Any) -> None:
    """Only to the phones of who asks."""
    if not req.is_admin() and not _own_account(req):
        return req.send(401, {"ok": False, "error_key": "authLoginRequired", "error": "Sign in first."})
    body = req.body(allow_empty=True) or {}
    res = publish_companion_event(req.data_dir, "alert", {
        "title": str(body.get("title") or _instance_name(req.settings()))[:120],
        "body": str(body.get("message") or "Test alert for Android Companion")[:240],
        "severity": "info",
        "forActor": req.actor(),
    })
    req.send(200, res)


def _route_action(req: Any) -> None:
    dev = authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "Invalid or revoked Android Companion token."})
        return
    body = req.body(allow_empty=False)
    aid = str(body.get("id") or "").strip()
    default_kind = "step_up" if aid.startswith("stp_") else ("sign_in" if aid.startswith("sin_") else "flow_approval")
    kind = str(body.get("kind") or default_kind).strip()
    decision = str(body.get("decision") or "").strip().lower()
    if decision not in ("approve", "deny"):
        req.send(400, {"ok": False, "error": "decision must be approve or deny"})
        return
    if dev.get("signInOnly") and kind != "sign_in":
        req.send(403, {"ok": False, "error": "This device only confirms sign-ins."})
        return
    if kind == "sign_in":
        if not (dev.get("confirms") or dev.get("signInOnly")):
            req.send(403, {"ok": False, "error": "This device is not authorized for sign-in approvals."})
            return
        res = answer_sign_in_approval(
            req.data_dir,
            aid,
            decision,
            str(dev.get("actor") or ""),
            number=str(body.get("number") or ""),
        )
        status = int(res.pop("_status", 200 if res.get("ok") else 400))
        req.send(status, res)
        return
    if kind == "step_up":
        if not dev.get("confirms"):
            req.send(403, {"ok": False, "error": "This device is not authorized for step-up confirmations."})
            return
        from z9_rmm_step_up import answer_push_step_up
        res = answer_push_step_up(req.data_dir, aid, decision, str(dev.get("actor") or ""))
        req.send(200 if res.get("ok") else 400, res)
        return
    from z9_flow_approvals import answer_approval
    res = answer_approval(req, aid, decision)
    req.send(200, {"ok": True, "status": res["approval"]["status"]})


def _route_stream(req: Any) -> None:
    dev = authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "Invalid or revoked Android Companion token."})
        return
    did = str(dev["id"])
    last_id = str(req.headers.get("Last-Event-ID") or req.query("lastEventId") or "").strip()
    max_sec = float(req.query("maxSec") or 0)  # optional test hook to bound stream duration cleanly

    h = req.http
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream; charset=utf-8")
    h.send_header("Cache-Control", "no-cache, no-transform")
    h.send_header("Connection", "close")  # without a length, only the end of the connection ends the answer
    h.send_header("X-Accel-Buffering", "no")
    h.end_headers()

    q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=100)
    with _LOCK:
        _STREAMS.setdefault(did, []).append(q)
        replay = list(_RECENT_EVENTS)
    try:
        hello = json.dumps({"ok": True, "deviceId": did, "instanceName": _instance_name(req.settings())}, ensure_ascii=False)
        h.wfile.write(f"event: hello\ndata: {hello}\n\n".encode("utf-8"))
        for ev in _missed(replay, last_id, dev):
            h.wfile.write(_format_sse(ev))
        h.wfile.flush()

        deadline = (time.monotonic() + max_sec) if max_sec > 0 else 0.0
        stop_ev = req.service("stop_event")
        while not stop_ev.is_set():
            wait = 25.0
            if deadline:
                rem = deadline - time.monotonic()
                if rem <= 0:
                    break
                wait = min(wait, rem)
            try:
                ev = q.get(timeout=wait)
            except queue.Empty:
                if _may_listen(req.data_dir, req.settings(), did):
                    h.wfile.write(b": ping\n\n")
                    h.wfile.flush()
                    continue
                ev = None
            if ev is None or not _may_listen(req.data_dir, req.settings(), did):  # unpaired, or its admin is no longer one
                h.wfile.write(b'event: revoked\ndata: {"ok":false,"revoked":true}\n\n')
                h.wfile.flush()
                break
            h.wfile.write(_format_sse(ev))
            h.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass
    finally:
        with _LOCK:
            lst = _STREAMS.get(did) or []
            if q in lst:
                lst.remove(q)
            if not lst:
                _STREAMS.pop(did, None)


ROUTES = [
    ("GET",  "/api/v64/android-companion/devices",    _route_devices,    None, "signed_in"),
    ("GET",  "/api/v64/android-companion/stream",     _route_stream,     None, "public"),
    ("POST", "/api/v64/android-companion/pair-start", _route_pair_start, None, "signed_in"),
    ("POST", "/api/v64/android-companion/pair",       _route_pair,       None, "public"),
    ("POST", "/api/v64/android-companion/revoke",     _route_revoke,     None, "signed_in"),
    ("POST", "/api/v64/android-companion/test",       _route_test,       None, "signed_in"),
    ("POST", "/api/v64/android-companion/action",     _route_action,     None, "public"),
]
