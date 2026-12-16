"""LAN NOC v4.6 — Phase 5 Detection, Fleet & Multi-Site Intelligence (Pure Python Stdlib)

1. Canary / Honeypot Port Trap (Intrusion Tripwire — real TCP decoy listeners)
2. Firmware & CVE Vulnerability Radar (Offline NVD / Model Matcher)
3. Multi-Site Hub-and-Spoke Federation ("NOC of NOCs")
4. RTSP / ONVIF Camera & NVR Live Thumbnail Wall (+ Snapshot Proxy)
5. SMART Disk, NVMe Wear & RAID Array Health Tracker
6. Live "Who's Hogging the Internet?" Bandwidth Blame-O-Meter
7. Interactive IPv6 Prefix & SLAAC Visualizer
8. Change-Request / Maintenance Ticket Log (Lightweight ITIL)
9. Latency & Game-Server / Cloud-Region Live Ping Matrix
10. Interactive PoE Budget & Switch Thermal "What-If" Planner
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import socket
import ssl
import threading
import time
import urllib.request
import uuid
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
    s = str(val or "").strip()
    if s.startswith("${ENV:") and s.endswith("}"):
        return os.environ.get(s[6:-1].strip(), "")
    return s


def _load_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []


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


# =============================================================================
# 3. Multi-Site Hub-and-Spoke Federation ("NOC of NOCs")
# =============================================================================

def _fed_file(data_dir: Path) -> Path:
    return data_dir / "v46_federation.json"


def list_fed_sites(data_dir: Path) -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    if not isinstance(sites, list):
        sites = []
    redacted = []
    for s in sites:
        item = dict(s)
        item["hasApiKey"] = bool(str(item.get("apiKey") or "").strip())
        item["apiKey"] = ""
        redacted.append(item)
    return {"ok": True, "sites": redacted}


def save_fed_site(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip().rstrip("/")
    if not name or not url:
        return {"ok": False, "error": "Site name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    sites = _read_json(_fed_file(data_dir), [])
    if not isinstance(sites, list):
        sites = []
    sid = str(payload.get("id") or "").strip() or f"site-{uuid.uuid4().hex[:8]}"
    prev = next((s for s in sites if s.get("id") == sid), {})
    entry = {
        "id": sid,
        "name": name[:60],
        "url": url[:240],
        "apiKey": str(payload.get("apiKey") or prev.get("apiKey") or "").strip(),
        "online": prev.get("online"),
        "version": prev.get("version", ""),
        "devicesTotal": prev.get("devicesTotal", 0),
        "devicesOffline": prev.get("devicesOffline", 0),
        "latencyMs": prev.get("latencyMs"),
        "lastPoll": prev.get("lastPoll", ""),
        "lastError": prev.get("lastError", ""),
    }
    sites = [s for s in sites if s.get("id") != sid]
    sites.append(entry)
    _write_json(_fed_file(data_dir), sites)
    return list_fed_sites(data_dir)


def delete_fed_site(data_dir: Path, site_id: str) -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    sites = [s for s in (sites if isinstance(sites, list) else []) if s.get("id") != site_id]
    _write_json(_fed_file(data_dir), sites)
    return list_fed_sites(data_dir)


def poll_fed_sites(data_dir: Path) -> Dict[str, Any]:
    sites = _read_json(_fed_file(data_dir), [])
    if not isinstance(sites, list):
        sites = []
    now = _now_iso()
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    for s in sites:
        t0 = time.monotonic()
        headers = {"Accept": "application/json", "User-Agent": "LAN-NOC-Federation/4.6"}
        key = _resolve_secret(s.get("apiKey", ""))
        if key:
            headers["X-LanMap-Token"] = key
            headers["Authorization"] = f"Bearer {key}"
        try:
            req = urllib.request.Request(f"{s['url']}/api/ping", headers=headers)
            with urllib.request.urlopen(req, timeout=5, context=ctx if s["url"].startswith("https://") else None) as r:
                ping_data = json.loads(r.read().decode("utf-8", "ignore"))
            s["online"] = True
            s["version"] = str(ping_data.get("version") or "")
            s["latencyMs"] = int((time.monotonic() - t0) * 1000)
            s["lastError"] = ""
            try:
                treq = urllib.request.Request(f"{s['url']}/api/topology", headers=headers)
                with urllib.request.urlopen(treq, timeout=6, context=ctx if s["url"].startswith("https://") else None) as tr:
                    td = json.loads(tr.read().decode("utf-8", "ignore"))
                nodes = td.get("nodes", []) if isinstance(td, dict) else []
                s["devicesTotal"] = len(nodes)
                s["devicesOffline"] = sum(1 for n in nodes if n.get("online") is False)
            except Exception:
                pass
        except Exception as exc:
            s["online"] = False
            s["latencyMs"] = int((time.monotonic() - t0) * 1000)
            s["lastError"] = str(exc)[:120]
        s["lastPoll"] = now
    _write_json(_fed_file(data_dir), sites)
    return list_fed_sites(data_dir)


# =============================================================================
# 4. RTSP / ONVIF Camera & NVR Live Thumbnail Wall
# =============================================================================

def _cam_file(data_dir: Path) -> Path:
    return data_dir / "v46_cameras.json"


def list_cameras(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    nodes = _load_nodes(topology_path)
    by_ip = {str(n.get("ip") or ""): n for n in nodes}
    enriched = []
    for c in cams:
        item = dict(c)
        nd = by_ip.get(str(item.get("ip") or ""))
        if nd:
            item["online"] = nd.get("online", True)
            item["nodeId"] = nd.get("id", "")
        enriched.append(item)
    return {"ok": True, "cameras": enriched}


def save_camera(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Camera name is required"}
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    cid = str(payload.get("id") or "").strip() or f"cam-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": cid,
        "name": name[:60],
        "ip": str(payload.get("ip") or "").strip(),
        "rtspUrl": str(payload.get("rtspUrl") or "").strip()[:240],
        "snapshotUrl": str(payload.get("snapshotUrl") or "").strip()[:240],
        "nvr": str(payload.get("nvr") or "").strip()[:60],
    }
    cams = [c for c in cams if c.get("id") != cid]
    cams.append(entry)
    _write_json(_cam_file(data_dir), cams)
    return {"ok": True, "camera": entry}


def delete_camera(data_dir: Path, cam_id: str) -> Dict[str, Any]:
    cams = _read_json(_cam_file(data_dir), [])
    cams = [c for c in (cams if isinstance(cams, list) else []) if c.get("id") != cam_id]
    _write_json(_cam_file(data_dir), cams)
    return {"ok": True}


def auto_discover_cameras(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    nodes = _load_nodes(topology_path)
    cams = _read_json(_cam_file(data_dir), [])
    if not isinstance(cams, list):
        cams = []
    seen_ips = {str(c.get("ip") or "") for c in cams}
    added = 0
    for n in nodes:
        ip = str(n.get("ip") or "").strip()
        if not ip or ip in seen_ips:
            continue
        hay = f"{n.get('label', '')} {n.get('category', '')} {n.get('vendor', '')}".lower()
        ports = {int(s.get("port")) for s in (n.get("services") or []) if str(s.get("port") or "").isdigit()}
        if 554 in ports or 8554 in ports or any(k in hay for k in ("camera", "reolink", "hikvision", "dahua", "frigate", "nvr", "unifi protect", "tapo")):
            cams.append({
                "id": f"cam-{uuid.uuid4().hex[:8]}",
                "name": n.get("label") or n.get("name") or ip,
                "ip": ip,
                "rtspUrl": f"rtsp://{ip}:554/",
                "snapshotUrl": "",
                "nvr": "Auto-Discovered",
            })
            seen_ips.add(ip)
            added += 1
    _write_json(_cam_file(data_dir), cams)
    res = list_cameras(data_dir, topology_path)
    res["added"] = added
    return res


def fetch_camera_snapshot(data_dir: Path, cam_id: str) -> tuple[Optional[bytes], str]:
    cams = _read_json(_cam_file(data_dir), [])
    cam = next((c for c in (cams if isinstance(cams, list) else []) if c.get("id") == cam_id), None)
    if not cam or not cam.get("snapshotUrl"):
        return None, "image/jpeg"
    url = str(cam["snapshotUrl"]).strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        return None, "image/jpeg"
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={"User-Agent": "LAN-NOC-Camera/4.6"})
        with urllib.request.urlopen(req, timeout=5, context=ctx if url.startswith("https://") else None) as r:
            ctype = r.headers.get("Content-Type", "image/jpeg")
            return r.read(2 * 1024 * 1024), ctype
    except Exception:
        return None, "image/jpeg"


# =============================================================================
# 5. SMART Disk, NVMe Wear & RAID Array Health Tracker
# =============================================================================

def _smart_file(data_dir: Path) -> Path:
    return data_dir / "v46_smart_disks.json"


def list_smart_disks(data_dir: Path) -> Dict[str, Any]:
    disks = _read_json(_smart_file(data_dir), [])
    if not isinstance(disks, list):
        disks = []
    warnings = 0
    for d in disks:
        wear = int(d.get("wearPct") or 0)
        realloc = int(d.get("reallocated") or 0)
        temp = int(d.get("tempC") or 0)
        warn = wear >= 80 or realloc > 0 or temp >= 55 or str(d.get("raidStatus") or "").lower() in ("degraded", "failed")
        d["warning"] = warn
        if warn:
            warnings += 1
    return {"ok": True, "disks": disks, "total": len(disks), "warnings": warnings}


def save_smart_disk(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    host = str(payload.get("host") or "").strip()
    dev = str(payload.get("device") or "/dev/nvme0n1").strip()
    if not host:
        return {"ok": False, "error": "Host name or IP is required"}
    disks = _read_json(_smart_file(data_dir), [])
    if not isinstance(disks, list):
        disks = []
    did = str(payload.get("id") or "").strip() or f"dsk-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": did,
        "host": host[:60],
        "device": dev[:40],
        "model": str(payload.get("model") or "").strip()[:60],
        "tempC": int(payload.get("tempC") or 36),
        "powerOnHours": int(payload.get("powerOnHours") or 0),
        "reallocated": int(payload.get("reallocated") or 0),
        "wearPct": max(0, min(100, int(payload.get("wearPct") or 0))),
        "raidStatus": str(payload.get("raidStatus") or "ONLINE").strip()[:24],
        "updatedAt": _now_iso(),
    }
    disks = [d for d in disks if d.get("id") != did]
    disks.append(entry)
    _write_json(_smart_file(data_dir), disks)
    return list_smart_disks(data_dir)


def delete_smart_disk(data_dir: Path, disk_id: str) -> Dict[str, Any]:
    disks = _read_json(_smart_file(data_dir), [])
    disks = [d for d in (disks if isinstance(disks, list) else []) if d.get("id") != disk_id]
    _write_json(_smart_file(data_dir), disks)
    return list_smart_disks(data_dir)


# =============================================================================
# 6. Live "Who's Hogging the Internet?" Bandwidth Blame-O-Meter
# =============================================================================

def get_blame_meter(topology_path: Path, netflow_obj: Any = None) -> Dict[str, Any]:
    nodes = _load_nodes(topology_path)
    by_ip = {str(n.get("ip") or ""): n for n in nodes}
    consumers: List[Dict[str, Any]] = []

    # 1. Pull NetFlow talkers if collector has live traffic
    if netflow_obj is not None and hasattr(netflow_obj, "get_summary"):
        try:
            nf = netflow_obj.get_summary()
            for row in (nf.get("topTalkers") or nf.get("talkers") or [])[:15]:
                ip = str(row.get("ip") or row.get("src") or "")
                b = int(row.get("bytes") or 0)
                nd = by_ip.get(ip)
                consumers.append({
                    "ip": ip,
                    "label": (nd.get("label") or nd.get("name") or ip) if nd else ip,
                    "nodeId": nd.get("id", "") if nd else "",
                    "bytes": b,
                    "mbps": round(b * 8 / 60_000_000, 2),
                    "source": "NetFlow",
                })
        except Exception:
            pass

    # 2. Fall back / enrich with router/client live rx/tx telemetry on topology nodes
    if not consumers:
        for n in nodes:
            rx = float(n.get("rxMbps") or n.get("rxRate") or 0)
            tx = float(n.get("txMbps") or n.get("txRate") or 0)
            tot = round(rx + tx, 2)
            if tot > 0:
                consumers.append({
                    "ip": n.get("ip") or "",
                    "label": n.get("label") or n.get("name") or n.get("ip") or "Host",
                    "nodeId": n.get("id", ""),
                    "bytes": int(tot * 125_000),
                    "mbps": tot,
                    "source": "Router Telemetry",
                })
        consumers.sort(key=lambda x: x["mbps"], reverse=True)

    max_val = max((c["mbps"] for c in consumers), default=1) or 1
    for c in consumers:
        c["sharePct"] = min(100, int(round((c["mbps"] / max_val) * 100)))

    return {
        "ok": True,
        "consumers": consumers[:12],
        "totalMbps": round(sum(c["mbps"] for c in consumers), 2),
        "updatedAt": _now_iso(),
    }


# =============================================================================
# 7. Interactive IPv6 Prefix & SLAAC Visualizer
# =============================================================================

def _ipv6_file(data_dir: Path) -> Path:
    return data_dir / "v46_ipv6.json"


def get_ipv6_visualizer(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    cfg = _read_json(_ipv6_file(data_dir), {
        "ispPrefix": "",
        "prevPrefix": "",
        "allocations": [],
    })
    nodes = _load_nodes(topology_path)
    hosts: List[Dict[str, Any]] = []
    for n in nodes:
        v6 = str(n.get("ipv6") or "").strip()
        if not v6:
            continue
        mode = "Link-Local" if v6.lower().startswith("fe80:") else ("SLAAC (EUI-64)" if "ff:fe" in v6.lower() else "SLAAC / DHCPv6")
        hosts.append({
            "nodeId": n.get("id", ""),
            "label": n.get("label") or n.get("name") or n.get("ip") or v6,
            "ipv6": v6,
            "vlan": n.get("vlan") or "",
            "mode": mode,
        })
    rotated = bool(cfg.get("prevPrefix") and cfg.get("ispPrefix") and cfg["prevPrefix"] != cfg["ispPrefix"])
    return {
        "ok": True,
        "ispPrefix": cfg.get("ispPrefix", ""),
        "prevPrefix": cfg.get("prevPrefix", ""),
        "prefixRotated": rotated,
        "allocations": cfg.get("allocations", []),
        "hosts": hosts,
        "hostCount": len(hosts),
    }


def save_ipv6_config(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = _read_json(_ipv6_file(data_dir), {"ispPrefix": "", "prevPrefix": "", "allocations": []})
    new_pref = str(payload.get("ispPrefix") or cur.get("ispPrefix") or "").strip()
    if cur.get("ispPrefix") and new_pref and new_pref != cur["ispPrefix"]:
        cur["prevPrefix"] = cur["ispPrefix"]
    cur["ispPrefix"] = new_pref
    if payload.get("addAllocation"):
        al = payload["addAllocation"]
        allocs = list(cur.get("allocations") or [])
        allocs.append({
            "id": f"v6-{uuid.uuid4().hex[:8]}",
            "vlan": str(al.get("vlan") or "LAN").strip()[:40],
            "subnet": str(al.get("subnet") or "").strip()[:64],
            "mode": str(al.get("mode") or "SLAAC + RDNSS").strip()[:32],
        })
        cur["allocations"] = allocs
    if payload.get("deleteAllocationId"):
        cur["allocations"] = [a for a in (cur.get("allocations") or []) if a.get("id") != payload["deleteAllocationId"]]
    _write_json(_ipv6_file(data_dir), cur)
    return get_ipv6_visualizer(data_dir, topology_path)


# =============================================================================
# 8. Change-Request / Maintenance Ticket Log (Lightweight ITIL)
# =============================================================================

def _changes_file(data_dir: Path) -> Path:
    return data_dir / "v46_changes.json"


def list_change_requests(data_dir: Path) -> Dict[str, Any]:
    items = _read_json(_changes_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    return {"ok": True, "changes": items[:100]}


def save_change_request(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Change title is required"}
    items = _read_json(_changes_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    nodes = _load_nodes(topology_path)
    topo_hash = hashlib.sha256(json.dumps(nodes, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    cid = str(payload.get("id") or "").strip() or f"CHG-{uuid.uuid4().hex[:6].upper()}"
    entry = {
        "id": cid,
        "title": title[:120],
        "device": str(payload.get("device") or "").strip()[:60],
        "category": str(payload.get("category") or "Firmware").strip()[:32],
        "status": str(payload.get("status") or "Completed").strip()[:24],
        "note": str(payload.get("note") or "").strip()[:240],
        "snapshotNodes": len(nodes),
        "snapshotHash": topo_hash,
        "ts": _now_iso(),
    }
    items = [c for c in items if c.get("id") != cid]
    items.insert(0, entry)
    _write_json(_changes_file(data_dir), items[:200])
    return list_change_requests(data_dir)


def delete_change_request(data_dir: Path, chg_id: str) -> Dict[str, Any]:
    items = _read_json(_changes_file(data_dir), [])
    items = [c for c in (items if isinstance(items, list) else []) if c.get("id") != chg_id]
    _write_json(_changes_file(data_dir), items)
    return list_change_requests(data_dir)


# =============================================================================
# 9. Latency & Game-Server / Cloud-Region Live Ping Matrix
# =============================================================================

def _ping_matrix_file(data_dir: Path) -> Path:
    return data_dir / "v46_ping_matrix.json"


_DEFAULT_PING_TARGETS = [
    {"id": "pm-cf", "name": "Cloudflare DNS", "host": "1.1.1.1", "port": 443, "region": "Edge"},
    {"id": "pm-gg", "name": "Google DNS", "host": "8.8.8.8", "port": 443, "region": "Global"},
    {"id": "pm-q9", "name": "Quad9 DNS", "host": "9.9.9.9", "port": 443, "region": "Anycast"},
    {"id": "pm-aws", "name": "AWS eu-north-1", "host": "ec2.eu-north-1.amazonaws.com", "port": 443, "region": "Stockholm"},
    {"id": "pm-steam", "name": "Steam EU", "host": "store.steampowered.com", "port": 443, "region": "Gaming"},
]


def list_ping_matrix(data_dir: Path) -> Dict[str, Any]:
    targets = _read_json(_ping_matrix_file(data_dir), None)
    if not isinstance(targets, list):
        targets = list(_DEFAULT_PING_TARGETS)
        _write_json(_ping_matrix_file(data_dir), targets)
    return {"ok": True, "targets": targets}


def save_ping_target(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    host = str(payload.get("host") or "").strip()
    if not name or not host:
        return {"ok": False, "error": "Target name and host are required"}
    targets = list_ping_matrix(data_dir)["targets"]
    tid = str(payload.get("id") or "").strip() or f"pm-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": tid,
        "name": name[:48],
        "host": host[:120],
        "port": int(payload.get("port") or 443),
        "region": str(payload.get("region") or "Custom").strip()[:32],
    }
    targets = [t for t in targets if t.get("id") != tid]
    targets.append(entry)
    _write_json(_ping_matrix_file(data_dir), targets)
    return list_ping_matrix(data_dir)


def delete_ping_target(data_dir: Path, tid: str) -> Dict[str, Any]:
    targets = list_ping_matrix(data_dir)["targets"]
    targets = [t for t in targets if t.get("id") != tid]
    _write_json(_ping_matrix_file(data_dir), targets)
    return list_ping_matrix(data_dir)


def run_ping_matrix(data_dir: Path) -> Dict[str, Any]:
    targets = list_ping_matrix(data_dir)["targets"]
    now = _now_iso()
    for tg in targets:
        samples: List[float] = []
        fails = 0
        for _ in range(3):
            t0 = time.monotonic()
            try:
                with socket.create_connection((tg["host"], int(tg.get("port") or 443)), timeout=2.0):
                    samples.append(round((time.monotonic() - t0) * 1000, 1))
            except Exception:
                fails += 1
        if samples:
            avg_ms = round(sum(samples) / len(samples), 1)
            jitter = round(max(samples) - min(samples), 1) if len(samples) > 1 else 0.0
            tg["avgMs"] = avg_ms
            tg["minMs"] = min(samples)
            tg["maxMs"] = max(samples)
            tg["jitterMs"] = jitter
            tg["lossPct"] = int(round((fails / 3) * 100))
        else:
            tg["avgMs"] = None
            tg["jitterMs"] = None
            tg["lossPct"] = 100
        tg["lastCheck"] = now
    _write_json(_ping_matrix_file(data_dir), targets)
    return {"ok": True, "targets": targets, "checkedAt": now}


# =============================================================================
# 10. Interactive PoE Budget & Switch Thermal "What-If" Planner
# =============================================================================

def _poe_file(data_dir: Path) -> Path:
    return data_dir / "v46_poe_planner.json"


_POE_CLASS_WATTS = {"802.3af": 15.4, "802.3at": 30.0, "802.3bt-60": 60.0, "802.3bt-90": 90.0}


def get_poe_planner(data_dir: Path) -> Dict[str, Any]:
    switches = _read_json(_poe_file(data_dir), [])
    if not isinstance(switches, list):
        switches = []
    enriched = []
    for sw in switches:
        item = dict(sw)
        budget = float(item.get("budgetWatts") or 120.0)
        devs = item.get("devices") or []
        used = round(sum(float(d.get("watts") or 0) for d in devs), 1)
        pct = round((used / budget) * 100, 1) if budget > 0 else 0.0
        base_temp = float(item.get("ambientTempC") or 34.0)
        proj_temp = round(base_temp + (pct * 0.28), 1)
        max_temp = float(item.get("maxTempC") or 65.0)
        item["usedWatts"] = used
        item["remainingWatts"] = round(budget - used, 1)
        item["utilizationPct"] = pct
        item["projectedTempC"] = proj_temp
        item["warning"] = pct >= 80.0 or proj_temp >= max_temp
        enriched.append(item)
    return {"ok": True, "switches": enriched}


def save_poe_switch(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    switches = _read_json(_poe_file(data_dir), [])
    if not isinstance(switches, list):
        switches = []
    action = str(payload.get("action") or "save_switch")
    if action == "add_device":
        sw_id = str(payload.get("switchId") or "")
        for sw in switches:
            if sw.get("id") == sw_id:
                devs = list(sw.get("devices") or [])
                cls = str(payload.get("poeClass") or "802.3at")
                watts = float(payload.get("watts") or _POE_CLASS_WATTS.get(cls, 15.4))
                devs.append({
                    "id": f"pd-{uuid.uuid4().hex[:6]}",
                    "name": str(payload.get("name") or "PoE Device")[:48],
                    "poeClass": cls,
                    "watts": watts,
                })
                sw["devices"] = devs
                break
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)
    if action == "del_device":
        sw_id = str(payload.get("switchId") or "")
        dev_id = str(payload.get("deviceId") or "")
        for sw in switches:
            if sw.get("id") == sw_id:
                sw["devices"] = [d for d in (sw.get("devices") or []) if d.get("id") != dev_id]
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)
    if action == "del_switch":
        sw_id = str(payload.get("switchId") or "")
        switches = [s for s in switches if s.get("id") != sw_id]
        _write_json(_poe_file(data_dir), switches)
        return get_poe_planner(data_dir)

    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Switch name is required"}
    sid = str(payload.get("id") or "").strip() or f"psw-{uuid.uuid4().hex[:8]}"
    prev = next((s for s in switches if s.get("id") == sid), {})
    entry = {
        "id": sid,
        "name": name[:60],
        "budgetWatts": float(payload.get("budgetWatts") or 120.0),
        "ambientTempC": float(payload.get("ambientTempC") or 34.0),
        "maxTempC": float(payload.get("maxTempC") or 65.0),
        "devices": prev.get("devices", []),
    }
    switches = [s for s in switches if s.get("id") != sid]
    switches.append(entry)
    _write_json(_poe_file(data_dir), switches)
    return get_poe_planner(data_dir)
