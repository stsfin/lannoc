"""Firewall & VLAN matrix, canary honeypot ports, and offline CVE radar.
Extracted from modules/map/lannoc_visibility.py.
"""
from __future__ import annotations

import datetime
import datetime as _dt
import hashlib
import html
import html as _html
import html as html_lib
import io
import json
import os
import platform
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
import uuid
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from lannoc_common import first_node_ip, node_ips


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _resolve_secret(val: str) -> str:
    # One resolver for every provider and the Settings -> Secrets rules (lannoc_automation).
    from lannoc_automation import resolve_secret
    return resolve_secret(val)


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith("${") and s.endswith("}"):  # a reference names a secret, it is not one
        return s
    if len(s) <= 6:
        return "••••••"
    return s[:3] + "••••" + s[-3:]


def _load_topology_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _load_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"



# =============================================================================
# 6. Firewall Rule & VLAN Matrix Visualizer
# =============================================================================

def _fw_file(data_dir: Path) -> Path:
    return data_dir / "v45_fw_matrix.json"


def _discover_vlans(topology_path: Path, rules: List[Dict[str, Any]]) -> List[str]:
    vlans = set()
    for n in _load_topology_nodes(topology_path):
        v = str(n.get("vlan") or "").strip()
        if v:
            vlans.add(v if v.upper().startswith("VLAN") else f"VLAN {v}")
    for r in rules:
        for k in ("srcVlan", "dstVlan"):
            v = str(r.get(k) or "").strip()
            if v and v.upper() != "ANY":
                vlans.add(v)
    return sorted(vlans)


def get_fw_matrix(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    vlans = _discover_vlans(topology_path, rules)
    warnings = []
    for r in rules:
        src = str(r.get("srcVlan") or "").upper()
        dst = str(r.get("dstVlan") or "").upper()
        act = str(r.get("action") or "").lower()
        ports = str(r.get("ports") or "ANY").upper()
        if act == "allow" and (src == "ANY" or dst == "ANY") and ports in ("", "ANY", "*"):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
        elif act == "allow" and "GUEST" in src and ("LAN" in dst or "SERVER" in dst or "MGMT" in dst):
            warnings.append({"src": r.get("srcVlan"), "dst": r.get("dstVlan")})
    return {"ok": True, "vlans": vlans, "rules": rules, "warnings": warnings}


def save_fw_rule(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    src = str(payload.get("srcVlan") or "").strip()
    dst = str(payload.get("dstVlan") or "").strip()
    if not src or not dst:
        return {"ok": False, "error": "Source VLAN and Destination VLAN are required"}
    action = str(payload.get("action") or "allow").strip().lower()
    if action not in ("allow", "limited", "block"):
        action = "allow"
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    rid = str(payload.get("id") or "").strip() or f"fw-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "srcVlan": src[:48],
        "dstVlan": dst[:48],
        "action": action,
        "ports": str(payload.get("ports") or ("ANY" if action == "allow" else "")).strip()[:80],
        "source": str(payload.get("source") or "manual").strip()[:32],
        "note": str(payload.get("note") or "").strip()[:140],
    }
    rules = [r for r in rules if r.get("id") != rid]
    rules.append(entry)
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "rule": entry}


def delete_fw_rule(data_dir: Path, rule_id: str) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    before = len(rules)
    rules = [r for r in rules if r.get("id") != rule_id]
    _write_json(_fw_file(data_dir), rules)
    return {"ok": True, "deleted": before - len(rules)}


# =============================================================================
# 1. Canary / Honeypot Port Trap (Intrusion Tripwire)
# =============================================================================

_canary_lock = threading.Lock()
_canary_sockets: List[socket.socket] = []
_canary_running = False
_canary_bound_ports: List[int] = []
_canary_failed_ports: List[int] = []
_BIND_HOST = "0.0.0.0"  # a trap has to be reachable from the network
_TICKET_EVERY_SEC = 60.0  # a port scanner touches the trap many times a second
_last_ticket: Dict[str, float] = {}
_notify: Optional[Callable[..., Any]] = None  # AlertDispatcher.notify(kind, node_id, label, detail, ts)


def _canary_cfg_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_cfg.json"


def _canary_hits_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_hits.json"


def _record_canary_hit(data_dir: Path, topology_path: Path, src_ip: str, port: int) -> None:
    match = next((n for n in _load_nodes(topology_path) if src_ip in node_ips(n)), None)
    label = str((match or {}).get("label") or (match or {}).get("name") or src_ip)
    hit = {
        "id": f"hit-{uuid.uuid4().hex[:8]}",
        "ts": _now_iso(),
        "sourceIp": src_ip,
        "port": int(port),
        "nodeId": match.get("id", "") if match else "",
        "nodeLabel": label,
        "mac": match.get("mac", "") if match else "",
    }
    with _canary_lock:
        hits = _read_json(_canary_hits_file(data_dir), [])
        if not isinstance(hits, list):
            hits = []
        hits.insert(0, hit)
        _write_json(_canary_hits_file(data_dir), hits[:200])
        tell = time.monotonic() - _last_ticket.get(src_ip, -_TICKET_EVERY_SEC) >= _TICKET_EVERY_SEC
        if tell:
            _last_ticket[src_ip] = time.monotonic()
    if tell:
        _tell(data_dir, hit)


def _tell(data_dir: Path, hit: Dict[str, Any]) -> None:
    """One ticket per source, and an alert through the map's alert channel (which has its own cooldown)."""
    who = hit["nodeLabel"] if hit["nodeLabel"] == hit["sourceIp"] else f"{hit['nodeLabel']} ({hit['sourceIp']})"
    text = f"Canary port {hit['port']} was opened from {who}"
    try:
        from lannoc_psa_ext import ingest_alert_dedup
        ingest_alert_dedup(data_dir, f"canary:{hit['sourceIp']}", text, "critical",
                           i18n={"title_key": "v46TkCanary", "title_params": {"name": who, "port": hit["port"]}})
    except Exception as exc:
        print(f"[canary] ticket failed: {exc}", flush=True)
    if _notify:
        _notify("canary_hit", hit["nodeId"], hit["nodeLabel"], text, hit["ts"])


def _canary_accept_loop(sock: socket.socket, port: int, data_dir: Path, topology_path: Path) -> None:
    banner = b"SSH-2.0-OpenSSH_7.4\r\n" if port in (2222, 22222) else b"Login: "
    while True:
        try:
            conn, addr = sock.accept()
            src_ip = addr[0] if addr else "unknown"
            try:
                conn.settimeout(1.0)
                conn.sendall(banner)
            except Exception:
                pass
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
            _record_canary_hit(data_dir, topology_path, src_ip, port)
        except OSError:
            break
        except Exception:
            time.sleep(0.2)


def stop_canary_listeners() -> None:
    global _canary_running, _canary_bound_ports
    with _canary_lock:
        for s in _canary_sockets:
            try:
                s.shutdown(socket.SHUT_RDWR)  # on Linux, close() alone leaves the waiting accept() listening
            except OSError:
                pass
            try:
                s.close()
            except Exception:
                pass
        _canary_sockets.clear()
        _canary_bound_ports = []
        _canary_running = False


def start_canary_listeners(data_dir: Path, topology_path: Path, ports: List[int]) -> List[int]:
    global _canary_running, _canary_bound_ports, _canary_failed_ports
    stop_canary_listeners()
    bound: List[int] = []
    failed: List[int] = []
    with _canary_lock:
        for p in ports[:8]:
            pi = int(p)
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                # On Windows, SO_REUSEADDR would take a port that another program is using.
                s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
                s.bind((_BIND_HOST, pi))
                s.listen(8)
                _canary_sockets.append(s)
                bound.append(pi)
                th = threading.Thread(
                    target=_canary_accept_loop,
                    args=(s, pi, data_dir, topology_path),
                    daemon=True,
                )
                th.start()
            except OSError:
                s.close()
                failed.append(pi)
        _canary_bound_ports = bound
        _canary_failed_ports = failed
        _canary_running = bool(bound)
    return bound


def get_canary_status(data_dir: Path) -> Dict[str, Any]:
    cfg = _read_json(_canary_cfg_file(data_dir), {"enabled": False, "ports": [2323, 4450, 6379]})
    hits = _read_json(_canary_hits_file(data_dir), [])
    if not isinstance(hits, list):
        hits = []
    return {
        "ok": True,
        "enabled": bool(cfg.get("enabled", False)),
        "running": _canary_running,
        "ports": cfg.get("ports", [2323, 4450, 6379]),
        "boundPorts": list(_canary_bound_ports),
        "failedPorts": list(_canary_failed_ports) if cfg.get("enabled") else [],
        "hits": hits[:50],
        "hitCount": len(hits),
    }


def configure_canary(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    enabled = bool(payload.get("enabled", False))
    raw_ports = payload.get("ports", [2323, 4450, 6379])
    if isinstance(raw_ports, str):
        raw_ports = [x for x in raw_ports.replace(";", ",").split(",") if x.strip()]
    ports = list(dict.fromkeys(int(x) if str(x).strip().isdigit() else 0 for x in (raw_ports or [])))
    if enabled and (not 1 <= len(ports) <= 8 or not all(1024 <= p <= 65535 for p in ports)):
        return {"ok": False, "error_key": "v46CanaryBadPorts", "error": "Enter 1 to 8 ports between 1024 and 65535."}
    ports = [p for p in ports if 1024 <= p <= 65535][:8]
    _write_json(_canary_cfg_file(data_dir), {"enabled": enabled, "ports": ports})
    if enabled:
        start_canary_listeners(data_dir, topology_path, ports)
    else:
        stop_canary_listeners()
    return get_canary_status(data_dir)


def autostart_canary(data_dir: Path, topology_path: Path, notify: Optional[Callable[..., Any]] = None) -> Dict[str, Any]:
    """At server start: open the trap again if it was armed, and connect it to the alerts."""
    global _notify
    _notify = notify
    cfg = _read_json(_canary_cfg_file(data_dir), {})
    if cfg.get("enabled") and cfg.get("ports"):
        start_canary_listeners(data_dir, topology_path, cfg["ports"])
    return get_canary_status(data_dir)


def clear_canary_hits(data_dir: Path) -> Dict[str, Any]:
    _write_json(_canary_hits_file(data_dir), [])
    return get_canary_status(data_dir)


# =============================================================================
# 2. Firmware & CVE Vulnerability Radar (Offline NVD / Model Matcher)
# =============================================================================

# Numbers, products, versions and severity as the CVE registry (cve.org) and NVD give them, checked 2026-12-22.
# match: words that must stand in the device's name, vendor, model, type or system (any of them); port: or this open port;
# types: only these map categories; without: words that rule it out; fixed: versions from here on are not affected.
_ROUTERS = ("router", "gateway", "firewall", "ap", "mesh", "modem")
_OFFLINE_CVE_DB: List[Dict[str, Any]] = [
    {"cve": "CVE-2024-3080", "severity": "CRITICAL", "match": ("asus",), "types": _ROUTERS,
     "product": "ASUS ZenWiFi XT8, RT-AX88U, RT-AX58U, RT-AX57, RT-AC86U, RT-AC68U", "versions": "≤ 3.0.0.4.388_24609 (XT8), ≤ 3.0.0.4.388_24198 (RT-AX88U)"},
    {"cve": "CVE-2023-30799", "severity": "CRITICAL", "match": ("mikrotik", "routeros"), "without": ("swos",), "fixed": (6, 49, 7),
     "product": "MikroTik RouterOS", "versions": "< 6.49.7"},
    {"cve": "CVE-2024-6387", "severity": "HIGH", "match": ("openssh",), "port": 22, "without": ("mikrotik", "windows"),
     "product": "OpenSSH (Linux, glibc)", "versions": "8.5p1 – 9.7p1"},
    {"cve": "CVE-2024-38077", "severity": "CRITICAL", "match": ("windows server",),
     "product": "Windows Server (Remote Desktop Licensing)", "versions": "2019 < 17763.6054, 2022 < 20348.2582"},
    {"cve": "CVE-2023-28771", "severity": "CRITICAL", "match": ("zyxel",), "types": ("router", "gateway", "firewall"),
     "product": "Zyxel ZyWALL/USG, USG FLEX, ATP, VPN", "versions": "4.60 – 5.35"},
    {"cve": "CVE-2024-7261", "severity": "CRITICAL", "match": ("zyxel",), "types": ("ap", "mesh"),
     "product": "Zyxel NWA, WAC, WAX, WBE", "versions": "≤ 6.70, ≤ 7.00"},
    {"cve": "CVE-2024-11944", "severity": "HIGH", "match": ("truenas",), "without": ("scale",),
     "product": "TrueNAS CORE", "versions": "13.3-RELEASE"},
    {"cve": "CVE-2024-42505", "severity": "CRITICAL", "match": ("aruba",), "types": ("ap", "mesh"),
     "product": "HPE Aruba AOS", "versions": "8.10 ≤ 8.10.0.13, 8.12 ≤ 8.12.0.1, 10.4 ≤ 10.4.1.13, 10.6 ≤ 10.6.0.2"},
    {"cve": "CVE-2024-42028", "severity": "HIGH", "match": ("unifi network", "unifi controller", "unifi server"),
     "product": "UniFi Network Application", "versions": "≤ 8.4.62"},
    {"cve": "CVE-2017-12542", "severity": "CRITICAL", "match": ("ilo", "ilo4"), "without": ("ilo 5", "ilo5", "ilo 6", "ilo6"),
     "product": "HPE iLO 4", "versions": "< 2.53"},
    {"cve": "CVE-2024-21545", "severity": "HIGH", "match": ("proxmox", "pve"),
     "product": "Proxmox VE", "versions": "7 < 7.4-19, 8 < 8.2.7"},
]


def _has_word(hay: str, words: Any) -> bool:
    return any(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z])", hay) for w in words)


def _advisory_applies(adv: Dict[str, Any], hay: str, category: str, ports: set, firmware: str) -> bool:
    if not (_has_word(hay, adv["match"]) or adv.get("port") in ports):
        return False
    if adv.get("types") and category not in adv["types"]:
        return False
    if _has_word(hay, adv.get("without", ())):
        return False
    have = re.search(r"\d+(?:\.\d+)+", firmware)
    if adv.get("fixed") and have and tuple(int(x) for x in have.group(0).split(".")) >= adv["fixed"]:
        return False  # the map knows the version, and it has the fix
    return True


def scan_cve_radar(topology_path: Path) -> Dict[str, Any]:
    """Advisories worth checking for the kinds of device on the map; a match does not mean the device is vulnerable."""
    nodes = _load_nodes(topology_path)
    findings: List[Dict[str, Any]] = []
    for n in nodes:
        category = str(n.get("category") or "").lower()
        hay = " ".join(str(n.get(k) or "") for k in ("label", "vendor", "model", "category", "os")).lower()
        firmware = str(n.get("firmware") or n.get("fwVersion") or n.get("swVersion") or n.get("osVersion") or "")
        ports = {int(s["port"]) for s in (n.get("services") or []) if isinstance(s, dict) and str(s.get("port") or "").isdigit()}
        for adv in _OFFLINE_CVE_DB:
            if _advisory_applies(adv, hay, category, ports, firmware):
                ip = first_node_ip(n)
                findings.append({
                    "nodeId": n.get("id", ""),
                    "nodeLabel": n.get("label") or n.get("name") or ip or n.get("id") or "",
                    "ip": ip,
                    **{k: adv[k] for k in ("cve", "severity", "product", "versions")},
                    "url": f"https://www.cve.org/CVERecord?id={adv['cve']}",
                })
    findings.sort(key=lambda x: (x["severity"] != "CRITICAL", x["nodeLabel"]))
    return {
        "ok": True,
        "findings": findings[:80],
        "total": len(findings),
        "critical": sum(1 for f in findings if f["severity"] == "CRITICAL"),
        "high": sum(1 for f in findings if f["severity"] == "HIGH"),
        "listed": len(_OFFLINE_CVE_DB),
        "scannedNodes": len(nodes),
        "checkedAt": _now_iso(),
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v46_canary_get(req: Any) -> None:
    req.send(200, get_canary_status(req.data_dir))


def route_v46_cve_radar_get(req: Any) -> None:
    req.send(200, scan_cve_radar(req.topology_path()))


def route_v46_canary_config(req: Any) -> None:
    req.send(200, configure_canary(req.data_dir, req.topology_path(), req.body()))


def route_v46_canary_clear(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, clear_canary_hits(req.data_dir))


def route_v45_fw_get(req: Any) -> None:
    req.send(200, get_fw_matrix(req.data_dir, req.topology_path()))


def route_v45_fw_save(req: Any) -> None:
    req.send(200, save_fw_rule(req.data_dir, req.body()))


def route_v45_fw_delete(req: Any) -> None:
    req.send(200, delete_fw_rule(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET", "/api/v45/fw-matrix", route_v45_fw_get, "audit"),
    ("POST", "/api/v45/fw-matrix", route_v45_fw_save, "audit"),
    ("POST", "/api/v45/fw-matrix/delete", route_v45_fw_delete, "audit"),
    ("GET", "/api/v46/canary", route_v46_canary_get, "audit"),
    ("GET", "/api/v46/cve-radar", route_v46_cve_radar_get, "audit"),
    ("POST", "/api/v46/canary/config", route_v46_canary_config, "audit"),
    ("POST", "/api/v46/canary/clear", route_v46_canary_clear, "audit"),
]


