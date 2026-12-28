"""Nokia NSP REST Gateway / RESTCONF & SR Linux JSON-RPC Client (stdlib only).

Supports:
1. Nokia Network Services Platform (NSP) — REST Gateway OAuth2 token auth
   (`/rest-gateway/rest/api/v1/auth/token`) + IETF RESTCONF equipment inventory
   (`/restconf/data/nsp-equipment:network/network-element` and
    `/restconf/data/nsp-inventory:nsp-inventory/managed-elements`).
   Ref: https://github.com/nokia-steward/NSP-Integration-Bootstrap
        https://www.nokia.com/network-apis/
2. Nokia SR Linux JSON-RPC (`/jsonrpc`) for direct switch / containerlab polling.
3. Nokia SR OS / SAS-OS devices over SNMP v2c (`mode="sros"`): 7210 SAS (e.g. SAS-S),
   7250 IXR-e/-s/-r/-ec/-X, 7705 SAR, 7750 SR. Standard MIB-II, IF-MIB and LLDP-MIB only,
   so it needs no Nokia MIB files. Several devices can be listed in `host`.
"""

from __future__ import annotations

import base64
import datetime
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from z9_client_sync import NoneAnswered, ask_device_json, device_said, http_status, login_refused, not_this_service, problem, refusal
from z9_common import KeyedError, url_host


@dataclass
class NokiaConfig:
    enabled: bool = False
    mode: str = "nsp"  # "nsp" | "srlinux" | "sros"
    host: str = ""
    port: int = 443
    https: bool = True
    verify_ssl: bool = False
    username: str = ""
    password: str = ""
    bearer_token: str = ""
    timeout: float = 8.0
    community: str = ""  # SNMP v2c read community (sros mode)
    snmp_version: str = "v2c"
    timetra: bool = True  # sros mode: also poll services / SAPs / SDPs / LSPs / LDP / RSVP (TIMETRA MIBs)


class NokiaSwitchClient:
    def __init__(self, cfg: NokiaConfig) -> None:
        self.cfg = cfg
        self._cached_token: str = ""
        self._token_expires_at: float = 0.0

    @property
    def is_configured(self) -> bool:
        if (self.cfg.mode or "").strip().lower() == "sros":
            return bool(self.cfg.enabled and split_hosts(self.cfg.host))
        return bool(self.cfg.enabled and self.cfg.host and (self.cfg.bearer_token or (self.cfg.username and self.cfg.password)))

    def _base_url(self) -> str:
        scheme = "https" if self.cfg.https else "http"
        host = self.cfg.host.strip().rstrip("/")
        if host.startswith(("http://", "https://")):
            return host
        default_port = 443 if self.cfg.https else 80
        host = url_host(host)
        if self.cfg.port and int(self.cfg.port) != default_port and (":" not in host or host.endswith("]")):
            return f"{scheme}://{host}:{int(self.cfg.port)}"
        return f"{scheme}://{host}"

    def _request_json(self, method: str, path: str, headers: dict[str, str] | None = None, body: Any = None) -> Any:
        url = f"{self._base_url()}{path}"
        hdrs = {"Accept": "application/json", "User-Agent": "Z9-Control-Center"}
        if headers:
            hdrs.update(headers)
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        res = ask_device_json(self._service(), req, self.cfg.timeout, verify_ssl=self.cfg.verify_ssl)
        if not isinstance(res, dict):
            raise not_this_service(self._service())
        return res

    def _service(self) -> str:
        return "Nokia SR Linux" if self.cfg.mode == "srlinux" else "Nokia NSP"

    def _get_nsp_token(self, force: bool = False) -> str:
        if self.cfg.bearer_token:
            return self.cfg.bearer_token.strip()
        now = time.monotonic()
        if not force and self._cached_token and now < self._token_expires_at:
            return self._cached_token
        cred = base64.b64encode(f"{self.cfg.username}:{self.cfg.password}".encode("utf-8")).decode("ascii")
        res = self._request_json(
            "POST",
            "/rest-gateway/rest/api/v1/auth/token",
            headers={"Authorization": f"Basic {cred}"},
            body={"grant_type": "client_credentials"},
        )
        tok = str(res.get("access_token") or res.get("token") or "").strip()
        if not tok:
            raise not_this_service(self._service())
        ttl = int(res.get("expires_in") or 300)
        self._cached_token = tok
        self._token_expires_at = now + max(30, ttl - 30)
        return tok

    def _fetch_nsp_snapshot(self) -> dict[str, Any]:
        def get(path: str) -> dict[str, Any]:
            def ask() -> dict[str, Any]:
                return self._request_json("GET", path, headers={"Authorization": f"Bearer {self._get_nsp_token()}", "Accept": "application/yang-data+json, application/json"})
            try:
                return ask()
            except KeyedError as exc:
                if exc.key != "vndErrLogin" or self.cfg.bearer_token:
                    raise
                self._cached_token = ""  # it ran out before its time: once more with a new one
                return ask()

        source_path = "/restconf/data/nsp-equipment:network/network-element"
        try:
            data = get(source_path)
            found = [data.get("nsp-equipment:network-element"), data.get("network-element"), (data.get("nsp-equipment:network") or {}).get("network-element")]
        except KeyedError as exc:
            if http_status(exc) not in (400, 404):
                raise
            source_path = "/restconf/data/nsp-inventory:nsp-inventory/managed-elements"  # NSP versions without the first one
            data = get(source_path)
            found = [(data.get("nsp-inventory:managed-elements") or {}).get("managed-element"), data.get("managed-element")]
        raw_elements = next((x for x in found if isinstance(x, list)), None)
        if raw_elements is None:
            raise not_this_service(self._service())

        elements: list[dict[str, Any]] = []
        up_ports = 0
        total_ports = 0
        for el in raw_elements:
            ne_id = str(el.get("ne-id") or el.get("id") or el.get("ip-address") or "").strip()
            name = str(el.get("name") or el.get("ne-name") or ne_id or "Nokia Switch").strip()
            ip = str(el.get("ip-address") or el.get("ne-id") or "").strip()
            model = str(el.get("type") or el.get("product") or el.get("chassis-type") or "Nokia NSP NE").strip()
            version = str(el.get("version") or el.get("software-version") or "").strip()
            oper = str(el.get("oper-state") or el.get("reachability") or el.get("status") or "").lower()
            online = None if not oper else oper in ("up", "reachable", "managed", "connected", "active", "true")
            ports = el.get("ports") or el.get("port") or []
            p_cnt = len(ports) if isinstance(ports, list) else 0
            p_up = sum(1 for p in (ports if isinstance(ports, list) else []) if str(p.get("oper-state") or p.get("status") or "").lower() == "up")
            total_ports += p_cnt
            up_ports += p_up
            elements.append({
                "id": ne_id or name,
                "name": name,
                "ip": ip,
                "model": model,
                "version": version,
                "online": online,
                "portsTotal": p_cnt,
                "portsUp": p_up,
            })

        return {
            "ok": True,
            "mode": "nsp",
            "host": self.cfg.host,
            "sourcePath": source_path,
            "elementCount": len(elements),
            "onlineCount": sum(1 for e in elements if e["online"]),
            "portsTotal": total_ports,
            "portsUp": up_ports,
            "elements": elements,
        }

    def _fetch_srlinux_snapshot(self) -> dict[str, Any]:
        cred = base64.b64encode(f"{self.cfg.username}:{self.cfg.password}".encode("utf-8")).decode("ascii")
        hdrs = {"Authorization": f"Basic {cred}"} if self.cfg.username else {}
        if self.cfg.bearer_token:
            hdrs["Authorization"] = f"Bearer {self.cfg.bearer_token.strip()}"

        def get(*paths: str) -> list[Any]:
            res = self._request_json("POST", "/jsonrpc", headers=hdrs, body={
                "jsonrpc": "2.0", "id": 1, "method": "get", "params": {"commands": [{"path": p, "datastore": "state"} for p in paths]}})
            if res.get("error"):  # comes with HTTP 200
                raise device_said(self._service(), res["error"].get("message") if isinstance(res["error"], dict) else res["error"])
            if not isinstance(res.get("result"), list):
                raise not_this_service(self._service())
            return res["result"]

        def leaf(path: str) -> str:
            """One value, or "" when this release does not have it: asked for alone, so that it cannot spoil the rest."""
            try:
                got = get(path)[0]
                return str(next(iter(got.values()), "") if isinstance(got, dict) else got or "").strip()
            except (KeyedError, IndexError):
                return ""

        results = get("/system/information", "/interface[name=*]")
        sys_info = results[0] if len(results) > 0 and isinstance(results[0], dict) else {}
        ifaces_raw = results[1] if len(results) > 1 and isinstance(results[1], dict) else {}
        ifaces = ifaces_raw.get("srl_nokia-interfaces:interface") or ifaces_raw.get("interface") or []
        ports: list[dict[str, Any]] = []
        up_ports = 0
        for iface in ifaces if isinstance(ifaces, list) else []:
            iname = str(iface.get("name") or "")
            if not iname.startswith(("ethernet-", "mgmt")):  # the others (system, irb, lag, lo) are no ports of the device
                continue
            oper = str(iface.get("oper-state") or "down").lower()
            is_up = oper == "up"
            if is_up:
                up_ports += 1
            ports.append({
                "name": iname,
                "operState": oper,
                "adminState": str(iface.get("admin-state") or ""),
                "speed": str((iface.get("ethernet") or {}).get("port-speed") or ""),
            })
        name = leaf("/system/name/host-name") or self.cfg.host
        version = str(sys_info.get("version") or "")
        chassis = leaf("/platform/chassis/type")
        platform = f"Nokia {chassis}" if chassis else "Nokia SR Linux"
        return {
            "ok": True,
            "mode": "srlinux",
            "host": self.cfg.host,
            "elementCount": 1,
            "onlineCount": 1,
            "portsTotal": len(ports),
            "portsUp": up_ports,
            "elements": [{
                "id": name,
                "name": name,
                "ip": self.cfg.host,
                "model": platform,
                "version": version,
                "online": True,
                "portsTotal": len(ports),
                "portsUp": up_ports,
                "ports": ports[:256],
            }],
        }

    # ── SR OS / SAS-OS over SNMP ────────────────────────────────────────────
    def _snmp_port(self) -> int:
        # The card's port field defaults to the HTTPS port for the other modes.
        p = int(self.cfg.port or 0)
        return 161 if p in (0, 80, 443) else p

    def _snmp_kw(self) -> dict[str, Any]:
        return {
            "community": self.cfg.community or "public",
            "version": self.cfg.snmp_version or "v2c",
            "port": self._snmp_port(),
            "timeout": max(1.0, min(float(self.cfg.timeout or 8.0), 5.0)),
        }

    def _poll_sros_services_host(self, host: str) -> dict[str, Any]:
        """Services-only poll (no FDB / ARP / LLDP) for the background loop."""
        from snmp_client import snmp_bulk_walk, snmp_get
        from nokia_sros_mib import poll_sros_services

        kw = self._snmp_kw()
        try:
            sysv = snmp_get(host, [SYS_NAME, SYS_DESCR], **kw)
        except Exception as exc:
            return {"host": host, "name": host, **_snmp_problem(host, exc)}
        if_names: dict[str, str] = {}
        try:
            for oid, val in snmp_bulk_walk(host, IF_COLUMNS["name"], max_rows=8192, **kw):
                if_names[oid.rsplit(".", 1)[-1]] = str(val or "").strip()
        except Exception as exc:  # without the port names every SAP would look like a new one
            return {"host": host, "name": host, **_snmp_problem(host, exc)}
        data = poll_sros_services(host, kw, if_names)
        data["host"] = host
        data["name"] = str(sysv.get(SYS_NAME) or "").strip() or host
        data["model"] = parse_sros_sysdescr(str(sysv.get(SYS_DESCR) or ""))[0]
        return data

    def fetch_sros_services(self) -> list[dict[str, Any]]:
        hosts = split_hosts(self.cfg.host)
        if not hosts:
            return []
        with ThreadPoolExecutor(max_workers=min(8, len(hosts))) as pool:
            return list(pool.map(self._poll_sros_services_host, hosts))

    def _poll_sros_host(self, host: str) -> dict[str, Any]:
        from snmp_client import snmp_bulk_walk, snmp_get

        kw = self._snmp_kw()
        try:
            sysv = snmp_get(host, [SYS_DESCR, SYS_OBJECT_ID, SYS_UPTIME, SYS_NAME], **kw)
        except Exception as exc:  # unreachable, wrong community, SNMP disabled
            return {"name": host, "ip": host, **_snmp_problem(host, exc)}
        descr = str(sysv.get(SYS_DESCR) or "")
        model, version = parse_sros_sysdescr(descr)
        name = str(sysv.get(SYS_NAME) or "").strip() or host
        ticks = sysv.get(SYS_UPTIME)

        cols: dict[str, dict[str, Any]] = {}
        for key, oid in IF_COLUMNS.items():
            try:
                for row_oid, val in snmp_bulk_walk(host, oid, max_rows=4096, **kw):
                    cols.setdefault(row_oid.rsplit(".", 1)[-1], {})[key] = val
            except Exception as exc:
                if key in ("type", "oper", "name"):  # it stopped in the middle: half a port list is worse than the last one
                    return {"name": host, "ip": host, **_snmp_problem(host, exc)}
        ports: list[dict[str, Any]] = []
        for idx, row in cols.items():
            try:
                if_type = int(row.get("type") or 0)
            except (TypeError, ValueError):
                if_type = 0
            if if_type not in PHYSICAL_IF_TYPES:
                continue
            ports.append({
                "name": str(row.get("name") or row.get("descr") or f"if{idx}").strip(),
                "ifIndex": int(idx) if idx.isdigit() else idx,
                "operState": IF_STATUS.get(_as_int(row.get("oper")), "unknown"),
                "adminState": "enable" if _as_int(row.get("admin")) == 1 else "disable",
                "speed": _fmt_speed(row.get("speed")),
                "description": str(row.get("alias") or "").strip(),
            })
        ports.sort(key=lambda p: _port_sort_key(p["name"]))
        up = sum(1 for p in ports if p["operState"] == "up")

        if_names = {idx: str(row.get("name") or row.get("descr") or f"if{idx}").strip() for idx, row in cols.items()}

        stopped: list[str] = []

        def walk(oid: str, rows: int = 8192) -> list[tuple[str, Any]]:
            try:
                return snmp_bulk_walk(host, oid, max_rows=rows, **kw)
            except Exception:
                stopped.append(oid)
                return []  # the rest still works

        neighbors = _read_lldp(walk)
        # The neighbours tell which ports lead to other switches: without them, devices would land on the wrong port.
        fdb = [] if stopped else _read_fdb(walk, if_names)
        arp = _read_arp(walk)
        sros = None
        if self.cfg.timetra:
            from nokia_sros_mib import poll_sros_services
            try:
                sros = poll_sros_services(host, kw, if_names)
                sros["host"], sros["name"], sros["model"] = host, name, model
            except Exception as exc:  # never let the service poll break the inventory sync
                sros = {"host": host, "name": name, **_snmp_problem(host, exc)}

        return {
            "id": name,
            "name": name,
            "ip": host,
            "model": model,
            "version": version,
            "sysDescr": descr[:240],
            "sysObjectId": str(sysv.get(SYS_OBJECT_ID) or ""),
            "uptimeSec": int(ticks // 100) if isinstance(ticks, int) else 0,
            "online": True,
            "portsTotal": len(ports),
            "portsUp": up,
            "ports": ports[:256],
            "neighbors": neighbors[:128],
            "fdb": fdb[:8192],
            "arp": arp[:8192],
            "sros": sros,
        }

    def _fetch_sros_snapshot(self) -> dict[str, Any]:
        hosts = split_hosts(self.cfg.host)
        if not hosts:
            raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
        with ThreadPoolExecutor(max_workers=min(8, len(hosts))) as pool:
            elements = list(pool.map(self._poll_sros_host, hosts))
        return {
            "ok": True,
            "mode": "sros",
            "host": ", ".join(hosts),
            "elementCount": len(elements),
            "onlineCount": sum(1 for e in elements if e.get("online")),
            "portsTotal": sum(int(e.get("portsTotal") or 0) for e in elements),
            "portsUp": sum(int(e.get("portsUp") or 0) for e in elements),
            "errors": [{"host": e["ip"], "name": e["ip"], **{k: e[k] for k in ("error", "error_key", "error_params") if k in e}} for e in elements if e.get("error")],
            "elements": elements,
        }

    def fetch_snapshot(self) -> dict[str, Any]:
        if not self.cfg.host:
            raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
        mode = (self.cfg.mode or "nsp").strip().lower()
        if mode == "sros":
            return self._fetch_sros_snapshot()
        if mode == "srlinux":
            return self._fetch_srlinux_snapshot()
        return self._fetch_nsp_snapshot()

    def test_connection(self) -> dict[str, Any]:
        snap = self.fetch_snapshot()
        _need_one(snap)
        return {
            "ok": True,
            "mode": snap["mode"],
            "host": snap["host"],
            "elementCount": snap["elementCount"],
            "onlineCount": snap["onlineCount"],
            "portsUp": snap["portsUp"],
            "portsTotal": snap["portsTotal"],
            "errors": snap.get("errors") or [],
        }


def _need_one(snap: dict[str, Any]) -> None:
    errors = snap.get("errors") or []
    if errors and len(errors) == snap["elementCount"]:
        raise NoneAnswered(errors)


def _snmp_problem(host: str, exc: Exception) -> dict[str, Any]:
    if isinstance(exc, OSError):  # a timeout is one too
        exc = KeyedError("snmpErrNoAnswer", f"{host} did not answer over SNMP. Check the address, that SNMP is switched on there, and the community and version.", {"host": host})
    return problem(exc)


# ── SNMP OIDs and helpers for SR OS mode (standard MIBs only) ──────────────
SYS_DESCR = "1.3.6.1.2.1.1.1.0"
SYS_OBJECT_ID = "1.3.6.1.2.1.1.2.0"
SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
IF_COLUMNS = {
    "descr": "1.3.6.1.2.1.2.2.1.2",      # ifDescr
    "type": "1.3.6.1.2.1.2.2.1.3",       # ifType
    "admin": "1.3.6.1.2.1.2.2.1.7",      # ifAdminStatus
    "oper": "1.3.6.1.2.1.2.2.1.8",       # ifOperStatus
    "name": "1.3.6.1.2.1.31.1.1.1.1",    # ifName
    "speed": "1.3.6.1.2.1.31.1.1.1.15",  # ifHighSpeed (Mbit/s)
    "alias": "1.3.6.1.2.1.31.1.1.1.18",  # ifAlias (port description)
}
# ethernetCsmacd, fastEther, fastEtherFX, gigabitEthernet: physical ports, not LAGs or router interfaces.
PHYSICAL_IF_TYPES = {6, 62, 69, 117}
IF_STATUS = {1: "up", 2: "down", 3: "testing", 5: "dormant", 6: "notPresent", 7: "lowerLayerDown"}


LLDP_LOC_PORT_ID = "1.0.8802.1.1.2.1.3.7.1.3"
LLDP_LOC_PORT_DESC = "1.0.8802.1.1.2.1.3.7.1.4"
LLDP_REM = "1.0.8802.1.1.2.1.4.1.1"          # columns: 5 chassisId, 7 portId, 8 portDesc, 9 sysName
LLDP_REM_MAN_ADDR_IF = "1.0.8802.1.1.2.1.4.2.1.3"
BRIDGE_PORT_IFINDEX = "1.3.6.1.2.1.17.1.4.1.2"  # dot1dBasePortIfIndex
QBRIDGE_FDB_PORT = "1.3.6.1.2.1.17.7.1.2.2.1.2"  # dot1qTpFdbPort  .<fdbId>.<mac x6>
QBRIDGE_FDB_STATUS = "1.3.6.1.2.1.17.7.1.2.2.1.3"
BRIDGE_FDB_PORT = "1.3.6.1.2.1.17.4.3.1.2"  # dot1dTpFdbPort   .<mac x6>
BRIDGE_FDB_STATUS = "1.3.6.1.2.1.17.4.3.1.3"
ARP_PHYS = "1.3.6.1.2.1.4.22.1.2"  # ipNetToMediaPhysAddress    .<ifIndex>.<a.b.c.d>
ARP_PHYS_V2 = "1.3.6.1.2.1.4.35.1.4"  # ipNetToPhysicalPhysAddress .<ifIndex>.1.4.<a.b.c.d>
FDB_SKIP_STATUS = {4, 5}  # self, mgmt: the device's own addresses


def norm_mac(val: Any) -> str:
    """Any SNMP rendering of a MAC (bytes, 'aa:bb..', 'aabb..', 6 raw chars) -> 'AA:BB:CC:DD:EE:FF' or ''."""
    if isinstance(val, (bytes, bytearray)):
        raw = bytes(val)
    else:
        sv = str(val or "")
        if len(sv) == 6:
            raw = sv.encode("latin-1", errors="ignore")  # 6 printable bytes decoded as text
        else:
            hx = re.sub(r"[^0-9A-Fa-f]", "", sv)
            raw = bytes.fromhex(hx) if len(hx) == 12 else b""
    if len(raw) != 6 or raw in (b"\x00" * 6, b"\xff" * 6):
        return ""
    return ":".join(f"{b:02X}" for b in raw)


def _read_lldp(walk) -> list[dict[str, str]]:
    loc: dict[str, str] = {}
    for oid, val in walk(LLDP_LOC_PORT_DESC, 512) or []:
        loc[oid.rsplit(".", 1)[-1]] = str(val or "").strip()
    for oid, val in walk(LLDP_LOC_PORT_ID, 512) or []:
        idx = oid.rsplit(".", 1)[-1]
        v = str(val or "").strip()
        if v and not norm_mac(val):  # prefer a port name over a MAC-style port id
            loc[idx] = v
        loc.setdefault(idx, v)
    rem: dict[str, dict[str, Any]] = {}
    for oid, val in walk(LLDP_REM, 4096) or []:
        tail = oid[len(LLDP_REM) + 1:].split(".")
        if len(tail) < 4:
            continue
        col, key = tail[0], ".".join(tail[2:4])  # key = localPortNum.index (timeMark dropped)
        rem.setdefault(key, {})[col] = val
    for oid, _val in walk(LLDP_REM_MAN_ADDR_IF, 4096) or []:
        t = oid[len(LLDP_REM_MAN_ADDR_IF) + 1:].split(".")
        # timeMark.localPortNum.index.addrSubtype(1=IPv4).addrLen(4).a.b.c.d
        if len(t) >= 9 and t[3] == "1" and t[4] == "4":
            rem.setdefault(f"{t[1]}.{t[2]}", {}).setdefault("ip", ".".join(t[5:9]))
    out: list[dict[str, str]] = []
    for key, r in rem.items():
        mac = norm_mac(r.get("5"))
        name = str(r.get("9") or "").strip()
        if not (name or mac):
            continue
        local_num = key.split(".")[0]
        out.append({
            "protocol": "LLDP",
            "localPort": loc.get(local_num) or local_num,
            "remoteName": name or mac,
            "remotePort": str(r.get("7") or r.get("8") or "").strip(),
            "remoteMac": mac,
            "remoteIp": str(r.get("ip") or ""),
        })
    return out


def _read_fdb(walk, if_names: dict[str, str]) -> list[dict[str, Any]]:
    """MAC address table -> [{mac, port, vlan}] using BRIDGE-MIB / Q-BRIDGE-MIB."""
    bp_if = {oid.rsplit(".", 1)[-1]: str(val) for oid, val in (walk(BRIDGE_PORT_IFINDEX, 4096) or [])}
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for port_oid, status_oid, has_vlan in ((QBRIDGE_FDB_PORT, QBRIDGE_FDB_STATUS, True), (BRIDGE_FDB_PORT, BRIDGE_FDB_STATUS, False)):
        rows = walk(port_oid, 16384) or []
        if not rows:
            continue
        status = {oid[len(status_oid) + 1:]: _as_int(v) for oid, v in (walk(status_oid, 16384) or [])}
        for oid, bport in rows:
            sfx = oid[len(port_oid) + 1:]
            parts = sfx.split(".")
            if len(parts) < 6 or status.get(sfx) in FDB_SKIP_STATUS or _as_int(bport) == 0:
                continue
            mac = norm_mac(bytes(int(x) & 0xFF for x in parts[-6:]))
            if_idx = bp_if.get(str(bport), str(bport))
            port = if_names.get(if_idx) or f"bridge-port {bport}"
            if not mac or (mac, port) in seen:
                continue
            seen.add((mac, port))
            out.append({"mac": mac, "port": port, "vlan": _as_int(parts[0]) if has_vlan and len(parts) == 7 else 0})
        if out:
            break  # Q-BRIDGE answered; the plain BRIDGE table would repeat it
    return out


def _read_arp(walk) -> list[dict[str, str]]:
    """ARP / neighbour table -> [{ip, mac}] (IPv4)."""
    out: dict[str, str] = {}
    for oid, val in walk(ARP_PHYS, 8192) or []:
        t = oid[len(ARP_PHYS) + 1:].split(".")
        mac = norm_mac(val)
        if len(t) == 5 and mac:
            out.setdefault(".".join(t[1:]), mac)
    if not out:
        for oid, val in walk(ARP_PHYS_V2, 8192) or []:
            t = oid[len(ARP_PHYS_V2) + 1:].split(".")
            mac = norm_mac(val)
            if len(t) == 7 and t[1] == "1" and t[2] == "4" and mac:
                out.setdefault(".".join(t[3:]), mac)
    return [{"ip": ip, "mac": mac} for ip, mac in out.items()]


def split_hosts(raw: str) -> list[str]:
    """'10.0.0.1, 10.0.0.2' -> ['10.0.0.1', '10.0.0.2'] (deduplicated, max 64)."""
    out: list[str] = []
    for h in re.split(r"[\s,;]+", str(raw or "")):
        h = h.strip()
        if h and h not in out:
            out.append(h)
    return out[:64]


def parse_sros_sysdescr(descr: str) -> tuple[str, str]:
    """Model and release from an SR OS sysDescr.

    e.g. "TiMOS-B-22.10.R1 both/hops-ppc64 Nokia 7250 IXR-e Copyright (c) 2000-2022 Nokia."
    -> ("Nokia 7250 IXR-e", "22.10.R1")
    """
    d = " ".join(str(descr or "").split())
    ver_m = re.search(r"TiMOS-[A-Z]-(\S+)", d)
    version = ver_m.group(1) if ver_m else ""
    model = ""
    m = re.search(r"TiMOS-\S+\s+\S+\s+(.+?)\s+Copyright", d)
    if m:
        model = m.group(1).strip()
    if not model:
        m = re.search(r"\b(7\d{3}\s+(?:SAS|IXR|SAR|SR|ESS)[\w\-+]*(?:\s+[\w\-+]+)?)", d, re.I)
        model = m.group(1) if m else ""
    if model and not re.match(r"(?i)(nokia|alcatel)", model):
        model = f"Nokia {model}"
    if not version:
        m = re.search(r"\b[vV]?(\d+\.\d+(?:\.[\w]+)?)\b", d)
        version = m.group(1) if m else ""
    return (model or "Nokia SR OS"), version


def _as_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _fmt_speed(mbps: Any) -> str:
    n = _as_int(mbps)
    if n <= 0:
        return ""
    if n >= 1000 and n % 1000 == 0:
        return f"{n // 1000}G"
    return f"{n}M"


def _port_sort_key(name: str) -> tuple:
    # "1/1/10" after "1/1/9"; "esat-1/1/1" and names without numbers keep a stable order.
    return tuple((0, int(t)) if t.isdigit() else (1, t) for t in re.split(r"(\d+)", str(name)) if t)


def _infer_nokia_category(model: str) -> str:
    m = str(model or "").lower()
    if any(k in m for k in ("7750", "7950", "7705", "7250", "ixr", "7450", "sr-", "router")):
        return "router"
    return "switch"  # incl. 7210 SAS (service access switch) and 7220 IXR


class _MapIndex:
    """Lookups over the map's nodes, kept current as this sync adds nodes."""

    def __init__(self, nodes: list[dict[str, Any]]) -> None:
        self.by_name: dict[str, dict[str, Any]] = {}
        self.by_mac: dict[str, dict[str, Any]] = {}
        self.by_ip: dict[str, dict[str, Any]] = {}
        self.ids: set[str] = set()
        for n in nodes:
            if isinstance(n, dict):
                self.add(n)

    def add(self, n: dict[str, Any]) -> None:
        if n.get("id"):
            self.ids.add(str(n["id"]))
        nk = n.get("nokia") if isinstance(n.get("nokia"), dict) else {}
        for nm in (n.get("label"), n.get("dhcpHostname"), n.get("dhcpName"), nk.get("name")):
            nm = str(nm or "").strip().lower()
            if nm:
                self.by_name.setdefault(nm, n)
                self.by_name.setdefault(nm.split(".")[0], n)  # neighbour may report an FQDN
        for m in [n.get("mac"), *(n.get("macs") or [])]:
            m = norm_mac(m)
            if m:
                self.by_mac.setdefault(m, n)
        for ip in n.get("ips") or []:
            if str(ip).strip():
                self.by_ip.setdefault(str(ip).strip(), n)

    def find(self, *, mac: str = "", name: str = "", ip: str = "") -> dict[str, Any] | None:
        name = name.strip().lower()
        return (
            (self.by_mac.get(mac) if mac else None)
            or (self.by_name.get(name) or self.by_name.get(name.split(".")[0]) if name else None)
            or (self.by_ip.get(ip) if ip else None)
        )

    def new_id(self, prefix: str, raw: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", str(raw or "").lower()).strip("-")[:24] or "device"
        nid, c = f"{prefix}-{slug}", 1
        while nid in self.ids:
            c += 1
            nid = f"{prefix}-{slug}-{c}"
        self.ids.add(nid)
        return nid


def _near(parent: dict[str, Any], k: int) -> tuple[float, float]:
    """Place the k-th new device in a fan below its switch."""
    try:
        px, py = float(parent.get("x")), float(parent.get("y"))
    except (TypeError, ValueError):
        px, py = 260.0, 900.0
    return px + ((k % 6) - 2.5) * 130, py + 170 + (k // 6) * 95


def _upsert_port_link(links: list[dict[str, Any]], link_id: str, src_id: str, dst_id: str, sp: str, dp: str, label: str) -> bool:
    """Confirm/extend the link between two nodes, or add it. Returns True when a link was added.

    Links this integration made follow the device (cable moved to another port); links from
    elsewhere (the user, other integrations) only get missing port names filled in.
    """
    for l in links:
        if isinstance(l, dict) and {l.get("from"), l.get("to")} == {src_id, dst_id}:
            fwd = l.get("from") == src_id
            ours = l.get("source") == "nokia"
            if sp and (ours or not l.get("srcPort" if fwd else "dstPort")):
                l["srcPort" if fwd else "dstPort"] = sp
            if dp and (ours or not l.get("dstPort" if fwd else "srcPort")):
                l["dstPort" if fwd else "srcPort"] = dp
            if ours and label:
                l["label"] = label
            if not l.get("confirmed"):
                l["confirmed"] = True
            return False
    link: dict[str, Any] = {"id": link_id, "from": src_id, "to": dst_id, "type": "ethernet",
                            "confirmed": True, "label": label, "source": "nokia"}
    if sp:
        link["srcPort"] = sp
    if dp:
        link["dstPort"] = dp
    links.append(link)
    return True


def _link_lldp_neighbors(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    placed: list[tuple[dict[str, Any], dict[str, Any]]],
    idx: _MapIndex,
    now_iso: str,
    import_unmatched: bool,
) -> dict[str, Any]:
    """LLDP neighbours -> confirmed links with port names; neighbours not on the map are imported or listed."""
    created = imported = 0
    unmatched: dict[str, dict[str, Any]] = {}
    for el, src in placed:
        src_id = str(src.get("id") or "")
        for nb in el.get("neighbors") or []:
            rname = str(nb.get("remoteName") or "").strip()
            rmac, rip = norm_mac(nb.get("remoteMac")), str(nb.get("remoteIp") or "")
            dst = idx.find(mac=rmac, name=rname, ip=rip)
            if dst is None:
                key = rmac or rname.lower()
                if not import_unmatched:
                    unmatched.setdefault(key, {"name": rname or rmac, "model": "", "type": "LLDP neighbour", "mac": rmac, "ip": rip})
                    continue
                x, y = _near(src, imported)
                dst = {
                    "id": idx.new_id("nokia-nb", rname or rmac),
                    "label": rname or rmac,
                    "category": "unknown",
                    "ips": [rip] if rip else [],
                    "online": True,
                    "lastSeen": now_iso,
                    "discoveredAt": now_iso,
                    "source": "nokia",
                    "notes": f"LLDP neighbour of {src.get('label') or src_id} ({nb.get('localPort') or '?'})",
                    "x": x,
                    "y": y,
                }
                if rmac:
                    dst["mac"] = rmac
                nodes.append(dst)
                idx.add(dst)
                imported += 1
            dst_id = str(dst.get("id") or "")
            if not src_id or not dst_id or dst_id == src_id:
                continue
            sp, dp = str(nb.get("localPort") or ""), str(nb.get("remotePort") or "")
            if _upsert_port_link(links, f"nokia-lldp-{src_id}-{dst_id}", src_id, dst_id, sp, dp, f"LLDP: {sp or '?'} ↔ {dp or '?'}"):
                created += 1
    return {"created": created, "imported": imported, "unmatched": list(unmatched.values())}


def _attach_hosts(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    placed: list[tuple[dict[str, Any], dict[str, Any]]],
    idx: _MapIndex,
    now_iso: str,
    import_unmatched: bool,
) -> dict[str, Any]:
    """MAC address tables -> each device linked to the Nokia port it is plugged into."""
    nokia_ids = {str(t.get("id")) for _, t in placed}
    arp: dict[str, str] = {}
    for el, _ in placed:
        for a in el.get("arp") or []:
            m = norm_mac(a.get("mac"))
            if m and a.get("ip"):
                arp.setdefault(m, str(a["ip"]))
    # Where is each MAC learned? Skip ports that face another switch (LLDP neighbour): a MAC seen there
    # sits further down the network. Of the rest, the port with the fewest MACs is the edge port.
    best: dict[str, tuple[int, dict[str, Any], str, int]] = {}
    for el, node in placed:
        uplinks = {str(nb.get("localPort") or "") for nb in el.get("neighbors") or []}
        per_port: dict[str, int] = {}
        for f in el.get("fdb") or []:
            per_port[f["port"]] = per_port.get(f["port"], 0) + 1
        for f in el.get("fdb") or []:
            mac, port = norm_mac(f.get("mac")), str(f.get("port") or "")
            if not mac or port in uplinks:
                continue
            cand = (per_port.get(port, 1), node, port, int(f.get("vlan") or 0))
            if mac not in best or cand[0] < best[mac][0]:
                best[mac] = cand

    attached = imported = unknown_macs = links_added = 0
    unmatched: list[dict[str, Any]] = []
    per_switch_new: dict[str, int] = {}
    for mac, (_cnt, src, port, vlan) in best.items():
        src_id = str(src.get("id") or "")
        ip = arp.get(mac, "")
        dst = idx.find(mac=mac, ip=ip)
        if dst is not None and str(dst.get("id")) in nokia_ids:
            continue  # another Nokia device seen on a port without LLDP
        if dst is None:
            if not ip:
                unknown_macs += 1  # no IP known: not worth a map node
                continue
            if not import_unmatched:
                unmatched.append({"name": ip, "model": "", "type": f"Host on {src.get('label') or src_id} {port}", "mac": mac, "ip": ip})
                continue
            k = per_switch_new.get(src_id, 0)
            per_switch_new[src_id] = k + 1
            x, y = _near(src, k)
            dst = {
                "id": idx.new_id("nokia-host", ip),
                "label": ip,
                "category": "unknown",
                "ips": [ip],
                "mac": mac,
                "online": True,
                "lastSeen": now_iso,
                "discoveredAt": now_iso,
                "source": "nokia",
                "notes": f"Found on {src.get('label') or src_id} port {port}",
                "x": x,
                "y": y,
            }
            nodes.append(dst)
            idx.add(dst)
            imported += 1
        dst_id = str(dst.get("id") or "")
        # A device that moved: drop the port link this integration made earlier.
        links[:] = [l for l in links if not (isinstance(l, dict) and l.get("source") == "nokia"
                                             and str(l.get("id") or "").startswith("nokia-port-")
                                             and l.get("to") == dst_id and l.get("from") != src_id)]
        if _upsert_port_link(links, f"nokia-port-{src_id}-{dst_id}", src_id, dst_id, port, "", port + (f" · VLAN {vlan}" if vlan > 1 else "")):
            links_added += 1
        dst["nokiaPort"] = {"device": str(src.get("label") or src_id), "port": port, "vlan": vlan, "mac": mac, "syncedAt": now_iso}
        attached += 1
    return {"attached": attached, "imported": imported, "linksAdded": links_added, "unknownMacs": unknown_macs, "unmatched": unmatched}


def apply_nokia_snapshot(
    topo: dict[str, Any],
    snap: dict[str, Any],
    now_iso: str,
    *,
    import_unmatched: bool = False,
) -> dict[str, Any]:
    nodes = topo.setdefault("nodes", [])
    links = topo.setdefault("links", [])
    by_neid: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    by_label: dict[str, dict[str, Any]] = {}
    existing_ids: set[str] = set()
    gateway_id: str | None = None

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if nid:
            existing_ids.add(nid)
            if gateway_id is None and str(n.get("category") or "").lower() == "router":
                gateway_id = nid
        for ip in (n.get("ips") or []):
            by_ip[str(ip).strip()] = n
        lbl = str(n.get("label") or "").strip().lower()
        if lbl:
            by_label[lbl] = n
        nk = n.get("nokia") if isinstance(n.get("nokia"), dict) else {}
        if nk.get("neId"):
            by_neid[str(nk["neId"]).strip()] = n

    matched = 0
    imported = 0
    unmatched = 0
    unmatched_sample: list[dict[str, Any]] = []
    placed: list[tuple[dict[str, Any], dict[str, Any]]] = []  # (element, its map node)

    for el in (snap.get("elements") or []):
        if not isinstance(el, dict):
            continue
        ne_id = str(el.get("id") or "").strip()
        name = str(el.get("name") or ne_id or "Nokia Switch").strip()
        ip = str(el.get("ip") or "").strip()
        model = str(el.get("model") or "Nokia").strip()
        target = (
            (by_neid.get(ne_id) if ne_id else None)
            or (by_ip.get(ip) if ip else None)
            or (by_label.get(name.lower()) if name and name.lower() != "nokia switch" else None)
        )
        if el.get("error"):  # no answer: what is known about it stays
            if target is not None:
                target["nokia"] = {**(target.get("nokia") or {}), "error": el["error"]}
            continue
        known = target.get("nokia") if target is not None and isinstance(target.get("nokia"), dict) else {}
        nk_meta = {
            "neId": ne_id,
            "mode": str(snap.get("mode") or "nsp"),
            "name": name,
            "model": model,
            "version": str(el.get("version") or ""),
            "portsTotal": int(el.get("portsTotal") or 0),
            "portsUp": int(el.get("portsUp") or 0),
            "syncedAt": now_iso,
        }
        if target is None:
            if not import_unmatched:
                unmatched += 1
                if len(unmatched_sample) < 6:
                    unmatched_sample.append({"name": name, "model": model, "type": "Nokia NE", "mac": "", "ip": ip})
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", (name or ne_id or "nokia").lower()).strip("-")[:24] or "nokia"
            new_id = f"nokia-{slug}"
            c = 1
            while new_id in existing_ids:
                c += 1
                new_id = f"nokia-{slug}-{c}"
            existing_ids.add(new_id)
            target = {
                "id": new_id,
                "label": name,
                "category": _infer_nokia_category(model),
                "ips": [ip] if ip else [],
                "vendor": f"Nokia {model}".strip() if not model.lower().startswith("nokia") else model,
                "discoveredAt": now_iso,
                "source": "nokia",
                "notes": f"Imported from Nokia {str(snap.get('mode') or 'NSP').upper()}",
                "x": 260 + (imported % 6) * 190,
                "y": 900 + (imported // 6) * 120,
            }
            nodes.append(target)
            if ne_id:
                by_neid[ne_id] = target
            if ip:
                by_ip[ip] = target
            # Devices that report LLDP neighbours get real links below instead of a guessed one.
            if gateway_id and gateway_id != new_id and not el.get("neighbors"):
                links.append({
                    "id": f"nokia-{gateway_id}-{new_id}",
                    "from": gateway_id,
                    "to": new_id,
                    "type": "ethernet",
                    "label": "Nokia",
                    "confirmed": False,
                    "source": "nokia",
                })
            imported += 1
        else:
            matched += 1

        if isinstance(el.get("online"), bool):
            target["online"] = el["online"]
        if el.get("online"):
            target["lastSeen"] = now_iso
        if ip and ip not in (target.get("ips") or []):
            target.setdefault("ips", []).append(ip)
        if not target.get("vendor"):
            target["vendor"] = f"Nokia {model}".strip() if not model.lower().startswith("nokia") else model
        pc = int(el.get("portsTotal") or 0)
        if pc > 0 and (not target.get("portCapacity") or target.get("portCapacitySource") == "nokia"):
            target["portCapacity"] = min(64, pc)
            target["portCapacitySource"] = "nokia"
        if isinstance(el.get("ports"), list) and el["ports"]:
            target["switchPorts"] = el["ports"]
        for key in ("uptimeSec", "sysObjectId"):
            if el.get(key):
                nk_meta[key] = el[key]
        sros = el.get("sros") if isinstance(el.get("sros"), dict) else None
        if sros and isinstance(sros.get("counts"), dict):
            # only the counts go on the map node; the full tables live in nokia_sros_state.json
            nk_meta["sros"] = dict(sros["counts"], polledAt=sros.get("polledAt", ""))
        elif known.get("sros"):
            nk_meta["sros"] = known["sros"]
        target["nokia"] = nk_meta
        placed.append((el, target))

    idx = _MapIndex(nodes)
    lldp = _link_lldp_neighbors(nodes, links, placed, idx, now_iso, import_unmatched)
    hosts = _attach_hosts(nodes, links, placed, idx, now_iso, import_unmatched)
    for item in lldp["unmatched"] + hosts["unmatched"]:
        unmatched += 1
        if len(unmatched_sample) < 6:
            unmatched_sample.append(item)

    return {
        "matched": matched,
        "imported": imported + lldp["imported"] + hosts["imported"],
        "linksCreated": lldp["created"] + hosts["linksAdded"],
        "neighborsImported": lldp["imported"],
        "devicesAttached": hosts["attached"],
        "hostsImported": hosts["imported"],
        "unknownMacs": hosts["unknownMacs"],
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "elementCount": int(snap.get("elementCount") or 0),
    }


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router. serve_map's background worker polls
# SR OS services on its own schedule, with config_from() and record_sros() from here.

def _port(val: Any, default: int) -> int:
    try:
        p = int(val)
        return p if 1 <= p <= 65535 else default
    except (TypeError, ValueError):
        return default


def _saved(settings: dict[str, Any]) -> dict[str, Any]:
    nc = settings.get("nokia")
    return dict(nc) if isinstance(nc, dict) else {}


def config_from(nc: dict[str, Any], body: dict[str, Any] | None = None) -> NokiaConfig:
    """The client configuration from the saved settings, with what is typed in the form over them."""
    body = body or {}
    mode = str(body.get("mode") or nc.get("mode") or "nsp").strip().lower()
    return NokiaConfig(
        enabled=True,
        mode=mode,
        host=str(body.get("host") or nc.get("host") or "").strip(),
        port=_port(body.get("port") or nc.get("port"), 161 if mode == "sros" else 443),
        https=(body.get("https") if "https" in body else nc.get("https", True)) is not False,
        verify_ssl=bool(body.get("verifySsl", nc.get("verifySsl", False))),
        username=str(body.get("username") or nc.get("username") or "").strip(),
        password=str(body.get("password") or nc.get("password") or "").strip(),
        bearer_token=str(body.get("bearerToken") or ("" if body.get("password") else nc.get("bearerToken")) or "").strip(),  # a token goes before a password
        community=str(body.get("community") or nc.get("community") or "").strip(),
        snmp_version=str(body.get("snmpVersion") or nc.get("snmpVersion") or "v2c").strip().lower(),
        timetra=(body.get("timetra") if "timetra" in body else nc.get("timetra", True)) is not False,
    )


def typed_config(nc: dict[str, Any], body: dict[str, Any]) -> NokiaConfig:
    """config_from() for a test or a sync from the form. A saved password, token or community goes only to the servers it was
    saved for."""
    new, old = config_from(nc, body), config_from(nc)
    if new.mode == "sros":
        same = set(split_hosts(new.host)) <= set(split_hosts(old.host)) and new.port == old.port
        secrets = ("community",)
    else:
        same = NokiaSwitchClient(new)._base_url() == NokiaSwitchClient(old)._base_url()
        secrets = ("password", "bearerToken")
    if not same and any(nc.get(k) for k in secrets) and not any(str(body.get(k) or "").strip() for k in secrets):
        raise KeyedError("errSecretNewAddress", "The address changed. Enter the password or token again.")
    return new


def record_sros(data_dir: Path, settings: dict[str, Any], polls: list[dict[str, Any]], log: Callable[[str], None]) -> int:
    """Store SR OS service polls, alert on state changes. Returns the number of changes."""
    from z9_alert_routing import send_routed_alert
    from nokia_sros_mib import forget_hosts, record_poll
    events: list[dict[str, Any]] = []
    for d in polls:
        if isinstance(d, dict) and d.get("host"):
            events += record_poll(data_dir, str(d["host"]), str(d.get("name") or d["host"]), d)
    forget_hosts(data_dir, {*split_hosts(_saved(settings).get("host") or ""), *(str(d.get("host")) for d in polls)})
    if events and _saved(settings).get("alertOnChange", True) is not False:
        bad = [e for e in events if e.get("severity") == "critical"]
        title = f"Nokia SR OS: {len(bad)} down, {len(events) - len(bad)} other change(s)" if bad else f"Nokia SR OS: {len(events)} change(s)"
        lines = [e["summary"] for e in (bad + [e for e in events if e not in bad])[:25]]
        if len(events) > 25:
            lines.append(f"… and {len(events) - 25} more")
        try:
            send_routed_alert(settings, title, "\n".join(lines), severity="critical" if bad else "info")
        except Exception as exc:
            log(f"Nokia SR OS alert failed: {exc}")
    return len(events)


def _route_config(req: Any) -> None:
    nc = _saved(req.settings())
    req.send(200, {
        "ok": True,
        "config": {
            "enabled": bool(nc.get("enabled")),
            "mode": str(nc.get("mode") or "nsp"),
            "host": str(nc.get("host") or ""),
            "port": int(nc.get("port") or 443),
            "https": nc.get("https") is not False,
            "verifySsl": bool(nc.get("verifySsl")),
            "username": str(nc.get("username") or ""),
            "hasPassword": bool(nc.get("password")),
            "hasToken": bool(nc.get("bearerToken")),
            "hasCommunity": bool(nc.get("community")),
            "snmpVersion": str(nc.get("snmpVersion") or "v2c"),
            "timetra": nc.get("timetra", True) is not False,
            "pollMin": int(nc.get("pollMin", 5) if nc.get("pollMin") is not None else 5),
            "alertOnChange": nc.get("alertOnChange", True) is not False,
        },
    })


def _route_services(req: Any) -> None:
    from nokia_sros_mib import load_state
    st = load_state(req.data_dir)
    mine = split_hosts(_saved(req.settings()).get("host") or "")
    req.send(200, {"ok": True, "hosts": {h: d for h, d in (st.get("hosts") or {}).items() if h in mine}, "events": list(reversed((st.get("events") or [])[-100:]))})


def _route_save(req: Any) -> None:
    body = req.body(allow_empty=True)

    def _mut(settings: dict[str, Any]) -> None:
        nc = _saved(settings)
        nc["enabled"] = bool(body.get("enabled", True))
        nc["mode"] = str(body.get("mode") or nc.get("mode") or "nsp").strip().lower()
        nc["host"] = str(body.get("host") or "").strip()
        nc["port"] = _port(body.get("port"), 161 if nc["mode"] == "sros" else 443)
        nc["https"] = body.get("https") is not False
        nc["verifySsl"] = bool(body.get("verifySsl"))
        nc["username"] = str(body.get("username") or "").strip()
        if str(body.get("password") or "").strip():
            nc.pop("bearerToken", None)  # a saved token would go before the new password
        for k in ("password", "bearerToken", "community"):  # empty keeps the saved one
            if str(body.get(k) or "").strip():
                nc[k] = str(body[k]).strip()
        if str(body.get("snmpVersion") or "").strip().lower() in ("v1", "v2c"):
            nc["snmpVersion"] = str(body["snmpVersion"]).strip().lower()
        if "pollMin" in body:
            try:
                nc["pollMin"] = max(0, min(60, int(body.get("pollMin") or 0)))
            except (TypeError, ValueError):
                pass
        for k in ("timetra", "alertOnChange"):
            if k in body:
                nc[k] = body.get(k) is not False
        settings["nokia"] = nc

    req.update_settings(_mut)
    req.send(200, {"ok": True})


def _route_test(req: Any) -> None:
    try:
        req.send(200, NokiaSwitchClient(typed_config(_saved(req.settings()), req.body(allow_empty=True))).test_connection())
    except Exception as exc:
        req.send(400, refusal(exc))


def _route_sync(req: Any) -> None:
    body = req.body(allow_empty=True)
    settings = req.settings()
    now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    changes = 0
    try:
        client = NokiaSwitchClient(typed_config(_saved(settings), body))
        snap = client.fetch_snapshot()  # before the lock: a slow device must not hold up the scan and the editor
        elements = [el for el in snap.get("elements") or [] if isinstance(el, dict)]
        if snap.get("mode") == "sros" and client.cfg.timetra:
            polls = [{"host": el["ip"], **el} if el.get("error") else el["sros"] for el in elements if el.get("error") or isinstance(el.get("sros"), dict)]
            changes = record_sros(req.data_dir, settings, polls, req.service("log")) if polls else 0
        _need_one(snap)
    except Exception as exc:
        req.send(400, refusal(exc))
        return
    with req.service("scan_lock"):
        topo = req.topology()
        res = apply_nokia_snapshot(topo, snap, now_iso, import_unmatched=bool(body.get("importUnmatched")))
        meta = topo.setdefault("meta", {})
        meta["version"] = int(meta.get("version") or 1) + 1
        req.service("save_topology")(topo)
    for el in elements:  # keep the reply small: counts only
        cnt = (el.pop("sros", None) or {}).get("counts")
        if cnt:
            el["srosCounts"] = cnt
    req.send(200, {
        "ok": True,
        "version": meta["version"],
        "snapshot": snap,
        **{k: res.get(k, 0) for k in ("matched", "imported", "unmatched", "linksCreated", "devicesAttached", "neighborsImported", "hostsImported", "unknownMacs")},
        "unmatchedSample": res.get("unmatchedSample") or [],
        "srosChanges": changes,
        "topology": topo,
    })


ROUTES = [
    ("GET", "/api/v24/nokia", _route_config, None),
    ("GET", "/api/v24/nokia/services", _route_services, None),
    ("POST", "/api/v24/nokia/save", _route_save, None),
    ("POST", "/api/v24/nokia/test", _route_test, None),
    ("POST", "/api/v24/nokia/sync", _route_sync, None),
]
