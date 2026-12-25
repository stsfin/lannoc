"""Encrypts the secret custom fields in z9_psa_ext.json. Its key is a file of its own (.psa_secrets.key), which backups hold too."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError


_SECRET_PREFIX = "enc:v1:"
_KEY_FILENAME = ".psa_secrets.key"


def _secret_key_path(data_dir: Path) -> Path:
    return Path(data_dir) / _KEY_FILENAME


def _key_trouble() -> KeyedError:
    return KeyedError("psaErrSecretKey", f"The file {_KEY_FILENAME} in the data folder is missing or damaged, so secret fields cannot be read or saved. "
                      "Restore it from a backup. Without one, delete it and enter the secret fields again.", {"file": _KEY_FILENAME})


def _secret_key(data_dir: Path, create: bool = False) -> bytes:
    """The key of the secret fields. A file that cannot be read is never replaced: that would lose every value saved with it."""
    kp = _secret_key_path(data_dir)
    if not kp.exists() and create:
        kp.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(kp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as fh:
            fh.write(secrets.token_bytes(32).hex() + "\n")
    try:
        key = bytes.fromhex(kp.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        raise _key_trouble() from None
    if len(key) != 32:
        raise _key_trouble()
    return key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def _encrypt_secret(data_dir: Path, plaintext: str) -> str:
    """Authenticated stream encryption (HMAC-SHA256 CTR + Encrypt-then-MAC) for secret custom fields."""
    if not plaintext:
        return ""
    master = _secret_key(data_dir, create=True)
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(master, b"psa-secret-enc-v1:" + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(master, b"psa-secret-mac-v1:" + nonce, hashlib.sha256).digest()
    pt = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, _SECRET_PREFIX.encode("ascii") + nonce + ct, hashlib.sha256).digest()
    return _SECRET_PREFIX + base64.b64encode(nonce + tag + ct).decode("ascii")


def _decrypt_secret(data_dir: Path, value: Any) -> str | None:
    """The value of a secret field, or None when it cannot be read: without its key, or when it was changed."""
    if not isinstance(value, str) or not value.startswith(_SECRET_PREFIX):
        return "" if value is None else str(value)  # saved before the fields were encrypted
    try:
        master = _secret_key(data_dir)
        blob = base64.b64decode(value[len(_SECRET_PREFIX):].encode("ascii"), validate=True)
        nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
        enc_key = hmac.new(master, b"psa-secret-enc-v1:" + nonce, hashlib.sha256).digest()
        mac_key = hmac.new(master, b"psa-secret-mac-v1:" + nonce, hashlib.sha256).digest()
        expected = hmac.new(mac_key, _SECRET_PREFIX.encode("ascii") + nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return None
        return bytes(a ^ b for a, b in zip(ct, _keystream(enc_key, nonce, len(ct)))).decode("utf-8")
    except (KeyedError, ValueError):
        return None


def _encrypt_plain_secrets(data_dir: Path, st: dict[str, Any]) -> bool:
    """Encrypts the values of secret fields that are still plain text. Returns whether there were any."""
    secret = {(d.get("scope"), d.get("key")) for d in st.get("custom_field_defs") or [] if d.get("field_type") == "secret"}
    found = False
    for target, bucket in (st.get("custom_field_values") or {}).items() if secret else ():
        for key, value in bucket.items() if isinstance(bucket, dict) else ():
            if value and (str(target).partition(":")[0], key) in secret and not str(value).startswith(_SECRET_PREFIX):
                bucket[key] = _encrypt_secret(data_dir, str(value))
                found = True
    return found
