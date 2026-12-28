"""Z9 Control Center: reads a home or office router that is not an ASUS: UniFi, OPNsense, pfSense, TP-Link Omada, FRITZ!Box.

fetch_alt_router_sync() gives its clients, DHCP leases, access points and internet line, or raises a KeyedError with the
reason. as_snapshot() turns that into the shape of an ASUS answer, so that the map treats every brand the same way.
"""
from __future__ import annotations

import base64
import json
import re
import urllib.request
from typing import Any, Callable

from z9_client_sync import ask_device, ask_device_json, device_said, http_status, login_refused, not_this_service
from z9_common import KeyedError, clean_mac, to_float, url_host
from z9_unifi import UnifiConsole, read_console

BRANDS = {"asus": "ASUS", "unifi": "UniFi", "opnsense": "OPNsense", "pfsense": "pfSense", "omada": "TP-Link Omada", "fritzbox": "FRITZ!Box", "openwrt": "OpenWrt", "sagemcom": "Sagemcom"}
_OMADA_BANDS = {0: "2.4 GHz", 1: "5 GHz", 2: "5 GHz", 3: "6 GHz"}
_OMADA_PAGE = 100
_OMADA_BAD_LOGIN = -30109
_FRITZ_MAX = 2000  # the box keeps every device it ever saw


def _yes(value: Any) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "static")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _mbps(kbit: Any) -> float | None:
    v = to_float(kbit)
    return round(v / 1000, 1) if v else None


# --- OPNsense ---------------------------------------------------------------------------------------------------------

# Its three DHCP servers, each with its own names: (address, field with the MAC address, how a fixed one is marked)
_OPN_LEASES: tuple[tuple[str, str, Callable[[dict[str, Any]], bool]], ...] = (
    ("/api/kea/leases4/search", "hwaddr", lambda r: _yes(r.get("is_reserved")) or _yes(r.get("lease_type"))),
    ("/api/dnsmasq/leases/search", "hwaddr", lambda r: _yes(r.get("is_reserved")) or _yes(r.get("lease_type"))),
    ("/api/dhcpv4/leases/searchLease", "mac", lambda r: _yes(r.get("type"))),
)


def _read_opnsense(brand: str, base: str, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")

    def get(path: str) -> Any:
        req = urllib.request.Request(base + path, headers={"Authorization": f"Basic {token}", "Accept": "application/json"})
        return ask_device_json(BRANDS[brand], req, 5.0, verify_ssl=verify_ssl)

    arp = get("/api/diagnostics/interface/getArp")
    if not isinstance(arp, list):
        raise not_this_service(BRANDS[brand])
    # "expired": not seen for a while. "permanent": the firewall's own addresses.
    clients = [{"mac": clean_mac(r.get("mac")), "ip": _text(r.get("ip")), "hostname": _text(r.get("hostname"))}
               for r in arp if isinstance(r, dict) and not _yes(r.get("expired")) and not _yes(r.get("permanent"))]
    leases = []
    for path, mac_field, fixed in _OPN_LEASES:
        try:
            data = get(path)
        except KeyedError:
            continue  # this DHCP server is not installed, or the key may not read it
        for r in (data.get("rows") if isinstance(data, dict) else None) or []:
            if isinstance(r, dict) and clean_mac(r.get(mac_field)):
                leases.append({"mac": clean_mac(r[mac_field]), "ip": _text(r.get("address")), "hostname": _text(r.get("hostname")), "static": fixed(r)})
    return {"clients": clients, "leases": leases}


# --- TP-Link Omada ----------------------------------------------------------------------------------------------------

class OmadaController:
    """A signed-in Omada controller. Its addresses start after /<controller id>/api/v2."""

    def __init__(self, base: str, verify_ssl: bool, user: str, password: str) -> None:
        self._base, self._verify_ssl, self._cookies = base, verify_ssl, urllib.request.HTTPCookieProcessor()
        self._headers = {"Accept": "application/json", "Content-Type": "application/json", "Omada-Request-Source": "web-local"}
        info = self.ask_at("/api/info")
        self.cid = _text((info if isinstance(info, dict) else {}).get("omadacId"))
        if not self.cid:
            raise not_this_service("Omada")
        token = _text((self.ask("/login", {"username": user, "password": password}) or {}).get("token"))
        if token:
            self._headers["Csrf-Token"] = token

    def ask_at(self, path: str, body: Any = None, method: str = "") -> Any:
        req = urllib.request.Request(self._base + path, data=None if body is None else json.dumps(body).encode("utf-8"), headers=self._headers,
                                     method=method or ("GET" if body is None else "POST"))
        res = ask_device_json("Omada", req, 6.0, verify_ssl=self._verify_ssl, handlers=(self._cookies,))
        if not isinstance(res, dict):
            raise not_this_service("Omada")
        if res.get("errorCode"):
            raise login_refused() if res["errorCode"] == _OMADA_BAD_LOGIN else device_said("Omada", res.get("msg") or res["errorCode"])
        return res.get("result")

    def ask(self, path: str, body: Any = None, method: str = "") -> Any:
        return self.ask_at(f"/{self.cid}/api/v2{path}", body, method)

    @staticmethod
    def pages(read: Callable[[int], Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for page in range(1, 101):
            res = read(page) or {}
            got = [r for r in (res.get("data") if isinstance(res, dict) else res) or [] if isinstance(r, dict)]
            rows += got
            if not got or not isinstance(res, dict) or len(rows) >= int(res.get("totalRows") or 0):
                break
        return rows

    def rows(self, path: str) -> list[dict[str, Any]]:
        return self.pages(lambda p: self.ask(f"{path}?currentPage={p}&currentPageSize={_OMADA_PAGE}"))

    def sites(self) -> list[dict[str, Any]]:
        return [s for s in self.rows("/sites") if _text(s.get("id"))]


def _read_omada(base: str, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    ctl = OmadaController(base, verify_ssl, user, password)

    def clients_of(site: str) -> list[dict[str, Any]]:
        try:
            return ctl.pages(lambda p: ctl.ask(f"/sites/{site}/clients?currentPage={p}&currentPageSize={_OMADA_PAGE}&filters.active=true"))
        except KeyedError as exc:
            if exc.key == "commonWrFailed":
                raise
            try:  # controller 6.2 and later
                return ctl.pages(lambda p: ctl.ask_at(f"/openapi/v2/{ctl.cid}/sites/{site}/clients", {
                    "filters": {"active": True}, "sorts": {}, "hideHealthUnsupported": True, "scope": 1, "page": p, "pageSize": _OMADA_PAGE}))
            except KeyedError:
                raise exc from None

    clients, aps = [], []
    for site in ctl.sites():
        sid = _text(site.get("id"))
        clients += [{
            "mac": clean_mac(c.get("mac")), "ip": _text(c.get("ip")), "hostname": _text(c.get("name") or c.get("hostName")),
            "wired": not c.get("wireless"), "rssi": c.get("rssi") if c.get("wireless") else None, "apMac": clean_mac(c.get("apMac")),
            "band": _OMADA_BANDS.get(c.get("radioId"), "") if c.get("wireless") else "", "txMbps": _mbps(c.get("txRate")), "rxMbps": _mbps(c.get("rxRate")),
        } for c in clients_of(sid)]
        try:
            devices = ctl.ask(f"/sites/{sid}/devices")
        except KeyedError:
            continue  # the clients are what the map needs
        aps += [{"mac": clean_mac(d.get("mac")), "name": _text(d.get("name")), "ip": _text(d.get("ip")), "model": _text(d.get("model")),
                 "version": _text(d.get("firmwareVersion")), "online": d.get("statusCategory") == 1}
                for d in (devices.get("data") if isinstance(devices, dict) else devices) or [] if isinstance(d, dict) and d.get("type") == "ap"]
    return {"clients": clients, "aps": aps}


# --- FRITZ!Box --------------------------------------------------------------------------------------------------------

class FritzBox:
    """The programming interface of a FRITZ!Box (TR-064). It has ports of its own, and takes only a digest sign-in."""

    def __init__(self, host: str, port: int, https: bool, verify_ssl: bool, user: str, password: str) -> None:
        self._base = f"{'https' if https else 'http'}://{url_host(host)}:{port if port not in (0, 80, 443) else 49443 if https else 49000}"
        self._verify_ssl, self._passwords = verify_ssl, urllib.request.HTTPPasswordMgrWithDefaultRealm()
        self._passwords.add_password(None, self._base, user, password)

    def soap(self, path: str, service: str, action: str, args: str = "") -> str:
        urn = f"urn:dslforum-org:service:{service}"
        body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
                f'<u:{action} xmlns:u="{urn}">{args}</u:{action}></s:Body></s:Envelope>')
        req = urllib.request.Request(self._base + path, data=body.encode("utf-8"), method="POST", headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SoapAction": f'"{urn}#{action}"'})
        try:
            return ask_device("FRITZ!Box", req, 4.0, verify_ssl=self._verify_ssl, handlers=(urllib.request.HTTPDigestAuthHandler(self._passwords),))[0]
        except KeyedError:
            raise
        except ValueError:  # urllib raises this for a digest it does not know
            raise login_refused() from None


def _read_fritzbox(host: str, port: int, https: bool, verify_ssl: bool, user: str, password: str) -> dict[str, Any]:
    box = FritzBox(host, port, https, verify_ssl, user, password)

    def soap(action: str, args: str = "") -> str:
        return box.soap("/upnp/control/hosts", "Hosts:1", action, args)

    def tag(name: str, xml: str) -> str:
        m = re.search(rf"<{name}>([^<]*)</{name}>", xml)
        return m[1].strip() if m else ""

    count = tag("NewHostNumberOfEntries", soap("GetHostNumberOfEntries"))
    if not count.isdigit():
        raise not_this_service("FRITZ!Box")
    clients = []
    for idx in range(min(_FRITZ_MAX, int(count))):
        try:
            ent = soap("GetGenericHostEntry", f"<NewIndex>{idx}</NewIndex>")
        except KeyedError as exc:
            if http_status(exc) == 500:
                continue  # the list can get shorter while it is read
            raise
        if tag("NewActive", ent) == "1":
            clients.append({"mac": clean_mac(tag("NewMACAddress", ent)), "ip": tag("NewIPAddress", ent), "hostname": tag("NewHostName", ent),
                            "wired": tag("NewInterfaceType", ent) != "802.11"})
    return {"clients": clients}


# --- every brand ------------------------------------------------------------------------------------------------------

def fetch_alt_router_sync(router_type: str, host: str, port: int, use_https: bool, verify_ssl: bool, user: str, password: str, *, site: str = "default") -> dict[str, Any]:
    """{"ok", "routerType", "clients", "leases", "aps", "wan"} of a router. An empty list of leases or access points, or an
    empty "wan", means that the brand does not tell."""
    rt = str(router_type or "").strip().lower()
    base = f"{'https' if use_https else 'http'}://{url_host(host)}:{int(port or (443 if use_https else 80))}"
    if rt == "unifi":
        res = read_console(UnifiConsole(host, port, use_https, verify_ssl, user, password, site=site))
    elif rt in ("opnsense", "pfsense"):
        res = _read_opnsense(rt, base, verify_ssl, user, password)
    elif rt == "omada":
        res = _read_omada(base, verify_ssl, user, password)
    elif rt == "fritzbox":
        res = _read_fritzbox(host, int(port or 0), use_https, verify_ssl, user, password)
    else:
        raise ValueError(f"Unsupported router type: {rt}")
    return {"ok": True, "routerType": rt, "leases": [], "aps": [], "wan": {}, **res}


def as_snapshot(brand: str, res: dict[str, Any], now_iso: str) -> dict[str, Any]:
    """The answer in the shape of AsusClient.fetch_snapshot(). What the brand does not tell stays None."""
    wan = res.get("wan") or {}
    clients: dict[str, dict[str, Any]] = {}
    for c in res.get("clients") or []:
        mac, ip = clean_mac(c.get("mac")), _text(c.get("ip"))
        if not (mac or ip):
            continue
        rssi, wired = to_float(c.get("rssi")), c.get("wired")
        clients[mac or ip] = {
            "mac": mac, "ip": ip, "name": c.get("hostname") or c.get("name") or "", "online": c.get("online") is not False, "isWireless": True if rssi is not None else None if wired is None else not wired,
            "band": c.get("band") or "", "rssi": None if rssi is None else int(rssi), "txMbps": c.get("txMbps"), "rxMbps": c.get("rxMbps"), "apMac": clean_mac(c.get("apMac")) or None}
    used = {c["apMac"] for c in clients.values()}
    leases = res.get("leases") or []
    return {
        "ok": True, "syncedAt": now_iso, "brand": brand, "clients": clients,
        "aimeshNodes": [{"mac": clean_mac(a.get("mac")), "ip": a.get("ip") or "", "model": a.get("model") or "", "alias": a.get("name") or "", "fwver": a.get("version") or "",
                         "online": a.get("online") is not False} for a in res.get("aps") or [] if brand != "unifi" or a.get("wifi") or clean_mac(a.get("mac")) in used],
        "router": {"brand": brand, "model": BRANDS.get(brand, brand), "fwver": res.get("version") or "", "wanConnected": wan.get("up"), "wanRxMbps": wan.get("rxMbps"), "wanTxMbps": wan.get("txMbps"),
                   "staticMacs": {clean_mac(x["mac"]): {"ip": x.get("ip") or "", "name": x.get("hostname") or ""} for x in leases if x.get("static")} if leases else None,
                   "portForwards": None, "syncedAt": now_iso}}
