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
import json
import re
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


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

    def _ssl_context(self) -> ssl.SSLContext | None:
        if not self.cfg.https:
            return None
        ctx = ssl.create_default_context()
        if not self.cfg.verify_ssl:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def _base_url(self) -> str:
        scheme = "https" if self.cfg.https else "http"
        host = self.cfg.host.strip().rstrip("/")
        if host.startswith(("http://", "https://")):
            return host
        default_port = 443 if self.cfg.https else 80
        if self.cfg.port and int(self.cfg.port) != default_port and ":" not in host:
            return f"{scheme}://{host}:{int(self.cfg.port)}"
        return f"{scheme}://{host}"

    def _request_json(self, method: str, path: str, headers: dict[str, str] | None = None, body: Any = None) -> Any:
        url = f"{self._base_url()}{path}"
        hdrs = {"Accept": "application/json", "User-Agent": "LAN-NOC/2.4"}
        if headers:
            hdrs.update(headers)
        data: bytes | None = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        with urllib.request.urlopen(req, timeout=self.cfg.timeout, context=self._ssl_context()) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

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
            raise RuntimeError("Nokia NSP auth did not return an access_token")
        ttl = int(res.get("expires_in") or 300)
        self._cached_token = tok
        self._token_expires_at = now + max(30, ttl - 30)
        return tok

    def _fetch_nsp_snapshot(self) -> dict[str, Any]:
        tok = self._get_nsp_token()
        hdrs = {
            "Authorization": f"Bearer {tok}",
            "Accept": "application/yang-data+json, application/json",
        }
        raw_elements: list[dict[str, Any]] = []
        source_path = "/restconf/data/nsp-equipment:network/network-element"
        try:
            data = self._request_json("GET", source_path, headers=hdrs)
            raw_elements = (
                data.get("nsp-equipment:network-element")
                or data.get("network-element")
                or (data.get("nsp-equipment:network") or {}).get("network-element")
                or []
            )
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                tok = self._get_nsp_token(force=True)
                hdrs["Authorization"] = f"Bearer {tok}"
            source_path = "/restconf/data/nsp-inventory:nsp-inventory/managed-elements"
            data = self._request_json("GET", source_path, headers=hdrs)
            raw_elements = (
                data.get("nsp-inventory:managed-elements", {}).get("managed-element")
                or data.get("managed-element")
                or []
            )

        elements: list[dict[str, Any]] = []
        up_ports = 0
        total_ports = 0
        for el in raw_elements if isinstance(raw_elements, list) else []:
            ne_id = str(el.get("ne-id") or el.get("id") or el.get("ip-address") or "").strip()
            name = str(el.get("name") or el.get("ne-name") or ne_id or "Nokia Switch").strip()
            ip = str(el.get("ip-address") or el.get("ne-id") or "").strip()
            model = str(el.get("type") or el.get("product") or el.get("chassis-type") or "Nokia NSP NE").strip()
            version = str(el.get("version") or el.get("software-version") or "").strip()
            oper = str(el.get("oper-state") or el.get("reachability") or el.get("status") or "up").lower()
            online = oper in ("up", "reachable", "managed", "connected", "active", "true")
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
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "get",
            "params": {
                "commands": [
                    {"path": "/system/information", "datastore": "state"},
                    {"path": "/interface[name=*]", "datastore": "state"},
                ]
            },
        }
        res = self._request_json("POST", "/jsonrpc", headers=hdrs, body=payload)
        results = res.get("result") or []
        sys_info = results[0] if len(results) > 0 and isinstance(results[0], dict) else {}
        ifaces_raw = results[1] if len(results) > 1 and isinstance(results[1], dict) else {}
        ifaces = ifaces_raw.get("srl_nokia-interfaces:interface") or ifaces_raw.get("interface") or []
        ports: list[dict[str, Any]] = []
        up_ports = 0
        for iface in ifaces if isinstance(ifaces, list) else []:
            iname = str(iface.get("name") or "")
            if not iname or iname.startswith("lo"):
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
        name = str(sys_info.get("hostname") or self.cfg.host)
        version = str(sys_info.get("version") or "")
        platform = str(sys_info.get("platform") or "Nokia SR Linux")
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
                "ports": ports[:64],
            }],
        }

    # ── SR OS / SAS-OS over SNMP ────────────────────────────────────────────
    def _snmp_port(self) -> int:
        # The card's port field defaults to the HTTPS port for the other modes.
        p = int(self.cfg.port or 0)
        return 161 if p in (0, 80, 443) else p

    def _poll_sros_host(self, host: str) -> dict[str, Any]:
        from snmp_client import snmp_bulk_walk, snmp_get, poll_lldp_cdp_neighbors

        kw = {
            "community": self.cfg.community or "public",
            "version": self.cfg.snmp_version or "v2c",
            "port": self._snmp_port(),
            "timeout": max(1.0, min(float(self.cfg.timeout or 8.0), 5.0)),
        }
        try:
            sysv = snmp_get(host, [SYS_DESCR, SYS_OBJECT_ID, SYS_UPTIME, SYS_NAME], **kw)
        except Exception as exc:  # unreachable, wrong community, SNMP disabled
            return {"id": host, "name": host, "ip": host, "model": "Nokia SR OS", "version": "", "online": False,
                    "portsTotal": 0, "portsUp": 0, "error": str(exc) or exc.__class__.__name__}
        descr = str(sysv.get(SYS_DESCR) or "")
        model, version = parse_sros_sysdescr(descr)
        name = str(sysv.get(SYS_NAME) or "").strip() or host
        ticks = sysv.get(SYS_UPTIME)

        cols: dict[str, dict[str, Any]] = {}
        for key, oid in IF_COLUMNS.items():
            try:
                for row_oid, val in snmp_bulk_walk(host, oid, max_rows=4096, **kw):
                    cols.setdefault(row_oid.rsplit(".", 1)[-1], {})[key] = val
            except Exception:
                continue  # a missing column must not hide the rest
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

        neighbors: list[dict[str, str]] = []
        try:
            neighbors = [n for n in poll_lldp_cdp_neighbors(host, **kw) if n.get("protocol") == "LLDP"]
        except Exception:
            pass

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
            "ports": ports[:128],
            "neighbors": neighbors[:128],
        }

    def _fetch_sros_snapshot(self) -> dict[str, Any]:
        hosts = split_hosts(self.cfg.host)
        if not hosts:
            raise RuntimeError("Nokia host is required")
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
            "errors": [{"host": e["ip"], "error": e["error"]} for e in elements if e.get("error")][:8],
            "elements": elements,
        }

    def fetch_snapshot(self) -> dict[str, Any]:
        if not self.cfg.host:
            raise RuntimeError("Nokia host is required")
        mode = (self.cfg.mode or "nsp").strip().lower()
        if mode == "sros":
            return self._fetch_sros_snapshot()
        if mode == "srlinux":
            return self._fetch_srlinux_snapshot()
        return self._fetch_nsp_snapshot()

    def test_connection(self) -> dict[str, Any]:
        snap = self.fetch_snapshot()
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


def _link_lldp_neighbors(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    placed: list[tuple[dict[str, Any], dict[str, Any]]],
) -> int:
    """Turn LLDP neighbours reported by the devices into confirmed links with port names."""
    by_name: dict[str, dict[str, Any]] = {}
    for n in nodes:
        if not isinstance(n, dict):
            continue
        names = [n.get("label"), (n.get("nokia") or {}).get("name") if isinstance(n.get("nokia"), dict) else None]
        for nm in names:
            nm = str(nm or "").strip().lower()
            if nm:
                by_name.setdefault(nm, n)
                by_name.setdefault(nm.split(".")[0], n)  # neighbour may report an FQDN

    def pair_link(a: str, b: str) -> dict[str, Any] | None:
        for l in links:
            if isinstance(l, dict) and {l.get("from"), l.get("to")} == {a, b}:
                return l
        return None

    created = 0
    for el, src in placed:
        src_id = str(src.get("id") or "")
        for nb in el.get("neighbors") or []:
            rname = str(nb.get("remoteName") or "").strip().lower()
            dst = by_name.get(rname) or by_name.get(rname.split(".")[0]) if rname else None
            if not dst or not src_id or dst.get("id") == src_id:
                continue
            dst_id = str(dst["id"])
            sp, dp = str(nb.get("localPort") or ""), str(nb.get("remotePort") or "")
            existing = pair_link(src_id, dst_id)
            if existing:
                # The other device reports the same cable; just fill in what is missing.
                fwd = existing.get("from") == src_id
                if sp and not existing.get("srcPort" if fwd else "dstPort"):
                    existing["srcPort" if fwd else "dstPort"] = sp
                if dp and not existing.get("dstPort" if fwd else "srcPort"):
                    existing["dstPort" if fwd else "srcPort"] = dp
                if not existing.get("confirmed"):
                    existing["confirmed"] = True
                continue
            link: dict[str, Any] = {
                "id": f"nokia-lldp-{src_id}-{dst_id}",
                "from": src_id,
                "to": dst_id,
                "type": "ethernet",
                "confirmed": True,
                "label": f"LLDP: {sp or '?'} ↔ {dp or '?'}",
                "source": "nokia",
            }
            if sp:
                link["srcPort"] = sp
            if dp:
                link["dstPort"] = dp
            links.append(link)
            created += 1
    return created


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

        target["online"] = bool(el.get("online", True))
        if target["online"]:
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
            target["ports"] = el["ports"]
        for key in ("uptimeSec", "sysObjectId", "error"):
            if el.get(key):
                nk_meta[key] = el[key]
        target["nokia"] = nk_meta
        placed.append((el, target))

    links_created = _link_lldp_neighbors(nodes, links, placed)

    return {
        "matched": matched,
        "imported": imported,
        "linksCreated": links_created,
        "unmatched": unmatched,
        "unmatchedSample": unmatched_sample,
        "elementCount": int(snap.get("elementCount") or 0),
    }
