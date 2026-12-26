"""Z9 Android Companion App backend (/api/v64/android-companion/*).

Provides direct self-hosted alerts and Approve/Decline actions without any third-party push service:
  - QR-code pairing with server URL, TLS certificate SHA-256 fingerprint, and a single-use 5-minute code
  - Per-device bearer tokens (stored only as SHA-256 hashes in android_companion_devices.json), revocable individually
  - Persistent Server-Sent Events (SSE) stream with Last-Event-ID replay buffer and immediate revocation disconnect
  - Approve/Decline actions for both automation flow approvals and step-up confirmations (same-actor check for step-up)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import queue
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_LOCK = threading.RLock()
_PAIR_CODES: dict[str, dict[str, Any]] = {}
_STREAMS: dict[str, list[queue.Queue[dict[str, Any] | None]]] = {}  # device_id -> list of active SSE queues
_RECENT_EVENTS: list[dict[str, Any]] = []  # rolling 15-minute replay buffer
_MAX_DEVICES = 50
_PAIR_TTL_SEC = 300
_REPLAY_TTL_SEC = 900
_PEM_CERT_RE = re.compile(r"-----BEGIN CERTIFICATE-----\s+([A-Za-z0-9+/=\s]+?)\s+-----END CERTIFICATE-----")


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
    for d in devs:
        if actor is not None and str(d.get("actor") or "") != actor:
            continue
        if confirms_only and not d.get("confirms"):
            continue
        return True
    return False


def can_confirm_companion(data_dir: Path, actor: str) -> bool:
    return has_android_companions(data_dir, actor=actor, confirms_only=True)


def server_cert_sha256(data_dir: Path, saved: dict[str, Any] | None = None) -> str:
    """Return lowercase 64-char SHA-256 hex fingerprint of this Z9 server's active TLS leaf certificate, or '' if HTTP."""
    candidates: list[Path] = []
    tls_cfg = (saved or {}).get("tls") if isinstance(saved, dict) else None
    if isinstance(tls_cfg, dict):
        for k in ("certPath", "certFile", "certificatePath"):
            if tls_cfg.get(k):
                candidates.append(Path(str(tls_cfg[k])))
    base = Path(data_dir)
    candidates.extend([base / "tls" / "cert.pem", base / "tls" / "fullchain.pem", base / "cert.pem", base / "server.crt"])
    for p in candidates:
        try:
            if not p.is_file():
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            m = _PEM_CERT_RE.search(txt)
            if not m:
                continue
            der = base64.b64decode("".join(m.group(1).split()))
            return hashlib.sha256(der).hexdigest()
        except Exception:
            continue
    return ""


def _instance_name(saved: dict[str, Any] | None) -> str:
    br = (saved or {}).get("branding") if isinstance(saved, dict) else None
    if isinstance(br, dict) and str(br.get("brandName") or "").strip():
        return str(br["brandName"]).strip()[:48]
    return "Z9 Control Center"


def _still_administrator(saved: dict[str, Any], actor: str) -> bool:
    if actor == "Admin PIN":
        return True
    if not (saved.get("businessMode") or {}).get("enabled"):
        return False
    from business_mode import account_may
    return account_may(saved, actor, "settings:write")


def start_pairing(
    data_dir: Path,
    saved: dict[str, Any],
    *,
    actor: str,
    base_url: str,
    confirms: bool = True,
    cert_sha256_override: str = "",
) -> dict[str, Any]:
    """Create a single-use 5-minute QR pairing payload containing server URL, TLS cert SHA-256 pin, and one-time code."""
    clean_url = str(base_url or "").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(clean_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return {"ok": False, "error": "A valid http:// or https:// server URL is required."}
    cert_pin = re.sub(r"[^0-9a-f]", "", str(cert_sha256_override or "").lower())
    if cert_pin and len(cert_pin) != 64:
        return {"ok": False, "error": "certSha256 must be a 64-character SHA-256 hex fingerprint."}
    if not cert_pin and parsed.scheme.lower() == "https":
        cert_pin = server_cert_sha256(data_dir, saved)
    code = "z9p_" + secrets.token_urlsafe(16)
    now = time.time()
    name = _instance_name(saved)
    with _LOCK:
        for k in [k for k, v in _PAIR_CODES.items() if float(v.get("exp", 0)) < now]:
            _PAIR_CODES.pop(k, None)
        _PAIR_CODES[code] = {
            "actor": str(actor or "Admin PIN"),
            "confirms": bool(confirms),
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
    """Validate a per-device bearer token and verify its pairing admin is still authorized."""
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
        if not _still_administrator(saved, str(dev.get("actor") or "")):
            return None
        dev["lastSeenAt"] = now_iso()
        _save_devices(data_dir, devs)
        return dict(dev)


def list_devices(data_dir: Path) -> list[dict[str, Any]]:
    with _LOCK:
        out = []
        for d in _load_devices(data_dir):
            did = str(d["id"])
            out.append({
                "id": did,
                "name": str(d.get("name") or "Android Phone"),
                "actor": str(d.get("actor") or ""),
                "confirms": bool(d.get("confirms", False)),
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


def publish_companion_event(data_dir: Path, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Fan out an alert, flow_approval, or step_up event to all connected Android companion SSE streams."""
    devs = _load_devices(data_dir)
    if not devs:
        return {"ok": True, "delivered": 0, "paired": 0}
    now = time.time()
    ev = {
        "id": f"ev_{int(now * 1000)}_{secrets.token_hex(3)}",
        "kind": str(kind or "alert"),
        "ts": now_iso(),
        "_exp": now + _REPLAY_TTL_SEC,
        **payload,
    }
    delivered = 0
    with _LOCK:
        _RECENT_EVENTS[:] = [e for e in _RECENT_EVENTS if float(e.get("_exp", 0)) > now][-100:]
        _RECENT_EVENTS.append(ev)
        target_actor = str(payload.get("forActor") or "").strip()
        for d in devs:
            if target_actor and str(d.get("actor") or "") != target_actor:
                continue
            if kind == "step_up" and not d.get("confirms"):
                continue
            for q in _STREAMS.get(str(d["id"]), []):
                try:
                    q.put_nowait(ev)
                    delivered += 1
                except Exception:
                    pass
    return {"ok": True, "delivered": delivered, "paired": len(devs), "eventId": ev["id"]}


def _format_sse(ev: dict[str, Any]) -> bytes:
    pub = {k: v for k, v in ev.items() if not k.startswith("_")}
    return f"id: {pub['id']}\nevent: {pub['kind']}\ndata: {json.dumps(pub, ensure_ascii=False)}\n\n".encode("utf-8")


# ── HTTP route handlers ──────────────────────────────────────────────────────

def _route_devices(req: Any) -> None:
    req.send(200, {"ok": True, "devices": list_devices(req.data_dir) if req.is_admin() else []})


def _route_pair_start(req: Any) -> None:
    body = req.body(allow_empty=True) or {}
    ok, _stp = req.require_step_up(body, "Fresh confirmation is required to pair an Android Companion device.", "v87StepUpNeeded")
    if not ok:
        return
    actor = req.actor()
    host = str(req.headers.get("Host") or "").strip()
    proto = str(req.headers.get("X-Forwarded-Proto") or "").strip().lower()
    if proto not in ("http", "https"):
        proto = "https" if bool((req.settings().get("tls") or {}).get("enabled")) else "http"
    default_url = f"{proto}://{host}" if host else "http://127.0.0.1:8088"
    url = str(body.get("url") or default_url).strip()
    res = start_pairing(
        req.data_dir,
        req.settings(),
        actor=actor,
        base_url=url,
        confirms=True,
        cert_sha256_override=str(body.get("certSha256") or ""),
    )
    req.send(200 if res.get("ok") else 400, res)


def _route_pair(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = complete_pairing(req.data_dir, req.settings(), str(body.get("code") or ""), str(body.get("deviceName") or ""))
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def _route_revoke(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = revoke_device(req.data_dir, str(body.get("id") or ""), actor=req.actor())
    status = int(res.pop("_status", 200 if res.get("ok") else 400))
    req.send(status, res)


def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True) or {}
    res = publish_companion_event(req.data_dir, "alert", {
        "title": str(body.get("title") or _instance_name(req.settings()))[:120],
        "body": str(body.get("message") or "Test alert for Android Companion")[:240],
        "severity": "info",
    })
    req.send(200, res)


def _route_action(req: Any) -> None:
    dev = authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "Invalid or revoked Android Companion token."})
        return
    body = req.body(allow_empty=False)
    aid = str(body.get("id") or "").strip()
    kind = str(body.get("kind") or ("step_up" if aid.startswith("stp_") else "flow_approval")).strip()
    decision = str(body.get("decision") or "").strip().lower()
    if decision not in ("approve", "deny"):
        req.send(400, {"ok": False, "error": "decision must be approve or deny"})
        return
    if kind == "step_up":
        if not dev.get("confirms"):
            req.send(403, {"ok": False, "error": "This device is not authorized for step-up confirmations."})
            return
        from lannoc_rmm_step_up import answer_push_step_up
        res = answer_push_step_up(req.data_dir, aid, decision, str(dev.get("actor") or "Admin PIN"))
        req.send(200 if res.get("ok") else 400, res)
        return
    from lannoc_flow_approvals import answer_approval
    res = answer_approval(req, aid, decision)
    req.send(200, {"ok": True, "status": res["approval"]["status"]})


def _route_stream(req: Any) -> None:
    dev = authenticate_device(req.data_dir, req.settings(), str(req.headers.get("Authorization") or ""))
    if not dev:
        req.send(401, {"ok": False, "error": "Invalid or revoked Android Companion token."})
        return
    did = str(dev["id"])
    actor = str(dev.get("actor") or "")
    last_id = str(req.headers.get("Last-Event-ID") or req.query("lastEventId") or "").strip()
    max_sec = float(req.query("maxSec") or 0)  # optional test hook to bound stream duration cleanly

    h = req.http
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream; charset=utf-8")
    h.send_header("Cache-Control", "no-cache, no-transform")
    h.send_header("Connection", "keep-alive")
    h.send_header("X-Accel-Buffering", "no")
    h.end_headers()

    q: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=100)
    with _LOCK:
        _STREAMS.setdefault(did, []).append(q)
        replay = list(_RECENT_EVENTS)
    try:
        hello = json.dumps({"ok": True, "deviceId": did, "instanceName": _instance_name(req.settings())}, ensure_ascii=False)
        h.wfile.write(f"event: hello\ndata: {hello}\n\n".encode("utf-8"))
        # Replay any missed events after Last-Event-ID (if provided)
        if last_id:
            seen_marker = False
            for ev in replay:
                if ev.get("id") == last_id:
                    seen_marker = True
                    continue
                if seen_marker:
                    fa = str(ev.get("forActor") or "")
                    if fa and fa != actor:
                        continue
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
                h.wfile.write(b": ping\n\n")
                h.wfile.flush()
                continue
            if ev is None:  # revoked!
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
    ("POST", "/api/v64/android-companion/pair-start", _route_pair_start, None, "settings:write"),
    ("POST", "/api/v64/android-companion/pair",       _route_pair,       None, "public"),
    ("POST", "/api/v64/android-companion/revoke",     _route_revoke,     None, "settings:write"),
    ("POST", "/api/v64/android-companion/test",       _route_test,       None, "settings:write"),
    ("POST", "/api/v64/android-companion/action",     _route_action,     None, "public"),
]
