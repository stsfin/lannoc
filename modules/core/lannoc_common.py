"""Z9 Control Center Shared Backend Helpers (Zero External Dependencies).

Centralizes common JSON persistence, UTC ISO timestamps, audit logging, and
topology node helpers so feature modules do not duplicate boilerplate.
"""
from __future__ import annotations

import http.client
import json
import math
import os
import re
import socket
import ssl
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def make_ssl_ctx(insecure: bool) -> ssl.SSLContext:
    """TLS context for device/router APIs; self-signed certificates are allowed when insecure."""
    ctx = ssl.create_default_context()
    if insecure:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def redact_secret(text: str, secret: str = "") -> str:
    cleaned = str(text or "")
    if secret and len(secret) >= 3:
        cleaned = cleaned.replace(secret, "***")
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def build_base_url(raw_host: str, default_scheme: str) -> tuple[str, str]:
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


class UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP over a Unix socket (the local Docker Engine at /var/run/docker.sock)."""

    def __init__(self, socket_path: str, timeout: float = 4.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise OSError("Unix domain sockets not supported on this OS")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._socket_path)
        self.sock = sock


def http_get_text(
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
        raise RuntimeError(redact_secret(str(exc), secret_to_redact)) from exc


def read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def append_audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        p = data_dir / "rmm_audit.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        entry = {"ts": now_iso(), "action": action, "actor": actor, "detail": detail}
        if agent_id:
            entry["agent_id"] = agent_id
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def first_node_ip(node: dict[str, Any]) -> str:
    if not isinstance(node, dict):
        return ""
    ip = str(node.get("ip") or "").strip()
    if ip:
        return ip
    ips = node.get("ips")
    if isinstance(ips, list) and ips:
        return str(ips[0] or "").strip()
    return ""


def is_node_online(node: dict[str, Any]) -> bool:
    if not isinstance(node, dict):
        return False
    return bool(node.get("online")) or str(node.get("status") or "").lower() == "online"
