"""Z9 Control Center: reads a UniFi console (clients, access points, internet line, neighbours, nearby Wi-Fi). Changes the password of a
Wi-Fi network for the guest Wi-Fi card, makes guest vouchers (z9_guest_vouchers.py), blocks clients for the quarantine, and sets the ports of a switch (z9_switch_control.py).

Two ways to sign in: a local admin with a password, or an API key of the console. A key is saved as the password, with
API_KEY_USER as the user name; the page shows that as an empty user name.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from z9_client_sync import ask_device, ask_device_json, http_status, login_refused, not_this_service
from z9_common import KeyedError, to_float, url_host

API_KEY_USER = "api-key"
_BANDS = {"ng": "2.4 GHz", "na": "5 GHz", "6e": "6 GHz"}


def _key_refused() -> KeyedError:
    return KeyedError("unifiErrKey", "UniFi refused the API key. Make the key on the console itself, not on unifi.ui.com.")


class UnifiConsole:
    def __init__(self, host: str, port: int, https: bool, verify_ssl: bool, user: str, password: str, timeout: float = 5.0, site: str = "default") -> None:
        self._base = f"{'https' if https else 'http'}://{url_host(host)}:{int(port or (443 if https else 80))}"
        self._timeout = timeout
        self._headers = {"Accept": "application/json"}
        self._by_key = user == API_KEY_USER
        self._verify_ssl = verify_ssl
        self._cookies = urllib.request.HTTPCookieProcessor()
        if self._by_key:
            self._headers["X-API-KEY"] = password
            self._api_root = "/proxy/network/api/"
        else:
            self._api_root = self._sign_in(user, password)
        self._site = self._find_site(str(site or "").strip())

    def _sign_in(self, user: str, password: str) -> str:
        body = json.dumps({"username": user, "password": password}).encode("utf-8")
        problem: KeyedError | None = None
        for path, api_root in (("/api/auth/login", "/proxy/network/api/"), ("/api/login", "/api/")):
            req = urllib.request.Request(self._base + path, data=body, method="POST", headers={**self._headers, "Content-Type": "application/json"})
            try:
                text, answer = ask_device("UniFi", req, self._timeout, verify_ssl=self._verify_ssl, handlers=(self._cookies,))
                if text.lstrip().startswith("<"):
                    raise not_this_service("UniFi")
                if answer.get("X-CSRF-Token"):
                    self._headers["X-CSRF-Token"] = answer["X-CSRF-Token"]  # it wants this back with every change
                return api_root
            except KeyedError as exc:  # an older controller does not know the first address
                if exc.key == "commonWrFailed":
                    raise
                if http_status(exc) == 499:  # UniFi OS: the password is right, and it now waits for the code
                    raise KeyedError("unifiErrMfa", "This UniFi account uses two-factor sign-in. Use an API key made on the console, or a local admin without it.") from None
                said = login_refused() if http_status(exc) == 400 and path == "/api/login" else exc
                if problem is None or problem.key == "errServiceAnswer" or said.key == "vndErrLogin":
                    problem = said
        raise problem or login_refused()

    def _find_site(self, wanted: str) -> str:
        """The name that the console uses in its addresses ("default", "a1b2c3d4"). The user may enter that, or the name shown in UniFi."""
        if wanted.lower() in ("", "default"):
            return "default"
        sites = self.sites()
        for key in ("name", "desc"):
            hits = [s["name"] for s in sites if s[key].strip().lower() == wanted.lower()]
            if len(hits) == 1:
                return urllib.parse.quote(hits[0], safe="")
        found = ", ".join(f"{s['desc']} ({s['name']})" for s in sites[:12]) or "-"
        raise KeyedError("unifiErrSite", f"This UniFi console has no site named {wanted}. Its sites: {found}", {"site": wanted, "sites": found})

    def _ask_root(self, path: str, body: Any = None, method: str = "PUT") -> list[dict[str, Any]]:
        req = urllib.request.Request(self._base + self._api_root + path, headers=self._headers)
        if body is not None:
            req = urllib.request.Request(req.full_url, data=json.dumps(body).encode("utf-8"), method=method, headers={**self._headers, "Content-Type": "application/json"})
        data = ask_device_json("UniFi", req, self._timeout,
                               verify_ssl=self._verify_ssl, handlers=(self._cookies,), refused=_key_refused if self._by_key else login_refused)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise not_this_service("UniFi")
        return [x for x in data["data"] if isinstance(x, dict)]

    def _ask(self, path: str, body: Any = None, method: str = "PUT") -> list[dict[str, Any]]:
        return self._ask_root(f"s/{self._site}/{path}", body=body, method=method)

    def sites(self) -> list[dict[str, str]]:
        """List all sites configured on this UniFi console (name slug + display description)."""
        return [
            {"name": str(s.get("name") or ""), "desc": str(s.get("desc") or s.get("name") or "")}
            for s in self._ask_root("self/sites")
            if s.get("name")
        ]

    def rows(self, what: str) -> list[dict[str, Any]]:
        """The rows of stat/<what>: sta, device, health or rogueap."""
        return self._ask(f"stat/{what}")

    def wlans(self) -> list[dict[str, Any]]:
        return self._ask("rest/wlanconf")

    def block_client(self, mac: str, block: bool) -> bool:
        """Blocks a client on the Wi-Fi and the switches of the site, or lets it in again. Returns whether the console now says it is blocked."""
        mac = mac.lower()
        self._ask("cmd/stamgr", {"cmd": "block-sta" if block else "unblock-sta", "mac": mac}, method="POST")
        return any(str(u.get("mac") or "").lower() == mac and u.get("blocked") is True for u in self._ask("rest/user"))

    def switch(self, mac: str) -> dict[str, Any]:
        """The switch with its port_overrides, or {} when this site does not have it."""
        return next(iter(self._ask(f"stat/device/{urllib.parse.quote(mac.lower())}")), {})

    def networks(self) -> list[dict[str, Any]]:
        return self._ask("rest/networkconf")

    def set_port_overrides(self, device_id: str, overrides: list[dict[str, Any]]) -> None:
        self._ask(f"rest/device/{urllib.parse.quote(device_id)}", {"port_overrides": overrides})

    def power_cycle_port(self, mac: str, port: int) -> None:
        self._ask("cmd/devmgr", {"cmd": "power-cycle", "mac": mac.lower(), "port_idx": port}, method="POST")

    # Guest vouchers, as in the UniFi API client of Art of WiFi (https://github.com/Art-of-WiFi/UniFi-API-client, MIT)

    def vouchers(self, created: int | None = None) -> list[dict[str, Any]]:
        """All vouchers of the site, or those made in one second."""
        return self._ask("stat/voucher", {} if created is None else {"create_time": created}, method="POST")

    def create_voucher(self, minutes: int, devices: int, note: str) -> int:
        """Makes one voucher, valid for so many minutes from its first use. devices: how many may use it, 0 for any number. Gives its create_time."""
        made = self._ask("cmd/hotspot", {"cmd": "create-voucher", "expire": minutes, "n": 1, "quota": devices, **({"note": note} if note else {})}, method="POST")
        return int(to_float(next(iter(made), {}).get("create_time")) or 0)

    def delete_voucher(self, voucher_id: str) -> None:
        self._ask("cmd/hotspot", {"cmd": "delete-voucher", "_id": voucher_id}, method="POST")

    def set_wlan_password(self, wlan_id: str, password: str) -> None:
        self._ask(f"rest/wlanconf/{wlan_id}", {"x_passphrase": password})


def signal_dbm(row: dict[str, Any]) -> float | None:
    """UniFi's "rssi" is the distance to the noise and positive; "signal" is in dBm."""
    for key in ("signal", "rssi"):
        v = to_float(row.get(key))
        if v is not None and v < 0:
            return int(v) if v == int(v) else v
    return None


def _mbps(kbit: Any) -> float | None:
    v = to_float(kbit)
    return round(v / 1000, 1) if v else None


def read_neighbours(device: dict[str, Any]) -> dict[str, Any]:
    """A UniFi device and who LLDP says is plugged into its ports, with the field names of the SNMP reader."""
    macs = [device.get("mac"), *(x.get("mac") for key in ("ethernet_table", "port_table") for x in device.get(key) or [] if isinstance(x, dict))]
    wan = [device.get(k) for k in ("wan1", "wan2") if isinstance(device.get(k), dict)]
    ips = [device.get("ip"), device.get("lan_ip"), *(w.get("ip") for w in wan)]
    found = []
    for nb in device.get("lldp_table") or []:
        if not isinstance(nb, dict):
            continue
        chassis = str(nb.get("chassis_id") or "").strip()
        is_mac = str(nb.get("chassis_id_subtype") or "mac").lower() == "mac"
        port = str(nb.get("port_id") or "").strip()
        found.append({
            "protocol": "LLDP",
            "localPort": str(nb.get("local_port_idx") or nb.get("local_port_name") or ""),
            "remotePort": port.split(" ", 1)[1] if port.split(" ", 1)[0] in ("local", "ifname", "mac") and " " in port else port,  # "local TE7"
            "remoteMac": chassis if is_mac else "",
            "remoteName": str(nb.get("system_name") or nb.get("chassis_name") or ("" if is_mac else chassis)).strip(),
        })
    return {"name": str(device.get("name") or device.get("model") or "UniFi"), "macs": [str(m) for m in dict.fromkeys(macs) if m],
            "ips": [str(i) for i in dict.fromkeys(ips) if i], "neighbours": found}


def read_console(console: UnifiConsole) -> dict[str, Any]:
    """Everything the router sync uses. Without the client list it fails; the rest may be missing."""
    out: dict[str, Any] = {"ok": True, "routerType": "unifi", "leases": [], "aps": [], "wan": {}}
    out["clients"] = [{
        "mac": str(st.get("mac") or "").upper(),
        "ip": str(st.get("ip") or st.get("last_ip") or "").strip(),
        "hostname": str(st.get("hostname") or st.get("name") or "").strip(),
        "rssi": signal_dbm(st),
        "apMac": str(st.get("ap_mac") or "").upper(),
        "wired": bool(st.get("is_wired")),
        "band": _BANDS.get(str(st.get("radio") or ""), ""),
        "txMbps": _mbps(st.get("tx_rate")),
        "rxMbps": _mbps(st.get("rx_rate")),
    } for st in console.rows("sta")]
    try:
        devices = console.rows("device")
        out["aps"] = [{
            "mac": str(dv.get("mac") or "").upper(),
            "name": str(dv.get("name") or dv.get("model") or "").strip(),
            "ip": str(dv.get("ip") or "").strip(),
            "model": str(dv.get("model") or "").strip(),
            "clients": int(dv.get("num_sta") or 0),
            "version": str(dv.get("displayable_version") or dv.get("version") or ""),
            "online": dv.get("state") in (None, 1),
            "wifi": dv.get("type") == "uap" or bool(dv.get("radio_table")),
        } for dv in devices]
        gateway = next((d for d in devices if d.get("type") in ("udm", "ugw", "uxg")), None)
        if gateway:
            out.update({"name": str(gateway.get("name") or ""), "version": str(gateway.get("displayable_version") or gateway.get("version") or "")})
    except Exception:
        pass
    try:
        wan = next((h for h in console.rows("health") if h.get("subsystem") == "wan"), None)
        if wan:
            rate = lambda key: None if to_float(wan.get(key)) is None else round(to_float(wan[key]) * 8 / 1_000_000, 2)
            out["wan"] = {"rxMbps": rate("rx_bytes-r"), "txMbps": rate("tx_bytes-r"),
                          "up": {"ok": True, "warning": True, "error": False}.get(str(wan.get("status") or "").lower())}  # None: it does not say
    except Exception:
        pass
    return out


def console_of(row: dict[str, Any]) -> UnifiConsole:
    """Signs in to a console of the Network devices card."""
    return UnifiConsole(row["host"], row["port"], row["https"], row["verifySsl"], row["user"] or "admin", row["password"], site=row.get("site") or "default")


def _saved_consoles(settings: dict[str, Any]) -> list[tuple[dict[str, Any], UnifiConsole | None]]:
    """The active UniFi devices of the Network devices card; None where the sign-in failed."""
    from z9_network_devices import devices  # it imports this module's reader through z9_alt_router
    out: list[tuple[dict[str, Any], UnifiConsole | None]] = []
    for row in devices(settings or {}):
        if row["type"] == "unifi" and row["enabled"]:
            try:
                out.append((row, console_of(row)))
            except Exception:
                out.append((row, None))
    return out


def saved_neighbours(settings: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """read_neighbours() of every device the saved consoles manage, and how many consoles gave no answer."""
    found, failed = [], 0
    for _row, console in _saved_consoles(settings):
        try:
            if console is None:
                raise OSError("no sign-in")
            found += [read_neighbours(d) for d in console.rows("device")]
        except Exception:
            failed += 1
    return found, failed


def nearby_wifi(settings: dict[str, Any]) -> list[dict[str, Any]]:
    """The Wi-Fi networks the access points of the saved consoles hear (stat/rogueap)."""
    out = []
    for _row, console in _saved_consoles(settings):
        try:
            out += console.rows("rogueap") if console else []
        except Exception:
            continue
    return out
