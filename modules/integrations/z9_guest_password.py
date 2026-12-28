"""Z9 Control Center: gives a guest Wi-Fi network a new password on the router itself.

change_password() looks for the networks with the name on the guest Wi-Fi card, changes their password, and then reads the
router again: only a router that shows the new password counts as done. Anything else raises a KeyedError with the reason, so
that the card and the posters keep the password that works.

Each brand has a class with read() -> [Net] and write(nets, password). The sign-in is the address, user and password typed on
the card or, when no address is typed, the device of that brand saved in Settings > Network devices (Nebula: its own card).
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import socket
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

import routeros_client as ros
from asus_client import AsusClient, AsusConfig
from z9_alt_router import FritzBox, OmadaController
from z9_client_sync import ask_device_json, device_said, http_status, login_refused, not_this_service
from z9_common import KeyedError, make_ssl_ctx, url_host
from z9_network_devices import TYPES, devices
from z9_unifi import API_KEY_USER, UnifiConsole
from nebula_client import NebulaClient, NebulaConfig
from ssh_password import run_with_password

# On the card: (name, its type in Network devices, changed the password of a real one)
BRANDS: dict[str, tuple[str, str, bool]] = {
    "openwrt": ("OpenWrt", "openwrt", False),
    "asuswrt": ("ASUS", "asus", True),
    "unifi": ("UniFi", "unifi", True),
    "omada": ("TP-Link Omada", "omada", False),
    "mikrotik": ("MikroTik RouterOS", "routeros", False),
    "fritzbox": ("FRITZ!Box", "fritzbox", False),
    "zyxel": ("Zyxel Nebula", "", False),
    "zyxel_ap": ("Zyxel (SSH)", "", False),
}
_READ_BACK_TRIES = 15  # a router may be away while its Wi-Fi restarts
_READ_BACK_PAUSE = 2.0


@dataclass
class Net:
    ssid: str
    key: str | None  # the password now; None: the router does not show it
    ref: Any  # where the brand keeps it


@dataclass
class Login:
    host: str
    port: int
    https: bool
    user: str
    password: str
    verify_ssl: bool = False
    mode: str = "rest"
    site: str = "default"  # of a UniFi console

    @property
    def base(self) -> str:
        return f"{'https' if self.https else 'http'}://{url_host(self.host)}:{self.port}"


# --- the brands -------------------------------------------------------------------------------------------------------

_UBUS = {2: "Invalid argument", 3: "Method not found", 4: "Not found", 5: "No response", 6: "Permission denied", 7: "Request timed out", 8: "Operation not supported", 10: "Connection failed"}


class _OpenWrt:
    _NO_SESSION = "0" * 32

    def __init__(self, at: Login) -> None:
        self._at, self._sid = at, self._NO_SESSION
        try:
            answer = self._call("session", "login", {"username": at.user or "root", "password": at.password})
        except KeyedError as exc:
            raise login_refused() if exc.key == "errDeviceSaid" else exc
        self._sid = str(answer.get("ubus_rpc_session") or "")
        if not self._sid:
            raise login_refused()

    def _call(self, obj: str, method: str, args: dict[str, Any]) -> dict[str, Any]:
        body = {"jsonrpc": "2.0", "id": 1, "method": "call", "params": [self._sid, obj, method, args]}
        req = urllib.request.Request(f"{self._at.base}/ubus", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        res = ask_device_json("OpenWrt", req, 6.0, verify_ssl=self._at.verify_ssl)
        if isinstance(res, dict) and isinstance(res.get("error"), dict):
            raise device_said("OpenWrt", res["error"].get("message") or res["error"].get("code"))
        got = res.get("result") if isinstance(res, dict) else None
        if not isinstance(got, list) or not got:
            raise not_this_service("OpenWrt")
        if got[0] != 0:  # it answers 200 also when it refuses
            raise device_said("OpenWrt", f"{obj} {method}: {_UBUS.get(got[0], got[0])}")
        return got[1] if len(got) > 1 and isinstance(got[1], dict) else {}

    def read(self) -> list[Net]:
        values = self._call("uci", "get", {"config": "wireless"}).get("values") or {}
        return [Net(str(sec.get("ssid") or ""), str(sec.get("key") or ""), name) for name, sec in values.items()
                if isinstance(sec, dict) and sec.get(".type") == "wifi-iface" and sec.get("mode", "ap") == "ap"]

    def write(self, nets: list[Net], password: str) -> None:
        for n in nets:
            self._call("uci", "set", {"config": "wireless", "section": n.ref, "values": {"key": password}})
        self._call("uci", "commit", {"config": "wireless"})
        self._call("network", "reload", {})  # the access point uses the new password only after this


class _Asus:
    def __init__(self, at: Login) -> None:
        self._client = AsusClient(AsusConfig(host=at.host, https=at.https, port=at.port, verify_ssl=at.verify_ssl, user=at.user or "admin", password=at.password))
        self._client.forget_refusal()

    def read(self) -> list[Net]:
        return [Net(ssid, key, ref) for ssid, key, ref in self._client.guest_networks()]

    def write(self, nets: list[Net], password: str) -> None:
        self._client.set_guest_password([n.ref for n in nets], password)


class _Unifi:
    def __init__(self, at: Login) -> None:
        self._console = UnifiConsole(at.host, at.port, at.https, at.verify_ssl, at.user or API_KEY_USER, at.password, site=at.site)

    def read(self) -> list[Net]:
        return [Net(str(w.get("name") or ""), str(w["x_passphrase"]) if w.get("x_passphrase") else None, w["_id"]) for w in self._console.wlans() if w.get("_id")]

    def write(self, nets: list[Net], password: str) -> None:
        for n in nets:
            self._console.set_wlan_password(str(n.ref), password)


class _Omada:
    def __init__(self, at: Login) -> None:
        self._ctl = OmadaController(at.base, at.verify_ssl, at.user, at.password)

    def read(self) -> list[Net]:
        nets = []
        for site in self._ctl.sites():
            for wlan in self._ctl.rows(f"/sites/{site['id']}/setting/wlans"):
                path = f"/sites/{site['id']}/setting/wlans/{wlan.get('id')}/ssids"
                for s in self._ctl.rows(path):
                    psk = s.get("pskSetting") if isinstance(s.get("pskSetting"), dict) else {}
                    nets.append(Net(str(s.get("name") or ""), str(psk["securityKey"]) if psk.get("securityKey") else None, (f"{path}/{s.get('id')}", s)))
        return nets

    def write(self, nets: list[Net], password: str) -> None:
        for n in nets:
            path, whole = n.ref  # it takes the network as a whole, not one field
            self._ctl.ask(path, {**whole, "pskSetting": {**(whole.get("pskSetting") or {}), "securityKey": password}}, "PATCH")


class _MikroTik:
    """RouterOS keeps the password on the interface itself, in its configuration, or in a security profile several networks may share."""

    def __init__(self, at: Login) -> None:
        self._at = at
        self._auth = "Basic " + base64.b64encode(f"{at.user or 'admin'}:{at.password}".encode("utf-8")).decode("ascii")

    def _rest(self, method: str, path: str, body: Any = None) -> Any:
        req = urllib.request.Request(f"{self._at.base}/rest{path}", data=None if body is None else json.dumps(body).encode("utf-8"), method=method,
                                     headers={"Authorization": self._auth, "Accept": "application/json", "Content-Type": "application/json"})
        return ask_device_json(ros.SERVICE, req, 6.0, verify_ssl=self._at.verify_ssl)

    def _api(self, *words: str) -> list[dict[str, str]]:
        at = self._at
        try:
            with socket.create_connection((at.host, at.port), timeout=6.0) as raw, \
                    (make_ssl_ctx(not at.verify_ssl).wrap_socket(raw, server_hostname=at.host) if at.port != 8728 else raw) as sock:
                ros._login(sock, at.user or "admin", at.password)
                ros._send_sentence(sock, list(words))
                return ros._read_reply(sock)[0]
        except EOFError as exc:
            raise not_this_service(ros.SERVICE) from exc
        except OSError as exc:
            raise KeyedError("commonWrFailed", f"{at.host}:{at.port} did not answer: {exc}", {"vendor": f"{at.host}:{at.port}", "detail": str(exc)}) from exc

    def _rows(self, menu: str) -> list[dict[str, Any]]:
        try:
            rows = self._api(f"{menu}/print") if self._at.mode == "api" else self._rest("GET", menu)
        except KeyedError as exc:
            if exc.key == "errDeviceSaid" or http_status(exc) in (400, 404):
                return []  # this version, or a router without Wi-Fi, does not have the menu
            raise
        return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []

    def read(self) -> list[Net]:
        nets = []
        for root in ("/interface/wifi", "/interface/wifiwave2"):
            ifaces = self._rows(root)
            if not ifaces:
                continue
            confs = {r.get("name"): r for r in self._rows(f"{root}/configuration")}
            profiles = {r.get("name"): r for r in self._rows(f"{root}/security")}
            for i in ifaces:
                conf = confs.get(i.get("configuration")) or {}
                ssid = i.get("configuration.ssid") or conf.get("ssid")
                profile = profiles.get(i.get("security") or conf.get("security")) or {}
                for menu, row, field in ((root, i, "security.passphrase"), (f"{root}/configuration", conf, "security.passphrase"), (f"{root}/security", profile, "passphrase")):
                    if ssid and row.get(".id") and (row.get(field) or menu.endswith("/security")):
                        nets.append(Net(str(ssid), row.get(field), (menu, row[".id"], (field,))))
                        break
        profiles = {r.get("name"): r for r in self._rows("/interface/wireless/security-profiles")}
        for i in self._rows("/interface/wireless") if profiles else []:
            row = profiles.get(i.get("security-profile"))
            if i.get("ssid") and row and row.get(".id"):
                nets.append(Net(str(i["ssid"]), row.get("wpa2-pre-shared-key"), ("/interface/wireless/security-profiles", row[".id"], ("wpa-pre-shared-key", "wpa2-pre-shared-key"))))
        return nets

    def write(self, nets: list[Net], password: str) -> None:
        for other in self.read():
            for n in nets:
                if other.ref == n.ref and other.ssid != n.ssid:
                    raise KeyedError("guestErrShared", f'"{n.ssid}" shares its password with the network "{other.ssid}". Give the guest network a security profile of its own on the router first.',
                                     {"ssid": n.ssid, "other": other.ssid})
        for menu, rid, fields in dict.fromkeys(n.ref for n in nets):
            if self._at.mode == "api":
                self._api(f"{menu}/set", f"=.id={rid}", *(f"={f}={password}" for f in fields))
            else:
                self._rest("PATCH", f"{menu}/{urllib.parse.quote(rid)}", {f: password for f in fields})


class _Fritz:
    _SERVICE = "WLANConfiguration"

    def __init__(self, at: Login) -> None:
        self._box = FritzBox(at.host, at.port, at.https, at.verify_ssl, at.user, at.password)

    def _ask(self, n: int, action: str, args: str = "") -> dict[str, str]:
        text = self._box.soap(f"/upnp/control/wlanconfig{n}", f"{self._SERVICE}:{n}", action, args)
        return {k: html.unescape(v) for k, v in re.findall(r"<(New\w+)>([^<]*)</\1>", text)}

    def read(self) -> list[Net]:
        nets: list[Net] = []
        for n in range(1, 5):  # 2.4 GHz, 5 GHz, on some models 6 GHz, and the guest network last
            try:
                nets.append(Net(self._ask(n, "GetInfo").get("NewSSID", ""), self._ask(n, "GetSecurityKeys").get("NewKeyPassphrase") or None, n))
            except KeyedError as exc:
                if nets and http_status(exc):
                    break
                raise
        return nets

    def write(self, nets: list[Net], password: str) -> None:
        for n in nets:
            psk = hashlib.pbkdf2_hmac("sha1", password.encode("utf-8"), n.ssid.encode("utf-8"), 4096, 32).hex().upper()
            wep = "".join(f"<NewWEPKey{i}></NewWEPKey{i}>" for i in range(4))
            self._ask(n.ref, "SetSecurityKeys", f"{wep}<NewPreSharedKey>{psk}</NewPreSharedKey><NewKeyPassphrase>{escape(password)}</NewKeyPassphrase>")


class _Nebula:
    def __init__(self, cfg: NebulaConfig) -> None:
        self._client = NebulaClient(cfg)

    def read(self) -> list[Net]:
        return [Net(str(row.get("name") or ""), str(row["wpaKey"]) if row.get("wpaKey") else None, (site, idx, row))
                for site in self._client.site_ids() for idx, row in enumerate(self._client.wlans(site), 1) if row.get("name")]

    def write(self, nets: list[Net], password: str) -> None:
        for site in dict.fromkeys(n.ref[0] for n in nets):
            self._client.set_wlan_passwords(site, [(idx, row) for s, idx, row in (n.ref for n in nets) if s == site], password)


class _ZyxelAp:
    """An access point without the cloud, through its command line (NWA/WAC/WAX/WBE CLI Reference Guide, "Security Profile")."""

    def __init__(self, at: Login) -> None:
        self._at = at

    def _run(self, *lines: str) -> str:
        out = run_with_password(self._at.host, self._at.port, self._at.user or "admin", self._at.password, "", 40.0, stdin="\n".join((*lines, "exit", "")))
        bad = re.search(r"^\s*(?:%|ERROR\b).*", out, re.M | re.I)
        if bad:
            raise device_said("Zyxel", bad[0].strip()[:160])
        return out

    def read(self) -> list[Net]:
        nets, ssid = [], ""
        for name, value in re.findall(r"^\s*(ssid|security(?: profile)?)\s*:\s*(.*?)\s*$", self._run("show wlan-ssid-profile all"), re.M | re.I):
            if name.lower() == "ssid":
                ssid = value
            elif ssid and re.fullmatch(r"[\w.-]+", value):
                nets.append(Net(ssid, None, value))
                ssid = ""
        shown = re.split(r"^\s*(?:security )?profile(?: name)?\s*:\s*(\S+)\s*$", self._run("show wlan-security-profile all"), flags=re.M | re.I)
        keys = {name: re.search(r"^\s*(?:wpa[- ]?psk|pre-shared key|psk)[^:\n]*:\s*(\S+)\s*$", text, re.M | re.I) for name, text in zip(shown[1::2], shown[2::2])}
        for n in nets:
            found = keys.get(n.ref)
            n.key = found[1] if found and not set(found[1]) <= {"*"} else None
        return nets

    def write(self, nets: list[Net], password: str) -> None:
        if not re.fullmatch(r"[\w.+@#%=!-]+", password):  # a "?" asks its command line for help
            raise bad_password()
        for other in self.read():
            for n in nets:
                if other.ref == n.ref and other.ssid != n.ssid:
                    raise KeyedError("guestErrShared", f'"{n.ssid}" shares its password with the network "{other.ssid}". Give the guest network a security profile of its own on the router first.',
                                     {"ssid": n.ssid, "other": other.ssid})
        steps = [line for ref in dict.fromkeys(n.ref for n in nets) for line in (f"wlan-security-profile {ref}", f"wpa-psk {password}", "exit")]
        self._run("configure terminal", *steps, "write", "exit")


_CLASSES = {"openwrt": _OpenWrt, "asuswrt": _Asus, "unifi": _Unifi, "omada": _Omada, "mikrotik": _MikroTik, "fritzbox": _Fritz, "zyxel_ap": _ZyxelAp}


# --- the change -------------------------------------------------------------------------------------------------------

def bad_password() -> KeyedError:
    return KeyedError("guestErrPassword", "A Wi-Fi password has 8 to 63 characters: letters without accents, numbers and symbols.")


def check_password(password: str) -> None:
    if not re.fullmatch(r"[ -~]{8,63}", password):
        raise bad_password()


def _no_router() -> KeyedError:
    return KeyedError("guestErrNoRouter", "Enter the router's address and sign-in, or add the device in Settings, Network devices.")


def _login(brand: str, cfg: dict[str, Any], settings: dict[str, Any]) -> Login:
    rtype = BRANDS[brand][1]
    url = str(cfg.get("routerUrl") or "").strip()
    if url:
        usual, https = TYPES[rtype][3:5] if rtype else (22, False)
        try:
            parts = urllib.parse.urlsplit(url if "://" in url else f"//{url}")
            host, port = parts.hostname or "", parts.port
        except ValueError:
            host, port = "", None
        if not host:
            raise _no_router()
        if parts.scheme in ("http", "https") and rtype:
            https, usual = parts.scheme == "https", usual if (parts.scheme == "https") == https else (443 if parts.scheme == "https" else 80)
        port = port or usual
        return Login(host, port, https, str(cfg.get("routerUser") or "").strip(), str(cfg.get("routerPass") or ""), mode="api" if port in (8728, 8729) else "rest")
    row = next((d for d in devices(settings) if rtype and d["type"] == rtype and d["enabled"]), None)
    if row:
        return Login(row["host"], row["port"], row["https"], row["user"], row["password"], row["verifySsl"], row["mode"], row["site"])
    env = AsusConfig.from_env() if brand == "asuswrt" else None
    if env and env.host:
        return Login(env.host, env.port, env.https, env.user, env.password, env.verify_ssl)
    raise _no_router()


def _nebula(settings: dict[str, Any]) -> _Nebula:
    saved, cfg = settings.get("nebula") if isinstance(settings.get("nebula"), dict) else {}, NebulaConfig.from_env()
    for field, key in (("api_key", "apiKey"), ("org_id", "orgId"), ("site_id", "siteId"), ("base_url", "baseUrl")):
        if saved.get(key) or (key in saved and key != "baseUrl"):
            setattr(cfg, field, str(saved[key] or "").strip())
    return _Nebula(cfg)


def change_password(cfg: dict[str, Any], password: str, settings: dict[str, Any]) -> dict[str, Any]:
    """Gives the network cfg["ssid"] the password. Returns {"vendor", "networks", "checked"}; checked is False when the router
    took it but does not show passwords. Raises a KeyedError when the router did not take it, or did not say."""
    brand, ssid = str(cfg.get("routerType") or ""), str(cfg.get("ssid") or "")
    if brand not in BRANDS:
        raise _no_router()
    vendor = BRANDS[brand][0]
    router = _nebula(settings) if brand == "zyxel" else _CLASSES[brand](_login(brand, cfg, settings))
    nets = router.read()
    mine = [n for n in nets if n.ssid == ssid]
    if not mine:
        found = ", ".join(list(dict.fromkeys(n.ssid for n in nets if n.ssid))[:8]) or "-"
        raise KeyedError("guestErrNoSsid", f'{vendor} has no Wi-Fi network named "{ssid}". It has: {found}', {"vendor": vendor, "ssid": ssid, "found": found})
    lost: KeyedError | None = None
    try:
        router.write(mine, password)
    except KeyedError as exc:
        if exc.key != "commonWrFailed":
            raise
        lost = exc  # it may have hung up because its Wi-Fi restarts: what it shows afterwards decides
    now: list[Net] | None = None
    for attempt in range(_READ_BACK_TRIES):
        if attempt:
            time.sleep(_READ_BACK_PAUSE)
        try:
            now = [n for n in router.read() if n.ssid == ssid]
        except KeyedError:
            now = None
            continue
        if now and all(n.key == password for n in now):
            return {"vendor": vendor, "networks": len(now), "checked": True}
        if now and lost is None and all(n.key in (None, password) for n in now):
            return {"vendor": vendor, "networks": len(now), "checked": False}
    if now is None or any(n.key in (None, password) for n in now):  # no answer, or only some of the networks changed
        raise KeyedError("guestErrUnconfirmed", f"{vendor} did not confirm the new password, so the card still shows the old one. Try which of them works, then change it again.", {"vendor": vendor})
    raise lost or KeyedError("guestErrNotKept", f"{vendor} did not take the new password. The old one still applies.", {"vendor": vendor})