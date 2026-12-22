"""Z9 Control Center: reads a UniFi console (clients, access points, internet line, neighbours, nearby Wi-Fi). Only reads.

Two ways to sign in: a local admin with a password, or an API key of the console. A key is saved as the password, with
API_KEY_USER as the user name; the page shows that as an empty user name.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from lannoc_common import KeyedError, make_ssl_ctx, to_float

API_KEY_USER = "api-key"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the API key along to wherever a redirect points."""

    def redirect_request(self, *_a: Any, **_k: Any) -> None:
        return None


class UnifiConsole:
    def __init__(self, host: str, port: int, https: bool, verify_ssl: bool, user: str, password: str, timeout: float = 5.0) -> None:
        self._base = f"{'https' if https else 'http'}://{host}:{int(port or (443 if https else 80))}"
        self._timeout = timeout
        self._headers = {"Accept": "application/json"}
        self._by_key = user == API_KEY_USER
        tls = urllib.request.HTTPSHandler(context=make_ssl_ctx(not verify_ssl))
        if self._by_key:
            self._opener = urllib.request.build_opener(tls, _NoRedirect())
            self._headers["X-API-KEY"] = password
            self._prefix = "/proxy/network/api/s/default/stat/"
        else:
            self._opener = urllib.request.build_opener(tls, urllib.request.HTTPCookieProcessor())
            self._prefix = self._sign_in(user, password)

    def _sign_in(self, user: str, password: str) -> str:
        body = json.dumps({"username": user, "password": password}).encode("utf-8")
        refused = False
        for path, prefix in (("/api/auth/login", "/proxy/network/api/s/default/stat/"), ("/api/login", "/api/s/default/stat/")):
            req = urllib.request.Request(self._base + path, data=body, method="POST", headers={**self._headers, "Content-Type": "application/json"})
            try:
                with self._opener.open(req, timeout=self._timeout):
                    return prefix
            except urllib.error.HTTPError as exc:  # an older controller does not know the first address
                if exc.code == 499:  # UniFi OS: the password is right, and it now waits for the code
                    raise KeyedError("unifiErrMfa", "This UniFi account uses two-factor sign-in. Use an API key made on the console, or a local admin without it.") from None
                refused = refused or exc.code in (401, 403) or (exc.code == 400 and path == "/api/login")
                if path == "/api/login" and not refused:
                    raise
        raise KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")

    def rows(self, what: str) -> list[dict[str, Any]]:
        """The rows of stat/<what>: sta, device, health or rogueap."""
        try:
            with self._opener.open(urllib.request.Request(self._base + self._prefix + what, headers=self._headers), timeout=self._timeout) as r:
                data = json.loads(r.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            if self._by_key and exc.code in (401, 403):
                raise KeyedError("unifiErrKey", "UniFi refused the API key. Make the key on the console itself, not on unifi.ui.com.") from None
            raise
        return [x for x in (data.get("data") if isinstance(data, dict) else None) or [] if isinstance(x, dict)]


def signal_dbm(row: dict[str, Any]) -> float | None:
    """UniFi's "rssi" is the distance to the noise and positive; "signal" is in dBm."""
    for key in ("signal", "rssi"):
        v = to_float(row.get(key))
        if v is not None and v < 0:
            return int(v) if v == int(v) else v
    return None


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
    } for st in console.rows("sta")]
    try:
        devices = console.rows("device")
        out["aps"] = [{
            "mac": str(dv.get("mac") or "").upper(),
            "name": str(dv.get("name") or dv.get("model") or "").strip(),
            "ip": str(dv.get("ip") or "").strip(),
            "model": str(dv.get("model") or "").strip(),
            "clients": int(dv.get("num_sta") or 0),
        } for dv in devices]
        gateway = next((d for d in devices if d.get("type") in ("udm", "ugw", "uxg")), None)
        if gateway:
            out.update({"name": str(gateway.get("name") or ""), "version": str(gateway.get("displayable_version") or gateway.get("version") or "")})
    except Exception:
        pass
    try:
        wan = next((h for h in console.rows("health") if h.get("subsystem") == "wan"), None)
        if wan:
            out["wan"] = {"rxMbps": round(float(wan.get("rx_bytes-r") or 0) * 8 / 1_000_000, 2), "txMbps": round(float(wan.get("tx_bytes-r") or 0) * 8 / 1_000_000, 2),
                          "up": str(wan.get("status") or "").lower() == "ok"}
    except Exception:
        pass
    return out


def _saved_consoles(settings: dict[str, Any]) -> list[tuple[dict[str, Any], UnifiConsole | None]]:
    """The active UniFi devices of the Network devices card; None where the sign-in failed."""
    from lannoc_network_devices import devices  # it imports this module's reader through lannoc_alt_router
    out: list[tuple[dict[str, Any], UnifiConsole | None]] = []
    for row in devices(settings or {}):
        if row["type"] == "unifi" and row["enabled"]:
            try:
                out.append((row, UnifiConsole(row["host"], row["port"], row["https"], row["verifySsl"], row["user"] or "admin", row["password"])))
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
