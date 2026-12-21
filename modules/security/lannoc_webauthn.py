"""WebAuthn (passkey / YubiKey) checks for Step-Up, Python stdlib only.

Registration reads the credential's public key out of the attestation object (attestation "none":
the authenticator's make and model are not checked). Step-Up then verifies every assertion's
signature against that key. Supported algorithms: ES256 (-7, ECDSA P-256: YubiKeys and most
passkeys), EdDSA (-8, Ed25519) and RS256 (-257, RSA PKCS#1 v1.5: Windows Hello).
"""

from __future__ import annotations

import base64
import hashlib
import json
import urllib.parse
from typing import Any

ALG_ES256 = -7
ALG_EDDSA = -8
ALG_RS256 = -257
SUPPORTED_ALGS = (ALG_ES256, ALG_EDDSA, ALG_RS256)

FLAG_UP = 0x01
FLAG_UV = 0x04
FLAG_AT = 0x40


class WebAuthnError(ValueError):
    """The registration or assertion is malformed or does not verify."""


def b64url_decode(s: str) -> bytes:
    raw = str(s or "").strip()
    try:
        return base64.urlsafe_b64decode(raw + "=" * ((4 - len(raw) % 4) % 4))
    except Exception as exc:  # binascii.Error, ValueError
        raise WebAuthnError("malformed base64url") from exc


def b64url_encode(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


# ── CBOR (RFC 8949): only what attestation objects and COSE keys use ─────────

def _cbor_decode(buf: bytes, i: int = 0, depth: int = 0) -> tuple[Any, int]:
    if depth > 16:
        raise WebAuthnError("CBOR nesting too deep")
    if i >= len(buf):
        raise WebAuthnError("CBOR truncated")
    ib = buf[i]
    major, info = ib >> 5, ib & 0x1F
    i += 1
    if info < 24:
        arg = info
    elif info in (24, 25, 26, 27):
        n = 1 << (info - 24)
        if i + n > len(buf):
            raise WebAuthnError("CBOR truncated")
        arg = int.from_bytes(buf[i:i + n], "big")
        i += n
    else:
        raise WebAuthnError("CBOR indefinite lengths are not supported")
    if major == 0:
        return arg, i
    if major == 1:
        return -1 - arg, i
    if major in (2, 3):
        if i + arg > len(buf):
            raise WebAuthnError("CBOR truncated")
        raw = buf[i:i + arg]
        if major == 2:
            return raw, i + arg
        try:
            return raw.decode("utf-8"), i + arg
        except UnicodeDecodeError as exc:
            raise WebAuthnError("invalid UTF-8 in CBOR text") from exc
    if major == 4:
        out = []
        for _ in range(arg):
            v, i = _cbor_decode(buf, i, depth + 1)
            out.append(v)
        return out, i
    if major == 5:
        m: dict[Any, Any] = {}
        for _ in range(arg):
            k, i = _cbor_decode(buf, i, depth + 1)
            v, i = _cbor_decode(buf, i, depth + 1)
            if isinstance(k, (bytes, list, dict)):
                raise WebAuthnError("unsupported CBOR map key")
            m[k] = v
        return m, i
    if major == 6:  # tag: keep the tagged value
        return _cbor_decode(buf, i, depth + 1)
    if major == 7 and info in (20, 21, 22):
        return {20: False, 21: True, 22: None}[info], i
    raise WebAuthnError("unsupported CBOR item")


# ── COSE keys ────────────────────────────────────────────────────────────────

def cose_to_public_key(cose: dict[Any, Any]) -> dict[str, Any]:
    """Turn a COSE_Key map into the JSON-safe record stored with the passkey."""
    if not isinstance(cose, dict):
        raise WebAuthnError("credential public key is not a COSE map")
    kty, alg = cose.get(1), cose.get(3)
    if alg == ALG_ES256 and kty == 2 and cose.get(-1) == 1:
        x, y = cose.get(-2), cose.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
            raise WebAuthnError("bad P-256 key")
        if not _p256_on_curve((int.from_bytes(x, "big"), int.from_bytes(y, "big"))):
            raise WebAuthnError("P-256 key is not on the curve")
        return {"alg": ALG_ES256, "x": x.hex(), "y": y.hex()}
    if alg == ALG_EDDSA and kty == 1 and cose.get(-1) == 6:
        x = cose.get(-2)
        if not (isinstance(x, bytes) and len(x) == 32):
            raise WebAuthnError("bad Ed25519 key")
        return {"alg": ALG_EDDSA, "x": x.hex()}
    if alg == ALG_RS256 and kty == 3:
        n, e = cose.get(-1), cose.get(-2)
        if not (isinstance(n, bytes) and isinstance(e, bytes)):
            raise WebAuthnError("bad RSA key")
        if int.from_bytes(n, "big").bit_length() < 2048:
            raise WebAuthnError("RSA key shorter than 2048 bits")
        return {"alg": ALG_RS256, "n": n.hex(), "e": e.hex()}
    raise WebAuthnError(f"unsupported key type (alg {alg})")


# ── ECDSA P-256 verification ─────────────────────────────────────────────────

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _p256_on_curve(pt: tuple[int, int]) -> bool:
    x, y = pt
    return 0 <= x < _P and 0 <= y < _P and (y * y - (x * x * x + _A * x + _B)) % _P == 0


def _p256_add(p1: tuple[int, int] | None, p2: tuple[int, int] | None) -> tuple[int, int] | None:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2:
        if (y1 + y2) % _P == 0:
            return None
        lam = (3 * x1 * x1 + _A) * pow(2 * y1, -1, _P) % _P
    else:
        lam = (y2 - y1) * pow(x2 - x1, -1, _P) % _P
    x3 = (lam * lam - x1 - x2) % _P
    return x3, (lam * (x1 - x3) - y1) % _P


def _p256_mul(k: int, pt: tuple[int, int] | None) -> tuple[int, int] | None:
    out = None
    while k:
        if k & 1:
            out = _p256_add(out, pt)
        pt = _p256_add(pt, pt)
        k >>= 1
    return out


def _der_ecdsa_sig(sig: bytes) -> tuple[int, int]:
    """Parse SEQUENCE { INTEGER r, INTEGER s } (short-form lengths: a P-256 signature is at most 72 bytes)."""
    if len(sig) < 8 or sig[0] != 0x30 or sig[1] != len(sig) - 2:
        raise WebAuthnError("bad ECDSA signature encoding")
    i, vals = 2, []
    for _ in range(2):
        if i + 2 > len(sig) or sig[i] != 0x02:
            raise WebAuthnError("bad ECDSA signature encoding")
        ln = sig[i + 1]
        if ln == 0 or ln > 33 or i + 2 + ln > len(sig):
            raise WebAuthnError("bad ECDSA signature encoding")
        vals.append(int.from_bytes(sig[i + 2:i + 2 + ln], "big"))
        i += 2 + ln
    if i != len(sig):
        raise WebAuthnError("bad ECDSA signature encoding")
    return vals[0], vals[1]


def _verify_es256(pub: dict[str, Any], msg: bytes, sig: bytes) -> bool:
    q = (int(pub["x"], 16), int(pub["y"], 16))
    if not _p256_on_curve(q):
        return False
    r, s = _der_ecdsa_sig(sig)
    if not (1 <= r < _N and 1 <= s < _N):
        return False
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    w = pow(s, -1, _N)
    pt = _p256_add(_p256_mul(e * w % _N, _G), _p256_mul(r * w % _N, q))
    return pt is not None and pt[0] % _N == r


_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")


def _verify_rs256(pub: dict[str, Any], msg: bytes, sig: bytes) -> bool:
    n, e = int(pub["n"], 16), int(pub["e"], 16)
    k = (n.bit_length() + 7) // 8
    if len(sig) != k:
        return False
    s = int.from_bytes(sig, "big")
    if s >= n:
        return False
    em = pow(s, e, n).to_bytes(k, "big")
    t = _SHA256_DIGEST_INFO + hashlib.sha256(msg).digest()
    return em == b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t


def verify_signature(pub: dict[str, Any], msg: bytes, sig: bytes) -> bool:
    try:
        alg = int(pub.get("alg"))
        if alg == ALG_ES256:
            return _verify_es256(pub, msg, sig)
        if alg == ALG_EDDSA:
            from lannoc_ed25519 import ed25519_verify
            return bool(ed25519_verify(bytes.fromhex(pub["x"]), msg, sig))
        if alg == ALG_RS256:
            return _verify_rs256(pub, msg, sig)
    except (WebAuthnError, KeyError, TypeError, ValueError):
        return False
    return False


# ── Ceremony checks ──────────────────────────────────────────────────────────

def parse_client_data(client_data_b64: str, want_type: str) -> tuple[dict[str, Any], bytes]:
    raw = b64url_decode(client_data_b64)
    try:
        cd = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise WebAuthnError("clientDataJSON is not JSON") from exc
    if not isinstance(cd, dict) or cd.get("type") != want_type:
        raise WebAuthnError(f"clientDataJSON type is not {want_type}")
    return cd, raw


def origin_matches(origin: str, rp_id: str) -> bool:
    """The page that ran the ceremony must be the RP ID's host (or a subdomain of it), over HTTPS or on localhost."""
    try:
        u = urllib.parse.urlsplit(str(origin or ""))
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    rp = str(rp_id or "").lower().strip()
    if not host or not rp or not (host == rp or host.endswith("." + rp)):
        return False
    return u.scheme == "https" or (u.scheme == "http" and (host == "localhost" or host.endswith(".localhost")))


def parse_auth_data(ad: bytes) -> dict[str, Any]:
    if len(ad) < 37:
        raise WebAuthnError("authenticatorData too short")
    out: dict[str, Any] = {"rp_id_hash": ad[:32], "flags": ad[32], "sign_count": int.from_bytes(ad[33:37], "big")}
    if ad[32] & FLAG_AT:
        if len(ad) < 55:
            raise WebAuthnError("attested credential data truncated")
        cid_len = int.from_bytes(ad[53:55], "big")
        if 55 + cid_len > len(ad):
            raise WebAuthnError("credential ID truncated")
        out["credential_id"] = ad[55:55 + cid_len]
        cose, _ = _cbor_decode(ad, 55 + cid_len)
        out["cose_key"] = cose
    return out


def verify_registration(attestation_object_b64: str, client_data_b64: str, credential_id_b64: str, rp_id: str) -> dict[str, Any]:
    """Check a navigator.credentials.create() result. Returns the challenge it answered and the key to store.

    The caller still has to check (and use up) the returned challenge.
    """
    cd, _ = parse_client_data(client_data_b64, "webauthn.create")
    if not origin_matches(str(cd.get("origin") or ""), rp_id):
        raise WebAuthnError("origin does not match this server")
    att, _ = _cbor_decode(b64url_decode(attestation_object_b64))
    if not isinstance(att, dict) or not isinstance(att.get("authData"), bytes):
        raise WebAuthnError("attestationObject has no authData")
    ad = parse_auth_data(att["authData"])
    if ad["rp_id_hash"] != hashlib.sha256(rp_id.encode("utf-8")).digest():
        raise WebAuthnError("rpIdHash mismatch")
    if not ad["flags"] & FLAG_UP:
        raise WebAuthnError("user presence flag not set")
    if "cose_key" not in ad:
        raise WebAuthnError("no attested credential data")
    if ad["credential_id"] != b64url_decode(credential_id_b64):
        raise WebAuthnError("credential ID mismatch")
    return {
        "challenge": str(cd.get("challenge") or ""),
        "credential_id": b64url_encode(ad["credential_id"]),
        "public_key": cose_to_public_key(ad["cose_key"]),
        "sign_count": ad["sign_count"],
    }


def verify_assertion(pub: dict[str, Any], rp_id: str, client_data_b64: str, auth_data_b64: str, signature_b64: str) -> dict[str, Any]:
    """Check a navigator.credentials.get() result against the stored key. Returns the challenge and sign count.

    The caller still has to check (and use up) the returned challenge and compare the sign count.
    """
    cd, cd_raw = parse_client_data(client_data_b64, "webauthn.get")
    if not origin_matches(str(cd.get("origin") or ""), rp_id):
        raise WebAuthnError("origin does not match this server")
    ad_raw = b64url_decode(auth_data_b64)
    ad = parse_auth_data(ad_raw)
    if ad["rp_id_hash"] != hashlib.sha256(rp_id.encode("utf-8")).digest():
        raise WebAuthnError("rpIdHash mismatch")
    if not ad["flags"] & FLAG_UP:
        raise WebAuthnError("user presence flag not set")
    if not verify_signature(pub, ad_raw + hashlib.sha256(cd_raw).digest(), b64url_decode(signature_b64)):
        raise WebAuthnError("signature does not verify")
    return {"challenge": str(cd.get("challenge") or ""), "sign_count": ad["sign_count"], "user_verified": bool(ad["flags"] & FLAG_UV)}
