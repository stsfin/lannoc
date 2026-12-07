#!/usr/bin/env python3
"""
Zero-dependency Zyxel Nebula Open API client for LAN NOC.

Supports:
  - API Key authentication (`X-ZyxelNebula-APIKey`) against https://api.nebula.zyxel.com/v1/nebula/
  - Fetching organization sites & site devices (APs, switches, gateways)
  - Merging Nebula status/model/firmware/client count onto matching topology nodes
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_NEBULA_BASE = "https://api.nebula.zyxel.com/v1/nebula"


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


@dataclass
class NebulaConfig:
    enabled: bool = False
    api_key: str = ""
    org_id: str = ""
    site_id: str = ""
    base_url: str = DEFAULT_NEBULA_BASE
    auto_sync_on_scan: bool = False
    timeout_sec: float = 10.0

    @classmethod
    def from_env(cls) -> "NebulaConfig":
        return cls(
            enabled=os.environ.get("LANMAP_NEBULA_ENABLED", "").lower() in ("1", "true", "yes"),
            api_key=os.environ.get("LANMAP_NEBULA_API_KEY", "").strip(),
            org_id=os.environ.get("LANMAP_NEBULA_ORG_ID", "").strip(),
            site_id=os.environ.get("LANMAP_NEBULA_SITE_ID", "").strip(),
            base_url=os.environ.get("LANMAP_NEBULA_BASE_URL", DEFAULT_NEBULA_BASE).strip() or DEFAULT_NEBULA_BASE,
        )


class NebulaClient:
    def __init__(self, cfg: NebulaConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or NebulaConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and self.cfg.api_key and self.cfg.org_id)

    def update_config(self, cfg: NebulaConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _get(self, base_url: str, path: str, api_key: str, timeout: float) -> Any:
        url = f"{base_url.rstrip('/')}{path}"
        req = urllib.request.Request(
            url,
            headers={
                "X-ZyxelNebula-API-Key": api_key,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace").strip()[:240]
            except Exception:
                pass
            if exc.code in (401, 403):
                raise RuntimeError(f"Zyxel Nebula API key rejected ({exc.code}){': ' + err_body if err_body else ''}") from exc
            raise RuntimeError(f"Zyxel Nebula HTTP {exc.code} on {path}{': ' + err_body if err_body else ''}") from exc

    def fetch_snapshot(
        self,
        *,
        api_key_override: str = "",
        org_id_override: str = "",
        site_id_override: str = "",
        base_url_override: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg
        api_key = str(api_key_override or cfg.api_key).strip()
        org_id = str(org_id_override or cfg.org_id).strip()
        site_id = str(site_id_override or cfg.site_id).strip()
        base_url = str(base_url_override or cfg.base_url or DEFAULT_NEBULA_BASE).strip()
        if not api_key:
            raise ValueError("Zyxel Nebula API key is required")
        if not org_id:
            raise ValueError("Zyxel Nebula Organization ID is required")

        sites_raw = self._get(base_url, f"/organizations/{urllib.parse.quote(org_id)}/sites", api_key, cfg.timeout_sec)
        sites = sites_raw.get("data") if isinstance(sites_raw, dict) and isinstance(sites_raw.get("data"), list) else (sites_raw if isinstance(sites_raw, list) else [])

        target_sites = [s for s in sites if isinstance(s, dict) and (not site_id or str(s.get("id") or s.get("siteId") or "") == site_id)]
        if not target_sites and site_id:
            target_sites = [{"id": site_id, "name": site_id}]

        devices: list[dict[str, Any]] = []
        for s in target_sites:
            sid = str(s.get("id") or s.get("siteId") or "").strip()
            sname = str(s.get("name") or sid)
            if not sid:
                continue
            try:
                devs_raw = self._get(base_url, f"/organizations/{urllib.parse.quote(org_id)}/sites/{urllib.parse.quote(sid)}/devices", api_key, cfg.timeout_sec)
                dlist = devs_raw.get("data") if isinstance(devs_raw, dict) and isinstance(devs_raw.get("data"), list) else (devs_raw if isinstance(devs_raw, list) else [])
                for d in dlist:
                    if not isinstance(d, dict):
                        continue
                    devices.append({
                        "name": str(d.get("name") or d.get("hostname") or d.get("model") or "Nebula Device"),
                        "model": str(d.get("model") or ""),
                        "type": str(d.get("type") or d.get("deviceType") or ""),
                        "mac": _norm_mac(d.get("mac") or d.get("macAddress")),
                        "ip": str(d.get("lanIp") or d.get("ip") or d.get("wanIp") or "").strip(),
                        "serial": str(d.get("serialNumber") or d.get("sn") or ""),
                        "firmware": str(d.get("firmwareVersion") or d.get("firmware") or ""),
                        "status": str(d.get("status") or ""),
                        "online": str(d.get("status") or "").lower() in ("online", "up", "connected"),
                        "clients": d.get("clientCount"),
                        "siteName": sname,
                    })
            except Exception:
                continue

        return {
            "ok": True,
            "orgId": org_id,
            "siteCount": len(target_sites),
            "deviceCount": len(devices),
            "onlineCount": sum(1 for d in devices if d.get("online")),
            "devices": devices,
        }


def apply_nebula_snapshot(topo: dict[str, Any], snap: dict[str, Any], now_iso: str) -> dict[str, Any]:
    nodes = topo.get("nodes") or []
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n

    matched = 0
    for d in (snap.get("devices") or []):
        target = by_mac.get(d.get("mac") or "") or by_ip.get(d.get("ip") or "")
        if not target:
            continue
        matched += 1
        target["online"] = bool(d.get("online"))
        if target["online"]:
            target["lastSeen"] = now_iso
        if not target.get("vendor"):
            target["vendor"] = "Zyxel Nebula"
        target["nebula"] = {
            "model": d.get("model") or "",
            "type": d.get("type") or "",
            "firmware": d.get("firmware") or "",
            "serial": d.get("serial") or "",
            "status": d.get("status") or "",
            "siteName": d.get("siteName") or "",
            "clients": d.get("clients"),
            "syncedAt": now_iso,
        }
    return {"matched": matched, "deviceCount": snap.get("deviceCount", 0)}
