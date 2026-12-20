"""Z9 Control Center — Pure-Python RFC 8032 Ed25519 Signing & Verification (Phase 30.2).

Zero external dependencies (Python 3.12 stdlib only).
Used to asymmetrically sign RMM commands, self-update envelopes, and uninstall
envelopes with a server-held Ed25519 private key whose 32-byte public key is
pinned by Rust RMM agents (`ed25519-dalek`) at enrollment.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()

# Curve25519 / Ed25519 constants (RFC 8032 Section 5.1)
_P = (1 << 255) - 19
_L = (1 << 252) + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _recover_x(y: int, sign: int) -> int | None:
    if y >= _P:
        return None
    x2 = ((y * y - 1) * pow(_D * y * y + 1, _P - 2, _P)) % _P
    if x2 == 0:
        return 0 if sign == 0 else None
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = (x * _I) % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = (4 * pow(5, _P - 2, _P)) % _P
_GX = _recover_x(_GY, 0)
assert _GX is not None
_G = (_GX, _GY, 1, (_GX * _GY) % _P)
_NEUTRAL = (0, 1, 1, 0)


def _point_add(p1: tuple[int, int, int, int], p2: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x1, y1, z1, t1 = p1
    x2, y2, z2, t2 = p2
    a = ((y1 - x1) * (y2 - x2)) % _P
    b = ((y1 + x1) * (y2 + x2)) % _P
    c = (2 * _D * t1 * t2) % _P
    d = (2 * z1 * z2) % _P
    e = (b - a) % _P
    f = (d - c) % _P
    g = (d + c) % _P
    h = (b + a) % _P
    return ((e * f) % _P, (g * h) % _P, (f * g) % _P, (e * h) % _P)


def _point_mul(s: int, p: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    q = _NEUTRAL
    while s > 0:
        if s & 1:
            q = _point_add(q, p)
        p = _point_add(p, p)
        s >>= 1
    return q


def _point_encode(p: tuple[int, int, int, int]) -> bytes:
    x, y, z, _ = p
    zi = pow(z, _P - 2, _P)
    x = (x * zi) % _P
    y = (y * zi) % _P
    bits = y | ((x & 1) << 255)
    return bits.to_bytes(32, "little")


def _point_decode(b: bytes) -> tuple[int, int, int, int] | None:
    if len(b) != 32:
        return None
    bits = int.from_bytes(b, "little")
    y = bits & ((1 << 255) - 1)
    sign = (bits >> 255) & 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, (x * y) % _P)


def _clamp_scalar(h_prefix: bytes) -> int:
    arr = bytearray(h_prefix[:32])
    arr[0] &= 248
    arr[31] &= 127
    arr[31] |= 64
    return int.from_bytes(arr, "little")


def ed25519_public_key(seed: bytes) -> bytes:
    """Derive 32-byte Ed25519 public key from 32-byte private seed (RFC 8032)."""
    if len(seed) != 32:
        raise ValueError("Ed25519 seed must be 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = _clamp_scalar(h)
    return _point_encode(_point_mul(a, _G))


def ed25519_sign(seed: bytes, message: bytes) -> bytes:
    """Compute 64-byte deterministic RFC 8032 Ed25519 signature."""
    if len(seed) != 32:
        raise ValueError("Ed25519 seed must be 32 bytes")
    h = hashlib.sha512(seed).digest()
    a = _clamp_scalar(h)
    prefix = h[32:]
    pub = _point_encode(_point_mul(a, _G))
    r = int.from_bytes(hashlib.sha512(prefix + message).digest(), "little") % _L
    cap_r = _point_encode(_point_mul(r, _G))
    k = int.from_bytes(hashlib.sha512(cap_r + pub + message).digest(), "little") % _L
    s = (r + k * a) % _L
    return cap_r + s.to_bytes(32, "little")


def ed25519_verify(public_key: bytes, message: bytes, signature: bytes) -> bool:
    """Verify a 64-byte RFC 8032 Ed25519 signature."""
    if len(public_key) != 32 or len(signature) != 64:
        return False
    a_pt = _point_decode(public_key)
    r_pt = _point_decode(signature[:32])
    if a_pt is None or r_pt is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    k = int.from_bytes(hashlib.sha512(signature[:32] + public_key + message).digest(), "little") % _L
    lhs = _point_mul(s, _G)
    rhs = _point_add(r_pt, _point_mul(k, a_pt))
    return _point_encode(lhs) == _point_encode(rhs)


def ed25519_sign_hex(private_hex: str, message: bytes) -> str:
    return ed25519_sign(bytes.fromhex(private_hex), message).hex()


def ed25519_verify_hex(public_hex: str, message: bytes, sig_hex: str) -> bool:
    try:
        return ed25519_verify(bytes.fromhex(public_hex), message, bytes.fromhex(sig_hex))
    except ValueError:
        return False


def _key_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_ed25519_key.json"


def get_or_create_ed25519_keypair(data_dir: Path) -> dict[str, str]:
    """Load or generate the server's Ed25519 RMM command-signing keypair (0600)."""
    with _LOCK:
        p = _key_path(data_dir)
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                priv = str(raw.get("private_hex") or "").strip()
                pub = str(raw.get("public_hex") or "").strip()
                if len(priv) == 64 and len(pub) == 64:
                    fp = hashlib.sha256(bytes.fromhex(pub)).hexdigest()[:16]
                    return {"private_hex": priv, "public_hex": pub, "fingerprint": fp}
            except Exception:
                pass
            # Never replace an existing key file: agents pinned its public key and would refuse every command
            # signed with a new one. Restore the file from a backup instead.
            raise RuntimeError(f"Ed25519 signing key file {p} is unreadable; restore it from a backup")
        seed = secrets.token_bytes(32)
        pub = ed25519_public_key(seed)
        rec = {
            "algorithm": "Ed25519",
            "private_hex": seed.hex(),
            "public_hex": pub.hex(),
            "fingerprint": hashlib.sha256(pub).hexdigest()[:16],
        }
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, p)
        return {"private_hex": rec["private_hex"], "public_hex": rec["public_hex"], "fingerprint": rec["fingerprint"]}


def get_ed25519_public_info(data_dir: Path) -> dict[str, Any]:
    """Public-safe Ed25519 server key info (NEVER exposes private key)."""
    kp = get_or_create_ed25519_keypair(data_dir)
    return {
        "ok": True,
        "algorithm": "Ed25519",
        "public_key": kp["public_hex"],
        "fingerprint": kp["fingerprint"],
    }


def sign_canonical_json_ed25519(data_dir: Path, payload: dict[str, Any]) -> tuple[str, str]:
    """Sign canonical sorted-key UTF-8 JSON payload. Returns (sig_hex, public_key_hex)."""
    kp = get_or_create_ed25519_keypair(data_dir)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return ed25519_sign_hex(kp["private_hex"], canonical), kp["public_hex"]
