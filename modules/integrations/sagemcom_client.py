#!/usr/bin/env python3
"""
Lightweight, zero-dependency Sagemcom F-3896 (and F@st /ws) Cable Modem client.

Implements:
  - Sagemcom `/ws` JSON-RPC session login (`logIn`) with SHA-512 / MD5 / MD5-nonce
  - `getValue` XPath queries for DeviceInfo & DOCSIS Downstream/Upstream channels
  - Safe non-destructive merge of DOCSIS telemetry onto the modem node in `topology.json`
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import random
import re
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from z9_client_sync import (ask_device, client_state, device_said, find_node, form, http_status, login_refused, not_set_up,
                                not_this_service, only_one, sync_one, test_secret, typed)
from z9_common import KeyedError, ipv6_literal, put_address, url_host

SERVICE = "Sagemcom"
_METHODS: dict[tuple[str, int, str], str] = {}  # which hash a modem took: a second guess counts as a wrong password there
_NAMES = ("sagemcom", "f-3896", "3896", "f-266", "f@st 266", "fast 266", "f-5670", "5670", "f@st 5670", "fast 5670")

HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")


def validate_sagemcom_host(raw_host: Any) -> str:
    if not isinstance(raw_host, str):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    host = raw_host.strip()
    if not host:
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    if v6 := ipv6_literal(host):
        return v6
    if any(ch.isspace() for ch in host) or any(ch in host for ch in ("/", "?", "#", "@", "\\", ":")):
        raise KeyedError("shErrHost", "Sagemcom: type only an IP address or a host name, without http://, a port or a path.", {"name": "Sagemcom"})
    try:
        ipaddress.IPv4Address(host)
        return host
    except ValueError:
        pass
    if not HOSTNAME_RE.match(host) or ".." in host:
        raise KeyedError("shErrHost", "Sagemcom: type only an IP address or a host name, without http://, a port or a path.", {"name": "Sagemcom"})
    return host


def _parse_port(val: Any, default_port: int = 80) -> int:
    if isinstance(val, bool):
        raise KeyedError("hwErrPort", "The port must be a number from 1 to 65535.")
    try:
        p = int(val)
    except (TypeError, ValueError) as exc:
        raise KeyedError("hwErrPort", "The port must be a number from 1 to 65535.") from exc
    if p < 1 or p > 65535:
        raise KeyedError("hwErrPort", "The port must be a number from 1 to 65535.")
    return p


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


@dataclass
class SagemcomConfig:
    enabled: bool = False
    host: str = "192.168.100.1"
    port: int = 80
    https: bool = False
    verify_ssl: bool = False
    user: str = "admin"
    password: str = ""
    encryption: str = "auto"  # auto | sha512 | md5
    auto_sync_on_scan: bool = True
    timeout_sec: float = 6.0

    @classmethod
    def from_env(cls) -> "SagemcomConfig":
        raw_host = (os.environ.get("SAGEMCOM_HOST") or "192.168.100.1").strip()
        try:
            port = _parse_port(os.environ.get("SAGEMCOM_PORT", "80"), 80)
        except ValueError:
            port = 80
        https = (os.environ.get("SAGEMCOM_HTTPS") or "false").strip().lower() in ("1", "true", "yes", "on")
        return cls(
            enabled=(os.environ.get("SAGEMCOM_ENABLED") or "false").strip().lower() in ("1", "true", "yes", "on"),
            host=raw_host,
            port=port,
            https=https,
            verify_ssl=False,
            user=(os.environ.get("SAGEMCOM_USER") or "admin").strip(),
            password=(os.environ.get("SAGEMCOM_PASS") or "").strip(),
            encryption=(os.environ.get("SAGEMCOM_ENC") or "auto").strip().lower(),
            auto_sync_on_scan=(os.environ.get("SAGEMCOM_AUTO_SYNC") or "true").strip().lower() in ("1", "true", "yes", "on"),
        )


def _hash_pass(password: str, method: str) -> str:
    if method == "sha512":
        return hashlib.sha512(password.encode("utf-8")).hexdigest()
    return hashlib.md5(password.encode("utf-8")).hexdigest()


def _compute_ha1(user: str, password: str, nonce: str, method: str) -> str:
    pw_hash = _hash_pass(password, method)
    raw = f"{user}:{nonce}:{pw_hash}"
    if method == "sha512":
        return hashlib.sha512(raw.encode("utf-8")).hexdigest()
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _compute_auth_key(ha1: str, req_id: int, cnonce: int, method: str) -> str:
    raw = f"{ha1}:{req_id}:{cnonce}:JSON:/cgi/json-req"
    if method == "sha512":
        return hashlib.sha512(raw.encode("utf-8")).hexdigest()
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


class SagemcomClient:
    """Thread-safe Sagemcom `/ws` JSON-RPC client."""

    def __init__(self, cfg: SagemcomConfig | None = None) -> None:
        self._lock = threading.Lock()
        self.cfg = cfg or SagemcomConfig.from_env()

    @property
    def is_configured(self) -> bool:
        with self._lock:
            return bool(self.cfg.enabled and self.cfg.host and self.cfg.user and self.cfg.password)

    def update_config(self, cfg: SagemcomConfig) -> None:
        with self._lock:
            self.cfg = cfg

    def _post_ws(
        self,
        base_url: str,
        payload_obj: dict[str, Any],
        *,
        verify_ssl: bool,
        timeout_sec: float,
        cookie: str = "",
    ) -> tuple[dict[str, Any], str]:
        body = ("req=" + urllib.parse.quote(json.dumps(payload_obj, separators=(",", ":")))).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "LanMap-Sagemcom/1.0",
            **({"Cookie": cookie} if cookie else {}),
        }
        for ep in ("/cgi/json-req", "/ws"):  # older models know only the second
            try:
                raw, got = ask_device(SERVICE, urllib.request.Request(f"{base_url}{ep}", data=body, method="POST", headers=headers), timeout_sec, verify_ssl=verify_ssl)
            except KeyedError as exc:
                if http_status(exc) in (404, 405):
                    continue
                raise
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            pairs = [p for sc in got.get_all("Set-Cookie") or [] if "=" in (p := sc.split(";", 1)[0].strip())]
            return (data if isinstance(data, dict) else {}), "; ".join(pairs) or cookie
        raise not_this_service(SERVICE)

    @staticmethod
    def _login_error(desc: str) -> KeyedError:
        if desc == "XMO_LOGIN_RETRY_ERR":
            return KeyedError("sagErrRetry", "The modem refuses the sign-in for now. After three wrong passwords it waits a minute: check the user name and the password before you try again.")
        if desc in ("XMO_AUTHENTICATION_ERR", "XMO_UNKNOWN_USER_ERR", "XMO_ACCESS_RESTRICTION_ERR"):
            return login_refused()
        return device_said(SERVICE, desc)

    def _login_once(
        self,
        base_url: str,
        user: str,
        password: str,
        method: str,
        verify_ssl: bool,
        timeout_sec: float,
    ) -> tuple[str, str, str, str, str]:
        cnonce = random.randint(100000000, 999999999)
        req_id = 0
        ha1_init = _compute_ha1(user, password, "", method)
        auth_init = _compute_auth_key(ha1_init, req_id, cnonce, method)
        login_req = {
            "request": {
                "id": req_id,
                "session-id": "0",
                "priority": True,
                "actions": [
                    {
                        "id": 0,
                        "method": "logIn",
                        "parameters": {
                            "user": user,
                            "persistent": "true",
                            "session-options": {
                                "nss": [{"name": "gtw", "uri": "http://sagemcom.com/gateway-data"}],
                                "context-flags": {"get-content-name": True, "local-time": True},
                                "capability-depth": 2,
                                "capability-flags": {
                                    "name": True,
                                    "default-value": False,
                                    "restriction": True,
                                    "description": False,
                                },
                                "time-format": "ISO_8601",
                                "jwt-auth": "true",
                                "write-only-string": "_XMO_WRITE_ONLY_",
                                "undefined-write-only-string": "_XMO_UNDEFINED_WRITE_ONLY_",
                            },
                        },
                    }
                ],
                "cnonce": cnonce,
                "auth-key": auth_init,
            }
        }
        resp_obj, cookie = self._post_ws(
            base_url, login_req, verify_ssl=verify_ssl, timeout_sec=timeout_sec
        )
        reply = resp_obj.get("reply") if isinstance(resp_obj, dict) else None
        if not isinstance(reply, dict):
            raise not_this_service(SERVICE)
        actions = reply.get("actions") or []
        first_act = actions[0] if actions and isinstance(actions[0], dict) else {}
        err = first_act.get("error") or reply.get("error") or {}
        if isinstance(err, dict) and err.get("description") not in (None, "XMO_NO_ERR", "Applied"):
            # Challenge-response retry with server-provided nonce if present
            cbs = first_act.get("callbacks") or []
            cb_params = cbs[0].get("parameters") if cbs and isinstance(cbs[0], dict) else {}
            srv_nonce = str((cb_params or {}).get("nonce") or "").strip()
            srv_sess = str((cb_params or {}).get("id") or reply.get("session-id") or "0").strip()
            if srv_nonce:
                req_id = 1
                cnonce2 = random.randint(100000000, 999999999)
                ha1_2 = _compute_ha1(user, password, srv_nonce, method)
                auth_2 = _compute_auth_key(ha1_2, req_id, cnonce2, method)
                login_req2 = {
                    "request": {
                        "id": req_id,
                        "session-id": srv_sess,
                        "priority": True,
                        "actions": [
                            {
                                "id": 0,
                                "method": "logIn",
                                "parameters": {
                                    "user": user,
                                    "persistent": "true",
                                    "nonce": srv_nonce,
                                    "cnonce": cnonce2,
                                    "auth-key": auth_2,
                                },
                            }
                        ],
                        "cnonce": cnonce2,
                        "auth-key": auth_2,
                    }
                }
                resp2, cookie = self._post_ws(
                    base_url, login_req2, verify_ssl=verify_ssl, timeout_sec=timeout_sec, cookie=cookie
                )
                reply = resp2.get("reply") or {}
                actions = reply.get("actions") or []
                first_act = actions[0] if actions and isinstance(actions[0], dict) else {}
                err = first_act.get("error") or reply.get("error") or {}
                if isinstance(err, dict) and err.get("description") not in (None, "XMO_NO_ERR", "Applied"):
                    raise self._login_error(str(err.get("description") or ""))
                cbs2 = first_act.get("callbacks") or []
                p2 = cbs2[0].get("parameters") if cbs2 and isinstance(cbs2[0], dict) else {}
                sess_id = str((p2 or {}).get("id") or srv_sess)
                nonce_out = str((p2 or {}).get("nonce") or srv_nonce)
                auth_tok = str(((reply.get("auth") or {}).get("token")) or (p2 or {}).get("token") or "")
                return sess_id, nonce_out, cookie, ha1_2, auth_tok
            raise self._login_error(str(err.get("description") or ""))

        cbs = first_act.get("callbacks") or []
        p = cbs[0].get("parameters") if cbs and isinstance(cbs[0], dict) else {}
        sess_id = str((p or {}).get("id") or reply.get("session-id") or "0")
        nonce_out = str((p or {}).get("nonce") or "")
        auth_tok = str(((reply.get("auth") or {}).get("token")) or (p or {}).get("token") or "")
        ha1_final = _compute_ha1(user, password, nonce_out, method) if nonce_out else ha1_init
        return sess_id, nonce_out, cookie, ha1_final, auth_tok

    def _ask(self, base_url: str, session: tuple[str, str, str, str, str], req_id: int, action: dict[str, Any], method: str, verify_ssl: bool, timeout_sec: float) -> Any:
        """One action of a signed-in session: its value, or None."""
        sess_id, _nonce, cookie, ha1, auth_tok = session
        cnonce = random.randint(100000000, 999999999)
        payload = {
            "request": {
                "id": req_id,
                "session-id": sess_id,
                "priority": False,
                "actions": [{"id": 0, **action}],
                "cnonce": cnonce,
                "auth-key": auth_tok or _compute_auth_key(ha1, req_id, cnonce, method),
            }
        }
        resp_obj, _ = self._post_ws(base_url, payload, verify_ssl=verify_ssl, timeout_sec=timeout_sec, cookie=cookie)
        actions = (resp_obj.get("reply") or {}).get("actions") or []
        act0 = actions[0] if actions and isinstance(actions[0], dict) else {}
        cbs = act0.get("callbacks") or []
        return (cbs[0].get("parameters") or {}).get("value") if cbs and isinstance(cbs[0], dict) else None

    def fetch_snapshot(
        self,
        host_override: Any = None,
        port_override: Any = None,
        https_override: Any = None,
        user_override: Any = None,
        password_override: Any = None,
        encryption_override: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            cfg = self.cfg

        host = validate_sagemcom_host(host_override if host_override not in (None, "") else cfg.host)
        use_https = bool(cfg.https if https_override is None else https_override)
        port = _parse_port(port_override if port_override not in (None, "") else cfg.port, 443 if use_https else 80)
        user = str(user_override if user_override not in (None, "") else cfg.user).strip() or "admin"
        password = str(password_override if password_override not in (None, "") else cfg.password)
        if not password:
            raise KeyedError("errPasswordMissing", f"Enter the password of {SERVICE}.", {"service": SERVICE})
        enc_pref = str(encryption_override or cfg.encryption or "auto").strip().lower()
        known = _METHODS.get((host, port, user))
        methods = [enc_pref] if enc_pref in ("sha512", "md5") else [known] if known else ["sha512", "md5"]

        base_url = f"{'https' if use_https else 'http'}://{url_host(host)}:{port}"
        for m in methods:
            try:
                session = self._login_once(base_url, user, password, m, cfg.verify_ssl, cfg.timeout_sec)
                break
            except KeyedError as exc:  # only a refused password is worth a try with the other hash
                if exc.key != "vndErrLogin" or m == methods[-1]:
                    raise
        used_method = m
        _METHODS[(host, port, user)] = m
        try:
            return self._read(base_url, host, port, session, used_method, cfg)
        finally:
            try:  # a modem has room for a few sessions only
                self._ask(base_url, session, 99, {"method": "logOut"}, used_method, cfg.verify_ssl, cfg.timeout_sec)
            except KeyedError:
                pass

    def _read(self, base_url: str, host: str, port: int, session: tuple[str, str, str, str, str], used_method: str, cfg: SagemcomConfig) -> dict[str, Any]:
        req_seq = [0]
        faults: list[KeyedError] = []

        def _q(xpath: str) -> Any:
            req_seq[0] += 1
            try:
                return self._ask(base_url, session, req_seq[0], {"method": "getValue", "xpath": xpath}, used_method, cfg.verify_ssl, cfg.timeout_sec)
            except KeyedError as exc:
                if not http_status(exc):  # no answer at all: the other questions would only wait as long
                    raise
                faults.append(exc)
                return None

        def _unwrap_list(obj: Any, depth: int = 0) -> list[Any]:
            if isinstance(obj, list):
                return obj
            if isinstance(obj, dict) and depth < 5:
                for v in obj.values():
                    res = _unwrap_list(v, depth + 1)
                    if res:
                        return res
            return []

        def _unwrap_dict(obj: Any, keys: tuple[str, ...], depth: int = 0) -> dict[str, Any]:
            if isinstance(obj, dict):
                if any(k in obj for k in keys):
                    return obj
                if depth < 5:
                    for v in obj.values():
                        if isinstance(v, dict):
                            res = _unwrap_dict(v, keys, depth + 1)
                            if res:
                                return res
            return {}

        dev_info = _unwrap_dict(_q("Device/DeviceInfo"), ("ModelName", "SoftwareVersion", "SerialNumber", "ProductClass", "UpTime"))

        def _norm_mac(val: Any) -> str:
            s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
            if len(s) != 12:
                return ""
            up = s.upper()
            if up in ("000000000000", "FFFFFFFFFFFF"):
                return ""
            return ":".join(up[i:i + 2] for i in range(0, 12, 2))

        def _find_mac(obj: Any, depth: int = 0) -> str:
            if isinstance(obj, dict):
                for key in ("MACAddress", "BaseMACAddress", "CMMACAddress", "MacAddress", "WanMacAddress", "LanMacAddress", "PhysAddress", "Mac"):
                    if key in obj:
                        m = _norm_mac(obj.get(key))
                        if m:
                            return m
                if depth < 5:
                    for v in obj.values():
                        m = _find_mac(v, depth + 1)
                        if m:
                            return m
            elif isinstance(obj, list) and depth < 5:
                for item in obj:
                    m = _find_mac(item, depth + 1)
                    if m:
                        return m
            return ""

        modem_mac = _find_mac(dev_info)
        if not modem_mac:
            cm_info = _q("Device/Docsis/CableModem")
            modem_mac = _find_mac(cm_info)
        if not modem_mac:
            eth_info = _q("Device/Ethernet/Interfaces")
            modem_mac = _find_mac(eth_info)

        # Try F-3896 CableModem paths first, then generic Docsis paths
        ds_raw = _unwrap_list(
            _q("Device/Docsis/CableModem/Downstreams")
            or _q("Device/Docsis/DownstreamChannels")
            or _q("Device/X_SAGEMCOM_Com/Docsis/DownstreamChannels")
        )
        us_raw = _unwrap_list(
            _q("Device/Docsis/CableModem/Upstreams")
            or _q("Device/Docsis/UpstreamChannels")
            or _q("Device/X_SAGEMCOM_Com/Docsis/UpstreamChannels")
        )

        def _norm_db(val: Any) -> float | None:
            v = _to_float(val)
            if v is None:
                return None
            return round(v / 10.0, 1) if abs(v) > 80 else round(v, 1)

        def _tenths(val: Any) -> float | None:
            """TR-181 gives the noise margin and attenuation of a DSL line in 0.1 dB."""
            v = _to_float(val)
            return None if v is None else round(v / 10.0, 1) if v == int(v) else round(v, 1)

        def _optical(val: Any) -> float | None:
            """TR-181 gives optical levels in 0.001 dBm."""
            v = _to_float(val)
            return None if v is None else round(v / 1000.0, 2) if abs(v) >= 100 else round(v, 2)

        ds_channels: list[dict[str, Any]] = []
        if isinstance(ds_raw, list):
            for ch in ds_raw:
                if not isinstance(ch, dict):
                    continue
                freq = _to_float(ch.get("Frequency") or ch.get("Freq"))
                ds_channels.append({
                    "id": _to_int(ch.get("ChannelID") or ch.get("Id") or ch.get("uid")),
                    "freqMhz": round(freq / 1e6, 1) if (freq or 0) > 10000 else freq,
                    "powerDbmv": _norm_db(ch.get("PowerLevel") if ch.get("PowerLevel") is not None else (ch.get("Power") if ch.get("Power") is not None else ch.get("RxPower"))),
                    "snrDb": _norm_db(ch.get("SNR") if ch.get("SNR") is not None else (ch.get("Snr") if ch.get("Snr") is not None else (ch.get("SignalNoiseRatio") if ch.get("SignalNoiseRatio") is not None else ch.get("RxMER")))),
                    "modulation": str(ch.get("Modulation") or ch.get("ChannelType") or ""),
                    "uncorrectables": _to_int(ch.get("UncorrectedCodewords") or ch.get("Uncorrectables") or ch.get("UncorrectedBlocks")) or 0,
                })

        us_channels: list[dict[str, Any]] = []
        if isinstance(us_raw, list):
            for ch in us_raw:
                if not isinstance(ch, dict):
                    continue
                freq = _to_float(ch.get("Frequency") or ch.get("Freq"))
                us_channels.append({
                    "id": _to_int(ch.get("ChannelID") or ch.get("Id") or ch.get("uid")),
                    "freqMhz": round(freq / 1e6, 1) if (freq or 0) > 10000 else freq,
                    "powerDbmv": _norm_db(ch.get("PowerLevel") if ch.get("PowerLevel") is not None else (ch.get("Power") if ch.get("Power") is not None else ch.get("TxPower"))),
                    "modulation": str(ch.get("Modulation") or ch.get("ChannelType") or ""),
                })

        snrs = [c["snrDb"] for c in ds_channels if c.get("snrDb") is not None]
        ds_pwrs = [c["powerDbmv"] for c in ds_channels if c.get("powerDbmv") is not None]
        us_pwrs = [c["powerDbmv"] for c in us_channels if c.get("powerDbmv") is not None]
        uncorr = sum(int(c.get("uncorrectables") or 0) for c in ds_channels)

        # Fallback for Sagemcom F-266 / VDSL2 / DSL & Optical (Fiber) gateways
        link_mode = "DOCSIS" if (ds_channels or us_channels) else "Ethernet"
        dsl_info: dict[str, Any] = {}
        optical_info: dict[str, Any] = {}

        if not ds_channels and not us_channels:
            dsl_lines = _unwrap_list(_q("Device/DSL/Lines") or _q("Device/DSL/Line"))
            dsl_chans = _unwrap_list(_q("Device/DSL/Channels") or _q("Device/DSL/Channel"))
            line0 = next((x for x in dsl_lines if isinstance(x, dict)), None)
            chan0 = next((x for x in dsl_chans if isinstance(x, dict)), None)
            if line0 or chan0:
                link_mode = "DSL"
                l0 = line0 or {}
                c0 = chan0 or {}
                ds_rate = _to_int(c0.get("DownstreamCurrRate") or l0.get("DownstreamCurrRate") or l0.get("DownstreamBitRate"))
                us_rate = _to_int(c0.get("UpstreamCurrRate") or l0.get("UpstreamCurrRate") or l0.get("UpstreamBitRate"))
                ds_max = _to_int(l0.get("DownstreamMaxBitRate") or c0.get("DownstreamMaxBitRate"))
                us_max = _to_int(l0.get("UpstreamMaxBitRate") or c0.get("UpstreamMaxBitRate"))
                ds_snr = _tenths(l0.get("DownstreamNoiseMargin") if l0.get("DownstreamNoiseMargin") is not None else l0.get("DownstreamSNR"))
                us_snr = _tenths(l0.get("UpstreamNoiseMargin") if l0.get("UpstreamNoiseMargin") is not None else l0.get("UpstreamSNR"))
                ds_att = _tenths(l0.get("DownstreamAttenuation"))
                us_att = _tenths(l0.get("UpstreamAttenuation"))
                dsl_info = {
                    "status": str(l0.get("Status") or c0.get("Status") or "Up"),
                    "standard": str(l0.get("StandardUsed") or l0.get("ModulationType") or "VDSL2"),
                    "downKbps": ds_rate,
                    "upKbps": us_rate,
                    "maxDownKbps": ds_max,
                    "maxUpKbps": us_max,
                    "downSnrDb": ds_snr,
                    "upSnrDb": us_snr,
                    "downAttenDb": ds_att,
                    "upAttenDb": us_att,
                }
                if ds_snr is not None:
                    snrs = [ds_snr]

            opt_ifaces = _unwrap_list(_q("Device/Optical/Interfaces") or _q("Device/Optical/Interface"))
            opt0 = next((x for x in opt_ifaces if isinstance(x, dict)), None)
            if opt0:
                if link_mode == "Ethernet":
                    link_mode = "Optical"
                optical_info = {
                    "status": str(opt0.get("Status") or ""),
                    "rxDbm": _optical(opt0.get("OpticalSignalLevel") if opt0.get("OpticalSignalLevel") is not None else opt0.get("RxPower")),
                    "txDbm": _optical(opt0.get("TransmitOpticalLevel") if opt0.get("TransmitOpticalLevel") is not None else opt0.get("TxPower")),
                    "tempC": _to_float(opt0.get("Temperature")),
                }

        if not (dev_info or modem_mac or ds_channels or us_channels or dsl_info or optical_info):
            raise faults[0] if faults else not_this_service(SERVICE)
        try:
            hosts_raw = _unwrap_list(_q("Device/Hosts/Hosts") or _q("Device/Hosts/Host"))
        except KeyedError:  # the line figures are there: they stay without the clients
            hosts_raw = []
        clients: list[dict[str, Any]] = []
        if isinstance(hosts_raw, list):
            for h in hosts_raw[:256]:
                if not isinstance(h, dict):
                    continue
                cmac = _norm_mac(h.get("PhysAddress") or h.get("MACAddress") or h.get("MacAddress"))
                cip = str(h.get("IPAddress") or h.get("IpAddress") or "").strip()
                if not cmac and not cip:
                    continue
                active = h.get("Active")
                online = str(active).lower() in ("1", "true", "yes")
                clients.append({
                    "mac": cmac,
                    "ip": cip,
                    "name": str(h.get("HostName") or h.get("UserHostName") or h.get("Alias") or cip or cmac).strip()[:80],
                    "online": online,
                    "interface": str(h.get("InterfaceType") or h.get("Layer1Interface") or "").strip()[:40],
                })
        model_name = str(dev_info.get("ModelName") or dev_info.get("ProductClass") or "Sagemcom Gateway")
        return {
            "ok": True,
            "host": host,
            "port": port,
            "encryption": used_method,
            "linkMode": link_mode,
            "model": model_name,
            "manufacturer": str(dev_info.get("Manufacturer") or "Sagemcom"),
            "firmwareVersion": str(dev_info.get("SoftwareVersion") or ""),
            "hardwareVersion": str(dev_info.get("HardwareVersion") or ""),
            "serialNumber": str(dev_info.get("SerialNumber") or ""),
            "mac": modem_mac,
            "uptimeSec": _to_int(dev_info.get("UpTime")) or 0,
            "dsChannels": ds_channels[:32],
            "usChannels": us_channels[:16],
            "dsCount": len(ds_channels),
            "usCount": len(us_channels),
            "avgDsSnrDb": round(sum(snrs) / len(snrs), 1) if snrs else None,
            "avgDsPowerDbmv": round(sum(ds_pwrs) / len(ds_pwrs), 1) if ds_pwrs else None,
            "avgUsPowerDbmv": round(sum(us_pwrs) / len(us_pwrs), 1) if us_pwrs else None,
            "uncorrectables": uncorr,
            "dsl": dsl_info or None,
            "optical": optical_info or None,
            "clients": clients,
        }


def apply_sagemcom_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    host: str = "",
    import_unmatched: bool = False,
) -> dict[str, Any]:
    """Attach DOCSIS / VDSL2 (F-266) / Optical telemetry from Sagemcom to the modem node in `topo`."""
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    clean_host = str(host or snap.get("host") or "").strip()
    snap_mac = str(snap.get("mac") or "").strip().upper()
    snap_sn = str(snap.get("serialNumber") or "").strip().upper()
    modem = find_node(nodes, "sagemcom", serial=snap_sn, host=clean_host, macs=[snap_mac]) \
        or only_one(nodes, lambda n: not n.get("sagemcom") and any(k in f"{n.get('label', '')} {n.get('vendor', '')}".lower() for k in _NAMES)) \
        or only_one(nodes, lambda n: n.get("category") == "modem")
    if modem and snap_sn and (modem.get("sagemcom") or {}).get("serialNumber") not in (None, "", snap.get("serialNumber")) and clean_host not in (modem.get("ips") or []):
        modem = None  # that one is another modem

    matched = 1 if modem is not None else 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []

    if modem is None:
        if not import_unmatched:
            unmatched = 1
            unmatched_sample.append({"name": snap.get("model") or "Sagemcom Gateway", "model": snap.get("linkMode") or "DOCSIS", "type": "Modem", "mac": snap_mac, "ip": clean_host})
        else:
            existing_ids = {str(n.get("id") or "") for n in nodes if isinstance(n, dict)}
            new_id = "sagemcom-modem"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"sagemcom-modem-{c}"
            modem = {
                "id": new_id,
                "label": str(snap.get("model") or "Sagemcom Gateway"),
                "category": "modem",
                "ips": [clean_host] if clean_host and not ipv6_literal(clean_host) else [],
                "mac": snap_mac,
                "macs": [snap_mac] if snap_mac else [],
                "vendor": "Sagemcom",
                "discoveredAt": now_iso,
                "source": "sagemcom",
                "notes": f"Imported from Sagemcom ({snap.get('linkMode') or 'DOCSIS'})",
                "x": 200,
                "y": 140,
            }
            nodes.append(modem)
            gw = next((str(n.get("id")) for n in nodes if isinstance(n, dict) and str(n.get("category") or "").lower() == "router"), None)
            if gw and gw != new_id:
                links.append({"id": f"sagemcom-{new_id}-{gw}", "from": new_id, "to": gw, "type": "wan", "label": snap.get("linkMode") or "WAN", "confirmed": False, "source": "sagemcom"})
            imported = 1

    if modem is not None:
        modem["online"] = True
        modem["lastSeen"] = now_iso
        if snap_mac:
            existing_macs = [str(m).strip().upper() for m in (modem.get("macs") or []) if str(m).strip()]
            if not modem.get("mac"):
                modem["mac"] = snap_mac
            if snap_mac not in existing_macs:
                existing_macs.insert(0, snap_mac)
                modem["macs"] = existing_macs
        put_address(modem, clean_host)
        modem["sagemcom"] = {
            "host": clean_host,
            "linkMode": snap.get("linkMode") or "DOCSIS",
            "model": snap.get("model") or "Sagemcom Gateway",
            "firmwareVersion": snap.get("firmwareVersion") or "",
            "serialNumber": snap.get("serialNumber") or "",
            "macAddress": snap_mac,
            "uptimeSec": int(snap.get("uptimeSec") or 0),
            "dsCount": int(snap.get("dsCount") or 0),
            "usCount": int(snap.get("usCount") or 0),
            "avgDsSnrDb": snap.get("avgDsSnrDb"),
            "avgDsPowerDbmv": snap.get("avgDsPowerDbmv"),
            "avgUsPowerDbmv": snap.get("avgUsPowerDbmv"),
            "uncorrectables": int(snap.get("uncorrectables") or 0),
            "dsChannels": snap.get("dsChannels") or [],
            "usChannels": snap.get("usChannels") or [],
            "dsl": snap.get("dsl"),
            "optical": snap.get("optical"),
            "syncedAt": now_iso,
        }
    return {
        "modemNodeId": modem.get("id") if modem else None,
        "matched": matched,
        "imported": imported,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "dsCount": snap.get("dsCount", 0),
        "usCount": snap.get("usCount", 0),
        "linkMode": snap.get("linkMode", "DOCSIS"),
    }


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
# Sign-in and the admin check run in serve_map before the router. The shared Test / Sync code is in z9_client_sync.py.

def _route_test(req: Any) -> None:
    inc = form(req, "sagemcom")
    if inc is None:
        return
    client = client_state(req, "sagemcom")["client"]
    cfg = client.cfg
    host, port = typed(inc, "host", cfg.host), typed(inc, "port", cfg.port)
    https = bool(inc["https"] if "https" in inc else cfg.https)
    req.send(200, client.fetch_snapshot(
        host_override=host,
        port_override=port,
        https_override=https,
        user_override=typed(inc, "user", cfg.user),
        password_override=test_secret(inc, "password", cfg.password, (https, host, port), (bool(cfg.https), cfg.host, cfg.port)),
        encryption_override=inc.get("encryption") or cfg.encryption,
    ))


def _route_sync(req: Any) -> None:
    out = sync_one(req, "sagemcom", apply_sagemcom_snapshot,
                   not_configured={"configured": False, **not_set_up(SERVICE)},
                   status=client_state(req, "sagemcom")["status_fields"], extra=lambda res: {"modemNodeId": res.get("modemNodeId")})
    if out:
        snap = out["snapshot"]
        req.service("log")(f"Sagemcom sync v{out['version']} done in {out['durationMs']}ms: {snap.get('dsCount', 0)} DS / {snap.get('usCount', 0)} US")


ROUTES = [
    ("POST", "/api/sagemcom/test", _route_test, None),
    ("POST", "/api/sagemcom/sync", _route_sync, None),
]
