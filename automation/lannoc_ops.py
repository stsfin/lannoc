#!/usr/bin/env python3
"""
Extended operations module for LAN Network Map (zero-dependency Python 3.12 stdlib):
- AuthManager: PBKDF2-SHA256 admin PIN hashing, constant-time verify, 24h token store
- ImageStore: strict image upload/serve/delete under DATA_DIR/images with magic-byte & SVG checks
- Diagnostics: strict IPv4 ping burst, parallel TCP port scan, reverse DNS
- WanLatencyMonitor: rolling 120-sample gateway/WAN/DNS latency & jitter tracker
- Node Metrics: Prometheus Node Exporter (:9100), PrusaLink, and TrueNAS pool probes
"""

from __future__ import annotations

import base64
import binascii
import collections
import concurrent.futures
import datetime
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import ssl
import sys
import struct
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

DIAG_PORTS: tuple[int, ...] = (
    21, 22, 23, 25, 53, 80, 111, 139, 443, 445, 515, 548, 631,
    1883, 3000, 3389, 5000, 8000, 8008, 8080, 8123, 8443, 9000, 9090, 9100, 32400,
)
DIAG_PORT_SET = frozenset(DIAG_PORTS)

PING_RTT_RE = re.compile(r"time[=<]([0-9.]+)\s*ms", re.IGNORECASE)
IMAGE_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.(?:jpg|jpeg|png|webp|svg)$")
DATA_URL_RE = re.compile(
    r"^data:image/(jpeg|jpg|png|webp|svg\+xml)(?:;charset=[^;,]+)?(;base64)?,(.*)$",
    re.IGNORECASE | re.DOTALL,
)
PROM_LINE_RE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[Nn]a[Nn]|[+-]?[Ii]nf)"
)

SVG_BLOCKED_TAG_PAIRS = re.compile(
    r"<\s*(script|foreignObject|iframe|object|embed)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
SVG_BLOCKED_SELF_TAGS = re.compile(
    r"<\s*(?:script|foreignObject|iframe|object|embed)\b[^>]*?/?>",
    re.IGNORECASE | re.DOTALL,
)
SVG_DOCTYPE_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b[^>]*>", re.IGNORECASE | re.DOTALL)
SVG_ON_ATTR_RE = re.compile(
    r"""\s+on[a-zA-Z0-9_-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>/]+)""",
    re.IGNORECASE | re.DOTALL,
)
SVG_DANGEROUS_URI_RE = re.compile(
    r"(?:javascript|vbscript)\s*:|data\s*:\s*text/html",
    re.IGNORECASE,
)

IMAGE_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


class ImageValidationError(ValueError):
    """Raised when an image filename or payload fails validation."""


class OpsNodeNotFoundError(LookupError):
    """Raised when a targeted node ID is missing from topology."""



def _make_ssl_ctx(insecure: bool) -> ssl.SSLContext:
    """TLS context for router APIs; self-signed certificates are allowed when insecure."""
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx

def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def _redact_secret(text: str, secret: str = "") -> str:
    cleaned = str(text or "")
    if secret and len(secret) >= 3:
        cleaned = cleaned.replace(secret, "***")
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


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


class ImageStore:
    """Thread-safe local device/floorplan image storage inside DATA_DIR/images."""

    MAX_IMAGE_BYTES = 2 * 1024 * 1024

    def __init__(self, images_dir: Path) -> None:
        self.images_dir = images_dir
        self._lock = threading.Lock()

    def _validate_filename(self, filename: str) -> Path:
        if not isinstance(filename, str) or not IMAGE_NAME_RE.match(filename) or ".." in filename:
            raise ImageValidationError("Invalid image filename")
        base_resolved = self.images_dir.resolve()
        candidate = self.images_dir / filename
        if candidate.is_symlink():
            raise ImageValidationError("Image path cannot be a symlink")
        if candidate.resolve().parent != base_resolved:
            raise ImageValidationError("Invalid image path")
        return candidate

    @staticmethod
    def _sanitize_svg(svg_text: str) -> str:
        cleaned = svg_text.replace("\x00", "")
        cleaned = SVG_DOCTYPE_RE.sub("", cleaned)
        cleaned = SVG_BLOCKED_TAG_PAIRS.sub("", cleaned)
        cleaned = SVG_BLOCKED_SELF_TAGS.sub("", cleaned)
        cleaned = SVG_ON_ATTR_RE.sub("", cleaned)
        cleaned = SVG_DANGEROUS_URI_RE.sub("#blocked:", cleaned)
        if not re.search(r"<\s*svg\b", cleaned, re.IGNORECASE):
            raise ImageValidationError("SVG payload does not contain an <svg> element")
        return cleaned

    def save_data_url(self, data_url: Any, prefix: Any = "device") -> dict[str, Any]:
        if not isinstance(data_url, str) or not data_url.strip():
            raise ImageValidationError("dataUrl is required")

        raw_url = data_url.strip()
        m = DATA_URL_RE.match(raw_url)
        if not m:
            raise ImageValidationError("Unsupported image dataUrl format")

        subtype = m.group(1).lower()
        is_base64 = bool(m.group(2))
        payload = m.group(3)

        if is_base64:
            compact = re.sub(r"\s+", "", payload)
            if len(compact) > 3_000_000:
                raise ImageValidationError("Image exceeds 2 MB limit")
            try:
                raw_bytes = base64.b64decode(compact, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ImageValidationError("Invalid base64 image data") from exc
        else:
            if subtype != "svg+xml":
                raise ImageValidationError("Non-SVG images must use base64 encoding")
            if len(payload) > 3_000_000:
                raise ImageValidationError("Image exceeds 2 MB limit")
            raw_bytes = urllib.parse.unquote_to_bytes(payload)

        if not raw_bytes or len(raw_bytes) > self.MAX_IMAGE_BYTES:
            raise ImageValidationError("Decoded image must be between 1 byte and 2 MB")

        if subtype in ("jpeg", "jpg"):
            if not raw_bytes.startswith(b"\xff\xd8\xff"):
                raise ImageValidationError("Invalid JPEG magic bytes")
            ext = "jpg"
        elif subtype == "png":
            if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ImageValidationError("Invalid PNG magic bytes")
            ext = "png"
        elif subtype == "webp":
            if len(raw_bytes) < 12 or raw_bytes[:4] != b"RIFF" or raw_bytes[8:12] != b"WEBP":
                raise ImageValidationError("Invalid WebP magic bytes")
            ext = "webp"
        elif subtype == "svg+xml":
            try:
                svg_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ImageValidationError("SVG image must be valid UTF-8") from exc
            sanitized = self._sanitize_svg(svg_text)
            raw_bytes = sanitized.encode("utf-8")
            if len(raw_bytes) > self.MAX_IMAGE_BYTES:
                raise ImageValidationError("Sanitized SVG exceeds 2 MB limit")
            ext = "svg"
        else:
            raise ImageValidationError("Unsupported image type")

        raw_prefix = str(prefix).lower() if prefix is not None else "device"
        clean_prefix = re.sub(r"[^a-z0-9_-]", "", raw_prefix)[:32] or "device"
        filename = f"{clean_prefix}-{secrets.token_hex(4)}.{ext}"

        with self._lock:
            self.images_dir.mkdir(parents=True, exist_ok=True)
            dest = self._validate_filename(filename)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{clean_prefix}.",
                suffix=".tmp",
                dir=str(self.images_dir),
            )
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(raw_bytes)
                os.replace(tmp_name, dest)
            except Exception:
                if os.path.exists(tmp_name):
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
                raise

        return {
            "ok": True,
            "filename": filename,
            "url": f"/api/images/{filename}",
            "sizeBytes": len(raw_bytes),
        }

    def read_image(self, filename: str) -> tuple[bytes, str]:
        target = self._validate_filename(filename)
        if not target.exists() or not target.is_file() or target.is_symlink():
            raise FileNotFoundError("Image not found")
        suffix = target.suffix.lower()
        content_type = IMAGE_MIME_TYPES.get(suffix)
        if not content_type:
            raise ImageValidationError("Unsupported image extension")
        return target.read_bytes(), content_type

    def delete_image(self, filename: Any) -> bool:
        if not isinstance(filename, str) or not filename.strip():
            raise ImageValidationError("filename is required")
        target = self._validate_filename(filename.strip())
        with self._lock:
            if target.exists() and target.is_file() and not target.is_symlink():
                target.unlink()
                return True
            return False


def validate_ipv4(raw_ip: Any) -> str:
    """Strictly validate an IPv4 address string and return canonical dotted-quad text."""
    if not isinstance(raw_ip, str):
        raise ValueError("Valid IPv4 address string is required")
    cleaned = raw_ip.strip()
    if not cleaned:
        raise ValueError("Valid IPv4 address string is required")
    addr = ipaddress.IPv4Address(cleaned)
    return str(addr)


def run_ping_burst(
    ip: str,
    *,
    count: int = 5,
    timeout_sec: int = 1,
    interval_sec: float = 0.2,
) -> dict[str, Any]:
    """Run an ICMP ping burst using list-arg subprocess and compute latency + jitter stats."""
    safe_ip = validate_ipv4(ip)
    cmd = [
        "ping",
        "-c", str(max(1, int(count))),
        "-W", str(max(1, int(timeout_sec))),
        "-i", f"{max(0.2, float(interval_sec)):.1f}",
        safe_ip,
    ]
    proc_timeout = max(3.0, count * (timeout_sec + interval_sec) + 2.0)
    stdout_text = ""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=proc_timeout,
        )
        stdout_text = proc.stdout or ""
    except subprocess.TimeoutExpired as exc:
        if exc.stdout:
            stdout_text = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else str(exc.stdout)
    except OSError as exc:
        raise RuntimeError(f"Failed to execute ping: {exc}") from exc

    rtts: list[float] = []
    for line in stdout_text.splitlines():
        m = PING_RTT_RE.search(line)
        if m:
            rtts.append(round(float(m.group(1)), 2))

    sent = max(1, int(count))
    received = len(rtts)
    loss_pct = round(max(0.0, ((sent - received) / sent) * 100.0), 1)
    if rtts:
        min_ms: float | None = round(min(rtts), 2)
        max_ms: float | None = round(max(rtts), 2)
        avg_ms: float | None = round(sum(rtts) / len(rtts), 2)
        if len(rtts) >= 2:
            diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
            jitter_ms: float | None = round(sum(diffs) / len(diffs), 2)
        else:
            jitter_ms = 0.0
    else:
        min_ms = None
        max_ms = None
        avg_ms = None
        jitter_ms = None

    return {
        "ip": safe_ip,
        "sent": sent,
        "received": received,
        "lossPct": loss_pct,
        "minMs": min_ms,
        "avgMs": avg_ms,
        "maxMs": max_ms,
        "jitterMs": jitter_ms,
        "rtts": rtts,
    }


def _scan_tcp_port(ip: str, port: int, timeout_sec: float = 0.45) -> int | None:
    try:
        with socket.create_connection((ip, port), timeout=timeout_sec):
            return port
    except OSError:
        return None


def _inspect_tls_cert(ip_norm: str) -> dict[str, Any]:
    """Connect to common HTTPS ports on ip_norm and decode the X.509 certificate (including self-signed)."""
    ports_to_try = (443, 8443, 8006, 9443, 6443, 5001, 3000)
    last_err = ""
    for port in ports_to_try:
        try:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with socket.create_connection((ip_norm, port), timeout=2.0) as sock:
                with ctx.wrap_socket(sock, server_hostname=ip_norm) as ssock:
                    der = ssock.getpeercert(binary_form=True)
                    tls_ver = ssock.version() or "TLS"
                    cipher_info = ssock.cipher()
                    cipher = cipher_info[0] if cipher_info else ""
            if not der:
                continue
            cert_dict: dict[str, Any] = {}
            pem = ssl.DER_cert_to_PEM_cert(der)
            # Decode X.509 fields using Python stdlib _ssl._test_decode_cert
            tmp_path = ""
            try:
                with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False, encoding="utf-8") as tf:
                    tf.write(pem)
                    tmp_path = tf.name
                cert_dict = ssl._ssl._test_decode_cert(tmp_path) or {}
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

            def _flat_name(tuples: Any) -> str:
                parts: list[str] = []
                for rdn in (tuples or ()):
                    for k, v in (rdn or ()):
                        if k in ("commonName", "organizationName"):
                            parts.append(str(v))
                return " / ".join(dict.fromkeys(parts)) if parts else ""

            subject = _flat_name(cert_dict.get("subject"))
            issuer = _flat_name(cert_dict.get("issuer"))
            not_before = str(cert_dict.get("notBefore") or "")
            not_after = str(cert_dict.get("notAfter") or "")
            days_left: int | None = None
            if not_after:
                try:
                    exp_ts = ssl.cert_time_to_seconds(not_after)
                    days_left = int(math.floor((exp_ts - time.time()) / 86400.0))
                except Exception:
                    days_left = None
            sans = [str(v) for k, v in (cert_dict.get("subjectAltName") or ()) if k in ("DNS", "IP Address")][:12]
            self_signed = bool(subject and issuer and subject == issuer)
            return {
                "ok": True,
                "mode": "ssl",
                "ip": ip_norm,
                "found": True,
                "port": port,
                "tlsVersion": tls_ver,
                "cipher": cipher,
                "subject": subject or ip_norm,
                "issuer": issuer or "Unknown",
                "notBefore": not_before,
                "notAfter": not_after,
                "daysLeft": days_left,
                "selfSigned": self_signed,
                "sans": sans,
            }
        except Exception as exc:
            last_err = str(exc)
            continue
    return {
        "ok": True,
        "mode": "ssl",
        "ip": ip_norm,
        "found": False,
        "error": last_err or "No HTTPS/TLS service responded on standard ports (443, 8443, 8006, 9443, 6443, 5001)",
    }


def run_diagnostics(raw_ip: Any, raw_mode: Any) -> dict[str, Any]:
    """Execute ping, parallel TCP port scan, reverse DNS, traceroute, SSL inspect, or throughput test."""
    ip_norm = validate_ipv4(raw_ip)
    mode = str(raw_mode or "").strip().lower()
    if mode not in ("ping", "ports", "dns", "traceroute", "speedtest", "ssl"):
        raise ValueError("Invalid diagnostics mode (expected 'ping', 'ports', 'dns', 'traceroute', 'speedtest', or 'ssl')")

    if mode == "ssl":
        return _inspect_tls_cert(ip_norm)

    if mode == "ping":
        res = run_ping_burst(ip_norm, count=5, timeout_sec=1, interval_sec=0.2)
        return {"ok": True, "mode": "ping", **res}

    if mode == "ports":
        t0 = time.monotonic()
        open_ports: list[int] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(DIAG_PORTS)) as pool:
            futures = [pool.submit(_scan_tcp_port, ip_norm, p, 0.45) for p in DIAG_PORTS]
            for fut in concurrent.futures.as_completed(futures):
                port_hit = fut.result()
                if port_hit is not None:
                    open_ports.append(port_hit)
        open_ports.sort()
        duration_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": True,
            "mode": "ports",
            "ip": ip_norm,
            "openPorts": open_ports,
            "scannedCount": len(DIAG_PORTS),
            "durationMs": duration_ms,
        }

    if mode == "traceroute":
        cmd = ["traceroute", "-n", "-m", "15", "-w", "1", ip_norm] if sys.platform != "win32" else ["tracert", "-d", "-h", "15", "-w", "500", ip_norm]
        hops: list[dict[str, Any]] = []
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=14)
            for line in (proc.stdout or "").splitlines():
                m = re.match(r"^\s*(\d+)\s+(.*)$", line)
                if not m:
                    continue
                hop_num = int(m.group(1))
                rest = m.group(2).strip()
                ip_m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})", rest)
                rtt_m = re.search(r"(\d+(?:\.\d+)?)\s*ms", rest)
                hops.append({
                    "hop": hop_num,
                    "ip": ip_m.group(1) if ip_m else "*",
                    "rttMs": float(rtt_m.group(1)) if rtt_m else None,
                })
        except Exception:
            pass
        return {"ok": True, "mode": "traceroute", "ip": ip_norm, "hops": hops}

    if mode == "speedtest":
        # Probe HTTP throughput on common homelab ports + check iperf3 (:5201)
        iperf_open = _scan_tcp_port(ip_norm, 5201, 0.35) is not None
        tested_port = None
        mbps = None
        total_bytes = 0
        elapsed_ms = 0
        for p in (80, 8080, 8123, 9100, 32400, 3000):
            if _scan_tcp_port(ip_norm, p, 0.25) is None:
                continue
            tested_port = p
            t0 = time.monotonic()
            try:
                for _ in range(4):
                    req = urllib.request.Request(f"http://{ip_norm}:{p}/", method="GET")
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        chunk = resp.read(262144)
                        total_bytes += len(chunk)
                dt = max(0.005, time.monotonic() - t0)
                elapsed_ms = int(dt * 1000)
                mbps = round((total_bytes * 8) / (dt * 1_000_000), 2)
                break
            except Exception:
                continue
        return {
            "ok": True,
            "mode": "speedtest",
            "ip": ip_norm,
            "testedPort": tested_port,
            "bytesRead": total_bytes,
            "durationMs": elapsed_ms,
            "mbps": mbps,
            "iperf3Open": iperf_open,
        }

    # mode == "dns"
    hostname = ""
    aliases: list[str] = []
    try:
        host, alias_list, _addrs = socket.gethostbyaddr(ip_norm)
        hostname = str(host or "")
        aliases = [str(a) for a in (alias_list or []) if a]
    except OSError:
        hostname = ""
        aliases = []
    return {
        "ok": True,
        "mode": "dns",
        "ip": ip_norm,
        "hostname": hostname,
        "aliases": aliases,
    }


class WanLatencyMonitor:
    """Thread-safe rolling 120-sample monitor for gateway ping, WAN ping, and DNS timing."""

    WAN_TARGET = "1.1.1.1"
    DNS_TEST_HOST = "cloudflare.com"

    def __init__(
        self,
        enabled_getter: Callable[[], bool],
        gateway_getter: Callable[[], str],
        max_samples: int = 120,
    ) -> None:
        self._enabled_getter = enabled_getter
        self._gateway_getter = gateway_getter
        self._history: collections.deque[dict[str, Any]] = collections.deque(maxlen=max(1, int(max_samples)))
        self._data_lock = threading.Lock()
        self._sample_lock = threading.Lock()

    @staticmethod
    def _measure_dns(host: str) -> float | None:
        t0 = time.monotonic()
        try:
            socket.getaddrinfo(host, 443)
            return round((time.monotonic() - t0) * 1000.0, 2)
        except OSError:
            return None

    @staticmethod
    def _safe_ping_3(ip: str) -> dict[str, Any]:
        try:
            return run_ping_burst(ip, count=3, timeout_sec=1, interval_sec=0.2)
        except Exception:
            return {"avgMs": None, "jitterMs": None, "lossPct": 100.0}

    def sample_now(self) -> dict[str, Any]:
        with self._sample_lock:
            gw_raw = ""
            try:
                gw_raw = self._gateway_getter() or ""
            except Exception:
                gw_raw = ""
            try:
                gw_ip = validate_ipv4(gw_raw)
            except ValueError:
                gw_ip = "192.168.0.1"

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                fut_gw = pool.submit(self._safe_ping_3, gw_ip)
                fut_wan = pool.submit(self._safe_ping_3, self.WAN_TARGET)
                fut_dns = pool.submit(self._measure_dns, self.DNS_TEST_HOST)
                gw_res = fut_gw.result()
                wan_res = fut_wan.result()
                dns_ms = fut_dns.result()

            sample = {
                "ts": _now_iso(),
                "gwIp": gw_ip,
                "gwMs": gw_res.get("avgMs"),
                "gwLossPct": gw_res.get("lossPct"),
                "wanTarget": self.WAN_TARGET,
                "wanMs": wan_res.get("avgMs"),
                "wanJitterMs": wan_res.get("jitterMs"),
                "wanLossPct": wan_res.get("lossPct"),
                "dnsMs": dns_ms,
            }
            with self._data_lock:
                self._history.append(sample)
            return dict(sample)

    def snapshot(self) -> dict[str, Any]:
        """Return latest latency sample normalized with `internetMs` and `lossPct` keys."""
        with self._data_lock:
            current = dict(self._history[-1]) if self._history else None
        if not current:
            return {}
        return {
            **current,
            "internetMs": current.get("wanMs"),
            "lossPct": current.get("wanLossPct"),
        }

    def get_status(self, refresh: bool = False) -> dict[str, Any]:
        enabled = bool(self._enabled_getter())
        with self._data_lock:
            has_current = len(self._history) > 0
        if refresh or (enabled and not has_current):
            self.sample_now()

        with self._data_lock:
            hist = [dict(s) for s in self._history]
            current = dict(hist[-1]) if hist else None
        return {
            "ok": True,
            "enabled": enabled,
            "current": current,
            "history": hist,
        }


def _build_base_url(raw_host: str, default_scheme: str) -> tuple[str, str]:
    cleaned = (raw_host or "").strip().rstrip("/")
    if not cleaned:
        return "", ""
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = f"{default_scheme}://{cleaned}"
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return "", ""
    base_url = f"{parsed.scheme}://{parsed.netloc}"
    return base_url, (parsed.hostname or "").strip().lower()


def _http_get_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_sec: float = 2.0,
    insecure_ssl: bool = False,
    secret_to_redact: str = "",
) -> str:
    req_headers = {"User-Agent": "LanMap-Metrics/1.0", **(headers or {})}
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    ctx: ssl.SSLContext | None = None
    if url.lower().startswith("https://") and insecure_ssl:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(_redact_secret(str(exc), secret_to_redact)) from exc


def _parse_prom_labels(raw_labels: str | None) -> dict[str, str]:
    labels: dict[str, str] = {}
    if not raw_labels:
        return labels
    for m in re.finditer(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"', raw_labels):
        labels[m.group(1)] = m.group(2)
    return labels


def _probe_node_exporter(ip: str, timeout_sec: float = 1.5) -> dict[str, Any] | None:
    try:
        text = _http_get_text(f"http://{ip}:9100/metrics", timeout_sec=timeout_sec)
    except Exception:
        return None

    cpu_load1: float | None = None
    mem_total: float | None = None
    mem_avail: float | None = None
    root_fs_candidates: list[tuple[float, float]] = []  # (size, avail)
    fs_sizes: dict[str, float] = {}
    fs_avails: dict[str, float] = {}
    temps: list[float] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = PROM_LINE_RE.match(stripped)
        if not m:
            continue
        name, raw_labels, raw_val = m.group(1), m.group(2), m.group(3)
        val = _to_float(raw_val)
        if val is None:
            continue

        if name == "node_load1":
            cpu_load1 = round(val, 2)
        elif name == "node_memory_MemTotal_bytes":
            mem_total = val
        elif name == "node_memory_MemAvailable_bytes":
            mem_avail = val
        elif name in ("node_filesystem_size_bytes", "node_filesystem_avail_bytes"):
            labels = _parse_prom_labels(raw_labels)
            if labels.get("mountpoint") == "/" and labels.get("fstype") != "rootfs":
                key = f"{labels.get('device', '')}|{labels.get('fstype', '')}"
                if name == "node_filesystem_size_bytes":
                    fs_sizes[key] = val
                else:
                    fs_avails[key] = val
        elif name in ("node_hwmon_temp_celsius", "node_thermal_zone_temp"):
            temp_c = val / 1000.0 if 1000.0 <= val <= 150000.0 else val
            if 0.0 < temp_c < 150.0:
                temps.append(round(temp_c, 1))

    for key, sz in fs_sizes.items():
        if key in fs_avails and sz > 0:
            root_fs_candidates.append((sz, fs_avails[key]))

    out: dict[str, Any] = {}
    if cpu_load1 is not None:
        out["cpuLoad1"] = cpu_load1
    if mem_total is not None and mem_avail is not None and mem_total > 0:
        mem_pct = max(0.0, min(100.0, ((mem_total - mem_avail) / mem_total) * 100.0))
        out["memPct"] = round(mem_pct, 1)
    if root_fs_candidates:
        fs_size, fs_avail = max(root_fs_candidates, key=lambda pair: pair[0])
        if fs_size > 0:
            disk_pct = max(0.0, min(100.0, ((fs_size - fs_avail) / fs_size) * 100.0))
            out["diskPct"] = round(disk_pct, 1)
    if temps:
        out["tempC"] = max(temps)
    return out or None


def _probe_windows_powershell_ssh(host: str, port: int, user: str, password: str, timeout_sec: float = 5.0) -> dict[str, Any] | None:
    """Run Get-Counter / Get-CimInstance over SSH (port 22) using sshpass + ssh."""
    if not host or not user or not password:
        return None
    ps_cmd = (
        "$cpu=[math]::Round((Get-Counter '\\Processor(_Total)\\% Processor Time').CounterSamples[0].CookedValue,2);"
        "$os=Get-CimInstance Win32_OperatingSystem;"
        "$mem=[math]::Round((($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/$os.TotalVisibleMemorySize)*100,1);"
        "$disks=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'|ForEach-Object{$sz=[double]$_.Size;$fr=[double]$_.FreeSpace;$up=if($sz -gt 0){[math]::Round((($sz-$fr)/$sz)*100,1)}else{0};@{drive=[string]$_.DeviceID;sizeGb=[math]::Round($sz/1GB,1);freeGb=[math]::Round($fr/1GB,1);usedPct=$up}});"
        "$dp=($disks|Where-Object{$_.drive -eq 'C:'}|Select-Object -First 1).usedPct;"
        "$svcs=@(Get-Service -Name 'sshd','LanmanServer','W32Time','vmms','docker' -ErrorAction SilentlyContinue|ForEach-Object{@{name=$_.Name;state=[string]$_.Status}});"
        "$tz=Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue|Select-Object -First 1;"
        "$tc=if($tz){[math]::Round(($tz.CurrentTemperature-2732)/10.0,1)}else{$null};"
        "@{osKind='windows';cpuLoad1=$cpu;memPct=$mem;diskPct=$dp;tempC=$tc;disks=$disks;services=$svcs}|ConvertTo-Json -Depth 4 -Compress"
    )
    encoded = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
    env = dict(os.environ)
    env["SSHPASS"] = password
    safe_user = re.sub(r"[^A-Za-z0-9._@-]", "", str(user or "")).lstrip("-") or "Administrator"
    cmd = [
        "sshpass", "-e", "ssh",
        "-p", str(port),
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", f"ConnectTimeout={max(2, int(timeout_sec))}",
        "-o", "PubkeyAuthentication=no",
        "--",
        f"{safe_user}@{host}",
        f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded}",
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout_sec + 3.0)
    if proc.returncode != 0:
        err_msg = _redact_secret((proc.stderr or proc.stdout or f"SSH exit {proc.returncode}").strip(), password)
        raise RuntimeError(err_msg)
    raw_out = (proc.stdout or "").strip()
    start_idx = raw_out.find("{")
    if start_idx < 0:
        raise RuntimeError(f"Unexpected PowerShell output: {raw_out[:120]}")
    parsed = json.loads(raw_out[start_idx:])
    out: dict[str, Any] = {"osKind": "windows"}
    for k in ("cpuLoad1", "memPct", "diskPct", "tempC"):
        if parsed.get(k) is not None:
            out[k] = float(parsed[k])
    if isinstance(parsed.get("disks"), list):
        out["disks"] = [d for d in parsed["disks"] if isinstance(d, dict)]
    elif isinstance(parsed.get("disks"), dict):
        out["disks"] = [parsed["disks"]]
    if isinstance(parsed.get("services"), list):
        out["services"] = [s for s in parsed["services"] if isinstance(s, dict)]
    elif isinstance(parsed.get("services"), dict):
        out["services"] = [parsed["services"]]
    return out or None


def _probe_windows_exporter(host_or_url: str, port: int = 22, timeout_sec: float = 1.8, user: str = "", password: str = "") -> dict[str, Any] | None:
    """Probe Windows Server via SSH PowerShell (`Get-Counter`), windows_exporter (:9182), or LibreHardwareMonitor (:8085)."""
    raw_h = str(host_or_url or "").strip().rstrip("/")
    if not raw_h:
        return None
    p = max(1, min(65535, int(port or 22)))
    if user and password and p in (22, 2222) and not re.match(r"^https?://", raw_h, re.IGNORECASE):
        try:
            res = _probe_windows_powershell_ssh(raw_h, p, user, password, timeout_sec=5.0)
            if res:
                return res
        except Exception:
            pass
    base = raw_h if re.match(r"^https?://", raw_h, re.IGNORECASE) else f"http://{raw_h}:{p}"

    try:
        text = _http_get_text(f"{base}/metrics", timeout_sec=timeout_sec)
        mem_total: float | None = None
        mem_free: float | None = None
        c_size: float | None = None
        c_free: float | None = None
        proc_q: float | None = None
        temps: list[float] = []

        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            m = PROM_LINE_RE.match(s)
            if not m:
                continue
            name, raw_labels, raw_val = m.group(1), m.group(2), m.group(3)
            val = _to_float(raw_val)
            if val is None:
                continue
            if name in ("windows_memory_physical_total_bytes", "windows_cs_physical_memory_bytes"):
                mem_total = val
            elif name in ("windows_memory_available_bytes", "windows_os_physical_memory_free_bytes"):
                mem_free = val
            elif name == "windows_logical_disk_size_bytes":
                lbl = _parse_prom_labels(raw_labels)
                if lbl.get("volume", "").upper().startswith("C"):
                    c_size = val
            elif name == "windows_logical_disk_free_bytes":
                lbl = _parse_prom_labels(raw_labels)
                if lbl.get("volume", "").upper().startswith("C"):
                    c_free = val
            elif name == "windows_system_processor_queue_length":
                proc_q = round(val, 2)
            elif name == "windows_thermalzone_temperature_celsius" and -20.0 < val < 150.0:
                temps.append(val)

        out: dict[str, Any] = {}
        if proc_q is not None:
            out["cpuLoad1"] = proc_q
        if mem_total and mem_total > 0 and mem_free is not None:
            out["memPct"] = round(max(0.0, min(100.0, ((mem_total - mem_free) / mem_total) * 100.0)), 1)
        if c_size and c_size > 0 and c_free is not None:
            out["diskPct"] = round(max(0.0, min(100.0, ((c_size - c_free) / c_size) * 100.0)), 1)
        if temps:
            out["tempC"] = round(max(temps), 1)
        if out:
            return out
    except Exception:
        pass

    try:
        raw_j = _http_get_text(f"{base}/data.json", timeout_sec=timeout_sec)
        tree = json.loads(raw_j)
        out_ohm: dict[str, Any] = {}
        stack = [tree] if isinstance(tree, dict) else []
        while stack:
            cur = stack.pop()
            if not isinstance(cur, dict):
                continue
            txt = str(cur.get("Text") or "")
            val_s = str(cur.get("Value") or "")
            m_num = re.search(r"(-?\d+(?:[.,]\d+)?)", val_s)
            if m_num:
                num = float(m_num.group(1).replace(",", "."))
                if ("CPU Total" in txt or "Processor Time" in txt) and "cpuLoad1" not in out_ohm:
                    out_ohm["cpuLoad1"] = round(num, 2)
                elif ("CPU Package" in txt or "Core (Tctl" in txt) and ("°C" in val_s or "C" in val_s) and "tempC" not in out_ohm:
                    out_ohm["tempC"] = round(num, 1)
                elif txt == "Memory" and "%" in val_s and "memPct" not in out_ohm:
                    out_ohm["memPct"] = round(num, 1)
            for ch in (cur.get("Children") or []):
                if isinstance(ch, dict):
                    stack.append(ch)
        if out_ohm:
            return out_ohm
    except Exception:
        pass
    return None


def _probe_prusalink(base_url: str, api_key: str) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["X-Api-Key"] = api_key

    # 1. Try PrusaLink v1 /api/v1/status
    try:
        raw = _http_get_text(
            f"{base_url}/api/v1/status",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            printer = data.get("printer") if isinstance(data.get("printer"), dict) else data
            job = data.get("job") if isinstance(data.get("job"), dict) else {}
            state = str(printer.get("state") or "").strip()
            out: dict[str, Any] = {}
            if state:
                out["printerState"] = state
            progress = _to_float(job.get("progress"))
            if progress is not None:
                out["jobProgress"] = round(progress, 1)
            nozzle = _to_float(printer.get("temp_nozzle"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(printer.get("temp_bed"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception:
        pass

    # 2. Fallback to /api/printer
    try:
        raw = _http_get_text(
            f"{base_url}/api/printer",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            state_obj = data.get("state") if isinstance(data.get("state"), dict) else {}
            temp_obj = data.get("temperature") if isinstance(data.get("temperature"), dict) else {}
            tool0 = temp_obj.get("tool0") if isinstance(temp_obj.get("tool0"), dict) else {}
            bed_obj = temp_obj.get("bed") if isinstance(temp_obj.get("bed"), dict) else {}
            out = {}
            state = str(state_obj.get("text") or "").strip()
            if state:
                out["printerState"] = state
            nozzle = _to_float(tool0.get("actual"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(bed_obj.get("actual"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception:
        pass

    return None


def _ws_send_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def _ws_recv_text(sock: socket.socket) -> str:
    def _read_exact(cnt: int) -> bytes:
        buf = bytearray()
        while len(buf) < cnt:
            chunk = sock.recv(cnt - len(buf))
            if not chunk:
                raise ConnectionError("WebSocket closed")
            buf.extend(chunk)
        return bytes(buf)

    while True:
        b1, b2 = _read_exact(2)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", _read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", _read_exact(8))[0]
        mask_key = _read_exact(4) if masked else b""
        data = _read_exact(length)
        if masked:
            data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
        if opcode == 0x8:
            raise ConnectionError("WebSocket close frame")
        if opcode == 0x9:  # ping -> pong
            pong = bytearray([0x8A, 0x80]) + os.urandom(4)
            sock.sendall(bytes(pong))
            continue
        if opcode in (0x1, 0x0):
            return data.decode("utf-8", errors="replace")


def _truenas_ws_call(base_url: str, api_key: str, method: str = "pool.query", params: list[Any] | None = None) -> Any:
    """Call a TrueNAS 25.04+ JSON-RPC 2.0 method over WebSocket (`/api/current`)."""
    parsed = urllib.parse.urlparse(base_url)
    use_tls = parsed.scheme == "https"
    host = parsed.hostname or ""
    port = parsed.port or (443 if use_tls else 80)
    raw_sock = socket.create_connection((host, port), timeout=3.0)
    sock: socket.socket = raw_sock
    try:
        if use_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        sock.settimeout(3.0)
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET /api/current HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(req.encode("ascii"))
        resp_hdr = b""
        while b"\r\n\r\n" not in resp_hdr:
            chunk = sock.recv(4096)
            if not chunk:
                break
            resp_hdr += chunk
        status_line = resp_hdr.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
        if "101" not in status_line:
            raise RuntimeError(f"WebSocket handshake failed ({status_line})")
        if api_key:
            _ws_send_text(sock, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "auth.login_with_api_key", "params": [api_key]}))
            auth_resp = json.loads(_ws_recv_text(sock))
            if auth_resp.get("error"):
                raise RuntimeError(f"Auth error: {auth_resp['error'].get('message') or auth_resp['error']}")
            if auth_resp.get("result") is False:
                raise RuntimeError("TrueNAS API key rejected")
        _ws_send_text(sock, json.dumps({"jsonrpc": "2.0", "id": 2, "method": method, "params": params if params is not None else []}))
        pool_resp = json.loads(_ws_recv_text(sock))
        if pool_resp.get("error"):
            raise RuntimeError(f"{method} error: {pool_resp['error'].get('message') or pool_resp['error']}")
        return pool_resp.get("result")
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _truenas_ws_pool_query(base_url: str, api_key: str) -> list[dict[str, Any]]:
    res = _truenas_ws_call(base_url, api_key, "pool.query", [])
    return res if isinstance(res, list) else []


def _probe_truenas(base_url: str, api_key: str) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data: Any = None
    sys_info: dict[str, Any] = {}
    rep_temp: float | None = None
    try:
        raw = _http_get_text(
            f"{base_url}/api/v2.0/pool",
            headers=headers,
            timeout_sec=2.5,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        try:
            si_raw = _http_get_text(
                f"{base_url}/api/v2.0/system/info",
                headers=headers,
                timeout_sec=2.0,
                insecure_ssl=True,
                secret_to_redact=api_key,
            )
            si = json.loads(si_raw)
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
    except Exception:
        data = None
    if not isinstance(data, list):
        try:
            data = _truenas_ws_pool_query(base_url, api_key)
        except Exception:
            return None
        try:
            si = _truenas_ws_call(base_url, api_key, "system.info", [])
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
        try:
            now_epoch = int(datetime.datetime.now().timestamp())
            rep = _truenas_ws_call(
                base_url,
                api_key,
                "reporting.netdata_get_data",
                [[{"name": "cputemp"}], {"start": now_epoch - 180, "end": now_epoch, "aggregate": True}],
            )
            if isinstance(rep, list) and rep:
                r0 = rep[0] if isinstance(rep[0], dict) else {}
                rows = r0.get("data") if isinstance(r0.get("data"), list) else []
                for row in reversed(rows):
                    if isinstance(row, list) and len(row) > 1:
                        vals = [float(v) for v in row[1:] if isinstance(v, (int, float)) and math.isfinite(float(v))]
                        if vals:
                            rep_temp = round(sum(vals) / len(vals), 1)
                            break
        except Exception:
            pass

    pools: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        sz = item.get("size")
        alloc = item.get("allocated")
        free = item.get("free")
        scan = item.get("scan") if isinstance(item.get("scan"), dict) else {}
        pools.append({
            "name": str(item.get("name") or ""),
            "status": str(item.get("status") or ""),
            "healthy": bool(item.get("healthy")),
            "sizeBytes": int(sz) if isinstance(sz, (int, float)) else None,
            "allocatedBytes": int(alloc) if isinstance(alloc, (int, float)) else None,
            "freeBytes": int(free) if isinstance(free, (int, float)) else None,
            "scanState": str(scan.get("state") or ""),
            "scanErrors": int(scan.get("errors") or 0) if scan.get("errors") is not None else 0,
        })
    out: dict[str, Any] = {"osKind": "truenas", "pools": pools}
    try:
        disks_raw = _truenas_ws_call(base_url, api_key, "disk.query", [])
        if isinstance(disks_raw, list):
            out["diskCount"] = len(disks_raw)
    except Exception:
        pass
    loadavg = sys_info.get("loadavg") if isinstance(sys_info.get("loadavg"), list) else []
    if loadavg and isinstance(loadavg[0], (int, float)):
        out["cpuLoad1"] = round(float(loadavg[0]), 2)
    if rep_temp is not None:
        out["tempC"] = rep_temp
    return out


def _pick_target_node_id(
    nodes: list[dict[str, Any]],
    host_name: str,
    fallback_ids: tuple[str, ...],
    fallback_suffixes: tuple[str, ...],
    fallback_prefixes: tuple[str, ...] = (),
) -> str | None:
    if not host_name:
        return None
    for node in nodes:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        ips = [str(ip).strip().lower() for ip in (node.get("ips") or []) if str(ip).strip()]
        if host_name in ips:
            return str(node["id"])
    for node in nodes:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        nid = str(node["id"])
        ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
        if nid in fallback_ids or any(nid.startswith(pfx) for pfx in fallback_prefixes):
            return nid
        if any(ip.endswith(sfx) for ip in ips for sfx in fallback_suffixes):
            return nid
    return None


def plan_metrics_targets(
    topo: dict[str, Any],
    integrations_cfg: dict[str, Any],
    node_id: str | None = None,
) -> list[dict[str, Any]]:
    """Select target nodes and probe types from topology snapshot."""
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    target_id = str(node_id).strip() if node_id is not None and str(node_id).strip() else None

    if target_id is not None:
        matched = [n for n in nodes if isinstance(n, dict) and n.get("id") == target_id]
        if not matched:
            raise OpsNodeNotFoundError(f"Node not found: {target_id}")
        candidates = matched
    else:
        candidates = [n for n in nodes if isinstance(n, dict)]

    prusa_url, prusa_host_name = _build_base_url(str(integrations_cfg.get("prusaHost") or ""), "http")
    truenas_url, truenas_host_name = _build_base_url(str(integrations_cfg.get("truenasHost") or ""), "https")
    win_host_raw = str(integrations_cfg.get("windowsHost") or "").strip()
    win_port = int(integrations_cfg.get("windowsPort") or 22)
    win_user = str(integrations_cfg.get("windowsUser") or "").strip()
    win_pass = str(integrations_cfg.get("windowsPass") or "").strip()
    win_hosts = {h.strip().lower() for h in re.split(r"[,;\s]+", win_host_raw) if h.strip()}

    prusa_nid = _pick_target_node_id(nodes, prusa_host_name, ("iot-183",), (".183",)) if prusa_url else None
    truenas_nid = (
        _pick_target_node_id(nodes, truenas_host_name, ("srv-nas",), (".2", ".3"), ("nas-",))
        if truenas_url
        else None
    )

    jobs: list[dict[str, Any]] = []
    for node in candidates:
        nid = str(node.get("id") or "")
        if not nid:
            continue
        ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
        ports: set[int] = set()
        for raw_p in node.get("ports") or []:
            try:
                ports.add(int(raw_p))
            except (TypeError, ValueError):
                continue

        do_exporter = bool(ips) and (9100 in ports) and (target_id is not None or node.get("online") is True)
        do_prusa = bool(prusa_url) and (nid == prusa_nid)
        do_truenas = bool(truenas_url) and (nid == truenas_nid)
        matched_win_ip = next((ip for ip in ips if ip.lower() in win_hosts), "")
        do_windows = bool(matched_win_ip) or (bool(ips) and (9182 in ports) and (target_id is not None or node.get("online") is True))

        if do_exporter or do_prusa or do_truenas or do_windows:
            jobs.append({
                "nodeId": nid,
                "ip": ips[0] if ips else "",
                "doExporter": do_exporter,
                "doPrusa": do_prusa,
                "prusaUrl": prusa_url,
                "doTruenas": do_truenas,
                "truenasUrl": truenas_url,
                "doWindows": do_windows,
                "windowsHost": matched_win_ip or (ips[0] if ips else ""),
                "windowsPort": win_port,
                "windowsUser": win_user,
                "windowsPass": win_pass,
            })
    return jobs


def probe_metrics_targets(
    jobs: list[dict[str, Any]],
    integrations_cfg: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Run Node Exporter, PrusaLink, and TrueNAS metric probes in parallel."""
    if not jobs:
        return {}

    prusa_key = str(integrations_cfg.get("prusaApiKey") or "")
    truenas_key = str(integrations_cfg.get("truenasApiKey") or "")
    now_iso = _now_iso()

    def _run_job(job: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        nid = job["nodeId"]
        merged: dict[str, Any] = {}
        if job.get("doExporter") and job.get("ip"):
            exp_res = _probe_node_exporter(job["ip"], timeout_sec=1.5)
            if exp_res:
                merged.update(exp_res)
        if job.get("doPrusa") and job.get("prusaUrl"):
            prusa_res = _probe_prusalink(job["prusaUrl"], prusa_key)
            if prusa_res:
                merged.update(prusa_res)
        if job.get("doTruenas") and job.get("truenasUrl"):
            tn_res = _probe_truenas(job["truenasUrl"], truenas_key)
            if tn_res:
                merged.update(tn_res)
        if job.get("doWindows") and job.get("windowsHost"):
            win_res = _probe_windows_exporter(
                job["windowsHost"],
                int(job.get("windowsPort") or 22),
                user=str(job.get("windowsUser") or ""),
                password=str(job.get("windowsPass") or ""),
            )
            if win_res:
                merged.update(win_res)
        if not merged:
            return nid, None
        merged["updatedAt"] = now_iso
        return nid, merged

    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        futures = [pool.submit(_run_job, job) for job in jobs]
        for fut in concurrent.futures.as_completed(futures):
            try:
                nid, metrics = fut.result()
                if metrics is not None:
                    results[nid] = metrics
            except Exception:
                pass
    return results


def apply_metrics_results(topo: dict[str, Any], results: dict[str, dict[str, Any]]) -> int:
    """Attach probed metrics onto topology nodes and return count of updated nodes."""
    if not results:
        return 0
    updated = 0
    for node in topo.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        if nid in results:
            node["metrics"] = results[nid]
            updated += 1
    return updated


def _fetch_truenas_apps(base_url: str, api_key: str) -> list[dict[str, Any]] | None:
    """Query TrueNAS SCALE installed Docker Applications via JSON-RPC `app.query` or REST `/api/v2.0/app`."""
    apps_raw: Any = None
    try:
        apps_raw = _truenas_ws_call(base_url, api_key, "app.query", [])
    except Exception:
        apps_raw = None
    if not isinstance(apps_raw, list):
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            raw = _http_get_text(f"{base_url}/api/v2.0/app", headers=headers, timeout_sec=3.0, insecure_ssl=True, secret_to_redact=api_key)
            apps_raw = json.loads(raw)
        except Exception:
            apps_raw = None
    if not isinstance(apps_raw, list):
        return None
    out: list[dict[str, Any]] = []
    for app_item in apps_raw:
        if not isinstance(app_item, dict):
            continue
        app_name = str(app_item.get("name") or app_item.get("id") or "app")
        app_state = str(app_item.get("state") or "UNKNOWN")
        app_ver = str(app_item.get("human_version") or app_item.get("version") or "")
        upgrade_avail = bool(app_item.get("upgrade_available")) if "upgrade_available" in app_item else None
        portals_raw = app_item.get("portals") if isinstance(app_item.get("portals"), dict) else {}
        host_only = urllib.parse.urlparse(base_url).hostname or ""
        urls: list[str] = [str(u).strip() for u in portals_raw.values() if isinstance(u, str) and u.strip().startswith(("http://", "https://"))]
        aw = app_item.get("active_workloads") if isinstance(app_item.get("active_workloads"), dict) else {}
        used_ports_raw = aw.get("used_ports") if isinstance(aw.get("used_ports"), list) else []
        app_ports = sorted({int(p.get("host_port")) for p in used_ports_raw if isinstance(p, dict) and p.get("host_port")})
        if not urls and host_only and app_ports:
            urls = [f"http://{host_only}:{p}" for p in app_ports]
        cdetails = aw.get("container_details") if isinstance(aw.get("container_details"), list) else []
        if cdetails:
            for c in cdetails:
                if not isinstance(c, dict):
                    continue
                out.append({
                    "id": str(c.get("id") or "")[:12],
                    "name": str(c.get("service_name") or c.get("name") or app_name),
                    "image": str(c.get("image") or app_ver),
                    "state": str(c.get("state") or app_state).lower(),
                    "status": str(c.get("state") or app_state),
                    "stack": app_name,
                    "ports": app_ports,
                    "urls": urls,
                    "upgradeAvailable": upgrade_avail,
                })
        else:
            out.append({
                "id": str(app_item.get("id") or app_name)[:12],
                "name": app_name,
                "image": app_ver,
                "state": app_state.lower(),
                "status": app_state,
                "stack": app_name,
                "ports": app_ports,
                "urls": urls,
                "upgradeAvailable": upgrade_avail,
            })
    return out


def fetch_docker_containers(raw_ip: Any = "", truenas_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Query Docker Engine containers via TCP :2375, TrueNAS SCALE `app.query`, or local `/var/run/docker.sock`."""
    ip_norm = ""
    if raw_ip and str(raw_ip).strip():
        ip_norm = validate_ipv4(raw_ip)

    raw_json = ""
    source = ""
    if ip_norm:
        try:
            raw_json = _http_get_text(f"http://{ip_norm}:2375/containers/json?all=1", timeout_sec=2.0)
            source = f"tcp://{ip_norm}:2375"
        except Exception:
            raw_json = ""

    if not raw_json and truenas_cfg and isinstance(truenas_cfg, dict):
        tn_host_raw = str(truenas_cfg.get("truenasHost") or "").strip()
        tn_key = str(truenas_cfg.get("truenasApiKey") or "").strip()
        tn_url, tn_hostname = _build_base_url(tn_host_raw, "https")
        if tn_url and (not ip_norm or ip_norm == tn_hostname):
            tn_apps = _fetch_truenas_apps(tn_url, tn_key)
            if tn_apps is None and tn_host_raw and not (tn_host_raw.startswith("http://") or tn_host_raw.startswith("https://")):
                tn_apps = _fetch_truenas_apps(f"http://{tn_host_raw.rstrip('/')}", tn_key)
            if tn_apps is not None:
                return {"ok": True, "source": f"truenas://{tn_hostname} (app.query)", "containers": tn_apps}

    if not raw_json and hasattr(socket, "AF_UNIX") and os.path.exists("/var/run/docker.sock"):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(2.0)
            sock.connect("/var/run/docker.sock")
            sock.sendall(b"GET /containers/json?all=1 HTTP/1.0\r\nHost: localhost\r\n\r\n")
            chunks: list[bytes] = []
            while True:
                buf = sock.recv(65536)
                if not buf:
                    break
                chunks.append(buf)
            resp_raw = b"".join(chunks).decode("utf-8", errors="replace")
            if "\r\n\r\n" in resp_raw:
                raw_json = resp_raw.split("\r\n\r\n", 1)[1]
                source = "unix:///var/run/docker.sock"
        except Exception:
            raw_json = ""
        finally:
            sock.close()

    if not raw_json:
        return {"ok": False, "containers": [], "source": "", "error": "No Docker API (:2375) or /var/run/docker.sock reachable"}

    parsed = json.loads(raw_json)
    out: list[dict[str, Any]] = []
    for c in (parsed if isinstance(parsed, list) else []):
        if not isinstance(c, dict):
            continue
        names = c.get("Names") or []
        cname = str(names[0]).lstrip("/") if names else str(c.get("Id") or "")[:12]
        labels = c.get("Labels") if isinstance(c.get("Labels"), dict) else {}
        stack = str(labels.get("com.docker.compose.project") or "").strip()
        ports_raw = c.get("Ports") if isinstance(c.get("Ports"), list) else []
        pub_ports = sorted({int(p.get("PublicPort")) for p in ports_raw if isinstance(p, dict) and p.get("PublicPort")})
        out.append({
            "id": str(c.get("Id") or "")[:12],
            "name": cname,
            "image": str(c.get("Image") or ""),
            "state": str(c.get("State") or ""),
            "status": str(c.get("Status") or ""),
            "stack": stack,
            "ports": pub_ports,
        })
    return {"ok": True, "source": source, "containers": out}


def save_golden_baseline(baseline_path: str, topo: dict[str, Any]) -> dict[str, Any]:
    """Persist a golden baseline snapshot of nodes and links for drift comparison."""
    snap = {
        "savedAt": _now_iso(),
        "nodes": [
            {
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("id") or ""),
                "ips": sorted(str(x) for x in (n.get("ips") or []) if x),
                "mac": str(n.get("mac") or "").upper(),
                "ports": sorted(int(p) for p in (n.get("ports") or []) if str(p).isdigit()),
                "room": str(n.get("room") or ""),
                "vlan": str(n.get("vlan") or ""),
            }
            for n in (topo.get("nodes") or [])
            if isinstance(n, dict) and n.get("id")
        ],
        "links": sorted(
            f"{l.get('from')}->{l.get('to')}:{l.get('type', 'ethernet')}"
            for l in (topo.get("links") or [])
            if isinstance(l, dict) and l.get("from") and l.get("to")
        ),
    }
    with open(baseline_path, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=2)
    return {"ok": True, "savedAt": snap["savedAt"], "nodeCount": len(snap["nodes"]), "linkCount": len(snap["links"])}


def diff_golden_baseline(baseline_path: str, topo: dict[str, Any]) -> dict[str, Any]:
    """Compare current topology against the pinned golden baseline."""
    if not os.path.exists(baseline_path):
        return {"ok": False, "hasBaseline": False, "error": "No Golden Baseline pinned yet."}
    with open(baseline_path, "r", encoding="utf-8") as fh:
        base = json.load(fh)
    base_nodes = {str(n["id"]): n for n in (base.get("nodes") or []) if n.get("id")}
    cur_nodes = {str(n.get("id")): n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}

    added_nodes = [{"id": nid, "label": str(n.get("label") or nid)} for nid, n in cur_nodes.items() if nid not in base_nodes]
    missing_nodes = [{"id": nid, "label": str(n.get("label") or nid)} for nid, n in base_nodes.items() if nid not in cur_nodes]
    changed_nodes: list[dict[str, Any]] = []
    for nid, bn in base_nodes.items():
        cn = cur_nodes.get(nid)
        if not cn:
            continue
        diffs: list[str] = []
        c_ips = sorted(str(x) for x in (cn.get("ips") or []) if x)
        if c_ips != (bn.get("ips") or []):
            diffs.append(f"IP: {','.join(bn.get('ips') or []) or '—'} → {','.join(c_ips) or '—'}")
        c_mac = str(cn.get("mac") or "").upper()
        if c_mac != (bn.get("mac") or ""):
            diffs.append(f"MAC: {bn.get('mac') or '—'} → {c_mac or '—'}")
        c_ports = sorted(int(p) for p in (cn.get("ports") or []) if str(p).isdigit())
        if c_ports != (bn.get("ports") or []):
            diffs.append(f"Ports: {bn.get('ports') or []} → {c_ports}")
        if diffs:
            changed_nodes.append({"id": nid, "label": str(cn.get("label") or nid), "changes": diffs})

    base_links = set(base.get("links") or [])
    cur_links = {
        f"{l.get('from')}->{l.get('to')}:{l.get('type', 'ethernet')}"
        for l in (topo.get("links") or [])
        if isinstance(l, dict) and l.get("from") and l.get("to")
    }
    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": base.get("savedAt"),
        "addedNodes": added_nodes,
        "missingNodes": missing_nodes,
        "changedNodes": changed_nodes,
        "addedLinks": sorted(cur_links - base_links),
        "missingLinks": sorted(base_links - cur_links),
    }


def fetch_vpn_peers() -> dict[str, Any]:
    """Discover WireGuard or Tailscale VPN peers without external dependencies."""
    peers: list[dict[str, Any]] = []
    source = "none"
    # 1. WireGuard
    try:
        proc = subprocess.run(["wg", "show", "all", "dump"], capture_output=True, text=True, timeout=2.5)
        if proc.returncode == 0 and proc.stdout.strip():
            source = "wireguard"
            for line in proc.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) >= 8:
                    iface, pub, _, endpoint, allowed, hs, rx, tx = parts[:8]
                    peers.append({
                        "id": f"wg-{pub[:8]}",
                        "name": f"WG {iface} ({pub[:6]}…)",
                        "kind": "wireguard",
                        "endpoint": "" if endpoint == "(none)" else endpoint,
                        "ip": allowed.split(",")[0].split("/")[0].strip(),
                        "lastHandshake": int(hs) if hs.isdigit() else 0,
                        "rxBytes": int(rx) if rx.isdigit() else 0,
                        "txBytes": int(tx) if tx.isdigit() else 0,
                    })
    except Exception:
        pass
    # 2. Tailscale
    if not peers:
        try:
            proc = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=2.5)
            if proc.returncode == 0 and proc.stdout.strip():
                ts = json.loads(proc.stdout)
                peer_map = ts.get("Peer") if isinstance(ts.get("Peer"), dict) else {}
                if peer_map:
                    source = "tailscale"
                for k, p in peer_map.items():
                    if not isinstance(p, dict):
                        continue
                    ips = p.get("TailscaleIPs") or []
                    peers.append({
                        "id": f"ts-{str(k)[:8]}",
                        "name": str(p.get("HostName") or p.get("DNSName") or k)[:40],
                        "kind": "tailscale",
                        "endpoint": str(p.get("CurAddr") or ""),
                        "ip": str(ips[0]) if ips else "",
                        "online": bool(p.get("Online", False)),
                    })
        except Exception:
            pass
    return {"ok": True, "source": source, "peers": peers}


def fetch_dns_guard_stats(cfg: dict[str, Any]) -> dict[str, Any]:
    """Fetch DNS query/block stats from Pi-hole or AdGuard Home REST API."""
    kind = str(cfg.get("type") or "pihole").strip().lower()
    base = str(cfg.get("url") or "").strip().rstrip("/")
    token = str(cfg.get("token") or "").strip()
    if not base or not (base.startswith("http://") or base.startswith("https://")):
        return {"ok": False, "error": "Configure a valid Pi-hole or AdGuard Home URL (http://...)"}
    if kind == "adguard":
        headers = {"User-Agent": "LanMap-DNS/1.0"}
        if token and ":" in token:
            import base64
            headers["Authorization"] = "Basic " + base64.b64encode(token.encode("utf-8")).decode("ascii")
        req = urllib.request.Request(f"{base}/control/stats", headers=headers)
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            d = json.loads(resp.read().decode("utf-8", errors="replace"))
        total = int(d.get("num_dns_queries") or 0)
        blocked = int(d.get("num_blocked_filtering") or 0)
        pct = round((blocked / total) * 100.0, 1) if total > 0 else 0.0
        return {"ok": True, "type": "adguard", "totalQueries": total, "blockedQueries": blocked, "blockedPct": pct, "domainsBlocked": 0}
    url = f"{base}/admin/api.php?summaryRaw"
    if token:
        url += f"&auth={urllib.parse.quote(token)}"
    req = urllib.request.Request(url, headers={"User-Agent": "LanMap-DNS/1.0"})
    with urllib.request.urlopen(req, timeout=3.5) as resp:
        d = json.loads(resp.read().decode("utf-8", errors="replace"))
    total = int(d.get("dns_queries_today") or 0)
    blocked = int(d.get("ads_blocked_today") or 0)
    pct = round(float(d.get("ads_percentage_today") or 0.0), 1)
    domains = int(d.get("domains_being_blocked") or 0)
    return {"ok": True, "type": "pihole", "totalQueries": total, "blockedQueries": blocked, "blockedPct": pct, "domainsBlocked": domains}


def fetch_nut_ups(raw_host: str, port: int = 3493, ups_name: str = "ups") -> dict[str, Any]:
    """Query a Network UPS Tools (NUT) daemon over TCP :3493 (`LIST VAR`)."""
    host = validate_ipv4(raw_host)
    p = max(1, min(65535, int(port or 3493)))
    name = re.sub(r"[^a-zA-Z0-9._-]", "", str(ups_name or "ups")) or "ups"
    vars_map: dict[str, str] = {}
    with socket.create_connection((host, p), timeout=2.5) as sock:
        sock.settimeout(2.5)
        sock.sendall(f"LIST VAR {name}\n".encode("ascii"))
        buf = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
            if b"END LIST VAR" in buf or b"ERR " in buf:
                break
        try:
            sock.sendall(b"LOGOUT\n")
        except Exception:
            pass
    text = buf.decode("utf-8", errors="replace")
    if text.startswith("ERR "):
        return {"ok": False, "error": text.strip()}
    for line in text.splitlines():
        m = re.match(r'^VAR\s+\S+\s+(\S+)\s+"(.*)"$', line.strip())
        if m:
            vars_map[m.group(1)] = m.group(2)
    if not vars_map:
        return {"ok": False, "error": f"No NUT variables returned for '{name}'"}
    return {
        "ok": True,
        "host": host,
        "ups": name,
        "status": vars_map.get("ups.status", ""),
        "chargePct": float(vars_map["battery.charge"]) if "battery.charge" in vars_map else None,
        "runtimeSec": int(float(vars_map["battery.runtime"])) if "battery.runtime" in vars_map else None,
        "loadPct": float(vars_map["ups.load"]) if "ups.load" in vars_map else None,
        "realPowerW": float(vars_map["ups.realpower"]) if "ups.realpower" in vars_map else None,
        "model": vars_map.get("ups.model", ""),
    }


def test_integration_connection(kind: str, host: str, api_key: str = "", port: int = 22, user: str = "") -> dict[str, Any]:
    """Test PrusaLink or TrueNAS SCALE API connectivity and return a concise summary."""
    k = str(kind or "").strip().lower()
    raw_h = str(host or "").strip()
    if not raw_h:
        return {"ok": False, "error": f"Enter a {k or 'host'} IP or URL first."}
    base = raw_h if (raw_h.startswith("http://") or raw_h.startswith("https://")) else (f"https://{raw_h}" if k == "truenas" else f"http://{raw_h}")
    base = base.rstrip("/")
    if k == "prusa":
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["X-Api-Key"] = str(api_key).strip()
            raw = _http_get_text(f"{base}/api/v1/status", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=str(api_key or ""))
            data = json.loads(raw)
            printer = data.get("printer") if isinstance(data, dict) and isinstance(data.get("printer"), dict) else (data if isinstance(data, dict) else {})
            st = str(printer.get("state") or "Connected")
            return {"ok": True, "message": f"PrusaLink connected ({st}) at {base}", "details": data}
        except Exception as exc:
            msg = str(exc or "")
            low = msg.lower()
            if any(tok in low for tok in ("unreachable", "timed out", "timeout", "refused", "errno 113", "errno 111", "errno 10060", "errno 10061", "urlopen error", "reset by peer")):
                return {"ok": False, "offline": True, "error": "PrusaLink 3D Printer is offline"}
            return {"ok": False, "error": f"PrusaLink ({base}): {msg}"}
    if k == "truenas":
        candidates = [base]
        if raw_h and not (raw_h.startswith("http://") or raw_h.startswith("https://")):
            candidates.append(f"http://{raw_h.rstrip('/')}")
        errs: list[str] = []
        headers = {"Accept": "application/json"}
        key_clean = str(api_key or "").strip()
        if key_clean:
            headers["Authorization"] = f"Bearer {key_clean}"
        for cand in candidates:
            try:
                raw = _http_get_text(f"{cand}/api/v2.0/pool", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=key_clean)
                data = json.loads(raw)
                pools = data if isinstance(data, list) else []
                return {"ok": True, "message": f"TrueNAS REST connected ({len(pools)} pool(s)) at {cand}", "details": {"pools": len(pools)}}
            except Exception as rest_exc:
                try:
                    ws_pools = _truenas_ws_pool_query(cand, key_clean)
                    return {"ok": True, "message": f"TrueNAS JSON-RPC connected ({len(ws_pools)} pool(s)) at {cand}", "details": {"pools": len(ws_pools)}}
                except Exception as ws_exc:
                    errs.append(f"{cand} (REST: {rest_exc}; WS: {ws_exc})")
        return {"ok": False, "error": f"TrueNAS failed — {' | '.join(errs)}"}
    if k == "windows":
        p = int(port or 22)
        if user and api_key and p in (22, 2222):
            try:
                res = _probe_windows_powershell_ssh(raw_h, p, user, str(api_key), timeout_sec=5.0)
            except Exception as exc:
                return {"ok": False, "error": f"Windows SSH ({user}@{raw_h}:{p}): {exc}"}
        else:
            res = _probe_windows_exporter(raw_h, p)
        if not res:
            return {"ok": False, "error": f"Windows Server not reachable at {raw_h}:{p} (enable OpenSSH Server :22 with login, or windows_exporter :9182)"}
        parts = []
        if res.get("cpuLoad1") is not None:
            parts.append(f"CPU {res['cpuLoad1']}%")
        if res.get("memPct") is not None:
            parts.append(f"RAM {res['memPct']}%")
        if res.get("diskPct") is not None:
            parts.append(f"C: {res['diskPct']}%")
        if res.get("tempC") is not None:
            parts.append(f"{res['tempC']}°C")
        return {"ok": True, "message": f"Windows Server connected ({', '.join(parts) or 'metrics ok'})", "details": res}
    return {"ok": False, "error": f"Unsupported integration kind: {k}"}


def remote_power_action(kind: str, host: str, action: str, user: str = "", secret: str = "", port: int = 22) -> dict[str, Any]:
    """Execute a reboot or shutdown command on Windows (SSH) or TrueNAS (JSON-RPC)."""
    k = str(kind or "").strip().lower()
    act = str(action or "").strip().lower()
    if act not in ("reboot", "shutdown"):
        return {"ok": False, "error": "Action must be reboot or shutdown"}
    h = validate_ipv4(host)
    if k == "windows":
        if not user or not secret:
            return {"ok": False, "error": "Windows SSH username and password are required"}
        flag = "/r" if act == "reboot" else "/s"
        env = dict(os.environ)
        env["SSHPASS"] = secret
        safe_user = re.sub(r"[^A-Za-z0-9._@-]", "", str(user or "")).lstrip("-") or "Administrator"
        cmd = [
            "sshpass", "-e", "ssh", "-p", str(int(port or 22)),
            "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
            "-o", "ConnectTimeout=5", "-o", "PubkeyAuthentication=no",
            "--",
            f"{safe_user}@{h}", f"shutdown {flag} /t 5",
        ]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=8.0)
        if proc.returncode != 0:
            return {"ok": False, "error": _redact_secret((proc.stderr or proc.stdout or "SSH power command failed").strip(), secret)}
        return {"ok": True, "message": f"Windows {act} scheduled in 5s on {h}"}
    if k == "truenas":
        method = "system.reboot" if act == "reboot" else "system.shutdown"
        _truenas_ws_call(f"https://{h}", secret, method, [])
        return {"ok": True, "message": f"TrueNAS {act} triggered on {h}"}
    return {"ok": False, "error": f"Unsupported host kind: {k}"}


def run_isp_speedtest(history_path: str, sample_only: bool = False) -> dict[str, Any]:
    """Run a lightweight Cloudflare HTTP speedtest (~2 MB) and persist up to 30 rolling samples."""
    history: list[dict[str, Any]] = []
    if os.path.exists(history_path):
        try:
            with open(history_path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, list):
                history = loaded[-30:]
        except Exception:
            history = []
    if sample_only:
        return {"ok": True, "history": history}

    url = "https://speed.cloudflare.com/__down?bytes=2000000"
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": "LanMap-Speedtest/1.0"})
    with urllib.request.urlopen(req, timeout=8.0) as resp:
        t_first = time.monotonic()
        data = resp.read()
        t_end = time.monotonic()
    nbytes = len(data)
    dl_sec = max(0.01, t_end - t_first)
    mbps = round(((nbytes * 8.0) / dl_sec) / 1_000_000.0, 2)
    lat_ms = max(1, int(round((t_first - t0) * 1000.0)))

    upload_mbps: float | None = None
    try:
        up_bytes = b"\x00" * 1_000_000
        ut0 = time.monotonic()
        ureq = urllib.request.Request(
            "https://speed.cloudflare.com/__up",
            data=up_bytes,
            method="POST",
            headers={"User-Agent": "LanMap-Speedtest/1.0", "Content-Type": "application/octet-stream"},
        )
        with urllib.request.urlopen(ureq, timeout=8.0) as uresp:
            uresp.read()
        ul_sec = max(0.01, time.monotonic() - ut0)
        upload_mbps = round(((len(up_bytes) * 8.0) / ul_sec) / 1_000_000.0, 2)
    except Exception:
        upload_mbps = None

    entry = {"ts": _now_iso(), "mbps": mbps, "uploadMbps": upload_mbps, "latencyMs": lat_ms, "bytes": nbytes}
    history.append(entry)
    history = history[-30:]
    try:
        with open(history_path, "w", encoding="utf-8") as fh:
            json.dump(history, fh, indent=2)
    except Exception:
        pass
    return {"ok": True, **entry, "history": history}


def _norm_st_mbps(val: Any, is_bits: bool = False) -> float | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    if is_bits:
        return round(v / 1_000_000.0, 2)
    # Speedtest Tracker v1 `download`/`upload` is bytes/sec when large (> 10000), whereas legacy is already Mbps
    if v > 10000:
        return round((v * 8.0) / 1_000_000.0, 2)
    return round(v, 2)


def fetch_speedtest_tracker(
    host: str,
    port: int = 80,
    use_https: bool = False,
    token: str = "",
    history_path: str = "",
) -> dict[str, Any]:
    """Query Speedtest Tracker (v1 /api/v1/results or legacy /api/speedtest/latest) and optionally sync history."""
    clean_host = str(host or "").strip()
    if not clean_host:
        raise ValueError("Speedtest Tracker host / IP is required")
    scheme = "https" if use_https else "http"
    p = int(port or (443 if use_https else 80))
    base = f"{scheme}://{clean_host}:{p}"
    headers: dict[str, str] = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    rows: list[dict[str, Any]] = []
    last_err: Exception | None = None
    for ep in ("/api/v1/results?per_page=15", "/api/v1/results/latest", "/api/speedtest/latest"):
        try:
            raw = _http_get_text(f"{base}{ep}", headers=headers, timeout_sec=5.0, insecure_ssl=True, secret_to_redact=token)
            parsed = json.loads(raw)
            data = parsed.get("data") if isinstance(parsed, dict) and "data" in parsed else parsed
            if isinstance(data, dict):
                rows = [data]
            elif isinstance(data, list):
                rows = [r for r in data if isinstance(r, dict)]
            if rows:
                break
        except Exception as exc:
            last_err = exc
    if not rows:
        raise RuntimeError(str(last_err or "No Speedtest Tracker results returned"))

    norm_entries: list[dict[str, Any]] = []
    for r in rows[:30]:
        dl = _norm_st_mbps(r.get("download_bits"), is_bits=True) if r.get("download_bits") is not None else _norm_st_mbps(r.get("download"))
        ul = _norm_st_mbps(r.get("upload_bits"), is_bits=True) if r.get("upload_bits") is not None else _norm_st_mbps(r.get("upload"))
        ping_v = r.get("ping")
        try:
            lat_ms = round(float(ping_v), 1) if ping_v is not None else None
        except (TypeError, ValueError):
            lat_ms = None
        srv = ""
        if isinstance(r.get("server"), dict):
            srv = str(r["server"].get("name") or r["server"].get("location") or "")
        elif r.get("server_name"):
            srv = str(r.get("server_name"))
        ts = str(r.get("created_at") or r.get("updated_at") or _now_iso())
        if dl is not None:
            norm_entries.append({
                "ts": ts,
                "mbps": dl,
                "uploadMbps": ul,
                "latencyMs": lat_ms,
                "server": srv,
                "source": "speedtest-tracker",
            })

    if not norm_entries:
        raise RuntimeError("Speedtest Tracker returned no parseable download results")

    norm_entries.sort(key=lambda x: str(x.get("ts") or ""))
    if history_path:
        try:
            with open(history_path, "w", encoding="utf-8") as fh:
                json.dump(norm_entries[-30:], fh, indent=2)
        except Exception:
            pass

    latest = norm_entries[-1]
    return {
        "ok": True,
        "count": len(norm_entries),
        "latest": latest,
        "history": norm_entries[-30:],
    }


def _gdrive_get_access_token(cfg: dict[str, Any]) -> str:
    """Resolve an OAuth2 access token from refresh_token or direct accessToken."""
    client_id = str(cfg.get("clientId") or "").strip()
    client_secret = str(cfg.get("clientSecret") or "").strip()
    refresh_token = str(cfg.get("refreshToken") or "").strip()
    access_token = str(cfg.get("accessToken") or "").strip()

    if refresh_token and client_id and client_secret:
        form = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Google OAuth2 token error HTTP {exc.code}: {body[:200]}") from exc
        tok = str(data.get("access_token") or "").strip()
        if not tok:
            raise RuntimeError("Google OAuth2 response missing access_token")
        return tok

    if access_token:
        return access_token

    raise RuntimeError("Google Drive OAuth2 credentials are not configured")


def exchange_gdrive_oauth_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> dict[str, Any]:
    """Exchange a Google OAuth2 authorization code for refresh_token and access_token."""
    form = urllib.parse.urlencode({
        "client_id": client_id.strip(),
        "client_secret": client_secret.strip(),
        "code": code.strip(),
        "redirect_uri": redirect_uri.strip(),
        "grant_type": "authorization_code",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Google OAuth2 exchange HTTP {exc.code}: {body[:240]}") from exc
    if not data.get("access_token") and not data.get("refresh_token"):
        raise RuntimeError("Google OAuth2 response did not include tokens")
    return {
        "accessToken": str(data.get("access_token") or "").strip(),
        "refreshToken": str(data.get("refresh_token") or "").strip(),
    }


def test_gdrive_connection(gdrive_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Verify Google Drive OAuth2 credentials by calling drive/v3/about."""
    cfg = gdrive_cfg if isinstance(gdrive_cfg, dict) else {}
    try:
        token = _gdrive_get_access_token(cfg)
        req = urllib.request.Request(
            "https://www.googleapis.com/drive/v3/about?fields=user(displayName,emailAddress)",
            headers={"Authorization": f"Bearer {token}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        user = data.get("user") if isinstance(data.get("user"), dict) else {}
        return {
            "ok": True,
            "user": str(user.get("displayName") or ""),
            "email": str(user.get("emailAddress") or ""),
        }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return {"ok": False, "error": f"Google Drive HTTP {exc.code}: {body[:200]}"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def cloud_backup_gdrive(data_dir: str, gdrive_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Bundle topology, settings, and history into a temp zip and upload to Google Drive."""
    import shutil
    import zipfile

    cfg = gdrive_cfg if isinstance(gdrive_cfg, dict) else {}
    has_api_creds = bool(
        (cfg.get("refreshToken") and cfg.get("clientId") and cfg.get("clientSecret"))
        or cfg.get("accessToken")
    )
    ts_tag = datetime.datetime.now().strftime("%Y-%m-%d-%H%M")
    zip_name = f"Lannoc-cloud-{ts_tag}.zip"
    zip_path = os.path.join(tempfile.gettempdir(), zip_name)
    try:
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fn in ("topology.json", "settings.json", "history.json"):
                fp = os.path.join(data_dir, fn)
                if os.path.isfile(fp):
                    zf.write(fp, arcname=fn)

        if has_api_creds:
            token = _gdrive_get_access_token(cfg)
            meta: dict[str, Any] = {"name": zip_name, "mimeType": "application/zip"}
            folder_id = str(cfg.get("folderId") or "").strip()
            if folder_id:
                meta["parents"] = [folder_id]
            boundary = f"lanmap_{secrets.token_hex(12)}"
            with open(zip_path, "rb") as f:
                zip_bytes = f.read()
            body_parts = [
                f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n".encode("utf-8"),
                f"--{boundary}\r\nContent-Type: application/zip\r\n\r\n".encode("utf-8"),
                zip_bytes,
                f"\r\n--{boundary}--\r\n".encode("utf-8"),
            ]
            body = b"".join(body_parts)
            req = urllib.request.Request(
                "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                data=body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": f"multipart/related; boundary={boundary}",
                    "Content-Length": str(len(body)),
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    up = json.loads(resp.read().decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                return {"ok": False, "error": f"Google Drive upload HTTP {exc.code}: {err_body[:200]}"}
            return {
                "ok": True,
                "fileName": zip_name,
                "fileId": str(up.get("id") or ""),
                "message": f"Uploaded {zip_name} to Google Drive",
            }

        if shutil.which("gdrive"):
            proc = subprocess.run(["gdrive", "mutate", "upload", zip_path], capture_output=True, text=True, timeout=30.0)
            if proc.returncode != 0:
                return {"ok": False, "error": (proc.stderr or proc.stdout or "gdrive upload failed").strip()}
            return {"ok": True, "fileName": zip_name, "message": (proc.stdout or "Uploaded to Google Drive").strip()}

        return {"ok": False, "error": "Google Drive not configured — add OAuth2 credentials in Settings → Google Drive."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        try:
            if os.path.exists(zip_path):
                os.remove(zip_path)
        except Exception:
            pass


def format_prometheus_metrics(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> str:
    """Render LanMap topology and telemetry in Prometheus text exposition format."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    online = sum(1 for n in nodes if n.get("online") is True)
    offline = sum(1 for n in nodes if n.get("online") is False)
    rt = (topo.get("meta") or {}).get("router") or {}
    lines = [
        "# HELP lanmap_nodes_total Total tracked devices in LanMap",
        "# TYPE lanmap_nodes_total gauge",
        f"lanmap_nodes_total {len(nodes)}",
        "# HELP lanmap_nodes_online Online devices in LanMap",
        "# TYPE lanmap_nodes_online gauge",
        f"lanmap_nodes_online {online}",
        "# HELP lanmap_nodes_offline Offline devices in LanMap",
        "# TYPE lanmap_nodes_offline gauge",
        f"lanmap_nodes_offline {offline}",
    ]
    if rt.get("wanDownMbps") is not None:
        lines.append(f"lanmap_wan_rx_mbps {float(rt.get('wanDownMbps') or 0.0)}")
    if rt.get("wanUpMbps") is not None:
        lines.append(f"lanmap_wan_tx_mbps {float(rt.get('wanUpMbps') or 0.0)}")
    if isinstance(wan_lat, dict) and wan_lat.get("internetMs") is not None:
        lines.append(f"lanmap_wan_latency_ms {float(wan_lat['internetMs'])}")
    for n in nodes:
        m = n.get("metrics") if isinstance(n.get("metrics"), dict) else {}
        for p in (m.get("pools") or []):
            if not isinstance(p, dict):
                continue
            pname = str(p.get("name") or "pool").replace('"', "'")
            if p.get("freeBytes") is not None:
                lines.append(f'lanmap_truenas_pool_free_bytes{{pool="{pname}"}} {int(p["freeBytes"])}')
            healthy = 1 if (p.get("healthy") is not False and str(p.get("status") or "").upper() == "ONLINE") else 0
            lines.append(f'lanmap_truenas_pool_healthy{{pool="{pname}"}} {healthy}')
    return "\n".join(lines) + "\n"


def build_openapi_spec() -> dict[str, Any]:
    """Return a concise OpenAPI 3.0.3 JSON specification for LanMap External API v1."""
    return {
        "openapi": "3.0.3",
        "info": {"title": "LAN Network Map API", "version": "1.0.0", "description": "Self-hosted homelab topology, telemetry, WoL, and webhook automation API."},
        "paths": {
            "/api/v1/summary": {"get": {"summary": "Topology & WAN summary"}},
            "/api/v1/devices": {"get": {"summary": "List all devices"}},
            "/api/v1/devices/{id}": {"get": {"summary": "Get single device by ID"}},
            "/api/v1/devices/{id}/wol": {"post": {"summary": "Send Wake-on-LAN magic packet to device"}},
            "/api/v1/scan": {"post": {"summary": "Trigger immediate LAN quick-scan"}},
            "/api/v1/webhook/event": {"post": {"summary": "Push external event into LanMap timeline"}},
            "/metrics": {"get": {"summary": "Prometheus metrics exposition endpoint"}},
            "/api/docs": {"get": {"summary": "OpenAPI 3.0.3 JSON specification"}},
        },
    }


def discover_ssdp_services(timeout_sec: float = 1.5) -> list[dict[str, Any]]:
    """Send SSDP M-SEARCH multicast discovery to 239.255.255.250:1900."""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        "MAN: \"ssdp:discover\"\r\n"
        "MX: 1\r\n"
        "ST: ssdp:all\r\n\r\n"
    ).encode("ascii")
    found: dict[str, dict[str, Any]] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.settimeout(0.35)
        sock.sendto(msg, ("239.255.255.250", 1900))
        deadline = time.monotonic() + max(0.5, min(4.0, timeout_sec))
        while time.monotonic() < deadline:
            try:
                pkt, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            ip = addr[0]
            txt = pkt.decode("utf-8", errors="replace")
            srv_m = re.search(r"^SERVER:\s*(.+)$", txt, re.IGNORECASE | re.MULTILINE)
            st_m = re.search(r"^ST:\s*(.+)$", txt, re.IGNORECASE | re.MULTILINE)
            loc_m = re.search(r"^LOCATION:\s*(.+)$", txt, re.IGNORECASE | re.MULTILINE)
            if ip not in found:
                found[ip] = {
                    "ip": ip,
                    "server": srv_m.group(1).strip()[:80] if srv_m else "",
                    "st": st_m.group(1).strip()[:80] if st_m else "",
                    "location": loc_m.group(1).strip()[:120] if loc_m else "",
                }
    finally:
        sock.close()
    return list(found.values())


def fetch_alt_router_test(router_type: str, host: str, port: int, use_https: bool, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    """Test MikroTik RouterOS, OPNsense/pfSense, UniFi Network, TP-Link Omada, or Fritz!Box API connectivity."""
    rt = str(router_type or "asus").strip().lower()
    scheme = "https" if use_https else "http"
    base = f"{scheme}://{host}:{int(port or (443 if use_https else 80))}"
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
    if rt == "mikrotik":
        raw = _http_get_text(f"{base}/rest/system/resource", headers=headers, timeout_sec=3.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        return {"ok": True, "routerType": "mikrotik", "model": d.get("board-name") or "MikroTik", "version": d.get("version") or ""}
    if rt in ("opnsense", "pfsense"):
        raw = _http_get_text(f"{base}/api/diagnostics/interface/getArp", headers=headers, timeout_sec=3.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        cnt = len(d) if isinstance(d, list) else 0
        return {"ok": True, "routerType": rt, "arpCount": cnt}
    if rt == "unifi":
        cj = urllib.request.Request
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_body = json.dumps({"username": user, "password": password}).encode("utf-8")
        # Try UniFi OS (/api/auth/login) first, then legacy controller (/api/login)
        unifi_os = False
        for login_path in ("/api/auth/login", "/api/login"):
            try:
                req = urllib.request.Request(
                    f"{base}{login_path}",
                    data=login_body,
                    method="POST",
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                with opener.open(req, timeout=4.0) as resp:
                    if 200 <= int(getattr(resp, "status", 200)) < 300:
                        unifi_os = login_path.startswith("/api/auth")
                        break
            except Exception:
                if login_path == "/api/login":
                    raise
        prefix = "/proxy/network/api/s/default" if unifi_os else "/api/s/default"
        with opener.open(urllib.request.Request(f"{base}{prefix}/stat/sta", headers={"Accept": "application/json"}), timeout=4.0) as r1:
            sta = json.loads(r1.read().decode("utf-8", errors="replace")).get("data") or []
        poe_watts = 0.0
        ap_count = 0
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/device", headers={"Accept": "application/json"}), timeout=4.0) as r2:
                devs = json.loads(r2.read().decode("utf-8", errors="replace")).get("data") or []
                ap_count = len(devs)
                for dv in devs:
                    for pt in (dv.get("port_table") or []):
                        if isinstance(pt, dict) and pt.get("poe_power"):
                            try:
                                poe_watts += float(pt["poe_power"])
                            except Exception:
                                pass
        except Exception:
            pass
        return {
            "ok": True,
            "routerType": "unifi",
            "clientCount": len(sta),
            "apCount": ap_count,
            "poeWatts": round(poe_watts, 1),
        }
    if rt == "omada":
        raw = _http_get_text(f"{base}/api/info", headers={"Accept": "application/json"}, timeout_sec=3.5, insecure_ssl=not verify_ssl, secret_to_redact=password)
        d = json.loads(raw)
        res = d.get("result") if isinstance(d, dict) else {}
        return {
            "ok": True,
            "routerType": "omada",
            "model": (res or {}).get("controllerVer") or "TP-Link Omada",
            "cid": (res or {}).get("omadacId") or "",
        }
    if rt == "fritzbox":
        raw = _http_get_text(f"{base}/login_sid.lua?version=2", headers={"Accept": "application/xml,text/xml"}, timeout_sec=3.5, insecure_ssl=not verify_ssl, secret_to_redact=password)
        has_challenge = "<Challenge>" in raw
        return {"ok": True, "routerType": "fritzbox", "challengeReady": has_challenge}
    return {"ok": False, "error": f"Unsupported router type: {rt}"}


def fetch_alt_router_sync(router_type: str, host: str, port: int, use_https: bool, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    """Pull clients, DHCP leases, APs, and WAN throughput from UniFi, OPNsense/pfSense, TP-Link Omada, or Fritz!Box."""
    rt = str(router_type or "asus").strip().lower()
    scheme = "https" if use_https else "http"
    base = f"{scheme}://{host}:{int(port or (443 if use_https else 80))}"
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Accept": "application/json"}
    clients: list[dict[str, Any]] = []
    leases: list[dict[str, Any]] = []
    aps: list[dict[str, Any]] = []
    wan: dict[str, Any] = {}

    if rt == "unifi":
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_body = json.dumps({"username": user, "password": password}).encode("utf-8")
        unifi_os = False
        for login_path in ("/api/auth/login", "/api/login"):
            try:
                req = urllib.request.Request(
                    f"{base}{login_path}",
                    data=login_body,
                    method="POST",
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                )
                with opener.open(req, timeout=5.0) as resp:
                    if 200 <= int(getattr(resp, "status", 200)) < 300:
                        unifi_os = login_path.startswith("/api/auth")
                        break
            except Exception:
                if login_path == "/api/login":
                    raise
        prefix = "/proxy/network/api/s/default" if unifi_os else "/api/s/default"
        with opener.open(urllib.request.Request(f"{base}{prefix}/stat/sta", headers={"Accept": "application/json"}), timeout=5.0) as r1:
            sta = json.loads(r1.read().decode("utf-8", errors="replace")).get("data") or []
            for st in sta:
                if not isinstance(st, dict):
                    continue
                clients.append({
                    "mac": str(st.get("mac") or "").upper(),
                    "ip": str(st.get("ip") or st.get("last_ip") or "").strip(),
                    "hostname": str(st.get("hostname") or st.get("name") or "").strip(),
                    "rssi": st.get("rssi"),
                    "apMac": str(st.get("ap_mac") or "").upper(),
                    "wired": bool(st.get("is_wired")),
                })
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/device", headers={"Accept": "application/json"}), timeout=5.0) as r2:
                devs = json.loads(r2.read().decode("utf-8", errors="replace")).get("data") or []
                for dv in devs:
                    if isinstance(dv, dict):
                        aps.append({
                            "mac": str(dv.get("mac") or "").upper(),
                            "name": str(dv.get("name") or dv.get("model") or "").strip(),
                            "ip": str(dv.get("ip") or "").strip(),
                            "model": str(dv.get("model") or "").strip(),
                            "clients": int(dv.get("num_sta") or 0),
                        })
        except Exception:
            pass
        try:
            with opener.open(urllib.request.Request(f"{base}{prefix}/stat/health", headers={"Accept": "application/json"}), timeout=5.0) as r3:
                health = json.loads(r3.read().decode("utf-8", errors="replace")).get("data") or []
                for h in health:
                    if isinstance(h, dict) and h.get("subsystem") == "wan":
                        wan["rxMbps"] = round(float(h.get("rx_bytes-r") or 0) * 8 / 1_000_000, 2)
                        wan["txMbps"] = round(float(h.get("tx_bytes-r") or 0) * 8 / 1_000_000, 2)
                        wan["up"] = str(h.get("status") or "").lower() == "ok"
                        break
        except Exception:
            pass
        return {"ok": True, "routerType": "unifi", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt in ("opnsense", "pfsense"):
        raw = _http_get_text(f"{base}/api/diagnostics/interface/getArp", headers=headers, timeout_sec=5.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        arp = json.loads(raw)
        if isinstance(arp, list):
            for row in arp:
                if isinstance(row, dict):
                    clients.append({
                        "mac": str(row.get("mac") or "").upper(),
                        "ip": str(row.get("ip") or "").strip(),
                        "hostname": str(row.get("hostname") or "").strip(),
                        "wired": True,
                    })
        try:
            lraw = _http_get_text(f"{base}/api/dhcpv4/leases/searchLease", headers=headers, timeout_sec=5.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
            ldata = json.loads(lraw)
            rows = ldata.get("rows") if isinstance(ldata, dict) else (ldata if isinstance(ldata, list) else [])
            for row in (rows or []):
                if isinstance(row, dict):
                    leases.append({
                        "mac": str(row.get("mac") or "").upper(),
                        "ip": str(row.get("address") or row.get("ip") or "").strip(),
                        "hostname": str(row.get("hostname") or "").strip(),
                        "static": str(row.get("type") or "").lower() == "static",
                    })
        except Exception:
            pass
        return {"ok": True, "routerType": rt, "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt == "omada":
        info = json.loads(_http_get_text(f"{base}/api/info", headers={"Accept": "application/json"}, timeout_sec=4.0, insecure_ssl=not verify_ssl, secret_to_redact=password))
        cid = str(((info or {}).get("result") or {}).get("omadacId") or "")
        if not cid:
            return {"ok": False, "error": "Omada Controller ID not found"}
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=_make_ssl_ctx(not verify_ssl)),
        )
        login_req = urllib.request.Request(
            f"{base}/{cid}/api/v2/login",
            data=json.dumps({"username": user, "password": password}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with opener.open(login_req, timeout=5.0) as rlog:
            lres = json.loads(rlog.read().decode("utf-8", errors="replace"))
        tok = str(((lres or {}).get("result") or {}).get("token") or "")
        o_hdrs = {"Accept": "application/json"}
        if tok:
            o_hdrs["Csrf-Token"] = tok
        with opener.open(urllib.request.Request(f"{base}/{cid}/api/v2/sites?currentPage=1&currentPageSize=10", headers=o_hdrs), timeout=5.0) as rs:
            sites = (((json.loads(rs.read().decode("utf-8", errors="replace")) or {}).get("result") or {}).get("data")) or []
        for s in sites[:3]:
            sid = s.get("id")
            if not sid:
                continue
            with opener.open(urllib.request.Request(f"{base}/{cid}/api/v2/sites/{sid}/clients?currentPage=1&currentPageSize=200&filters.active=true", headers=o_hdrs), timeout=5.0) as rc:
                cdata = (((json.loads(rc.read().decode("utf-8", errors="replace")) or {}).get("result") or {}).get("data")) or []
                for c in cdata:
                    if isinstance(c, dict):
                        clients.append({
                            "mac": str(c.get("mac") or "").upper(),
                            "ip": str(c.get("ip") or "").strip(),
                            "hostname": str(c.get("name") or c.get("hostName") or "").strip(),
                            "rssi": c.get("rssi"),
                            "apMac": str(c.get("apMac") or "").upper(),
                            "wired": not bool(c.get("wireless")),
                        })
        return {"ok": True, "routerType": "omada", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    if rt == "fritzbox":
        raw = _http_get_text(f"{base}/login_sid.lua?version=2", headers={"Accept": "application/xml,text/xml"}, timeout_sec=4.0, insecure_ssl=not verify_ssl, secret_to_redact=password)
        if "<Challenge>" not in raw:
            return {"ok": False, "error": "Fritz!Box login challenge not found"}
        # Query TR-064 Hosts count/entries if accessible on 49000/49443
        tr_port = 49443 if use_https else 49000
        tr_base = f"{scheme}://{host}:{tr_port}"
        soap_hdrs = {
            "Content-Type": 'text/xml; charset="utf-8"',
            "SoapAction": '"urn:dslforum-org:service:Hosts:1#GetHostNumberOfEntries"',
        }
        soap_body = '<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetHostNumberOfEntries xmlns:u="urn:dslforum-org:service:Hosts:1"/></s:Body></s:Envelope>'
        try:
            req = urllib.request.Request(f"{tr_base}/upnp/control/hosts", data=soap_body.encode("utf-8"), headers={**soap_hdrs, "Authorization": f"Basic {token}"}, method="POST")
            with urllib.request.urlopen(req, timeout=4.0, context=_make_ssl_ctx(not verify_ssl) if use_https else None) as rfb:
                xml_txt = rfb.read().decode("utf-8", errors="replace")
            m_cnt = re.search(r"<NewHostNumberOfEntries>(\d+)</NewHostNumberOfEntries>", xml_txt)
            cnt = min(100, int(m_cnt.group(1))) if m_cnt else 0
            for idx in range(cnt):
                ent_hdrs = {
                    "Content-Type": 'text/xml; charset="utf-8"',
                    "SoapAction": '"urn:dslforum-org:service:Hosts:1#GetGenericHostEntry"',
                    "Authorization": f"Basic {token}",
                }
                ent_body = f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:GetGenericHostEntry xmlns:u="urn:dslforum-org:service:Hosts:1"><NewIndex>{idx}</NewIndex></u:GetGenericHostEntry></s:Body></s:Envelope>'
                er = urllib.request.Request(f"{tr_base}/upnp/control/hosts", data=ent_body.encode("utf-8"), headers=ent_hdrs, method="POST")
                with urllib.request.urlopen(er, timeout=2.5, context=_make_ssl_ctx(not verify_ssl) if use_https else None) as eresp:
                    ex = eresp.read().decode("utf-8", errors="replace")
                act = re.search(r"<NewActive>(\d)</NewActive>", ex)
                if act and act.group(1) == "1":
                    mac_m = re.search(r"<NewMACAddress>([^<]*)</NewMACAddress>", ex)
                    ip_m = re.search(r"<NewIPAddress>([^<]*)</NewIPAddress>", ex)
                    hn_m = re.search(r"<NewHostName>([^<]*)</NewHostName>", ex)
                    clients.append({
                        "mac": (mac_m.group(1) if mac_m else "").upper(),
                        "ip": (ip_m.group(1) if ip_m else "").strip(),
                        "hostname": (hn_m.group(1) if hn_m else "").strip(),
                        "wired": True,
                    })
        except Exception:
            pass
        return {"ok": True, "routerType": "fritzbox", "clients": clients, "leases": leases, "aps": aps, "wan": wan}

    return {"ok": False, "error": f"Unsupported router type: {rt}"}


def build_digest_summary(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> str:
    """Build a concise homelab health digest message for webhook delivery."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    online = sum(1 for n in nodes if n.get("online") is True)
    offline = [str(n.get("label") or n.get("id")) for n in nodes if n.get("online") is False]
    degraded_pools: list[str] = []
    expiring_ssl: list[str] = []
    for n in nodes:
        for p in ((n.get("metrics") or {}).get("pools") or []):
            if isinstance(p, dict) and str(p.get("status") or "").upper() != "ONLINE":
                degraded_pools.append(f"{n.get('label')}:{p.get('name')}={p.get('status')}")
        for s in (n.get("services") or []):
            days = s.get("certDaysLeft") if isinstance(s, dict) and s.get("certDaysLeft") is not None else (s.get("tlsDaysLeft") if isinstance(s, dict) else None)
            if isinstance(days, int) and days <= 14:
                expiring_ssl.append(f"{n.get('label')}:{s.get('port')} ({days}d)")
    lines = [f"LanMap Digest: {online}/{len(nodes)} online, {len(offline)} offline"]
    if isinstance(wan_lat, dict) and wan_lat.get("internetMs") is not None:
        lines.append(f"WAN Latency: {wan_lat['internetMs']}ms (loss {wan_lat.get('lossPct', 0)}%)")
    if offline:
        lines.append("Offline: " + ", ".join(offline[:8]))
    if degraded_pools:
        lines.append("Pool Warnings: " + ", ".join(degraded_pools))
    if expiring_ssl:
        lines.append("Expiring SSL: " + ", ".join(expiring_ssl))
    return " | ".join(lines)
