#!/usr/bin/env python3
"""
Zero-dependency Athom Homey / Homey Pro Local REST API client for Z9 Control Center.

Implements Homey API (`https://api.developer.homey.app/`):
  - Bearer API Key authentication (`Authorization: Bearer <token>`)
  - `/api/manager/system/` (Homey version, hostname, uptime)
  - `/api/manager/zones/zone/` (room/zone names)
  - `/api/manager/devices/device/` (Zigbee, Z-Wave, Matter, Wi-Fi devices, state & battery)
"""

from __future__ import annotations

import json
import os
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


def validate_homey_host(host: str) -> str:
    h = str(host or "").strip()
    if not h:
        raise ValueError("Homey host/IP is required")
    if len(h) > 253 or any(c.isspace() for c in h):
        raise ValueError("Invalid Homey host")
    return h


def _parse_port(val: Any, default: int = 80) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except Exception:
        return default


def _infer_protocol(dev: dict[str, Any]) -> str:
    blob = f"{dev.get('driverId', '')} {dev.get('driverUri', '')} {' '.join(dev.get('flags') or [])}".lower()
    if "matter" in blob:
        return "matter"
    if "zigbee" in blob:
        return "zigbee"
    if "zwave" in blob or "z-wave" in blob:
        return "zwave"
    if "thread" in blob:
        return "thread"
    return "zigbee"


def _summarize_state(dev: dict[str, Any]) -> tuple[str, int | None]:
    caps = dev.get("capabilitiesObj") if isinstance(dev.get("capabilitiesObj"), dict) else {}
    parts: list[str] = []
    battery: int | None = None
    bat_obj = caps.get("measure_battery")
    if isinstance(bat_obj, dict) and isinstance(bat_obj.get("value"), (int, float)):
        battery = max(0, min(100, int(round(bat_obj["value"]))))
    onoff = caps.get("onoff")
    if isinstance(onoff, dict) and isinstance(onoff.get("value"), bool):
        parts.append("On" if onoff["value"] else "Off")
    temp = caps.get("measure_temperature")
    if isinstance(temp, dict) and isinstance(temp.get("value"), (int, float)):
        parts.append(f"{temp['value']:.1f}°C")
    tgt = caps.get("target_temperature")
    if isinstance(tgt, dict) and isinstance(tgt.get("value"), (int, float)):
        parts.append(f"Target {tgt['value']:.1f}°C")
    pwr = caps.get("measure_power")
    if isinstance(pwr, dict) and isinstance(pwr.get("value"), (int, float)):
        parts.append(f"{pwr['value']:.0f}W")
    return " · ".join(parts), battery


@dataclass
class HomeyConfig:
    enabled: bool = False
    host: str = ""
    port: int = 80
    https: bool = False
    verify_ssl: bool = False
    token: str = ""
    sync_to_map: bool = True
    auto_sync_on_scan: bool = False
    timeout_sec: float = 8.0

    @classmethod
    def from_env(cls) -> "HomeyConfig":
        https = os.environ.get("LANMAP_HOMEY_HTTPS", "").lower() in ("1", "true", "yes")
        return cls(
            enabled=os.environ.get("LANMAP_HOMEY_ENABLED", "").lower() in ("1", "true", "yes"),
            host=os.environ.get("LANMAP_HOMEY_HOST", "").strip(),
            port=_parse_port(os.environ.get("LANMAP_HOMEY_PORT", "443" if https else "80"), 443 if https else 80),
            https=https,
            verify_ssl=os.environ.get("LANMAP_HOMEY_VERIFY_SSL", "").lower() in ("1", "true", "yes"),
            token=os.environ.get("LANMAP_HOMEY_TOKEN", "").strip(),
        )


class HomeyClient:
    def __init__(self, cfg: HomeyConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or HomeyConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and self.cfg.host and self.cfg.token)

    def update_config(self, cfg: HomeyConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _get(self, base_url: str, path: str, token: str, verify_ssl: bool, timeout: float) -> Any:
        req = urllib.request.Request(
            f"{base_url}{path}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            method="GET",
        )
        ctx = ssl.create_default_context() if verify_ssl else ssl._create_unverified_context()
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("Homey API token unauthorized (401/403)") from exc
            raise RuntimeError(f"Homey HTTP {exc.code} on {path}") from exc

    def fetch_snapshot(
        self,
        *,
        host_override: str = "",
        port_override: Any = None,
        https_override: Any = None,
        verify_ssl_override: Any = None,
        token_override: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg
        host = validate_homey_host(host_override or cfg.host)
        https = bool(cfg.https if https_override is None else https_override)
        port = _parse_port(port_override if port_override not in (None, "") else cfg.port, 443 if https else 80)
        verify_ssl = bool(cfg.verify_ssl if verify_ssl_override is None else verify_ssl_override)
        token = str(token_override or cfg.token).strip()
        if not token:
            raise ValueError("Homey API Bearer token is required")

        base_url = f"{'https' if https else 'http'}://{host}:{port}"
        sys_info = self._get(base_url, "/api/manager/system/", token, verify_ssl, cfg.timeout_sec)
        if not isinstance(sys_info, dict):
            sys_info = {}
        try:
            zones_raw = self._get(base_url, "/api/manager/zones/zone/", token, verify_ssl, cfg.timeout_sec)
        except Exception:
            zones_raw = {}
        zone_map: dict[str, str] = {}
        if isinstance(zones_raw, dict):
            for zid, z in zones_raw.items():
                if isinstance(z, dict) and z.get("name"):
                    zone_map[str(zid)] = str(z["name"])

        devs_raw = self._get(base_url, "/api/manager/devices/device/", token, verify_ssl, cfg.timeout_sec)
        devices: list[dict[str, Any]] = []
        if isinstance(devs_raw, dict):
            for did, d in devs_raw.items():
                if not isinstance(d, dict):
                    continue
                state_str, bat = _summarize_state(d)
                proto = _infer_protocol(d)
                devices.append({
                    "id": str(d.get("id") or did),
                    "name": str(d.get("name") or "Homey Device"),
                    "class": str(d.get("class") or "other"),
                    "zone": zone_map.get(str(d.get("zone") or ""), ""),
                    "protocol": proto,
                    "available": bool(d.get("available", True)) and bool(d.get("ready", True)),
                    "battery": bat,
                    "state": state_str,
                    "driverId": str(d.get("driverId") or ""),
                })

        return {
            "ok": True,
            "host": host,
            "port": port,
            "name": str(sys_info.get("name") or sys_info.get("hostname") or "Homey Pro"),
            "version": str(sys_info.get("homeyVersion") or sys_info.get("version") or ""),
            "model": str(sys_info.get("homeyModelName") or "Homey Pro"),
            "uptimeSec": int(sys_info.get("uptime") or 0),
            "deviceCount": len(devices),
            "reachableCount": sum(1 for d in devices if d.get("available")),
            "lowBatteryCount": sum(1 for d in devices if isinstance(d.get("battery"), int) and d["battery"] <= 20),
            "devices": devices,
        }


def apply_homey_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    host: str = "",
    sync_to_map: bool = True,
) -> dict[str, Any]:
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    clean_host = str(host or snap.get("host") or "").strip()

    hub = None
    for n in nodes:
        if not isinstance(n, dict):
            continue
        if (clean_host and clean_host in (n.get("ips") or [])) or "homey" in str(n.get("label") or "").lower():
            hub = n
            break
    if hub is None:
        router = next((n for n in nodes if isinstance(n, dict) and n.get("category") == "router"), None)
        hub = {
            "id": "homey-hub",
            "label": snap.get("name") or "Homey Pro",
            "category": "smarthome",
            "icon": "smarthome",
            "ips": [clean_host] if clean_host else [],
            "mac": None,
            "vendor": "Athom Homey",
            "room": "Living Room",
            "online": True,
            "lastSeen": now_iso,
            "x": (router.get("x", 600) + 220) if router else 820,
            "y": (router.get("y", 200) + 120) if router else 320,
        }
        nodes.append(hub)
        if router:
            links.append({
                "id": f"l-homey-{router['id']}",
                "from": router["id"],
                "to": hub["id"],
                "type": "wifi",
                "label": "LAN",
                "confirmed": True,
            })

    hub["online"] = True
    hub["lastSeen"] = now_iso
    hub["homey"] = {
        "host": clean_host,
        "model": snap.get("model") or "Homey Pro",
        "version": snap.get("version") or "",
        "uptimeSec": int(snap.get("uptimeSec") or 0),
        "deviceCount": int(snap.get("deviceCount") or 0),
        "reachableCount": int(snap.get("reachableCount") or 0),
        "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
        "syncedAt": now_iso,
    }

    added, updated = 0, 0
    if sync_to_map:
        by_homey_id = {str(n.get("homeyId")): n for n in nodes if isinstance(n, dict) and n.get("homeyId")}
        linked_pairs = {(l.get("from"), l.get("to")) for l in links if isinstance(l, dict)}
        base_x = int(hub.get("x") or 820)
        base_y = int(hub.get("y") or 320) + 160
        for idx, d in enumerate(snap.get("devices") or []):
            hid = d["id"]
            node = by_homey_id.get(hid)
            if node is None:
                node = {
                    "id": f"homey-{hid[:12]}",
                    "homeyId": hid,
                    "label": d["name"],
                    "category": "iot",
                    "vendor": "Athom Homey",
                    "room": d.get("zone") or hub.get("room") or "Home",
                    "ips": [],
                    "mac": None,
                    "x": base_x + (idx % 5) * 170,
                    "y": base_y + (idx // 5) * 90,
                }
                nodes.append(node)
                by_homey_id[hid] = node
                added += 1
            else:
                updated += 1
                if d.get("zone") and not node.get("room"):
                    node["room"] = d["zone"]
            node["online"] = bool(d.get("available"))
            if node["online"]:
                node["lastSeen"] = now_iso
            if d.get("battery") is not None:
                node["battery"] = d["battery"]
                try:  # the map badge and IoT tab read batteryPct, like the IKEA / Hue / HA syncs write it
                    node["batteryPct"] = int(round(float(d["battery"])))
                except (TypeError, ValueError):
                    pass
            proto = d.get("protocol") or "zigbee"
            node["protocol"] = proto  # the IoT tab and sub-maps look at this
            if proto == "matter":
                node["matter"] = {"hub": "Homey", "state": d.get("state") or ""}
            else:
                node["zigbee"] = {"hub": "Homey", "protocol": proto, "battery": d.get("battery"), "state": d.get("state") or ""}
            if (hub["id"], node["id"]) not in linked_pairs and (node["id"], hub["id"]) not in linked_pairs:
                links.append({
                    "id": f"l-hm-{hid[:10]}",
                    "from": hub["id"],
                    "to": node["id"],
                    "type": "matter" if proto == "matter" else "zigbee",
                    "label": proto.capitalize(),
                    "confirmed": True,
                })
                linked_pairs.add((hub["id"], node["id"]))
    return {"hubNodeId": hub.get("id"), "added": added, "updated": updated, "deviceCount": snap.get("deviceCount", 0)}


def remove_homey_map_nodes(topo: dict[str, Any]) -> int:
    nodes = topo.get("nodes") or []
    remove_ids = {n.get("id") for n in nodes if isinstance(n, dict) and n.get("homeyId")}
    if not remove_ids:
        return 0
    topo["nodes"] = [n for n in nodes if not (isinstance(n, dict) and n.get("id") in remove_ids)]
    topo["links"] = [l for l in (topo.get("links") or []) if not (isinstance(l, dict) and (l.get("from") in remove_ids or l.get("to") in remove_ids))]
    return len(remove_ids)
