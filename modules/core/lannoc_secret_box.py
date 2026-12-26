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
import sys
import threading
from pathlib import Path
from typing import Any, Callable
import json

SECRET_PREFIX = "enc:v1:"
KEY_FILENAME = ".z9_secrets.key"
_KEY_LOCK = threading.Lock()


def key_path(data_dir: Path, key_filename: str = KEY_FILENAME) -> Path:
    return Path(data_dir) / key_filename


def load_or_create_key(data_dir: Path, key_filename: str = KEY_FILENAME, create: bool = True) -> bytes | None:
    """Return the per-data-dir 32-byte key, creating it atomically with 0600 permissions if needed."""
    kp = key_path(data_dir, key_filename)
    with _KEY_LOCK:
        if kp.exists():
            try:
                key = bytes.fromhex(kp.read_text(encoding="utf-8").strip())
            except ValueError:
                key = b""
            if len(key) != 32:
                # Everything encrypted so far needs this key: a new one in its place would make all of it unreadable for good.
                raise RuntimeError(f"The key file {kp.name} in the data folder is damaged. Restore it from a backup.")
            return key
        if not create:
            return None
        kp.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_bytes(32)
        with os.fdopen(os.open(kp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
            fh.write(key.hex() + "\n")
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
    try:
        master = load_or_create_key(data_dir, key_filename=key_filename, create=False)
    except (OSError, RuntimeError) as exc:
        print(f"[secret box] {exc}", file=sys.stderr, flush=True)
        return ""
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


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_name(path.name + ".enc_mig.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def migrate_plaintext_secrets(data_dir: Path, log: Callable[[str], None] | None = None) -> dict[str, int]:
    """Encrypt any legacy plaintext BitLocker keys, FileVault keys, and runbook secrets in place.

    Idempotent: already-encrypted values (``enc:v1:...``) and empty values are untouched,
    and files are only rewritten when at least one plaintext entry was migrated.
    """
    d = Path(data_dir)
    counts = {"bitlocker": 0, "filevault": 0, "runbook": 0}

    # 1. BitLocker recovery keys in rmm_agents.json
    agents_path = d / "rmm_agents.json"
    if agents_path.exists():
        try:
            raw = json.loads(agents_path.read_text(encoding="utf-8"))
        except Exception as exc:
            if log:
                log(f"Secret migration skipped {agents_path.name}: {exc}")
            raw = None
        if isinstance(raw, dict) and isinstance(raw.get("agents"), dict):
            changed = False
            for ag in raw["agents"].values():
                if not isinstance(ag, dict):
                    continue
                val = ag.get("escrow_recovery_key")
                if isinstance(val, str) and val.strip() and not is_encrypted(val):
                    ag["escrow_recovery_key"] = encrypt_text(d, val.strip(), purpose="bitlocker-recovery-v1")
                    counts["bitlocker"] += 1
                    changed = True
            if changed:
                _atomic_write_json(agents_path, raw)

    # 2. FileVault recovery keys in rmm_filevault_escrow.json
    fv_path = d / "rmm_filevault_escrow.json"
    if fv_path.exists():
        try:
            raw_fv = json.loads(fv_path.read_text(encoding="utf-8"))
        except Exception as exc:
            if log:
                log(f"Secret migration skipped {fv_path.name}: {exc}")
            raw_fv = None
        if isinstance(raw_fv, dict):
            changed = False
            for rec in raw_fv.values():
                if not isinstance(rec, dict):
                    continue
                val = rec.get("recovery_key")
                if isinstance(val, str) and val.strip() and not is_encrypted(val):
                    rec["recovery_key"] = encrypt_text(d, val.strip(), purpose="filevault-recovery-v1")
                    counts["filevault"] += 1
                    changed = True
            if changed:
                _atomic_write_json(fv_path, raw_fv)

    # 3. Runbook wiki secrets in runbook_wiki.json
    wiki_path = d / "runbook_wiki.json"
    if wiki_path.exists():
        try:
            raw_wiki = json.loads(wiki_path.read_text(encoding="utf-8"))
        except Exception as exc:
            if log:
                log(f"Secret migration skipped {wiki_path.name}: {exc}")
            raw_wiki = None
        if isinstance(raw_wiki, list):
            changed = False
            for art in raw_wiki:
                if not isinstance(art, dict):
                    continue
                val = art.get("secret_snippet")
                if isinstance(val, str) and val.strip() and not is_encrypted(val):
                    art["secret_snippet"] = encrypt_text(d, val, purpose="runbook-secret-v1")
                    counts["runbook"] += 1
                    changed = True
            if changed:
                _atomic_write_json(wiki_path, raw_wiki)

    total = sum(counts.values())
    if total and log:
        log(
            f"Encrypted {total} legacy plaintext secret(s) at rest "
            f"(BitLocker: {counts['bitlocker']}, FileVault: {counts['filevault']}, runbooks: {counts['runbook']})"
        )
    return counts
