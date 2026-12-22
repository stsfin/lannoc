#!/usr/bin/env python3
"""
Lightweight, zero-dependency MikroTik SwOS / SwOS Lite HTTP client for Z9 Control Center.

Inspired by lanrat/python-mikrotik-swos:
  - Uses HTTP Digest authentication against `/sys.b`, `/link.b`, and `/sfp.b`
  - Parses SwOS hex-encoded JS object payloads (`0x...`, `'hex'`, `[...]`)
  - Updates switch node telemetry (`node["swos"]`) and Switchpanel ports (`node["ports"]`)
"""

from __future__ import annotations

import os
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_client_sync import client_state, form, saved_device, sync_list, typed

SPEED_LABELS = {
    0: "10M",
    1: "100M",
    2: "1G",
    3: "10G",
    5: "2.5G",
    6: "5G",
    7: "Auto",
}


def validate_swos_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise ValueError("MikroTik SwOS host/IP is required")
    if len(h) > 253 or any(c.isspace() for c in h):
        raise ValueError("Invalid MikroTik SwOS host")
    return h


def _parse_port(val: Any, default: int = 80) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except Exception:
        return default


def _decode_swos_hex_str(s: str) -> str:
    raw = str(s or "").strip()
    if not raw or len(raw) % 2 != 0:
        return raw
    try:
        return bytes.fromhex(raw).decode("utf-8", errors="replace").rstrip("\x00")
    except Exception:
        return raw


def _format_mac(hex_mac: str) -> str:
    clean = re.sub(r"[^0-9A-Fa-f]", "", str(hex_mac or ""))
    if len(clean) != 12:
        return ""
    up = clean.upper()
    if up in ("000000000000", "FFFFFFFFFFFF"):
        return ""
    return ":".join(up[i:i + 2] for i in range(0, 12, 2))


def parse_swos_object(text: str) -> dict[str, Any]:
    """Parse SwOS `{key:val,...}` response into a Python dictionary."""
    s = str(text or "").strip()
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1]
    out: dict[str, Any] = {}
    i = 0
    n = len(s)
    while i < n:
        while i < n and s[i] in " ,\r\n\t":
            i += 1
        if i >= n:
            break
        colon = s.find(":", i)
        if colon == -1:
            break
        key = s[i:colon].strip().strip("'\"")
        i = colon + 1
        while i < n and s[i] in " \t":
            i += 1
        if i >= n:
            break
        if s[i] == "[":
            end = s.find("]", i + 1)
            if end == -1:
                break
            inner = s[i + 1:end]
            items = []
            for part in inner.split(","):
                p = part.strip()
                if not p:
                    continue
                if p.startswith("'") and p.endswith("'"):
                    items.append(p[1:-1])
                elif p.startswith("0x") or p.startswith("0X"):
                    try:
                        items.append(int(p, 16))
                    except ValueError:
                        items.append(p)
                else:
                    try:
                        items.append(int(p))
                    except Exception:
                        items.append(p)
            out[key] = items
            i = end + 1
        elif s[i] == "'":
            end = s.find("'", i + 1)
            if end == -1:
                break
            out[key] = s[i + 1:end]
            i = end + 1
        else:
            end = i
            while end < n and s[end] not in ",}":
                end += 1
            tok = s[i:end].strip()
            if tok.startswith("0x") or tok.startswith("0X"):
                try:
                    out[key] = int(tok, 16)
                except ValueError:
                    out[key] = tok
            else:
                try:
                    out[key] = int(tok)
                except Exception:
                    out[key] = tok
            i = end
    return out


@dataclass
class SwosConfig:
    enabled: bool = False
    host: str = ""
    port: int = 80
    user: str = "admin"
    password: str = ""
    timeout_sec: float = 5.0
    auto_sync_on_scan: bool = False

    @classmethod
    def from_env(cls) -> "SwosConfig":
        return cls(
            enabled=os.environ.get("LANMAP_SWOS_ENABLED", "").lower() in ("1", "true", "yes"),
            host=os.environ.get("LANMAP_SWOS_HOST", "").strip(),
            port=_parse_port(os.environ.get("LANMAP_SWOS_PORT", "80"), 80),
            user=os.environ.get("LANMAP_SWOS_USER", "admin").strip() or "admin",
            password=os.environ.get("LANMAP_SWOS_PASSWORD", ""),
        )


class SwosClient:
    def __init__(self, cfg: SwosConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or SwosConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and self.cfg.host and self.cfg.password)

    def update_config(self, cfg: SwosConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _fetch_endpoint(self, base_url: str, path: str, user: str, password: str, timeout: float) -> dict[str, Any]:
        pm = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        pm.add_password(None, base_url, user, password)
        opener = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(pm))
        req = urllib.request.Request(f"{base_url}{path}", method="GET")
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return parse_swos_object(raw)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("MikroTik SwOS authentication failed (check username/password)") from exc
            raise RuntimeError(f"MikroTik SwOS HTTP {exc.code} on {path}") from exc

    def fetch_snapshot(
        self,
        host_override: Any = None,
        port_override: Any = None,
        user_override: Any = None,
        password_override: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg
        host = validate_swos_host(host_override if host_override not in (None, "") else cfg.host)
        port = _parse_port(port_override if port_override not in (None, "") else cfg.port, 80)
        user = str(user_override if user_override not in (None, "") else cfg.user).strip() or "admin"
        password = str(password_override if password_override not in (None, "") else cfg.password)
        if not password:
            raise ValueError("MikroTik SwOS password is required")

        base_url = f"http://{host}:{port}"
        sys_data = self._fetch_endpoint(base_url, "/sys.b", user, password, cfg.timeout_sec)
        link_data = self._fetch_endpoint(base_url, "/link.b", user, password, cfg.timeout_sec)

        port_count = int(link_data.get("prt") or 0)
        sfp_count = int(link_data.get("sfp") or 0)
        sfp_offset = int(link_data.get("sfpo") or max(0, port_count - sfp_count))
        en_mask = int(link_data.get("en") or 0)
        lnk_mask = int(link_data.get("lnk") or 0)
        dpx_mask = int(link_data.get("dpx") or 0)
        names_raw = link_data.get("nm") if isinstance(link_data.get("nm"), list) else []
        spds_raw = link_data.get("spd") if isinstance(link_data.get("spd"), list) else []

        ports: list[dict[str, Any]] = []
        up_count = 0
        for idx in range(port_count):
            pname = _decode_swos_hex_str(str(names_raw[idx])) if idx < len(names_raw) else f"Port{idx + 1}"
            is_up = bool((lnk_mask >> idx) & 1)
            is_en = bool((en_mask >> idx) & 1)
            is_dpx = bool((dpx_mask >> idx) & 1)
            spd_code = int(spds_raw[idx]) if idx < len(spds_raw) and isinstance(spds_raw[idx], int) else 7
            spd_label = SPEED_LABELS.get(spd_code, "Auto")
            is_sfp = idx >= sfp_offset and sfp_count > 0
            if is_up:
                up_count += 1
            ports.append({
                "port": idx + 1,
                "name": pname,
                "up": is_up,
                "enabled": is_en,
                "duplex": "full" if is_dpx else "half",
                "speed": spd_label if is_up else ("Disabled" if not is_en else "Down"),
                "sfp": is_sfp,
            })

        raw_temp = sys_data.get("temp")
        temp_c = int(raw_temp) if isinstance(raw_temp, int) and 0 < raw_temp < 150 else None
        raw_upt = sys_data.get("upt")
        uptime_sec = int(raw_upt // 100) if isinstance(raw_upt, int) else 0

        return {
            "ok": True,
            "host": host,
            "port": port,
            "board": _decode_swos_hex_str(str(sys_data.get("brd") or "")) or "MikroTik SwOS",
            "identity": _decode_swos_hex_str(str(sys_data.get("id") or "")) or "MikroTik",
            "version": _decode_swos_hex_str(str(sys_data.get("ver") or "")),
            "serial": _decode_swos_hex_str(str(sys_data.get("sid") or "")),
            "mac": _format_mac(str(sys_data.get("mac") or "")),
            "uptimeSec": uptime_sec,
            "tempC": temp_c,
            "portCount": port_count,
            "upCount": up_count,
            "sfpCount": sfp_count,
            "ports": ports,
        }


def apply_swos_snapshot(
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
    snap_mac = str(snap.get("mac") or "").strip().upper()
    snap_sn = str(snap.get("serial") or "").strip().upper()
    target = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if snap_sn and str((n.get("swos") or {}).get("serial") or "").strip().upper() == snap_sn:
            target = n
            break
        if clean_host and clean_host in (n.get("ips") or []):
            target = n
            break
    if target is None and snap_mac:
        for n in nodes:
            if not isinstance(n, dict):
                continue
            macs = [str(m).strip().upper() for m in (n.get("macs") or [])]
            if snap_mac == str(n.get("mac") or "").strip().upper() or snap_mac in macs:
                target = n
                break
    if target is None:
        ident_l = str(snap.get("identity") or "").strip().lower()
        for n in nodes:
            if not isinstance(n, dict):
                continue
            blob = f"{n.get('label', '')} {n.get('vendor', '')}".lower()
            if ident_l and ident_l != "mikrotik" and ident_l in blob:
                target = n
                break

    matched = 1 if target is not None else 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []

    if target is None:
        if not import_unmatched:
            unmatched = 1
            unmatched_sample.append({"name": snap.get("identity") or "MikroTik SwOS", "model": snap.get("board") or "SwOS", "type": "Switch", "mac": snap_mac, "ip": clean_host})
        else:
            existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
            slug = re.sub(r"[^a-z0-9]+", "-", str(snap.get("identity") or clean_host or "swos").lower()).strip("-")[:24] or "swos"
            new_id = f"swos-{slug}"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"swos-{slug}-{c}"
            target = {
                "id": new_id,
                "label": str(snap.get("identity") or snap.get("board") or clean_host or "MikroTik Switch"),
                "category": "switch",
                "ips": [clean_host] if clean_host else [],
                "mac": snap_mac,
                "macs": [snap_mac] if snap_mac else [],
                "vendor": f"MikroTik {snap.get('board') or ''}".strip(),
                "discoveredAt": now_iso,
                "source": "swos",
                "notes": f"Imported from MikroTik SwOS ({clean_host})",
                "x": 340,
                "y": 540,
            }
            nodes.append(target)
            gw = next((str(n.get("id")) for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() == "router"), None)
            if gw and gw != new_id:
                links.append({"id": f"swos-{gw}-{new_id}", "from": gw, "to": new_id, "type": "ethernet", "label": "SwOS Switch", "confirmed": False, "source": "swos"})
            imported = 1

    if target is not None:
        target["online"] = True
        target["lastSeen"] = now_iso
        if clean_host and clean_host not in (target.get("ips") or []):
            target.setdefault("ips", []).append(clean_host)
        if snap_mac:
            if not target.get("mac"):
                target["mac"] = snap_mac
            macs = [str(m).strip().upper() for m in (target.get("macs") or []) if str(m).strip()]
            if snap_mac not in macs:
                macs.insert(0, snap_mac)
                target["macs"] = macs
        if not target.get("vendor"):
            target["vendor"] = f"MikroTik {snap.get('board') or ''}".strip()
        target["ports"] = [
            {
                "port": p["port"],
                "name": p["name"],
                "up": p["up"],
                "speed": p["speed"],
                "sfp": p["sfp"],
            }
            for p in (snap.get("ports") or [])
        ]
        pc = int(snap.get("portCount") or 0)
        if pc > 0 and (not target.get("portCapacity") or target.get("portCapacitySource") == "swos"):
            target["portCapacity"] = pc
            target["portCapacitySource"] = "swos"
        target["swos"] = {
            "host": clean_host,
            "board": snap.get("board") or "MikroTik SwOS",
            "identity": snap.get("identity") or "MikroTik",
            "version": snap.get("version") or "",
            "serial": snap.get("serial") or "",
            "mac": snap_mac,
            "uptimeSec": int(snap.get("uptimeSec") or 0),
            "tempC": snap.get("tempC"),
            "portCount": pc,
            "upCount": int(snap.get("upCount") or 0),
            "sfpCount": int(snap.get("sfpCount") or 0),
            "ports": snap.get("ports") or [],
            "syncedAt": now_iso,
        }
    return {
        "nodeId": target.get("id") if target else None,
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "board": snap.get("board"),
        "upCount": snap.get("upCount", 0),
        "portCount": snap.get("portCount", 0),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    inc = form(req, "swos")
    if inc is None:
        return
    state = client_state(req, "swos")
    client = state["client"]
    cfg = client.cfg
    saved = saved_device(state, str(inc.get("switchId") or "").strip()) or {"host": cfg.host, "port": cfg.port, "user": cfg.user, "password": cfg.password}
    req.send(200, client.fetch_snapshot(
        host_override=typed(inc, "host", saved["host"]),
        port_override=typed(inc, "port", saved["port"]),
        user_override=typed(inc, "user", saved["user"]),
        password_override=str(typed(inc, "password", saved["password"])),
    ))


def _on_synced(status: dict[str, Any], snap: dict[str, Any]) -> None:
    status.update({"board": snap.get("board") or "MikroTik SwOS", "version": snap.get("version") or "",
                   "upCount": int(snap.get("upCount") or 0), "portCount": int(snap.get("portCount") or 0)})


def _env_switch(client: Any) -> list[dict[str, Any]]:
    """The one switch set up through the environment variables, when none is saved in Settings."""
    cfg = client.cfg
    return [{"id": "swos-1", "host": cfg.host, "port": cfg.port, "user": cfg.user, "password": cfg.password}] if client.is_configured else []


def _route_sync(req: Any) -> None:
    sync_list(req, "swos", "switchId",
              lambda c, d: c.fetch_snapshot(host_override=d["host"], port_override=d["port"], user_override=d["user"], password_override=d["password"]),
              apply_swos_snapshot, disabled="MikroTik SwOS is disabled in Settings",
              none_configured="No configured MikroTik SwOS switches (add a switch with host & password in Settings)",
              on_synced=_on_synced, fallback=_env_switch)


ROUTES = [
    ("POST", "/api/swos/test", _route_test, None),
    ("POST", "/api/swos/sync", _route_sync, None),
]
