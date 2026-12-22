#!/usr/bin/env python3
"""
Zero-dependency HPE ArubaOS-Switch (AOS-S) REST API client for Z9 Control Center.

Implements Aruba AOS-S REST API (`https://<host>/rest/v7/...` or `/rest/v4/...`):
  - Session login (`POST /rest/v7/login-sessions`) -> cookie auth
  - System status (`GET /system/status`)
  - Ports & speeds (`GET /ports`) & PoE status (`GET /poe/ports`, best-effort)
  - Logout cleanup (`DELETE /login-sessions`)
  - Populates `node["aruba"]` and `node["ports"]` for the Switch Patch Panel
"""

from __future__ import annotations

import json
import os
import re
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_client_sync import client_state, saved_device, sync_list


def validate_aruba_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise ValueError("HP Aruba switch host/IP is required")
    if len(h) > 253 or any(c.isspace() for c in h):
        raise ValueError("Invalid HP Aruba host")
    return h


def _parse_port(val: Any, default: int = 443) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except Exception:
        return default


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


@dataclass
class ArubaConfig:
    enabled: bool = False
    auto_sync_on_scan: bool = False
    timeout_sec: float = 8.0

    @classmethod
    def from_env(cls) -> "ArubaConfig":
        return cls(
            enabled=os.environ.get("LANMAP_ARUBA_ENABLED", "").lower() in ("1", "true", "yes"),
        )


class ArubaClient:
    def __init__(self, cfg: ArubaConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or ArubaConfig.from_env()

    def update_config(self, cfg: ArubaConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _req_json(
        self,
        url: str,
        *,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
        cookie: str = "",
        verify_ssl: bool = False,
        timeout: float = 8.0,
    ) -> dict[str, Any]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if cookie:
            headers["Cookie"] = cookie
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("HP Aruba authentication failed (check username/password)") from exc
            raise RuntimeError(f"HP Aruba HTTP {exc.code} on {url}") from exc

    def fetch_snapshot(
        self,
        *,
        host: str,
        port: int = 443,
        https: bool = True,
        verify_ssl: bool = False,
        user: str = "admin",
        password: str = "",
    ) -> dict[str, Any]:
        clean_host = validate_aruba_host(host)
        if not password:
            raise ValueError("HP Aruba password is required")
        scheme = "https" if https else "http"
        port_num = _parse_port(port, 443 if https else 80)
        base = f"{scheme}://{clean_host}:{port_num}"
        timeout = self.cfg.timeout_sec

        api_ver = "v7"
        cookie = ""
        last_err: Exception | None = None
        for ver in ("v7", "v4", "v3"):
            try:
                login_res = self._req_json(
                    f"{base}/rest/{ver}/login-sessions",
                    method="POST",
                    payload={"userName": user or "admin", "password": password},
                    verify_ssl=verify_ssl,
                    timeout=timeout,
                )
                cookie = str(login_res.get("cookie") or "")
                if cookie:
                    api_ver = ver
                    break
            except Exception as exc:
                last_err = exc
        if not cookie:
            raise RuntimeError(str(last_err or "HP Aruba login-sessions failed"))

        try:
            sys_res = self._req_json(f"{base}/rest/{api_ver}/system/status", cookie=cookie, verify_ssl=verify_ssl, timeout=timeout)
            ports_res = self._req_json(f"{base}/rest/{api_ver}/ports", cookie=cookie, verify_ssl=verify_ssl, timeout=timeout)
            poe_map: dict[str, dict[str, Any]] = {}
            try:
                poe_res = self._req_json(f"{base}/rest/{api_ver}/poe/ports", cookie=cookie, verify_ssl=verify_ssl, timeout=timeout)
                for p in (poe_res.get("port_poe") or []):
                    if isinstance(p, dict) and p.get("port_id"):
                        poe_map[str(p["port_id"])] = p
            except Exception:
                pass
        finally:
            try:
                self._req_json(f"{base}/rest/{api_ver}/login-sessions", method="DELETE", cookie=cookie, verify_ssl=verify_ssl, timeout=3.0)
            except Exception:
                pass

        raw_ports = ports_res.get("port_element") if isinstance(ports_res.get("port_element"), list) else []
        ports: list[dict[str, Any]] = []
        up_count = 0
        for idx, p in enumerate(raw_ports[:64]):
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or p.get("name") or (idx + 1))
            is_up = bool(p.get("is_port_up"))
            is_en = bool(p.get("is_port_enabled", True))
            mode = str(p.get("config_mode") or "")
            spd = "10G" if "10000" in mode else ("2.5G" if "2500" in mode else ("1G" if "1000" in mode else ("100M" if "100" in mode else ("Up" if is_up else ("Disabled" if not is_en else "Down")))))
            if is_up:
                up_count += 1
            poe_info = poe_map.get(pid) or {}
            ports.append({
                "port": idx + 1,
                "name": str(p.get("name") or pid),
                "up": is_up,
                "speed": spd if is_up else ("Disabled" if not is_en else "Down"),
                "sfp": "sfp" in str(p.get("trunk_mode") or "").lower() or "10000" in mode,
                "poeWatts": poe_info.get("power_consumption_in_watts"),
            })

        return {
            "ok": True,
            "host": clean_host,
            "port": port_num,
            "apiVersion": api_ver,
            "name": str(sys_res.get("name") or "Aruba Switch"),
            "model": str(sys_res.get("hardware_revision") or sys_res.get("product_model") or "HPE Aruba"),
            "firmware": str(sys_res.get("firmware_version") or ""),
            "serial": str(sys_res.get("serial_number") or ""),
            "mac": _norm_mac(sys_res.get("base_mac_address")),
            "portCount": len(ports),
            "upCount": up_count,
            "ports": ports,
        }


def apply_aruba_snapshot(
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
        if snap_sn and str((n.get("aruba") or {}).get("serial") or "").strip().upper() == snap_sn:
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
        name_l = str(snap.get("name") or "").strip().lower()
        for n in nodes:
            if not isinstance(n, dict):
                continue
            blob = f"{n.get('label', '')} {n.get('vendor', '')}".lower()
            if name_l and name_l in blob:
                target = n
                break

    matched = 1 if target is not None else 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []

    if target is None:
        if not import_unmatched:
            unmatched = 1
            unmatched_sample.append({"name": snap.get("name") or "Aruba Switch", "model": snap.get("model") or "HPE Aruba", "type": "Switch", "mac": snap_mac, "ip": clean_host})
        else:
            existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
            slug = re.sub(r"[^a-z0-9]+", "-", str(snap.get("name") or clean_host or "aruba").lower()).strip("-")[:24] or "aruba"
            new_id = f"aruba-sw-{slug}"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"aruba-sw-{slug}-{c}"
            target = {
                "id": new_id,
                "label": str(snap.get("name") or snap.get("model") or clean_host or "Aruba Switch"),
                "category": "switch",
                "ips": [clean_host] if clean_host else [],
                "mac": snap_mac,
                "macs": [snap_mac] if snap_mac else [],
                "vendor": f"HPE Aruba {snap.get('model') or ''}".strip(),
                "discoveredAt": now_iso,
                "source": "aruba",
                "notes": f"Imported from HP ArubaOS-Switch REST API ({clean_host})",
                "x": 300,
                "y": 540,
            }
            nodes.append(target)
            gw = next((str(n.get("id")) for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() == "router"), None)
            if gw and gw != new_id:
                links.append({"id": f"aruba-{gw}-{new_id}", "from": gw, "to": new_id, "type": "ethernet", "label": "Aruba Switch", "confirmed": False, "source": "aruba"})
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
            target["vendor"] = f"HPE Aruba {snap.get('model') or ''}".strip()
        if snap.get("ports"):
            target["ports"] = snap["ports"]
        pc = int(snap.get("portCount") or 0)
        if pc > 0 and (not target.get("portCapacity") or target.get("portCapacitySource") == "aruba"):
            target["portCapacity"] = pc
            target["portCapacitySource"] = "aruba"
        target["aruba"] = {
            "host": clean_host,
            "name": snap.get("name") or "Aruba Switch",
            "model": snap.get("model") or "HPE Aruba",
            "firmware": snap.get("firmware") or "",
            "serial": snap.get("serial") or "",
            "mac": snap_mac,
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
        "model": snap.get("model"),
        "upCount": snap.get("upCount", 0),
        "portCount": snap.get("portCount", 0),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    inc = body["aruba"] if isinstance(body.get("aruba"), dict) else body
    state = client_state(req, "aruba")
    saved = saved_device(state, str(inc.get("switchId") or "").strip()) or {}
    req.send(200, state["client"].fetch_snapshot(
        host=inc.get("host") or saved.get("host") or "",
        port=_parse_port(inc.get("port") or saved.get("port") or 443, 443),
        https=bool(inc["https"]) if "https" in inc else saved.get("https", True),
        verify_ssl=bool(inc["verifySsl"]) if "verifySsl" in inc else saved.get("verifySsl", False),
        user=str(inc.get("user") or saved.get("user") or "admin").strip() or "admin",
        password=str(inc.get("password") or "") or saved.get("password", ""),
    ))


def _route_sync(req: Any) -> None:
    sync_list(req, "aruba", "switchId",
              lambda c, d: c.fetch_snapshot(host=d["host"], port=d["port"], https=d["https"], verify_ssl=d["verifySsl"], user=d["user"], password=d["password"]),
              apply_aruba_snapshot, disabled="HP Aruba Switch API is disabled in Settings", none_configured="No configured HP Aruba switches")


ROUTES = [
    ("POST", "/api/aruba/test", _route_test, None),
    ("POST", "/api/aruba/sync", _route_sync, None),
]
