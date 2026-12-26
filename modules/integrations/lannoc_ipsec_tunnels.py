"""Live IPsec tunnel state discovery from MikroTik RouterOS and OPNsense firewalls configured in Settings.

Used by lannoc_mesh_overlay.py to show real IPsec tunnel status and age on the VPN mesh map layer.
"""
from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from lannoc_common import make_ssl_ctx

_CACHE: dict[str, Any] = {"ts": 0.0, "peers": []}
_CACHE_TTL_SEC = 20.0


def _http_get(url: str, headers: dict[str, str], verify_ssl: bool = False, timeout: float = 5.0, opener: Callable[..., Any] | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    if opener is not None:
        st, raw, _ = opener(req, timeout=timeout)
        return int(st), raw
    ctx = make_ssl_ctx(verify_ssl) if url.lower().startswith("https://") else None
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return int(getattr(resp, "status", 200)), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read()


def _parse_uptime_sec(raw: Any) -> int | None:
    if isinstance(raw, (int, float)) and raw >= 0:
        return int(raw)
    s = str(raw or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    total = 0
    matched = False
    for num, unit in re.findall(r"(\d+)\s*([wdhms])", s.lower()):
        matched = True
        n = int(num)
        total += n * {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
    return total if matched else None


def fetch_routeros_ipsec_peers(creds: dict[str, Any], *, opener: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    host = str(creds.get("host") or "").strip()
    user = str(creds.get("user") or creds.get("username") or "").strip()
    pw = str(creds.get("password") or "")
    if not host or not user:
        return []
    hp = int(creds.get("port") or 443)
    scheme = "https" if creds.get("useHttps", True) else "http"
    verify = bool(creds.get("verifySsl", False))
    auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
    url = f"{scheme}://{host}:{hp}/rest/ip/ipsec/active-peers"
    try:
        st, raw = _http_get(url, {"Authorization": auth, "Accept": "application/json"}, verify_ssl=verify, opener=opener)
        if st != 200:
            return []
        rows = json.loads(raw.decode("utf-8", errors="replace") or "[]")
    except Exception:
        return []
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        remote = str(r.get("remote-address") or r.get("remote_address") or "").strip()
        if not remote:
            continue
        state = str(r.get("state") or "").strip().lower()
        online = state in ("established", "up", "active", "")
        label = str(r.get("comment") or r.get("id") or f"IPsec {remote}").strip()[:80]
        out.append({
            "kind": "ipsec",
            "source": "routeros",
            "sourceHost": host,
            "ip": remote,
            "localIp": str(r.get("local-address") or "").strip(),
            "label": label,
            "online": online,
            "handshakeAgeSec": _parse_uptime_sec(r.get("uptime")),
        })
    return out


def fetch_opnsense_ipsec_peers(creds: dict[str, Any], *, opener: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    host = str(creds.get("host") or "").strip()
    key = str(creds.get("apiKey") or creds.get("user") or creds.get("username") or "").strip()
    secret = str(creds.get("apiSecret") or creds.get("password") or "").strip()
    if not host or not key or not secret:
        return []
    hp = int(creds.get("port") or 443)
    scheme = "https" if creds.get("useHttps", True) else "http"
    verify = bool(creds.get("verifySsl", False))
    auth = "Basic " + base64.b64encode(f"{key}:{secret}".encode("utf-8")).decode("ascii")
    url = f"{scheme}://{host}:{hp}/api/ipsec/sessions/search_phase1"
    try:
        st, raw = _http_get(url, {"Authorization": auth, "Accept": "application/json"}, verify_ssl=verify, opener=opener)
        if st != 200:
            return []
        data = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    except Exception:
        return []
    rows = data.get("rows") if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        remote = str(r.get("remote-host") or r.get("remote_host") or r.get("remote-id") or "").strip()
        if not remote:
            continue
        connected = bool(r.get("connected")) or str(r.get("status") or "").lower() in ("established", "up", "connected")
        label = str(r.get("description") or r.get("name") or f"IPsec {remote}").strip()[:80]
        out.append({
            "kind": "ipsec",
            "source": "opnsense",
            "sourceHost": host,
            "ip": remote,
            "localIp": str(r.get("local-host") or "").strip(),
            "label": label,
            "online": connected,
            "handshakeAgeSec": _parse_uptime_sec(r.get("install-time") or r.get("uptime")),
        })
    return out


def discover_ipsec_tunnels(saved: dict[str, Any], *, opener: Callable[..., Any] | None = None, use_cache: bool = True) -> list[dict[str, Any]]:
    """Query configured MikroTik RouterOS and OPNsense devices for active IPsec tunnels."""
    now = time.monotonic()
    if use_cache and opener is None and (now - float(_CACHE["ts"])) < _CACHE_TTL_SEC:
        return list(_CACHE["peers"])
    if not isinstance(saved, dict):
        return []

    seen_hosts: set[tuple[str, str]] = set()
    peers: list[dict[str, Any]] = []

    def _add_ros(row: dict[str, Any]) -> None:
        h = str(row.get("host") or "").strip().lower()
        if h and ("ros", h) not in seen_hosts:
            seen_hosts.add(("ros", h))
            peers.extend(fetch_routeros_ipsec_peers(row, opener=opener))

    def _add_opn(row: dict[str, Any]) -> None:
        h = str(row.get("host") or "").strip().lower()
        if h and ("opn", h) not in seen_hosts:
            seen_hosts.add(("opn", h))
            peers.extend(fetch_opnsense_ipsec_peers(row, opener=opener))

    # 1. Unified Network Devices list
    try:
        import lannoc_network_devices as _nd
        for d in _nd.devices(saved):
            if not isinstance(d, dict):
                continue
            dt = str(d.get("type") or "").strip().lower()
            if dt == "routeros":
                _add_ros(d)
            elif dt == "opnsense":
                _add_opn(d)
    except Exception:
        pass

    # 2. Legacy settings sections
    ros_sec = saved.get("routeros")
    if isinstance(ros_sec, dict):
        for r in (ros_sec.get("devices") or []):
            if isinstance(r, dict):
                _add_ros(r)
    fw_sec = saved.get("routerFirewall")
    if isinstance(fw_sec, dict) and str(fw_sec.get("type") or fw_sec.get("brand") or "").lower() == "opnsense":
        _add_opn(fw_sec)

    if use_cache and opener is None:
        _CACHE["ts"] = now
        _CACHE["peers"] = list(peers)
    return peers
