#!/usr/bin/env python3
"""
Lightweight, zero-dependency IKEA DIRIGERA Smart Home Hub local HTTPS API client.

Implements:
  - 2-step OAuth2 PKCE pairing with physical button press on port 8443
    (`GET /v1/oauth/authorize`, `POST /v1/oauth/token`)
  - Device inventory & reachability/battery snapshot (`GET /v1/devices`)
  - Safe non-destructive merge of hub summary and Zigbee/Matter sub-devices into `topology.json`
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_common import KeyedError, node_ips
from lannoc_hub_map import (
    add_hub, bad_answer, button_error, coord, host_error, is_child, pair_error, place_new_hub_devices_by_room, port_error, repair_error, request_error, setup_error,
)

PKCE_CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_port(val: Any, default_port: int = 8443) -> int:
    if isinstance(val, bool):
        raise port_error()
    try:
        p = int(val)
    except (TypeError, ValueError) as exc:
        raise port_error() from exc
    if p < 1 or p > 65535:
        raise port_error()
    return p


def validate_dirigera_host(raw_host: Any) -> str:
    """Validate and return a clean IPv4 address or RFC-1123 hostname (without scheme/port/path)."""
    if not isinstance(raw_host, str):
        raise host_error("IKEA DIRIGERA")
    host = raw_host.strip()
    if not host:
        raise host_error("IKEA DIRIGERA")
    if any(ch.isspace() for ch in host) or any(ch in host for ch in ("/", "?", "#", "@", "\\", ":")):
        raise host_error("IKEA DIRIGERA")
    try:
        ipaddress.IPv4Address(host)
        return host
    except ValueError:
        pass
    if not HOSTNAME_RE.match(host) or ".." in host:
        raise host_error("IKEA DIRIGERA")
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
class DirigeraConfig:
    host: str = ""
    port: int = 8443
    token: str = ""
    enabled: bool = True
    verify_ssl: bool = False
    sync_to_map: bool = True
    auto_sync_on_scan: bool = True
    timeout_sec: float = 6.0

    @classmethod
    def from_env(cls) -> "DirigeraConfig":
        raw_host = (os.environ.get("DIRIGERA_HOST") or "").strip()
        host = ""
        if raw_host:
            try:
                host = validate_dirigera_host(raw_host)
            except ValueError:
                host = raw_host
        try:
            port = _parse_port(os.environ.get("DIRIGERA_PORT", "8443"), 8443)
        except ValueError:
            port = 8443
        token = (os.environ.get("DIRIGERA_TOKEN") or "").strip()
        verify_ssl = _env_bool("DIRIGERA_VERIFY_SSL", False)
        return cls(
            host=host,
            port=port,
            token=token,
            enabled=True,
            verify_ssl=verify_ssl,
            sync_to_map=True,
            auto_sync_on_scan=True,
            timeout_sec=6.0,
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.host and self.token)


def _detect_protocol(item: dict[str, Any], attrs: dict[str, Any]) -> str:
    dev_type = str(item.get("deviceType") or "").strip().lower()
    raw_type = str(item.get("type") or "").strip().lower()
    explicit_proto = " ".join(
        str(x or "").strip().lower()
        for x in (
            item.get("protocol"),
            item.get("transport"),
            item.get("connectionType"),
            attrs.get("protocol"),
            attrs.get("transport"),
        )
    )
    if raw_type == "speaker":
        return "wifi"
    if any(tok in explicit_proto for tok in ("matter", "thread")):
        return "matter"
    if any(tok in dev_type or tok in raw_type for tok in ("matter", "thread")):
        return "matter"
    for k, v in attrs.items():
        kl = str(k).lower()
        if "matter" in kl or "thread" in kl:
            return "matter"
        if kl in ("fabric", "fabrics", "mattercommissioned") and v:
            return "matter"
    return "zigbee"


def _build_state_summary(item: dict[str, Any], attrs: dict[str, Any]) -> str:
    parts: list[str] = []
    dev_type = str(item.get("deviceType") or item.get("type") or "").strip().lower()

    if isinstance(attrs.get("isOn"), bool) and item.get("type") != "controller":  # a remote reports one too
        parts.append("On" if attrs["isOn"] else "Off")
    if attrs.get("lightLevel") is not None and attrs.get("isOn") is not False:
        lvl = _to_int(attrs.get("lightLevel"))
        if lvl is not None:
            parts.append(f"{lvl}%")

    temp = _to_float(attrs.get("currentTemperature"))
    if temp is not None:
        parts.append(f"{round(temp, 1):g}°C")

    rh = _to_int(attrs.get("currentRH"))
    if rh is not None:
        parts.append(f"{rh}% RH")

    pm25 = _to_int(attrs.get("currentPM25"))
    if pm25 is not None:
        parts.append(f"PM2.5 {pm25}")

    for key, unit in (("currentCO2", "ppm CO₂"), ("illuminance", "lx"), ("currentActivePower", "W")):
        num = _to_float(attrs.get(key))
        if num is not None:
            parts.append(f"{round(num, 1):g} {unit}")

    if isinstance(attrs.get("isOpen"), bool):
        parts.append("Open" if attrs["isOpen"] else "Closed")

    if isinstance(attrs.get("isDetected"), bool):
        parts.append("Motion" if attrs["isDetected"] else "Clear")
    elif isinstance(attrs.get("waterLeakDetected"), bool) and attrs["waterLeakDetected"]:
        parts.append("Leak Detected")

    blinds_lvl = _to_int(attrs.get("blindsCurrentLevel"))
    if blinds_lvl is not None:
        parts.append(f"Blinds {blinds_lvl}%")
    elif dev_type in ("blinds", "blind") and attrs.get("blindsState"):
        parts.append(str(attrs["blindsState"]))

    fan_mode = attrs.get("fanMode") or attrs.get("motorState")
    if fan_mode:
        parts.append(f"Fan {fan_mode}")

    return " · ".join(parts)


def _join_parts(devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One product can be several devices to the hub (a motion sensor with its light sensor, the buttons of a remote); they
    share a relationId. Lamps and outlets stay apart: each of theirs has a state of its own."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for d in devices:
        whole = d["relationId"] and d["type"] in ("sensor", "controller")
        groups.setdefault(f"rel:{d['relationId']}" if whole else f"id:{d['id']}", []).append(d)
    out = []
    for parts in groups.values():
        by_id = sorted(parts, key=lambda d: d["id"])
        lead = min(by_id, key=lambda d: d["deviceType"] == "lightSensor")
        batteries = [d["batteryPct"] for d in parts if d["batteryPct"] is not None]
        out.append(dict(
            lead,
            id=by_id[0]["id"],
            parts=[d["id"] for d in by_id[1:]],
            name=next((d["name"] for d in by_id if d["named"]), lead["name"]),
            room=next((d["room"] for d in by_id if d["room"]), ""),
            reachable=any(d["reachable"] for d in parts),
            batteryPct=min(batteries) if batteries else None,
            stateSummary=" · ".join(dict.fromkeys(d["stateSummary"] for d in [lead, *by_id] if d["stateSummary"])),
        ))
    return out


class DirigeraClient:
    """Thread-safe IKEA DIRIGERA local REST & OAuth2 PKCE pairing client."""

    PAIR_TTL_SEC = 300.0

    def __init__(self, cfg: DirigeraConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or DirigeraConfig()
        self._pending_pair: dict[str, Any] | None = None

    def update_config(self, cfg: DirigeraConfig) -> None:
        with self._lock:
            self.cfg = cfg

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return self.cfg.is_configured

    def has_pending_pairing(self) -> bool:
        with self._lock:
            p = self._pending_pair
            if not p:
                return False
            if (time.monotonic() - float(p.get("created_mono") or 0.0)) > self.PAIR_TTL_SEC:
                self._pending_pair = None
                return False
            return True

    def _ssl_context(self, verify_ssl: bool | None = None) -> ssl.SSLContext:
        use_verify = self.cfg.verify_ssl if verify_ssl is None else bool(verify_ssl)
        if use_verify:
            return ssl.create_default_context()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        verify_ssl: bool | None = None,
        timeout_sec: float = 6.0,
        secret_to_redact: str = "",
    ) -> tuple[int, Any]:
        req_headers = {"Accept": "application/json", "User-Agent": "LanMap-DIRIGERA/1.0"}
        if headers:
            req_headers.update(headers)
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        ctx = self._ssl_context(verify_ssl)
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec, context=ctx) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                return int(getattr(resp, "status", 200) or 200), parsed
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            raise HTTPErrorWithBody(int(exc.code), _redact(str(exc), secret_to_redact), err_body) from exc
        except Exception as exc:
            at = urllib.parse.urlsplit(url)
            raise request_error("IKEA DIRIGERA", at.hostname or "", at.port or 443, exc) from exc

    def start_pairing(self, host: Any, port: Any = 8443) -> dict[str, Any]:
        clean_host = validate_dirigera_host(host)
        clean_port = _parse_port(port, 8443)
        with self._lock:
            verify_ssl = self.cfg.verify_ssl
            timeout_sec = self.cfg.timeout_sec

        code_verifier = "".join(secrets.choice(PKCE_CHARSET) for _ in range(128))
        digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
        code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")

        query = urllib.parse.urlencode({
            "audience": "homesmart.local",
            "response_type": "code",
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        })
        url = f"https://{clean_host}:{clean_port}/v1/oauth/authorize?{query}"
        try:
            _status, parsed = self._request_json(
                url,
                method="GET",
                verify_ssl=verify_ssl,
                timeout_sec=timeout_sec,
            )
        except HTTPErrorWithBody as exc:
            raise pair_error("IKEA DIRIGERA", f"HTTP {exc.code} {exc.body[:150] or exc.msg}") from exc

        code = str(parsed.get("code") or "").strip() if isinstance(parsed, dict) else ""
        if not code:
            raise pair_error("IKEA DIRIGERA", "no code")

        with self._lock:
            self._pending_pair = {
                "host": clean_host,
                "port": clean_port,
                "code": code,
                "code_verifier": code_verifier,
                "created_mono": time.monotonic(),
            }

        return {
            "ok": True,
            "host": clean_host,
            "port": clean_port,
            "step": "press_button",
            "expiresInSec": 60,
        }

    def complete_pairing(self, client_name: str = "Z9 Control Center") -> dict[str, Any]:
        with self._lock:
            pending = dict(self._pending_pair) if self._pending_pair else None
            verify_ssl = self.cfg.verify_ssl
            timeout_sec = self.cfg.timeout_sec

        if not pending or (time.monotonic() - float(pending.get("created_mono") or 0.0)) > self.PAIR_TTL_SEC:
            with self._lock:
                self._pending_pair = None
            raise KeyedError("shErrPairLate", "No pairing is open, or its time has run out. Start the pairing again.")

        clean_name = re.sub(r"[^A-Za-z0-9 _.-]", "", str(client_name or "")).strip()[:64] or "Z9 Control Center"
        clean_host = str(pending["host"])
        clean_port = int(pending["port"])
        form_bytes = urllib.parse.urlencode({
            "code": pending["code"],
            "name": clean_name,
            "grant_type": "authorization_code",
            "code_verifier": pending["code_verifier"],
        }).encode("utf-8")

        url = f"https://{clean_host}:{clean_port}/v1/oauth/token"
        try:
            _status, parsed = self._request_json(
                url,
                method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                data=form_bytes,
                verify_ssl=verify_ssl,
                timeout_sec=timeout_sec,
            )
        except HTTPErrorWithBody as exc:
            detail = (exc.body or "").strip()[:160]
            if exc.code == 401 or "pairing request timed out" in detail.lower():  # the hub gives a code about 60 seconds
                with self._lock:
                    self._pending_pair = None
                raise KeyedError("shErrPairLate", "No pairing is open, or its time has run out. Start the pairing again.") from exc
            if exc.code in (400, 403):
                raise button_error("IKEA DIRIGERA") from exc
            raise pair_error("IKEA DIRIGERA", f"HTTP {exc.code} {detail}".strip()) from exc

        access_token = str(parsed.get("access_token") or "").strip() if isinstance(parsed, dict) else ""
        if not access_token:
            raise pair_error("IKEA DIRIGERA", "no token")

        with self._lock:
            self._pending_pair = None

        return {
            "ok": True,
            "host": clean_host,
            "port": clean_port,
            "token": access_token,
        }

    def fetch_snapshot(
        self,
        host_override: Any = None,
        port_override: Any = None,
        token_override: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg

        raw_host = host_override if host_override is not None else cfg.host
        clean_host = validate_dirigera_host(raw_host)
        clean_port = _parse_port(port_override if port_override is not None else cfg.port, 8443)
        raw_token = token_override if token_override is not None else cfg.token
        token = str(raw_token or "").strip()
        if not token:
            raise setup_error("IKEA DIRIGERA")

        url = f"https://{clean_host}:{clean_port}/v1/devices"
        try:
            _status, raw_list = self._request_json(
                url,
                method="GET",
                headers={"Authorization": f"Bearer {token}"},
                verify_ssl=cfg.verify_ssl,
                timeout_sec=cfg.timeout_sec,
                secret_to_redact=token,
            )
        except HTTPErrorWithBody as exc:
            if exc.code in (401, 403):
                raise repair_error("IKEA DIRIGERA") from exc
            raise KeyedError("shErrHttp", f"IKEA DIRIGERA answered with an error (HTTP {exc.code}).", {"name": "IKEA DIRIGERA", "code": exc.code}) from exc

        if not isinstance(raw_list, list):
            raise bad_answer("IKEA DIRIGERA")

        if not raw_list:  # the hub always lists itself; right after a start it lists nothing
            raise bad_answer("IKEA DIRIGERA")

        hub_info: dict[str, Any] = {
            "id": "",
            "name": "DIRIGERA Hub",
            "model": "DIRIGERA Hub for smart products",
            "manufacturer": "IKEA of Sweden",
            "firmwareVersion": "",
            "hardwareVersion": "",
            "serialNumber": "",
            "isConnected": True,
        }
        devices: list[dict[str, Any]] = []

        for item in raw_list:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "").strip()
            attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}

            if item_type == "gateway":
                hub_info = {
                    "id": str(item.get("id") or ""),
                    "name": str(attrs.get("customName") or attrs.get("model") or "DIRIGERA Hub").strip(),
                    "model": str(attrs.get("model") or "DIRIGERA Hub for smart products").strip(),
                    "manufacturer": str(attrs.get("manufacturer") or "IKEA of Sweden").strip(),
                    "firmwareVersion": str(attrs.get("firmwareVersion") or "").strip(),
                    "hardwareVersion": str(attrs.get("hardwareVersion") or "").strip(),
                    "serialNumber": str(attrs.get("serialNumber") or "").strip(),
                    "isConnected": bool(attrs.get("isConnected", item.get("isReachable", True))),
                }
                continue

            dev_id = str(item.get("id") or "").strip()
            if not dev_id:
                continue
            dev_type = str(item.get("deviceType") or item_type or "device").strip()
            room_obj = item.get("room") if isinstance(item.get("room"), dict) else {}
            room_name = str(room_obj.get("name") or "").strip()
            bat_raw = _to_int(attrs.get("batteryPercentage"))
            battery_pct = max(0, min(100, bat_raw)) if bat_raw is not None else None
            rel_id = str(item.get("relationId") or "").strip()

            name = str(
                attrs.get("customName")
                or attrs.get("model")
                or dev_type
                or item_type
                or dev_id
            ).strip()

            devices.append({
                "id": dev_id,
                "name": name,
                "named": bool(str(attrs.get("customName") or "").strip()),
                "type": item_type or "unknown",
                "deviceType": dev_type,
                "manufacturer": str(attrs.get("manufacturer") or "IKEA of Sweden").strip(),
                "model": str(attrs.get("model") or "").strip(),
                "firmwareVersion": str(attrs.get("firmwareVersion") or "").strip(),
                "serialNumber": str(attrs.get("serialNumber") or "").strip(),
                "room": room_name,
                "reachable": bool(item.get("isReachable", True)),
                "lastSeen": str(item.get("lastSeen") or "").strip(),
                "batteryPct": battery_pct,
                "protocol": _detect_protocol(item, attrs),
                "stateSummary": _build_state_summary(item, attrs),
                "relationId": rel_id,
            })

        devices = _join_parts(devices)
        total = len(devices)
        reachable = sum(1 for d in devices if d.get("reachable"))
        unreachable = total - reachable
        low_bat = sum(1 for d in devices if d.get("batteryPct") is not None and d["batteryPct"] <= 20)

        return {
            "hub": hub_info,
            "devices": devices,
            "totalDevices": total,
            "reachableDevices": reachable,
            "unreachableDevices": unreachable,
            "lowBatteryCount": low_bat,
        }


class HTTPErrorWithBody(Exception):
    def __init__(self, code: int, msg: str, body: str = "") -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg
        self.body = body


def find_dirigera_hub_node(topo: dict[str, Any], host: str = "") -> dict[str, Any] | None:
    """Locate the IKEA DIRIGERA hub node in `topology.json`."""
    nodes = [n for n in (topo.get("nodes") or []) if not is_child(n)]
    clean_host = (host or "").strip()
    if clean_host:
        for node in nodes:
            if isinstance(node, dict) and clean_host in node_ips(node):
                return node
    for node in nodes:  # a hub placed by an earlier sync
        if isinstance(node, dict) and isinstance(node.get("dirigera"), dict):
            return node
    for node in nodes:
        if not isinstance(node, dict):
            continue
        txt = f"{node.get('label') or ''} {node.get('vendor') or ''}".lower()
        if "dirigera" in txt or (node.get("category") == "smarthome" and "ikea" in txt):
            return node
    return None


def _dirigera_node_id(dev_id: str) -> str:
    return "dirigera-" + hashlib.sha1(dev_id.encode("utf-8")).hexdigest()[:10]


def _pick_free_slot(
    existing_nodes: list[dict[str, Any]],
    hub_x: int | float,
    hub_y: int | float,
    start_idx: int = 0,
) -> tuple[int, int]:
    idx = max(0, int(start_idx))
    base_x = int(round(hub_x)) - 360
    base_y = int(round(hub_y)) + 110
    while idx < 500:
        col = idx % 5
        row = idx // 5
        cx = base_x + col * 180
        cy = base_y + row * 90
        collision = any(
            isinstance(n, dict)
            and abs(coord(n, "x", 0) - cx) < 165
            and abs(coord(n, "y", 0) - cy) < 68
            for n in existing_nodes
        )
        if not collision:
            return cx, cy
        idx += 1
    return base_x, base_y + 300


def _drop_part_nodes(topo: dict[str, Any], devices: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> None:
    """Earlier syncs drew every part of a product as a device. One node stays, the others go with their links."""
    gone = set()
    for dev in devices:
        for part in dev.get("parts") or []:
            node = by_id.pop(part, None)
            if node is None:
                continue
            if dev["id"] in by_id:
                gone.add(str(node.get("id")))
            else:
                node["dirigeraId"] = dev["id"]
                by_id[dev["id"]] = node
    if gone:
        topo["nodes"] = [n for n in topo["nodes"] if not (isinstance(n, dict) and str(n.get("id")) in gone)]
        topo["links"] = [lk for lk in topo["links"] if not (isinstance(lk, dict) and (str(lk.get("from")) in gone or str(lk.get("to")) in gone))]


def apply_dirigera_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    host: str = "",
    sync_to_map: bool = True,
) -> dict[str, Any]:
    """Attach DIRIGERA hub summary and optionally sync Zigbee/Matter sub-devices onto the map."""
    nodes: list[dict[str, Any]] = topo.setdefault("nodes", [])
    links: list[dict[str, Any]] = topo.setdefault("links", [])
    hub_info = snap.get("hub") if isinstance(snap.get("hub"), dict) else {}
    devices: list[dict[str, Any]] = [d for d in (snap.get("devices") or []) if isinstance(d, dict)]

    hub_node = find_dirigera_hub_node(topo, host=host)
    if hub_node is None and sync_to_map:  # without it nothing at all reached the map, and the sync still said it went well
        hub_node = add_hub(topo, "smarthome-dirigera-hub", str(hub_info.get("name") or "DIRIGERA Hub"), "IKEA of Sweden", host.strip(), now_iso)
    summary_devices = [
        {
            "id": d.get("id", ""),
            "nodeId": _dirigera_node_id(str(d.get("id") or "")),
            "name": d.get("name", ""),
            "type": d.get("type", ""),
            "deviceType": d.get("deviceType", ""),
            "model": d.get("model", ""),
            "firmwareVersion": d.get("firmwareVersion", ""),
            "room": d.get("room", ""),
            "reachable": bool(d.get("reachable", True)),
            "batteryPct": d.get("batteryPct"),
            "protocol": d.get("protocol", "zigbee"),
            "stateSummary": d.get("stateSummary", ""),
        }
        for d in devices
    ]

    if hub_node is not None:
        hub_node["dirigera"] = {
            "host": host or ((hub_node.get("ips") or [""])[0] if hub_node.get("ips") else ""),
            "hubName": hub_info.get("name") or hub_node.get("label") or "DIRIGERA Hub",
            "model": hub_info.get("model") or "DIRIGERA Hub for smart products",
            "firmwareVersion": hub_info.get("firmwareVersion") or "",
            "serialNumber": hub_info.get("serialNumber") or "",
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
        hub_x = coord(hub_node, "x", 1180)
        hub_y = coord(hub_node, "y", 660)

        by_dirigera_id: dict[str, dict[str, Any]] = {}
        by_node_id: dict[str, dict[str, Any]] = {}
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if n.get("id"):
                by_node_id[str(n["id"])] = n
            if n.get("dirigeraId"):
                by_dirigera_id[str(n["dirigeraId"])] = n

        _drop_part_nodes(topo, devices, by_dirigera_id)
        nodes, links = topo["nodes"], topo["links"]
        active_dirigera_ids: set[str] = set()
        slot_cursor = 0
        newly_added: list[dict[str, Any]] = []

        for dev in devices:
            dev_id = str(dev.get("id") or "").strip()
            if not dev_id:
                continue
            active_dirigera_ids.add(dev_id)
            nid = _dirigera_node_id(dev_id)
            existing = by_dirigera_id.get(dev_id) or by_node_id.get(nid)

            is_reachable = bool(dev.get("reachable", True))
            proto = str(dev.get("protocol") or "zigbee")
            dev_last_seen = dev.get("lastSeen") or (now_iso if is_reachable else "")
            meta_payload = {
                "type": dev.get("type") or "",
                "deviceType": dev.get("deviceType") or "",
                "model": dev.get("model") or "",
                "firmwareVersion": dev.get("firmwareVersion") or "",
                "serialNumber": dev.get("serialNumber") or "",
                "stateSummary": dev.get("stateSummary") or "",
                "relationId": dev.get("relationId") or "",
            }

            if existing is not None:
                prev_online = existing.get("online")
                existing_id = str(existing["id"])
                existing["dirigeraId"] = dev_id
                existing["hubId"] = hub_id
                existing["protocol"] = proto
                existing["online"] = is_reachable
                if is_reachable:
                    existing["lastSeen"] = now_iso
                elif dev_last_seen:
                    existing["lastSeen"] = dev_last_seen
                if dev.get("batteryPct") is not None:
                    existing["batteryPct"] = dev["batteryPct"]
                else:
                    existing.pop("batteryPct", None)
                existing["dirigeraMeta"] = meta_payload
                if not str(existing.get("label") or "").strip():
                    existing["label"] = dev.get("name") or existing_id
                if not str(existing.get("room") or "").strip() and dev.get("room"):
                    existing["room"] = dev["room"]
                if not str(existing.get("vendor") or "").strip():
                    existing["vendor"] = dev.get("model") or dev.get("manufacturer") or "IKEA of Sweden"

                lbl = str(existing.get("label") or existing_id)
                if prev_online is False and is_reachable:
                    came_online.append({"id": existing_id, "label": lbl})
                elif prev_online is True and not is_reachable:
                    went_offline.append({"id": existing_id, "label": lbl})

                # Ensure hub -> device link exists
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
                        "type": "wifi" if proto == "wifi" else "zigbee",
                        "label": "Matter" if proto == "matter" else ("Wi-Fi" if proto == "wifi" else "Zigbee"),
                        "confirmed": True,
                    })
                updated_count += 1
            else:
                px, py = _pick_free_slot(nodes, hub_x, hub_y, slot_cursor)
                slot_cursor += 1
                cat = "media" if dev.get("type") == "speaker" else "iot"
                node_obj: dict[str, Any] = {
                    "id": nid,
                    "label": dev.get("name") or dev.get("deviceType") or "IKEA Device",
                    "category": cat,
                    "discovered": False,
                    "confirmed": True,
                    "ips": [],
                    "mac": None,
                    "macs": [],
                    "macIpMap": {},
                    "vendor": dev.get("model") or dev.get("manufacturer") or "IKEA of Sweden",
                    "ports": [],
                    "pingMs": None,
                    "room": dev.get("room") or "",
                    "notes": f"Synced from IKEA DIRIGERA ({dev.get('deviceType') or proto}).",
                    "x": px,
                    "y": py,
                    "dirigeraId": dev_id,
                    "hubId": hub_id,
                    "protocol": proto,
                    "dirigeraMeta": meta_payload,
                    "online": is_reachable,
                    "lastSeen": now_iso if is_reachable else (dev_last_seen or now_iso),
                }
                if dev.get("batteryPct") is not None:
                    node_obj["batteryPct"] = dev["batteryPct"]
                nodes.append(node_obj)
                newly_added.append(node_obj)
                by_dirigera_id[dev_id] = node_obj
                by_node_id[nid] = node_obj

                links.append({
                    "id": f"l-{nid}",
                    "from": hub_id,
                    "to": nid,
                    "type": "wifi" if proto == "wifi" else "zigbee",
                    "label": "Matter" if proto == "matter" else ("Wi-Fi" if proto == "wifi" else "Zigbee"),
                    "confirmed": True,
                })
                added_count += 1

        place_new_hub_devices_by_room(newly_added, hub_x, hub_y, nodes, hub_id=hub_id)

        # Mark missing DIRIGERA sub-devices offline without deleting user nodes
        for existing in nodes:
            if not isinstance(existing, dict):
                continue
            did = str(existing.get("dirigeraId") or "").strip()
            if did and did not in active_dirigera_ids:
                prev_online = existing.get("online")
                existing["online"] = False
                if prev_online is True:
                    went_offline.append({
                        "id": str(existing.get("id") or did),
                        "label": str(existing.get("label") or existing.get("id") or did),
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


def remove_dirigera_map_nodes(topo: dict[str, Any]) -> int:
    """Remove synced DIRIGERA child nodes and their links while keeping the hub summary intact."""
    nodes = topo.get("nodes") or []
    removed_ids = {
        str(n.get("id"))
        for n in nodes
        if isinstance(n, dict) and n.get("dirigeraId") and n.get("id")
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
