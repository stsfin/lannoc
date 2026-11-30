#!/usr/bin/env python3
"""
LAN NOC v2.3.0 Extended Backend Features (zero-dependency Python 3.12 stdlib):
1. Saved Vendor Integrations & Auto-Polling (Proxmox, ZTE, Huawei, TP-Link, Netgear, Linksys, FortiGate)
2. UDP Syslog (:5140) & SNMP Trap (:1620) Receiver + Live Log Stream
3. Interactive Cable/Patch-Panel Path Tracer & Rack Power Tree
4. DHCP Lease / IP Conflict & Parallel Forward/Reverse DNS Explorer
5. Automated Scheduled Config Backups & Drift Alerts
6. Hardware / Firmware Lifecycle & EOL Tracker
"""

from __future__ import annotations

import collections
import concurrent.futures
import datetime
import hashlib
import json
import re
import secrets
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

from lanmap_noc_features import (
    _now_iso,
    _read_json,
    _write_json,
    backup_device_config,
    diff_config_backups,
    fetch_proxmox_resources,
    get_ups_power_mappings,
)
from lanmap_vendor_clients import dispatch_vendor_probe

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
            nid_clean = re.sub(r"[^a-zA-Z0-9._-]", "_", str(r.get("nodeId") or r.get("ip")))
            fpath = data_dir / "config_backups" / nid_clean / res["file"]
            if fpath.exists():
                new_hash = hashlib.sha256(fpath.read_bytes()).hexdigest()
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
