"""Reads a certificate a server showed, whether it is trusted or not.

ssl's getpeercert() gives an empty dict when the certificate was not verified, so a self-signed or expired one has no
dates there. Take the bytes with getpeercert(binary_form=True) and decode them here.
"""
from __future__ import annotations

import os
import ssl
import tempfile
import time
from typing import Any


def decode_certificate(der: bytes | None) -> dict[str, Any]:
    """The fields getpeercert() gives for a verified certificate (subject, issuer, notBefore, notAfter, subjectAltName)."""
    if not der:
        return {}
    path = ""
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False, encoding="ascii") as tf:
            path = tf.name
            tf.write(ssl.DER_cert_to_PEM_cert(der))
        return ssl._ssl._test_decode_cert(path) or {}  # type: ignore[attr-defined]
    except Exception:
        return {}
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def days_left(cert: dict[str, Any] | None) -> int | None:
    """Whole days until the certificate expires, negative once it has; None without a date."""
    try:
        return int((ssl.cert_time_to_seconds(str((cert or {})["notAfter"])) - time.time()) // 86400)
    except (KeyError, ValueError):
        return None


def expiry_text(what: str, days: int) -> str:
    """The text of an alert about a certificate or a domain."""
    return f"{what} expired {-days}d ago" if days < 0 else f"{what} expires in {days}d"
