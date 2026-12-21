"""Z9 Control Center Core homelab features: vendor polling, syslog/traps, path tracer, DHCP/DNS, config backups, EOL, containers, racks, WoL, iPerf, expiry calendar, VPN overlay, ISP SLA, VLAN audit, NetFlow v5, health score, change history, DNS blockers, incidents, TrueNAS, annotations, port baselines, profiles, Ansible inventory.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from pathlib import Path
from typing import Any, Callable


# ============================================================================
# LAN NOC v2.3.0 Extended Backend Features (zero-dependency Python 3.12 stdlib):
#   1. Saved Vendor Integrations & Auto-Polling (Proxmox, ZTE, Huawei, TP-Link, Netgear, Linksys, FortiGate)
#   2. UDP Syslog (:5140) & SNMP Trap (:1620) Receiver + Live Log Stream
#   3. Interactive Cable/Patch-Panel Path Tracer & Rack Power Tree
#   4. DHCP Lease / IP Conflict & Parallel Forward/Reverse DNS Explorer
#   5. Automated Scheduled Config Backups & Drift Alerts
#   6. Hardware / Firmware Lifecycle & EOL Tracker
# ============================================================================

from lannoc_noc_features import (
    _now_iso,
    _read_json,
    _write_json,
    backup_device_config,
    diff_config_backups,
    fetch_proxmox_resources,
    get_ups_power_mappings,
)
from lannoc_vendor_clients import dispatch_vendor_probe
import lannoc_config_backup as _cfgstore

# ---------------------------------------------------------------------------
# 1. Saved Vendor Integrations & Auto-Polling
# ---------------------------------------------------------------------------
def _mask_secret(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if len(s) <= 4:
        return "••••"
    return "••••" + s[-4:]


def get_vendor_configs(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "vendor_configs.json", [])
    if not isinstance(rows, list):
        return []
    if include_secrets:
        return rows
    masked = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        item = dict(r)
        for sk in ("password", "apiToken", "tokenSecret"):
            if item.get(sk):
                item[f"{sk}Masked"] = _mask_secret(item[sk])
                item[sk] = ""
        masked.append(item)
    return masked


def save_vendor_configs(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {str(x.get("id")): x for x in get_vendor_configs(data_dir, include_secrets=True) if isinstance(x, dict) and x.get("id")}
    cleaned: list[dict[str, Any]] = []
    for r in incoming or []:
        if not isinstance(r, dict):
            continue
        vid = str(r.get("id") or secrets.token_hex(4))
        prev = existing.get(vid, {})
        entry = {
            "id": vid,
            "name": str(r.get("name") or r.get("vendor") or "Integration").strip(),
            "vendor": str(r.get("vendor") or "").strip().lower(),
            "host": str(r.get("host") or "").strip(),
            "port": int(r.get("port") or 0),
            "username": str(r.get("username") or "").strip(),
            "tokenId": str(r.get("tokenId") or "").strip(),
            "enabled": bool(r.get("enabled", True)),
            "password": str(r.get("password") or "") or str(prev.get("password") or ""),
            "apiToken": str(r.get("apiToken") or "") or str(prev.get("apiToken") or ""),
            "tokenSecret": str(r.get("tokenSecret") or "") or str(prev.get("tokenSecret") or ""),
        }
        cleaned.append(entry)
    _write_json(data_dir / "vendor_configs.json", cleaned)
    return get_vendor_configs(data_dir, include_secrets=False)


def poll_all_vendor_configs(data_dir: Path) -> dict[str, Any]:
    configs = get_vendor_configs(data_dir, include_secrets=True)
    results: dict[str, Any] = {}
    for cfg in configs:
        if not cfg.get("enabled", True):
            continue
        vid = cfg["id"]
        vendor = cfg.get("vendor", "")
        try:
            if vendor == "proxmox":
                res = fetch_proxmox_resources(
                    cfg.get("host", ""),
                    cfg.get("tokenId", ""),
                    cfg.get("tokenSecret", ""),
                    cfg.get("port") or 8006,
                )
            else:
                res = dispatch_vendor_probe(cfg)
            results[vid] = {
                "id": vid,
                "name": cfg.get("name", vendor),
                "vendor": vendor,
                "host": cfg.get("host", ""),
                "polledAt": _now_iso(),
                **res,
            }
        except Exception as exc:
            results[vid] = {"id": vid, "name": cfg.get("name", vendor), "vendor": vendor, "ok": False, "error": str(exc)}
    payload = {"updatedAt": _now_iso(), "items": list(results.values())}
    _write_json(data_dir / "vendor_live.json", payload)
    return {"ok": True, **payload}


def get_vendor_live_state(data_dir: Path) -> dict[str, Any]:
    data = _read_json(data_dir / "vendor_live.json", {"updatedAt": None, "items": []})
    return {"ok": True, **(data if isinstance(data, dict) else {"items": []})}


# ---------------------------------------------------------------------------
# 2. UDP Syslog & SNMP Trap Receiver + Live Log Stream
# ---------------------------------------------------------------------------
_SYSLOG_LOCK = threading.Lock()
_SYSLOG_STOP = threading.Event()
_SYSLOG_THREADS: list[threading.Thread] = []
_SYSLOG_STATE: dict[str, Any] = {
    "running": False,
    "syslogPort": 5140,
    "trapPort": 1620,
    "lastError": "",
}
_SYSLOG_SEV_NAMES = ("emerg", "alert", "crit", "err", "warn", "notice", "info", "debug")


def _append_syslog_event(data_dir: Path, evt: dict[str, Any], topo_nodes: list[dict[str, Any]] | None = None) -> None:
    ip = evt.get("sourceIp", "")
    if topo_nodes and ip:
        for n in topo_nodes:
            if n.get("ip") == ip or ip in (n.get("ips") or []):
                evt["nodeId"] = n.get("id", "")
                evt["nodeName"] = n.get("label") or n.get("id") or ip
                break
    path = data_dir / "syslog_traps.json"
    with _SYSLOG_LOCK:
        rows = _read_json(path, [])
        if not isinstance(rows, list):
            rows = []
        rows.append(evt)
        if len(rows) > 500:
            rows = rows[-500:]
        _write_json(path, rows)


def _parse_syslog_packet(raw: bytes, src_ip: str) -> dict[str, Any]:
    text = raw.decode("utf-8", errors="replace").strip()
    severity = "info"
    facility = 1
    msg = text
    m = re.match(r"^<(\d{1,3})>(.*)$", text, flags=re.S)
    if m:
        pri = int(m.group(1))
        facility = pri >> 3
        sev_idx = pri & 7
        severity = _SYSLOG_SEV_NAMES[sev_idx] if 0 <= sev_idx < len(_SYSLOG_SEV_NAMES) else "info"
        msg = m.group(2).strip()
    return {
        "id": secrets.token_hex(5),
        "kind": "syslog",
        "sourceIp": src_ip,
        "facility": facility,
        "severity": severity,
        "message": msg[:800],
        "ts": _now_iso(),
    }


def _parse_snmp_trap_packet(raw: bytes, src_ip: str) -> dict[str, Any]:
    # Extract readable ASCII tokens/OID hints safely without external ASN.1 libs
    ascii_parts = re.findall(rb"[ -~]{3,}", raw)
    summary = " | ".join(p.decode("ascii", errors="ignore") for p in ascii_parts[:8]) or f"SNMP Trap ({len(raw)} bytes)"
    return {
        "id": secrets.token_hex(5),
        "kind": "snmp-trap",
        "sourceIp": src_ip,
        "severity": "warn",
        "message": summary[:800],
        "ts": _now_iso(),
    }


def start_syslog_trap_listeners(
    data_dir: Path,
    topo_loader: Callable[[], dict[str, Any]],
    syslog_port: int = 5140,
    trap_port: int = 1620,
) -> dict[str, Any]:
    stop_syslog_trap_listeners()
    _SYSLOG_STOP.clear()
    _SYSLOG_STATE["syslogPort"] = int(syslog_port or 5140)
    _SYSLOG_STATE["trapPort"] = int(trap_port or 1620)
    _SYSLOG_STATE["lastError"] = ""

    def _udp_loop(port: int, kind: str) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(1.0)
        try:
            sock.bind(("0.0.0.0", port))
        except Exception as exc:
            _SYSLOG_STATE["lastError"] = f"{kind} UDP :{port} bind failed: {exc}"
            sock.close()
            return
        try:
            while not _SYSLOG_STOP.is_set():
                try:
                    data, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except Exception:
                    break
                try:
                    nodes = (topo_loader() or {}).get("nodes") or []
                except Exception:
                    nodes = []
                evt = _parse_syslog_packet(data, addr[0]) if kind == "syslog" else _parse_snmp_trap_packet(data, addr[0])
                _append_syslog_event(data_dir, evt, nodes)
        finally:
            sock.close()

    t1 = threading.Thread(target=_udp_loop, args=(_SYSLOG_STATE["syslogPort"], "syslog"), daemon=True, name="noc-syslog")
    t2 = threading.Thread(target=_udp_loop, args=(_SYSLOG_STATE["trapPort"], "trap"), daemon=True, name="noc-snmp-trap")
    t1.start()
    t2.start()
    _SYSLOG_THREADS[:] = [t1, t2]
    _SYSLOG_STATE["running"] = True
    return get_syslog_trap_state(data_dir)


def stop_syslog_trap_listeners() -> dict[str, Any]:
    _SYSLOG_STOP.set()
    for t in _SYSLOG_THREADS:
        t.join(timeout=1.5)
    _SYSLOG_THREADS.clear()
    _SYSLOG_STATE["running"] = False
    return {"ok": True, **_SYSLOG_STATE}


def get_syslog_trap_state(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(data_dir / "syslog_traps.json", [])
    if not isinstance(rows, list):
        rows = []
    return {"ok": True, **_SYSLOG_STATE, "events": list(reversed(rows[-200:]))}


def clear_syslog_traps(data_dir: Path) -> dict[str, Any]:
    _write_json(data_dir / "syslog_traps.json", [])
    return get_syslog_trap_state(data_dir)


def emit_test_syslog_trap(data_dir: Path, topo_nodes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    evt = {
        "id": secrets.token_hex(5),
        "kind": "syslog",
        "sourceIp": "127.0.0.1",
        "facility": 1,
        "severity": "notice",
        "message": "LAN NOC test syslog/trap event",
        "ts": _now_iso(),
    }
    _append_syslog_event(data_dir, evt, topo_nodes)
    return get_syslog_trap_state(data_dir)


# ---------------------------------------------------------------------------
# 3. Interactive Cable & Patch-Panel Tracer + Rack Power Tree
# ---------------------------------------------------------------------------
def trace_node_path(data_dir: Path, topo: dict[str, Any], node_id: str) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topo.get("links") or []) if isinstance(l, dict)]
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    if node_id not in by_id:
        return {"ok": False, "error": "Device not found"}

    adj: dict[str, list[tuple[str, dict[str, Any]]]] = collections.defaultdict(list)
    for l in links:
        a = str(l.get("source") or l.get("from") or "")
        b = str(l.get("target") or l.get("to") or "")
        if a in by_id and b in by_id:
            adj[a].append((b, l))
            adj[b].append((a, l))

    # Find root (WAN or router)
    roots = [str(n.get("id")) for n in nodes if str(n.get("category") or "").lower() in ("wan", "modem", "router")]
    path_hops: list[dict[str, Any]] = []
    if roots:
        root_set = set(roots)
        q = collections.deque([(node_id, [(node_id, None)])])
        visited = {node_id}
        found_chain = None
        while q:
            cur, chain = q.popleft()
            if cur in root_set:
                found_chain = list(reversed(chain))
                break
            for nxt, lnk in adj.get(cur, []):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append((nxt, chain + [(nxt, lnk)]))
        if found_chain:
            for nid, lnk in found_chain:
                nd = by_id[nid]
                path_hops.append({
                    "id": nid,
                    "label": nd.get("label") or nid,
                    "category": nd.get("category") or "",
                    "ip": nd.get("ip") or "",
                    "port": (lnk or {}).get("port") or (lnk or {}).get("label") or "",
                    "vlan": (lnk or {}).get("vlan") or nd.get("vlan") or "",
                })
    if not path_hops:
        nd = by_id[node_id]
        path_hops.append({"id": node_id, "label": nd.get("label") or node_id, "category": nd.get("category") or "", "ip": nd.get("ip") or "", "port": "", "vlan": nd.get("vlan") or ""})

    # Find connected UPS from ups_mappings.json
    ups_map = get_ups_power_mappings(data_dir)
    powered_by = []
    for ups_id, dev_ids in ups_map.items():
        if node_id in (dev_ids or []):
            u_node = by_id.get(ups_id, {})
            powered_by.append({"upsId": ups_id, "label": u_node.get("label") or ups_id, "ip": u_node.get("ip") or ""})

    # Build Rack Power Tree
    power_tree = []
    for ups_id, dev_ids in ups_map.items():
        u_node = by_id.get(ups_id, {})
        power_tree.append({
            "upsId": ups_id,
            "label": u_node.get("label") or ups_id,
            "ip": u_node.get("ip") or "",
            "devices": [{"id": d, "label": (by_id.get(d) or {}).get("label") or d, "ip": (by_id.get(d) or {}).get("ip") or ""} for d in (dev_ids or [])],
        })

    return {"ok": True, "nodeId": node_id, "hops": path_hops, "poweredBy": powered_by, "powerTree": power_tree}


# ---------------------------------------------------------------------------
# 4. DHCP Lease / IP Conflict & DNS Record Explorer
# ---------------------------------------------------------------------------
def analyze_dhcp_and_dns(topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    ip_owners: dict[str, list[str]] = collections.defaultdict(list)
    mac_owners: dict[str, list[str]] = collections.defaultdict(list)

    for n in nodes:
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in ([n.get("ip")] + list(n.get("ips") or [])):
            ip_s = str(ip or "").strip()
            if ip_s:
                if lbl not in ip_owners[ip_s]:
                    ip_owners[ip_s].append(lbl)
        mac_s = str(n.get("mac") or "").strip().upper()
        if mac_s:
            mac_owners[mac_s].append(lbl)

    ip_conflicts = [{"ip": ip, "devices": devs} for ip, devs in ip_owners.items() if len(devs) > 1]
    mac_conflicts = [{"mac": mac, "devices": devs} for mac, devs in mac_owners.items() if len(devs) > 1]

    # Parallel PTR / Forward DNS checks (cap at 60 nodes for speed)
    check_nodes = [n for n in nodes if n.get("ip")][:60]

    def _dns_check(n: dict[str, Any]) -> dict[str, Any]:
        ip = str(n.get("ip") or "").strip()
        lbl = str(n.get("label") or n.get("id") or ip)
        ptr = ""
        fwd = ""
        mismatch = False
        try:
            socket.setdefaulttimeout(1.0)
            ptr = socket.gethostbyaddr(ip)[0]
            try:
                fwd = socket.gethostbyname(ptr)
                if fwd and fwd != ip:
                    mismatch = True
            except Exception:
                pass
        except Exception:
            pass
        return {
            "nodeId": n.get("id"),
            "label": lbl,
            "ip": ip,
            "mac": n.get("mac") or "",
            "ptr": ptr,
            "forwardIp": fwd,
            "mismatch": mismatch,
            "unmapped": bool(n.get("discovered") and not n.get("manual")),
        }

    dns_rows: list[dict[str, Any]] = []
    if check_nodes:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            dns_rows = list(pool.map(_dns_check, check_nodes))

    return {
        "ok": True,
        "ipConflicts": ip_conflicts,
        "macConflicts": mac_conflicts,
        "dnsRows": dns_rows,
    }


# ---------------------------------------------------------------------------
# 5. Automated Scheduled Config Backups + Drift Alerts
# ---------------------------------------------------------------------------
def get_config_schedules(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "config_schedules.json", [])
    if not isinstance(rows, list):
        return []
    if include_secrets:
        return rows
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        item = dict(r)
        if item.get("password"):
            item["passwordMasked"] = _mask_secret(item["password"])
            item["password"] = ""
        out.append(item)
    return out


def save_config_schedules(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {str(x.get("id")): x for x in get_config_schedules(data_dir, include_secrets=True) if isinstance(x, dict) and x.get("id")}
    cleaned: list[dict[str, Any]] = []
    for r in incoming or []:
        if not isinstance(r, dict):
            continue
        sid = str(r.get("id") or secrets.token_hex(4))
        prev = existing.get(sid, {})
        cleaned.append({
            "id": sid,
            "nodeId": str(r.get("nodeId") or ""),
            "ip": str(r.get("ip") or ""),
            "kind": str(r.get("kind") or "routeros_rest"),
            "username": str(r.get("username") or "admin"),
            "password": str(r.get("password") or "") or str(prev.get("password") or ""),
            "port": int(r.get("port") or 22),
            "intervalHours": max(1, min(720, int(r.get("intervalHours") or 24))),
            "alertOnDrift": bool(r.get("alertOnDrift", True)),
            "enabled": bool(r.get("enabled", True)),
            "lastRunTs": prev.get("lastRunTs", 0),
            "lastFile": prev.get("lastFile", ""),
            "lastHash": prev.get("lastHash", ""),
        })
    _write_json(data_dir / "config_schedules.json", cleaned)
    return get_config_schedules(data_dir, include_secrets=False)


def run_due_config_backups(data_dir: Path, alert_cb: Callable[[str, str, str, str, str], None] | None = None) -> dict[str, Any]:
    rows = get_config_schedules(data_dir, include_secrets=True)
    now = time.time()
    ran = 0
    drifts = 0
    changed_any = False
    for r in rows:
        if not r.get("enabled", True):
            continue
        interval_sec = int(r.get("intervalHours") or 24) * 3600
        if now - float(r.get("lastRunTs") or 0) < interval_sec:
            continue
        res = backup_device_config(
            data_dir,
            r.get("nodeId", ""),
            r.get("ip", ""),
            r.get("kind", "routeros_rest"),
            r.get("username", "admin"),
            r.get("password", ""),
            int(r.get("port") or 22),
        )
        r["lastRunTs"] = int(now)
        changed_any = True
        if res.get("ok"):
            ran += 1
            # Same folder rule as the backup itself (it used to keep dots here, so devices whose id
            # had a dot were never found and their drift alerts never fired).
            nid_clean = str(res.get("nodeId") or "")
            new_hash = _cfgstore.snapshot_hash(data_dir, nid_clean, res["file"])
            if new_hash:
                old_hash = r.get("lastHash", "")
                if old_hash and old_hash != new_hash:
                    drifts += 1
                    if r.get("alertOnDrift", True) and alert_cb:
                        alert_cb(
                            "baseline_drift",
                            r.get("nodeId", nid_clean),
                            f"Config Drift: {r.get('ip')}",
                            f"Running configuration changed on {r.get('ip')} ({res['file']})",
                            _now_iso(),
                        )
                r["lastHash"] = new_hash
                r["lastFile"] = res["file"]
    if changed_any:
        _write_json(data_dir / "config_schedules.json", rows)
    return {"ok": True, "ran": ran, "drifts": drifts}


# ---------------------------------------------------------------------------
# 6. Hardware / Firmware Lifecycle & EOL Tracker
# ---------------------------------------------------------------------------
def analyze_firmware_eol(data_dir: Path, topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    rows = []
    for n in nodes:
        fw = str(
            n.get("firmware")
            or n.get("fwVersion")
            or n.get("osVersion")
            or n.get("swVersion")
            or ""
        ).strip()
        model = str(n.get("model") or n.get("hardware") or "").strip()
        vendor = str(n.get("vendor") or "").strip()
        if not fw and not model and n.get("category") not in ("router", "switch", "ap", "server", "nas", "ups"):
            continue
        status = "unknown"
        note = ""
        if fw:
            status = "ok"
            fw_l = fw.lower()
            # Flag common legacy/EOL patterns
            if re.match(r"^6\.\d+", fw_l) and ("mikrotik" in vendor.lower() or "routeros" in model.lower() or "rb" in model.lower()):
                status = "outdated"
                note = "RouterOS 6.x (legacy)"
            elif any(x in fw_l for x in ("2008", "2012", "centos 7", "ubuntu 18", "ubuntu 16", "debian 9", "debian 10")):
                status = "outdated"
                note = "EOL OS release"
        rows.append({
            "nodeId": n.get("id"),
            "label": n.get("label") or n.get("id"),
            "ip": n.get("ip") or "",
            "vendor": vendor,
            "model": model,
            "firmware": fw,
            "status": status,
            "note": note,
        })
    return {"ok": True, "items": rows}


# ============================================================================
# LAN NOC v2.4.0 Extended Features (Python 3.12 stdlib only):
#   - Docker & Kubernetes Live Container / Pod Discovery
#   - Visual 19" & 10" Homelab Rack Elevation Designer (4U - 42U)
#   - Scheduled Wake-on-LAN & Power Groups
#   - iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix
#   - Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar
# ============================================================================


# ---------------------------------------------------------------------------
# 1. Docker & Kubernetes Live Container / Pod Discovery
# ---------------------------------------------------------------------------

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str, timeout: float = 4.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise OSError("Unix domain sockets not supported on this OS")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._socket_path)
        self.sock = sock


def _fetch_single_docker(url: str, timeout: float = 4.0) -> tuple[list[dict[str, Any]], str]:
    """Fetch raw container list from a single Unix socket or HTTP/TCP Docker Engine URL."""
    u = url.strip()
    if u.startswith("unix://") or u.startswith("/"):
        sock_path = u[7:] if u.startswith("unix://") else u
        if not os.path.exists(sock_path):
            return [], f"Docker socket not found: {sock_path}"
        conn = _UnixHTTPConnection(sock_path, timeout=timeout)
        try:
            conn.request("GET", "/containers/json?all=1", headers={"Host": "docker"})
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", errors="replace")
            if resp.status >= 400:
                return [], f"HTTP {resp.status}"
            raw = json.loads(body) if body.strip() else []
            return (raw if isinstance(raw, list) else []), ""
        except Exception as exc:
            return [], str(exc)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    else:
        norm = u.replace("tcp://", "http://")
        if not norm.startswith(("http://", "https://")):
            norm = f"http://{norm}"
        api_url = norm.rstrip("/") + "/containers/json?all=1"
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx if api_url.startswith("https://") else None) as r:
                raw = json.loads(r.read().decode("utf-8", errors="replace"))
                return (raw if isinstance(raw, list) else []), ""
        except Exception as exc:
            return [], str(exc)


def fetch_docker_containers(docker_url: str = "", timeout: float = 4.0) -> dict[str, Any]:
    """Query one or more Docker Engine APIs via Unix socket (/var/run/docker.sock) or TCP/HTTP URLs."""
    raw_spec = (docker_url or os.environ.get("DOCKER_HOST") or "unix:///var/run/docker.sock").strip()
    endpoints = [p.strip() for p in re.split(r"[,\n;]+", raw_spec) if p.strip()]
    if not endpoints:
        endpoints = ["unix:///var/run/docker.sock"]

    containers: list[dict[str, Any]] = []
    errors: list[str] = []
    any_ok = False
    for ep in endpoints[:12]:
        raw_list, err = _fetch_single_docker(ep, timeout=timeout)
        if err:
            errors.append(f"{ep}: {err}")
            continue
        any_ok = True
        host_lbl = ep.replace("unix://", "").replace("http://", "").replace("https://", "").replace("tcp://", "").split("/")[0] or "local"
        for c in raw_list:
            if not isinstance(c, dict):
                continue
            names = [str(n).lstrip("/") for n in (c.get("Names") or []) if n]
            ports = []
            for p in (c.get("Ports") or []):
                pub = p.get("PublicPort")
                priv = p.get("PrivatePort")
                if pub:
                    ports.append(f"{pub}->{priv}/{p.get('Type', 'tcp')}")
                elif priv:
                    ports.append(f"{priv}/{p.get('Type', 'tcp')}")
            state = str(c.get("State") or "").lower()
            containers.append({
                "id": str(c.get("Id") or "")[:12],
                "name": names[0] if names else str(c.get("Id") or "")[:12],
                "image": str(c.get("Image") or ""),
                "state": state,
                "status": str(c.get("Status") or ""),
                "running": state == "running",
                "ports": ports[:8],
                "host": host_lbl,
                "kind": "docker",
            })

    if not any_ok:
        return {"ok": False, "source": "docker", "error": "; ".join(errors) or "Docker unavailable", "containers": []}
    return {
        "ok": True,
        "source": "docker",
        "total": len(containers),
        "running": sum(1 for c in containers if c["running"]),
        "containers": containers,
        "errors": errors,
    }


def fetch_k8s_pods(api_url: str = "", token: str = "", namespace: str = "", verify_ssl: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    """Query Kubernetes API (in-cluster ServiceAccount or explicit URL + Bearer token)."""
    base = (api_url or "").strip().rstrip("/")
    tok = (token or "").strip()
    if not base and os.environ.get("KUBERNETES_SERVICE_HOST"):
        kh = os.environ["KUBERNETES_SERVICE_HOST"]
        kp = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        base = f"https://{kh}:{kp}"
        sa_tok = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        if not tok and sa_tok.is_file():
            tok = sa_tok.read_text(encoding="utf-8").strip()
    if not base:
        return {"ok": False, "source": "kubernetes", "error": "Kubernetes API URL not configured", "pods": []}

    ns = (namespace or "").strip()
    path = f"/api/v1/namespaces/{urllib.parse.quote(ns)}/pods" if ns else "/api/v1/pods"
    url = f"{base}{path}"
    hdrs = {"Accept": "application/json"}
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    ctx = ssl.create_default_context()
    if not verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "source": "kubernetes", "error": str(exc), "pods": []}

    pods: list[dict[str, Any]] = []
    for item in (data.get("items") or []):
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        st = item.get("status") or {}
        c_statuses = st.get("containerStatuses") or []
        restarts = sum(int(cs.get("restartCount") or 0) for cs in c_statuses)
        ready = sum(1 for cs in c_statuses if cs.get("ready"))
        phase = str(st.get("phase") or "Unknown")
        pods.append({
            "name": str(meta.get("name") or ""),
            "namespace": str(meta.get("namespace") or "default"),
            "nodeName": str(spec.get("nodeName") or ""),
            "podIP": str(st.get("podIP") or ""),
            "hostIP": str(st.get("hostIP") or ""),
            "phase": phase,
            "running": phase.lower() == "running",
            "ready": f"{ready}/{len(c_statuses)}" if c_statuses else phase,
            "restarts": restarts,
            "kind": "k8s",
        })
    return {
        "ok": True,
        "source": "kubernetes",
        "total": len(pods),
        "running": sum(1 for p in pods if p["running"]),
        "pods": pods,
    }


def fetch_truenas_apps(host: str, api_key: str, timeout: float = 5.0) -> dict[str, Any]:
    """Query TrueNAS SCALE 25.04+ JSON-RPC 2.0 WebSocket (`app.query` on `/api/current`) with legacy REST fallback."""
    h = str(host or "").strip().rstrip("/")
    k = str(api_key or "").strip()
    if not h or not k:
        return {"ok": False, "source": "truenas", "error": "TrueNAS SCALE host or API key not configured", "apps": []}
    bases = [h] if h.startswith(("http://", "https://")) else [f"https://{h}", f"http://{h}"]
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    hdrs = {"Authorization": f"Bearer {k}", "Accept": "application/json"}

    raw_items: list[dict[str, Any]] | None = None
    last_err = ""

    # 1. TrueNAS SCALE 25.04+ JSON-RPC 2.0 over WebSocket (/api/current -> app.query)
    try:
        from lannoc_ops import _truenas_ws_call
    except Exception:
        _truenas_ws_call = None

    if _truenas_ws_call is not None:
        for base in bases:
            try:
                ws_res = _truenas_ws_call(base, k, "app.query", [])
                if isinstance(ws_res, list):
                    raw_items = ws_res
                    break
            except Exception as exc:
                last_err = str(exc)

    # 2. Legacy TrueNAS SCALE 24.x / 23.x REST API fallback
    if raw_items is None:
        for base in bases:
            for ep in ("/api/v2.0/app", "/api/v2.0/chart/release"):
                url = f"{base}{ep}"
                try:
                    req = urllib.request.Request(url, headers=hdrs)
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
                        data = json.loads(r.read().decode("utf-8", errors="replace"))
                        if isinstance(data, list):
                            raw_items = data
                            break
                except Exception as exc:
                    last_err = str(exc)
            if raw_items is not None:
                break

    if raw_items is None:
        return {"ok": False, "source": "truenas", "error": last_err or "Failed to query TrueNAS SCALE apps", "apps": []}

    apps: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("id") or "").strip()
        state = str(item.get("state") or item.get("status") or "UNKNOWN").upper()
        running = state in ("RUNNING", "ACTIVE", "DEPLOYING")
        version = str(item.get("human_version") or item.get("version") or (item.get("metadata") or {}).get("app_version") or "").strip()
        portals: list[str] = []
        raw_portals = item.get("portals") or {}
        if isinstance(raw_portals, dict):
            for _pk, pv in raw_portals.items():
                if isinstance(pv, str) and pv.startswith(("http://", "https://")):
                    portals.append(pv)
                elif isinstance(pv, list):
                    for u in pv:
                        if isinstance(u, str) and u.startswith(("http://", "https://")):
                            portals.append(u)
        ports: list[str] = []
        for wp in (item.get("active_workloads") or {}).get("used_ports") or []:
            if isinstance(wp, dict) and wp.get("host_ports"):
                for hp in wp["host_ports"]:
                    if isinstance(hp, dict) and hp.get("host_port"):
                        ports.append(f"{hp['host_port']}->{wp.get('container_port', '')}/{wp.get('protocol', 'tcp')}")
        apps.append({
            "name": name,
            "state": state,
            "running": running,
            "version": version,
            "portals": portals[:4],
            "ports": ports[:6],
            "host": h.replace("https://", "").replace("http://", "").split("/")[0],
            "kind": "truenas",
        })
    return {
        "ok": True,
        "source": "truenas",
        "host": h,
        "total": len(apps),
        "running": sum(1 for a in apps if a["running"]),
        "apps": apps,
    }


# ---------------------------------------------------------------------------
# 2. Visual 19" & 10" Homelab Rack Elevation Designer
# ---------------------------------------------------------------------------

def _rack_file(data_dir: Path) -> Path:
    return data_dir / "rack_cabinets.json"


def _default_cabinets() -> list[dict[str, Any]]:
    return [
        {
            "id": "rack-main",
            "name": "Main Homelab Rack",
            "width": "10in",   # "10in" (Homelab Mini-Rack) | "19in" (Standard)
            "totalU": 12,
            "kwhPrice": 0.15,
            "currency": "€",
            "slots": [],
        }
    ]


def load_rack_cabinets(data_dir: Path) -> list[dict[str, Any]]:
    fp = _rack_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list) and raw:
                return raw
        except Exception:
            pass
    return _default_cabinets()


def save_rack_cabinets(data_dir: Path, cabinets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, cab in enumerate(cabinets if isinstance(cabinets, list) else []):
        if not isinstance(cab, dict):
            continue
        width = "10in" if str(cab.get("width") or "").strip().lower() in ("10", "10in", "10\"") else "19in"
        try:
            total_u = max(4, min(48, int(cab.get("totalU") or 12)))
        except (TypeError, ValueError):
            total_u = 12
        slots_clean: list[dict[str, Any]] = []
        for s in (cab.get("slots") or []):
            if not isinstance(s, dict):
                continue
            try:
                start_u = max(1, min(total_u, int(s.get("startU") or 1)))
                height_u = max(1, min(total_u - start_u + 1, int(s.get("heightU") or 1)))
            except (TypeError, ValueError):
                continue
            try:
                watts = max(0.0, float(s.get("watts") or 0))
            except (TypeError, ValueError):
                watts = 0.0
            slots_clean.append({
                "id": str(s.get("id") or f"slot-{start_u}"),
                "nodeId": str(s.get("nodeId") or ""),
                "label": str(s.get("label") or "Device")[:80],
                "startU": start_u,
                "heightU": height_u,
                "side": "rear" if str(s.get("side") or "").lower() == "rear" else "front",
                "watts": round(watts, 1),
                "color": str(s.get("color") or "#38bdf8")[:24],
                # Power feed (Rack designer): single PDU-A / PDU-B, or dual PSU on both.
                "dualPsu": bool(s.get("dualPsu")),
                "psuA": "pdu-b" if str(s.get("psuA") or "").lower() == "pdu-b" else "pdu-a",
                "psuB": (lambda v: v if v in ("pdu-a", "pdu-b") else "none")(str(s.get("psuB") or "").lower()),
            })
        try:
            kwh_price = max(0.0, min(10.0, float(cab.get("kwhPrice") if cab.get("kwhPrice") is not None else 0.15)))
        except (TypeError, ValueError):
            kwh_price = 0.15
        currency = str(cab.get("currency") or "€").strip()[:6] or "€"
        clean.append({
            "id": str(cab.get("id") or f"rack-{idx + 1}")[:48],
            "name": str(cab.get("name") or f"Rack {idx + 1}")[:80],
            "width": width,
            "totalU": total_u,
            "kwhPrice": round(kwh_price, 4),
            "currency": currency,
            "slots": slots_clean,
        })
        # power budget used by the Rack Power / PDU card (was dropped on save, so it was always 230 V / 16 A)
        for key, lo, hi in (("voltage", 90, 480), ("circuitAmps", 1, 125)):
            try:
                if cab.get(key) not in (None, ""):
                    clean[-1][key] = max(lo, min(hi, float(cab.get(key))))
            except (TypeError, ValueError):
                pass
    if not clean:
        clean = _default_cabinets()
    _rack_file(data_dir).write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 3. Scheduled Wake-on-LAN & Power Groups
# ---------------------------------------------------------------------------

def _wol_file(data_dir: Path) -> Path:
    return data_dir / "wol_schedules.json"


def load_wol_config(data_dir: Path) -> dict[str, Any]:
    fp = _wol_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                return {
                    "groups": raw.get("groups") if isinstance(raw.get("groups"), list) else [],
                    "schedules": raw.get("schedules") if isinstance(raw.get("schedules"), list) else [],
                }
        except Exception:
            pass
    return {"groups": [], "schedules": []}


def save_wol_config(data_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    out = {
        "groups": cfg.get("groups") if isinstance(cfg.get("groups"), list) else [],
        "schedules": cfg.get("schedules") if isinstance(cfg.get("schedules"), list) else [],
    }
    _wol_file(data_dir).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def evaluate_due_wol_schedules(
    data_dir: Path,
    topo: dict[str, Any],
    send_wol_fn: Callable[[str, str], list[str]],
    subnet_str: str,
) -> list[dict[str, Any]]:
    cfg = load_wol_config(data_dir)
    schedules = cfg.get("schedules") or []
    if not schedules:
        return []
    now = datetime.datetime.now().astimezone()
    hhmm = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    weekday = now.weekday()  # 0=Mon .. 6=Sun
    groups_by_id = {str(g.get("id") or ""): g for g in (cfg.get("groups") or [])}
    nodes_by_id = {str(n.get("id") or ""): n for n in (topo.get("nodes") or [])}
    fired: list[dict[str, Any]] = []
    changed = False

    for sch in schedules:
        if not sch.get("enabled"):
            continue
        if str(sch.get("timeHHMM") or "") != hhmm:
            continue
        if str(sch.get("lastRunDate") or "") == today:
            continue
        days = sch.get("days")
        if isinstance(days, list) and days and weekday not in [int(d) for d in days]:
            continue
        macs: list[str] = []
        if sch.get("mac"):
            macs.append(str(sch["mac"]).strip())
        grp = groups_by_id.get(str(sch.get("groupId") or ""))
        if grp:
            for m in (grp.get("macs") or []):
                if m and str(m) not in macs:
                    macs.append(str(m))
            for nid in (grp.get("nodeIds") or []):
                nd = nodes_by_id.get(str(nid))
                if nd:
                    for m in (nd.get("macs") or ([nd.get("mac")] if nd.get("mac") else [])):
                        if m and str(m) not in macs:
                            macs.append(str(m))
        sent = 0
        for m in macs:
            try:
                send_wol_fn(m, subnet_str)
                sent += 1
            except Exception:
                pass
        sch["lastRunDate"] = today
        changed = True
        fired.append({"id": sch.get("id"), "name": sch.get("name"), "sent": sent, "at": now.isoformat(timespec="seconds")})

    if changed:
        save_wol_config(data_dir, cfg)
    return fired


# ---------------------------------------------------------------------------
# 4. iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix
# ---------------------------------------------------------------------------

def run_mesh_latency(targets: list[dict[str, Any]], ping_fn: Callable[[str], tuple[str, int | None]], samples: int = 3) -> list[dict[str, Any]]:
    """Run parallel multi-sample ping across up to 24 LAN targets and compute avg RTT, jitter & loss."""
    clean_targets = [t for t in targets if t.get("ip")][:24]

    def _probe(t: dict[str, Any]) -> dict[str, Any]:
        ip = str(t["ip"]).strip()
        rtts: list[int] = []
        for _ in range(max(1, min(5, samples))):
            _ip, rtt = ping_fn(ip)
            if rtt is not None:
                rtts.append(int(rtt))
        loss_pct = round(100.0 * (samples - len(rtts)) / max(1, samples), 1)
        avg_ms = round(sum(rtts) / len(rtts), 1) if rtts else None
        jitter_ms = round(max(rtts) - min(rtts), 1) if len(rtts) >= 2 else (0.0 if rtts else None)
        return {
            "id": str(t.get("id") or ip),
            "label": str(t.get("label") or ip),
            "ip": ip,
            "avgMs": avg_ms,
            "minMs": min(rtts) if rtts else None,
            "maxMs": max(rtts) if rtts else None,
            "jitterMs": jitter_ms,
            "lossPct": loss_pct,
            "online": bool(rtts),
        }

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for res in pool.map(_probe, clean_targets):
            results.append(res)
    return results


def run_iperf3_test(target_ip: str, port: int = 5201, duration: int = 5, reverse: bool = False) -> dict[str, Any]:
    """Run iperf3 JSON client test if installed, otherwise report TCP reachability + install hint."""
    ip = str(target_ip or "").strip()
    if not ip:
        return {"ok": False, "error": "Target IP is required"}
    if ip.startswith("-") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]{0,252}", ip):
        return {"ok": False, "error": "Invalid target IP or hostname"}
    port = max(1, min(65535, int(port or 5201)))
    duration = max(1, min(15, int(duration or 5)))
    bin_path = shutil.which("iperf3")
    if bin_path:
        cmd = [bin_path, "-c", ip, "-p", str(port), "-t", str(duration), "-J"]
        if reverse:
            cmd.append("-R")
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=duration + 10, creationflags=no_win)
            data = json.loads(proc.stdout) if proc.stdout.strip() else {}
            if proc.returncode != 0 or data.get("error"):
                return {"ok": False, "tool": "iperf3", "target": ip, "port": port, "error": data.get("error") or proc.stderr.strip() or f"iperf3 exited {proc.returncode}"}
            end = data.get("end") or {}
            sent_bps = (end.get("sum_sent") or {}).get("bits_per_second") or 0
            recv_bps = (end.get("sum_received") or {}).get("bits_per_second") or 0
            return {
                "ok": True,
                "tool": "iperf3",
                "target": ip,
                "port": port,
                "duration": duration,
                "reverse": reverse,
                "uploadMbps": round(float(sent_bps) / 1_000_000, 2),
                "downloadMbps": round(float(recv_bps) / 1_000_000, 2),
                "retransmits": (end.get("sum_sent") or {}).get("retransmits"),
            }
        except Exception as exc:
            return {"ok": False, "tool": "iperf3", "target": ip, "port": port, "error": str(exc)}

    # Pure-Python TCP probe fallback when iperf3 binary is not installed
    t0 = time.monotonic()
    reachable = False
    rtt_ms = None
    try:
        with socket.create_connection((ip, port), timeout=2.0):
            reachable = True
            rtt_ms = round((time.monotonic() - t0) * 1000, 2)
    except OSError:
        pass
    return {
        "ok": False,
        "tool": "tcp-fallback",
        "target": ip,
        "port": port,
        "tcpReachable": reachable,
        "tcpRttMs": rtt_ms,
        "error": "iperf3 binary not installed on host (install iperf3 for full Mbps throughput tests)",
    }


# ---------------------------------------------------------------------------
# 5. Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar
# ---------------------------------------------------------------------------

def _parse_iso_date(val: str) -> datetime.date | None:
    s = str(val or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y"):
        try:
            return datetime.datetime.strptime(s[:len(fmt) + 2].split("+")[0].split("Z")[0][:10], "%Y-%m-%d").date() if fmt == "%Y-%m-%d" else datetime.datetime.strptime(s[:19], fmt).date()
        except ValueError:
            continue
    return None


def build_expiry_calendar(data_dir: Path, topo: dict[str, Any]) -> list[dict[str, Any]]:
    """Aggregate SSL/TLS certs, domain renewals, hardware warranties & firmware EOL into one timeline."""
    today = datetime.date.today()
    events: list[dict[str, Any]] = []

    def _push(kind: str, title: str, target: str, exp_date: datetime.date, detail: str = "") -> None:
        days = (exp_date - today).days
        if days < 0:
            urgency = "expired"
        elif days <= 7:
            urgency = "critical"
        elif days <= 30:
            urgency = "warning"
        else:
            urgency = "ok"
        events.append({
            "kind": kind,
            "title": title,
            "target": target,
            "expiresOn": exp_date.isoformat(),
            "daysRemaining": days,
            "urgency": urgency,
            "detail": detail,
        })

    # 1. Domains & SSL certs (domains_certs.json)
    dc_file = data_dir / "domains_certs.json"
    if dc_file.is_file():
        try:
            dc_raw = json.loads(dc_file.read_text(encoding="utf-8-sig"))
            items = dc_raw if isinstance(dc_raw, list) else (dc_raw.get("items") or dc_raw.get("domains") or [])
            for item in items if isinstance(items, list) else []:
                dom = str(item.get("domain") or item.get("host") or item.get("name") or "")
                cert_d = _parse_iso_date(str(item.get("certExpiresAt") or item.get("sslExpiry") or item.get("notAfter") or ""))
                if cert_d:
                    _push("ssl", f"TLS Cert: {dom}", dom, cert_d, str(item.get("issuer") or ""))
                dom_d = _parse_iso_date(str(item.get("domainExpiresAt") or item.get("expiresAt") or ""))
                if dom_d:
                    _push("domain", f"Domain: {dom}", dom, dom_d, str(item.get("registrar") or ""))
        except Exception:
            pass

    # 2. Firmware EOL (firmware_eol.json)
    eol_file = data_dir / "firmware_eol.json"
    if eol_file.is_file():
        try:
            eol_raw = json.loads(eol_file.read_text(encoding="utf-8-sig"))
            items = eol_raw if isinstance(eol_raw, list) else (eol_raw.get("items") or [])
            for item in items if isinstance(items, list) else []:
                d = _parse_iso_date(str(item.get("eolDate") or ""))
                if d:
                    lbl = str(item.get("label") or item.get("nodeId") or "Device")
                    _push("eol", f"Firmware EOL: {lbl}", lbl, d, str(item.get("firmware") or ""))
        except Exception:
            pass

    # 3. Node warranty dates (topology.json nodes[*].warrantyExpiry)
    for node in (topo.get("nodes") or []):
        wd = _parse_iso_date(str(node.get("warrantyExpiry") or ""))
        if wd:
            lbl = str(node.get("label") or node.get("id") or "Device")
            _push("warranty", f"Warranty: {lbl}", lbl, wd, str(node.get("vendor") or ""))

    events.sort(key=lambda e: e["daysRemaining"])
    return events


# ============================================================================
# LAN NOC v2.5.0 Feature Suite (zero external dependencies):
#   - WireGuard & Tailscale VPN Overlay discovery (CLI + Tailscale API v2)
#   - ISP SLA Scorecard & Outage Log (contracted vs actual speeds, uptime %, report export)
#   - VLAN Segmentation & Exposed Ports / NAT Risk Audit
#   - Live Top Talkers via UDP NetFlow v5 collector + SNMP interface delta rates
#   - In-App GitHub Release Update Checker (stsfin/lannoc)
# ============================================================================


# ---------------------------------------------------------------------------
# 1. WireGuard & Tailscale VPN Overlay
# ---------------------------------------------------------------------------
def _parse_wg_dump(raw: str) -> list[dict[str, Any]]:
    peers: list[dict[str, Any]] = []
    now = int(time.time())
    for line in raw.splitlines():
        parts = line.strip().split("\t")
        # `wg show all dump`: interface, pubkey, psk, endpoint, allowed-ips, latest-handshake, rx, tx, keepalive
        if len(parts) >= 9:
            iface, pub, _psk, endpoint, allowed_ips, hs_raw, rx_raw, tx_raw, keepalive = parts[:9]
            hs = int(hs_raw) if hs_raw.isdigit() else 0
            age = (now - hs) if hs > 0 else None
            peers.append({
                "kind": "wireguard",
                "interface": iface,
                "name": f"{iface}:{pub[:8]}",
                "publicKey": pub[:12] + "…",
                "endpoint": "" if endpoint == "(none)" else endpoint,
                "allowedIps": allowed_ips,
                "handshakeAgeSec": age,
                "online": age is not None and age < 210,
                "rxBytes": int(rx_raw) if rx_raw.isdigit() else 0,
                "txBytes": int(tx_raw) if tx_raw.isdigit() else 0,
                "keepalive": keepalive,
            })
    return peers


def discover_wireguard_peers() -> dict[str, Any]:
    """Discover local WireGuard peers via `wg show all dump` (if installed)."""
    try:
        proc = subprocess.run(
            ["wg", "show", "all", "dump"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            peers = _parse_wg_dump(proc.stdout)
            return {
                "ok": True,
                "source": "wg-cli",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": (proc.stderr or "No WireGuard interfaces").strip()}
    except FileNotFoundError:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": "wg CLI not installed"}
    except Exception as exc:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": str(exc)}


def discover_tailscale_peers(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Discover Tailscale tailnet peers via Tailscale Cloud API v2 or local `tailscale status --json`."""
    cfg = cfg or {}
    api_key = str(cfg.get("tailscaleApiKey") or "").strip()
    tailnet = str(cfg.get("tailscaleTailnet") or "-").strip() or "-"

    # Prefer Tailscale API v2 when configured
    if api_key:
        url = f"https://api.tailscale.com/api/v2/tailnet/{tailnet}/devices"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "User-Agent": "LAN-NOC/2.5",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            devices = data.get("devices") if isinstance(data, dict) else []
            peers: list[dict[str, Any]] = []
            now_dt = datetime.datetime.now(datetime.timezone.utc)
            for d in devices or []:
                last_seen = str(d.get("lastSeen") or "")
                online = False
                if last_seen:
                    try:
                        ls_dt = datetime.datetime.fromisoformat(last_seen.replace("Z", "+00:00"))
                        online = (now_dt - ls_dt).total_seconds() < 300
                    except Exception:
                        pass
                addrs = d.get("addresses") or []
                peers.append({
                    "kind": "tailscale",
                    "name": str(d.get("hostname") or d.get("name") or "tailscale-node"),
                    "ip": str(addrs[0]) if addrs else "",
                    "os": str(d.get("os") or ""),
                    "online": online,
                    "lastSeen": last_seen,
                    "rxBytes": 0,
                    "txBytes": 0,
                    "endpoint": str(d.get("clientVersion") or ""),
                })
            return {
                "ok": True,
                "source": "tailscale-api",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        except Exception as exc:
            return {"ok": False, "peers": [], "online": 0, "total": 0, "error": f"Tailscale API: {exc}"}

    # Fallback: local `tailscale status --json`
    try:
        proc = subprocess.run(
            ["tailscale", "status", "--json"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            raw = json.loads(proc.stdout)
            peer_map = raw.get("Peer") or {}
            peers = []
            for _k, p in peer_map.items():
                if not isinstance(p, dict):
                    continue
                ips = p.get("TailscaleIPs") or []
                peers.append({
                    "kind": "tailscale",
                    "name": str(p.get("HostName") or p.get("DNSName") or "peer").rstrip("."),
                    "ip": str(ips[0]) if ips else "",
                    "os": str(p.get("OS") or ""),
                    "online": bool(p.get("Online")),
                    "lastSeen": str(p.get("LastSeen") or ""),
                    "rxBytes": int(p.get("RxBytes") or 0),
                    "txBytes": int(p.get("TxBytes") or 0),
                    "endpoint": str(p.get("CurAddr") or p.get("Relay") or ""),
                })
            return {
                "ok": True,
                "source": "tailscale-cli",
                "peers": peers,
                "online": sum(1 for p in peers if p["online"]),
                "total": len(peers),
            }
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": (proc.stderr or "Tailscale not running").strip()}
    except FileNotFoundError:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": "tailscale CLI not installed"}
    except Exception as exc:
        return {"ok": False, "peers": [], "online": 0, "total": 0, "error": str(exc)}


def get_vpn_overlay(settings: dict[str, Any]) -> dict[str, Any]:
    vpn_cfg = settings.get("vpnOverlay") if isinstance(settings.get("vpnOverlay"), dict) else {}
    wg = discover_wireguard_peers()
    ts = discover_tailscale_peers(vpn_cfg)
    return {
        "ok": True,
        "wireguard": wg,
        "tailscale": ts,
        "totalPeers": (wg.get("total") or 0) + (ts.get("total") or 0),
        "onlinePeers": (wg.get("online") or 0) + (ts.get("online") or 0),
        "config": {
            "tailscaleTailnet": str(vpn_cfg.get("tailscaleTailnet") or ""),
            "hasTailscaleKey": bool(str(vpn_cfg.get("tailscaleApiKey") or "").strip()),
        },
    }


# ---------------------------------------------------------------------------
# 2. ISP SLA Scorecard & Outage Log
# ---------------------------------------------------------------------------
def compute_isp_sla(settings: dict[str, Any], history_payload: dict[str, Any]) -> dict[str, Any]:
    sla_cfg = settings.get("ispSla") if isinstance(settings.get("ispSla"), dict) else {}
    isp_name = str(sla_cfg.get("ispName") or "").strip() or "ISP"
    plan_down = float(sla_cfg.get("planDownMbps") or 1000.0)
    plan_up = float(sla_cfg.get("planUpMbps") or 100.0)
    target_pct = float(sla_cfg.get("slaTargetPct") or 99.5)

    events = history_payload.get("events") if isinstance(history_payload.get("events"), list) else []
    telemetry = history_payload.get("telemetry") if isinstance(history_payload.get("telemetry"), list) else []

    # Collect WAN outage events over the last 30 days
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)
    outages: list[dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("kind") or "").lower()
        msg = str(ev.get("message") or "")
        if kind in ("wan_down", "wan_offline") or "wan" in kind:
            ts_str = str(ev.get("ts") or ev.get("time") or "")
            outages.append({
                "ts": ts_str,
                "kind": kind,
                "message": msg,
            })

    # Estimate WAN uptime % from telemetry samples (or 100% if no failures recorded)
    total_samples = 0
    up_samples = 0
    down_speeds: list[float] = []
    up_speeds: list[float] = []
    latencies: list[float] = []

    for pt in telemetry:
        if not isinstance(pt, dict):
            continue
        total_samples += 1
        wan_ok = pt.get("wanOnline")
        if wan_ok is not False:
            up_samples += 1
        d_mbps = pt.get("speedDownMbps") or pt.get("ispDownMbps")
        u_mbps = pt.get("speedUpMbps") or pt.get("ispUpMbps")
        lat = pt.get("wanLatencyMs") or pt.get("latencyMs")
        try:
            if d_mbps is not None and float(d_mbps) > 0:
                down_speeds.append(float(d_mbps))
        except (TypeError, ValueError):
            pass
        try:
            if u_mbps is not None and float(u_mbps) > 0:
                up_speeds.append(float(u_mbps))
        except (TypeError, ValueError):
            pass
        try:
            if lat is not None and float(lat) > 0:
                latencies.append(float(lat))
        except (TypeError, ValueError):
            pass

    if total_samples > 0:
        uptime_pct = round((up_samples / total_samples) * 100.0, 3)
    elif outages:
        # Rough fallback if only outage events exist: assume ~5 min per outage over 30d (43200 min)
        uptime_pct = round(max(0.0, 100.0 - (len(outages) * 5.0 / 43200.0) * 100.0), 3)
    else:
        uptime_pct = 100.0

    avg_down = round(sum(down_speeds) / len(down_speeds), 1) if down_speeds else None
    avg_up = round(sum(up_speeds) / len(up_speeds), 1) if up_speeds else None
    avg_lat = round(sum(latencies) / len(latencies), 1) if latencies else None
    down_pct = round((avg_down / plan_down) * 100.0, 1) if (avg_down is not None and plan_down > 0) else None
    up_pct = round((avg_up / plan_up) * 100.0, 1) if (avg_up is not None and plan_up > 0) else None
    sla_met = uptime_pct >= target_pct

    return {
        "ok": True,
        "config": {
            "ispName": isp_name,
            "planDownMbps": plan_down,
            "planUpMbps": plan_up,
            "slaTargetPct": target_pct,
        },
        "uptimePct": uptime_pct,
        "slaMet": sla_met,
        "samples": total_samples,
        "outageCount": len(outages),
        "outages": outages[-25:],
        "avgDownMbps": avg_down,
        "avgUpMbps": avg_up,
        "avgLatencyMs": avg_lat,
        "downCompliancePct": down_pct,
        "upCompliancePct": up_pct,
        "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# 3. VLAN Segmentation & Exposed Ports / NAT Risk Audit
# ---------------------------------------------------------------------------
RISKY_PORTS: dict[int, tuple[str, str]] = {
    23: ("Telnet (cleartext)", "high"),
    445: ("SMB file sharing", "high"),
    3389: ("RDP remote desktop", "high"),
    2375: ("Unencrypted Docker API", "high"),
    5900: ("VNC remote desktop", "high"),
    21: ("FTP (cleartext)", "medium"),
    22: ("SSH remote shell", "medium"),
    3306: ("MySQL / MariaDB", "medium"),
    5432: ("PostgreSQL", "medium"),
    6379: ("Redis", "high"),
    27017: ("MongoDB", "high"),
    80: ("HTTP (unencrypted)", "low"),
    8080: ("HTTP Proxy / Admin", "low"),
}


def compute_vlan_and_nat_audit(topo: dict[str, Any], asus_telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    vlan_groups: dict[str, list[dict[str, Any]]] = {}
    exposures: list[dict[str, Any]] = []

    for n in nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        label = str(n.get("label") or nid)
        ips = [str(x).strip() for x in (n.get("ips") or []) if str(x).strip()]
        ip = ips[0] if ips else ""
        vlan = str(n.get("vlan") or "").strip()
        if not vlan:
            if ip and "." in ip:
                vlan = ".".join(ip.split(".")[:3]) + ".0/24"
            else:
                vlan = "Untagged"
        vlan_groups.setdefault(vlan, []).append({
            "id": nid,
            "label": label,
            "ip": ip,
            "category": str(n.get("category") or "unknown"),
            "online": n.get("online") is not False,
        })

        # Check open ports on each device for high/medium risk services
        for raw_p in (n.get("ports") or []):
            try:
                p = int(raw_p.get("port") if isinstance(raw_p, dict) else raw_p)
            except (TypeError, ValueError):
                continue
            if p in RISKY_PORTS:
                desc, risk = RISKY_PORTS[p]
                exposures.append({
                    "source": "lan-port",
                    "device": label,
                    "ip": ip,
                    "port": p,
                    "service": desc,
                    "risk": risk,
                })

    # Include router port-forwards if available in telemetry
    pf_list = []
    if isinstance(asus_telemetry, dict):
        pf_list = asus_telemetry.get("portForwards") or asus_telemetry.get("vts_rulelist") or []
    if isinstance(pf_list, list):
        for pf in pf_list:
            if not isinstance(pf, dict):
                continue
            # ASUS rules carry extPort as text ("443", "8000:8010"); take the first port of a range.
            ext_raw = str(pf.get("extPort") or pf.get("port") or "").strip()
            ext_digits = re.match(r"\d+", ext_raw)
            ext_p = int(ext_digits.group(0)) if ext_digits else 0
            int_ip = str(pf.get("intIp") or pf.get("ip") or pf.get("targetIp") or "")
            name = str(pf.get("name") or pf.get("desc") or f"NAT :{ext_p}")
            risk = RISKY_PORTS.get(ext_p, ("NAT Forward", "medium"))[1]
            exposures.append({
                "source": "nat-forward",
                "device": name,
                "ip": int_ip,
                "port": ext_p,
                "service": f"WAN NAT → :{ext_p}",
                "risk": "high" if risk == "high" else "medium",
            })

    risk_rank = {"high": 0, "medium": 1, "low": 2}
    exposures.sort(key=lambda x: (risk_rank.get(x["risk"], 3), x["port"]))

    vlans = [
        {
            "name": k,
            "count": len(v),
            "online": sum(1 for d in v if d["online"]),
            "devices": v[:50],
        }
        for k, v in sorted(vlan_groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ]
    return {
        "ok": True,
        "vlans": vlans,
        "exposures": exposures[:80],
        "highRiskCount": sum(1 for e in exposures if e["risk"] == "high"),
        "mediumRiskCount": sum(1 for e in exposures if e["risk"] == "medium"),
    }


# ---------------------------------------------------------------------------
# 4. Live Top Talkers (Zero-Dependency UDP NetFlow v5 Collector)
# ---------------------------------------------------------------------------
class NetFlowCollector:
    """Lightweight UDP NetFlow v5 receiver tracking per-IP bytes & flows over a rolling 5m window."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._port = 2055
        self._running = False
        self._error = ""
        # ip -> list of (ts, rx_bytes, tx_bytes, packets)
        self._samples: dict[str, list[tuple[float, int, int, int]]] = {}
        self._total_packets = 0

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "port": self._port,
                "totalPackets": self._total_packets,
                "error": self._error,
            }

    def start(self, port: int = 2055) -> dict[str, Any]:
        with self._lock:
            if self._running and self._port == port:
                return {"ok": True, "running": True, "port": self._port}
        self.stop()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.settimeout(1.0)
            sock.bind(("0.0.0.0", int(port)))
        except Exception as exc:
            with self._lock:
                self._error = str(exc)
                self._running = False
            return {"ok": False, "error": str(exc)}

        with self._lock:
            self._sock = sock
            self._port = int(port)
            self._error = ""
            self._stop.clear()
            self._running = True
            self._thread = threading.Thread(target=self._loop, name="lanmap-netflow", daemon=True)
            self._thread.start()
        return {"ok": True, "running": True, "port": self._port}

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            sock = self._sock
            self._sock = None
            self._running = False
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    def _loop(self) -> None:
        while not self._stop.is_set():
            sock = self._sock
            if sock is None:
                break
            try:
                data, _addr = sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break
            if len(data) < 24:
                continue
            version, count = struct.unpack("!HH", data[:4])
            if version != 5 or count <= 0:
                continue
            now = time.time()
            offset = 24
            parsed: list[tuple[str, str, int, int]] = []
            for _ in range(min(count, 60)):
                if offset + 48 > len(data):
                    break
                rec = data[offset:offset + 48]
                offset += 48
                src_ip = socket.inet_ntoa(rec[0:4])
                dst_ip = socket.inet_ntoa(rec[4:8])
                d_pkts, d_octets = struct.unpack("!II", rec[16:24])
                parsed.append((src_ip, dst_ip, d_pkts, d_octets))
            if parsed:
                with self._lock:
                    self._total_packets += 1
                    for src_ip, dst_ip, pkts, octets in parsed:
                        self._samples.setdefault(src_ip, []).append((now, 0, octets, pkts))
                        self._samples.setdefault(dst_ip, []).append((now, octets, 0, pkts))

    def get_top_talkers(self, topo: dict[str, Any], window_sec: int = 300) -> dict[str, Any]:
        now = time.time()
        cutoff = now - window_sec
        label_by_ip: dict[str, str] = {}
        for n in (topo.get("nodes") or []):
            if isinstance(n, dict):
                lbl = str(n.get("label") or n.get("id") or "")
                for ip in (n.get("ips") or []):
                    label_by_ip[str(ip).strip()] = lbl

        rows: list[dict[str, Any]] = []
        with self._lock:
            for ip in list(self._samples.keys()):
                pts = [p for p in self._samples[ip] if p[0] >= cutoff]
                if not pts:
                    del self._samples[ip]
                    continue
                self._samples[ip] = pts
                rx = sum(p[1] for p in pts)
                tx = sum(p[2] for p in pts)
                pkts = sum(p[3] for p in pts)
                rows.append({
                    "ip": ip,
                    "label": label_by_ip.get(ip, ip),
                    "rxBytes": rx,
                    "txBytes": tx,
                    "totalBytes": rx + tx,
                    "packets": pkts,
                    "kbps": round(((rx + tx) * 8.0) / max(1, window_sec) / 1000.0, 1),
                })

        rows.sort(key=lambda r: r["totalBytes"], reverse=True)
        return {
            "ok": True,
            "collector": self.status(),
            "windowSec": window_sec,
            "talkers": rows[:20],
        }


# ---------------------------------------------------------------------------
# 5. In-App GitHub Release Update Checker
# ---------------------------------------------------------------------------
_update_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(tag or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def check_github_update(current_version: str, force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _update_cache["data"] and (now - _update_cache["ts"]) < 1800:
        res = dict(_update_cache["data"])
        res["currentVersion"] = current_version
        res["updateAvailable"] = _parse_semver(res.get("latestVersion", "")) > _parse_semver(current_version)
        return res

    url = "https://api.github.com/repos/stsfin/lannoc/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LAN-NOC/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            rel = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(rel.get("tag_name") or "").lstrip("v")
        assets = rel.get("assets") if isinstance(rel.get("assets"), list) else []
        win_url = ""
        for a in assets:
            if isinstance(a, dict) and str(a.get("name") or "").lower().endswith(".exe"):
                win_url = str(a.get("browser_download_url") or "")
                break
        data = {
            "ok": True,
            "currentVersion": current_version,
            "latestVersion": tag,
            "updateAvailable": _parse_semver(tag) > _parse_semver(current_version),
            "releaseName": str(rel.get("name") or f"v{tag}"),
            "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
            "publishedAt": str(rel.get("published_at") or ""),
            "notes": str(rel.get("body") or "")[:1500],
            "windowsInstallerUrl": win_url,
        }
        _update_cache["ts"] = now
        _update_cache["data"] = data
        return data
    except Exception as exc:
        return {
            "ok": False,
            "currentVersion": current_version,
            "latestVersion": current_version,
            "updateAvailable": False,
            "error": str(exc),
        }


# ============================================================================
# LAN NOC v2.6.0 Feature Suite (Python 3.12 stdlib only):
#   - Network Health Score (0-100) combining critical uptime, WAN SLA, security audit & expiries
#   - Per-Device Change History (IP, MAC, ports, firmware, online/offline timeline)
#   - One-Click Config Export / Import Migration Bundle (Docker <-> Windows)
# ============================================================================

_hist_lock = threading.Lock()


# ---------------------------------------------------------------------------
# 1. Network Health Score (0 - 100)
# ---------------------------------------------------------------------------
def compute_health_score(
    topo: dict[str, Any],
    sla_data: dict[str, Any] | None = None,
    vlan_audit: dict[str, Any] | None = None,
    expiry_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    total_nodes = len(nodes)
    online_nodes = sum(1 for n in nodes if n.get("online") is not False)
    crit_nodes = [n for n in nodes if n.get("critical")]
    crit_offline = [n for n in crit_nodes if n.get("online") is False]

    # Weighted 100-point score:
    # - Critical & fleet availability: 40 pts
    # - WAN / ISP SLA: 25 pts
    # - Security / Exposed Ports audit: 20 pts
    # - SSL / Domain / Warranty expiries: 15 pts
    avail_score = 40.0
    if crit_nodes:
        avail_score -= min(30.0, (len(crit_offline) / len(crit_nodes)) * 30.0)
    if total_nodes > 0:
        offline_ratio = (total_nodes - online_nodes) / total_nodes
        avail_score -= min(10.0, offline_ratio * 10.0)
    avail_score = max(0.0, round(avail_score, 1))

    uptime_pct = float((sla_data or {}).get("uptimePct", 100.0))
    sla_met = bool((sla_data or {}).get("slaMet", True))
    wan_score = round(max(0.0, min(25.0, (uptime_pct / 100.0) * 25.0 - (0.0 if sla_met else 4.0))), 1)

    high_risk = int((vlan_audit or {}).get("highRiskCount", 0))
    med_risk = int((vlan_audit or {}).get("mediumRiskCount", 0))
    sec_penalty = min(20.0, high_risk * 4.0 + med_risk * 1.0)
    sec_score = round(max(0.0, 20.0 - sec_penalty), 1)

    exp_list = expiry_events or []
    expired_cnt = sum(1 for e in exp_list if e.get("urgency") == "expired")
    crit_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "critical")
    warn_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "warning")
    exp_penalty = min(15.0, expired_cnt * 6.0 + crit_exp_cnt * 3.0 + warn_exp_cnt * 1.0)
    exp_score = round(max(0.0, 15.0 - exp_penalty), 1)

    total_score = int(round(max(0.0, min(100.0, avail_score + wan_score + sec_score + exp_score))))
    grade = "A" if total_score >= 90 else ("B" if total_score >= 78 else ("C" if total_score >= 62 else "D"))
    status = "ok" if total_score >= 80 else ("warn" if total_score >= 60 else "err")

    return {
        "ok": True,
        "score": total_score,
        "grade": grade,
        "status": status,
        "breakdown": {
            "availability": {"score": avail_score, "max": 40, "online": online_nodes, "total": total_nodes, "criticalOffline": len(crit_offline)},
            "wanSla": {"score": wan_score, "max": 25, "uptimePct": uptime_pct, "slaMet": sla_met},
            "security": {"score": sec_score, "max": 20, "highRisk": high_risk, "mediumRisk": med_risk},
            "expiries": {"score": exp_score, "max": 15, "expired": expired_cnt, "critical": crit_exp_cnt, "warning": warn_exp_cnt},
        },
        "computedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# 2. Per-Device Change History
# ---------------------------------------------------------------------------
def _dev_hist_path(data_dir: Path) -> Path:
    return Path(data_dir) / "device-history.json"


def _load_dev_hist(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    p = _dev_hist_path(data_dir)
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_dev_hist(data_dir: Path, store: dict[str, list[dict[str, Any]]]) -> None:
    p = _dev_hist_path(data_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def record_topology_changes(data_dir: Path, old_topo: dict[str, Any], new_topo: dict[str, Any]) -> int:
    """Compare old vs new topology snapshots and record per-device IP/MAC/port/firmware/status changes."""
    old_by_id = {str(n.get("id")): n for n in (old_topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    new_nodes = [n for n in (new_topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    added = 0

    with _hist_lock:
        store = _load_dev_hist(data_dir)
        for n in new_nodes:
            nid = str(n["id"])
            prev = old_by_id.get(nid)
            if not prev:
                continue
            changes: list[dict[str, Any]] = []
            # IP change
            old_ips = sorted(str(x) for x in (prev.get("ips") or []) if x)
            new_ips = sorted(str(x) for x in (n.get("ips") or []) if x)
            if old_ips != new_ips:
                changes.append({"ts": ts, "field": "ip", "from": ", ".join(old_ips) or "—", "to": ", ".join(new_ips) or "—"})
            # MAC change
            old_mac = str(prev.get("mac") or "").upper()
            new_mac = str(n.get("mac") or "").upper()
            if old_mac and new_mac and old_mac != new_mac:
                changes.append({"ts": ts, "field": "mac", "from": old_mac, "to": new_mac})
            # Online state change
            if isinstance(prev.get("online"), bool) and isinstance(n.get("online"), bool) and prev["online"] != n["online"]:
                changes.append({"ts": ts, "field": "status", "from": "online" if prev["online"] else "offline", "to": "online" if n["online"] else "offline"})
            # Ports change
            old_p = sorted(int(x) for x in (prev.get("ports") or []) if str(x).isdigit())
            new_p = sorted(int(x) for x in (n.get("ports") or []) if str(x).isdigit())
            if old_p != new_p and (len(new_p) > len(old_p) or (old_p and new_p)):
                added_p = [str(p) for p in new_p if p not in old_p]
                removed_p = [str(p) for p in old_p if p not in new_p]
                if added_p or removed_p:
                    changes.append({
                        "ts": ts,
                        "field": "ports",
                        "from": (f"-{','.join(removed_p)}" if removed_p else "—"),
                        "to": (f"+{','.join(added_p)}" if added_p else "—"),
                    })
            # Firmware change
            old_fw = str(prev.get("firmware") or "").strip()
            new_fw = str(n.get("firmware") or "").strip()
            if old_fw != new_fw and (old_fw or new_fw):
                changes.append({"ts": ts, "field": "firmware", "from": old_fw or "—", "to": new_fw or "—"})

            if changes:
                arr = store.get(nid) if isinstance(store.get(nid), list) else []
                arr.extend(changes)
                store[nid] = arr[-60:]
                added += len(changes)
        if added:
            _save_dev_hist(data_dir, store)
    return added


def get_device_history(data_dir: Path, node_id: str, history_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    with _hist_lock:
        store = _load_dev_hist(data_dir)
    entries = list(store.get(nid) or [])

    # Merge matching timeline events from history.json
    events = (history_payload or {}).get("events") if isinstance(history_payload, dict) else []
    for ev in (events or []):
        if isinstance(ev, dict) and str(ev.get("nodeId") or "") == nid:
            entries.append({
                "ts": str(ev.get("ts") or ev.get("time") or ""),
                "field": str(ev.get("kind") or "event"),
                "from": "",
                "to": str(ev.get("message") or ""),
            })

    entries.sort(key=lambda e: str(e.get("ts") or ""), reverse=True)
    return {"ok": True, "nodeId": nid, "entries": entries[:40]}


# ---------------------------------------------------------------------------
# 3. One-Click Config Export / Import Migration Bundle
# ---------------------------------------------------------------------------
SECRET_KEY_TOKENS = ("pass", "password", "secret", "token", "apikey", "api_key", "key", "webhook")


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(tok in kl for tok in SECRET_KEY_TOKENS) and isinstance(v, str) and v:
                out[k] = ""
            else:
                out[k] = _strip_secrets(v)
        return out
    if isinstance(obj, list):
        return [_strip_secrets(x) for x in obj]
    return obj


def export_config_bundle(
    app_version: str,
    topo: dict[str, Any],
    settings: dict[str, Any],
    data_dir: Path,
    include_secrets: bool = False,
) -> dict[str, Any]:
    racks_p = Path(data_dir) / "racks.json"
    wol_p = Path(data_dir) / "wol-automation.json"
    racks = json.loads(racks_p.read_text(encoding="utf-8")) if racks_p.is_file() else None
    wol = json.loads(wol_p.read_text(encoding="utf-8")) if wol_p.is_file() else None
    safe_settings = dict(settings) if include_secrets else _strip_secrets(settings)
    return {
        "ok": True,
        "format": "lan-noc-bundle-v1",
        "version": app_version,
        "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "includesSecrets": bool(include_secrets),
        "topology": topo,
        "settings": safe_settings,
        "racks": racks,
        "wolAutomation": wol,
    }


def validate_and_extract_bundle(bundle: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("Invalid bundle payload")
    topo = bundle.get("topology") if isinstance(bundle.get("topology"), dict) and isinstance(bundle["topology"].get("nodes"), list) else None
    settings = bundle.get("settings") if isinstance(bundle.get("settings"), dict) else None
    racks = bundle.get("racks") if isinstance(bundle.get("racks"), (dict, list)) else None
    wol = bundle.get("wolAutomation") if isinstance(bundle.get("wolAutomation"), dict) else None
    if topo is None and settings is None:
        raise ValueError("Bundle must contain topology and/or settings")
    return topo, settings, racks, wol


# ============================================================================
# LAN NOC v2.8.0 Backend Features (zero-dependency Python 3.12 stdlib):
#   1. AdGuard Home & Pi-hole (v5/v6) Live DNS Blocker Integration
#   2. Incident Timeline & Post-Mortem Log (auto-grouped outages + manual root-cause notes)
# ============================================================================

# ---------------------------------------------------------------------------
# 1. AdGuard Home & Pi-hole Live DNS Integration
# ---------------------------------------------------------------------------

_dns_cache_lock = threading.Lock()
_dns_cache: dict[str, Any] = {"ts": 0.0, "key": "", "data": None}


def _http_json(url: str, headers: dict[str, str] | None = None, timeout: float = 4.5) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    ctx = ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}


def _fetch_adguard(base_url: str, username: str, password: str) -> dict[str, Any]:
    base = base_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "http://" + base
    hdrs: dict[str, str] = {}
    if username or password:
        tok = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        hdrs["Authorization"] = f"Basic {tok}"

    stats = _http_json(f"{base}/control/stats", hdrs)
    status = {}
    try:
        status = _http_json(f"{base}/control/status", hdrs)
    except Exception:
        pass

    total_q = int(stats.get("num_dns_queries") or 0)
    blocked_q = int(stats.get("num_blocked_filtering") or 0)
    blocked_pct = round((blocked_q / total_q) * 100.0, 1) if total_q > 0 else 0.0
    avg_ms = round(float(stats.get("avg_processing_time") or 0.0) * 1000.0, 1)

    def _top_list(raw_items: Any, key_name: str = "domain") -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if isinstance(raw_items, list):
            for entry in raw_items[:12]:
                if isinstance(entry, dict):
                    for k, v in entry.items():
                        out.append({key_name: str(k), "count": int(v or 0)})
        return out

    top_clients_raw = stats.get("top_clients") or []
    top_clients: list[dict[str, Any]] = []
    if isinstance(top_clients_raw, list):
        for entry in top_clients_raw[:25]:
            if isinstance(entry, dict):
                for k, v in entry.items():
                    top_clients.append({"ip": str(k), "name": str(k), "queries": int(v or 0)})

    return {
        "ok": True,
        "provider": "adguard",
        "url": base,
        "version": str(status.get("version") or ""),
        "protectionEnabled": bool(status.get("protection_enabled", True)),
        "totalQueries": total_q,
        "blockedQueries": blocked_q,
        "blockedPct": blocked_pct,
        "avgProcessingMs": avg_ms,
        "topBlocked": _top_list(stats.get("top_blocked_domains"), "domain"),
        "topQueried": _top_list(stats.get("top_queried_domains"), "domain"),
        "topClients": top_clients,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _fetch_pihole(base_url: str, api_token: str) -> dict[str, Any]:
    base = base_url.strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        base = "http://" + base
    tok = (api_token or "").strip()

    # Try Pi-hole v5 API first (/admin/api.php)
    try:
        q_auth = f"&auth={urllib.parse.quote(tok)}" if tok else ""
        summary = _http_json(f"{base}/admin/api.php?summaryRaw{q_auth}")
        if isinstance(summary, dict) and ("dns_queries_today" in summary or "ads_blocked_today" in summary):
            total_q = int(summary.get("dns_queries_today") or 0)
            blocked_q = int(summary.get("ads_blocked_today") or 0)
            blocked_pct = round(float(summary.get("ads_percentage_today") or (blocked_q / total_q * 100.0 if total_q else 0.0)), 1)
            top_blocked: list[dict[str, Any]] = []
            top_queried: list[dict[str, Any]] = []
            top_clients: list[dict[str, Any]] = []
            if tok:
                try:
                    tops = _http_json(f"{base}/admin/api.php?topItems=10&getQuerySources=15{q_auth}")
                    for dom, cnt in (tops.get("top_ads") or {}).items():
                        top_blocked.append({"domain": str(dom), "count": int(cnt or 0)})
                    for dom, cnt in (tops.get("top_queries") or {}).items():
                        top_queried.append({"domain": str(dom), "count": int(cnt or 0)})
                    for cli, cnt in (tops.get("top_sources") or {}).items():
                        parts = str(cli).split("|")
                        ip = parts[-1].strip() if len(parts) > 1 else parts[0].strip()
                        name = parts[0].strip() or ip
                        top_clients.append({"ip": ip, "name": name, "queries": int(cnt or 0)})
                except Exception:
                    pass
            return {
                "ok": True,
                "provider": "pihole",
                "url": base,
                "version": "v5",
                "protectionEnabled": str(summary.get("status") or "enabled").lower() == "enabled",
                "totalQueries": total_q,
                "blockedQueries": blocked_q,
                "blockedPct": blocked_pct,
                "avgProcessingMs": 0.0,
                "topBlocked": top_blocked[:12],
                "topQueried": top_queried[:12],
                "topClients": top_clients[:25],
                "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }
    except Exception:
        pass

    # Fallback: Pi-hole v6 REST API (/api/stats/summary)
    hdrs: dict[str, str] = {}
    if tok:
        hdrs["X-FTL-SID"] = tok
    summary = _http_json(f"{base}/api/stats/summary", hdrs)
    queries = summary.get("queries") if isinstance(summary.get("queries"), dict) else {}
    total_q = int(queries.get("total") or 0)
    blocked_q = int(queries.get("blocked") or 0)
    blocked_pct = round(float(queries.get("percent_blocked") or (blocked_q / total_q * 100.0 if total_q else 0.0)), 1)
    top_blocked = []
    top_queried = []
    top_clients = []
    try:
        tb = _http_json(f"{base}/api/stats/top_domains?blocked=true&count=10", hdrs)
        for item in (tb.get("domains") or [])[:12]:
            top_blocked.append({"domain": str(item.get("domain") or ""), "count": int(item.get("count") or 0)})
    except Exception:
        pass
    try:
        tq = _http_json(f"{base}/api/stats/top_domains?count=10", hdrs)
        for item in (tq.get("domains") or [])[:12]:
            top_queried.append({"domain": str(item.get("domain") or ""), "count": int(item.get("count") or 0)})
    except Exception:
        pass
    try:
        tc = _http_json(f"{base}/api/stats/top_clients?count=20", hdrs)
        for item in (tc.get("clients") or [])[:25]:
            top_clients.append({
                "ip": str(item.get("ip") or ""),
                "name": str(item.get("name") or item.get("ip") or ""),
                "queries": int(item.get("count") or 0),
            })
    except Exception:
        pass

    return {
        "ok": True,
        "provider": "pihole",
        "url": base,
        "version": "v6",
        "protectionEnabled": True,
        "totalQueries": total_q,
        "blockedQueries": blocked_q,
        "blockedPct": blocked_pct,
        "avgProcessingMs": 0.0,
        "topBlocked": top_blocked,
        "topQueried": top_queried,
        "topClients": top_clients,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def fetch_dns_blocker_stats(settings: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Fetch live AdGuard Home or Pi-hole DNS statistics based on saved settings."""
    provider = str(settings.get("dnsBlockerProvider") or "none").strip().lower()
    url = str(settings.get("dnsBlockerUrl") or "").strip()
    user = str(settings.get("dnsBlockerUser") or "").strip()
    secret = str(settings.get("dnsBlockerSecret") or "").strip()
    dg = settings.get("dnsGuard") if isinstance(settings.get("dnsGuard"), dict) else {}
    if (provider not in ("adguard", "pihole") or not url) and dg.get("enabled", bool(dg.get("url"))) and dg.get("url"):
        # Set up in the older "Pi-hole / AdGuard Home DNS" card, which is merged into this one.
        provider = "adguard" if str(dg.get("type") or "") == "adguard" else "pihole"
        url = str(dg.get("url") or "").strip()
        tok = str(dg.get("token") or "").strip()
        user, secret = (tok.split(":", 1) if provider == "adguard" and ":" in tok else ("", tok))

    if provider not in ("adguard", "pihole") or not url:
        return {"ok": False, "configured": False, "provider": "none", "error": "DNS Blocker not configured"}

    cache_key = f"{provider}|{url}|{user}"
    now = time.time()
    with _dns_cache_lock:
        if not force and _dns_cache["data"] and _dns_cache["key"] == cache_key and (now - _dns_cache["ts"]) < 15.0:
            return _dns_cache["data"]

    try:
        if provider == "adguard":
            res = _fetch_adguard(url, user, secret)
        else:
            res = _fetch_pihole(url, secret)
        res["configured"] = True
        with _dns_cache_lock:
            _dns_cache["ts"] = now
            _dns_cache["key"] = cache_key
            _dns_cache["data"] = res
        return res
    except Exception as exc:
        return {
            "ok": False,
            "configured": True,
            "provider": provider,
            "url": url,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# 2. Incident Timeline & Post-Mortem Log
# ---------------------------------------------------------------------------

_incidents_lock = threading.Lock()


def _incidents_file(data_dir: Path) -> Path:
    return data_dir / "incidents.json"


def _load_incidents_raw(data_dir: Path) -> list[dict[str, Any]]:
    fp = _incidents_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
        except Exception:
            pass
    return []


def _save_incidents_raw(data_dir: Path, items: list[dict[str, Any]]) -> None:
    items_sorted = sorted(items, key=lambda x: str(x.get("startedAt") or ""), reverse=True)[:150]
    _incidents_file(data_dir).write_text(json.dumps(items_sorted, indent=2), encoding="utf-8")


def _parse_iso_ts(val: str) -> float:
    if not val:
        return 0.0
    try:
        s = val.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def sync_incidents_from_history(
    data_dir: Path,
    history_payload: dict[str, Any] | None,
    topology: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Auto-group recent outage events from history into incidents without duplicating existing ones."""
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        existing_windows = {str(x.get("autoKey") or "") for x in incidents if x.get("autoKey")}
        node_labels = {
            str(n.get("id") or ""): str(n.get("label") or n.get("id") or "")
            for n in ((topology or {}).get("nodes") or [])
            if isinstance(n, dict)
        }

        events = list((history_payload or {}).get("events") or [])
        outage_events: list[tuple[float, dict[str, Any]]] = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            kind = str(ev.get("type") or ev.get("kind") or ev.get("event") or "").lower()
            msg = str(ev.get("message") or ev.get("summary") or "").lower()
            if any(w in kind for w in ("offline", "down", "outage")) or "went offline" in msg or "wan down" in msg:
                # History events carry "ts" as an ISO string ("2026-12-16T12:41:42+00:00"), older ones as epoch seconds.
                raw_ts = ev.get("ts")
                try:
                    ts = float(raw_ts or 0.0)
                except (TypeError, ValueError):
                    ts = _parse_iso_ts(str(raw_ts))
                ts = ts or _parse_iso_ts(str(ev.get("timestamp") or ev.get("time") or ""))
                if ts > 0:
                    outage_events.append((ts, ev))

        outage_events.sort(key=lambda x: x[0])

        # Group outage events within 15 minutes (900s) of each other
        groups: list[list[tuple[float, dict[str, Any]]]] = []
        for item in outage_events:
            if not groups or (item[0] - groups[-1][-1][0]) > 900.0:
                groups.append([item])
            else:
                groups[-1].append(item)

        changed = False
        for grp in groups[-25:]:
            start_ts = grp[0][0]
            end_ts = grp[-1][0]
            auto_key = f"auto-{int(start_ts // 900)}"
            if auto_key in existing_windows:
                continue
            affected_map: dict[str, str] = {}
            is_wan = False
            for _, ev in grp:
                nid = str(ev.get("nodeId") or ev.get("id") or "")
                lbl = str(ev.get("label") or node_labels.get(nid) or nid or "Network")
                if "wan" in str(ev.get("type") or "").lower() or "wan" in lbl.lower():
                    is_wan = True
                if nid or lbl:
                    affected_map[nid or lbl] = lbl
            affected = [{"id": k, "label": v} for k, v in list(affected_map.items())[:20]]
            sev = "critical" if (is_wan or len(affected) >= 3) else "warning"
            title = (
                f"WAN / Multi-Device Outage ({len(affected)} affected)"
                if is_wan or len(affected) >= 2
                else f"{affected[0]['label']} went offline"
                if affected
                else "Network Outage"
            )
            started_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_ts))
            dur_min = max(1, int(round((end_ts - start_ts) / 60.0)))
            incidents.append({
                "id": f"inc-{int(start_ts)}-{len(incidents)}",
                "autoKey": auto_key,
                "autoGrouped": True,
                "title": title[:120],
                "severity": sev,
                "status": "resolved" if (time.time() - end_ts) > 1800 else "open",
                "startedAt": started_iso,
                "resolvedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end_ts)) if (time.time() - end_ts) > 1800 else "",
                "durationMin": dur_min,
                "affectedNodes": affected,
                "rootCause": "",
                "resolution": "",
            })
            existing_windows.add(auto_key)
            changed = True

        if changed:
            _save_incidents_raw(data_dir, incidents)
        return sorted(incidents, key=lambda x: str(x.get("startedAt") or ""), reverse=True)


def save_incident(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Create or update an incident with post-mortem root cause & resolution notes."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid incident payload")
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        inc_id = str(payload.get("id") or "").strip()
        existing = next((x for x in incidents if x.get("id") == inc_id), None) if inc_id else None

        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sev = str(payload.get("severity") or (existing or {}).get("severity") or "warning").lower()
        if sev not in ("critical", "warning", "info"):
            sev = "warning"
        status = str(payload.get("status") or (existing or {}).get("status") or "open").lower()
        if status not in ("open", "resolved"):
            status = "open"

        if existing is not None:
            if "title" in payload and str(payload["title"]).strip():
                existing["title"] = str(payload["title"]).strip()[:120]
            existing["severity"] = sev
            existing["status"] = status
            if status == "resolved" and not existing.get("resolvedAt"):
                existing["resolvedAt"] = now_iso
            elif status == "open":
                existing["resolvedAt"] = ""
            if "rootCause" in payload:
                existing["rootCause"] = str(payload.get("rootCause") or "")[:2000]
            if "resolution" in payload:
                existing["resolution"] = str(payload.get("resolution") or "")[:2000]
            if isinstance(payload.get("affectedNodes"), list):
                existing["affectedNodes"] = payload["affectedNodes"][:30]
            record = existing
        else:
            title = str(payload.get("title") or "").strip()[:120]
            if not title:
                raise ValueError("Incident title is required")
            record = {
                "id": f"inc-{int(time.time() * 1000)}",
                "autoKey": "",
                "autoGrouped": False,
                "title": title,
                "severity": sev,
                "status": status,
                "startedAt": str(payload.get("startedAt") or now_iso),
                "resolvedAt": now_iso if status == "resolved" else "",
                "durationMin": int(payload.get("durationMin") or 0),
                "affectedNodes": payload.get("affectedNodes") if isinstance(payload.get("affectedNodes"), list) else [],
                "rootCause": str(payload.get("rootCause") or "")[:2000],
                "resolution": str(payload.get("resolution") or "")[:2000],
            }
            incidents.append(record)

        _save_incidents_raw(data_dir, incidents)
        return record


def delete_incident(data_dir: Path, inc_id: str) -> bool:
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        before = len(incidents)
        incidents = [x for x in incidents if x.get("id") != inc_id]
        if len(incidents) != before:
            _save_incidents_raw(data_dir, incidents)
            return True
        return False


# ============================================================================
# LAN NOC v2.9.0 Backend Features (zero-dependency Python 3.12 stdlib):
#   1. TrueNAS SCALE Storage Pool & ZFS Health (/api/v29/truenas-pools)
#   2. Home Assistant Live Power Sensors for Rack Designer (/api/v29/ha-power-sensors)
#   3. Custom Map Annotations & Wall-Jack Sticky Notes (/api/v29/annotations)
#   4. Port-Change & New-Service Diff Baseline Alerts (/api/v29/port-baseline)
#   5. Shareable Read-Only Dashboard Profiles (/api/v29/profiles)
#   6. Dynamic Ansible Inventory Export (.json & .ini) (/api/v29/ansible/inventory)
# ============================================================================

# ---------------------------------------------------------------------------
# 1. TrueNAS SCALE Storage Pool & ZFS Health
# ---------------------------------------------------------------------------

def fetch_truenas_pools(settings: dict[str, Any], ws_call_fn: Any = None, timeout: float = 5.0) -> dict[str, Any]:
    """Fetch ZFS storage pools from TrueNAS SCALE (WebSocket JSON-RPC 2.0 + REST fallback)."""
    integ = settings.get("integrations") if isinstance(settings.get("integrations"), dict) else {}
    host = str(integ.get("truenasHost") or settings.get("truenasHost") or "").strip()
    api_key = str(integ.get("truenasApiKey") or settings.get("truenasApiKey") or "").strip()
    if not host or not api_key:
        return {"ok": False, "configured": False, "pools": [], "error": "TrueNAS not configured"}

    raw_pools: Any = None
    err_msg = ""

    # Try WebSocket JSON-RPC (TrueNAS SCALE 25.04+) first if helper provided
    if callable(ws_call_fn):
        try:
            ws_base = host if host.startswith(("http://", "https://")) else f"https://{host}"
            raw_pools = ws_call_fn(ws_base.rstrip("/"), api_key, "pool.query", [])
        except Exception as exc:
            err_msg = str(exc)

    # Fallback: REST /api/v2.0/pool
    if not isinstance(raw_pools, list):
        base = host if host.startswith(("http://", "https://")) else f"https://{host}"
        base = base.rstrip("/")
        ctx = ssl._create_unverified_context()
        for scheme_base in (base, base.replace("https://", "http://") if base.startswith("https://") else base):
            try:
                req = urllib.request.Request(
                    f"{scheme_base}/api/v2.0/pool",
                    headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(parsed, list):
                        raw_pools = parsed
                        break
            except Exception as exc:
                err_msg = str(exc)

    if not isinstance(raw_pools, list):
        return {"ok": False, "configured": True, "host": host, "pools": [], "error": err_msg or "Unable to query TrueNAS pools"}

    pools: list[dict[str, Any]] = []
    for p in raw_pools:
        if not isinstance(p, dict):
            continue
        size = int(p.get("size") or 0)
        allocated = int(p.get("allocated") or 0)
        free = int(p.get("free") or max(0, size - allocated))
        used_pct = round((allocated / size) * 100.0, 1) if size > 0 else 0.0
        scan = p.get("scan") if isinstance(p.get("scan"), dict) else {}
        status = str(p.get("status") or "UNKNOWN").upper()
        healthy = bool(p.get("healthy", status == "ONLINE"))
        pools.append({
            "id": p.get("id"),
            "name": str(p.get("name") or "pool"),
            "status": status,
            "healthy": healthy,
            "sizeBytes": size,
            "usedBytes": allocated,
            "freeBytes": free,
            "usedPct": used_pct,
            "scrubState": str(scan.get("state") or ""),
            "scrubErrors": int(scan.get("errors") or 0),
        })

    return {
        "ok": True,
        "configured": True,
        "host": host,
        "pools": pools,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ---------------------------------------------------------------------------
# 2. Home Assistant Live Power Sensors (W / kW) for Rack Designer
# ---------------------------------------------------------------------------

def ha_url_and_token(settings: dict[str, Any]) -> tuple[str, str]:
    """Home Assistant base URL and token as Settings stores them (homeAssistant.host/port/https/token).
    The rack features read a `url` / `haUrl` key that is never written, so they always said "not configured"."""
    ha = settings.get("homeAssistant") if isinstance(settings.get("homeAssistant"), dict) else {}
    token = str(ha.get("token") or settings.get("haToken") or "").strip()
    url = str(ha.get("url") or settings.get("haUrl") or "").strip().rstrip("/")
    host = str(ha.get("host") or "").strip()
    if not url and host:
        if host.startswith(("http://", "https://")):
            url = host.rstrip("/")
        else:
            h = f"[{host}]" if ":" in host and not host.startswith("[") else host
            try:
                port = int(ha.get("port") or 8123)
            except (TypeError, ValueError):
                port = 8123
            url = f"{'https' if ha.get('https') else 'http'}://{h}:{port}"
    return url, token


def fetch_ha_power_sensors(settings: dict[str, Any], timeout: float = 4.5) -> dict[str, Any]:
    """Query Home Assistant /api/states for power-monitoring sensors (Watts / kW)."""
    url, token = ha_url_and_token(settings)
    if not url or not token:
        return {"ok": False, "configured": False, "sensors": [], "error": "Home Assistant not configured"}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    try:
        req = urllib.request.Request(
            f"{url}/api/states",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            states = json.loads(resp.read().decode("utf-8", errors="replace"))
        sensors: list[dict[str, Any]] = []
        if isinstance(states, list):
            for st in states:
                if not isinstance(st, dict):
                    continue
                eid = str(st.get("entity_id") or "")
                if not eid.startswith("sensor."):
                    continue
                attrs = st.get("attributes") if isinstance(st.get("attributes"), dict) else {}
                unit = str(attrs.get("unit_of_measurement") or "").strip()
                dcls = str(attrs.get("device_class") or "").strip().lower()
                if unit not in ("W", "kW", "w", "kw") and dcls != "power":
                    continue
                try:
                    val = float(st.get("state"))
                except (TypeError, ValueError):
                    continue
                watts = val * 1000.0 if unit.lower() == "kw" else val
                if watts < 0 or watts > 50000:
                    continue
                sensors.append({
                    "entityId": eid,
                    "name": str(attrs.get("friendly_name") or eid)[:80],
                    "watts": round(watts, 1),
                })
        sensors.sort(key=lambda x: x["name"].lower())
        return {"ok": True, "configured": True, "sensors": sensors[:150]}
    except Exception as exc:
        return {"ok": False, "configured": True, "sensors": [], "error": str(exc)}


# ---------------------------------------------------------------------------
# 3. Custom Map Annotations & Wall-Jack Sticky Notes
# ---------------------------------------------------------------------------

_ann_lock = threading.Lock()


def _ann_file(data_dir: Path) -> Path:
    return data_dir / "annotations.json"


def load_annotations(data_dir: Path) -> list[dict[str, Any]]:
    with _ann_lock:
        fp = _ann_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list):
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return []


def save_annotations(data_dir: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, it in enumerate(items if isinstance(items, list) else []):
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:240]
        if not text:
            continue
        try:
            x = int(round(float(it.get("x") or 100)))
            y = int(round(float(it.get("y") or 100)))
        except (TypeError, ValueError):
            x, y = 100, 100
        kind = str(it.get("kind") or "note").lower()
        if kind not in ("note", "jack", "warning"):
            kind = "note"
        clean.append({
            "id": str(it.get("id") or f"ann-{int(time.time() * 1000)}-{idx}")[:48],
            "x": x,
            "y": y,
            "text": text,
            "kind": kind,
            "color": str(it.get("color") or "#f59e0b")[:24],
        })
    with _ann_lock:
        _ann_file(data_dir).write_text(json.dumps(clean[:100], indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 4. Port-Change & New-Service Diff Baseline
# ---------------------------------------------------------------------------

_port_lock = threading.Lock()


def _port_baseline_file(data_dir: Path) -> Path:
    return data_dir / "port_baseline.json"


def _extract_node_ports(topology: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid:
            continue
        ports: set[int] = set()
        for p in (n.get("ports") or []):
            try:
                pv = int(p.get("port") if isinstance(p, dict) else p)
                if 1 <= pv <= 65535:
                    ports.add(pv)
            except (TypeError, ValueError):
                pass
        for s in (n.get("services") or []):
            if isinstance(s, dict) and s.get("port"):
                try:
                    pv = int(s["port"])
                    if 1 <= pv <= 65535:
                        ports.add(pv)
                except (TypeError, ValueError):
                    pass
        if ports:
            out[nid] = {
                "label": str(n.get("label") or nid),
                "ip": str((n.get("ips") or [n.get("ip") or ""])[0] or ""),
                "ports": sorted(ports),
            }
    return out


def save_port_baseline(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "devices": _extract_node_ports(topology),
    }
    with _port_lock:
        _port_baseline_file(data_dir).write_text(json.dumps(snap, indent=2), encoding="utf-8")
    return snap


def compute_port_diff(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    current = _extract_node_ports(topology)
    with _port_lock:
        fp = _port_baseline_file(data_dir)
        baseline = None
        if fp.is_file():
            try:
                baseline = json.loads(fp.read_text(encoding="utf-8-sig"))
            except Exception:
                baseline = None

    if not isinstance(baseline, dict) or not isinstance(baseline.get("devices"), dict):
        return {
            "ok": True,
            "hasBaseline": False,
            "savedAt": "",
            "trackedDevices": len(current),
            "changes": [],
        }

    base_devs = baseline["devices"]
    changes: list[dict[str, Any]] = []
    for nid, cur in current.items():
        cur_set = set(cur["ports"])
        prev_set = set((base_devs.get(nid) or {}).get("ports") or [])
        added = sorted(cur_set - prev_set)
        removed = sorted(prev_set - cur_set)
        if added or removed:
            changes.append({
                "nodeId": nid,
                "label": cur["label"],
                "ip": cur["ip"],
                "addedPorts": added,
                "removedPorts": removed,
            })

    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": str(baseline.get("savedAt") or ""),
        "trackedDevices": len(current),
        "changes": changes,
    }


# ---------------------------------------------------------------------------
# 5. Shareable Read-Only Dashboard Profiles
# ---------------------------------------------------------------------------

_prof_lock = threading.Lock()
ALL_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "stats", "settings")


def _profiles_file(data_dir: Path) -> Path:
    return data_dir / "dashboard_profiles.json"


def _default_profiles() -> list[dict[str, Any]]:
    return [
        {
            "id": "family",
            "name": "Family / Guest Status",
            "tabs": ["map", "zigbee", "stats"],
            "readOnly": True,
            "defaultTab": "map",
        },
        {
            "id": "noc-wallboard",
            "name": "NOC Operations (Read-Only)",
            "tabs": ["map", "rack", "services", "stats"],
            "readOnly": True,
            "defaultTab": "stats",
        },
    ]


def load_profiles(data_dir: Path) -> list[dict[str, Any]]:
    with _prof_lock:
        fp = _profiles_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list) and raw:
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return _default_profiles()


def save_profiles(data_dir: Path, profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, p in enumerate(profiles if isinstance(profiles, list) else []):
        if not isinstance(p, dict):
            continue
        pid = re.sub(r"[^a-z0-9_-]", "", str(p.get("id") or f"profile-{idx + 1}").lower())[:32] or f"profile-{idx + 1}"
        name = str(p.get("name") or pid).strip()[:64]
        tabs = [t for t in (p.get("tabs") or ["map"]) if t in ALL_TABS]
        if not tabs:
            tabs = ["map"]
        def_tab = str(p.get("defaultTab") or tabs[0])
        if def_tab not in tabs:
            def_tab = tabs[0]
        clean.append({
            "id": pid,
            "name": name,
            "tabs": tabs,
            "readOnly": bool(p.get("readOnly", True)),
            "defaultTab": def_tab,
        })
    if not clean:
        clean = _default_profiles()
    with _prof_lock:
        _profiles_file(data_dir).write_text(json.dumps(clean[:20], indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 6. Dynamic Ansible Inventory Export (.json & .ini)
# ---------------------------------------------------------------------------

def _safe_group(s: str) -> str:
    g = re.sub(r"[^a-z0-9_]", "_", str(s or "").strip().lower())
    g = re.sub(r"_+", "_", g).strip("_")
    return g or "ungrouped"


def build_ansible_inventory(topology: dict[str, Any]) -> dict[str, Any]:
    """Generate an Ansible-compatible dynamic inventory JSON from topology nodes."""
    hostvars: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[str]] = {}

    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        ips = [str(x).strip() for x in (n.get("ips") or []) if str(x).strip()]
        if not ips and n.get("ip"):
            ips = [str(n["ip"]).strip()]
        if not ips:
            continue
        ip = ips[0]
        host_key = re.sub(r"[^a-zA-Z0-9._-]", "_", str(n.get("label") or n.get("id") or ip).strip())[:64] or ip
        if host_key in hostvars:
            host_key = f"{host_key}_{ip.split('.')[-1]}"
        hostvars[host_key] = {
            "ansible_host": ip,
            "lanmap_id": str(n.get("id") or ""),
            "lanmap_category": str(n.get("category") or ""),
            "lanmap_room": str(n.get("room") or ""),
            "lanmap_mac": str(n.get("mac") or ""),
            "lanmap_vendor": str(n.get("vendor") or ""),
            "lanmap_online": bool(n.get("online", True)),
        }
        ans = n.get("ansible") if isinstance(n.get("ansible"), dict) else {}
        if ans.get("user"):
            hostvars[host_key]["ansible_user"] = str(ans["user"]).strip()
        if ans.get("port"):
            try:
                hostvars[host_key]["ansible_port"] = int(ans["port"])
            except (TypeError, ValueError):
                pass
        if ans.get("connection") and str(ans["connection"]).strip() in ("ssh", "winrm", "local"):
            hostvars[host_key]["ansible_connection"] = str(ans["connection"]).strip()
        if n.get("vlan") is not None:
            hostvars[host_key]["lanmap_vlan"] = n.get("vlan")
        cat_grp = f"cat_{_safe_group(str(n.get('category') or 'other'))}"
        groups.setdefault(cat_grp, []).append(host_key)
        if n.get("room"):
            rm_grp = f"room_{_safe_group(str(n.get('room')))}"
            groups.setdefault(rm_grp, []).append(host_key)
        if n.get("vlan") is not None and str(n.get("vlan")).strip():
            vl_grp = f"vlan_{_safe_group(str(n.get('vlan')))}"
            groups.setdefault(vl_grp, []).append(host_key)
        raw_grps = ans.get("groups") or ""
        if isinstance(raw_grps, str):
            for cg in re.split(r"[,\s]+", raw_grps):
                cg_s = _safe_group(cg)
                if cg_s and cg_s != "ungrouped":
                    groups.setdefault(cg_s, []).append(host_key)

    inv: dict[str, Any] = {"_meta": {"hostvars": hostvars}}
    for gname, hosts in sorted(groups.items()):
        inv[gname] = {"hosts": sorted(set(hosts))}
    return inv


def build_ansible_ini(topology: dict[str, Any]) -> str:
    """Render topology as an Ansible hosts.ini inventory file."""
    inv = build_ansible_inventory(topology)
    hostvars = inv["_meta"]["hostvars"]
    lines = [
        "# Generated by LAN NOC Dynamic Ansible Inventory",
        f"# Timestamp: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        "",
    ]
    for gname, gdata in inv.items():
        if gname == "_meta":
            continue
        lines.append(f"[{gname}]")
        for h in gdata.get("hosts") or []:
            hv = hostvars.get(h) or {}
            extras = []
            if hv.get("ansible_user"):
                extras.append(f"ansible_user={hv['ansible_user']}")
            if hv.get("ansible_port") and int(hv["ansible_port"]) != 22:
                extras.append(f"ansible_port={hv['ansible_port']}")
            if hv.get("ansible_connection"):
                extras.append(f"ansible_connection={hv['ansible_connection']}")
            if hv.get("lanmap_mac"):
                extras.append(f"lanmap_mac={hv['lanmap_mac']}")
            ext_str = (" " + " ".join(extras)) if extras else ""
            lines.append(f"{h} ansible_host={hv.get('ansible_host', h)}{ext_str}")
        lines.append("")
    return "\n".join(lines)
