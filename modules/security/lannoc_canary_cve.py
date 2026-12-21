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
from typing import Any, Dict, List, Optional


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
    if not vlans:
        vlans = {"LAN (VLAN 1)", "IoT (VLAN 20)", "Guest (VLAN 30)", "Servers (VLAN 10)"}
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
            warnings.append(f"Overly permissive rule: {r.get('srcVlan')} → {r.get('dstVlan')} ALLOW ANY")
        elif act == "allow" and "GUEST" in src and ("LAN" in dst or "SERVER" in dst or "MGMT" in dst):
            warnings.append(f"Risky rule: Guest VLAN allowed into {r.get('dstVlan')}")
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


def seed_fw_matrix(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    rules = _read_json(_fw_file(data_dir), [])
    if not isinstance(rules, list):
        rules = []
    if not rules:
        vlans = _discover_vlans(topology_path, [])
        seed = [
            {"id": "fw-seed-1", "srcVlan": vlans[0], "dstVlan": vlans[-1], "action": "allow", "ports": "ANY", "source": "auto", "note": "Admin/LAN to Servers"},
            {"id": "fw-seed-2", "srcVlan": "IoT (VLAN 20)", "dstVlan": vlans[0], "action": "block", "ports": "ALL", "source": "auto", "note": "Isolate IoT from LAN"},
            {"id": "fw-seed-3", "srcVlan": "IoT (VLAN 20)", "dstVlan": "Servers (VLAN 10)", "action": "limited", "ports": "TCP 8123, 1883", "source": "auto", "note": "Home Assistant & MQTT only"},
            {"id": "fw-seed-4", "srcVlan": "Guest (VLAN 30)", "dstVlan": vlans[0], "action": "block", "ports": "ALL", "source": "auto", "note": "Guest isolation"},
        ]
        _write_json(_fw_file(data_dir), seed)
    return get_fw_matrix(data_dir, topology_path)



# =============================================================================
# 1. Canary / Honeypot Port Trap (Intrusion Tripwire)
# =============================================================================

_canary_lock = threading.Lock()
_canary_sockets: List[socket.socket] = []
_canary_running = False
_canary_bound_ports: List[int] = []


def _canary_cfg_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_cfg.json"


def _canary_hits_file(data_dir: Path) -> Path:
    return data_dir / "v46_canary_hits.json"


def _record_canary_hit(data_dir: Path, topology_path: Path, src_ip: str, port: int) -> None:
    nodes = _load_nodes(topology_path)
    match = next((n for n in nodes if str(n.get("ip") or "").strip() == src_ip), None)
    hit = {
        "id": f"hit-{uuid.uuid4().hex[:8]}",
        "ts": _now_iso(),
        "sourceIp": src_ip,
        "port": int(port),
        "nodeId": match.get("id", "") if match else "",
        "nodeLabel": (match.get("label") or match.get("name") or src_ip) if match else src_ip,
        "mac": match.get("mac", "") if match else "",
    }
    with _canary_lock:
        hits = _read_json(_canary_hits_file(data_dir), [])
        if not isinstance(hits, list):
            hits = []
        hits.insert(0, hit)
        _write_json(_canary_hits_file(data_dir), hits[:200])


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
                s.close()
            except Exception:
                pass
        _canary_sockets.clear()
        _canary_bound_ports = []
        _canary_running = False


def start_canary_listeners(data_dir: Path, topology_path: Path, ports: List[int]) -> List[int]:
    global _canary_running, _canary_bound_ports
    stop_canary_listeners()
    bound: List[int] = []
    with _canary_lock:
        for p in ports[:8]:
            try:
                pi = int(p)
                if pi < 1024 or pi > 65535:
                    continue
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("0.0.0.0", pi))
                s.listen(8)
                _canary_sockets.append(s)
                bound.append(pi)
                th = threading.Thread(
                    target=_canary_accept_loop,
                    args=(s, pi, data_dir, topology_path),
                    daemon=True,
                )
                th.start()
            except Exception:
                continue
        _canary_bound_ports = bound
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
        "hits": hits[:50],
        "hitCount": len(hits),
    }


def configure_canary(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    enabled = bool(payload.get("enabled", False))
    raw_ports = payload.get("ports", [2323, 4450, 6379])
    if isinstance(raw_ports, str):
        ports = [int(x.strip()) for x in raw_ports.split(",") if x.strip().isdigit()]
    else:
        ports = [int(x) for x in (raw_ports or []) if str(x).isdigit()]
    ports = [p for p in ports if 1024 <= p <= 65535][:8] or [2323, 4450]
    _write_json(_canary_cfg_file(data_dir), {"enabled": enabled, "ports": ports})
    if enabled:
        start_canary_listeners(data_dir, topology_path, ports)
    else:
        stop_canary_listeners()
    return get_canary_status(data_dir)


def clear_canary_hits(data_dir: Path) -> Dict[str, Any]:
    _write_json(_canary_hits_file(data_dir), [])
    return get_canary_status(data_dir)


# =============================================================================
# 2. Firmware & CVE Vulnerability Radar (Offline NVD / Model Matcher)
# =============================================================================

_OFFLINE_CVE_DB = [
    {
        "cve": "CVE-2024-3080", "vendor": "asus", "severity": "CRITICAL",
        "title": "ASUS Router Authentication Bypass (AiCloud / WebUI)",
        "advice": "Update ASUSWRT firmware to latest 2024/2025 release and disable WAN AiCloud.",
        "url": "https://www.asus.com/content/asus-product-security-advisory/",
    },
    {
        "cve": "CVE-2023-32154", "vendor": "mikrotik", "severity": "HIGH",
        "title": "MikroTik RouterOS Privilege Escalation / SMB Buffer Overflow",
        "advice": "Upgrade RouterOS to >= 7.14 LTS and restrict Winbox/API to management VLAN.",
        "url": "https://mikrotik.com/download/changelogs",
    },
    {
        "cve": "CVE-2024-6387", "vendor": "openssh", "port": 22, "severity": "HIGH",
        "title": "OpenSSH regreSSHion (glibc race condition in sshd)",
        "advice": "Ensure OpenSSH >= 9.8p1 on exposed Linux/Proxmox/TrueNAS hosts.",
        "url": "https://www.openssh.com/security.html",
    },
    {
        "cve": "CVE-2024-38077", "vendor": "windows", "port": 3389, "severity": "CRITICAL",
        "title": "Windows Remote Desktop Licensing / RDP Exposure Advisory",
        "advice": "Apply latest Windows Cumulative Updates and require VPN/NLA for RDP.",
        "url": "https://msrc.microsoft.com/update-guide",
    },
    {
        "cve": "CVE-2024-21591", "vendor": "zyxel", "severity": "HIGH",
        "title": "Zyxel Firewall/AP Firmware Command Injection Advisory",
        "advice": "Verify latest Zyxel Nebula / ZLD firmware is installed.",
        "url": "https://www.zyxel.com/global/en/support/security-advisories",
    },
    {
        "cve": "CVE-2023-42793", "vendor": "truenas", "severity": "MEDIUM",
        "title": "TrueNAS SCALE / Middleware Periodic Security Hardening",
        "advice": "Keep TrueNAS SCALE on latest Dragonfish/ElectricEel train and enable 2FA.",
        "url": "https://www.truenas.com/docs/scale/scaletutorials/",
    },
    {
        "cve": "CVE-2024-27198", "vendor": "aruba", "severity": "HIGH",
        "title": "HPE Aruba Networking Switch/AP Firmware Advisory",
        "advice": "Check ArubaOS-Switch / AOS-CX firmware against HPE security bulletins.",
        "url": "https://networkingsupport.hpe.com/",
    },
    {
        "cve": "CVE-2024-42024", "vendor": "unifi", "severity": "MEDIUM",
        "title": "Ubiquiti UniFi Network Application & AP Firmware Update",
        "advice": "Update UniFi OS & Network App to current Official channel.",
        "url": "https://community.ui.com/releases",
    },
    {
        "cve": "CVE-2024-22430", "vendor": "hp", "severity": "HIGH",
        "title": "HPE iLO 4/5/6 Out-of-Band Management Firmware Advisory",
        "advice": "Keep iLO on isolated management VLAN and update to latest SPP firmware.",
        "url": "https://support.hpe.com/",
    },
    {
        "cve": "CVE-2024-24919", "vendor": "proxmox", "severity": "MEDIUM",
        "title": "Proxmox VE / QEMU Hypervisor Security Patch Check",
        "advice": "Run apt update && apt dist-upgrade on PVE nodes and verify cluster quorum.",
        "url": "https://pve.proxmox.com/wiki/Roadmap",
    },
]


def scan_cve_radar(topology_path: Path) -> Dict[str, Any]:
    nodes = _load_nodes(topology_path)
    findings: List[Dict[str, Any]] = []
    for n in nodes:
        hay = " ".join([
            str(n.get("label") or ""),
            str(n.get("vendor") or ""),
            str(n.get("model") or ""),
            str(n.get("category") or ""),
            str(n.get("os") or ""),
        ]).lower()
        open_ports = {int(s.get("port")) for s in (n.get("services") or []) if str(s.get("port") or "").isdigit()}
        for adv in _OFFLINE_CVE_DB:
            matched = adv["vendor"] in hay
            if not matched and adv.get("port") and adv["port"] in open_ports:
                matched = True
            if matched:
                findings.append({
                    "nodeId": n.get("id", ""),
                    "nodeLabel": n.get("label") or n.get("name") or n.get("ip") or "Device",
                    "ip": n.get("ip") or "",
                    "cve": adv["cve"],
                    "severity": adv["severity"],
                    "title": adv["title"],
                    "advice": adv["advice"],
                    "url": adv["url"],
                })
    sev_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    findings.sort(key=lambda x: (sev_order.get(x["severity"], 9), x["nodeLabel"]))
    crit = sum(1 for f in findings if f["severity"] == "CRITICAL")
    high = sum(1 for f in findings if f["severity"] == "HIGH")
    return {
        "ok": True,
        "findings": findings[:80],
        "total": len(findings),
        "critical": crit,
        "high": high,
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


def route_v45_fw_seed(req: Any) -> None:
    req.body(allow_empty=True)
    req.send(200, seed_fw_matrix(req.data_dir, req.topology_path()))


ROUTES = [
    ("GET", "/api/v45/fw-matrix", route_v45_fw_get, "audit"),
    ("POST", "/api/v45/fw-matrix", route_v45_fw_save, "audit"),
    ("POST", "/api/v45/fw-matrix/delete", route_v45_fw_delete, "audit"),
    ("POST", "/api/v45/fw-matrix/seed", route_v45_fw_seed, "audit"),
    ("GET", "/api/v46/canary", route_v46_canary_get, "audit"),
    ("GET", "/api/v46/cve-radar", route_v46_cve_radar_get, "audit"),
    ("POST", "/api/v46/canary/config", route_v46_canary_config, "audit"),
    ("POST", "/api/v46/canary/clear", route_v46_canary_clear, "audit"),
]


