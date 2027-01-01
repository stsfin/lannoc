"""Real Web Push notifications in pure Python (no external packages):
- VAPID P-256 keypair (RFC 8292) stored encrypted at rest via z9_secret_box
- Per-user / per-device browser PushSubscription storage
- RFC 8291 + RFC 8188 aes128gcm payload encryption (ECDH P-256 + HKDF-SHA256 + AES-128-GCM)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from z9_common import KeyedError, list_full, no_permission, now_iso, open_url, read_json, write_json
from z9_p256_certs import (
    P256_A,
    P256_B,
    P256_P,
    b64u,
    generate_p256_key,
    p256_mul,
    p256_sign_rs,
)
from z9_secret_box import decrypt_text as decrypt_str, encrypt_text as encrypt_str

_LOCK = threading.Lock()
CONTACT = "https://z9.fi"  # who a push service may turn to. Apple refuses an address that can't exist, such as one at .local.

# ── Pure-Python AES-128 + GCM (NIST SP 800-38D) ─────────────────────────────
_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1)


def _aes128_expand(key: bytes) -> list[list[int]]:
    if len(key) != 16:
        raise ValueError("AES-128 key must be 16 bytes")
    w = [list(key[i : i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        temp = list(w[i - 1])
        if i % 4 == 0:
            temp = [_SBOX[temp[1]] ^ _RCON[i // 4 - 1], _SBOX[temp[2]], _SBOX[temp[3]], _SBOX[temp[0]]]
        w.append([w[i - 4][j] ^ temp[j] for j in range(4)])
    return [w[r * 4] + w[r * 4 + 1] + w[r * 4 + 2] + w[r * 4 + 3] for r in range(11)]


def _aes128_encrypt_block(rkeys: list[list[int]], block: bytes) -> bytes:
    s = [block[i] ^ rkeys[0][i] for i in range(16)]
    for r in range(1, 10):
        s = [_SBOX[b] for b in s]
        s = [
            s[0], s[5], s[10], s[15],
            s[4], s[9], s[14], s[3],
            s[8], s[13], s[2], s[7],
            s[12], s[1], s[6], s[11],
        ]
        out = [0] * 16
        for c in range(0, 16, 4):
            a0, a1, a2, a3 = s[c], s[c + 1], s[c + 2], s[c + 3]
            t = a0 ^ a1 ^ a2 ^ a3
            out[c] = a0 ^ t ^ _xtime(a0 ^ a1)
            out[c + 1] = a1 ^ t ^ _xtime(a1 ^ a2)
            out[c + 2] = a2 ^ t ^ _xtime(a2 ^ a3)
            out[c + 3] = a3 ^ t ^ _xtime(a3 ^ a0)
        rk = rkeys[r]
        s = [out[i] ^ rk[i] for i in range(16)]
    s = [_SBOX[b] for b in s]
    s = [
        s[0], s[5], s[10], s[15],
        s[4], s[9], s[14], s[3],
        s[8], s[13], s[2], s[7],
        s[12], s[1], s[6], s[11],
    ]
    rk = rkeys[10]
    return bytes(s[i] ^ rk[i] for i in range(16))


def _gf128_mul(x: int, y: int) -> int:
    z = 0
    v = y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        if v & 1:
            v = (v >> 1) ^ 0xE1000000000000000000000000000000
        else:
            v >>= 1
    return z


def _ghash(h: int, aad: bytes, ct: bytes) -> bytes:
    y = 0
    for data in (aad, ct):
        for off in range(0, len(data), 16):
            blk = data[off : off + 16]
            if len(blk) < 16:
                blk += b"\x00" * (16 - len(blk))
            y = _gf128_mul(y ^ int.from_bytes(blk, "big"), h)
    lengths = struct.pack(">QQ", len(aad) * 8, len(ct) * 8)
    y = _gf128_mul(y ^ int.from_bytes(lengths, "big"), h)
    return y.to_bytes(16, "big")


def aes128_gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes, aad: bytes = b"") -> bytes:
    if len(nonce) != 12:
        raise ValueError("GCM nonce must be 12 bytes")
    rkeys = _aes128_expand(key)
    h = int.from_bytes(_aes128_encrypt_block(rkeys, b"\x00" * 16), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    ct = bytearray()
    ctr = 2
    for off in range(0, len(plaintext), 16):
        ks = _aes128_encrypt_block(rkeys, nonce + struct.pack(">I", ctr))
        blk = plaintext[off : off + 16]
        ct.extend(blk[i] ^ ks[i] for i in range(len(blk)))
        ctr += 1
    s = _ghash(h, aad, bytes(ct))
    ek0 = _aes128_encrypt_block(rkeys, j0)
    tag = bytes(s[i] ^ ek0[i] for i in range(16))
    return bytes(ct) + tag


def aes128_gcm_decrypt(key: bytes, nonce: bytes, ct_and_tag: bytes, aad: bytes = b"") -> bytes:
    if len(nonce) != 12 or len(ct_and_tag) < 16:
        raise ValueError("Invalid GCM input")
    ct, tag = ct_and_tag[:-16], ct_and_tag[-16:]
    rkeys = _aes128_expand(key)
    h = int.from_bytes(_aes128_encrypt_block(rkeys, b"\x00" * 16), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    s = _ghash(h, aad, ct)
    ek0 = _aes128_encrypt_block(rkeys, j0)
    expected = bytes(s[i] ^ ek0[i] for i in range(16))
    if not hmac.compare_digest(tag, expected):
        raise ValueError("AES-GCM authentication tag mismatch")
    pt = bytearray()
    ctr = 2
    for off in range(0, len(ct), 16):
        ks = _aes128_encrypt_block(rkeys, nonce + struct.pack(">I", ctr))
        blk = ct[off : off + 16]
        pt.extend(blk[i] ^ ks[i] for i in range(len(blk)))
        ctr += 1
    return bytes(pt)


# ── HKDF-SHA256 & P-256 Point Helpers ────────────────────────────────────────
def _b64u_dec(s: str) -> bytes:
    raw = str(s or "").strip()
    pad = "=" * ((4 - len(raw) % 4) % 4)
    return base64.urlsafe_b64decode(raw + pad)


def _hkdf_extract(salt: bytes, ikm: bytes) -> bytes:
    return hmac.new(salt, ikm, hashlib.sha256).digest()


def _hkdf_expand(prk: bytes, info: bytes, length: int) -> bytes:
    out = bytearray()
    t = b""
    c = 1
    while len(out) < length:
        t = hmac.new(prk, t + info + bytes([c]), hashlib.sha256).digest()
        out.extend(t)
        c += 1
    return bytes(out[:length])


def _decode_p256_uncompressed(raw: bytes) -> tuple[int, int]:
    if len(raw) != 65 or raw[0] != 0x04:
        raise ValueError("Expected 65-byte uncompressed P-256 public key")
    x = int.from_bytes(raw[1:33], "big")
    y = int.from_bytes(raw[33:65], "big")
    if (y * y - (x * x * x + P256_A * x + P256_B)) % P256_P != 0:
        raise ValueError("Public key point is not on P-256")
    return (x, y)


def _encode_p256_uncompressed(x: int, y: int) -> bytes:
    return b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


# ── RFC 8291 + RFC 8188 Web Push Encryption & Decryption ─────────────────────
def encrypt_webpush_payload(
    plaintext: bytes,
    ua_public_bytes: bytes,
    auth_secret: bytes,
    *,
    as_keypair: tuple[int, int, int] | None = None,
    salt: bytes | None = None,
    record_size: int = 4096,
) -> bytes:
    """Encrypt plaintext for Web Push using RFC 8291 (aes128gcm content coding)."""
    ua_pt = _decode_p256_uncompressed(ua_public_bytes)
    if len(auth_secret) != 16:
        raise ValueError("Web Push auth secret must be 16 bytes")
    as_d, as_x, as_y = as_keypair if as_keypair is not None else generate_p256_key()
    as_public = _encode_p256_uncompressed(as_x, as_y)
    shared_pt = p256_mul(as_d, ua_pt)
    if shared_pt is None:
        raise ValueError("ECDH failed")
    ecdh_secret = shared_pt[0].to_bytes(32, "big")

    prk_key = _hkdf_extract(auth_secret, ecdh_secret)
    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public
    ikm = _hkdf_expand(prk_key, key_info, 32)

    s16 = salt if salt is not None else secrets.token_bytes(16)
    prk = _hkdf_extract(s16, ikm)
    cek = _hkdf_expand(prk, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf_expand(prk, b"Content-Encoding: nonce\x00", 12)

    ct_tag = aes128_gcm_encrypt(cek, nonce, plaintext + b"\x02")
    header = s16 + struct.pack(">IB", int(record_size), len(as_public)) + as_public
    return header + ct_tag


def decrypt_webpush_payload(ua_priv_d: int, ua_public_bytes: bytes, auth_secret: bytes, body: bytes) -> bytes:
    """Decrypt an RFC 8291 aes128gcm Web Push payload (used for roundtrip verification)."""
    if len(body) < 21:
        raise ValueError("Truncated aes128gcm header")
    s16 = body[:16]
    _rs, idlen = struct.unpack(">IB", body[16:21])
    if idlen != 65 or len(body) < 21 + idlen + 17:
        raise ValueError("Invalid aes128gcm keyid length")
    as_public = body[21 : 21 + idlen]
    ct_tag = body[21 + idlen :]
    as_pt = _decode_p256_uncompressed(as_public)
    shared_pt = p256_mul(ua_priv_d, as_pt)
    if shared_pt is None:
        raise ValueError("ECDH failed")
    ecdh_secret = shared_pt[0].to_bytes(32, "big")

    prk_key = _hkdf_extract(auth_secret, ecdh_secret)
    key_info = b"WebPush: info\x00" + ua_public_bytes + as_public
    ikm = _hkdf_expand(prk_key, key_info, 32)
    prk = _hkdf_extract(s16, ikm)
    cek = _hkdf_expand(prk, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf_expand(prk, b"Content-Encoding: nonce\x00", 12)
    padded = aes128_gcm_decrypt(cek, nonce, ct_tag)
    # Strip trailing 0x00 padding then 0x02 final-record delimiter
    i = len(padded) - 1
    while i >= 0 and padded[i] == 0:
        i -= 1
    if i < 0 or padded[i] != 0x02:
        raise ValueError("Missing RFC 8188 final record delimiter")
    return padded[:i]


# ── RFC 8292 VAPID Keypair & JWT ─────────────────────────────────────────────
def _vapid_path(data_dir: Path) -> Path:
    return Path(data_dir) / "webpush_vapid.json"


def _subs_path(data_dir: Path) -> Path:
    return Path(data_dir) / "webpush_subscriptions.json"


def ensure_vapid_keys(data_dir: Path) -> tuple[int, bytes, str]:
    """Return (private_d, uncompressed_public_65b, public_b64u), generating & persisting once."""
    with _LOCK:
        saved = read_json(_vapid_path(data_dir), {})
        if isinstance(saved, dict) and saved.get("publicKey") and saved.get("privateKeyEnc"):
            try:
                d_hex = decrypt_str(data_dir, str(saved["privateKeyEnc"]))
                d = int(d_hex, 16)
                pub_raw = _b64u_dec(str(saved["publicKey"]))
                _decode_p256_uncompressed(pub_raw)
                return d, pub_raw, str(saved["publicKey"])
            except Exception:
                pass
        d, x, y = generate_p256_key()
        pub_raw = _encode_p256_uncompressed(x, y)
        pub_b64 = b64u(pub_raw)
        write_json(_vapid_path(data_dir), {
            "publicKey": pub_b64,
            "privateKeyEnc": encrypt_str(data_dir, f"{d:064x}"),
            "createdAt": now_iso(),
        })
        return d, pub_raw, pub_b64


def build_vapid_jwt(endpoint: str, vapid_priv_d: int, subject: str = CONTACT, exp_sec: int = 3600) -> str:
    parsed = urllib.parse.urlparse(endpoint)
    aud = f"{parsed.scheme}://{parsed.netloc}"
    hdr = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode("utf-8"))
    claims = b64u(json.dumps({"aud": aud, "exp": int(time.time()) + exp_sec, "sub": subject}, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{hdr}.{claims}".encode("ascii")
    r, s = p256_sign_rs(vapid_priv_d, signing_input)
    sig = b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
    return f"{hdr}.{claims}.{sig}"


# ── Subscription Store ───────────────────────────────────────────────────────
def _load_subs(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_subs_path(data_dir), [])
    return [s for s in raw if isinstance(s, dict) and s.get("endpoint")] if isinstance(raw, list) else []


def list_subscriptions(data_dir: Path) -> list[dict[str, Any]]:
    out = []
    for s in _load_subs(data_dir):
        host = urllib.parse.urlparse(str(s.get("endpoint") or "")).netloc
        out.append({
            "id": str(s.get("id") or ""),
            "actor": str(s.get("actor") or ""),
            "label": str(s.get("label") or host),
            "endpointHost": host,
            "createdAt": str(s.get("createdAt") or ""),
            "lastSentAt": str(s.get("lastSentAt") or ""),
            "lastError": str(s.get("lastError") or ""),
            "confirms": s.get("confirms") is True,
        })
    return out


def may_confirm(sub: dict[str, Any], actor: str) -> bool:
    """Whether this browser can stand in for the fresh confirmation of this person: it is theirs, and they confirmed when they
    signed it up. Otherwise whoever holds a stolen session could sign up a phone and then approve everything with it."""
    return sub.get("confirms") is True and sub.get("actor") == actor


def can_confirm(data_dir: Path, actor: str) -> bool:
    return any(may_confirm(s, actor) for s in _load_subs(data_dir))


def save_subscription(data_dir: Path, actor: str, body: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
    """confirmed: the person gave a fresh confirmation just now, so this browser may answer later ones."""
    sub = body.get("subscription") if isinstance(body.get("subscription"), dict) else body
    endpoint = str(sub.get("endpoint") or "").strip()
    parsed = urllib.parse.urlparse(endpoint)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        return {"ok": False, "error": "A valid push endpoint URL is required"}
    keys = sub.get("keys") if isinstance(sub.get("keys"), dict) else {}
    p256dh = str(keys.get("p256dh") or "").strip()
    auth = str(keys.get("auth") or "").strip()
    try:
        _decode_p256_uncompressed(_b64u_dec(p256dh))
        if len(_b64u_dec(auth)) != 16:
            raise ValueError("auth secret must be 16 bytes")
    except Exception as exc:
        return {"ok": False, "error": f"Invalid Web Push keys: {exc}"}
    label = str(body.get("label") or parsed.netloc).strip()[:80]
    texts = body.get("texts") if isinstance(body.get("texts"), dict) else {}
    with _LOCK:
        subs = _load_subs(data_dir)
        existing = next((s for s in subs if s.get("endpoint") == endpoint), None)
        if not existing and len(subs) >= 100:
            raise list_full(100)
        sid = str(existing["id"]) if existing else f"wp-{uuid.uuid4().hex[:10]}"
        entry = {
            "id": sid,
            "actor": str(actor or "admin")[:80],
            "label": label,
            "endpoint": endpoint,
            "p256dh": p256dh,
            "auth": encrypt_str(data_dir, auth),
            "texts": {k: str(texts[k])[:160] for k in ("approve", "deny", "failed") if texts.get(k)},
            "confirms": confirmed or bool(existing and may_confirm(existing, str(actor or "admin")[:80]) and existing.get("p256dh") == p256dh),
            "createdAt": str(existing.get("createdAt") if existing else now_iso()),
            "lastSentAt": str(existing.get("lastSentAt") if existing else ""),
            "lastError": "",
        }
        subs = [s for s in subs if s.get("endpoint") != endpoint] + [entry]
        write_json(_subs_path(data_dir), subs)
    return {"ok": True, "id": sid, "count": len(subs)}


def delete_subscription(data_dir: Path, sub_id: str) -> dict[str, Any]:
    with _LOCK:
        subs = _load_subs(data_dir)
        kept = [s for s in subs if s.get("id") != sub_id]
        write_json(_subs_path(data_dir), kept)
    return {"ok": True, "removed": len(subs) - len(kept), "count": len(kept)}


def hand_over(data_dir: Path, old: str, new: str) -> None:
    """The browsers of old belong to new. They confirm nothing until new signs them up again."""
    with _LOCK:
        subs = _load_subs(data_dir)
        if any(s.get("actor") == old for s in subs):
            write_json(_subs_path(data_dir), [{**s, "actor": new, "confirms": False} if s.get("actor") == old else s for s in subs])


def forget_browsers_of(data_dir: Path, account: str) -> None:
    """The browsers of an account that was switched off or deleted get nothing any more, also when it comes back."""
    want = account.strip().lower()
    with _LOCK:
        subs = _load_subs(data_dir)
        kept = [s for s in subs if str(s.get("actor") or "").strip().lower() != want]
        if len(kept) < len(subs):
            write_json(_subs_path(data_dir), kept)


def owners(data_dir: Path) -> set[str]:
    return {str(s.get("actor") or "") for s in _load_subs(data_dir)}


def send_webpush(
    data_dir: Path,
    payload: dict[str, Any] | Callable[[dict[str, Any]], dict[str, Any]],
    *,
    ttl: int = 3600,
    subject: str = CONTACT,
    only: Callable[[dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    """Encrypt and send a JSON payload to all Web Push subscriptions, or to those that only() picks. A function gives each its own."""
    subs = [s for s in _load_subs(data_dir) if only is None or only(s)]
    if not subs:
        return {"ok": False, "sent": 0, "failed": 0, "pruned": 0, "error": "No Web Push subscriptions saved"}
    vapid_d, _vapid_pub, vapid_pub_b64 = ensure_vapid_keys(data_dir)
    sent = 0
    failed = 0
    pruned_ids: set[str] = set()
    errors: list[str] = []
    updates: dict[str, tuple[str, str]] = {}

    for s in subs:
        sid = str(s.get("id") or "")
        ep = str(s.get("endpoint") or "")
        try:
            pt = json.dumps(payload(s) if callable(payload) else payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ua_pub = _b64u_dec(str(s.get("p256dh") or ""))
            auth_b64 = decrypt_str(data_dir, str(s.get("auth") or ""))
            auth_raw = _b64u_dec(auth_b64)
            body = encrypt_webpush_payload(pt, ua_pub, auth_raw)
            jwt_tok = build_vapid_jwt(ep, vapid_d, subject=subject)
            req = urllib.request.Request(
                ep,
                data=body,
                headers={
                    "Content-Type": "application/octet-stream",
                    "Content-Encoding": "aes128gcm",
                    "TTL": str(max(60, int(ttl))),
                    "Authorization": f"vapid t={jwt_tok}, k={vapid_pub_b64}",
                },
                method="POST",
            )
            with open_url(req, timeout=8.0) as resp:
                if 200 <= resp.status < 300:
                    sent += 1
                    updates[sid] = (now_iso(), "")
                else:
                    failed += 1
                    msg = f"HTTP {resp.status}"
                    errors.append(msg)
                    updates[sid] = ("", msg)
        except urllib.error.HTTPError as he:
            if he.code in (404, 410):
                pruned_ids.add(sid)
            else:
                failed += 1
                msg = f"HTTP {he.code}"
                errors.append(msg)
                updates[sid] = ("", msg)
        except Exception as exc:
            failed += 1
            msg = str(exc)[:160]
            errors.append(msg)
            updates[sid] = ("", msg)

    with _LOCK:
        cur = _load_subs(data_dir)
        next_subs = []
        for s in cur:
            sid = str(s.get("id") or "")
            if sid in pruned_ids:
                continue
            if sid in updates:
                ts, err = updates[sid]
                if ts:
                    s["lastSentAt"] = ts
                s["lastError"] = err
            next_subs.append(s)
        write_json(_subs_path(data_dir), next_subs)

    return {
        "ok": sent > 0,
        "sent": sent,
        "failed": failed,
        "pruned": len(pruned_ids),
        "errors": errors[:5],
        **({} if sent else {"error": "; ".join(errors[:5]) or "No Web Push subscriptions saved"}),
    }


# ── Signed One-Time Notification Action Tokens (Approve / Deny from SW) ─────
def _action_secret(data_dir: Path) -> bytes:
    d, _, _ = ensure_vapid_keys(data_dir)
    return hashlib.sha256(b"z9-push-action:" + d.to_bytes(32, "big")).digest()


def _action_signature(data_dir: Path, sub_id: str, approval_id: str, exp: int) -> str:
    msg = f"flow_approval:{sub_id}:{approval_id}:{exp}".encode("utf-8")
    return b64u(hmac.new(_action_secret(data_dir), msg, hashlib.sha256).digest())


def issue_push_action_token(data_dir: Path, sub_id: str, approval_id: str, ttl_sec: int = 3600) -> str:
    """Lets one signed-up browser answer one question, without a sign-in, for an hour."""
    exp = int(time.time()) + ttl_sec
    return f"{sub_id}.{exp}.{_action_signature(data_dir, sub_id, approval_id, exp)}"


def _subscription_of_token(data_dir: Path, approval_id: str, token: str) -> dict[str, Any] | None:
    """The browser that this answer comes from, if the token is right and the browser is still signed up."""
    sub_id, _, rest = str(token or "").partition(".")
    exp, _, sig = rest.partition(".")
    if not exp.isdecimal() or int(exp) < time.time():
        return None
    if not hmac.compare_digest(sig.encode("utf-8"), _action_signature(data_dir, sub_id, approval_id, int(exp)).encode("utf-8")):
        return None
    return next((s for s in _load_subs(data_dir) if s.get("id") == sub_id), None)


def notify_approval_gate(data_dir: Path, approval_rec: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    """Asks the phones and browsers of everybody who wants it the question of a flow that waits, with a button for each answer."""
    from z9_alert_choices import listener
    listens = listener(data_dir, saved, "approval")
    aid = str(approval_rec.get("id") or "")

    def question(sub: dict[str, Any]) -> dict[str, Any]:
        texts = sub.get("texts") or {}
        return {
            "title": str(approval_rec.get("flowName") or "Flow")[:80],
            "body": str(approval_rec.get("prompt") or "Approve automated action?")[:240],
            "url": "/",  # /mobile has no list of waiting questions
            "tag": f"z9-apr-{aid}",
            "requireInteraction": True,
            "approvalId": aid,
            "actionToken": issue_push_action_token(data_dir, str(sub.get("id")), aid),
            "failedText": texts.get("failed", ""),
            "actions": [
                {"action": "approve", "title": texts.get("approve") or "Approve"},
                {"action": "deny", "title": texts.get("deny") or "Decline"},
            ],
        }
    res = send_webpush(data_dir, question, only=lambda sub: listens(str(sub.get("actor") or "")))
    try:
        from z9_android_companion import publish_companion_event
        comp = publish_companion_event(data_dir, "flow_approval", {
            "approvalId": aid,
            "title": str(approval_rec.get("flowName") or "Flow")[:80],
            "body": str(approval_rec.get("prompt") or "Approve automated action?")[:240],
        }, listens)
        cdel = int(comp.get("delivered") or 0)
        if cdel > 0:
            res = dict(res)
            res["sent"] = int(res.get("sent") or 0) + cdel
            res["ok"] = True
            res.pop("error", None)
    except Exception:
        pass
    return res


def notify_step_up_request(data_dir: Path, req_rec: dict[str, Any]) -> dict[str, Any]:
    """Asks the person's own phones, the ones they signed up with a confirmation, to approve a protected action."""
    rid = str(req_rec.get("id") or "")

    def question(sub: dict[str, Any]) -> dict[str, Any]:
        texts = sub.get("texts") or {}
        return {
            "title": "Z9 Control Center",
            "body": f"{req_rec.get('user') or 'Admin'}: {req_rec.get('action_label') or 'Protected action'}"[:240],
            "url": "/",
            "tag": f"z9-stp-{rid}",
            "requireInteraction": True,
            "kind": "step_up",
            "approvalId": rid,
            "actionToken": issue_push_action_token(data_dir, str(sub.get("id")), rid, ttl_sec=120),
            "failedText": texts.get("failed", ""),
            "actions": [
                {"action": "approve", "title": texts.get("approve") or "Approve"},
                {"action": "deny", "title": texts.get("deny") or "Decline"},
            ],
        }
    target_user = str(req_rec.get("user") or "")
    res = send_webpush(data_dir, question, ttl=120, only=lambda sub: may_confirm(sub, target_user))
    try:
        from z9_android_companion import publish_companion_event
        comp = publish_companion_event(data_dir, "step_up", {
            "approvalId": rid,
            "title": "Z9 Control Center",
            "body": f"{target_user or 'Admin'}: {req_rec.get('action_label') or 'Protected action'}"[:240],
            "forActor": target_user,
        })
        cdel = int(comp.get("delivered") or 0)
        if cdel > 0:
            res = dict(res)
            res["sent"] = int(res.get("sent") or 0) + cdel
            res["ok"] = True
            res.pop("error", None)
    except Exception:
        pass
    return res


# ── HTTP Router table ────────────────────────────────────────────────────────
def _route_vapid_key(req: Any) -> None:
    req.send(200, {"ok": True, "publicKey": ensure_vapid_keys(req.data_dir)[2]})


# Where browsers get their messages from. The server sends to the address that a browser names, so an account that is no administrator
# may name only these, and no device in the network.
PUSH_SERVICES = (".googleapis.com", ".google.com", ".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")
_MOST_OF_ONE = 10  # browsers of an account that is no administrator


def _known_service(body: dict[str, Any]) -> bool:
    sub = body.get("subscription") if isinstance(body.get("subscription"), dict) else body
    try:
        url = urllib.parse.urlsplit(str(sub.get("endpoint") or "").strip())
        return url.scheme == "https" and url.port in (None, 443) and "@" not in url.netloc and (url.hostname or "").endswith(PUSH_SERVICES)
    except ValueError:
        return False


def _own_browsers(req: Any) -> list[dict[str, Any]] | None:
    """The browsers of the account that asks, None when nobody is signed in with one."""
    me = str(req.service("caller")(req.headers)["username"] or "")
    return [s for s in list_subscriptions(req.data_dir) if s["actor"] == me] if me else None


def _route_list(req: Any) -> None:
    """All signed-up browsers for an administrator, and the own ones for everybody else."""
    req.send(200, {"ok": True, "subscriptions": list_subscriptions(req.data_dir) if req.is_admin() else _own_browsers(req) or []})


def _route_subscribe(req: Any) -> None:
    admin, mine = req.is_admin(), _own_browsers(req)
    if not admin and mine is None:
        return req.send(401, {"ok": False, "error_key": "authLoginRequired", "error": "Sign in first."})
    body = req.body()
    if req.actor() == "Emergency code":  # nobody's browser: it would get no alert
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    if not admin:
        if not _known_service(body):
            raise KeyedError("webPushErrService", "This browser uses a push service that Z9 does not know. Only an administrator can add it.")
        if len(mine or []) >= _MOST_OF_ONE:
            raise list_full(_MOST_OF_ONE)
    res = save_subscription(req.data_dir, req.actor(), body, confirmed=admin and bool(req.check_step_up(body)))
    req.send(200 if res.get("ok") else 400, res)


def _route_unsubscribe(req: Any) -> None:
    sid = str(req.body(allow_empty=False).get("id") or "")
    if not req.is_admin() and sid not in [s["id"] for s in _own_browsers(req) or []]:
        return req.send(403, no_permission("settings:write"))
    req.send(200, delete_subscription(req.data_dir, sid))


def _route_test(req: Any) -> None:
    """Only to the browsers of who asks."""
    body = req.body(allow_empty=True)
    payload = {
        "title": str(body.get("title") or "Z9 Control Center")[:120],
        "body": str(body.get("message") or "Test Web Push notification")[:240],
        "url": "/mobile",
        "tag": "z9-webpush-test",
    }
    res = send_webpush(req.data_dir, payload, only=lambda sub: sub.get("actor") == req.actor())
    req.send(200 if res.get("ok") else 400, res)


def _still_administrator(saved: dict[str, Any], actor: str) -> bool:
    """The person who signed the browser up may still answer: the account is not deleted, switched off or given a smaller role."""
    if actor == "Admin PIN":  # a server from before accounts, until its PIN is deleted
        return bool((saved.get("security") or {}).get("pinHash"))
    from business_mode import account_may, accounts_on
    if not accounts_on(saved):
        return False
    return account_may(saved, actor, "settings:write")


def _route_push_action(req: Any) -> None:
    """Yes or no from the button of a phone notification. It carries no sign-in: the token in the notification stands for one."""
    body = req.body(allow_empty=False)
    aid, decision = str(body.get("id") or ""), str(body.get("decision") or "")
    if decision not in ("approve", "deny"):
        return req.send(400, {"ok": False, "error": "Invalid notification action"})
    sub = _subscription_of_token(req.data_dir, aid, str(body.get("token") or ""))
    if not sub or not _still_administrator(req.settings(), str(sub.get("actor") or "")):
        return req.send(403, {"ok": False, "error": "This button is no longer valid. Open Z9 to decide."})
    if aid.startswith("stp_"):
        from z9_rmm_step_up import answer_push_step_up
        res = answer_push_step_up(req.data_dir, aid, decision, str(sub.get("actor") or "")) if sub.get("confirms") is True else {"ok": False, "error": "This browser can't confirm protected actions."}
        return req.send(200 if res.get("ok") else 400, res)
    from z9_flow_approvals import answer_approval
    res = answer_approval(req, aid, decision)
    req.send(200, {"ok": True, "status": res["approval"]["status"]})  # the steps of the flow stay on the server


ROUTES = [
    ("GET", "/api/v62/webpush/vapid-key", _route_vapid_key, None, "signed_in"),
    ("GET", "/api/v62/webpush/subscriptions", _route_list, None, "signed_in"),
    ("POST", "/api/v62/webpush/subscribe", _route_subscribe, None, "signed_in"),
    ("POST", "/api/v62/webpush/unsubscribe", _route_unsubscribe, None, "signed_in"),
    ("POST", "/api/v62/webpush/test", _route_test, None, "signed_in"),
    ("POST", "/api/v62/webpush/action", _route_push_action, None, "public"),
]
