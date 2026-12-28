#!/usr/bin/env python3
"""
Lightweight, zero-dependency ASUSWRT / AiMesh HTTP JSON API (`appGet.cgi`) client.

Reads optional configuration from environment variables:
  ASUS_HOST         Router IP/hostname (empty = integration disabled)
  ASUS_PORT         Web UI port (default: 8443 when ASUS_HTTPS=true, else 80)
  ASUS_HTTPS        "true" | "false" (default: "true")
  ASUS_VERIFY_SSL   "true" | "false" (default: "false" for self-signed router cert)
  ASUS_USER         Router admin username (default: "admin")
  ASUS_PASS         Router admin password
  ASUS_TIMEOUT_SEC  HTTP timeout in seconds (default: "6.0")
  ASUS_AUTO_ROAM    "true" | "false" (default: "true" — auto-update Wi-Fi AP parent on roam)
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from z9_client_sync import device_said, login_refused, not_this_service
from z9_common import KeyedError, open_url, service_refused, url_host

USER_AGENT = "asusrouter-Android-DUTUtil-1.0.0.245"
MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
NETDEV_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("wan", "INTERNET_rx", "INTERNET_tx"),
    ("wired", "WIRED_rx", "WIRED_tx"),
    ("wifi2g", "WIRELESS0_rx", "WIRELESS0_tx"),
    ("wifi5g", "WIRELESS1_rx", "WIRELESS1_tx"),
)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _norm_mac(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    clean = raw.strip().upper().replace("-", ":")
    if MAC_RE.match(clean) and clean not in ("00:00:00:00:00:00", "FF:FF:FF:FF:FF:FF"):
        return clean
    return None


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        if isinstance(val, str):
            s = val.strip()
            if s.lower().startswith("0x"):
                return int(s, 16)
            return int(round(float(s)))
        return int(round(float(val)))
    except (ValueError, TypeError):
        return None


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        if isinstance(val, str):
            s = val.strip()
            # Handle strings like "866.7 Mbps" or "-54 dBm"
            m = re.search(r"-?\d+(?:\.\d+)?", s)
            if not m:
                return None
            return float(m.group(0))
        return float(val)
    except (ValueError, TypeError):
        return None


def _parse_asus_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        return {}
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        try:  # some firmware leaves trailing commas
            obj = json.loads(re.sub(r",\s*([}\]])", r"\1", text))
        except json.JSONDecodeError:
            raise not_this_service("ASUS") from None
    return obj if isinstance(obj, dict) else {"value": obj}


def _brackets(raw: Any) -> str:
    """An nvram list with its "<" and ">": some firmware sends them as "&#60" and "&#62", also without the semicolon."""
    return re.sub(r"&#(60|62);?", lambda m: chr(int(m[1])), raw) if isinstance(raw, str) else ""


def _format_uptime(secs: int) -> str:
    days, rem = divmod(max(0, secs), 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _band_from_iswl(is_wl: Any, band_hint: str | None = None) -> tuple[bool, str]:
    if band_hint:
        bh = band_hint.upper()
        if "6G" in bh:
            return True, "6 GHz"
        if "5G" in bh:
            return True, "5 GHz"
        if "2G" in bh:
            return True, "2.4 GHz"
    code = str(is_wl).strip() if is_wl is not None else "0"
    if code == "1":
        return True, "2.4 GHz"
    if code == "2":
        return True, "5 GHz"
    if code == "3":
        return True, "5/6 GHz"
    return False, ""


def _parse_dhcp_staticlist(raw: Any) -> dict[str, dict[str, str]]:
    """Parse ASUSWRT nvram `dhcp_staticlist` (`<MAC>IP>DNS server>Name<...`, older firmware without the
    DNS server) into `{MAC: {ip, name}}`."""
    out: dict[str, dict[str, str]] = {}
    for entry in _brackets(raw).split("<"):
        clean = entry.strip()
        if not clean:
            continue
        parts = clean.split(">")
        mac = _norm_mac(parts[0]) if parts else None
        if not mac:
            continue
        ip = parts[1].strip() if len(parts) >= 2 else ""
        name = parts[3 if len(parts) >= 4 else 2].strip() if len(parts) >= 3 else ""
        out[mac] = {"ip": ip, "name": name}
    return out


def _parse_vts_rulelist(raw: Any, enabled_val: Any) -> list[dict[str, str]]:
    """Parse ASUSWRT nvram `vts_rulelist` (`<Name>PortRange>IP>LocalPort>Proto<...`)."""
    if str(enabled_val if enabled_val is not None else "").strip() == "0":
        return []
    rules: list[dict[str, str]] = []
    for entry in _brackets(raw).split("<"):
        clean = entry.strip()
        if not clean:
            continue
        parts = clean.split(">")
        if len(parts) < 3:
            continue
        name = parts[0].strip()
        ext_port = parts[1].strip()
        int_ip = parts[2].strip()
        int_port = (parts[3].strip() if len(parts) >= 4 else "") or ext_port
        proto = (parts[4].strip().upper() if len(parts) >= 5 else "") or "TCP"
        if not int_ip and not ext_port:
            continue
        rules.append({
            "name": name,
            "extPort": ext_port,
            "intIp": int_ip,
            "intPort": int_port,
            "proto": proto,
        })
    return rules


@dataclass
class AsusConfig:
    host: str = ""
    https: bool = True
    port: int = 8443
    verify_ssl: bool = False
    user: str = "admin"
    password: str = ""
    timeout_sec: float = 6.0
    auto_roam: bool = True

    @classmethod
    def from_env(cls) -> "AsusConfig":
        https = _env_bool("ASUS_HTTPS", True)
        port_raw = os.environ.get("ASUS_PORT", "").strip()
        port = int(port_raw) if port_raw.isdigit() else (8443 if https else 80)
        timeout_raw = os.environ.get("ASUS_TIMEOUT_SEC", "6.0").strip()
        try:
            timeout = max(2.0, float(timeout_raw))
        except ValueError:
            timeout = 6.0
        return cls(
            host=os.environ.get("ASUS_HOST", "").strip(),
            https=https,
            port=port,
            verify_ssl=_env_bool("ASUS_VERIFY_SSL", False),
            user=(os.environ.get("ASUS_USER") or "admin").strip(),
            password=os.environ.get("ASUS_PASS", ""),
            timeout_sec=timeout,
            auto_roam=_env_bool("ASUS_AUTO_ROAM", True),
        )


class AsusAuthError(KeyedError):
    """The router did not let Z9 in."""


# What /login.cgi says in "error_status". It counts wrong passwords: after 5 it locks for some minutes, after 10 for good.
_LOGIN_ERRORS = {
    "3": ("vndErrLogin", str(login_refused())),
    "7": ("routerErrLocked", "The router has locked its sign-in for a few minutes because of too many wrong passwords. Check the password, then wait before you try again."),
    "9": ("routerErrBusy", "Someone else is signed in to the router right now. Sign out there, or try again later."),
    "10": ("routerErrCaptcha", "The router asks for a captcha after wrong passwords. Sign in to it once with a browser, then try again."),
    "11": ("routerErrReset", "The router has locked its sign-in after 10 wrong passwords. ASUS opens it again only with a factory reset."),
}
_NEEDS_THE_USER = ("3", "7", "10", "11")
# The refusals a new try would make worse, by router and sign-in: nothing asks again by itself, only forget_refusal() does.
_refused: dict[str, AsusAuthError] = {}


class AsusClient:
    """Thread-safe HTTP JSON client for ASUSWRT `/login.cgi` and `/appGet.cgi`."""

    def __init__(self, cfg: AsusConfig | None = None) -> None:
        self.cfg = cfg or AsusConfig.from_env()
        self._lock = threading.Lock()
        self._token: str | None = None
        self._prev_cpu: dict[str, tuple[int, int]] | None = None
        self._prev_netdev: tuple[float, int, int] | None = None
        self._prev_netdev_all: tuple[float, dict[str, tuple[int, int]]] | None = None
        self._cpu_hook: str | None = None
        self._mem_hook: str | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self.cfg.host and self.cfg.user and self.cfg.password)

    def update_config(self, cfg: AsusConfig) -> None:
        with self._lock:
            self.cfg = cfg
            self._token = None
            self._prev_cpu = None
            self._prev_netdev = None
            self._prev_netdev_all = None
            self._cpu_hook = None
            self._mem_hook = None

    def _sign_in_id(self) -> str:
        return hashlib.sha256(f"{self.base_url}\n{self.cfg.user}\n{self.cfg.password}".encode("utf-8")).hexdigest()

    def forget_refusal(self) -> None:
        """Before a try that the user asked for: a refused password may be asked once more."""
        _refused.pop(self._sign_in_id(), None)

    @property
    def base_url(self) -> str:
        scheme = "https" if self.cfg.https else "http"
        return f"{scheme}://{url_host(self.cfg.host)}:{self.cfg.port}"

    def _http_post(self, path: str, form_data: dict[str, str], with_token: bool) -> tuple[int, str, list[str]]:
        url = f"{self.base_url}{path}"
        encoded = urllib.parse.urlencode(form_data).encode("utf-8")
        headers = {
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"{self.base_url}/Main_Login.asp",
        }
        if with_token and self._token:
            headers["Cookie"] = f"asus_token={self._token}"

        req = urllib.request.Request(url, data=encoded, headers=headers, method="POST")
        try:
            with open_url(req, self.cfg.timeout_sec, insecure=not self.cfg.verify_ssl) as resp:  # never follows a redirect
                raw = resp.read().decode("utf-8", errors="replace")
                set_cookies = resp.headers.get_all("Set-Cookie") or []
                return resp.status, raw, set_cookies
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace") if err.fp else ""
            return err.code, body, []

    def login(self) -> str:
        if not self.is_configured:
            raise AsusAuthError("errPasswordMissing", "Enter the password of ASUS.", {"service": "ASUS"})
        before = _refused.get(self._sign_in_id())
        if before is not None:
            raise before

        creds = f"{self.cfg.user}:{self.cfg.password}".encode("utf-8")
        b64_auth = base64.b64encode(creds).decode("ascii")
        status, raw, set_cookies = self._http_post(
            "/login.cgi", {"login_authorization": b64_auth}, with_token=False
        )
        if status >= 400:
            raise service_refused("ASUS", status, "")

        parsed = _parse_asus_json(raw)
        code = str(parsed.get("error_status") or "0")
        if code != "0":
            if code not in _LOGIN_ERRORS:
                raise device_said("ASUS", f"error_status={code}")
            exc = AsusAuthError(*_LOGIN_ERRORS[code])
            if code in _NEEDS_THE_USER:
                _refused[self._sign_in_id()] = exc
            raise exc

        token = parsed.get("asus_token")
        if not token:
            for hdr in set_cookies:
                m = re.search(r"asus_token=([^;,\s]+)", hdr)
                if m:
                    token = m.group(1)
                    break

        if not token or token == "null":
            raise not_this_service("ASUS")

        self._token = str(token)
        return self._token

    def _query_hook_locked(self, hook_expr: str) -> dict[str, Any]:
        if not self._token:
            self.login()

        for attempt in range(2):
            status, raw, _ = self._http_post("/appGet.cgi", {"hook": hook_expr}, with_token=True)
            if status in (401, 403):
                self._token = None
                if attempt == 0:
                    self.login()
                    continue
                raise AsusAuthError(*_LOGIN_ERRORS["3"])

            if status >= 400:
                raise service_refused("ASUS", status, "")

            data = _parse_asus_json(raw)
            err_st = data.get("error_status")
            if err_st is not None and str(err_st) not in ("", "0"):
                self._token = None
                if attempt == 0:
                    self.login()
                    continue
                raise device_said("ASUS", f"error_status={err_st}")
            return data
        return {}

    def guest_networks(self) -> list[tuple[str, str, tuple[str, int]]]:
        """(name, password, where it is kept) of every guest network. Firmware 3.0.0.6 keeps them in profiles ("apg") and copies
        them to the radios ("wl"), so there the radio's copy is left out. So are open networks and slots never used: no password to change."""
        radios = [f"wl{unit}.{sub}" for unit in range(4) for sub in range(1, 4)]
        names = [f"{r}_{f}" for r in radios for f in ("ssid", "wpa_psk")] + [f"apg{n}_{f}" for n in range(1, 13) for f in ("ssid", "security")]
        with self._lock:
            got = {k: html.unescape(_brackets(v)) for k, v in self._query_hook_locked(";".join(f"nvram_get({n})" for n in names)).items()}
        profiles = []
        for n in range(1, 13):
            rows = [r.split(">") for r in got.get(f"apg{n}_security", "").split("<") if r]
            if got.get(f"apg{n}_ssid"):
                profiles.append((got[f"apg{n}_ssid"], next((r[3] for r in rows if len(r) > 3 and r[3]), ""), ("apg", n)))
        known = {p[0] for p in profiles}
        return profiles + [(got[f"{r}_ssid"], got[f"{r}_wpa_psk"], (r, 0)) for r in radios if got.get(f"{r}_ssid") and got.get(f"{r}_wpa_psk") and got[f"{r}_ssid"] not in known]

    def set_guest_password(self, where: list[tuple[str, int]], password: str) -> None:
        """Saves the password for those guest networks and restarts the router's Wi-Fi."""
        with self._lock:
            form, restart = {"action_mode": "apply"}, "restart_wireless"
            apgs = [n for kind, n in where if kind == "apg"]
            if apgs:
                if re.search("[<>]", password):  # they part the fields of a profile
                    raise KeyedError("guestErrPassword", "A Wi-Fi password has 8 to 63 characters: letters without accents, numbers and symbols.")
                now = self._query_hook_locked(";".join(["nvram_get(sdn_rl)", *(f"nvram_get(apg{n}_security)" for n in apgs)]))
                sdns = [r.split(">") for r in _brackets(now.get("sdn_rl")).split("<") if r]
                for n in apgs:
                    rows = [r.split(">") for r in _brackets(now.get(f"apg{n}_security")).split("<") if r]
                    form[f"apg{n}_security"] = "".join("<" + ">".join([*r[:3], password, *r[4:]] if len(r) > 3 else r) for r in rows)
                    restart += f";restart_sdn {next((s[0] for s in sdns if len(s) > 5 and s[5] == str(n)), n)}"
            form.update({f"{radio}_wpa_psk": password for radio, _ in where if radio != "apg"})
            form["rc_service"] = restart
            if not self._token:
                self.login()
            status, raw, _ = self._http_post("/applyapp.cgi", form, with_token=True)
            if status >= 400:
                raise service_refused("ASUS", status, "")
            said = _parse_asus_json(raw)
            if str(said.get("error_status") or "0") != "0":
                self._token = None
                raise device_said("ASUS", f"error_status={said['error_status']}")

    def _safe_hook(self, hook_expr: str) -> dict[str, Any]:
        try:
            return self._query_hook_locked(hook_expr)
        except AsusAuthError:
            raise
        except Exception:
            return {}

    def _fetch_cpu_hook(self) -> dict[str, Any]:
        candidates = [self._cpu_hook] if self._cpu_hook else ["cpu_usage(appobj)", "cpu_usage()"]
        for expr in candidates:
            resp = self._safe_hook(expr)
            inner = resp.get("cpu_usage", resp)
            if isinstance(inner, str):
                try:
                    inner = _parse_asus_json(inner)
                except Exception:
                    inner = {}
            if isinstance(inner, dict) and any("total" in str(k).lower() or "usage" in str(k).lower() for k in inner):
                self._cpu_hook = expr
                return resp
        return {}

    def _fetch_mem_hook(self) -> dict[str, Any]:
        candidates = [self._mem_hook] if self._mem_hook else ["memory_usage(appobj)", "memory_usage()"]
        for expr in candidates:
            resp = self._safe_hook(expr)
            inner = resp.get("memory_usage", resp)
            if isinstance(inner, str):
                try:
                    inner = _parse_asus_json(inner)
                except Exception:
                    inner = {}
            if isinstance(inner, dict) and any(k in inner for k in ("mem_total", "total", "memTotal")):
                self._mem_hook = expr
                return resp
        return {}

    def _compute_cpu_detail(self, raw_cpu: dict[str, Any]) -> tuple[float | None, list[float]]:
        inner = raw_cpu.get("cpu_usage") if "cpu_usage" in raw_cpu else raw_cpu
        if isinstance(inner, str):
            try:
                inner = _parse_asus_json(inner)
            except Exception:
                return None, []
        if not isinstance(inner, dict):
            return None, []

        curr: dict[str, tuple[int, int]] = {}
        for k, v in inner.items():
            m = re.match(r"^(cpu_?\d*)_total$", str(k))
            if m:
                prefix = m.group(1)
                tot = _to_int(v)
                use = _to_int(inner.get(f"{prefix}_usage"))
                if tot is not None and use is not None:
                    curr[prefix] = (tot, use)

        if not curr:
            return None, []

        prev = self._prev_cpu
        self._prev_cpu = curr
        if not prev:
            return None, []

        def _core_idx(name: str) -> int | None:
            digits = re.sub(r"^cpu_?", "", name)
            return int(digits) if digits.isdigit() else None

        numbered_cores = sorted(
            (k for k in curr if _core_idx(k) is not None),
            key=lambda k: _core_idx(k) or 0,
        )
        agg_cores = numbered_cores if numbered_cores else (["cpu"] if "cpu" in curr else [])

        d_tot = 0
        d_use = 0
        for core in agg_cores:
            if core in prev:
                tot, use = curr[core]
                ptot, puse = prev[core]
                if tot > ptot and use >= puse:
                    d_tot += tot - ptot
                    d_use += use - puse
        if d_tot <= 0:
            return None, []

        total_pct = round(max(0.0, min(100.0, (d_use / d_tot) * 100.0)), 1)
        per_core: list[float] = []
        for core in numbered_cores:
            if core not in prev:
                continue
            tot, use = curr[core]
            ptot, puse = prev[core]
            if tot > ptot and use >= puse:
                per_core.append(round(max(0.0, min(100.0, ((use - puse) / (tot - ptot)) * 100.0)), 1))
            elif tot == ptot:
                per_core.append(0.0)
        return total_pct, per_core

    def _compute_cpu_pct(self, raw_cpu: dict[str, Any]) -> float | None:
        total_pct, _ = self._compute_cpu_detail(raw_cpu)
        return total_pct

    def _compute_mem(self, raw_mem: dict[str, Any]) -> tuple[float | None, int | None, int | None]:
        inner = raw_mem.get("memory_usage") if "memory_usage" in raw_mem else raw_mem
        if isinstance(inner, str):
            try:
                inner = _parse_asus_json(inner)
            except Exception:
                return None, None, None
        if not isinstance(inner, dict):
            return None, None, None
        tot_kb = _to_int(inner.get("mem_total") or inner.get("total") or inner.get("memTotal"))
        used_kb = _to_int(inner.get("mem_used") if inner.get("mem_used") is not None else (inner.get("used") if inner.get("used") is not None else inner.get("memUsed")))
        free_kb = _to_int(inner.get("mem_free") if inner.get("mem_free") is not None else (inner.get("free") if inner.get("free") is not None else inner.get("memFree")))
        if used_kb is None and tot_kb is not None and free_kb is not None:
            used_kb = max(0, tot_kb - free_kb)
        if not tot_kb or used_kb is None:
            return None, None, None
        pct = round(max(0.0, min(100.0, (used_kb / tot_kb) * 100.0)), 1)
        return pct, int(round(used_kb / 1024)), int(round(tot_kb / 1024))

    def _compute_wan_rates(self, raw_netdev: dict[str, Any]) -> tuple[float | None, float | None]:
        inner = raw_netdev.get("netdev") if isinstance(raw_netdev.get("netdev"), dict) else raw_netdev
        if not isinstance(inner, dict):
            return None, None
        rx_b = _to_int(inner.get("INTERNET_rx"))
        tx_b = _to_int(inner.get("INTERNET_tx"))
        if rx_b is None or tx_b is None:
            return None, None

        now = time.monotonic()
        prev = self._prev_netdev
        self._prev_netdev = (now, rx_b, tx_b)
        if not prev:
            return None, None

        dt = now - prev[0]
        if dt <= 0.2:
            return None, None
        d_rx = rx_b - prev[1]
        d_tx = tx_b - prev[2]
        if d_rx < 0 or d_tx < 0:
            return None, None
        rx_mbps = round((d_rx * 8) / (dt * 1_000_000), 2)
        tx_mbps = round((d_tx * 8) / (dt * 1_000_000), 2)
        return rx_mbps, tx_mbps

    def _compute_multi_rates(self, raw_netdev: dict[str, Any]) -> dict[str, dict[str, float | None]]:
        empty: dict[str, dict[str, float | None]] = {
            name: {"rxMbps": None, "txMbps": None} for name, _, _ in NETDEV_GROUPS
        }
        inner = raw_netdev.get("netdev") if isinstance(raw_netdev.get("netdev"), dict) else raw_netdev
        if not isinstance(inner, dict):
            return empty

        curr: dict[str, tuple[int, int]] = {}
        for name, rx_key, tx_key in NETDEV_GROUPS:
            rx_b = _to_int(inner.get(rx_key))
            tx_b = _to_int(inner.get(tx_key))
            if rx_b is not None and tx_b is not None:
                curr[name] = (rx_b, tx_b)

        if not curr:
            return empty

        now = time.monotonic()
        prev = self._prev_netdev_all
        self._prev_netdev_all = (now, curr)
        if not prev:
            return empty

        dt = now - prev[0]
        if dt <= 0.2:
            return empty

        prev_map = prev[1]
        out: dict[str, dict[str, float | None]] = {
            name: {"rxMbps": None, "txMbps": None} for name, _, _ in NETDEV_GROUPS
        }
        for name, (rx_b, tx_b) in curr.items():
            if name not in prev_map:
                continue
            prx, ptx = prev_map[name]
            d_rx = rx_b - prx
            d_tx = tx_b - ptx
            if d_rx >= 0 and d_tx >= 0:
                out[name] = {
                    "rxMbps": round((d_rx * 8) / (dt * 1_000_000), 2),
                    "txMbps": round((d_tx * 8) / (dt * 1_000_000), 2),
                }
        return out

    def _parse_temps(self, raw_temp: dict[str, Any]) -> dict[str, float]:
        temps: dict[str, float] = {}
        inner = raw_temp.get("get_temperature") if "get_temperature" in raw_temp else raw_temp
        if isinstance(inner, dict):
            for k, v in inner.items():
                if k == "error_status":
                    continue
                val = _to_float(v)
                if val is not None and 0.0 < val < 200.0:
                    temps[str(k).strip()] = round(val, 1)
                elif val is not None and 1000.0 <= val <= 150000.0:
                    temps[str(k).strip()] = round(val / 1000.0, 1)
        return temps

    def fetch_live_stats(self) -> dict[str, Any]:
        """Query live router throughput, per-core CPU, memory, uptime, and temperatures."""
        with self._lock:
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            epoch_ms = int(time.time() * 1000)

            net_resp = self._query_hook_locked("netdev(appobj)")
            cpu_resp = self._fetch_cpu_hook()
            mem_resp = self._fetch_mem_hook()
            up_resp = self._safe_hook("uptime()")
            temp_resp = self._safe_hook("get_temperature()")

            rates = self._compute_multi_rates(net_resp)
            cpu_pct, cpu_cores = self._compute_cpu_detail(cpu_resp)
            mem_pct, mem_used_mb, mem_total_mb = self._compute_mem(mem_resp)

            uptime_sec: int | None = None
            up_str = str(up_resp.get("uptime") or "")
            up_match = re.search(r"(\d+)\s+secs", up_str)
            if up_match:
                uptime_sec = int(up_match.group(1))
            uptime_human = _format_uptime(uptime_sec) if uptime_sec is not None else ""

            temps = self._parse_temps(temp_resp)

            return {
                "ts": now_iso,
                "epochMs": epoch_ms,
                "wan": rates["wan"],
                "wired": rates["wired"],
                "wifi2g": rates["wifi2g"],
                "wifi5g": rates["wifi5g"],
                "cpuPct": cpu_pct,
                "cpuCores": cpu_cores,
                "memPct": mem_pct,
                "memUsedMb": mem_used_mb,
                "memTotalMb": mem_total_mb,
                "uptimeHuman": uptime_human,
                "temps": temps,
            }

    def fetch_snapshot(self) -> dict[str, Any]:
        """Query client list, AiMesh topology, and router telemetry in one locked cycle."""
        with self._lock:
            now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

            cl_resp = self._query_hook_locked("get_clientlist()")
            cfg_resp = self._safe_hook("get_cfg_clientlist()")
            all_resp = self._safe_hook("get_allclientlist()")

            # Parse AiMesh nodes & BSSID -> AP MAC map
            aimesh_nodes: list[dict[str, Any]] = []
            bssid_to_ap_mac: dict[str, str] = {}
            cfg_raw = cfg_resp.get("get_cfg_clientlist")
            if isinstance(cfg_raw, list):
                for item in cfg_raw:
                    if not isinstance(item, dict):
                        continue
                    node_mac = _norm_mac(item.get("mac"))
                    if not node_mac:
                        continue
                    aimesh_nodes.append({
                        "mac": node_mac,
                        "ip": str(item.get("ip") or "").strip(),
                        "model": str(item.get("ui_model_name") or item.get("model_name") or "").strip(),
                        "alias": str(item.get("alias") or "").strip(),
                        "fwver": str(item.get("fwver") or "").strip(),
                        "online": str(item.get("online") or "0") == "1",
                    })
                    bssid_to_ap_mac[node_mac] = node_mac
                    for bkey in ("ap2g", "ap5g", "ap5g1", "ap6g", "apdwb"):
                        bmac = _norm_mac(item.get(bkey))
                        if bmac:
                            bssid_to_ap_mac[bmac] = node_mac
                    wmacs = item.get("wired_mac")
                    if isinstance(wmacs, list):
                        for wm in wmacs:
                            nwm = _norm_mac(wm)
                            if nwm:
                                bssid_to_ap_mac[nwm] = node_mac

            # Parse per-AP wireless client map from get_allclientlist (AiMesh roaming)
            all_client_ap: dict[str, tuple[str, str]] = {}
            all_raw = all_resp.get("get_allclientlist")
            if isinstance(all_raw, dict):
                for ap_key, bands_obj in all_raw.items():
                    raw_ap_mac = _norm_mac(ap_key)
                    if not raw_ap_mac or not isinstance(bands_obj, dict):
                        continue
                    canon_ap = bssid_to_ap_mac.get(raw_ap_mac, raw_ap_mac)
                    for band_key, clients_obj in bands_obj.items():
                        if not isinstance(clients_obj, dict):
                            continue
                        for cmac_raw in clients_obj.keys():
                            cmac = _norm_mac(cmac_raw)
                            if cmac:
                                all_client_ap[cmac] = (canon_ap, str(band_key))

            # Parse get_clientlist
            clients: dict[str, dict[str, Any]] = {}
            cl_raw = cl_resp.get("get_clientlist")
            if isinstance(cl_raw, dict):
                for key, val in cl_raw.items():
                    if not isinstance(val, dict):
                        continue
                    mac = _norm_mac(val.get("mac") or key)
                    if not mac:
                        continue
                    ap_info = all_client_ap.get(mac)
                    pap_raw = _norm_mac(val.get("_amesh_papMac"))
                    ap_mac = ap_info[0] if ap_info else (bssid_to_ap_mac.get(pap_raw, pap_raw) if pap_raw else None)
                    band_hint = ap_info[1] if ap_info else None
                    wl_raw = val["isWL"] if "isWL" in val else val.get("wireless")
                    is_wl, band_label = _band_from_iswl(wl_raw, band_hint)
                    if ap_info and not is_wl:
                        is_wl, band_label = _band_from_iswl("2", band_hint)

                    online_val = val.get("isOnline") if "isOnline" in val else val.get("online", "0")
                    online = str(online_val).strip() == "1"

                    rssi = _to_int(val.get("rssi") if "rssi" in val else val.get("signal"))
                    if rssi == 0:
                        rssi = None

                    clients[mac] = {
                        "mac": mac,
                        "ip": str(val.get("ip") or "").strip(),
                        "name": str(val.get("name") or "").strip(),
                        "nickName": str(val.get("nickName") or val.get("nick_name") or "").strip(),
                        "online": online,
                        "isWireless": is_wl,
                        "band": band_label,
                        "rssi": rssi,
                        "txMbps": _to_float(val.get("curTx")),
                        "rxMbps": _to_float(val.get("curRx")),
                        "apMac": ap_mac,
                        "vendor": str(val.get("vendor") or "").strip(),
                    }

            # Optional telemetry hooks (isolated so unsupported hooks are ignored)
            up_resp = self._safe_hook("uptime()")
            cpu_resp = self._fetch_cpu_hook()
            mem_resp = self._fetch_mem_hook()
            net_resp = self._safe_hook("netdev(appobj)")
            nv_resp = self._safe_hook(
                "nvram_get(wan0_ipaddr);nvram_get(wan0_state_t);nvram_get(wan1_state_t);nvram_get(sw_mode);"
                "nvram_get(productid);nvram_get(firmver);nvram_get(buildno)"
            )
            audit_resp = self._safe_hook(
                "nvram_get(dhcp_staticlist);nvram_get(vts_rulelist);"
                "nvram_get(vts_enable_x);nvram_get(dhcp_start);nvram_get(dhcp_end)"
            )

            uptime_sec: int | None = None
            up_str = str(up_resp.get("uptime") or "")
            up_match = re.search(r"(\d+)\s+secs", up_str)
            if up_match:
                uptime_sec = int(up_match.group(1))

            cpu_pct = self._compute_cpu_pct(cpu_resp)
            mem_pct, mem_used_mb, mem_total_mb = self._compute_mem(mem_resp)
            wan_rx_mbps, wan_tx_mbps = self._compute_wan_rates(net_resp)
            # None: the router did not say. That is not the same as "nothing is forwarded" or "the line is down".
            static_macs = _parse_dhcp_staticlist(audit_resp["dhcp_staticlist"]) if "dhcp_staticlist" in audit_resp else None
            port_forwards = _parse_vts_rulelist(audit_resp["vts_rulelist"], audit_resp.get("vts_enable_x")) if "vts_rulelist" in audit_resp else None
            lines = [str(nv_resp[k]) for k in ("wan0_state_t", "wan1_state_t") if nv_resp.get(k) not in (None, "")]
            as_router = str(nv_resp.get("sw_mode") or "1") == "1"  # as an access point or repeater it has no internet line of its own
            dhcp_pool = {
                "start": str(audit_resp.get("dhcp_start") or "").strip(),
                "end": str(audit_resp.get("dhcp_end") or "").strip(),
            }

            model = str(nv_resp.get("productid") or (aimesh_nodes[0]["model"] if aimesh_nodes else "ASUS Router")).strip()
            firmver = str(nv_resp.get("firmver") or "").strip()
            buildno = str(nv_resp.get("buildno") or "").strip()
            fwver = f"{firmver}_{buildno}".strip("_") or (aimesh_nodes[0]["fwver"] if aimesh_nodes else "")

            router_summary = {
                "model": model,
                "fwver": fwver,
                "wanIp": str(nv_resp.get("wan0_ipaddr") or "").strip(),
                "wanConnected": "2" in lines if lines and as_router else None,
                "apMode": not as_router,
                "uptimeSec": uptime_sec,
                "uptimeHuman": _format_uptime(uptime_sec) if uptime_sec is not None else "",
                "cpuPct": cpu_pct,
                "memPct": mem_pct,
                "memUsedMb": mem_used_mb,
                "memTotalMb": mem_total_mb,
                "wanRxMbps": wan_rx_mbps,
                "wanTxMbps": wan_tx_mbps,
                "aimeshOnline": sum(1 for a in aimesh_nodes if a["online"]),
                "aimeshTotal": len(aimesh_nodes),
                "dhcpPool": dhcp_pool,
                "staticMacs": static_macs,
                "portForwards": port_forwards,
                "syncedAt": now_iso,
            }

            return {
                "ok": True,
                "syncedAt": now_iso,
                "router": router_summary,
                "aimeshNodes": aimesh_nodes,
                "clients": clients,
            }

    def test_connection(self, cfg_override: AsusConfig | None = None) -> dict[str, Any]:
        """Verify router authentication and fetch basic device telemetry."""
        client = AsusClient(cfg_override) if cfg_override is not None else self
        with client._lock:
            if not client.is_configured:
                raise AsusAuthError("errPasswordMissing", "Enter the password of ASUS.", {"service": "ASUS"})
            client._token = None
            client.forget_refusal()
            client.login()

            up_resp = client._safe_hook("uptime()")
            cfg_resp = client._safe_hook("get_cfg_clientlist()")
            nv_resp = client._safe_hook(
                "nvram_get(productid);nvram_get(firmver);nvram_get(buildno)"
            )

            uptime_sec: int | None = None
            up_str = str(up_resp.get("uptime") or "")
            up_match = re.search(r"(\d+)\s+secs", up_str)
            if up_match:
                uptime_sec = int(up_match.group(1))
            uptime_human = _format_uptime(uptime_sec) if uptime_sec is not None else ""

            aimesh_raw = cfg_resp.get("get_cfg_clientlist")
            aimesh_items = (
                [item for item in aimesh_raw if isinstance(item, dict)]
                if isinstance(aimesh_raw, list)
                else []
            )
            aimesh_total = len(aimesh_items)
            aimesh_online = sum(1 for item in aimesh_items if str(item.get("online") or "0") == "1")
            first_am = aimesh_items[0] if aimesh_items else {}

            model = str(
                nv_resp.get("productid")
                or first_am.get("ui_model_name")
                or first_am.get("model_name")
                or "ASUS Router"
            ).strip()
            firmver = str(nv_resp.get("firmver") or "").strip()
            buildno = str(nv_resp.get("buildno") or "").strip()
            fwver = f"{firmver}_{buildno}".strip("_") or str(first_am.get("fwver") or "").strip()

            return {
                "ok": True,
                "model": model,
                "fwver": fwver,
                "uptimeHuman": uptime_human,
                "aimeshOnline": aimesh_online,
                "aimeshTotal": aimesh_total,
            }
