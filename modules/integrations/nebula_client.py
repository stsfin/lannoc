#!/usr/bin/env python3
"""
Zero-dependency Zyxel Nebula Open API client for Z9 Control Center.

Supports:
  - API Key authentication (`X-ZyxelNebula-API-Key`) against https://api.nebula.zyxel.com/v1/nebula/
  - Fetching organization sites & site devices (APs, switches, gateways)
  - Merging Nebula status/model/firmware/client count onto matching topology nodes
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from lannoc_client_sync import ask_device_json, client_state, not_set_up, not_this_service, problem, sync_one
from lannoc_common import KeyedError

SERVICE = "Zyxel Nebula"

DEFAULT_NEBULA_BASE = "https://api.nebula.zyxel.com/v1/nebula"


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


def _key_refused() -> KeyedError:
    return KeyedError("nebErrKey", "Nebula refused the key. Use your own NCC OpenAPI key (Nebula Control Center → My Devices & Services), not a key of one site, "
                                   "and check that the organization has a Plus or Pro licence.")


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
        return ask_device_json(SERVICE, req, timeout, verify_ssl=True, refused=_key_refused)

    def site_ids(self) -> list[str]:
        """The site of the settings, or every site of the organization."""
        cfg = self.cfg
        if not cfg.api_key:
            raise KeyedError("nebulaKeyRequired", "Zyxel Nebula API key is required")
        if cfg.site_id:
            return [cfg.site_id]
        if not cfg.org_id:
            raise KeyedError("nebErrOrg", "Enter the organization ID of Nebula.")
        got = self._get(cfg.base_url, f"/organizations/{urllib.parse.quote(cfg.org_id, safe='')}/sites", cfg.api_key, cfg.timeout_sec)
        rows = got if isinstance(got, list) else (got.get("data") or got.get("sites") or []) if isinstance(got, dict) else []
        return [str(s.get("id") or s.get("siteId")) for s in rows if isinstance(s, dict) and (s.get("id") or s.get("siteId"))]

    def _wlan_path(self, site: str) -> str:
        return f"/{urllib.parse.quote(site, safe='')}/ap/wlan-settings"

    def wlans(self, site: str) -> list[dict[str, Any]]:
        """The eight Wi-Fi networks of a site, in the order of their numbers."""
        got = self._get(self.cfg.base_url, self._wlan_path(site), self.cfg.api_key, self.cfg.timeout_sec)
        if not isinstance(got, list):
            raise not_this_service(SERVICE)
        return [r if isinstance(r, dict) else {} for r in got]

    def set_wlan_passwords(self, site: str, wlans: list[tuple[int, dict[str, Any]]], password: str) -> None:
        """The other fields go along as they are: Nebula takes a missing "enabled" as off."""
        body = [{"id": idx, "wpaKey": password, **{k: row[k] for k in ("name", "enabled", "guestNetwork", "tags") if row.get(k) is not None}} for idx, row in wlans]
        req = urllib.request.Request(self.cfg.base_url.rstrip("/") + self._wlan_path(site), data=json.dumps(body).encode("utf-8"), method="PATCH",
                                     headers={"X-ZyxelNebula-API-Key": self.cfg.api_key, "Accept": "application/json", "Content-Type": "application/json"})
        ask_device_json(SERVICE, req, self.cfg.timeout_sec, verify_ssl=True, refused=_key_refused)

    @staticmethod
    def _coerce_online(d: dict[str, Any]) -> tuple[bool | None, str]:
        for bk in ("online", "isOnline", "is_online", "connected", "currentStatus", "current_status"):
            if bk in d and d[bk] is not None:
                v = d[bk]
                if isinstance(v, bool):
                    return v, ("online" if v else "offline")
                if isinstance(v, (int, float)):
                    b = bool(v)
                    return b, ("online" if b else "offline")
                sv = str(v).strip().lower()
                if sv in ("true", "1", "yes", "online", "up", "connected", "active", "normal", "ok", "alert", "warning"):
                    return True, str(v).strip()
                if sv in ("false", "0", "no", "offline", "down", "disconnected", "inactive", "dormant", "never_connected", "never connected", "unregistered"):
                    return False, str(v).strip()
        raw_status = str(
            d.get("currentStatus")
            or d.get("current_status")
            or d.get("status")
            or d.get("onlineStatus")
            or d.get("connectionStatus")
            or d.get("deviceStatus")
            or d.get("state")
            or ""
        ).strip()
        if raw_status:
            sl = raw_status.lower()
            if sl in ("online", "up", "connected", "active", "1", "true", "normal", "ok", "alert", "warning"):
                return True, raw_status
            if sl in ("offline", "down", "disconnected", "inactive", "0", "false", "dormant", "never_connected", "never connected", "unregistered"):
                return False, raw_status
        return None, raw_status

    @staticmethod
    def _parse_device(d: dict[str, Any], sname: str) -> dict[str, Any]:
        online_val, raw_status = NebulaClient._coerce_online(d)
        return {
            "devId": str(d.get("devId") or d.get("deviceId") or d.get("id") or "").strip(),
            "name": str(d.get("name") or d.get("hostname") or d.get("deviceName") or d.get("model") or "Nebula Device"),
            "model": str(d.get("model") or d.get("modelName") or ""),
            "type": str(d.get("type") or d.get("deviceType") or d.get("category") or ""),
            "mac": _norm_mac(d.get("mac") or d.get("macAddress") or d.get("macAddr")),
            "ip": str(d.get("lanIp") or d.get("ip") or d.get("lan_ip") or d.get("wanIp") or d.get("wan1Ip") or "").strip(),
            "serial": str(d.get("serialNumber") or d.get("sn") or d.get("serial") or "").strip(),
            "firmware": str(d.get("firmwareVersion") or d.get("firmware") or d.get("fwVersion") or ""),
            "status": raw_status or {True: "online", False: "offline"}.get(online_val, ""),
            "online": online_val,  # None: not known
            "clients": d.get("clientCount") if d.get("clientCount") is not None else d.get("clients"),
            "siteName": sname,
            **_extract_uplink_hint(d),
        }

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
            raise KeyedError("nebulaKeyRequired", "Zyxel Nebula API key is required")
        if not org_id:
            raise KeyedError("nebErrOrg", "Enter the organization ID of Nebula.")

        q_org = urllib.parse.quote(org_id, safe="")
        sites_raw = self._get(base_url, f"/organizations/{q_org}/sites", api_key, cfg.timeout_sec)
        sites = (
            sites_raw.get("data") if isinstance(sites_raw, dict) and isinstance(sites_raw.get("data"), list)
            else (sites_raw.get("sites") if isinstance(sites_raw, dict) and isinstance(sites_raw.get("sites"), list)
                  else (sites_raw if isinstance(sites_raw, list) else []))
        )

        target_sites = [s for s in sites if isinstance(s, dict) and (not site_id or str(s.get("id") or s.get("siteId") or "") == site_id)]
        if not target_sites and site_id:
            target_sites = [{"id": site_id, "name": site_id}]
        site_name_map = {str(s.get("id") or s.get("siteId") or ""): str(s.get("name") or s.get("siteName") or "") for s in target_sites}

        devices: list[dict[str, Any]] = []
        warning: dict[str, Any] | None = None
        fault: Exception | None = None

        # 1. Primary official Nebula OpenAPI v1 endpoint: GET /organizations/{orgId}/sites/devices
        try:
            org_devs_raw = self._get(base_url, f"/organizations/{q_org}/sites/devices", api_key, cfg.timeout_sec)
            entries = (
                org_devs_raw.get("data") if isinstance(org_devs_raw, dict) and isinstance(org_devs_raw.get("data"), list)
                else (org_devs_raw.get("devices") if isinstance(org_devs_raw, dict) and isinstance(org_devs_raw.get("devices"), list)
                      else (org_devs_raw.get("sites") if isinstance(org_devs_raw, dict) and isinstance(org_devs_raw.get("sites"), list)
                            else (org_devs_raw if isinstance(org_devs_raw, list) else [])))
            )
            for item in entries:
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get("devices"), list):
                    isid = str(item.get("siteId") or item.get("id") or "").strip()
                    if site_id and isid and isid != site_id:
                        continue
                    isname = str(item.get("siteName") or item.get("name") or site_name_map.get(isid) or isid)
                    for d in item["devices"]:
                        if isinstance(d, dict):
                            devices.append(self._parse_device(d, isname))
                else:
                    isid = str(item.get("siteId") or "").strip()
                    if site_id and isid and isid != site_id:
                        continue
                    isname = str(item.get("siteName") or site_name_map.get(isid) or isid)
                    devices.append(self._parse_device(item, isname))
        except KeyedError as exc:
            fault = exc

        # 2. Per-site fallback endpoints if org-level /sites/devices returned empty
        if not devices:
            for s in target_sites:
                sid = str(s.get("id") or s.get("siteId") or "").strip()
                sname = str(s.get("name") or s.get("siteName") or sid)
                if not sid:
                    continue
                q_sid = urllib.parse.quote(sid, safe="")
                for cand_path in (
                    f"/{q_sid}/devices",
                    f"/sites/{q_sid}/devices",
                    f"/organizations/{q_org}/sites/{q_sid}/devices",
                ):
                    try:
                        devs_raw = self._get(base_url, cand_path, api_key, cfg.timeout_sec)
                        dlist = (
                            devs_raw.get("data") if isinstance(devs_raw, dict) and isinstance(devs_raw.get("data"), list)
                            else (devs_raw.get("devices") if isinstance(devs_raw, dict) and isinstance(devs_raw.get("devices"), list)
                                  else (devs_raw if isinstance(devs_raw, list) else []))
                        )
                        for d in dlist:
                            if isinstance(d, dict):
                                devices.append(self._parse_device(d, sname))
                        if dlist:
                            break
                    except KeyedError:
                        continue
        if fault and not devices:  # not the same as an organization without devices
            raise fault

        # 3. Enrich online status via /{siteId}/online-status (and /sites/{siteId}/online-status + /{siteId}/devices)
        if any(not d.get("online") for d in devices):
            st_by_id: dict[str, tuple[bool, str]] = {}
            st_by_mac: dict[str, tuple[bool, str]] = {}
            st_by_sn: dict[str, tuple[bool, str]] = {}
            st_by_name: dict[str, tuple[bool, str]] = {}

            def _ingest_status_item(x: dict[str, Any], forced_online: bool | None = None) -> None:
                ov, rs = (forced_online, "online" if forced_online else "offline") if forced_online is not None else self._coerce_online(x)
                if ov is None:
                    return
                rec = (ov, rs or ("online" if ov else "offline"))
                did = str(x.get("devId") or x.get("deviceId") or x.get("id") or "").strip()
                if did:
                    st_by_id[did] = rec
                mac_v = _norm_mac(x.get("mac") or x.get("macAddress") or x.get("macAddr"))
                if mac_v:
                    st_by_mac[mac_v] = rec
                sn_v = str(x.get("serialNumber") or x.get("sn") or x.get("serial") or "").strip().upper()
                if sn_v:
                    st_by_sn[sn_v] = rec
                nm_v = str(x.get("name") or x.get("hostname") or x.get("deviceName") or "").strip().lower()
                if nm_v:
                    st_by_name[nm_v] = rec

            def _walk_status(obj: Any, forced_online: bool | None = None, depth: int = 0) -> None:
                if depth > 4:
                    return
                if isinstance(obj, list):
                    for it in obj:
                        if isinstance(it, dict):
                            _ingest_status_item(it, forced_online=forced_online)
                            # Also recurse if item itself contains nested device lists
                            for k, v in it.items():
                                if isinstance(v, (list, dict)):
                                    kl = str(k).lower()
                                    fo = True if kl == "online" else (False if kl == "offline" else forced_online)
                                    _walk_status(v, forced_online=fo, depth=depth + 1)
                elif isinstance(obj, dict):
                    _ingest_status_item(obj, forced_online=forced_online)
                    for k, v in obj.items():
                        if isinstance(v, (list, dict)):
                            kl = str(k).lower()
                            fo = True if kl == "online" else (False if kl == "offline" else forced_online)
                            _walk_status(v, forced_online=fo, depth=depth + 1)

            for s in target_sites:
                sid = str(s.get("id") or s.get("siteId") or "").strip()
                if not sid:
                    continue
                q_sid = urllib.parse.quote(sid, safe="")
                st_fault: Exception | None = None
                for st_path in (
                    f"/{q_sid}/online-status",
                    f"/sites/{q_sid}/online-status",
                    f"/organizations/{q_org}/sites/{q_sid}/online-status",
                ):
                    try:
                        st_raw = self._get(base_url, st_path, api_key, cfg.timeout_sec)
                        _walk_status(st_raw)
                        st_fault = None
                        break
                    except KeyedError as exc:
                        st_fault = st_fault or exc
                if st_fault:
                    warning = problem(KeyedError("nebWarnStates", f"Nebula did not tell which devices are online: {st_fault}", {"detail": str(st_fault)}))

            for d in devices:
                rec = (
                    st_by_id.get(d.get("devId") or "")
                    or st_by_mac.get(d.get("mac") or "")
                    or st_by_sn.get((d.get("serial") or "").upper())
                    or st_by_name.get((d.get("name") or "").strip().lower())
                )
                if rec is not None:
                    d["online"], d["status"] = rec

        # 4. What the switches see on their ports (LLDP). There is no endpoint for the whole topology.
        topo_links: list[dict[str, Any]] = []
        site_id_by_name = {v: k for k, v in site_name_map.items()}
        for s in target_sites:
            sid = str(s.get("id") or s.get("siteId") or "").strip()
            if not sid:
                continue
            q_sid = urllib.parse.quote(sid, safe="")
            site_switches = [
                d for d in devices
                if d.get("devId")
                and (not d.get("siteName") or site_id_by_name.get(d.get("siteName")) in (None, sid) or d.get("siteName") == sid)
                and _infer_nebula_category(d.get("type") or "", d.get("model") or "") == "switch"
            ][:24]
            for d in site_switches:
                q_dev = urllib.parse.quote(str(d["devId"]), safe="")
                try:
                    raw = self._get(base_url, f"/{q_sid}/sw/{q_dev}/lldp-neighbor", api_key, min(cfg.timeout_sec, 6.0))
                except KeyedError:  # the links are then drawn from the kinds of the devices
                    continue
                topo_links.extend(_extract_lldp_links(raw, str(d["devId"])))

        return {
            "ok": True,
            "orgId": org_id,
            "siteCount": len(target_sites),
            "deviceCount": len(devices),
            "onlineCount": sum(1 for d in devices if d.get("online")),
            "devices": devices,
            "topologyLinks": topo_links,
            "warning": warning,
        }


def _endpoint(val: Any) -> dict[str, Any]:
    """Normalize a topology endpoint (dict / devId string / MAC string) to {devId, mac, port, name}."""
    if isinstance(val, dict):
        port = val.get("port") or val.get("portId") or val.get("portNumber") or val.get("portNo") or val.get("localPort") or val.get("interface")
        return {
            "devId": str(val.get("devId") or val.get("deviceId") or val.get("id") or "").strip(),
            "mac": _norm_mac(val.get("mac") or val.get("macAddress") or val.get("chassisId")),
            "port": _port_num(port),
            "name": str(val.get("name") or val.get("deviceName") or val.get("systemName") or "").strip(),
        }
    s = str(val or "").strip()
    if not s:
        return {"devId": "", "mac": "", "port": None, "name": ""}
    nm = _norm_mac(s)
    return {"devId": "" if nm else s, "mac": nm, "port": None, "name": ""}


def _port_num(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        v = int(val)
        return v if 0 < v <= 64 else None
    m = re.search(r"(\d+)\s*$", str(val))
    if m:
        v = int(m.group(1))
        return v if 0 < v <= 64 else None
    return None


def _extract_uplink_hint(d: dict[str, Any]) -> dict[str, Any]:
    """Pull parent/uplink device hints from a Nebula device payload (if present)."""
    up = d.get("uplink") or d.get("uplinkDevice") or d.get("upstream") or d.get("parent")
    ep = _endpoint(up) if up else {"devId": "", "mac": "", "port": None, "name": ""}
    up_id = str(d.get("uplinkDevId") or d.get("uplinkDeviceId") or d.get("parentDevId") or d.get("upstreamDevId") or ep["devId"] or "").strip()
    up_mac = _norm_mac(d.get("uplinkMac") or d.get("parentMac") or d.get("upstreamMac")) or ep["mac"]
    up_port = _port_num(d.get("uplinkPort") or d.get("parentPort") or d.get("upstreamPort")) or ep["port"]
    local_port = _port_num(d.get("localUplinkPort") or d.get("uplinkLocalPort"))
    out: dict[str, Any] = {}
    if up_id:
        out["uplinkDevId"] = up_id
    if up_mac:
        out["uplinkMac"] = up_mac
    if up_port:
        out["uplinkPort"] = up_port
    if local_port:
        out["localPort"] = local_port
    up_name = str(d.get("uplinkName") or d.get("parentName") or ep["name"] or "").strip()
    if up_name:
        out["uplinkName"] = up_name
    return out


def _extract_lldp_links(raw: Any, local_dev_id: str) -> list[dict[str, Any]]:
    """The neighbors in the LLDP table of a switch."""
    out: list[dict[str, Any]] = []
    items = raw.get("data") if isinstance(raw, dict) and isinstance(raw.get("data"), list) else (
        raw.get("neighbors") if isinstance(raw, dict) and isinstance(raw.get("neighbors"), list) else (raw if isinstance(raw, list) else [])
    )
    for p in items:
        if not isinstance(p, dict):
            continue
        port_id = p.get("lldpRemPortId")
        ep = {"devId": "", "mac": _norm_mac(p.get("lldpRemChassisId")), "name": str(p.get("lldpRemSysName") or "").strip(),
              "port": _port_num(p.get("lldpRemPortDesc") if _norm_mac(port_id) or not port_id else port_id)}
        if not (ep["mac"] or ep["name"]):
            continue
        local_port = _port_num(p.get("lldpRemLocalPortNum"))
        out.append({
            "a": {"devId": local_dev_id, "mac": "", "port": local_port, "name": ""},
            "b": ep,
            "source": "lldp",
        })
    return out


def _infer_nebula_category(dev_type: str, model: str) -> str:
    """Map a Nebula device type/model onto a Z9 node category."""
    ty = str(dev_type or "").strip().lower()
    md = str(model or "").strip().lower()
    if ty in ("ap", "wap", "wifi", "wireless") or re.match(r"^(nwa|wax|wbe|wac|nap)", md):
        return "ap"
    if ty in ("sw", "switch") or re.match(r"^(gs|xs|xgs|xmg|mg|nsw)\d", md):
        return "switch"
    if ty in ("gw", "gateway", "fw", "firewall", "router", "scr", "mobilerouter", "mobile_router", "lte", "5g", "nr") or re.match(
        r"^(usg|atp|nsg|scr|nr|lte|fwa|vpn|zywall)", md
    ) or "flex" in md:
        return "router"
    return "unknown"


# Physical Ethernet/SFP port counts for common Zyxel Nebula gateways & routers.
_ZYXEL_PORT_TABLE: list[tuple[str, int]] = [
    (r"usg\s*-?\s*lite\s*-?\s*60\s*ax", 5),  # 1× 2.5G WAN + 4× 1G LAN
    (r"usg\s*-?\s*lite", 5),
    (r"usg\s*flex\s*50\s*ax", 5),
    (r"usg\s*flex\s*50\b", 5),
    (r"usg\s*flex\s*100\s*h\s*p", 8),
    (r"usg\s*flex\s*100\s*h", 8),
    (r"usg\s*flex\s*100\s*ax", 8),
    (r"usg\s*flex\s*100\b", 8),
    (r"usg\s*flex\s*200\s*h\s*p", 8),
    (r"usg\s*flex\s*200\s*h", 8),
    (r"usg\s*flex\s*200\b", 7),
    (r"usg\s*flex\s*500\s*h", 12),
    (r"usg\s*flex\s*500\b", 8),
    (r"usg\s*flex\s*700\s*h", 14),
    (r"usg\s*flex\s*700\b", 14),
    (r"atp\s*100", 7),
    (r"atp\s*200", 7),
    (r"atp\s*500", 8),
    (r"atp\s*700", 14),
    (r"atp\s*800", 14),
    (r"scr\s*50\s*axe", 5),
    (r"scr\s*50", 5),
    (r"scr\s*pro", 5),
    (r"usg\s*20\s*w?\s*-?\s*vpn", 6),
    (r"nr\s*7\d{3}", 1),
    (r"nr\s*5\d{3}", 2),
    (r"lte\s*3\d{3}", 4),
]


def _nebula_port_capacity(d: dict[str, Any]) -> int:
    """Best-effort physical port capacity from Nebula payload or model name."""
    for k in ("portCount", "port_count", "numberOfPorts", "ethernetPorts"):
        try:
            v = int(d.get(k) or 0)
            if 0 < v <= 64:
                return v
        except Exception:
            pass
    raw_ports = d.get("ports")
    if isinstance(raw_ports, list) and raw_ports and isinstance(raw_ports[0], dict) and len(raw_ports) <= 64:
        return len(raw_ports)
    model = str(d.get("model") or "").lower()
    if not model:
        return 0
    for pat, cnt in _ZYXEL_PORT_TABLE:
        if re.search(pat, model):
            return cnt
    # Switches: GS1920-24HP, XGS1930-28, GS1915-8EP, XS1930-12HP ...
    m = re.match(r"^(?:x?gs|xs|xmg|mg)\d*[a-z]*-(\d{1,2})", model)
    if m:
        v = int(m.group(1))
        if 0 < v <= 64:
            return v
    return 0


def _mac_int(mac: str) -> int | None:
    s = re.sub(r"[^0-9A-Fa-f]", "", mac or "")
    return int(s, 16) if len(s) == 12 else None


def _is_generic_label(label: str, node: dict[str, Any]) -> bool:
    lbl = str(label or "").strip()
    if not lbl:
        return True
    low = lbl.lower()
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", lbl) or re.fullmatch(r"([0-9a-f]{2}[:-]){5}[0-9a-f]{2}", low):
        return True
    if low.startswith(("new device", "unknown", "zyxel", "nebula device")):
        return True
    vend = str(node.get("vendor") or "").strip().lower()
    if vend and low.startswith(vend[:6]):
        return True
    # "<something> (.123)" auto-label pattern from onboarding / quick-scan
    if re.search(r"\(\.\d{1,3}\)$", lbl):
        return True
    return False


def apply_nebula_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    import_unmatched: bool = False,
) -> dict[str, Any]:
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    # Migrate any links mistakenly written to a legacy "edges" key by older builds
    legacy_edges = topo.pop("edges", None)
    if isinstance(legacy_edges, list):
        for e in legacy_edges:
            if isinstance(e, dict) and e.get("source") and e.get("target"):
                links.append({
                    "id": f"nebula-{e['source']}-{e['target']}",
                    "from": e["source"],
                    "to": e["target"],
                    "type": "ethernet",
                    "label": str(e.get("label") or "Nebula"),
                })

    by_mac: dict[str, dict[str, Any]] = {}
    mac_ints: list[tuple[int, dict[str, Any]]] = []
    by_ip: dict[str, dict[str, Any]] = {}
    by_devid: dict[str, dict[str, Any]] = {}
    by_serial: dict[str, dict[str, Any]] = {}
    by_label: dict[str, dict[str, Any]] = {}
    existing_ids: set[str] = set()
    router_nodes: list[dict[str, Any]] = []

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if nid:
            existing_ids.add(nid)
        if str(n.get("category") or "").lower() == "router":
            router_nodes.append(n)
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            nm = _norm_mac(m)
            if nm:
                by_mac[nm] = n
                mi = _mac_int(nm)
                if mi is not None:
                    mac_ints.append((mi, n))
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n
        lbl = str(n.get("label") or "").strip().lower()
        if lbl:
            by_label[lbl] = n
        neb = n.get("nebula") if isinstance(n.get("nebula"), dict) else {}
        if neb.get("devId"):
            by_devid[str(neb["devId"]).strip()] = n
        if neb.get("serial"):
            by_serial[str(neb["serial"]).strip().upper()] = n

    bound_ids: set[str] = set()
    gateway_id: str | None = None
    # Prefer the primary gateway (gw-1 / router-1 / first router) as the uplink for imports
    for pref in ("gw-1", "router-1"):
        if pref in existing_ids:
            gateway_id = pref
            break
    if gateway_id is None and router_nodes:
        gateway_id = str(router_nodes[0].get("id") or "") or None

    def _fuzzy_mac(dmac: str) -> dict[str, Any] | None:
        di = _mac_int(dmac)
        if di is None:
            return None
        best: tuple[int, dict[str, Any]] | None = None
        for mi, node in mac_ints:
            diff = abs(mi - di)  # a gateway has one address per port, next to each other
            if diff <= 8 and str(node.get("id") or "") not in bound_ids and (best is None or diff < best[0]):
                best = (diff, node)
        return best[1] if best else None

    devices = [d for d in (snap.get("devices") or []) if isinstance(d, dict)]

    dev_node: dict[str, dict[str, Any]] = {}
    mac_node: dict[str, dict[str, Any]] = {}
    name_node: dict[str, dict[str, Any]] = {}
    dev_info: dict[str, dict[str, Any]] = {}

    def _bind(target: dict[str, Any], d: dict[str, Any]) -> None:
        did = str(d.get("devId") or "").strip()
        bound_ids.add(str(target.get("id") or ""))
        key = did or (d.get("mac") or "") or str(target.get("id") or "")
        dev_node[key] = target
        dev_info[key] = d
        if d.get("mac"):
            mac_node[d["mac"]] = target
        if d.get("name"):
            name_node[str(d["name"]).strip().lower()] = target
        neb_cat = _infer_nebula_category(d.get("type") or "", d.get("model") or "")
        cur_cat = str(target.get("category") or "")
        if neb_cat != "unknown" and cur_cat != neb_cat and not target.get("confirmed"):
            if not (neb_cat == "switch" and cur_cat == "unmanaged_switch"):
                target["category"] = neb_cat
        if d.get("online") is not None:
            target["online"] = d["online"]
        if d.get("online"):
            target["lastSeen"] = now_iso
        model = str(d.get("model") or "").strip()
        vend = str(target.get("vendor") or "").strip()
        if not vend or vend.lower() in ("zyxel nebula", "zyxel", "unknown") or vend.lower().startswith("zyxel communications"):
            target["vendor"] = f"Zyxel {model}".strip() if model else "Zyxel"
        neb_name = str(d.get("name") or "").strip()
        if neb_name and neb_name.lower() != "nebula device" and not target.get("confirmed") and not target.get("labelLocked"):
            if _is_generic_label(str(target.get("label") or ""), target) or (target.get("nebula") or {}).get("nameSynced"):
                target["label"] = neb_name
        cap = _nebula_port_capacity(d)
        if cap and (not target.get("portCapacity") or target.get("portCapacitySource") == "nebula"):
            target["portCapacity"] = cap
            target["portCapacitySource"] = "nebula"
        dmac = d.get("mac") or ""
        if dmac:
            macs = list(target.get("macs") or ([target["mac"]] if target.get("mac") else []))
            if dmac not in macs:
                macs.append(dmac)
                target["macs"] = macs
            if not target.get("mac"):
                target["mac"] = dmac
        dip = str(d.get("ip") or "").strip()
        if dip and dip not in (target.get("ips") or []) and not str(dip).startswith(("0.", "127.")):
            target.setdefault("ips", []).append(dip)
        target["nebula"] = {
            "devId": did,
            "name": neb_name,
            "nameSynced": bool(neb_name and target.get("label") == neb_name),
            "model": model,
            "type": d.get("type") or "",
            "firmware": d.get("firmware") or "",
            "serial": d.get("serial") or "",
            "status": d.get("status") or "",
            "siteName": d.get("siteName") or "",
            "clients": d.get("clients"),
            "portCapacity": cap or None,
            "syncedAt": now_iso,
        }

    matched = 0
    pending = devices
    for find in (  # all the sure matches first: a device must not take the place of its neighbor
        lambda d: by_devid.get(str(d.get("devId") or "").strip()) or by_serial.get(str(d.get("serial") or "").strip().upper()) or by_mac.get(d.get("mac") or ""),
        lambda d: by_ip.get(str(d.get("ip") or "").strip()),
        lambda d: _fuzzy_mac(d.get("mac") or ""),
        lambda d: by_label.get(str(d.get("name") or "").strip().lower()) if d.get("name") != "Nebula Device" else None,
    ):
        left = []
        for d in pending:
            target = find(d)
            if target is None or str(target.get("id") or "") in bound_ids:
                left.append(d)
            else:
                _bind(target, d)
                matched += 1
        pending = left

    # Gateway heuristic: a single unmatched Nebula gateway ↔ the single unbound topology router
    pend_gw = [d for d in pending if _infer_nebula_category(d.get("type") or "", d.get("model") or "") == "router"]
    free_routers = [n for n in router_nodes if str(n.get("id") or "") not in bound_ids and not (n.get("nebula") or {}).get("devId")]
    if len(pend_gw) == 1 and free_routers:
        primary = next((n for n in free_routers if str(n.get("id") or "") == gateway_id), None) or (free_routers[0] if len(free_routers) == 1 else None)
        if primary is not None:
            _bind(primary, pend_gw[0])
            matched += 1
            pending.remove(pend_gw[0])

    imported = 0
    unmatched = 0
    for d in pending:
        if not import_unmatched:
            unmatched += 1
            continue
        did = str(d.get("devId") or "").strip()
        dmac = d.get("mac") or ""
        dip = str(d.get("ip") or "").strip()
        base_slug = re.sub(r"[^a-z0-9]+", "-", str(d.get("name") or d.get("model") or did or "device").lower()).strip("-")[:24] or "device"
        suffix = (did[-6:] if did else (dmac.replace(":", "")[-6:] if dmac else str(imported + 1))).lower()
        new_id = f"nebula-{base_slug}-{suffix}"
        counter = 1
        while new_id in existing_ids:
            counter += 1
            new_id = f"nebula-{base_slug}-{suffix}-{counter}"
        existing_ids.add(new_id)

        cat = _infer_nebula_category(d.get("type") or "", d.get("model") or "")
        site_note = f" ({d['siteName']})" if d.get("siteName") else ""
        model_note = f" {d['model']}" if d.get("model") else ""
        idx = imported
        new_node: dict[str, Any] = {
            "id": new_id,
            "label": str(d.get("name") or d.get("model") or "Nebula Device"),
            "category": cat,
            "ips": [dip] if dip else [],
            "mac": dmac,
            "macs": [dmac] if dmac else [],
            "vendor": f"Zyxel {d.get('model') or ''}".strip(),
            "online": bool(d.get("online")),
            "lastSeen": now_iso if d.get("online") else None,
            "discoveredAt": now_iso,
            "source": "nebula",
            "notes": f"Imported from Zyxel Nebula{site_note}{model_note}".strip(),
            "x": 240 + (idx % 6) * 190,
            "y": 900 + (idx // 6) * 120,
        }
        nodes.append(new_node)
        _bind(new_node, d)
        imported += 1

    topo_stats = _wire_nebula_topology(
        links, dev_node, mac_node, name_node, dev_info,
        snap.get("topologyLinks") or [], gateway_id,
    )

    unmatched_sample = [
        {"name": d.get("name") or "", "model": d.get("model") or "", "type": d.get("type") or "", "mac": d.get("mac") or "", "ip": d.get("ip") or ""}
        for d in pending[:6]
    ] if unmatched else []

    return {
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "deviceCount": snap.get("deviceCount", 0),
        "topology": topo_stats,
    }


def _is_auto_link(l: dict[str, Any]) -> bool:
    """Links Z9 created automatically (safe to replace with real Nebula topology)."""
    if l.get("confirmed") and not str(l.get("id") or "").startswith("nebula-"):
        return False
    lid = str(l.get("id") or "")
    if lid.startswith(("nebula-", "link-router-")):
        return True
    ty = str(l.get("type") or "").lower()
    if ty == "lan" and not l.get("srcPort") and not l.get("dstPort"):
        return True
    if str(l.get("label") or "") == "New?":
        return True
    return False


def _wire_nebula_topology(
    links: list[dict[str, Any]],
    dev_node: dict[str, dict[str, Any]],
    mac_node: dict[str, dict[str, Any]],
    name_node: dict[str, dict[str, Any]],
    dev_info: dict[str, dict[str, Any]],
    topo_links: list[dict[str, Any]],
    gateway_id: str | None,
) -> dict[str, Any]:
    """Build parent→child links for Nebula devices from real topology, falling back to a
    gateway → switch → AP hierarchy per site. Replaces only auto-generated links."""

    def _resolve(ep: dict[str, Any]) -> dict[str, Any] | None:
        if ep.get("devId") and ep["devId"] in dev_node:
            return dev_node[ep["devId"]]
        if ep.get("mac") and ep["mac"] in mac_node:
            return mac_node[ep["mac"]]
        nm = str(ep.get("name") or "").strip().lower()
        if nm and nm in name_node:
            return name_node[nm]
        return None

    rank = {"router": 0, "switch": 1, "unmanaged_switch": 1, "ap": 2}

    def _rank(n: dict[str, Any]) -> int:
        return rank.get(str(n.get("category") or ""), 3)

    # edges: child_id -> (parent_node, parent_port, child_port, confirmed, label)
    parent_of: dict[str, tuple[dict[str, Any], int | None, int | None, bool, str]] = {}
    source = "inferred"

    # 1. Real topology / LLDP / uplink hints
    hint_edges: list[dict[str, Any]] = list(topo_links)
    for key, d in dev_info.items():
        if d.get("uplinkDevId") or d.get("uplinkMac") or d.get("uplinkName"):
            hint_edges.append({
                "a": {"devId": d.get("uplinkDevId", ""), "mac": d.get("uplinkMac", ""), "port": d.get("uplinkPort"), "name": d.get("uplinkName", "")},
                "b": {"devId": d.get("devId", "") or key, "mac": d.get("mac", ""), "port": d.get("localPort"), "name": ""},
                "source": "uplink",
            })
    for e in hint_edges:
        na, nb = _resolve(e.get("a") or {}), _resolve(e.get("b") or {})
        if not na or not nb or na is nb:
            continue
        pa, pb = (e.get("a") or {}).get("port"), (e.get("b") or {}).get("port")
        # Parent = more "core" device (router < switch < ap); ties keep a→b orientation
        if _rank(nb) < _rank(na):
            na, nb, pa, pb = nb, na, pb, pa
        cid = str(nb.get("id") or "")
        if cid and cid not in parent_of:
            parent_of[cid] = (na, pa, pb, True, "Nebula LLDP" if e.get("source") == "lldp" else "Nebula")
            source = "api"

    # 2. Hierarchy fallback per site for anything still unparented
    by_site: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for key, d in dev_info.items():
        n = dev_node.get(key)
        if n is not None:
            by_site.setdefault(str(d.get("siteName") or ""), []).append((n, d))
    gw_node = None
    for lst in by_site.values():
        for n, _ in lst:
            if str(n.get("id") or "") == gateway_id:
                gw_node = n
    for site, lst in by_site.items():
        routers = [n for n, _ in lst if _rank(n) == 0]
        switches = [(n, d) for n, d in lst if _rank(n) == 1]
        site_gw = next((n for n in routers if str(n.get("id") or "") == gateway_id), routers[0] if routers else None)
        if site_gw is None and gw_node is not None:
            site_gw = gw_node
        poe_sw = [n for n, d in switches if re.search(r"(hp|ep|lp|mp|poe)", str(d.get("model") or "").lower())]
        ap_parent = (switches[0][0] if len(switches) == 1 else (poe_sw[0] if len(poe_sw) == 1 else None)) or site_gw
        for n, d in lst:
            cid = str(n.get("id") or "")
            if not cid or cid in parent_of:
                continue
            r = _rank(n)
            parent = None
            if r == 0:
                if site_gw is not None and n is not site_gw:
                    parent = site_gw
                elif gw_node is not None and n is not gw_node:
                    parent = gw_node  # remote site gateway → primary gateway
            elif r == 1:
                parent = site_gw
            else:
                parent = ap_parent
            if parent is not None and parent is not n:
                parent_of[cid] = (parent, None, None, False, "Nebula (inferred)")

    # 3. Apply: replace auto links touching each child, add the real parent link
    created = 0
    replaced = 0
    for cid, (parent, pport, cport, confirmed, label) in parent_of.items():
        pid = str(parent.get("id") or "")
        if not pid:
            continue
        # Keep any user-confirmed infrastructure uplink for this child untouched
        keep = []
        removed_here = 0
        for l in links:
            touches = l.get("from") == cid or l.get("to") == cid
            if touches and _is_auto_link(l):
                other = l.get("to") if l.get("from") == cid else l.get("from")
                if other != pid or str(l.get("id") or "").startswith(("nebula-", "link-router-")) or str(l.get("type") or "") == "lan":
                    removed_here += 1
                    continue
            keep.append(l)
        if removed_here:
            links[:] = keep
            replaced += removed_here
        if any((l.get("from") == pid and l.get("to") == cid) or (l.get("from") == cid and l.get("to") == pid) for l in links):
            continue
        child_cat = ""
        for n_key, n_val in dev_node.items():
            if str(n_val.get("id") or "") == cid:
                child_cat = str(n_val.get("category") or "")
                d = dev_info.get(n_key) or {}
                break
        else:
            d = {}
        parent_model = ""
        for n_key, n_val in dev_node.items():
            if n_val is parent:
                parent_model = str((dev_info.get(n_key) or {}).get("model") or "").lower()
                break
        ltype = "poe" if child_cat == "ap" and re.search(r"(hp|ep|lp|mp|poe)", parent_model) else "ethernet"
        if _infer_nebula_category("", parent_model) == "router" and _infer_nebula_category(d.get("type") or "", d.get("model") or "") == "router" and str(parent.get("id")) != cid:
            if str(d.get("siteName") or "") and parent_model:
                ltype = "s2s-vpn"
        nl: dict[str, Any] = {
            "id": f"nebula-{pid}-{cid}",
            "from": pid,
            "to": cid,
            "type": ltype,
            "label": label + (f" · port {pport}" if pport else ""),
            "confirmed": bool(confirmed),
            "source": "nebula",
        }
        if pport:
            nl["srcPort"] = pport
        if cport:
            nl["dstPort"] = cport
        links.append(nl)
        created += 1
    return {"source": source if parent_of else "none", "links": created, "replaced": replaced}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in lannoc_client_sync.py.

def _route_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    inc = body["nebula"] if isinstance(body.get("nebula"), dict) else body
    req.send(200, client_state(req, "nebula")["client"].fetch_snapshot(
        api_key_override=str(inc.get("apiKey") or ""),
        org_id_override=str(inc.get("orgId") or ""),
        site_id_override=str(inc.get("siteId") or ""),
    ))


def status_fields(s: dict[str, Any]) -> dict[str, Any]:
    return {"deviceCount": int(s.get("deviceCount") or 0)}


def _route_sync(req: Any) -> None:
    sync_one(req, "nebula", apply_nebula_snapshot, not_configured=not_set_up(SERVICE), status=status_fields,
             extra=lambda res: {"topologyResult": res.get("topology") or {}}, with_host=False)


ROUTES = [
    ("POST", "/api/nebula/test", _route_test, None),
    ("POST", "/api/nebula/sync", _route_sync, None),
]
