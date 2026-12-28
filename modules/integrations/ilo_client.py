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
import os
import re
import threading
import urllib.request
from dataclasses import dataclass
from typing import Any

from z9_client_sync import ask_device_json, client_state, find_node, form, not_set_up, not_this_service, only_one, sync_one, test_secret, typed
from z9_common import KeyedError, ipv6_literal, url_host

SERVICE = "HP iLO"
_SERVER_WORDS = re.compile(r"\b(ilo|proliant|microserver)\b", re.I)


def validate_ilo_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if v6 := ipv6_literal(h):
        return v6
    if len(h) > 253 or any(c.isspace() for c in h):
        raise KeyedError("shErrHost", "HP iLO: type only an IP address or a host name, without http://, a port or a path.", {"name": "HP iLO"})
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
        data = ask_device_json(SERVICE, req, timeout, verify_ssl=verify_ssl)
        if not isinstance(data, dict):
            raise not_this_service(SERVICE)
        return data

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
            raise KeyedError("errPasswordMissing", f"Enter the password of {SERVICE}.", {"service": SERVICE})
        verify_ssl = bool(cfg.verify_ssl if verify_ssl_override is None else verify_ssl_override)

        base_url = f"https://{url_host(host)}:{port}"
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        auth_header = f"Basic {token}"

        def _try_get(path: str) -> dict[str, Any]:
            try:
                return self._get_json(base_url, path, auth_header, verify_ssl, cfg.timeout_sec)
            except KeyedError:  # not every model has them
                return {}

        root = self._get_json(base_url, "/redfish/v1/", auth_header, verify_ssl, cfg.timeout_sec)
        if "RedfishVersion" not in root:
            raise not_this_service(SERVICE)

        def _first_member(coll_path: str, fallback: str) -> str:
            coll = _try_get(coll_path)
            members = coll.get("Members") if isinstance(coll.get("Members"), list) else []
            first = next((str(m.get("@odata.id") or "").strip() for m in members if isinstance(m, dict) and m.get("@odata.id")), "")
            return first if first.startswith("/redfish/") else fallback  # the sign-in goes along: never to another address

        sys_path = _first_member("/redfish/v1/Systems/", "/redfish/v1/Systems/1/")
        mgr_path = _first_member("/redfish/v1/Managers/", "/redfish/v1/Managers/1/")
        chs_path = _first_member("/redfish/v1/Chassis/", "/redfish/v1/Chassis/1/")
        chs_base = chs_path.rstrip("/")

        # The page above answers to everybody: only this one shows that the sign-in is right.
        sys_data = self._get_json(base_url, sys_path, auth_header, verify_ssl, cfg.timeout_sec)
        mgr_data = _try_get(mgr_path)
        therm_data = _try_get(f"{chs_base}/Thermal/")
        power_data = _try_get(f"{chs_base}/Power/")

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
        pwr_watts = pwr_ctrl.get("PowerConsumedWatts")
        if pwr_watts is None and isinstance(pwr_ctrl.get("PowerMetrics"), dict):
            pwr_watts = pwr_ctrl["PowerMetrics"].get("AverageConsumedWatts")
        proc_sum = sys_data.get("ProcessorSummary") if isinstance(sys_data.get("ProcessorSummary"), dict) else {}
        mem_sum = sys_data.get("MemorySummary") if isinstance(sys_data.get("MemorySummary"), dict) else {}
        sys_status = sys_data.get("Status") if isinstance(sys_data.get("Status"), dict) else {}
        mfg = str(sys_data.get("Manufacturer") or "HPE")
        bmc_kind = "idrac" if ("dell" in mfg.lower() or "idrac" in mgr_path.lower() or "poweredge" in str(sys_data.get("Model") or "").lower()) else "ilo"

        return {
            "ok": True,
            "host": host,
            "port": port,
            "bmcKind": bmc_kind,
            "redfishVersion": str(root.get("RedfishVersion") or ""),
            "iloVersion": str(mgr_data.get("FirmwareVersion") or ""),
            "model": str(sys_data.get("Model") or ""),
            "manufacturer": mfg,
            "serialNumber": str(sys_data.get("SerialNumber") or ""),
            "hostName": str(sys_data.get("HostName") or ""),
            "biosVersion": str(sys_data.get("BiosVersion") or ""),
            "powerState": str(sys_data.get("PowerState") or ""),
            "health": str(sys_status.get("Health") or ""),
            "cpuCount": int(proc_sum.get("Count") or 0),
            "cpuModel": str(proc_sum.get("Model") or ""),
            "memoryGiB": mem_sum.get("TotalSystemMemoryGiB"),
            "inletTempC": round(inlet_temp, 1) if inlet_temp is not None else None,
            "maxTempC": round(max(temps), 1) if temps else None,
            "fanCount": len(fans),
            "powerWatts": pwr_watts,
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
    name = str(snap.get("hostName") or "").strip()
    target = find_node(nodes, "ilo", serial=snap.get("serialNumber"), host=clean_host, name=name) or find_node(nodes, "ilo", name=name.split(".")[0]) \
        or only_one(nodes, lambda n: not n.get("ilo") and _SERVER_WORDS.search(f"{n.get('label', '')} {n.get('vendor', '')}"))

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
        target["online"] = snap.get("powerState") != "Off"  # iLO answers also while the server is off
        if target["online"]:
            target["lastSeen"] = now_iso
        if clean_host and clean_host not in (target.get("ips") or []):
            target.setdefault("ips", []).append(clean_host)
        target["ilo"] = {
            "host": clean_host,
            "bmcKind": snap.get("bmcKind") or "ilo",
            "manufacturer": snap.get("manufacturer") or "",
            "model": snap.get("model") or "",
            "iloVersion": snap.get("iloVersion") or "",
            "serialNumber": snap.get("serialNumber") or "",
            "hostName": snap.get("hostName") or "",
            "biosVersion": snap.get("biosVersion") or "",
            "powerState": snap.get("powerState") or "",
            "health": snap.get("health") or "",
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


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in z9_client_sync.py.

def _route_test(req: Any) -> None:
    inc = form(req, "ilo")
    if inc is None:
        return
    client = client_state(req, "ilo")["client"]
    cfg = client.cfg
    host, port = typed(inc, "host", cfg.host), typed(inc, "port", cfg.port)
    req.send(200, client.fetch_snapshot(
        host_override=host,
        port_override=port,
        user_override=typed(inc, "user", cfg.user),
        password_override=test_secret(inc, "password", cfg.password, (True, host, port), (True, cfg.host, cfg.port)),
        verify_ssl_override=inc["verifySsl"] if "verifySsl" in inc else cfg.verify_ssl,
    ))


def status_fields(s: dict[str, Any]) -> dict[str, Any]:
    return {"model": s.get("model") or "", "iloVersion": s.get("iloVersion") or "", "health": s.get("health") or ""}


def _route_sync(req: Any) -> None:
    sync_one(req, "ilo", apply_ilo_snapshot, not_configured=not_set_up(SERVICE), status=status_fields,
             extra=lambda res: {"nodeId": res.get("nodeId")})


ROUTES = [
    ("POST", "/api/ilo/test", _route_test, None),
    ("POST", "/api/ilo/sync", _route_sync, None),
]
