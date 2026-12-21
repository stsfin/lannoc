#!/usr/bin/env python3
"""
Zero-dependency Home Assistant REST & passive Matter/Thread mDNS discovery client.

Pulls per-room climate/thermostat entities (e.g. Nedis Zigbee thermostats via HA)
and optional sensor/battery entities, plus UDP 224.0.0.251:5353 mDNS browsing for
`_matter._tcp.local` and `_meshcop._udp.local`.
"""

from __future__ import annotations

import datetime
import ipaddress
import json
import re
import socket
import ssl
import struct
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


def validate_ha_host(raw: str) -> str:
    host = (raw or "").strip()
    if not host:
        return ""
    if any(c in host for c in ("/", "\\", "?", "#", "@", " ")):
        raise ValueError("Invalid Home Assistant host")
    if len(host) > 253:
        raise ValueError("Host name too long")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_multicast or ip_obj.is_unspecified:
            raise ValueError("Invalid Home Assistant IP address")
        return str(ip_obj)
    except ValueError:
        if not re.match(r"^[a-zA-Z0-9.-]+$", host):
            raise ValueError("Invalid Home Assistant hostname")
        return host


@dataclass
class HaConfig:
    enabled: bool = False
    host: str = ""
    port: int = 8123
    https: bool = False
    verify_ssl: bool = False
    token: str = ""
    sync_to_map: bool = True
    auto_on_scan: bool = False
    timeout_sec: float = 5.0


class HomeAssistantClient:
    """Thread-safe Home Assistant `/api/` REST client."""

    def __init__(self, cfg: HaConfig) -> None:
        self.cfg = cfg
        self._lock = threading.Lock()

    @property
    def is_configured(self) -> bool:
        return bool(self.cfg.host and self.cfg.token)

    def update_config(self, cfg: HaConfig) -> None:
        with self._lock:
            self.cfg = cfg

    @property
    def base_url(self) -> str:
        scheme = "https" if self.cfg.https else "http"
        return f"{scheme}://{self.cfg.host}:{self.cfg.port}"

    def _ssl_context(self) -> ssl.SSLContext | None:
        if not self.cfg.https:
            return None
        if self.cfg.verify_ssl:
            return ssl.create_default_context()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _get_json(self, path: str) -> Any:
        if not self.is_configured:
            raise RuntimeError("Home Assistant host or Long-Lived Access Token is not configured")
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.cfg.token}",
            "Content-Type": "application/json",
            "User-Agent": "LanMap-HA/1.0",
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        ctx = self._ssl_context()
        with urllib.request.urlopen(req, timeout=self.cfg.timeout_sec, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    def _post_json(self, path: str, payload: dict[str, Any]) -> Any:
        if not self.is_configured:
            raise RuntimeError("Home Assistant host or Long-Lived Access Token is not configured")
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.cfg.token}",
            "Content-Type": "application/json",
            "User-Agent": "LanMap-HA/1.0",
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        ctx = self._ssl_context()
        with urllib.request.urlopen(req, timeout=self.cfg.timeout_sec, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    def publish_lanmap_sensors(self, topo: dict[str, Any]) -> dict[str, Any]:
        """Publish LanMap summary sensors into Home Assistant via `/api/states`."""
        nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
        online = sum(1 for n in nodes if n.get("online") is True)
        offline = sum(1 for n in nodes if n.get("online") is False)
        router_meta = (topo.get("meta") or {}).get("router") or {}
        wan_up = router_meta.get("wanConnected") is not False
        wan_mbps = round(float(router_meta.get("wanDownMbps") or 0.0) + float(router_meta.get("wanUpMbps") or 0.0), 2)
        sensors = [
            ("sensor.lanmap_online_nodes", online, {"unit_of_measurement": "devices", "friendly_name": "LanMap Online Devices", "icon": "mdi:lan-connect"}),
            ("sensor.lanmap_offline_nodes", offline, {"unit_of_measurement": "devices", "friendly_name": "LanMap Offline Devices", "icon": "mdi:lan-disconnect"}),
            ("sensor.lanmap_total_nodes", len(nodes), {"unit_of_measurement": "devices", "friendly_name": "LanMap Total Devices", "icon": "mdi:network"}),
            ("sensor.lanmap_wan_mbps", wan_mbps, {"unit_of_measurement": "Mbps", "friendly_name": "LanMap WAN Throughput", "icon": "mdi:speedometer"}),
            ("binary_sensor.lanmap_wan_connected", "on" if wan_up else "off", {"device_class": "connectivity", "friendly_name": "LanMap WAN Connected"}),
        ]
        pushed = 0
        with self._lock:
            for eid, state_val, attrs in sensors:
                self._post_json(f"/api/states/{eid}", {"state": str(state_val), "attributes": attrs})
                pushed += 1
        return {"ok": True, "published": pushed}

    def test_connection(self) -> dict[str, Any]:
        with self._lock:
            api_info = self._get_json("/api/")
            cfg_info = self._get_json("/api/config")
            states = self._get_json("/api/states")
        climate_cnt = sum(1 for s in (states or []) if isinstance(s, dict) and str(s.get("entity_id", "")).startswith("climate."))
        return {
            "ok": True,
            "message": str(api_info.get("message") or "API running."),
            "locationName": str(cfg_info.get("location_name") or "Home Assistant"),
            "version": str(cfg_info.get("version") or ""),
            "totalEntities": len(states) if isinstance(states, list) else 0,
            "climateCount": climate_cnt,
        }

    def fetch_climate_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            states = self._get_json("/api/states")
        if not isinstance(states, list):
            return []

        # Index battery sensors by base friendly name / slug
        batteries: dict[str, int] = {}
        for st in states:
            if not isinstance(st, dict):
                continue
            eid = str(st.get("entity_id") or "")
            attrs = st.get("attributes") or {}
            if eid.startswith("sensor.") and (attrs.get("device_class") == "battery" or "battery" in eid):
                try:
                    val = int(round(float(st.get("state"))))
                except (ValueError, TypeError):
                    continue
                if 0 <= val <= 100:
                    slug = re.sub(r"_?battery.*$", "", eid.split(".", 1)[1].lower())
                    if slug:
                        batteries[slug] = val

        devices: list[dict[str, Any]] = []
        for st in states:
            if not isinstance(st, dict):
                continue
            eid = str(st.get("entity_id") or "")
            if not eid.startswith("climate."):
                continue
            attrs = st.get("attributes") or {}
            state_str = str(st.get("state") or "unknown")
            online = state_str.lower() not in ("unavailable", "unknown")
            fname = str(attrs.get("friendly_name") or eid.split(".", 1)[1].replace("_", " ").title()).strip()
            slug = eid.split(".", 1)[1].lower()
            cur_t = attrs.get("current_temperature")
            tgt_t = attrs.get("temperature")
            hvac_act = str(attrs.get("hvac_action") or "").strip()
            room = _guess_room_from_name(fname, slug)
            bat = None
            for bslug, bval in batteries.items():
                if bslug in slug or slug in bslug:
                    bat = bval
                    break
            devices.append({
                "entityId": eid,
                "label": fname,
                "room": room,
                "online": online,
                "state": state_str,
                "hvacAction": hvac_act,
                "currentTemp": cur_t,
                "targetTemp": tgt_t,
                "batteryPct": bat,
                "lastChanged": str(st.get("last_changed") or ""),
            })
        return devices


_KNOWN_ROOMS = (
    ("living room", "Living Room"),
    ("office", "Office"),
    ("master bedroom", "Master Bedroom"),
    ("kids room", "Kids Room"),
    ("kitchen", "Kitchen"),
    ("hallway", "Hallway"),
    ("balcony", "Balcony"),
)


def _guess_room_from_name(fname: str, slug: str) -> str:
    hay = f"{fname} {slug}".lower().replace("_", " ")
    for pat, canonical in _KNOWN_ROOMS:
        if pat in hay:
            return canonical
    return ""


def _find_ha_hub_id(topo: dict[str, Any], ha_host: str) -> str:
    nodes = topo.get("nodes") or []
    for n in nodes:
        ips = [str(ip) for ip in (n.get("ips") or [])]
        if ha_host and ha_host in ips:
            return str(n["id"])
    for n in nodes:
        if "home assistant" in str(n.get("label") or "").lower() or 8123 in (n.get("ports") or []):
            return str(n["id"])
    return "gw-1"


def apply_ha_snapshot(topo: dict[str, Any], climates: list[dict[str, Any]], ha_host: str = "") -> dict[str, Any]:
    """Merge Home Assistant climate/thermostat devices into `topology.json` safely."""
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    hub_id = _find_ha_hub_id(topo, ha_host)
    hub_node = next((n for n in nodes if n.get("id") == hub_id), None)
    hub_x = float(hub_node.get("x", 600)) if hub_node else 600.0
    hub_y = float(hub_node.get("y", 900)) if hub_node else 900.0

    by_ha_id = {str(n.get("haEntityId")): n for n in nodes if n.get("haEntityId")}
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    added = 0
    updated = 0

    for idx, dev in enumerate(climates):
        eid = dev["entityId"]
        nid = "ha-" + re.sub(r"[^a-zA-Z0-9_-]", "-", eid)
        cur_t = dev.get("currentTemp")
        tgt_t = dev.get("targetTemp")
        temp_parts = []
        if cur_t is not None:
            temp_parts.append(f"{cur_t}°C")
        if tgt_t is not None:
            temp_parts.append(f"→ {tgt_t}°C")
        if dev.get("hvacAction"):
            temp_parts.append(dev["hvacAction"])
        summary = " ".join(temp_parts) or dev.get("state", "")

        existing = by_ha_id.get(eid) or next((n for n in nodes if n.get("id") == nid), None)
        if existing:
            existing["haEntityId"] = eid
            existing["online"] = bool(dev.get("online"))
            existing.setdefault("protocol", "zigbee")  # don't overwrite a protocol another sync knows better
            existing["hubId"] = hub_id
            if existing["online"]:
                existing["lastSeen"] = now_iso
            if dev.get("room") and not existing.get("room"):
                existing["room"] = dev["room"]
            if dev.get("batteryPct") is not None:
                existing["batteryPct"] = dev["batteryPct"]
            existing["haClimate"] = {
                "state": dev.get("state"),
                "hvacAction": dev.get("hvacAction"),
                "currentTemp": cur_t,
                "targetTemp": tgt_t,
                "summary": summary,
            }
            updated += 1
        else:
            col = idx % 4
            row = idx // 4
            new_node = {
                "id": nid,
                "label": dev["label"],
                "category": "smarthome",
                "discovered": True,
                "confirmed": True,
                "ips": [],
                "mac": None,
                "vendor": str(dev.get("manufacturer") or "Home Assistant"),
                "ports": [],
                "pingMs": None,
                "room": dev.get("room") or "",
                "notes": f"Synced from Home Assistant ({eid}).",
                "x": round(hub_x - 160 + col * 175),
                "y": round(hub_y + 135 + row * 95),
                "online": bool(dev.get("online")),
                "lastSeen": now_iso if dev.get("online") else None,
                "haEntityId": eid,
                "hubId": hub_id,
                "protocol": "zigbee",
                "haClimate": {
                    "state": dev.get("state"),
                    "hvacAction": dev.get("hvacAction"),
                    "currentTemp": cur_t,
                    "targetTemp": tgt_t,
                    "summary": summary,
                },
            }
            if dev.get("batteryPct") is not None:
                new_node["batteryPct"] = dev["batteryPct"]
            nodes.append(new_node)
            added += 1

        if hub_node and not any((l.get("from") == hub_id and l.get("to") == nid) or (l.get("to") == hub_id and l.get("from") == nid) for l in links):
            links.append({
                "id": f"l-ha-{nid}",
                "from": hub_id,
                "to": nid,
                "type": "zigbee",
                "label": summary or "HA Thermostat",
                "confirmed": True,
            })

    return {"added": added, "updated": updated, "total": len(climates), "hubId": hub_id}


def remove_ha_map_nodes(topo: dict[str, Any]) -> int:
    nodes = topo.get("nodes") or []
    links = topo.get("links") or []
    ha_ids = {str(n.get("id")) for n in nodes if n.get("haEntityId")}
    if not ha_ids:
        return 0
    topo["nodes"] = [n for n in nodes if str(n.get("id")) not in ha_ids]
    topo["links"] = [l for l in links if str(l.get("from")) not in ha_ids and str(l.get("to")) not in ha_ids]
    return len(ha_ids)


def _encode_dns_ptr_query(service_name: str) -> bytes:
    header = struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0)
    qname = b"".join(bytes([len(p)]) + p.encode("ascii") for p in service_name.strip(".").split(".")) + b"\x00"
    return header + qname + struct.pack(">HH", 12, 1)  # QTYPE=PTR(12), QCLASS=IN(1)


def discover_matter_mdns(timeout_sec: float = 1.5) -> list[dict[str, Any]]:
    """Send passive mDNS PTR queries for `_matter._tcp.local` and `_meshcop._udp.local`."""
    services = ["_matter._tcp.local", "_meshcop._udp.local"]
    found: dict[tuple[str, str], dict[str, Any]] = {}
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(0.35)
        for svc in services:
            try:
                sock.sendto(_encode_dns_ptr_query(svc), ("224.0.0.251", 5353))
            except OSError:
                pass
        deadline = datetime.datetime.now().timestamp() + max(0.4, min(4.0, timeout_sec))
        while datetime.datetime.now().timestamp() < deadline:
            try:
                pkt, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            src_ip = addr[0]
            txt_ascii = re.findall(rb"[A-Za-z0-9._-]{4,}", pkt)
            joined = " ".join(x.decode("ascii", errors="ignore") for x in txt_ascii[:12])
            kind = "Matter" if "_matter" in joined.lower() else ("Thread Border Router" if "_meshcop" in joined.lower() else "mDNS")
            key = (src_ip, kind)
            if key not in found:
                found[key] = {"ip": src_ip, "kind": kind, "sample": joined[:140]}
    finally:
        sock.close()
    return list(found.values())
