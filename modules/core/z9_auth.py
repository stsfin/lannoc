#!/usr/bin/env python3
"""Z9 Control Center admin sign-in: PBKDF2-SHA256 PIN hashing with constant-time checks,
the 24-hour session token store (only SHA-256 hashes of tokens are kept on disk) and API key checks.
Zero-dependency (Python stdlib only).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import threading
import time
from pathlib import Path


class AuthManager:
    """Thread-safe PBKDF2-SHA256 PIN manager and 24-hour session token store."""

    PBKDF2_ITERATIONS = 200_000
    TOKEN_TTL_SEC = 86400

    def __init__(self, store_path: Path | None = None) -> None:
        self._lock = threading.Lock()
        self._store_path: Path | None = Path(store_path) if store_path else None
        self._tokens: dict[str, float] = {}
        self._load_persisted_tokens()

    @staticmethod
    def _hash_session_token(raw_tok: str) -> str:
        return hashlib.sha256(raw_tok.encode("utf-8")).hexdigest()

    def _load_persisted_tokens(self) -> None:
        if not self._store_path or not self._store_path.is_file():
            return
        try:
            raw = json.loads(self._store_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                now = time.time()
                for th, exp in raw.items():
                    if isinstance(th, str) and isinstance(exp, (int, float)) and float(exp) > now:
                        self._tokens[th] = float(exp)
        except Exception:
            pass

    def _save_persisted_tokens_locked(self) -> None:
        if not self._store_path:
            return
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._store_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._tokens), encoding="utf-8")
            tmp.replace(self._store_path)
        except Exception:
            pass

    @classmethod
    def hash_pin(cls, pin: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            pin.encode("utf-8"),
            salt,
            cls.PBKDF2_ITERATIONS,
        )
        salt_b64 = base64.b64encode(salt).decode("ascii")
        hash_b64 = base64.b64encode(digest).decode("ascii")
        return f"pbkdf2_sha256${salt_b64}${hash_b64}"

    @classmethod
    def verify_pin(cls, pin: str, pin_hash: str) -> bool:
        if not isinstance(pin, str) or not pin or not isinstance(pin_hash, str) or not pin_hash:
            return False
        parts = pin_hash.split("$")
        if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
            return False
        try:
            salt = base64.b64decode(parts[1], validate=True)
            expected = base64.b64decode(parts[2], validate=True)
        except (binascii.Error, ValueError):
            return False
        if len(salt) < 8 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            pin.encode("utf-8"),
            salt,
            cls.PBKDF2_ITERATIONS,
        )
        return hmac.compare_digest(actual, expected)

    def _prune_locked(self, now_ts: float) -> bool:
        expired = [tok for tok, exp in self._tokens.items() if exp <= now_ts]
        for tok in expired:
            del self._tokens[tok]
        return bool(expired)

    def issue_token(self) -> str:
        token = secrets.token_urlsafe(32)
        tok_h = self._hash_session_token(token)
        now_ts = time.time()
        with self._lock:
            self._prune_locked(now_ts)
            self._tokens[tok_h] = now_ts + self.TOKEN_TTL_SEC
            self._save_persisted_tokens_locked()
        return token

    def is_valid_token(self, token: str | None) -> bool:
        if not isinstance(token, str) or not token.strip():
            return False
        tok_h = self._hash_session_token(token.strip())
        now_ts = time.time()
        with self._lock:
            exp = self._tokens.get(tok_h)
            if exp is None:
                return False
            if exp <= now_ts:
                del self._tokens[tok_h]
                self._save_persisted_tokens_locked()
                return False
            return True

    def revoke_token(self, token: str | None) -> None:
        if not isinstance(token, str) or not token.strip():
            return
        tok_h = self._hash_session_token(token.strip())
        with self._lock:
            if self._tokens.pop(tok_h, None) is not None:
                self._save_persisted_tokens_locked()

    def revoke_others(self, token: str) -> int:
        """Ends every session but this one. Gives how many."""
        keep = self._hash_session_token(token.strip())
        with self._lock:
            self._prune_locked(time.time())
            ended = [t for t in self._tokens if t != keep]
            for t in ended:
                del self._tokens[t]
            self._save_persisted_tokens_locked()
        return len(ended)

    def clear_tokens(self) -> None:
        with self._lock:
            self._tokens.clear()
            self._save_persisted_tokens_locked()

    @staticmethod
    def hash_api_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    def set_api_key_hash(self, key_hash: str) -> None:
        with self._lock:
            self._api_key_hash = str(key_hash or "").strip().lower()

    def is_valid_api_key(self, raw_key: str | None) -> bool:
        if not isinstance(raw_key, str) or not raw_key.strip():
            return False
        cand_hash = self.hash_api_key(raw_key.strip())
        with self._lock:
            expected = getattr(self, "_api_key_hash", "")
        if not expected:
            return False
        return hmac.compare_digest(cand_hash, expected)
