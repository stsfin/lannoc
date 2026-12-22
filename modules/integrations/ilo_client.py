#!/usr/bin/env python3
"""
Lightweight, zero-dependency HPE iLO RESTful API (Redfish) client for Z9 Control Center.

Supports HPE iLO 4 / iLO 5 / iLO 6 via standard Redfish endpoints:
  - /redfish/v1/
  - /redfish/v1/Systems/1/
  - /redfish/v1/Managers/1/
  - /redfish/v1/Chassis/1/Thermal/
  - /redfish/v1/Chassis/1/Power/
"""

from __future__ import annotations

import base64
import ipaddress
import json
import os
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_client_sync import client_state, form, sync_one, typed


def validate_ilo_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise ValueError("HP iLO host/IP is required")
    if len(h) > 253 or any(c.isspace() for c in h):
        raise ValueError("Invalid HP iLO host")
    return h


def _parse_port(val: Any, default: int = 443) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except Exception:
        return default


@dataclass
class IloConfig:
    enabled: bool = False
    host: str = ""
    port: int = 443
    user: str = "Administrator"
    password: str = ""
    verify_ssl: bool = False
    timeout_sec: float = 8.0
    auto_sync_on_scan: bool = False

    @classmethod
    def from_env(cls) -> "IloConfig":
        return cls(
            enabled=os.environ.get("LANMAP_ILO_ENABLED", "").lower() in ("1", "true", "yes"),
            host=os.environ.get("LANMAP_ILO_HOST", "").strip(),
            port=_parse_port(os.environ.get("LANMAP_ILO_PORT", "443"), 443),
            user=os.environ.get("LANMAP_ILO_USER", "Administrator").strip() or "Administrator",
            password=os.environ.get("LANMAP_ILO_PASSWORD", ""),
            verify_ssl=os.environ.get("LANMAP_ILO_VERIFY_SSL", "").lower() in ("1", "true", "yes"),
        )


class IloClient:
    def __init__(self, cfg: IloConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or IloConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and self.cfg.host and self.cfg.password)

    def update_config(self, cfg: IloConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _get_json(self, base_url: str, path: str, auth_header: str, verify_ssl: bool, timeout: float) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{base_url}{path}",
            headers={
                "Authorization": auth_header,
                "Accept": "application/json",
                "OData-Version": "4.0",
            },
            method="GET",
        )
        ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw)
                return data if isinstance(data, dict) else {}
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("HP iLO authentication failed (check username/password)") from exc
            raise RuntimeError(f"HP iLO HTTP {exc.code} on {path}") from exc

    def fetch_snapshot(
        self,
        host_override: Any = None,
        port_override: Any = None,
        user_override: Any = None,
        password_override: Any = None,
        verify_ssl_override: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg
        host = validate_ilo_host(host_override if host_override not in (None, "") else cfg.host)
        port = _parse_port(port_override if port_override not in (None, "") else cfg.port, 443)
        user = str(user_override if user_override not in (None, "") else cfg.user).strip() or "Administrator"
        password = str(password_override if password_override not in (None, "") else cfg.password)
        if not password:
            raise ValueError("HP iLO password is required")
        verify_ssl = bool(cfg.verify_ssl if verify_ssl_override is None else verify_ssl_override)

        base_url = f"https://{host}:{port}"
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        auth_header = f"Basic {token}"

        def _try_get(path: str) -> dict[str, Any]:
            try:
                return self._get_json(base_url, path, auth_header, verify_ssl, cfg.timeout_sec)
            except Exception:
                return {}

        root = self._get_json(base_url, "/redfish/v1/", auth_header, verify_ssl, cfg.timeout_sec)
        sys_data = _try_get("/redfish/v1/Systems/1/")
        mgr_data = _try_get("/redfish/v1/Managers/1/")
        therm_data = _try_get("/redfish/v1/Chassis/1/Thermal/")
        power_data = _try_get("/redfish/v1/Chassis/1/Power/")

        temps = [
            float(t.get("ReadingCelsius"))
            for t in (therm_data.get("Temperatures") or [])
            if isinstance(t, dict) and t.get("ReadingCelsius") is not None
        ]
        inlet_temp = next(
            (
                float(t.get("ReadingCelsius"))
                for t in (therm_data.get("Temperatures") or [])
                if isinstance(t, dict) and "inlet" in str(t.get("Name") or "").lower() and t.get("ReadingCelsius") is not None
            ),
            None,
        )
        fans = [
            f for f in (therm_data.get("Fans") or []) if isinstance(f, dict)
        ]
        pwr_ctrl = (power_data.get("PowerControl") or [{}])[0] if isinstance(power_data.get("PowerControl"), list) and power_data.get("PowerControl") else {}
        proc_sum = sys_data.get("ProcessorSummary") if isinstance(sys_data.get("ProcessorSummary"), dict) else {}
        mem_sum = sys_data.get("MemorySummary") if isinstance(sys_data.get("MemorySummary"), dict) else {}
        sys_status = sys_data.get("Status") if isinstance(sys_data.get("Status"), dict) else {}

        return {
            "ok": True,
            "host": host,
            "port": port,
            "redfishVersion": str(root.get("RedfishVersion") or ""),
            "iloVersion": str(mgr_data.get("FirmwareVersion") or ""),
            "model": str(sys_data.get("Model") or "HPE ProLiant"),
            "manufacturer": str(sys_data.get("Manufacturer") or "HPE"),
            "serialNumber": str(sys_data.get("SerialNumber") or ""),
            "hostName": str(sys_data.get("HostName") or ""),
            "biosVersion": str(sys_data.get("BiosVersion") or ""),
            "powerState": str(sys_data.get("PowerState") or ""),
            "health": str(sys_status.get("Health") or "OK"),
            "cpuCount": int(proc_sum.get("Count") or 0),
            "cpuModel": str(proc_sum.get("Model") or ""),
            "memoryGiB": mem_sum.get("TotalSystemMemoryGiB"),
            "inletTempC": round(inlet_temp, 1) if inlet_temp is not None else None,
            "maxTempC": round(max(temps), 1) if temps else None,
            "fanCount": len(fans),
            "powerWatts": pwr_ctrl.get("PowerConsumedWatts"),
        }


def apply_ilo_snapshot(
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
    snap_sn = str(snap.get("serialNumber") or "").strip().upper()
    target = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if snap_sn and str((n.get("ilo") or {}).get("serialNumber") or "").strip().upper() == snap_sn:
            target = n
            break
        if clean_host and clean_host in (n.get("ips") or []):
            target = n
            break
    if target is None:
        hname = str(snap.get("hostName") or "").strip().lower()
        for n in nodes:
            if not isinstance(n, dict):
                continue
            blob = f"{n.get('label', '')} {n.get('vendor', '')}".lower()
            if (hname and hname in blob) or "ilo" in blob or "proliant" in blob or "microserver" in blob:
                target = n
                break

    matched = 1 if target is not None else 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []

    if target is None:
        if not import_unmatched:
            unmatched = 1
            unmatched_sample.append({"name": snap.get("hostName") or snap.get("model") or "HPE ProLiant", "model": snap.get("model") or "HPE iLO", "type": "Server", "mac": "", "ip": clean_host})
        else:
            existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
            new_id = "ilo-server"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"ilo-server-{c}"
            target = {
                "id": new_id,
                "label": str(snap.get("hostName") or snap.get("model") or clean_host or "HPE ProLiant"),
                "category": "server",
                "ips": [clean_host] if clean_host else [],
                "vendor": str(snap.get("model") or "HPE ProLiant"),
                "discoveredAt": now_iso,
                "source": "ilo",
                "notes": f"Imported from HPE iLO ({clean_host})",
                "x": 360,
                "y": 640,
            }
            nodes.append(target)
            gw = next((str(n.get("id")) for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() in ("switch", "router")), None)
            if gw and gw != new_id:
                links.append({"id": f"ilo-{gw}-{new_id}", "from": gw, "to": new_id, "type": "ethernet", "label": "iLO", "confirmed": False, "source": "ilo"})
            imported = 1

    if target is not None:
        target["online"] = True
        target["lastSeen"] = now_iso
        if clean_host and clean_host not in (target.get("ips") or []):
            target.setdefault("ips", []).append(clean_host)
        target["ilo"] = {
            "host": clean_host,
            "model": snap.get("model") or "HPE ProLiant",
            "iloVersion": snap.get("iloVersion") or "",
            "serialNumber": snap.get("serialNumber") or "",
            "hostName": snap.get("hostName") or "",
            "biosVersion": snap.get("biosVersion") or "",
            "powerState": snap.get("powerState") or "",
            "health": snap.get("health") or "OK",
            "cpuCount": int(snap.get("cpuCount") or 0),
            "cpuModel": snap.get("cpuModel") or "",
            "memoryGiB": snap.get("memoryGiB"),
            "inletTempC": snap.get("inletTempC"),
            "maxTempC": snap.get("maxTempC"),
            "fanCount": int(snap.get("fanCount") or 0),
            "powerWatts": snap.get("powerWatts"),
            "syncedAt": now_iso,
        }
    return {
        "nodeId": target.get("id") if target else None,
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "model": snap.get("model"),
        "health": snap.get("health"),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    inc = form(req, "ilo")
    if inc is None:
        return
    client = client_state(req, "ilo")["client"]
    cfg = client.cfg
    req.send(200, client.fetch_snapshot(
        host_override=typed(inc, "host", cfg.host),
        port_override=typed(inc, "port", cfg.port),
        user_override=typed(inc, "user", cfg.user),
        password_override=str(typed(inc, "password", cfg.password)),
        verify_ssl_override=inc["verifySsl"] if "verifySsl" in inc else cfg.verify_ssl,
    ))


def _route_sync(req: Any) -> None:
    sync_one(req, "ilo", apply_ilo_snapshot, not_configured={"error": "HP iLO not configured (enable and enter host/password in Settings)"},
             status=lambda s: {"model": s.get("model") or "HPE ProLiant", "iloVersion": s.get("iloVersion") or "", "health": s.get("health") or "OK"},
             extra=lambda res: {"nodeId": res.get("nodeId")})


ROUTES = [
    ("POST", "/api/ilo/test", _route_test, None),
    ("POST", "/api/ilo/sync", _route_sync, None),
]
