#!/usr/bin/env python3
"""
LAN NOC v3.7.0 — Zero-Dependency TOTP 2FA (RFC 6238) &
Docker / Proxmox VE Quick-Actions (Start / Stop / Restart).
Pure Python 3.12 stdlib only.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import secrets
import socket
import ssl
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


# ── 1. Zero-Dependency RFC 6238 TOTP 2FA ────────────────────────────────────

def generate_totp_secret(num_bytes: int = 20) -> str:
    return base64.b32encode(secrets.token_bytes(num_bytes)).decode("ascii").rstrip("=")


def _totp_at(secret: str, counter: int, digits: int = 6) -> str:
    norm = secret.strip().replace(" ", "").upper()
    norm += "=" * (-len(norm) % 8)
    key = base64.b32decode(norm, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, window: int = 1, period: int = 30) -> bool:
    clean = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(clean) != 6 or not secret:
        return False
    now_step = int(time.time() // period)
    for delta in range(-window, window + 1):
        try:
            if hmac.compare_digest(_totp_at(secret, now_step + delta), clean):
                return True
        except Exception:
            return False
    return False


def build_otpauth_uri(username: str, secret: str, issuer: str = "LAN NOC") -> str:
    label = urllib.parse.quote(f"{issuer}:{username}")
    q_iss = urllib.parse.quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={q_iss}&algorithm=SHA1&digits=6&period=30"


def _totp_store(saved: dict[str, Any]) -> dict[str, dict[str, Any]]:
    bm = saved.setdefault("businessMode", {})
    if not isinstance(bm, dict):
        bm = {}
        saved["businessMode"] = bm
    st = bm.setdefault("totpUsers", {})
    if not isinstance(st, dict):
        st = {}
        bm["totpUsers"] = st
    return st


def get_user_totp_status(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    rec = _totp_store(saved).get(u) or {}
    return {"username": username, "enabled": bool(rec.get("enabled", False)), "hasPending": bool(rec.get("pendingSecret"))}


def is_user_totp_enabled(saved: dict[str, Any], username: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    return bool(rec.get("enabled") and rec.get("secret"))


def verify_user_totp_login(saved: dict[str, Any], username: str, code: str) -> bool:
    u = str(username or "").strip().lower()
    rec = ((saved or {}).get("businessMode") or {}).get("totpUsers", {}).get(u) or {}
    if not rec.get("enabled") or not rec.get("secret"):
        return True
    return verify_totp(str(rec["secret"]), code)


def setup_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    if not u:
        raise ValueError("Username is required for TOTP setup")
    secret = generate_totp_secret()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    rec["pendingSecret"] = secret
    store[u] = rec
    uri = build_otpauth_uri(username, secret)
    return {"ok": True, "username": username, "secret": secret, "otpauthUri": uri}


def enable_user_totp(saved: dict[str, Any], username: str, code: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    rec = dict(store.get(u) or {})
    secret = str(rec.get("pendingSecret") or rec.get("secret") or "")
    if not secret:
        raise ValueError("Run TOTP setup first")
    if not verify_totp(secret, code):
        raise ValueError("Invalid 6-digit TOTP verification code")
    rec["secret"] = secret
    rec["enabled"] = True
    rec.pop("pendingSecret", None)
    store[u] = rec
    return {"ok": True, "enabled": True, "username": username}


def disable_user_totp(saved: dict[str, Any], username: str) -> dict[str, Any]:
    u = str(username or "").strip().lower()
    store = _totp_store(saved)
    store.pop(u, None)
    return {"ok": True, "enabled": False, "username": username}


# ── 2. Docker & Proxmox VE Quick-Actions ────────────────────────────────────

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, sock_path: str, timeout: float = 12.0):
        super().__init__("localhost", timeout=timeout)
        self._sock_path = sock_path

    def connect(self) -> None:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._sock_path)
        self.sock = s


def run_docker_quick_action(
    container_id: str,
    action: str,
    host: str = "",
    port: int = 2375,
    sock_path: str = "/var/run/docker.sock",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "restart"):
        raise ValueError("Action must be start, stop, or restart")
    cid = urllib.parse.quote(str(container_id or "").strip(), safe="")
    if not cid:
        raise ValueError("Container ID or name is required")
    path = f"/containers/{cid}/{act}"
    if host and host not in ("unix", "local", "localhost-sock"):
        conn: http.client.HTTPConnection = http.client.HTTPConnection(host, int(port or 2375), timeout=15)
    else:
        if not hasattr(socket, "AF_UNIX"):
            raise RuntimeError("Local Docker Unix socket is not available on Windows; specify Docker TCP host:2375.")
        conn = _UnixHTTPConnection(sock_path, timeout=15)
    try:
        conn.request("POST", path, headers={"Host": "docker"})
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", errors="replace")
        if resp.status not in (200, 204, 304):
            raise RuntimeError(f"Docker HTTP {resp.status}: {body[:200]}")
        return {"ok": True, "target": "docker", "container": container_id, "action": act, "status": resp.status}
    finally:
        conn.close()


def run_proxmox_quick_action(
    saved: dict[str, Any],
    node: str,
    vmtype: str,
    vmid: str | int,
    action: str,
    override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    if act not in ("start", "stop", "reboot", "shutdown"):
        raise ValueError("Action must be start, stop, shutdown, or reboot")
    vt = str(vmtype or "qemu").strip().lower()
    if vt not in ("qemu", "lxc"):
        raise ValueError("vmtype must be qemu or lxc")
    pve = dict((saved or {}).get("proxmox") or {})
    if override:
        pve.update({k: v for k, v in override.items() if v})
    host = str(pve.get("host") or "").strip()
    port = int(pve.get("port") or 8006)
    tok_id = str(pve.get("tokenId") or "").strip()
    tok_sec = str(pve.get("tokenSecret") or "").strip()
    if not host or not tok_id or not tok_sec:
        raise ValueError("Proxmox VE host and API Token (tokenId + tokenSecret) must be configured")
    url = f"https://{host}:{port}/api2/json/nodes/{urllib.parse.quote(str(node))}/{vt}/{urllib.parse.quote(str(vmid))}/status/{act}"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        data=b"",
        method="POST",
        headers={
            "Authorization": f"PVEAPIToken={tok_id}={tok_sec}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            j = json.loads(raw) if raw.strip() else {}
            return {"ok": True, "target": "proxmox", "node": node, "vmtype": vt, "vmid": vmid, "action": act, "upid": j.get("data")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:220]
        raise RuntimeError(f"Proxmox HTTP {exc.code}: {detail}") from exc
