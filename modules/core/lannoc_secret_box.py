"""Authenticated at-rest encryption for local secrets using only the Python standard library.

Uses a per-data-dir 32-byte key stored in ``DATA_DIR/.z9_secrets.key`` (chmod 0600 on POSIX),
domain-separated per-purpose encryption/MAC subkeys (HMAC-SHA256), 16-byte random nonces,
HMAC-SHA256 counter-mode stream encryption, and Encrypt-then-MAC authentication.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Any

SECRET_PREFIX = "enc:v1:"
KEY_FILENAME = ".z9_secrets.key"


def key_path(data_dir: Path, key_filename: str = KEY_FILENAME) -> Path:
    return Path(data_dir) / key_filename


def load_or_create_key(data_dir: Path, key_filename: str = KEY_FILENAME, create: bool = True) -> bytes | None:
    """Return the per-data-dir 32-byte key, creating it atomically with 0600 permissions if needed."""
    kp = key_path(data_dir, key_filename)
    if kp.is_file():
        try:
            key = bytes.fromhex(kp.read_text(encoding="utf-8").strip())
            if len(key) == 32:
                return key
        except Exception:
            pass
    if not create:
        return None
    kp.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    tmp = kp.with_suffix(".key.tmp")
    tmp.write_text(key.hex() + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, kp)
    try:
        os.chmod(kp, 0o600)
    except OSError:
        pass
    return key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def is_encrypted(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(SECRET_PREFIX)


def encrypt_text(data_dir: Path, plaintext: str, purpose: str = "default", key_filename: str = KEY_FILENAME) -> str:
    """Encrypt a UTF-8 string into an ``enc:v1:...`` authenticated envelope."""
    if not plaintext:
        return ""
    if plaintext.startswith(SECRET_PREFIX):
        return plaintext
    master = load_or_create_key(data_dir, key_filename=key_filename, create=True)
    assert master is not None
    nonce = secrets.token_bytes(16)
    pbytes = str(purpose or "default").encode("utf-8")
    enc_key = hmac.new(master, pbytes + b":enc:" + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(master, pbytes + b":mac:" + nonce, hashlib.sha256).digest()
    pt = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, SECRET_PREFIX.encode("ascii") + pbytes + b":" + nonce + ct, hashlib.sha256).digest()
    return SECRET_PREFIX + base64.b64encode(nonce + tag + ct).decode("ascii")


def decrypt_text(data_dir: Path, value: Any, purpose: str = "default", key_filename: str = KEY_FILENAME) -> str:
    """Decrypt an ``enc:v1:...`` envelope; legacy plaintext passes through, tampered blobs return ''."""
    if not isinstance(value, str) or not value:
        return "" if value is None else str(value)
    if not value.startswith(SECRET_PREFIX):
        return value
    master = load_or_create_key(data_dir, key_filename=key_filename, create=False)
    if not master:
        return ""
    try:
        blob = base64.b64decode(value[len(SECRET_PREFIX):].encode("ascii"), validate=True)
        if len(blob) < 48:
            return ""
        nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
        pbytes = str(purpose or "default").encode("utf-8")
        enc_key = hmac.new(master, pbytes + b":enc:" + nonce, hashlib.sha256).digest()
        mac_key = hmac.new(master, pbytes + b":mac:" + nonce, hashlib.sha256).digest()
        expected = hmac.new(mac_key, SECRET_PREFIX.encode("ascii") + pbytes + b":" + nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return ""
        ks = _keystream(enc_key, nonce, len(ct))
        return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
    except Exception:
        return ""
