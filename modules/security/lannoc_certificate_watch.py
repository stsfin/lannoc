"""The expiry of the certificates tracked on the *Domains & SSL* card, for the compliance pack and the encryption check."""
from __future__ import annotations

import socket
import ssl
from typing import Any

from lannoc_cert_info import days_left as cert_days_left, decode_certificate


def _inspect_tls(host: str, port: int = 443, timeout: float = 3.5) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = decode_certificate(ssock.getpeercert(binary_form=True))
                not_after = cert.get("notAfter") or ""
                days_left = cert_days_left(cert)
                issuer = ""
                for rdn in cert.get("issuer") or ():
                    for k, v in rdn:
                        if k in ("organizationName", "commonName"):
                            issuer = str(v)
                status = "ok"
                if days_left is not None:
                    if days_left <= 7:
                        status = "critical"
                    elif days_left <= 14:
                        status = "warn"
                return {
                    "host": host, "port": port, "ok": True,
                    "issuer": issuer or "Self-Signed / Unknown",
                    "notAfter": not_after, "daysLeft": days_left, "status": status,
                }
    except Exception as exc:
        return {"host": host, "port": port, "ok": False, "status": "err", "error": str(exc)[:100]}


def list_ssl_watch_targets(saved: dict[str, Any]) -> list[str]:
    """host:port of the certificates tracked on the Domains & SSL card, and of targets saved by an older version."""
    saved = saved or {}
    tracked = [f"{x['target']}:{x.get('port') or 443}" for x in saved.get("trackedDomainsCerts") or []
               if isinstance(x, dict) and x.get("target") and str(x.get("type") or "").lower() == "ssl"]
    old = saved.get("v42SslTargets") if isinstance(saved.get("v42SslTargets"), list) else []
    return list(dict.fromkeys([*tracked, *(str(x).strip() for x in old if str(x).strip())]))[:25]


def scan_ssl_watchtower(saved: dict[str, Any]) -> dict[str, Any]:
    results = []
    for raw in list_ssl_watch_targets(saved):
        h = raw.replace("https://", "").replace("http://", "").split("/")[0]
        host, port = (h.rsplit(":", 1)[0], int(h.rsplit(":", 1)[1])) if ":" in h and h.rsplit(":", 1)[1].isdigit() else (h, 443)
        results.append(_inspect_tls(host, port))
    return {"ok": True, "targets": list_ssl_watch_targets(saved), "results": results}
