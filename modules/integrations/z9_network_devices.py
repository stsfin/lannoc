"""Z9 Control Center: the network device list of the Hardware settings page (/api/network-devices/*).

One list for routers, modems, gateways, firewalls and switches of every supported brand. Each row is one device with its
type, address and sign-in; the type says what Z9 reads from it ("covers"). Test reads a device without touching the map,
Sync reads it and merges what the type offers into the map.

Where the devices are saved: the first active device of a kind stays in the settings section the rest of Z9 already reads
(its "home": asus, routerFirewall, fiberOnt, sagemcom, and the lists of routeros, swos and aruba), so the scan, the live
figures and the Stats cards keep working and older versions can read the settings. Further devices of a kind that has room
for one, and paused devices, are in settings["networkDevices"]. When a home becomes free, the next active device of that kind
moves in.

Sign-in and the admin check of the POST routes run in serve_map before the router.
"""
from __future__ import annotations

import datetime
import re
import secrets
import threading
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import z9_asus_sync as _home_router
from aruba_central_client import ArubaCentralClient, ArubaCentralConfig, DEFAULT_CENTRAL_BASE, apply_aruba_central_snapshot
from aruba_client import ArubaClient, ArubaConfig, apply_aruba_snapshot
from asus_client import AsusClient, AsusConfig
from fiber_ont_client import SUPPORTED_MODELS, probe_fiber_ont, probe_zyxel_dal
from z9_client_sync import problem, read_all
from z9_common import SECRET_MASK, KeyedError, read_json, write_json, url_host, ipv6_literal
from z9_device_history import address_changes
from z9_moved_device import change_address, moved_devices
from z9_alt_router import as_snapshot, fetch_alt_router_sync
from z9_unifi import API_KEY_USER
from nebula_client import DEFAULT_NEBULA_BASE, NebulaClient, NebulaConfig, apply_nebula_snapshot
from nokia_client import NokiaConfig, NokiaSwitchClient, apply_nokia_snapshot
from router_fw_client import fetch_fw_status
from routeros_client import RouterOsClient, RouterOsConfig, apply_routeros_snapshot
from sagemcom_client import SagemcomClient, SagemcomConfig, apply_sagemcom_snapshot
from swos_client import SwosClient, SwosConfig, apply_swos_snapshot

MAX_EXTRA = 64

# type: (name, home, covers, usual port, HTTPS)
TYPES: dict[str, tuple[str, str, tuple[str, ...], int, bool]] = {
    "asus": ("ASUS (ASUSWRT / AiMesh)", "asus", ("clients", "wifi", "live"), 8443, True),
    "unifi": ("Ubiquiti UniFi", "asus", ("clients",), 443, True),
    "omada": ("TP-Link Omada", "asus", ("clients",), 8043, True),
    "fritzbox": ("AVM FRITZ!Box", "asus", ("clients",), 443, True),
    "opnsense": ("OPNsense", "asus", ("clients",), 443, True),
    "openwrt": ("OpenWrt", "fw", ("status", "clients"), 443, True),
    "pfsense": ("pfSense", "fw", ("status", "clients"), 443, True),
    "vyos": ("VyOS", "fw", ("status", "clients"), 443, True),
    "sagemcom": ("Sagemcom", "sagemcom", ("modem", "clients"), 80, False),
    "routeros": ("MikroTik RouterOS", "routeros", ("ports",), 443, True),
    "swos": ("MikroTik SwOS", "swos", ("ports",), 80, False),
    "aruba": ("HP Aruba (ArubaOS-Switch)", "aruba", ("ports",), 443, True),
    "nokia": ("Nokia (SR Linux / NSP / SR OS)", "nokia", ("ports",), 443, True),
    "nebula": ("Zyxel Nebula Cloud", "nebula", ("ports", "clients"), 443, True),
    "zyxel": ("Zyxel (Local Switch / AP)", "zyxel", ("ports",), 443, True),
    "aruba_central": ("HPE Aruba Central Cloud", "aruba_central", ("ports", "clients"), 443, True),
}
_GATEWAY_COVERS = {"google_wifi": ("status",), "airlink_os": ("status",), "tplink_deco": ("status", "clients"), "huawei_hilink": ("status", "clients"),
                   "huawei_k572": ("status", "clients"), "zyxel_ee3110": ("status", "clients"), **{k: ("modem", "clients") for k in ("inteno_eg300ac", "inteno_eg400ac", "inteno_fg101")}}
for _k, _label in SUPPORTED_MODELS.items():
    TYPES["gateway_auto" if _k == "auto" else _k] = (_label, "fiber", _GATEWAY_COVERS.get(_k, ("modem",)), 80, False)

_LISTS = {"routeros": "devices", "swos": "switches", "aruba": "switches"}
_SECTIONS = {
    "asus": "asus", "fw": "routerFirewall", "fiber": "fiberOnt", "sagemcom": "sagemcom",
    "nokia": "nokia", "nebula": "nebula", "zyxel": "zyxel", "aruba_central": "arubaCentral",
}
_SCAN_HOMES = ("fw", "fiber", "nokia", "zyxel", "nebula", "aruba_central")  # read by sync_extras(); the scan reads the other homes by itself
_FIREWALLS = ("openwrt", "pfsense", "vyos", "opnsense")
_FIELDS = ("name", "host", "port", "https", "verifySsl", "user", "password")

class DeviceError(ValueError):
    """Something in the form is wrong; error_key names the translated message."""

    def __init__(self, message: str, error_key: str) -> None:
        super().__init__(message)
        self.error_key = error_key


_status: dict[str, dict[str, Any]] = {}  # row id -> how the last sync went
_status_lock = threading.Lock()
_status_file: Callable[[], Path] | None = None  # beside the settings that hold the devices


def keep_status_in(path: Callable[[], Path]) -> None:
    """Where the last sync of each device is kept, so that a restart does not forget it."""
    global _status_file
    _status_file = path


def _statuses() -> dict[str, dict[str, Any]]:
    """Call it with the lock."""
    if _status_file is None:
        return _status
    return {k: v for k, v in read_json(_status_file(), {}, dict).items() if isinstance(v, dict)}


def _keep(rows: dict[str, dict[str, Any]]) -> None:
    if _status_file is not None:
        try:
            write_json(_status_file(), rows)
        except (OSError, KeyedError) as exc:  # the sync itself went well
            print(f"[network devices] the last sync could not be saved: {exc}", flush=True)


def _forget(*rids: str) -> None:
    with _status_lock:
        rows = _statuses()
        if [1 for rid in rids if rows.pop(rid, None)]:
            _keep(rows)


def _section(settings: dict[str, Any], key: str) -> dict[str, Any]:
    sec = settings.get(key)
    return dict(sec) if isinstance(sec, dict) else {}


def _row(rid: str, rtype: str, src: dict[str, Any], enabled: bool, **over: Any) -> dict[str, Any]:
    _, _, _, port, https = TYPES[rtype]
    return {
        "id": rid, "type": rtype, "enabled": enabled,
        "name": str(src.get("name") or ""), "host": str(src.get("host") or ""), "port": int(src.get("port") or port),
        "https": bool(src.get("https", https)), "verifySsl": bool(src.get("verifySsl", False)),
        "user": str(src.get("user") or ""), "password": str(src.get("password") or ""),
        "mode": str(src.get("mode") or "rest"), "encryption": str(src.get("encryption") or "auto"),
        "snmpCommunity": str(src.get("snmpCommunity") or "public"), "site": str(src.get("site") or "default"),
        "autoRoam": bool(src.get("autoRoam", True)),
        "timetra": bool(src.get("timetra", True)),
        "autoSyncOnScan": bool(src.get("autoSyncOnScan", True)),
        "clientSecret": str(src.get("clientSecret") or ""),
        "refreshToken": str(src.get("refreshToken") or ""),
        **over,
    }


def _cloud_host(url: Any, default: str) -> str:
    return urllib.parse.urlsplit(str(url or "") or default).hostname or ""


def _cloud_url(row: dict[str, Any], default: str) -> str:
    """The list keeps the host name of a cloud service; its address has a path as well."""
    d = urllib.parse.urlsplit(default)
    return default if row["host"] in ("", d.hostname) else f"https://{row['host']}{d.path}"


# --- where the devices are saved --------------------------------------------------------------------------------------

def _home_row(settings: dict[str, Any], home: str, runtime: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The device in a home that holds one, or None. runtime gives the clients set up through environment variables."""
    sec = _section(settings, _SECTIONS[home])
    if home == "asus":
        client = (runtime or {}).get("asus")
        if "host" not in sec and client and client.is_configured:
            c = client.cfg
            sec = {**sec, "host": c.host, "port": c.port, "https": c.https, "verifySsl": c.verify_ssl, "user": c.user, "password": c.password, "autoRoam": c.auto_roam}
        return _row("asus:main", _home_router.router_type({"asus": sec}) if sec.get("routerType") != "pfsense" else "opnsense", sec, True) if sec.get("host") else None
    if home == "sagemcom":
        client = (runtime or {}).get("sagemcom")
        if "host" not in sec and client and client.cfg.enabled:
            c = client.cfg
            sec = {"enabled": True, "host": c.host, "port": c.port, "https": c.https, "verifySsl": c.verify_ssl, "user": c.user, "password": c.password, "encryption": c.encryption}
        return _row("sagemcom:main", "sagemcom", sec, bool(sec.get("enabled"))) if sec.get("host") and (sec.get("enabled") or sec.get("password")) else None
    if home == "fw":
        if not sec.get("host"):
            return None
        rtype = str(sec.get("platform") or "openwrt")
        if rtype not in _FIREWALLS:
            rtype = "openwrt"
        router = _section(settings, "asus")
        if rtype == "opnsense" and router.get("routerType") in ("opnsense", "pfsense") and router.get("host") == sec["host"]:
            return None  # the same OPNsense, shown once
        return _row("fw:main", rtype, sec, bool(sec.get("enabled")), user=str(sec.get("username") or ""), password=str(sec.get("secret") or sec.get("password") or ""))
    if home == "nokia":
        if not sec.get("host"):
            return None
        return _row("nokia:main", "nokia", sec, bool(sec.get("enabled")), user=str(sec.get("username") or sec.get("user") or ""), mode=str(sec.get("mode") or "nsp"), snmpCommunity=str(sec.get("community") or sec.get("snmpCommunity") or "public"), timetra=bool(sec.get("timetra", True)), autoSyncOnScan=bool(sec.get("autoSyncOnScan", True)))
    if home == "nebula":
        if not (sec.get("apiKey") or sec.get("orgId") or sec.get("baseUrl")):
            return None
        return _row("nebula:main", "nebula", sec, bool(sec.get("enabled")), host=_cloud_host(sec.get("baseUrl"), DEFAULT_NEBULA_BASE), user=str(sec.get("orgId") or ""), password=str(sec.get("apiKey") or ""), site=str(sec.get("siteId") or ""), autoSyncOnScan=bool(sec.get("autoSyncOnScan", True)))
    if home == "zyxel":
        if not sec.get("host"):
            return None
        return _row("zyxel:main", "zyxel", sec, bool(sec.get("enabled")), user=str(sec.get("user") or "admin"))
    if home == "aruba_central":
        if not (sec.get("accessToken") or sec.get("baseUrl") or sec.get("clientId")):
            return None
        return _row("aruba_central:main", "aruba_central", sec, bool(sec.get("enabled")), host=_cloud_host(sec.get("baseUrl"), DEFAULT_CENTRAL_BASE), user=str(sec.get("clientId") or ""), password=str(sec.get("accessToken") or ""), clientSecret=str(sec.get("clientSecret") or ""), refreshToken=str(sec.get("refreshToken") or ""), autoSyncOnScan=bool(sec.get("autoSyncOnScan", True)))
    if not sec.get("host"):
        return None
    model = str(sec.get("model") or "auto")
    return _row("fiber:main", "gateway_auto" if model not in SUPPORTED_MODELS or model == "auto" else model, sec, bool(sec.get("enabled")), user=str(sec.get("user") or "admin"))


def _put_home(settings: dict[str, Any], home: str, row: dict[str, Any] | None) -> None:
    sec = _section(settings, _SECTIONS[home])
    if row is None:
        sec.update({"enabled": False, "host": "", "password": "", "name": ""})
        if home == "fw":
            sec["secret"] = ""
        elif home == "nebula":
            sec.update({"apiKey": "", "orgId": "", "siteId": "", "baseUrl": ""})
        elif home == "aruba_central":
            sec.update({"accessToken": "", "clientId": "", "clientSecret": "", "refreshToken": "", "baseUrl": ""})
        settings[_SECTIONS[home]] = sec
        return
    sec.update({k: row[k] for k in _FIELDS})
    sec["enabled"] = True
    if home == "asus":
        sec.update({"routerType": row["type"], "autoRoam": row["autoRoam"], "site": row.get("site") or "default"})
        fw = _section(settings, "routerFirewall")
        if row["type"] == "opnsense" and (not fw.get("host") or fw.get("platform") == "opnsense"):
            _put_home(settings, "fw", row)  # its version, gateways and updates on the Stats card come from here
    elif home == "fw":
        sec.update({"platform": row["type"], "username": row["user"], "secret": row["password"]})
        sec.pop("password", None)
        sec.pop("user", None)
    elif home == "fiber":
        sec.update({"model": "auto" if row["type"] == "gateway_auto" else row["type"], "snmpCommunity": row["snmpCommunity"], "user": row["user"] or "admin"})
    elif home == "nokia":
        sec.update({"username": row["user"], "mode": row.get("mode") or "nsp", "community": row.get("snmpCommunity") or "public", "timetra": bool(row.get("timetra", True)), "autoSyncOnScan": bool(row.get("autoSyncOnScan", True))})
    elif home == "nebula":
        sec.update({"baseUrl": _cloud_url(row, DEFAULT_NEBULA_BASE), "orgId": row["user"], "apiKey": row["password"], "siteId": row.get("site") or "", "autoSyncOnScan": bool(row.get("autoSyncOnScan", True))})
    elif home == "zyxel":
        sec.update({"user": row["user"] or "admin"})
    elif home == "aruba_central":
        sec.update({"baseUrl": _cloud_url(row, DEFAULT_CENTRAL_BASE), "clientId": row["user"], "accessToken": row["password"], "clientSecret": row.get("clientSecret") or "", "refreshToken": row.get("refreshToken") or "", "autoSyncOnScan": bool(row.get("autoSyncOnScan", True))})
    else:
        sec.update({"encryption": row["encryption"], "autoSyncOnScan": True})
    settings[_SECTIONS[home]] = sec


def _extras(settings: dict[str, Any]) -> list[dict[str, Any]]:
    raw = settings.get("networkDevices")
    return [_row(f"x:{d.get('id')}", str(d["type"]), d, bool(d.get("enabled"))) for d in (raw if isinstance(raw, list) else [])
            if isinstance(d, dict) and d.get("type") in TYPES and d.get("id")]


def _put_extras(settings: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    settings["networkDevices"] = [{**r, "id": r["id"].split(":", 1)[1]} for r in rows]


def devices(settings: dict[str, Any], runtime: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every saved network device, passwords included (public() leaves them out)."""
    rows = [r for r in (_home_row(settings, h, runtime) for h in _SECTIONS) if r]
    for home, key in _LISTS.items():
        sec = _section(settings, home)
        if home == "swos" and key not in sec:
            env = _env_switch(runtime)
            sec = {"enabled": True, key: [env]} if env else sec
        rows += [_row(f"{home}:{d.get('id')}", home, d, bool(sec.get("enabled"))) for d in sec.get(key) or [] if isinstance(d, dict) and d.get("host")]
    return rows + _extras(settings)


def _env_switch(runtime: dict[str, Any] | None) -> dict[str, Any] | None:
    client = (runtime or {}).get("swos")
    if not client or not client.cfg.enabled or not client.is_configured:
        return None
    c = client.cfg
    return {"id": "swos-1", "name": "", "host": c.host, "port": c.port, "user": c.user, "password": c.password}


def _adopt_env(settings: dict[str, Any], runtime: dict[str, Any]) -> None:
    """Before a change: saves the devices that only the environment variables know, so that the change does not lose them."""
    for home in ("asus", "sagemcom"):
        if "host" not in _section(settings, _SECTIONS[home]):
            row = _home_row(settings, home, runtime)
            if row:
                _put_home(settings, home, row)
    if "switches" not in _section(settings, "swos"):
        env = _env_switch(runtime)
        if env:
            settings["swos"] = {"autoSyncOnScan": True, **_section(settings, "swos"), "enabled": True, "switches": [env]}


def _remove(settings: dict[str, Any], rid: str) -> None:
    home, _, did = rid.partition(":")
    if home == "x":
        _put_extras(settings, [r for r in _extras(settings) if r["id"] != rid])
    elif home in _LISTS:
        sec = _section(settings, home)
        sec[_LISTS[home]] = [d for d in sec.get(_LISTS[home]) or [] if isinstance(d, dict) and str(d.get("id")) != did]
        settings[home] = sec
    elif home in _SECTIONS:
        if home == "asus" and _section(settings, "asus").get("routerType") == "opnsense" and _home_row(settings, "fw") is None:
            _put_home(settings, "fw", None)  # the copy _put_home() made
        _put_home(settings, home, None)


def _place(settings: dict[str, Any], row: dict[str, Any]) -> str:
    """Saves a device where it belongs and returns its row id."""
    home = TYPES[row["type"]][1]
    if row["enabled"] and home in _LISTS:
        sec, key = _section(settings, home), _LISTS[home]
        items = [d for d in sec.get(key) or [] if isinstance(d, dict)]
        if items and not sec.get("enabled"):  # the others were off with their section: they stay off
            _put_extras(settings, _extras(settings) + [_row(f"x:{secrets.token_hex(5)}", home, d, False) for d in items])
            items = []
        did = secrets.token_hex(5)
        items.append({"id": did, **{k: row[k] for k in _FIELDS}, "mode": row["mode"], "user": row["user"] or "admin"})
        sec.update({key: items, "enabled": True, "autoSyncOnScan": True})  # the list has no switch for it: pausing a device is the way
        settings[home] = sec
        return f"{home}:{did}"
    if row["enabled"] and home in _SECTIONS:
        taken = _home_row(settings, home)
        if taken is None or not taken["enabled"]:
            if taken is not None:
                _put_extras(settings, _extras(settings) + [{**taken, "id": f"x:{secrets.token_hex(5)}"}])
            _put_home(settings, home, row)
            return f"{home}:main"
    extras = _extras(settings)
    if len(extras) >= MAX_EXTRA:
        raise ValueError(f"Too many network devices (limit {MAX_EXTRA}).")
    rid = f"x:{secrets.token_hex(5)}"
    _put_extras(settings, extras + [{**row, "id": rid}])
    return rid


def _fill_homes(settings: dict[str, Any]) -> None:
    """Moves the next active device of a kind into its free home, so the scan and the live figures use it."""
    for home in _SECTIONS:
        if _home_row(settings, home) is None:
            nxt = next((r for r in _extras(settings) if r["enabled"] and TYPES[r["type"]][1] == home), None)
            if nxt:
                _remove(settings, nxt["id"])
                _put_home(settings, home, nxt)


# --- what the operator typed ------------------------------------------------------------------------------------------

def _clean(body: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
    """The device from the form over the saved one; raises ValueError with what is wrong."""
    rtype = str(body.get("type") or (old or {}).get("type") or "")
    if rtype not in TYPES:
        raise ValueError(f"Unknown device type: {rtype or '-'}")
    _, _, _, port, https = TYPES[rtype]
    row = dict(old) if old else _row("", rtype, {}, True)
    if old and old["type"] != rtype:
        row.update({"port": port, "https": https})
    row["type"] = rtype
    for k in ("https", "verifySsl", "enabled", "autoRoam", "timetra", "autoSyncOnScan"):
        if k in body:
            row[k] = bool(body[k])
    for k, limit in (("name", 80), ("user", 200), ("mode", 10), ("encryption", 10), ("snmpCommunity", 64), ("site", 64)):
        if k in body and body[k] != SECRET_MASK:
            row[k] = str(body[k] or "").strip()[:limit]
    row["site"] = row["site"] or "default"
    if rtype == "nebula" and row["site"] == "default":
        row["site"] = ""  # all sites
    if rtype == "nokia" and row["mode"] not in ("nsp", "srlinux", "sros"):
        row["mode"] = "nsp"
    if rtype == "unifi" and "user" in body and not row["user"]:
        row["user"] = API_KEY_USER  # the password is an API key
    host = str(body["host"] if "host" in body else row["host"]).strip().rstrip("/")
    if not host and rtype in ("nebula", "aruba_central"):
        host = _cloud_host("", DEFAULT_NEBULA_BASE if rtype == "nebula" else DEFAULT_CENTRAL_BASE)
    if "://" in host:
        u = urllib.parse.urlsplit(host)
        host, row["https"] = u.hostname or "", u.scheme == "https"
        if u.port:
            body = {**body, "port": u.port}
    host = ipv6_literal(host) or host
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,252})|[0-9A-Fa-f:.]{2,45}", host):
        raise DeviceError("Enter the device's host name or IP address.", "hwErrHost")
    row["host"] = host
    if body.get("port") not in (None, ""):
        try:
            p = int(body["port"])
        except (TypeError, ValueError):
            p = 0
        if not 1 <= p <= 65535:
            raise DeviceError("The port must be a number from 1 to 65535.", "hwErrPort")
        row["port"] = p
    if body.get("clearPassword") is True:
        row["password"] = ""
        row["clientSecret"] = ""
        row["refreshToken"] = ""
    else:
        if str(body.get("password") or ""):
            row["password"] = str(body["password"])
        for sk in ("clientSecret", "refreshToken"):
            if str(body.get(sk) or "") and str(body.get(sk)) != SECRET_MASK:
                row[sk] = str(body[sk]).strip()[:256]
    return row


# --- reading a device -------------------------------------------------------------------------------------------------

def _router_cfg(row: dict[str, Any]) -> AsusConfig:
    return AsusConfig(host=row["host"], https=row["https"], port=row["port"], verify_ssl=row["verifySsl"], user=row["user"] or "admin",
                      password=row["password"], auto_roam=row["autoRoam"])


def _read(row: dict[str, Any]) -> dict[str, Any]:
    """The device's own answer; raises RuntimeError with the reason when it does not give one."""
    rtype, home = row["type"], TYPES[row["type"]][1]
    user = row["user"] or "admin"
    if rtype == "asus":
        return AsusClient(_router_cfg(row)).test_connection()
    if home == "asus":
        res = fetch_alt_router_sync(rtype, row["host"], row["port"], row["https"], row["verifySsl"], user, row["password"], site=row.get("site") or "default")
    elif home == "fw":
        res = fetch_fw_status({"routerFirewall": {"enabled": True, "platform": rtype, "host": row["host"], "port": row["port"], "https": row["https"],
                                                  "username": row["user"], "secret": row["password"], "verifySsl": row["verifySsl"]}})
    elif home == "fiber":
        res = probe_fiber_ont({"model": "auto" if rtype == "gateway_auto" else rtype, "host": row["host"], "port": row["port"], "https": row["https"],
                               "user": user, "password": row["password"], "snmpCommunity": row["snmpCommunity"]})
    elif home == "sagemcom":
        res = SagemcomClient(SagemcomConfig(enabled=True, host=row["host"], port=row["port"], https=row["https"], user=user, password=row["password"],
                                            verify_ssl=row["verifySsl"], encryption=row["encryption"])).fetch_snapshot()
    elif home == "routeros":
        res = RouterOsClient(RouterOsConfig()).fetch_snapshot(host=row["host"], port=row["port"], mode=row["mode"], https=row["https"],
                                                              verify_ssl=row["verifySsl"], user=user, password=row["password"])
    elif home == "swos":
        res = SwosClient(SwosConfig()).fetch_snapshot(host_override=row["host"], port_override=row["port"], user_override=user, password_override=row["password"])
    elif home == "nokia":
        res = NokiaSwitchClient(NokiaConfig(
            enabled=True, mode=row.get("mode") or "nsp", host=row["host"], port=row["port"], https=row["https"],
            verify_ssl=row["verifySsl"], username=row["user"], password=row["password"], community=row.get("snmpCommunity") or "public",
            timetra=bool(row.get("timetra", True)),
        )).fetch_snapshot()
    elif home == "nebula":
        res = NebulaClient(NebulaConfig(
            enabled=True, base_url=_cloud_url(row, DEFAULT_NEBULA_BASE), org_id=row["user"], api_key=row["password"], site_id=row.get("site") or "",
        )).fetch_snapshot()
    elif home == "zyxel":
        scheme = "https" if row["https"] else "http"
        res = probe_zyxel_dal(f"{scheme}://{url_host(row['host'])}:{row['port']}", row["host"], user, row["password"])
    elif home == "aruba_central":
        res = ArubaCentralClient(ArubaCentralConfig(
            enabled=True, base_url=_cloud_url(row, DEFAULT_CENTRAL_BASE), client_id=row["user"], access_token=row["password"],
            client_secret=str(row.get("clientSecret") or ""), refresh_token=str(row.get("refreshToken") or ""),
        )).fetch_snapshot()
    else:
        res = ArubaClient(ArubaConfig()).fetch_snapshot(host=row["host"], port=row["port"], https=row["https"], verify_ssl=row["verifySsl"],
                                                        user=user, password=row["password"])
    if res.get("ok") is False:
        raise RuntimeError(str(res.get("error") or "No answer"))
    return res


def _summary(row: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    """What the list shows about a device, from the different answers of the brands."""
    first = lambda *keys: next((res[k] for k in keys if res.get(k) not in (None, "")), "")
    out = {"model": str(first("identity", "name", "hostname", "model", "board")), "version": str(first("version", "firmware", "fwver", "firmwareVersion"))}
    board = str(first("board", "model"))
    if board and board != out["model"]:
        out["model"] = f"{out['model']} ({board})"
    if isinstance(res.get("clients"), list):
        out["clients"] = len(res["clients"])
    elif isinstance(res.get("clients"), dict):  # an ASUS router read for the map
        out.update({"model": res["router"]["model"], "version": res["router"]["fwver"], "clients": sum(1 for c in res["clients"].values() if c.get("online"))})
    for up, total in (("upCount", "portCount"), ("portsUp", "portsTotal")):
        if res.get(total):
            out.update({"portsUp": int(res.get(up) or 0), "ports": int(res[total])})
    if res.get("rxDbm") is not None:
        out["rxDbm"] = res["rxDbm"]
    if res.get("dsCount"):
        out["channels"] = f"{res['dsCount']}/{res.get('usCount') or 0}"
    if not out["model"]:
        out["model"] = TYPES[row["type"]][0]
    return out


def _merge(row: dict[str, Any], res: dict[str, Any], topo: dict[str, Any], now_iso: str, rt: dict[str, Any], import_unmatched: bool = False) -> dict[str, Any]:
    """Merges a device's answer into the map: {"matched", "imported", "unmatched", "ids"}. Status-only types change nothing."""
    home = TYPES[row["type"]][1]
    if home == "asus" or row["type"] == "opnsense":
        ids: set[str] = set()
        snap = res if row["type"] == "asus" else as_snapshot(row["type"], res, now_iso)
        out = rt["apply"](topo, snap, now_iso, seen_ids=ids, main=False)
        return {"matched": out["matchedClients"], "ids": ids, "newMacs": out["newMacs"]}
    if home in ("fw", "fiber") and isinstance(res.get("clients"), list) and res["clients"] and rt and rt.get("apply"):
        ids = set()
        snap = as_snapshot(row["type"], res, now_iso)
        out = rt["apply"](topo, snap, now_iso, seen_ids=ids, main=False)
        return {"matched": out["matchedClients"], "ids": ids, "newMacs": out["newMacs"]}
    if home == "nokia":
        return apply_nokia_snapshot(topo, res, now_iso)
    if home == "nebula":
        return apply_nebula_snapshot(topo, res, now_iso, import_unmatched=import_unmatched)
    if home == "aruba_central":
        return apply_aruba_central_snapshot(topo, res, now_iso, import_unmatched=import_unmatched)
    apply = {"sagemcom": apply_sagemcom_snapshot, "routeros": apply_routeros_snapshot, "swos": apply_swos_snapshot, "aruba": apply_aruba_snapshot}.get(home)
    merged = apply(topo, res, now_iso, host=row["host"], import_unmatched=import_unmatched) if apply else {}
    if home == "sagemcom" and isinstance(res.get("clients"), list) and res["clients"] and rt and rt.get("apply"):
        ids = set()
        out = rt["apply"](topo, as_snapshot("sagemcom", res, now_iso), now_iso, seen_ids=ids, main=False)
        merged = {**merged, "matchedClients": out["matchedClients"], "ids": ids, "newMacs": out["newMacs"]}
    return merged


def _read_for_map(row: dict[str, Any], by_user: bool = False) -> dict[str, Any]:
    if row["type"] == "asus":
        client = AsusClient(_router_cfg(row))
        if by_user:
            client.forget_refusal()  # the scan does not repeat a password that the router refused
        return client.fetch_snapshot()
    return _read(row)


def follow_moves(settings: dict[str, Any], moves: list[dict[str, Any]], apply: Any, log: Any) -> list[str]:
    """The devices in the list that got a new address, by the MAC address on the map: when a device lets us sign in there, its
    entry gets that address. A MAC address can be forged, so this is done only where the sign-in does not hand over the password:
    SwOS (digest), or HTTPS with a checked certificate. The page asks about the others (z9-moved-device.js)."""
    done = []
    for move in moves:
        for row in devices(settings):
            if not row["enabled"] or row["host"] != move["from"] or not (row["type"] == "swos" or row["https"] and row["verifySsl"]):
                continue
            try:
                _read({**row, "host": move["to"]})
            except Exception as exc:
                log(f"{row['name'] or row['host']}: seen at {move['to']}, but it does not answer there: {exc}")
                continue

            def change(s: dict[str, Any], rid: str = row["id"], old: str = move["from"], new: str = move["to"]) -> bool:
                home, _, did = rid.partition(":")
                saved = s.get("networkDevices") if home == "x" else (s.get(home) or {}).get(_LISTS[home]) if home in _LISTS else None
                entry = next((d for d in saved or [] if isinstance(d, dict) and str(d.get("id")) == did), None) if home not in _SECTIONS else s.get(_SECTIONS[home])
                return bool(change_address({"entry": entry}, old, new)) if entry else False  # in place: the entry keeps its id

            if apply(change):
                log(f"{row['name'] or row['host']}: moved from {move['from']} to {move['to']}")
                done.append(row["id"])
    return done


def _said(error: Any) -> dict[str, Any]:
    """An error for the list: its text, and the key and values of the translated one."""
    out = problem(error) if isinstance(error, Exception) else {"error": str(error)}
    return {"error": out["error"], "errorKey": out.get("error_key") or "", "errorParams": out.get("error_params") or {}}


def _remember(rid: str, ok: bool, error: Any = "", summary: dict[str, Any] | None = None) -> None:
    with _status_lock:
        rows = _statuses()
        old = rows.get(rid) or {}
        rows[rid] = {"ok": ok, **_said(error), "at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                        "summary": summary if summary is not None else old.get("summary") or {}}
        _keep(rows)


def sync_extras(settings: dict[str, Any], topo: dict[str, Any], now_iso: str, rt: dict[str, Any], log: Any, new_macs: list[dict[str, Any]] | None = None) -> set[str]:
    """For the scan: the active devices that nothing else reads there, side by side. Returns the ids of the map devices they
    have seen, and adds the clients nobody knows to new_macs."""
    with _status_lock:
        refused = {rid for rid, st in _statuses().items() if st.get("errorKey") == "vndErrLogin" or re.search(r"\b401\b", str(st.get("error")))}
    rows = _extras(settings) + [r for r in (_home_row(settings, h) for h in _SCAN_HOMES) if r]
    # many gateways lock their sign-in after a few wrong passwords: one that said no waits for Sync or a new password
    rows = [r for r in rows if r["enabled"] and r.get("autoSyncOnScan", True) is not False and not (r["id"] in refused and TYPES[r["type"]][1] in _SCAN_HOMES)]
    seen: set[str] = set()
    for row, res, fault in read_all(rows, _read_for_map):
        try:
            if fault:
                raise fault
            out = _merge(row, res, topo, now_iso, rt)
            seen |= set(out.get("ids") or ())
            if new_macs is not None:
                known = {d.get("mac") for d in new_macs}
                new_macs += [d for d in out.get("newMacs") or [] if d["mac"] not in known]
            _remember(row["id"], True, summary=_summary(row, res))
        except Exception as exc:
            _remember(row["id"], False, exc)
            log(f"{row['name'] or row['host']}: skipped in the scan: {exc}")
    return seen


def scan_told(topo: dict[str, Any], now_iso: str, rt: dict[str, Any], new_macs: list[dict[str, Any]], seen: set[str]) -> Callable[..., None]:
    """For the scan: keeps how each device answered that it reads by itself, and puts the clients of the modem on the map."""
    def told(home: str, device: dict[str, Any] | None, answer: Any, fault: Exception | None) -> None:
        if home not in _LISTS and home not in _SECTIONS:
            return  # iLO and SNMP are not in the list
        rid = f"{home}:{device['id']}" if device else f"{home}:main"
        if fault:
            _remember(rid, False, fault)
            return
        if home == "sagemcom" and answer.get("clients"):
            out = rt["apply"](topo, as_snapshot("sagemcom", answer, now_iso), now_iso, seen_ids=seen, main=False)
            known = {d.get("mac") for d in new_macs}
            new_macs.extend([d for d in out.get("newMacs") or [] if d["mac"] not in known])
        _remember(rid, True, summary=_summary({"type": home}, answer))
    return told


# --- routes -----------------------------------------------------------------------------------------------------------

def _runtime(req: Any) -> dict[str, Any]:
    clients = req.service("network_clients")
    return {"asus": req.service("home_router")["client"], "sagemcom": clients["sagemcom"]["client"], "swos": clients["swos"]["client"]}


def _home_status(req: Any, row: dict[str, Any]) -> dict[str, Any]:
    """The last known status that the scan and the old routes keep for a device in its home."""
    home = row["id"].split(":", 1)[0]
    last = req.service("home_router")["status"] if home == "asus" else (req.service("network_clients").get(home) or {}).get("status") or {}
    if home in _LISTS and len([r for r in devices(req.settings()) if r["type"] == home]) > 1:
        return {}  # one status for the whole list says nothing about this device
    if not (last.get("lastSyncAt") or last.get("lastError")):
        return {}
    said = next(iter(last.get("lastProblems") or []), {})
    return {"ok": bool(last.get("connected")), "error": str(said.get("error") or last.get("lastError") or ""), "errorKey": said.get("error_key") or "",
            "errorParams": said.get("error_params") or {}, "at": last.get("lastSyncAt") or "", "summary": {}}


def public(req: Any) -> dict[str, Any]:
    rows = []
    with _status_lock:
        last = dict(_statuses())
    for r in devices(req.settings(), _runtime(req)):
        out = {k: v for k, v in r.items() if k not in ("password", "clientSecret", "refreshToken")}
        mine = last.get(r["id"])
        kept = _home_status(req, r) if r["enabled"] else {}
        if r["type"] == "unifi" and r["user"] == API_KEY_USER:
            out["user"] = ""
        if not req.is_admin():
            out["snmpCommunity"] = SECRET_MASK  # it works like a password
        status = max((x for x in (mine, kept) if x), key=lambda x: str(x.get("at") or ""), default=None)
        if status and mine and not status["summary"]:
            status = {**status, "summary": mine.get("summary") or {}}
        out.update({"hasPassword": bool(r["password"]), "hasClientSecret": bool(r.get("clientSecret")), "hasRefreshToken": bool(r.get("refreshToken")),
                    "covers": list(TYPES[r["type"]][2]), "typeName": TYPES[r["type"]][0], "status": status})
        rows.append(out)
    return {"ok": True, "devices": rows, "types": [{"id": k, "name": v[0], "kind": v[1], "covers": list(v[2]), "port": v[3], "https": v[4]} for k, v in TYPES.items()]}


def _find(req: Any, rid: str) -> dict[str, Any] | None:
    return next((r for r in devices(req.settings(), _runtime(req)) if r["id"] == rid), None)


def _typed(req: Any, body: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any] | None:
    """_clean(), or None after answering what is wrong with the form."""
    try:
        return _clean(body, old)
    except DeviceError as exc:
        req.send(400, {"ok": False, "error": str(exc), "error_key": exc.error_key})
        return None


def _route_list(req: Any) -> None:
    req.send(200, public(req))


def _route_save(req: Any) -> None:
    body = req.body()
    rid = str(body.get("id") or "")
    old = _find(req, rid) if rid else None
    if rid and not old:
        req.send(404, {"ok": False, "error": "This device is no longer in the list."})
        return
    row = _typed(req, body, old)
    if row is None:
        return
    new_id: list[str] = []
    runtime = _runtime(req)

    def _mut(settings: dict[str, Any]) -> None:
        _adopt_env(settings, runtime)
        if old:
            _remove(settings, rid)
        new_id.append(_place(settings, row))
        _fill_homes(settings)

    req.service("update_and_apply_settings")(_mut)
    if old and all(old.get(k) == row.get(k) for k in ("type", "host", "port", "https", "user", "password")):  # paused or renamed: the last sync still counts
        with _status_lock:
            rows = _statuses()
            if new_id[0] != rid and rid in rows:
                rows[new_id[0]] = rows.pop(rid)
                _keep(rows)
    else:
        _forget(rid, new_id[0])
    req.send(200, {**public(req), "id": new_id[0]})


def _route_delete(req: Any) -> None:
    rid = str(req.body().get("id") or "")
    if not _find(req, rid):
        req.send(404, {"ok": False, "error": "This device is no longer in the list."})
        return

    runtime = _runtime(req)

    def _mut(settings: dict[str, Any]) -> None:
        _adopt_env(settings, runtime)
        _remove(settings, rid)
        _fill_homes(settings)

    req.service("update_and_apply_settings")(_mut)
    _forget(rid)
    req.send(200, public(req))


def _route_test(req: Any) -> None:
    body = req.body()
    rid = str(body.get("id") or "")
    row = _typed(req, body, _find(req, rid) if rid else None)
    if row is None:
        return
    res = _read(row)
    req.send(200, {"ok": True, "summary": _summary(row, res)})


def _route_sync(req: Any) -> None:
    body = req.body()
    rid = str(body.get("id") or "")
    row = _find(req, rid)
    if not row:
        req.send(404, {"ok": False, "error": "This device is no longer in the list."})
        return
    moves = [m for m in moved_devices(req.settings(), req.topology().get("nodes"), address_changes(req.data_dir)) if m["from"] == row["host"]]
    if moves and follow_moves(req.settings(), moves, req.service("update_and_apply_settings"), req.service("log")):
        row = _find(req, rid) or row
    try:
        if rid == "asus:main":  # with the history, the new devices and the alerts of the router card
            res = _home_router.run_sync(req)
            summary = {"model": str((res.get("router") or {}).get("model") or TYPES[row["type"]][0]), "version": str((res.get("router") or {}).get("fwver") or ""),
                       "clients": res["clientCount"], "matched": res["matchedClients"]}
            out: dict[str, Any] = {"version": res["version"], "topology": res["topology"]}
        elif TYPES[row["type"]][2] == ("status",) or (TYPES[row["type"]][1] == "fiber"):
            summary, out = _summary(row, _read(row)), {}  # nothing for the map yet
        else:
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            snap = _read_for_map(row, by_user=True)  # before the lock: a slow device must not hold up the scan
            if TYPES[row["type"]][1] == "fw" and not (isinstance(snap.get("clients"), list) and snap["clients"]):
                summary, out = _summary(row, snap), {}
            else:
                with req.service("scan_lock"):
                    topo = req.topology()
                    res = _merge(row, snap, topo, now_iso, req.service("home_router"), bool(body.get("importUnmatched")))
                    meta = topo.setdefault("meta", {})
                    meta["version"] = int(meta.get("version") or 1) + 1
                    req.service("save_topology")(topo)
                    if res.get("newMacs"):
                        _home_router.remember_new_macs(req, res["newMacs"], now_iso)
                summary = {**_summary(row, snap), "matched": int(res.get("matched") or res.get("matchedClients") or 0)}
                out = {"version": meta["version"], "topology": topo, "imported": int(res.get("imported") or 0), "unmatched": int(res.get("unmatched") or 0),
                       "unmatchedSample": (res.get("unmatchedSample") or [])[:6]}
    except Exception as exc:
        _remember(rid, False, exc)
        req.send(400, exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)})
        return
    _remember(rid, True, summary=summary)
    req.send(200, {"ok": True, "summary": summary, **out})


ROUTES = [
    ("GET", "/api/network-devices", _route_list, None),
    ("POST", "/api/network-devices/save", _route_save, None),
    ("POST", "/api/network-devices/delete", _route_delete, None),
    ("POST", "/api/network-devices/test", _route_test, None),
    ("POST", "/api/network-devices/sync", _route_sync, None),
]
