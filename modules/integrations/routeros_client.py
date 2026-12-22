#!/usr/bin/env python3
"""
Zero-dependency MikroTik RouterOS client for Z9 Control Center.

Supports:
  - RouterOS v7.1+ REST API (`https://<host>/rest/...` or `http://<host>/rest/...`)
  - Classic RouterOS binary API (`:8728` / `:8729`) as automatic fallback for RouterOS v6/v7
"""

from __future__ import annotations

import base64
import json
import os
import re
import socket
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_client_sync import client_state, saved_device, sync_list


def validate_ros_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise ValueError("MikroTik RouterOS host/IP is required")
    if len(h) > 253 or any(c.isspace() or c in "/\\@?#:;" for c in h):
        raise ValueError("Invalid MikroTik RouterOS host")
    return h


def _parse_port(val: Any, default: int = 443) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except Exception:
        return default


def _parse_ros_uptime(raw: Any) -> int:
    s = str(raw or "").strip()
    if not s:
        return 0
    if s.isdigit():
        return int(s)
    total = 0
    for num, unit in re.findall(r"(\d+)([wdhms])", s.lower()):
        n = int(num)
        if unit == "w":
            total += n * 604800
        elif unit == "d":
            total += n * 86400
        elif unit == "h":
            total += n * 3600
        elif unit == "m":
            total += n * 60
        elif unit == "s":
            total += n
    return total


# Minimal RouterOS Binary API (:8728 / :8729) helpers
def _encode_word(word: str) -> bytes:
    b = word.encode("utf-8")
    ln = len(b)
    if ln < 0x80:
        hdr = bytes([ln])
    elif ln < 0x4000:
        hdr = (ln | 0x8000).to_bytes(2, "big")
    elif ln < 0x200000:
        hdr = (ln | 0xC00000).to_bytes(3, "big")
    else:
        hdr = (ln | 0xE0000000).to_bytes(4, "big")
    return hdr + b


def _read_len(sock: socket.socket) -> int:
    b0 = sock.recv(1)
    if not b0:
        raise EOFError("RouterOS API closed")
    c = b0[0]
    if c < 0x80:
        return c
    if (c & 0xC0) == 0x80:
        b1 = sock.recv(1)[0]
        return ((c & 0x3F) << 8) | b1
    if (c & 0xE0) == 0xC0:
        rest = sock.recv(2)
        return ((c & 0x1F) << 16) | (rest[0] << 8) | rest[1]
    rest = sock.recv(3)
    return ((c & 0x0F) << 24) | (rest[0] << 16) | (rest[1] << 8) | rest[2]


def _read_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("RouterOS API EOF")
        buf.extend(chunk)
    return bytes(buf)


def _send_sentence(sock: socket.socket, words: list[str]) -> None:
    sock.sendall(b"".join(_encode_word(w) for w in words) + b"\x00")


def _read_reply(sock: socket.socket) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    while True:
        sentence: list[str] = []
        while True:
            ln = _read_len(sock)
            if ln == 0:
                break
            sentence.append(_read_exact(sock, ln).decode("utf-8", errors="replace"))
        if not sentence:
            continue
        tag = sentence[0]
        item = {}
        for w in sentence[1:]:
            if w.startswith("=") and "=" in w[1:]:
                k, v = w[1:].split("=", 1)
                item[k] = v
        if tag == "!re":
            rows.append(item)
        elif tag == "!done":
            break
        elif tag in ("!trap", "!fatal"):
            raise RuntimeError(item.get("message") or f"RouterOS API {tag}")
    return rows


@dataclass
class RouterOsConfig:
    enabled: bool = False
    auto_sync_on_scan: bool = False
    timeout_sec: float = 6.0

    @classmethod
    def from_env(cls) -> "RouterOsConfig":
        return cls(
            enabled=os.environ.get("LANMAP_ROUTEROS_ENABLED", "").lower() in ("1", "true", "yes"),
        )


class RouterOsClient:
    def __init__(self, cfg: RouterOsConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or RouterOsConfig.from_env()

    def update_config(self, cfg: RouterOsConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _rest_get(self, base_url: str, path: str, auth_header: str, verify_ssl: bool, timeout: float) -> Any:
        req = urllib.request.Request(
            f"{base_url}{path}",
            headers={"Authorization": auth_header, "Accept": "application/json"},
            method="GET",
        )
        ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("RouterOS REST auth failed (check username/password)") from exc
            raise RuntimeError(f"RouterOS REST HTTP {exc.code} on {path}") from exc

    def _fetch_rest(self, host: str, port: int, https: bool, verify_ssl: bool, user: str, password: str, timeout: float) -> dict[str, Any]:
        scheme = "https" if https else "http"
        base_url = f"{scheme}://{host}:{port}"
        tok = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        auth = f"Basic {tok}"
        res = self._rest_get(base_url, "/rest/system/resource", auth, verify_ssl, timeout)
        ident = self._rest_get(base_url, "/rest/system/identity", auth, verify_ssl, timeout)
        ifaces = self._rest_get(base_url, "/rest/interface", auth, verify_ssl, timeout)
        if not isinstance(res, dict):
            res = {}
        if not isinstance(ident, dict):
            ident = {}
        if not isinstance(ifaces, list):
            ifaces = []
        return self._build_snapshot(host, port, "rest", res, ident, ifaces)

    def _fetch_binary_api(self, host: str, port: int, use_tls: bool, verify_ssl: bool, user: str, password: str, timeout: float) -> dict[str, Any]:
        raw_sock = socket.create_connection((host, port), timeout=timeout)
        sock: socket.socket = raw_sock
        if use_tls:
            ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
            sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        sock.settimeout(timeout)
        try:
            _send_sentence(sock, ["/login", f"=name={user}", f"=password={password}"])
            _read_reply(sock)
            _send_sentence(sock, ["/system/resource/print"])
            res_list = _read_reply(sock)
            _send_sentence(sock, ["/system/identity/print"])
            id_list = _read_reply(sock)
            _send_sentence(sock, ["/interface/print"])
            ifaces = _read_reply(sock)
            return self._build_snapshot(host, port, "api", res_list[0] if res_list else {}, id_list[0] if id_list else {}, ifaces)
        finally:
            try:
                sock.close()
            except Exception:
                pass

    def _build_snapshot(self, host: str, port: int, mode: str, res: dict[str, Any], ident: dict[str, Any], ifaces: list[dict[str, Any]]) -> dict[str, Any]:
        total_mem = int(res.get("total-memory") or 0)
        free_mem = int(res.get("free-memory") or 0)
        mem_pct = round(((total_mem - free_mem) / total_mem) * 100.0, 1) if total_mem > 0 else None
        cpu_load = int(res.get("cpu-load") or 0) if str(res.get("cpu-load") or "").isdigit() else None

        ports: list[dict[str, Any]] = []
        up_count = 0
        for idx, iface in enumerate(ifaces[:64]):
            if not isinstance(iface, dict):
                continue
            itype = str(iface.get("type") or "").lower()
            if itype in ("bridge", "vlan", "loopback", "veth"):
                continue
            running = str(iface.get("running") or "").lower() in ("true", "yes", "1")
            disabled = str(iface.get("disabled") or "").lower() in ("true", "yes", "1")
            name = str(iface.get("name") or iface.get("default-name") or f"Port{idx + 1}")
            is_sfp = "sfp" in name.lower()
            if running:
                up_count += 1
            ports.append({
                "port": len(ports) + 1,
                "name": name,
                "up": running,
                "speed": "Disabled" if disabled else ("Up" if running else "Down"),
                "sfp": is_sfp,
            })

        return {
            "ok": True,
            "host": host,
            "port": port,
            "mode": mode,
            "identity": str(ident.get("name") or "MikroTik"),
            "board": str(res.get("board-name") or "RouterOS"),
            "version": str(res.get("version") or ""),
            "architecture": str(res.get("architecture-name") or ""),
            "uptimeSec": _parse_ros_uptime(res.get("uptime")),
            "cpuLoad": cpu_load,
            "memPct": mem_pct,
            "portCount": len(ports),
            "upCount": up_count,
            "ports": ports,
        }

    def fetch_snapshot(
        self,
        *,
        host: str,
        port: int = 443,
        mode: str = "rest",
        https: bool = True,
        verify_ssl: bool = False,
        user: str = "admin",
        password: str = "",
    ) -> dict[str, Any]:
        clean_host = validate_ros_host(host)
        if not password:
            raise ValueError("MikroTik RouterOS password is required")
        timeout = self.cfg.timeout_sec
        m = str(mode or "rest").strip().lower()
        if m == "api":
            p_num = _parse_port(port, 8729 if https else 8728)
            use_tls = (p_num == 8729) or (bool(https) and p_num != 8728)
            return self._fetch_binary_api(clean_host, p_num, use_tls, verify_ssl, user, password, timeout)
        return self._fetch_rest(clean_host, _parse_port(port, 443 if https else 80), https, verify_ssl, user, password, timeout)


def _infer_routeros_category(board: str) -> str:
    b = str(board or "").lower()
    if any(k in b for k in ("crs", "css", "switch")):
        return "switch"
    if any(k in b for k in ("cap", "wap", "audience", "cube")):
        return "ap"
    return "router"


def apply_routeros_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    host: str = "",
    import_unmatched: bool = False,
) -> dict[str, Any]:
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    clean_host = str(host or snap.get("host") or "").strip()
    ident_l = str(snap.get("identity") or "").strip().lower()
    target = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if clean_host and clean_host in (n.get("ips") or []):
            target = n
            break
    if target is None and ident_l:
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if ident_l in str(n.get("label") or "").lower():
                target = n
                break

    matched = 1 if target is not None else 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []

    if target is None:
        if not import_unmatched:
            unmatched = 1
            unmatched_sample.append({"name": snap.get("identity") or "MikroTik", "model": snap.get("board") or "RouterOS", "type": "RouterOS", "mac": "", "ip": clean_host})
        else:
            existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
            slug = re.sub(r"[^a-z0-9]+", "-", str(snap.get("identity") or clean_host or "mikrotik").lower()).strip("-")[:24] or "mikrotik"
            new_id = f"routeros-{slug}"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"routeros-{slug}-{c}"
            cat = _infer_routeros_category(snap.get("board") or "")
            target = {
                "id": new_id,
                "label": str(snap.get("identity") or snap.get("board") or clean_host or "MikroTik"),
                "category": cat,
                "ips": [clean_host] if clean_host else [],
                "vendor": f"MikroTik {snap.get('board') or ''}".strip(),
                "discoveredAt": now_iso,
                "source": "routeros",
                "notes": f"Imported from MikroTik RouterOS ({clean_host})",
                "x": 320,
                "y": 540,
            }
            nodes.append(target)
            gw = next((str(n.get("id")) for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() == "router" and str(n.get("id")) != new_id), None)
            if gw:
                links.append({"id": f"routeros-{gw}-{new_id}", "from": gw, "to": new_id, "type": "ethernet", "label": "RouterOS", "confirmed": False, "source": "routeros"})
            imported = 1

    if target is not None:
        target["online"] = True
        target["lastSeen"] = now_iso
        if clean_host and clean_host not in (target.get("ips") or []):
            target.setdefault("ips", []).append(clean_host)
        if not target.get("vendor"):
            target["vendor"] = f"MikroTik {snap.get('board') or ''}".strip()
        if snap.get("ports"):
            target["ports"] = snap["ports"]
        pc = int(snap.get("portCount") or 0)
        if pc > 0 and (not target.get("portCapacity") or target.get("portCapacitySource") == "routeros"):
            target["portCapacity"] = pc
            target["portCapacitySource"] = "routeros"
        target["routeros"] = {
            "host": clean_host,
            "identity": snap.get("identity") or "MikroTik",
            "board": snap.get("board") or "RouterOS",
            "version": snap.get("version") or "",
            "uptimeSec": int(snap.get("uptimeSec") or 0),
            "cpuLoad": snap.get("cpuLoad"),
            "memPct": snap.get("memPct"),
            "portCount": pc,
            "upCount": int(snap.get("upCount") or 0),
            "syncedAt": now_iso,
        }
    return {
        "nodeId": target.get("id") if target else None,
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "board": snap.get("board"),
        "identity": snap.get("identity"),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    inc = body["routeros"] if isinstance(body.get("routeros"), dict) else body
    state = client_state(req, "routeros")
    saved = saved_device(state, str(inc.get("deviceId") or "").strip()) or {}
    req.send(200, state["client"].fetch_snapshot(
        host=inc.get("host") or saved.get("host") or "",
        port=_parse_port(inc.get("port") or saved.get("port") or 443, 443),
        mode=str(inc.get("mode") or saved.get("mode") or "rest").strip().lower(),
        https=bool(inc["https"]) if "https" in inc else saved.get("https", True),
        verify_ssl=bool(inc["verifySsl"]) if "verifySsl" in inc else saved.get("verifySsl", False),
        user=str(inc.get("user") or saved.get("user") or "admin").strip() or "admin",
        password=str(inc.get("password") or "") or saved.get("password", ""),
    ))


def _route_sync(req: Any) -> None:
    sync_list(req, "routeros", "deviceId",
              lambda c, d: c.fetch_snapshot(host=d["host"], port=d["port"], mode=d["mode"], https=d["https"], verify_ssl=d["verifySsl"], user=d["user"], password=d["password"]),
              apply_routeros_snapshot, disabled="MikroTik RouterOS is disabled in Settings", none_configured="No configured MikroTik RouterOS devices")


ROUTES = [
    ("POST", "/api/routeros/test", _route_test, None),
    ("POST", "/api/routeros/sync", _route_sync, None),
]
