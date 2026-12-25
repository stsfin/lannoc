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
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_common import KeyedError, node_ips
from lannoc_hub_map import (
    CHILD_KEYS, add_hub, bad_answer, coord, host_error, is_child, missing_go_offline, note_change, place_new_hub_devices_by_room, request_error, rights_error, setup_error,
)


def validate_ha_host(raw: str) -> str:
    host = (raw or "").strip()
    if not host:
        return ""
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        if len(host) > 253 or not re.fullmatch(r"[a-zA-Z0-9.-]+", host):
            raise host_error("Home Assistant") from None
        return host
    if ip_obj.is_multicast or ip_obj.is_unspecified:
        raise host_error("Home Assistant")
    return str(ip_obj)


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
        self._ask_areas = True

    @property
    def is_configured(self) -> bool:
        return bool(self.cfg.host and self.cfg.token)

    def update_config(self, cfg: HaConfig) -> None:
        with self._lock:
            self.cfg = cfg
            self._ask_areas = True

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
            raise setup_error("Home Assistant")
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.cfg.token}",
            "Content-Type": "application/json",
            "User-Agent": "Z9-HA/1.0",
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        return self._send(req)

    def _send(self, req: urllib.request.Request) -> Any:
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.timeout_sec, context=self._ssl_context()) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return json.loads(raw) if raw.strip() else {}
        except Exception as exc:
            raise request_error("Home Assistant", self.cfg.host, self.cfg.port, exc) from exc

    def _post_json(self, path: str, payload: dict[str, Any]) -> Any:
        if not self.is_configured:
            raise setup_error("Home Assistant")
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.cfg.token}",
            "Content-Type": "application/json",
            "User-Agent": "Z9-HA/1.0",
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        return self._send(req)

    def publish_lanmap_sensors(self, topo: dict[str, Any]) -> dict[str, Any]:
        """Publish the map's numbers into Home Assistant via `/api/states`. What Z9 does not know is sent as "unknown"."""
        nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
        online = sum(1 for n in nodes if n.get("online") is True)
        offline = sum(1 for n in nodes if n.get("online") is False)
        router_meta = (topo.get("meta") or {}).get("router") or {}
        wan_up = router_meta.get("wanConnected")  # only some routers say; else what the last scan found
        if not isinstance(wan_up, bool):
            seen = [n["online"] for n in nodes if n.get("category") in ("wan", "modem") and isinstance(n.get("online"), bool)]
            wan_up = any(seen) if seen else None
        rates = [router_meta[k] for k in ("wanDownMbps", "wanUpMbps") if isinstance(router_meta.get(k), (int, float))]
        wan_mbps = round(sum(rates), 2) if rates else "unknown"
        sensors = [
            ("sensor.lanmap_online_nodes", online, {"unit_of_measurement": "devices", "friendly_name": "Z9 Online Devices", "icon": "mdi:lan-connect"}),
            ("sensor.lanmap_offline_nodes", offline, {"unit_of_measurement": "devices", "friendly_name": "Z9 Offline Devices", "icon": "mdi:lan-disconnect"}),
            ("sensor.lanmap_total_nodes", len(nodes), {"unit_of_measurement": "devices", "friendly_name": "Z9 Total Devices", "icon": "mdi:network"}),
            ("sensor.lanmap_wan_mbps", wan_mbps, {"unit_of_measurement": "Mbps", "friendly_name": "Z9 WAN Throughput", "icon": "mdi:speedometer"}),
            ("binary_sensor.lanmap_wan_connected", "unknown" if wan_up is None else "on" if wan_up else "off", {"device_class": "connectivity", "friendly_name": "Z9 WAN Connected"}),
        ]
        pushed = 0
        with self._lock:
            for eid, state_val, attrs in sensors:
                try:
                    self._post_json(f"/api/states/{eid}", {"state": str(state_val), "attributes": attrs})
                except KeyedError as exc:
                    if exc.key == "shErrToken" and self._get_json("/api/"):  # the token is good, but its user is no administrator
                        raise rights_error("Home Assistant") from exc
                    raise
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

    def _areas(self, states: list[Any]) -> dict[str, str]:
        """The rooms as Home Assistant has them. Only an administrator's token may ask, and Home Assistant counts a refusal as a
        failed sign-in: after one, it is not asked again until the settings change."""
        ids = [str(st.get("entity_id")) for st in states if isinstance(st, dict) and str(st.get("entity_id") or "").startswith("climate.")]
        if not ids or not self._ask_areas:
            return {}
        template = "{% set ns = namespace(l=[]) %}{% for e in " + json.dumps(ids) + " %}{% set ns.l = ns.l + [area_name(e) or ''] %}{% endfor %}{{ ns.l | to_json }}"
        try:
            names = self._post_json("/api/template", {"template": template})
        except Exception:
            self._ask_areas = False
            return {}
        return {e: str(n) for e, n in zip(ids, names) if n} if isinstance(names, list) else {}

    def fetch_climate_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            cfg_info = self._get_json("/api/config")
            states = self._get_json("/api/states")
        if not isinstance(states, list):
            raise bad_answer("Home Assistant")
        with self._lock:
            areas = self._areas(states)
        units = cfg_info.get("unit_system") if isinstance(cfg_info, dict) else None
        unit = str((units or {}).get("temperature") or "°C")

        # Index battery sensors by base friendly name / slug
        batteries: dict[str, int] = {}
        for st in states:
            if not isinstance(st, dict):
                continue
            eid = str(st.get("entity_id") or "")
            attrs = st.get("attributes") or {}
            is_battery = attrs["device_class"] == "battery" if attrs.get("device_class") else "battery" in eid and attrs.get("unit_of_measurement") == "%"
            if eid.startswith("sensor.") and is_battery:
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
            room = areas.get(eid) or _guess_room_from_name(fname, slug)
            # the battery sensor carries the thermostat's own name; "hall" is not "hallway_phone"
            same = [b for b in batteries if b == slug or slug.startswith(f"{b}_")]
            bat = batteries[max(same, key=len)] if same else None
            devices.append({
                "entityId": eid,
                "label": fname,
                "room": room,
                "online": online,
                "state": state_str,
                "hvacAction": hvac_act,
                "currentTemp": cur_t,
                "targetTemp": tgt_t,
                "unit": unit,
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


def _find_ha_hub(topo: dict[str, Any], ha_host: str) -> dict[str, Any] | None:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict) and not is_child(n)]
    return (next((n for n in nodes if ha_host and ha_host in node_ips(n)), None)
            or next((n for n in nodes if "home assistant" in str(n.get("label") or "").lower() or 8123 in (n.get("ports") or [])), None))


def apply_ha_snapshot(topo: dict[str, Any], climates: list[dict[str, Any]], ha_host: str = "") -> dict[str, Any]:
    """Merge Home Assistant climate/thermostat devices into `topology.json` safely."""
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    hub = _find_ha_hub(topo, ha_host) or add_hub(topo, "smarthome-home-assistant", "Home Assistant", "Home Assistant", ha_host, now_iso)
    hub_id = str(hub["id"])
    hub_x, hub_y = coord(hub, "x", 600), coord(hub, "y", 900)

    by_ha_id = {str(n.get("haEntityId")): n for n in nodes if isinstance(n, dict) and n.get("haEntityId")}
    added = 0
    updated = 0
    newly_added: list[dict[str, Any]] = []
    came: list[dict[str, str]] = []
    went: list[dict[str, str]] = []

    for idx, dev in enumerate(climates):
        eid = dev["entityId"]
        nid = "ha-" + re.sub(r"[^a-zA-Z0-9_-]", "-", eid)
        cur_t, tgt_t, unit = dev.get("currentTemp"), dev.get("targetTemp"), dev.get("unit") or "°C"
        temp_parts = []
        if cur_t is not None:
            temp_parts.append(f"{cur_t}{unit}")
        if tgt_t is not None:
            temp_parts.append(f"→ {tgt_t}{unit}")
        if dev.get("hvacAction"):
            temp_parts.append(dev["hvacAction"])

        node = by_ha_id.get(eid) or next((n for n in nodes if isinstance(n, dict) and n.get("id") == nid), None)
        if node is None:
            node = {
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
                "room": "",
                "notes": f"Synced from Home Assistant ({eid}).",
                "x": round(hub_x - 160 + (idx % 4) * 175),
                "y": round(hub_y + 135 + (idx // 4) * 95),
                "lastSeen": None,
            }
            nodes.append(node)
            newly_added.append(node)
            added += 1
        else:
            updated += 1
        was, node["online"] = node.get("online"), bool(dev.get("online"))
        note_change(node, was, came, went)
        nid = str(node["id"])
        node["haEntityId"] = eid
        node["hubId"] = hub_id
        if not any(node.get(k) for k in CHILD_KEYS if k != "haEntityId"):
            node.pop("protocol", None)  # Home Assistant does not say; earlier syncs called every thermostat Zigbee
        if node["online"]:
            node["lastSeen"] = now_iso
        if dev.get("room") and not node.get("room"):
            node["room"] = dev["room"]
        if dev.get("batteryPct") is not None:
            node["batteryPct"] = dev["batteryPct"]
        node["haClimate"] = {
            "state": dev.get("state"),
            "hvacAction": dev.get("hvacAction"),
            "currentTemp": cur_t,
            "targetTemp": tgt_t,
            "summary": " ".join(temp_parts) or dev.get("state", ""),
        }

        link = next((lk for lk in links if isinstance(lk, dict) and (lk.get("id") == f"l-ha-{nid}" or {lk.get("from"), lk.get("to")} == {hub_id, nid})), None)
        if link is None:
            link = {"id": f"l-ha-{nid}", "to": nid, "type": "zigbee", "confirmed": True}
            links.append(link)
        if link.get("id") == f"l-ha-{nid}":  # ours: follows the hub, and carries no temperature that would soon be old
            link["from"], link["label"] = hub_id, ""
    place_new_hub_devices_by_room(newly_added, hub_x, hub_y, nodes, hub_id=hub_id)
    missing_go_offline(nodes, "haEntityId", {str(d["entityId"]) for d in climates}, went)
    return {"added": added, "updated": updated, "total": len(climates), "hubId": hub_id, "cameOnline": came, "wentOffline": went}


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


def _dns_name(pkt: bytes, at: int) -> tuple[list[str], int]:
    """The labels of a DNS name, and where the text after it starts. A name may point back to an earlier one."""
    labels: list[str] = []
    end = -1
    for _ in range(64):
        size = pkt[at]
        if size & 0xC0 == 0xC0:
            end = at + 2 if end < 0 else end
            at = (size & 0x3F) << 8 | pkt[at + 1]
        elif size == 0:
            return labels, at + 1 if end < 0 else end
        else:
            labels.append(pkt[at + 1:at + 1 + size].decode("utf-8", errors="replace"))
            at += 1 + size
    raise ValueError("a DNS name that never ends")


def _ptr_answers(pkt: bytes) -> list[tuple[str, str]]:
    """(service, instance name) for every PTR answer in an mDNS packet."""
    out = []
    try:
        questions, *records = struct.unpack("!4H", pkt[4:12])
        at = 12
        for _ in range(questions):
            at = _dns_name(pkt, at)[1] + 4
        for _ in range(sum(records)):
            owner, at = _dns_name(pkt, at)
            rtype, _cls, _ttl, size = struct.unpack("!HHIH", pkt[at:at + 10])
            at += 10
            if rtype == 12:
                target = _dns_name(pkt, at)[0]
                out.append((".".join(owner), target[0] if target else ""))
            at += size
    except (IndexError, struct.error, ValueError):
        pass  # a broken packet: keep what was read
    return out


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
            for svc, instance in _ptr_answers(pkt):
                kind = {"_matter._tcp.local": "Matter", "_meshcop._udp.local": "Thread Border Router"}.get(svc.lower())
                if kind:
                    found[(addr[0], instance)] = {"ip": addr[0], "kind": kind, "name": instance}
    finally:
        sock.close()
    return list(found.values())
