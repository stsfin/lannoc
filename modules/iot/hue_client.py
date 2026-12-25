#!/usr/bin/env python3
"""
Lightweight, zero-dependency Philips Hue Bridge local API client.

Implements:
  - Bridge discovery via discovery.meethue.com (optional convenience)
  - Physical Link-button pairing (`POST /api` with `devicetype`)
  - CLIP API v2 device, room, Zigbee connectivity, light state, & battery snapshot
    (`/clip/v2/resource/...` with `hue-application-key` header)
  - Safe non-destructive merge of Bridge summary and Zigbee sub-devices into `topology.json`
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_common import KeyedError, node_ips
from lannoc_hub_map import (
    add_hub, bad_answer, button_error, coord, host_error, is_child, pair_error, place_new_hub_devices_by_room, port_error, repair_error, request_error, setup_error,
)

HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_port(val: Any, default_port: int = 443) -> int:
    if isinstance(val, bool):
        raise port_error()
    try:
        p = int(val)
    except (TypeError, ValueError) as exc:
        raise port_error() from exc
    if p < 1 or p > 65535:
        raise port_error()
    return p


def validate_hue_host(raw_host: Any) -> str:
    """Validate and return a clean IPv4 address or RFC-1123 hostname (without scheme/port/path)."""
    if not isinstance(raw_host, str):
        raise host_error("Philips Hue Bridge")
    host = raw_host.strip()
    if not host:
        raise host_error("Philips Hue Bridge")
    if any(ch.isspace() for ch in host) or any(ch in host for ch in ("/", "?", "#", "@", "\\", ":")):
        raise host_error("Philips Hue Bridge")
    try:
        ipaddress.IPv4Address(host)
        return host
    except ValueError:
        pass
    if not HOSTNAME_RE.match(host) or ".." in host:
        raise host_error("Philips Hue Bridge")
    return host


def _redact(text: Any, secret: str) -> str:
    msg = str(text)
    if not secret:
        return msg
    msg = msg.replace(secret, "***")
    encoded = urllib.parse.quote(secret, safe="")
    if encoded:
        msg = msg.replace(encoded, "***")
    return msg


def _to_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


@dataclass
class HueConfig:
    host: str = ""
    port: int = 443
    app_key: str = ""
    enabled: bool = True
    verify_ssl: bool = False
    sync_to_map: bool = True
    auto_sync_on_scan: bool = True
    timeout_sec: float = 6.0

    @classmethod
    def from_env(cls) -> "HueConfig":
        raw_host = (os.environ.get("HUE_HOST") or "").strip()
        host = ""
        if raw_host:
            try:
                host = validate_hue_host(raw_host)
            except ValueError:
                host = raw_host
        try:
            port = _parse_port(os.environ.get("HUE_PORT", "443"), 443)
        except ValueError:
            port = 443
        try:
            timeout = max(2.0, min(30.0, float(os.environ.get("HUE_TIMEOUT_SEC", "6"))))
        except (TypeError, ValueError):
            timeout = 6.0
        return cls(
            host=host,
            port=port,
            app_key=(os.environ.get("HUE_APP_KEY") or "").strip(),
            enabled=_env_bool("HUE_ENABLED", True),
            verify_ssl=_env_bool("HUE_VERIFY_SSL", False),
            sync_to_map=_env_bool("HUE_SYNC_TO_MAP", True),
            auto_sync_on_scan=_env_bool("HUE_AUTO_SYNC_ON_SCAN", True),
            timeout_sec=timeout,
        )


class HTTPErrorWithBody(RuntimeError):
    def __init__(self, code: int, msg: str, body: str = "") -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg
        self.body = body


def discover_bridges(timeout_sec: float = 5.0) -> list[dict[str, Any]]:
    """Query Philips Hue cloud discovery endpoint (best-effort; returns [] if offline)."""
    req = urllib.request.Request(
        "https://discovery.meethue.com/",
        method="GET",
        headers={"Accept": "application/json", "User-Agent": "LanMap-Hue/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            return []
        out: list[dict[str, Any]] = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            ip = str(item.get("internalipaddress") or "").strip()
            if not ip:
                continue
            try:
                clean_ip = validate_hue_host(ip)
            except ValueError:
                continue
            out.append({
                "id": str(item.get("id") or "").strip(),
                "host": clean_ip,
                "port": int(item.get("port") or 443),
            })
        return out
    except Exception:
        return []


def _infer_hue_type(device_item: dict[str, Any], service_rtypes: set[str]) -> str:
    archetype = str(((device_item.get("product_data") or {}).get("product_archetype")) or "").lower()
    if "bridge" in archetype or "bridge_v2" in service_rtypes:
        return "bridge"
    if "plug" in archetype:
        return "outlet"
    if "motion" in service_rtypes or "motion" in archetype:
        return "motionSensor"
    if "contact" in service_rtypes or "contact" in archetype:
        return "openCloseSensor"
    if "button" in service_rtypes or "relative_rotary" in service_rtypes or "switch" in archetype or "dimmer" in archetype or "tap" in archetype:
        return "controller"
    if "temperature" in service_rtypes or "light_level" in service_rtypes:
        return "environmentSensor"
    if "light" in service_rtypes or "bulb" in archetype or "lamp" in archetype or "spot" in archetype or "strip" in archetype:
        return "light"
    return "light" if service_rtypes else "sensor"


class HueClient:
    """Thread-safe Philips Hue Bridge local HTTP/HTTPS API client."""

    def __init__(self, cfg: HueConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or HueConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.host and self.cfg.app_key)

    def update_config(self, cfg: HueConfig) -> None:
        with self._lock:
            self.cfg = cfg

    @staticmethod
    def _ssl_context(verify_ssl: bool) -> ssl.SSLContext:
        if verify_ssl:
            return ssl.create_default_context()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _base_url(self, host: str, port: int) -> str:
        # CLIP API v2 only exists over HTTPS. Pairing used to fall back to port 80 and save it, and then nothing could be read.
        return f"https://{host}:{443 if port == 80 else port}"

    def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        verify_ssl: bool = False,
        timeout_sec: float = 6.0,
        secret_to_redact: str = "",
    ) -> tuple[int, Any]:
        req_headers = {"Accept": "application/json", "User-Agent": "LanMap-Hue/1.0"}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, data=data, method=method, headers=req_headers)
        ctx = self._ssl_context(verify_ssl) if url.startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
                status = int(getattr(resp, "status", 200) or 200)
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else None
                return status, parsed
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            raise HTTPErrorWithBody(int(exc.code), _redact(str(exc), secret_to_redact), err_body) from exc
        except Exception as exc:
            at = urllib.parse.urlsplit(url)
            raise request_error("Philips Hue Bridge", at.hostname or "", at.port or 443, exc) from exc

    def pair(self, host: Any, port: Any = 443, app_name: str = "z9#server") -> dict[str, Any]:
        """Pair with the Hue Bridge after the user presses the physical top Link button."""
        clean_host = validate_hue_host(host)
        clean_port = _parse_port(port, 443)
        clean_port = 443 if clean_port == 80 else clean_port
        with self._lock:
            verify_ssl = self.cfg.verify_ssl
            timeout_sec = self.cfg.timeout_sec

        clean_name = re.sub(r"[^A-Za-z0-9#_.-]", "", str(app_name or "z9#server")).strip()[:40] or "z9#server"
        if "#" not in clean_name:
            clean_name = f"{clean_name[:28]}#server"
        payload = json.dumps({"devicetype": clean_name, "generateclientkey": True}).encode("utf-8")

        url = f"{self._base_url(clean_host, clean_port)}/api"
        try:
            _status, parsed = self._request_json(
                url,
                method="POST",
                headers={"Content-Type": "application/json"},
                data=payload,
                verify_ssl=verify_ssl,
                timeout_sec=timeout_sec,
            )
        except HTTPErrorWithBody as exc:
            raise pair_error("Philips Hue Bridge", f"HTTP {exc.code} {exc.body[:150] or exc.msg}") from exc

        if not isinstance(parsed, list) or not parsed or not isinstance(parsed[0], dict):
            raise bad_answer("Philips Hue Bridge")

        first = parsed[0]
        if isinstance(first.get("error"), dict):
            err = first["error"]
            err_type = err.get("type")
            desc = str(err.get("description") or "Unknown Hue error")
            if err_type == 101:
                raise button_error("Philips Hue Bridge")
            raise pair_error("Philips Hue Bridge", desc)

        success = first.get("success")
        if not isinstance(success, dict) or not str(success.get("username") or "").strip():
            raise pair_error("Philips Hue Bridge", "no key")

        app_key = str(success["username"]).strip()
        return {
            "ok": True,
            "host": clean_host,
            "port": clean_port,
            "appKey": app_key,
        }

    def _get_clip_v2(
        self,
        base_url: str,
        resource: str,
        app_key: str,
        verify_ssl: bool,
        timeout_sec: float,
    ) -> list[dict[str, Any]]:
        url = f"{base_url}/clip/v2/resource/{resource}"
        _status, parsed = self._request_json(
            url,
            method="GET",
            headers={"hue-application-key": app_key},
            verify_ssl=verify_ssl,
            timeout_sec=timeout_sec,
            secret_to_redact=app_key,
        )
        if not isinstance(parsed, dict) or not isinstance(parsed.get("data"), list):
            raise bad_answer("Philips Hue Bridge")
        return [d for d in parsed["data"] if isinstance(d, dict)]

    def fetch_snapshot(
        self,
        host_override: Any = None,
        port_override: Any = None,
        app_key_override: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg

        raw_host = host_override if host_override is not None else cfg.host
        clean_host = validate_hue_host(raw_host)
        clean_port = _parse_port(port_override if port_override is not None else cfg.port, 443)
        raw_key = app_key_override if app_key_override is not None else cfg.app_key
        app_key = str(raw_key or "").strip()
        if not app_key:
            raise setup_error("Philips Hue Bridge")

        base_url = self._base_url(clean_host, clean_port)
        try:
            raw_devices = self._get_clip_v2(base_url, "device", app_key, cfg.verify_ssl, cfg.timeout_sec)
            # without it every lamp would count as reachable
            raw_conn = self._get_clip_v2(base_url, "zigbee_connectivity", app_key, cfg.verify_ssl, cfg.timeout_sec)
        except HTTPErrorWithBody as exc:
            if exc.code in (401, 403):
                raise repair_error("Philips Hue Bridge") from exc
            raise KeyedError("shErrHttp", f"Philips Hue Bridge answered with an error (HTTP {exc.code}).", {"name": "Philips Hue Bridge", "code": exc.code}) from exc

        def _safe_clip(res_name: str) -> list[dict[str, Any]]:
            try:
                return self._get_clip_v2(base_url, res_name, app_key, cfg.verify_ssl, cfg.timeout_sec)
            except Exception:
                return []

        raw_power = _safe_clip("device_power")
        raw_lights = _safe_clip("light")
        raw_rooms = _safe_clip("room")
        raw_bridges = _safe_clip("bridge")
        # what the sensors measure, and only where the bridge has such sensors
        offered = {str(sv.get("rtype")) for d in raw_devices for sv in d.get("services") or [] if isinstance(sv, dict)}
        sensed = {kind: {str((o.get("owner") or {}).get("rid")): o for o in _safe_clip(kind)}
                  for kind in ("motion", "contact", "temperature") if kind in offered}

        # Index auxiliary resources by owner device rid or resource id
        conn_by_id: dict[str, dict[str, Any]] = {str(c.get("id") or ""): c for c in raw_conn if c.get("id")}
        conn_by_owner: dict[str, dict[str, Any]] = {}
        for c in raw_conn:
            owner_rid = str(((c.get("owner") or {}).get("rid")) or "")
            if owner_rid:
                conn_by_owner[owner_rid] = c

        power_by_id: dict[str, dict[str, Any]] = {str(p.get("id") or ""): p for p in raw_power if p.get("id")}
        power_by_owner: dict[str, dict[str, Any]] = {}
        for p in raw_power:
            owner_rid = str(((p.get("owner") or {}).get("rid")) or "")
            if owner_rid:
                power_by_owner[owner_rid] = p

        light_by_id: dict[str, dict[str, Any]] = {str(lt.get("id") or ""): lt for lt in raw_lights if lt.get("id")}
        light_by_owner: dict[str, dict[str, Any]] = {}
        for lt in raw_lights:
            owner_rid = str(((lt.get("owner") or {}).get("rid")) or "")
            if owner_rid:
                light_by_owner[owner_rid] = lt

        # Map device id / service id -> room name
        room_by_rid: dict[str, str] = {}
        for rm in raw_rooms:
            rm_name = str(((rm.get("metadata") or {}).get("name")) or "").strip()
            if not rm_name:
                continue
            for ch in rm.get("children") or []:
                if isinstance(ch, dict) and ch.get("rid"):
                    room_by_rid[str(ch["rid"])] = rm_name

        bridge_id_str = ""
        if raw_bridges:
            bridge_id_str = str(raw_bridges[0].get("bridge_id") or "")

        hub_info: dict[str, Any] = {
            "id": bridge_id_str or clean_host,
            "name": "Philips Hue Bridge",
            "model": "Hue Bridge",
            "manufacturer": "Signify Netherlands B.V.",
            "firmwareVersion": "",
            "bridgeId": bridge_id_str,
            "isConnected": True,
        }

        devices: list[dict[str, Any]] = []
        for item in raw_devices:
            dev_id = str(item.get("id") or "").strip()
            if not dev_id:
                continue
            meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            prod = item.get("product_data") if isinstance(item.get("product_data"), dict) else {}
            services = item.get("services") if isinstance(item.get("services"), list) else []
            service_rtypes = {str(s.get("rtype") or "").strip().lower() for s in services if isinstance(s, dict)}
            service_rids = {str(s.get("rtype") or "").lower(): str(s.get("rid") or "") for s in services if isinstance(s, dict)}

            dev_type = _infer_hue_type(item, service_rtypes)
            name = str(meta.get("name") or prod.get("product_name") or "Hue Device").strip()
            model = str(prod.get("model_id") or prod.get("product_name") or "").strip()
            manufacturer = str(prod.get("manufacturer_name") or "Signify Netherlands B.V.").strip()
            fw = str(prod.get("software_version") or "").strip()

            if dev_type == "bridge":
                hub_info["id"] = bridge_id_str or dev_id
                if name:
                    hub_info["name"] = name
                if prod.get("product_name") or model:
                    hub_info["model"] = str(prod.get("product_name") or model)
                if manufacturer:
                    hub_info["manufacturer"] = manufacturer
                if fw:
                    hub_info["firmwareVersion"] = fw
                continue

            # Connectivity / reachability
            conn_obj = conn_by_owner.get(dev_id) or conn_by_id.get(service_rids.get("zigbee_connectivity", ""))
            reachable = True
            mac_addr = ""
            if isinstance(conn_obj, dict):
                status_str = str(conn_obj.get("status") or "").strip().lower()
                if status_str:
                    reachable = status_str in ("connected", "unidirectional_incoming")  # the second: a switch that only sends
                mac_addr = str(conn_obj.get("mac_address") or "").strip().upper()

            # Battery
            pwr_obj = power_by_owner.get(dev_id) or power_by_id.get(service_rids.get("device_power", ""))
            battery_pct: int | None = None
            if isinstance(pwr_obj, dict):
                pstate = pwr_obj.get("power_state") if isinstance(pwr_obj.get("power_state"), dict) else {}
                bp = _to_int(pstate.get("battery_level"))
                if bp is not None and 0 <= bp <= 100:
                    battery_pct = bp

            # Room lookup (device id or any service rid)
            room_name = room_by_rid.get(dev_id, "")
            if not room_name:
                for s_rid in service_rids.values():
                    if s_rid in room_by_rid:
                        room_name = room_by_rid[s_rid]
                        break

            # Light / plug state summary
            summary_parts: list[str] = []
            light_obj = light_by_owner.get(dev_id) or light_by_id.get(service_rids.get("light", ""))
            if not reachable:  # the bridge keeps the last state of a lamp without power
                summary_parts.append("Unreachable")
            elif isinstance(light_obj, dict):
                is_on = bool(((light_obj.get("on") or {}).get("on")))
                dim = _to_int(((light_obj.get("dimming") or {}).get("brightness")))
                if is_on:
                    summary_parts.append(f"On ({dim}%)" if dim is not None else "On")
                else:
                    summary_parts.append("Off")
            else:
                summary_parts += _sensor_parts(sensed, dev_id) or ["Connected"]

            if battery_pct is not None:
                summary_parts.append(f"Batt {battery_pct}%")

            devices.append({
                "id": dev_id,
                "name": name,
                "type": dev_type,
                "deviceType": str(prod.get("product_name") or meta.get("archetype") or dev_type),
                "model": model,
                "manufacturer": manufacturer,
                "firmwareVersion": fw,
                "room": room_name,
                "reachable": reachable,
                "batteryPct": battery_pct,
                "stateSummary": " · ".join(summary_parts),
                "protocol": "zigbee",
                "mac": mac_addr,
            })

        devices.sort(key=lambda d: (str(d.get("room") or "zzz").lower(), str(d.get("name") or "").lower()))
        reachable_count = sum(1 for d in devices if d.get("reachable"))
        low_batt_count = sum(1 for d in devices if d.get("batteryPct") is not None and int(d["batteryPct"]) <= 20)

        return {
            "host": clean_host,
            "port": clean_port,
            "hub": hub_info,
            "devices": devices,
            "totalDevices": len(devices),
            "reachableDevices": reachable_count,
            "lowBatteryCount": low_batt_count,
        }


def _sensor_parts(sensed: dict[str, dict[str, Any]], dev_id: str) -> list[str]:
    """What a sensor measures. Bridges with older software put the value beside the report, with a flag that says if it holds."""
    def value(kind: str) -> Any:
        obj = sensed.get(kind, {}).get(dev_id) or {}
        box = obj.get(kind) if isinstance(obj.get(kind), dict) else {}
        if obj.get("enabled") is False:
            return None
        report = box.get(f"{kind}_report")
        return report.get(kind) if isinstance(report, dict) else box.get(kind) if box.get(f"{kind}_valid") else None

    parts = []
    if isinstance(value("motion"), bool):
        parts.append("Motion" if value("motion") else "Clear")
    door = sensed.get("contact", {}).get(dev_id) or {}
    state = (door.get("contact_report") or {}).get("state")
    if door.get("enabled") is not False and state in ("contact", "no_contact"):
        parts.append("Closed" if state == "contact" else "Open")
    if isinstance(value("temperature"), (int, float)):
        parts.append(f"{round(value('temperature'), 1):g}°C")
    return parts


def _hue_node_id(dev_id: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]", "", str(dev_id))[:24] or "dev"
    return f"hue-{slug}"


def _find_hue_hub_node(nodes: list[dict[str, Any]], host: str = "") -> dict[str, Any] | None:
    clean_host = str(host or "").strip()
    nodes = [n for n in nodes if not is_child(n)]
    for n in nodes:
        if isinstance(n, dict) and isinstance(n.get("hue"), dict):
            return n
    if clean_host:
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if clean_host in node_ips(n):
                return n
    for n in nodes:
        if not isinstance(n, dict):
            continue
        blob = f"{n.get('label', '')} {n.get('vendor', '')} {n.get('notes', '')}".lower()
        if ("hue" in blob or "signify" in blob) and n.get("category") in ("smarthome", "iot", "hub", "gateway", None):
            return n
    return None


def _pick_free_slot(nodes: list[dict[str, Any]], hub_x: float, hub_y: float, idx: int) -> tuple[int, int]:
    occupied = {(round(coord(n, "x", 0)), round(coord(n, "y", 0))) for n in nodes if isinstance(n, dict)}
    cols = 4
    for attempt in range(idx, idx + 80):
        col = attempt % cols
        row = attempt // cols
        px = int(round(hub_x - 210 + col * 140))
        py = int(round(hub_y + 130 + row * 95))
        if all(abs(px - ox) > 65 or abs(py - oy) > 45 for ox, oy in occupied):
            return px, py
    return int(round(hub_x + (idx % 4) * 140)), int(round(hub_y + 150 + (idx // 4) * 95))


def apply_hue_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    host: str = "",
    sync_to_map: bool = True,
) -> dict[str, Any]:
    """Merge Philips Hue Bridge summary and Zigbee sub-devices into `topo` in-place."""
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    hub_info = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
    devices = snap.get("devices") if isinstance(snap.get("devices"), list) else []

    hub_node = _find_hue_hub_node(nodes, host=host or snap.get("host") or "")
    if hub_node is None and sync_to_map:
        hub_node = add_hub(topo, "smarthome-hue-bridge", str(hub_info.get("name") or "Philips Hue Bridge"),
                           str(hub_info.get("manufacturer") or "Signify Netherlands B.V."), str(host or snap.get("host") or "").strip(), now_iso)

    summary_devices = [
        {
            "id": d.get("id"),
            "name": d.get("name"),
            "type": d.get("type"),
            "deviceType": d.get("deviceType"),
            "model": d.get("model"),
            "room": d.get("room"),
            "reachable": bool(d.get("reachable", True)),
            "batteryPct": d.get("batteryPct"),
            "protocol": "zigbee",
            "stateSummary": d.get("stateSummary") or "",
        }
        for d in devices
    ]

    if hub_node is not None:
        hub_node["hue"] = {
            "host": host or ((hub_node.get("ips") or [""])[0] if hub_node.get("ips") else ""),
            "hubName": hub_info.get("name") or hub_node.get("label") or "Philips Hue Bridge",
            "model": hub_info.get("model") or "Hue Bridge",
            "firmwareVersion": hub_info.get("firmwareVersion") or "",
            "bridgeId": hub_info.get("bridgeId") or "",
            "syncedAt": now_iso,
            "totalDevices": int(snap.get("totalDevices") or len(devices)),
            "reachableDevices": int(snap.get("reachableDevices") or 0),
            "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
            "devices": summary_devices,
        }

    added_count = 0
    updated_count = 0
    came_online: list[dict[str, str]] = []
    went_offline: list[dict[str, str]] = []

    if sync_to_map and hub_node is not None:
        hub_id = str(hub_node.get("id") or "")
        hub_x = coord(hub_node, "x", 980)
        hub_y = coord(hub_node, "y", 660)

        by_hue_id: dict[str, dict[str, Any]] = {}
        by_node_id: dict[str, dict[str, Any]] = {}
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if n.get("id"):
                by_node_id[str(n["id"])] = n
            if n.get("hueId"):
                by_hue_id[str(n["hueId"])] = n

        active_hue_ids: set[str] = set()
        slot_cursor = 0
        newly_added: list[dict[str, Any]] = []

        for dev in devices:
            dev_id = str(dev.get("id") or "").strip()
            if not dev_id:
                continue
            active_hue_ids.add(dev_id)
            nid = _hue_node_id(dev_id)
            existing = by_hue_id.get(dev_id) or by_node_id.get(nid)

            is_reachable = bool(dev.get("reachable", True))
            meta_payload = {
                "type": dev.get("type") or "",
                "deviceType": dev.get("deviceType") or "",
                "model": dev.get("model") or "",
                "firmwareVersion": dev.get("firmwareVersion") or "",
                "stateSummary": dev.get("stateSummary") or "",
                "mac": dev.get("mac") or "",
            }

            if existing is not None:
                prev_online = existing.get("online")
                existing_id = str(existing["id"])
                existing["hueId"] = dev_id
                existing["hubId"] = hub_id
                existing["protocol"] = "zigbee"
                existing["online"] = is_reachable
                if is_reachable:
                    existing["lastSeen"] = now_iso
                if dev.get("batteryPct") is not None:
                    existing["batteryPct"] = dev["batteryPct"]
                else:
                    existing.pop("batteryPct", None)
                existing["hueMeta"] = meta_payload
                if not str(existing.get("label") or "").strip():
                    existing["label"] = dev.get("name") or existing_id
                if not str(existing.get("room") or "").strip() and dev.get("room"):
                    existing["room"] = dev["room"]
                if not str(existing.get("vendor") or "").strip():
                    existing["vendor"] = dev.get("model") or dev.get("manufacturer") or "Philips Hue"

                lbl = str(existing.get("label") or existing_id)
                if prev_online is False and is_reachable:
                    came_online.append({"id": existing_id, "label": lbl})
                elif prev_online is True and not is_reachable:
                    went_offline.append({"id": existing_id, "label": lbl})

                has_link = any(
                    isinstance(lnk, dict)
                    and ((lnk.get("from") == hub_id and lnk.get("to") == existing_id)
                         or (lnk.get("from") == existing_id and lnk.get("to") == hub_id))
                    for lnk in links
                )
                if not has_link:
                    links.append({
                        "id": f"l-{existing_id}",
                        "from": hub_id,
                        "to": existing_id,
                        "type": "zigbee",
                        "label": "Zigbee",
                        "confirmed": True,
                    })
                updated_count += 1
            else:
                px, py = _pick_free_slot(nodes, hub_x, hub_y, slot_cursor)
                slot_cursor += 1
                node_obj: dict[str, Any] = {
                    "id": nid,
                    "label": dev.get("name") or dev.get("deviceType") or "Hue Device",
                    "category": "iot",
                    "discovered": False,
                    "confirmed": True,
                    "ips": [],
                    "mac": None,
                    "macs": [],
                    "macIpMap": {},
                    "vendor": dev.get("model") or dev.get("manufacturer") or "Philips Hue",
                    "ports": [],
                    "pingMs": None,
                    "room": dev.get("room") or "",
                    "notes": f"Synced from Philips Hue Bridge ({dev.get('deviceType') or 'zigbee'}).",
                    "x": px,
                    "y": py,
                    "hueId": dev_id,
                    "hubId": hub_id,
                    "protocol": "zigbee",
                    "hueMeta": meta_payload,
                    "online": is_reachable,
                    "lastSeen": now_iso,
                }
                if dev.get("batteryPct") is not None:
                    node_obj["batteryPct"] = dev["batteryPct"]
                nodes.append(node_obj)
                newly_added.append(node_obj)
                by_hue_id[dev_id] = node_obj
                by_node_id[nid] = node_obj

                links.append({
                    "id": f"l-{nid}",
                    "from": hub_id,
                    "to": nid,
                    "type": "zigbee",
                    "label": "Zigbee",
                    "confirmed": True,
                })
                added_count += 1

        place_new_hub_devices_by_room(newly_added, hub_x, hub_y, nodes, hub_id=hub_id)

        for existing in nodes:
            if not isinstance(existing, dict):
                continue
            hid = str(existing.get("hueId") or "").strip()
            if hid and hid not in active_hue_ids:
                prev_online = existing.get("online")
                existing["online"] = False
                if prev_online is True:
                    went_offline.append({
                        "id": str(existing.get("id") or hid),
                        "label": str(existing.get("label") or existing.get("id") or hid),
                    })

    return {
        "hubNodeId": hub_node.get("id") if hub_node else None,
        "addedCount": added_count,
        "updatedCount": updated_count,
        "cameOnline": came_online,
        "wentOffline": went_offline,
        "totalDevices": int(snap.get("totalDevices") or len(devices)),
        "reachableDevices": int(snap.get("reachableDevices") or 0),
        "lowBatteryCount": int(snap.get("lowBatteryCount") or 0),
    }


def remove_hue_map_nodes(topo: dict[str, Any]) -> int:
    """Remove synced Philips Hue child nodes and their links while keeping the Bridge summary intact."""
    nodes = topo.get("nodes") or []
    removed_ids = {
        str(n.get("id"))
        for n in nodes
        if isinstance(n, dict) and n.get("hueId") and n.get("id")
    }
    if not removed_ids:
        return 0
    topo["nodes"] = [
        n for n in nodes
        if not (isinstance(n, dict) and str(n.get("id") or "") in removed_ids)
    ]
    links = topo.get("links") or []
    topo["links"] = [
        lnk for lnk in links
        if not (
            isinstance(lnk, dict)
            and (str(lnk.get("from") or "") in removed_ids or str(lnk.get("to") or "") in removed_ids)
        )
    ]
    return len(removed_ids)
