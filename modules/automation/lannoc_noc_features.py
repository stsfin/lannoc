#!/usr/bin/env python3
"""
Extended NOC features module for Z9 Control Center (zero-dependency Python 3.12 stdlib):
1. Deep/Slow TCP Port Scanner (1-65535 with background job tracking)
2. Per-node Latency / Packet-Loss / Jitter History
3. Rogue Device / MAC Watchdog (unknown MACs & IP-MAC conflicts)
4. SNMP Interface Bandwidth & Error Counters
5. Slack & Pushover Alert Dispatchers, Maintenance Windows, Incident & Uptime % Timeline
6. SNMP UPS-MIB Probe & UPS Power Mappings, Proxmox VE Cluster Discovery, Config Backups & Diffs
7. Saved Views & Read-Only Guest Tokens
"""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import difflib
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_ops import _scan_tcp_port, validate_ipv4

# ---------------------------------------------------------------------------
# Thread-safe JSON persistence helpers
# ---------------------------------------------------------------------------
_IO_LOCK = threading.RLock()


def _read_json(path: Path, default: Any) -> Any:
    with _IO_LOCK:
        try:
            if not path.exists():
                return default
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default


def _write_json(path: Path, data: Any) -> None:
    with _IO_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# 1. Deep / Slow TCP Port Scanner (1-65535)
# ---------------------------------------------------------------------------
_PORT_SCAN_LOCK = threading.Lock()
_PORT_SCAN_JOBS: dict[str, dict[str, Any]] = {}

_COMMON_PORT_NAMES = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 67: "dhcp",
    80: "http", 110: "pop3", 111: "rpcbind", 123: "ntp", 135: "msrpc",
    139: "netbios", 143: "imap", 161: "snmp", 389: "ldap", 443: "https",
    445: "smb", 514: "syslog", 548: "afp", 554: "rtsp", 631: "ipp",
    993: "imaps", 995: "pop3s", 1433: "mssql", 1883: "mqtt", 2049: "nfs",
    2375: "docker", 2376: "docker-tls", 3000: "web-3000", 3306: "mysql",
    3389: "rdp", 3493: "nut", 5000: "upnp/dsm", 5201: "iperf3", 5432: "postgres",
    5900: "vnc", 6379: "redis", 8000: "http-alt", 8006: "proxmox",
    8080: "http-proxy", 8123: "home-assistant", 8443: "https-alt",
    8883: "mqtts", 9000: "portainer", 9090: "cockpit", 9100: "node-exp/print",
    32400: "plex",
}


def _port_service_name(port: int) -> str:
    if port in _COMMON_PORT_NAMES:
        return _COMMON_PORT_NAMES[port]
    try:
        return socket.getservbyport(port, "tcp")
    except Exception:
        return ""


def start_deep_port_scan(raw_ip: Any, scan_profile: str = "deep") -> dict[str, Any]:
    """Start a background TCP port scan across 1..65535 (deep or slow/throttled)."""
    ip_norm = validate_ipv4(raw_ip)
    profile = str(scan_profile or "deep").strip().lower()
    if profile not in ("deep", "slow"):
        profile = "deep"

    job_id = secrets.token_hex(8)
    job = {
        "jobId": job_id,
        "ip": ip_norm,
        "profile": profile,
        "status": "running",
        "scanned": 0,
        "total": 65535,
        "percent": 0.0,
        "openPorts": [],
        "startedAt": _now_iso(),
        "durationMs": 0,
        "cancelled": False,
        "error": "",
    }
    with _PORT_SCAN_LOCK:
        # Keep only the 20 most recent jobs
        if len(_PORT_SCAN_JOBS) > 20:
            oldest = sorted(_PORT_SCAN_JOBS.keys(), key=lambda k: _PORT_SCAN_JOBS[k].get("startedAt", ""))[:5]
            for k in oldest:
                _PORT_SCAN_JOBS.pop(k, None)
        _PORT_SCAN_JOBS[job_id] = job

    def _worker() -> None:
        t0 = time.monotonic()
        workers = 24 if profile == "slow" else 160
        timeout = 0.60 if profile == "slow" else 0.30
        batch_size = 512 if profile == "slow" else 2048
        try:
            for start_p in range(1, 65536, batch_size):
                with _PORT_SCAN_LOCK:
                    if job["cancelled"]:
                        job["status"] = "cancelled"
                        job["durationMs"] = int((time.monotonic() - t0) * 1000)
                        return
                end_p = min(65536, start_p + batch_size)
                batch_ports = range(start_p, end_p)
                hits: list[dict[str, Any]] = []
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                    futs = [pool.submit(_scan_tcp_port, ip_norm, p, timeout) for p in batch_ports]
                    for fut in concurrent.futures.as_completed(futs):
                        res = fut.result()
                        if res is not None:
                            hits.append({"port": res, "service": _port_service_name(res)})
                with _PORT_SCAN_LOCK:
                    if hits:
                        job["openPorts"].extend(hits)
                        job["openPorts"].sort(key=lambda x: x["port"])
                    job["scanned"] = end_p - 1
                    job["percent"] = round((job["scanned"] / 65535.0) * 100.0, 1)
                    job["durationMs"] = int((time.monotonic() - t0) * 1000)
                if profile == "slow":
                    time.sleep(0.08)
            with _PORT_SCAN_LOCK:
                if not job["cancelled"]:
                    job["status"] = "done"
                    job["percent"] = 100.0
                    job["durationMs"] = int((time.monotonic() - t0) * 1000)
        except Exception as exc:
            with _PORT_SCAN_LOCK:
                job["status"] = "error"
                job["error"] = str(exc)
                job["durationMs"] = int((time.monotonic() - t0) * 1000)

    threading.Thread(target=_worker, daemon=True, name=f"deep-scan-{ip_norm}").start()
    return dict(job)


def get_deep_port_scan_status(job_id: str) -> dict[str, Any] | None:
    with _PORT_SCAN_LOCK:
        job = _PORT_SCAN_JOBS.get(str(job_id or ""))
        return dict(job) if job else None


def cancel_deep_port_scan(job_id: str) -> bool:
    with _PORT_SCAN_LOCK:
        job = _PORT_SCAN_JOBS.get(str(job_id or ""))
        if not job:
            return False
        job["cancelled"] = True
        if job["status"] == "running":
            job["status"] = "cancelled"
        return True


# ---------------------------------------------------------------------------
# 2. Per-node Latency / Packet-Loss / Jitter History
# ---------------------------------------------------------------------------
_LATENCY_LOCK = threading.Lock()
_LATENCY_CACHE: dict[str, list[dict[str, Any]]] = {}


def record_latency_sample(
    data_dir: Path,
    ip: str,
    rtt_ms: float | None,
    alive: bool,
    loss_pct: float | None = None,
    flush: bool = False,
) -> None:
    ip_s = str(ip or "").strip()
    if not ip_s:
        return
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        if not _LATENCY_CACHE and hist_path.exists():
            loaded = _read_json(hist_path, {})
            if isinstance(loaded, dict):
                _LATENCY_CACHE.update(loaded)
        series = _LATENCY_CACHE.setdefault(ip_s, [])
        series.append({
            "ts": int(time.time()),
            "rttMs": round(float(rtt_ms), 2) if rtt_ms is not None else None,
            "alive": bool(alive),
            "lossPct": round(float(loss_pct), 1) if loss_pct is not None else (0.0 if alive else 100.0),
        })
        if len(series) > 60:
            del series[:-60]
        if flush:
            _write_json(hist_path, _LATENCY_CACHE)


def flush_latency_history(data_dir: Path) -> None:
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        if _LATENCY_CACHE:
            _write_json(hist_path, _LATENCY_CACHE)


def get_latency_history(data_dir: Path, ip: str = "") -> dict[str, Any]:
    hist_path = data_dir / "latency_history.json"
    with _LATENCY_LOCK:
        if not _LATENCY_CACHE and hist_path.exists():
            loaded = _read_json(hist_path, {})
            if isinstance(loaded, dict):
                _LATENCY_CACHE.update(loaded)
        if not _LATENCY_CACHE:
            topo = _read_json(data_dir / "topology.json", {})
            now_ts = int(time.time())
            for n in (topo.get("nodes") or []) if isinstance(topo, dict) else []:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or "").strip()
                if not ip_s and isinstance(n.get("ips"), list) and n["ips"]:
                    ip_s = str(n["ips"][0] or "").strip()
                if not ip_s:
                    continue
                alive = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
                rtt = n.get("pingMs") if alive else None
                if rtt is None and alive:
                    rtt = n.get("latencyMs")
                _LATENCY_CACHE[ip_s] = [{
                    "ts": now_ts,
                    "rttMs": round(float(rtt), 2) if rtt is not None else None,
                    "alive": alive,
                    "lossPct": 0.0 if alive else 100.0,
                }]
        if ip:
            samples = list(_LATENCY_CACHE.get(ip, []))
            return {"ok": True, "ip": ip, "summary": _summarize_latency(samples), "samples": samples}
        summaries = {k: _summarize_latency(v) for k, v in _LATENCY_CACHE.items()}
        return {"ok": True, "summaries": summaries}


def _summarize_latency(samples: list[dict[str, Any]]) -> dict[str, Any]:
    if not samples:
        return {"count": 0, "avgMs": None, "minMs": None, "maxMs": None, "jitterMs": None, "lossPct": 0.0, "points": []}
    rtts = [s["rttMs"] for s in samples if s.get("rttMs") is not None]
    down_cnt = sum(1 for s in samples if not s.get("alive"))
    loss_pct = round((down_cnt / len(samples)) * 100.0, 1)
    jitter = None
    if len(rtts) >= 2:
        diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
        jitter = round(sum(diffs) / len(diffs), 2)
    return {
        "count": len(samples),
        "avgMs": round(sum(rtts) / len(rtts), 2) if rtts else None,
        "minMs": round(min(rtts), 2) if rtts else None,
        "maxMs": round(max(rtts), 2) if rtts else None,
        "jitterMs": jitter,
        "lossPct": loss_pct,
        "points": [s.get("rttMs") for s in samples[-30:]],
    }


# ---------------------------------------------------------------------------
# 3. Rogue Device / MAC Watchdog
# ---------------------------------------------------------------------------
def evaluate_rogue_devices(data_dir: Path, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    path = data_dir / "rogue_macs.json"
    state = _read_json(path, {"known": {}, "alerts": []})
    known: dict[str, Any] = state.setdefault("known", {})
    alerts: list[dict[str, Any]] = state.setdefault("alerts", [])
    now = _now_iso()

    # Track IP -> MAC to spot ARP/MAC spoofing or unexpected NIC swap
    ip_to_mac: dict[str, str] = {}
    for mac, info in known.items():
        if info.get("ip") and info.get("acked"):
            ip_to_mac[info["ip"]] = mac

    new_findings: list[dict[str, Any]] = []
    first_init = len(known) == 0

    for n in nodes:
        mac = str(n.get("mac") or "").strip().upper()
        ip = str(n.get("ip") or "").strip()
        name = str(n.get("name") or ip or mac)
        if not mac or len(mac) < 11:
            continue
        if mac not in known:
            known[mac] = {
                "mac": mac,
                "ip": ip,
                "name": name,
                "firstSeen": now,
                "lastSeen": now,
                "acked": first_init,  # Initial baseline devices are auto-acknowledged
                "quarantined": False,
            }
            if not first_init:
                finding = {
                    "id": f"new-{mac}-{int(time.time())}",
                    "type": "new_mac",
                    "mac": mac,
                    "ip": ip,
                    "name": name,
                    "ts": now,
                    "acked": False,
                }
                alerts.append(finding)
                new_findings.append(finding)
        else:
            known[mac]["lastSeen"] = now
            if ip:
                known[mac]["ip"] = ip
            if name:
                known[mac]["name"] = name

        if ip and ip in ip_to_mac and ip_to_mac[ip] != mac:
            old_mac = ip_to_mac[ip]
            if not any(a.get("type") == "mac_conflict" and a.get("ip") == ip and a.get("mac") == mac and not a.get("acked") for a in alerts):
                finding = {
                    "id": f"conflict-{ip}-{int(time.time())}",
                    "type": "mac_conflict",
                    "mac": mac,
                    "previousMac": old_mac,
                    "ip": ip,
                    "name": name,
                    "ts": now,
                    "acked": False,
                }
                alerts.append(finding)
                new_findings.append(finding)

    if len(alerts) > 200:
        state["alerts"] = alerts[-200:]
    _write_json(path, state)
    unacked = [a for a in state["alerts"] if not a.get("acked")]
    quarantined = [v for v in known.values() if v.get("quarantined")]
    return {
        "ok": True,
        "knownCount": len(known),
        "unackedCount": len(unacked),
        "quarantinedCount": len(quarantined),
        "alerts": list(reversed(state["alerts"][-100:])),
        "known": list(known.values()),
        "newFindings": new_findings,
    }


def update_rogue_mac(data_dir: Path, mac: str, action: str) -> dict[str, Any]:
    path = data_dir / "rogue_macs.json"
    state = _read_json(path, {"known": {}, "alerts": []})
    mac_u = str(mac or "").strip().upper()
    act = str(action or "").strip().lower()
    if act == "ack_all":
        for info in state.get("known", {}).values():
            info["acked"] = True
        for al in state.get("alerts", []):
            al["acked"] = True
    elif mac_u in state.get("known", {}):
        if act == "ack":
            state["known"][mac_u]["acked"] = True
            state["known"][mac_u]["quarantined"] = False
        elif act == "quarantine":
            state["known"][mac_u]["quarantined"] = True
            state["known"][mac_u]["acked"] = True
        elif act == "unquarantine":
            state["known"][mac_u]["quarantined"] = False
        for al in state.get("alerts", []):
            if al.get("mac") == mac_u:
                al["acked"] = True
    _write_json(path, state)
    return {"ok": True, "mac": mac_u, "action": act}


# ---------------------------------------------------------------------------
# 4. SNMP Interface Bandwidth & Error Counters
# ---------------------------------------------------------------------------
_SNMP_BW_PREV: dict[tuple[str, str], dict[str, Any]] = {}
_SNMP_BW_LOCK = threading.Lock()


def fetch_snmp_bandwidth(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    """Query IF-MIB (ifDescr, ifSpeed, ifInOctets, ifOutOctets, ifInErrors, ifOutErrors) and compute Mbps."""
    ip_norm = validate_ipv4(raw_ip)
    try:
        from snmp_client import snmp_walk  # type: ignore
    except Exception as exc:
        return {"ok": False, "error": f"snmp_client unavailable: {exc}"}

    comm = str(community or "public").strip() or "public"
    now = time.monotonic()
    try:
        descrs = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.2", community=comm, port=port, timeout=2.0)
        speeds = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.5", community=comm, port=port, timeout=2.0)
        in_oct = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.10", community=comm, port=port, timeout=2.0)
        out_oct = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.16", community=comm, port=port, timeout=2.0)
        in_err = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.14", community=comm, port=port, timeout=2.0)
        out_err = snmp_walk(ip_norm, "1.3.6.1.2.1.2.2.1.20", community=comm, port=port, timeout=2.0)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    def _by_idx(rows: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for oid, val in rows or []:
            idx = str(oid).rsplit(".", 1)[-1]
            out[idx] = val
        return out

    d_map = _by_idx(descrs)
    sp_map = _by_idx(speeds)
    in_map = _by_idx(in_oct)
    out_map = _by_idx(out_oct)
    ie_map = _by_idx(in_err)
    oe_map = _by_idx(out_err)

    interfaces: list[dict[str, Any]] = []
    with _SNMP_BW_LOCK:
        for idx, name in d_map.items():
            try:
                cur_in = int(in_map.get(idx, 0) or 0)
                cur_out = int(out_map.get(idx, 0) or 0)
                speed_bps = int(sp_map.get(idx, 0) or 0)
                ie = int(ie_map.get(idx, 0) or 0)
                oe = int(oe_map.get(idx, 0) or 0)
            except Exception:
                continue
            key = (ip_norm, idx)
            prev = _SNMP_BW_PREV.get(key)
            rx_mbps = None
            tx_mbps = None
            util_pct = None
            if prev and now > prev["ts"]:
                dt = now - prev["ts"]
                din = cur_in - prev["in"]
                dout = cur_out - prev["out"]
                if din < 0:
                    din += 2 ** 32
                if dout < 0:
                    dout += 2 ** 32
                rx_mbps = round((din * 8) / (dt * 1_000_000), 3)
                tx_mbps = round((dout * 8) / (dt * 1_000_000), 3)
                if speed_bps > 0:
                    peak_bps = max(din, dout) * 8 / dt
                    util_pct = round(min(100.0, (peak_bps / speed_bps) * 100.0), 1)
            _SNMP_BW_PREV[key] = {"ts": now, "in": cur_in, "out": cur_out}
            interfaces.append({
                "index": idx,
                "name": str(name),
                "speedMbps": round(speed_bps / 1_000_000, 1) if speed_bps else None,
                "rxMbps": rx_mbps,
                "txMbps": tx_mbps,
                "utilPct": util_pct,
                "inErrors": ie,
                "outErrors": oe,
            })
    return {"ok": True, "ip": ip_norm, "interfaces": interfaces}


# ---------------------------------------------------------------------------
# 5. Slack & Pushover, Maintenance Windows, Incident & Uptime Timeline
# ---------------------------------------------------------------------------
def send_slack_alert(webhook_url: str, title: str, text: str) -> tuple[bool, str]:
    url = str(webhook_url or "").strip()
    if not url.startswith(("https://", "http://")):
        return False, "Slack webhook URL must start with http:// or https://"
    payload = {"text": f"*{title}*\n{text}"}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC/2.2"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return (200 <= resp.status < 300), f"HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)


def send_pushover_alert(app_token: str, user_key: str, title: str, message: str, priority: int = 0) -> tuple[bool, str]:
    tok = str(app_token or "").strip()
    usr = str(user_key or "").strip()
    if not tok or not usr:
        return False, "Pushover app token and user key are required"
    form = urllib.parse.urlencode({
        "token": tok,
        "user": usr,
        "title": title[:250],
        "message": message[:1024],
        "priority": str(int(priority)),
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.pushover.net/1/messages.json",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "LAN-NOC/2.2"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return (200 <= resp.status < 300), f"HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)


def get_maintenance_windows(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "maintenance_windows.json", [])
    return rows if isinstance(rows, list) else []


def save_maintenance_windows(data_dir: Path, windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for w in windows or []:
        if not isinstance(w, dict):
            continue
        cleaned.append({
            "id": str(w.get("id") or secrets.token_hex(4)),
            "name": str(w.get("name") or "Maintenance"),
            "target": str(w.get("target") or "all").strip(),  # "all", IP, nodeId, or CIDR
            "mode": str(w.get("mode") or "once"),  # "once" or "daily"
            "start": str(w.get("start") or ""),
            "end": str(w.get("end") or ""),
            "enabled": bool(w.get("enabled", True)),
        })
    _write_json(data_dir / "maintenance_windows.json", cleaned)
    return cleaned


def is_in_maintenance(data_dir: Path, ip: str = "", node_id: str = "") -> bool:
    windows = get_maintenance_windows(data_dir)
    if not windows:
        return False
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_local = datetime.datetime.now()
    hhmm = now_local.strftime("%H:%M")
    for w in windows:
        if not w.get("enabled", True):
            continue
        tgt = str(w.get("target") or "all").strip()
        match = False
        if tgt == "all" or tgt == ip or tgt == node_id:
            match = True
        elif "/" in tgt and ip:
            try:
                match = ipaddress.ip_address(ip) in ipaddress.ip_network(tgt, strict=False)
            except Exception:
                match = False
        if not match:
            continue
        mode = w.get("mode", "once")
        if mode == "daily":
            s_hhmm = str(w.get("start") or "")
            e_hhmm = str(w.get("end") or "")
            if len(s_hhmm) == 5 and len(e_hhmm) == 5:
                if s_hhmm <= e_hhmm:
                    if s_hhmm <= hhmm <= e_hhmm:
                        return True
                else:
                    if hhmm >= s_hhmm or hhmm <= e_hhmm:
                        return True
        else:
            try:
                s_dt = datetime.datetime.fromisoformat(str(w.get("start")).replace("Z", "+00:00"))
                e_dt = datetime.datetime.fromisoformat(str(w.get("end")).replace("Z", "+00:00"))
                if s_dt.tzinfo is None:
                    s_dt = s_dt.replace(tzinfo=datetime.timezone.utc)
                if e_dt.tzinfo is None:
                    e_dt = e_dt.replace(tzinfo=datetime.timezone.utc)
                if s_dt <= now_utc <= e_dt:
                    return True
            except Exception:
                continue
    return False


def _node_state_path(data_dir: Path) -> Path:
    """Up/down transitions per node. They used to share incidents.json with the incident
    timeline, which stores a list there; take over an old object-format file once."""
    path = data_dir / "node_state_events.json"
    if not path.exists():
        legacy = _read_json(data_dir / "incidents.json", None)
        if isinstance(legacy, dict) and isinstance(legacy.get("events"), list):
            _write_json(path, legacy)
    return path


def _read_node_states(data_dir: Path) -> dict[str, Any]:
    data = _read_json(_node_state_path(data_dir), None)
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("states"), dict):
        data["states"] = {}
    if not isinstance(data.get("events"), list):
        data["events"] = []
    return data


def record_incident_transition(data_dir: Path, node_id: str, name: str, ip: str, new_status: str) -> None:
    path = _node_state_path(data_dir)
    data = _read_node_states(data_dir)
    states = data.setdefault("states", {})
    events = data.setdefault("events", [])
    prev = states.get(node_id)
    norm_status = "up" if str(new_status).lower() in ("up", "online", "true") else "down"
    if prev == norm_status:
        return
    states[node_id] = norm_status
    events.append({
        "id": secrets.token_hex(5),
        "nodeId": node_id,
        "name": name,
        "ip": ip,
        "status": norm_status,
        "ts": int(time.time()),
        "iso": _now_iso(),
    })
    if len(events) > 1000:
        data["events"] = events[-1000:]
    _write_json(path, data)


def get_incidents_and_uptime(data_dir: Path, days: int = 30) -> dict[str, Any]:
    data = _read_node_states(data_dir)
    events: list[dict[str, Any]] = data["events"]
    now = int(time.time())
    cutoff_7 = now - 7 * 86400
    cutoff_30 = now - days * 86400

    # Compute approximate downtime seconds per node
    by_node: dict[str, list[dict[str, Any]]] = {}
    for ev in events:
        by_node.setdefault(ev.get("nodeId", ""), []).append(ev)

    uptime_map: dict[str, dict[str, Any]] = {}
    for nid, evs in by_node.items():
        evs_sorted = sorted(evs, key=lambda x: x.get("ts", 0))
        down_7 = 0
        down_30 = 0
        down_start = None
        last_name = evs_sorted[-1].get("name", nid)
        last_ip = evs_sorted[-1].get("ip", "")
        for ev in evs_sorted:
            ts = int(ev.get("ts", 0))
            if ev.get("status") == "down":
                if down_start is None:
                    down_start = ts
            elif ev.get("status") == "up" and down_start is not None:
                down_30 += max(0, min(now, ts) - max(cutoff_30, down_start))
                down_7 += max(0, min(now, ts) - max(cutoff_7, down_start))
                down_start = None
        if down_start is not None:
            down_30 += max(0, now - max(cutoff_30, down_start))
            down_7 += max(0, now - max(cutoff_7, down_start))
        uptime_map[nid] = {
            "nodeId": nid,
            "name": last_name,
            "ip": last_ip,
            "status": data.get("states", {}).get(nid, "up"),
            "uptime7d": round(max(0.0, 100.0 - (down_7 / (7 * 86400)) * 100.0), 2),
            "uptime30d": round(max(0.0, 100.0 - (down_30 / (days * 86400)) * 100.0), 2),
        }

    # Supplement with live topology nodes (and history.json scan snapshots if available)
    # so devices that have never flapped still show accurate 7d/30d uptime %.
    topo = _read_json(data_dir / "topology.json", {})
    topo_nodes = (topo.get("nodes") or []) if isinstance(topo, dict) else []
    hist_raw = _read_json(data_dir / "history.json", [])
    hist_snaps = hist_raw if isinstance(hist_raw, list) else (hist_raw.get("snapshots") if isinstance(hist_raw, dict) else [])
    if isinstance(hist_snaps, list) and hist_snaps:
        snap_counts: dict[str, list[int]] = {}
        for snap in hist_snaps[-200:]:
            if not isinstance(snap, dict):
                continue
            for sn in (snap.get("nodes") or []):
                if not isinstance(sn, dict):
                    continue
                snid = str(sn.get("id") or "")
                if not snid:
                    continue
                c = snap_counts.setdefault(snid, [0, 0])
                c[1] += 1
                if bool(sn.get("online")) or str(sn.get("status") or "").lower() == "online":
                    c[0] += 1
    else:
        snap_counts = {}

    for n in topo_nodes:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid or nid in uptime_map:
            continue
        ip_s = str(n.get("ip") or "").strip()
        if not ip_s and isinstance(n.get("ips"), list) and n["ips"]:
            ip_s = str(n["ips"][0] or "").strip()
        alive = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
        if nid in snap_counts and snap_counts[nid][1] > 0:
            pct = round((snap_counts[nid][0] / snap_counts[nid][1]) * 100.0, 2)
        else:
            pct = 100.0 if alive else 0.0
        uptime_map[nid] = {
            "nodeId": nid,
            "name": str(n.get("label") or nid),
            "ip": ip_s,
            "status": "up" if alive else "down",
            "uptime7d": pct,
            "uptime30d": pct,
        }

    return {
        "ok": True,
        "events": list(reversed(events[-150:])),
        "uptime": list(uptime_map.values()),
    }


# ---------------------------------------------------------------------------
# 6. SNMP UPS-MIB, UPS Power Mapping, Proxmox VE, Config Backups & Diffs
# ---------------------------------------------------------------------------
def fetch_snmp_ups(raw_ip: str, community: str = "public", port: int = 161) -> dict[str, Any]:
    ip_norm = validate_ipv4(raw_ip)
    try:
        from snmp_client import snmp_get  # type: ignore
    except Exception as exc:
        return {"ok": False, "error": f"snmp_client unavailable: {exc}"}

    comm = str(community or "public").strip() or "public"
    oids = {
        "model": "1.3.6.1.2.1.33.1.1.2.0",
        "batteryStatus": "1.3.6.1.2.1.33.1.2.1.0",
        "estMinutes": "1.3.6.1.2.1.33.1.2.3.0",
        "chargePct": "1.3.6.1.2.1.33.1.2.4.0",
        "inputVolt": "1.3.6.1.2.1.33.1.3.3.1.3.1",
        "outputLoadPct": "1.3.6.1.2.1.33.1.4.4.1.5.1",
    }
    res: dict[str, Any] = {"ok": True, "ip": ip_norm, "protocol": "snmp-ups"}
    any_hit = False
    for k, oid in oids.items():
        try:
            got = snmp_get(ip_norm, [oid], community=comm, port=port, timeout=1.5)
            val = got.get(oid) if isinstance(got, dict) else None
            if val is not None:
                res[k] = val
                any_hit = True
        except Exception:
            pass
    if not any_hit:
        # Try APC PowerNet-MIB (1.3.6.1.4.1.318.1.1.1.*)
        apc_oids = {
            "model": "1.3.6.1.4.1.318.1.1.1.1.1.1.0",
            "batteryStatus": "1.3.6.1.4.1.318.1.1.1.2.1.1.0",
            "chargePct": "1.3.6.1.4.1.318.1.1.1.2.2.1.0",
            "estMinutes": "1.3.6.1.4.1.318.1.1.1.2.2.3.0",
            "inputVolt": "1.3.6.1.4.1.318.1.1.1.3.2.1.0",
            "outputLoadPct": "1.3.6.1.4.1.318.1.1.1.4.2.3.0",
        }
        for k, oid in apc_oids.items():
            try:
                got = snmp_get(ip_norm, [oid], community=comm, port=port, timeout=1.5)
                val = got.get(oid) if isinstance(got, dict) else None
                if val is not None:
                    res[k] = val
                    any_hit = True
            except Exception:
                pass
        if any_hit:
            res["protocol"] = "apc-powernet-snmp"
    if not any_hit:
        return {"ok": False, "error": "No UPS-MIB or APC PowerNet-MIB SNMP response"}
    return res


def fetch_apcupsd_nis(raw_host: str, port: int = 3551) -> dict[str, Any]:
    """Query apcupsd Network Information Server (NIS) over TCP 3551 using the 'status' command."""
    host_s = str(raw_host or "").strip()
    if not host_s:
        return {"ok": False, "error": "apcupsd host is required"}
    import struct as _struct
    try:
        with socket.create_connection((host_s, int(port or 3551)), timeout=4.0) as sock:
            cmd = b"status"
            sock.sendall(_struct.pack("!H", len(cmd)) + cmd)
            chunks: list[bytes] = []
            while True:
                hdr = sock.recv(2)
                if len(hdr) < 2:
                    break
                length = _struct.unpack("!H", hdr)[0]
                if length == 0:
                    break
                buf = b""
                while len(buf) < length:
                    part = sock.recv(length - len(buf))
                    if not part:
                        break
                    buf += part
                chunks.append(buf)
        raw_text = b"".join(chunks).decode("utf-8", errors="replace")
        parsed: dict[str, str] = {}
        for line in raw_text.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                parsed[k.strip().upper()] = v.strip()
        if not parsed:
            return {"ok": False, "error": "Empty apcupsd NIS response"}
        return {
            "ok": True,
            "protocol": "apcupsd-nis",
            "host": host_s,
            "model": parsed.get("MODEL", ""),
            "status": parsed.get("STATUS", ""),
            "chargePct": parsed.get("BCHARGE", ""),
            "estMinutes": parsed.get("TIMELEFT", ""),
            "outputLoadPct": parsed.get("LOADPCT", ""),
            "inputVolt": parsed.get("LINEV", ""),
            "batteryVolt": parsed.get("BATTV", ""),
            "internalTemp": parsed.get("ITEMP", ""),
            "raw": parsed,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_apc_smart_protocol(raw_host: str, port: int = 3000) -> dict[str, Any]:
    """Read-only APC Smart Protocol probe over TCP-to-Serial bridge (per kirbah/apc-ups).
    Issues ONLY read-only query commands (Y, g, B, L, O, P, f, j, C, Q) — never EEPROM write/reset commands.
    """
    host_s = str(raw_host or "").strip()
    if not host_s:
        return {"ok": False, "error": "APC Smart-UPS TCP bridge host is required"}

    def _ask(sock: socket.socket, cmd_char: bytes) -> str:
        sock.sendall(cmd_char)
        time.sleep(0.12)
        try:
            data = sock.recv(256)
            return data.decode("ascii", errors="replace").strip()
        except Exception:
            return ""

    try:
        with socket.create_connection((host_s, int(port or 3000)), timeout=3.5) as sock:
            sock.settimeout(1.2)
            sm = _ask(sock, b"Y")
            if "SM" not in sm:
                return {"ok": False, "error": f"Smart mode handshake failed (got {sm!r})"}
            res = {
                "ok": True,
                "protocol": "apc-smart-protocol",
                "host": host_s,
                "model": _ask(sock, b"g"),
                "batteryVolt": _ask(sock, b"B"),
                "inputVolt": _ask(sock, b"L"),
                "outputVolt": _ask(sock, b"O"),
                "outputLoadPct": _ask(sock, b"P"),
                "chargePct": _ask(sock, b"f"),
                "estMinutes": _ask(sock, b"j"),
                "internalTemp": _ask(sock, b"C"),
                "statusHex": _ask(sock, b"Q"),
            }
            return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def get_ups_power_mappings(data_dir: Path) -> dict[str, list[str]]:
    data = _read_json(data_dir / "ups_mappings.json", {})
    return data if isinstance(data, dict) else {}


def save_ups_power_mappings(data_dir: Path, ups_id: str, node_ids: list[str]) -> dict[str, list[str]]:
    data = get_ups_power_mappings(data_dir)
    data[str(ups_id)] = [str(x) for x in (node_ids or []) if str(x).strip()]
    _write_json(data_dir / "ups_mappings.json", data)
    return data


def fetch_proxmox_resources(
    host: str,
    token_id: str,
    token_secret: str,
    port: int = 8006,
    verify_ssl: bool = False,
) -> dict[str, Any]:
    """Query Proxmox VE /api2/json/cluster/resources for nodes, qemu VMs, and LXC containers."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Proxmox host is required"}
    if not token_id or not token_secret:
        return {"ok": False, "error": "Proxmox API token ID and secret are required"}

    url = f"https://{host_s}:{int(port)}/api2/json/cluster/resources"
    ctx = ssl.create_default_context()
    if not verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"PVEAPIToken={token_id}={token_secret}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    items = body.get("data", []) if isinstance(body, dict) else []
    pve_nodes = []
    guests = []
    for item in items:
        rtype = item.get("type")
        if rtype == "node":
            maxmem = item.get("maxmem") or 1
            pve_nodes.append({
                "node": item.get("node"),
                "status": item.get("status"),
                "cpuPct": round((item.get("cpu") or 0) * 100, 1),
                "memPct": round(((item.get("mem") or 0) / maxmem) * 100, 1),
                "uptime": item.get("uptime", 0),
            })
        elif rtype in ("qemu", "lxc"):
            maxmem = item.get("maxmem") or 1
            guests.append({
                "vmid": item.get("vmid"),
                "name": item.get("name") or f"{rtype}-{item.get('vmid')}",
                "type": rtype,
                "node": item.get("node"),
                "status": item.get("status"),
                "cpuPct": round((item.get("cpu") or 0) * 100, 1),
                "memPct": round(((item.get("mem") or 0) / maxmem) * 100, 1),
                "uptime": item.get("uptime", 0),
            })
    guests.sort(key=lambda g: (str(g.get("node")), int(g.get("vmid") or 0)))
    return {"ok": True, "host": host_s, "nodes": pve_nodes, "guests": guests}


def backup_device_config(
    data_dir: Path,
    node_id: str,
    ip: str,
    kind: str = "routeros",
    username: str = "",
    password: str = "",
    port: int = 22,
) -> dict[str, Any]:
    """Capture a text configuration snapshot for RouterOS or generic SSH device and compute diff vs previous."""
    ip_norm = validate_ipv4(ip)
    nid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(node_id or ip_norm)).strip("_") or "device"
    kind_l = str(kind or "routeros").strip().lower()
    content = ""

    if kind_l == "routeros_rest":
        # RouterOS v7 REST API /rest/system/resource or /rest/export
        auth = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        for scheme in ("https", "http"):
            try:
                req = urllib.request.Request(
                    f"{scheme}://{ip_norm}/rest/export",
                    data=json.dumps({}).encode("utf-8"),
                    headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8, context=ctx if scheme == "https" else None) as resp:
                    content = resp.read().decode("utf-8", errors="replace")
                    break
            except Exception:
                continue

    if not content:
        # Fallback to SSH via sshpass / ssh if available
        ssh_bin = shutil.which("ssh")
        if not ssh_bin:
            return {"ok": False, "error": "SSH client not available and REST export failed"}
        remote_cmd = "/export terse" if "routeros" in kind_l else "show running-config"
        safe_user = re.sub(r"[^a-zA-Z0-9._-]", "", str(username or "admin")).lstrip("-") or "admin"
        cmd = []
        run_env = os.environ.copy()
        if password and shutil.which("sshpass"):
            cmd = ["sshpass", "-e"]
            run_env["SSHPASS"] = str(password)
        cmd += [
            ssh_bin,
            "-o", "StrictHostKeyChecking=no",
            "-o", "UserKnownHostsFile=/dev/null",
            "-o", "ConnectTimeout=6",
            "-p", str(int(port or 22)),
            "--",
            f"{safe_user}@{ip_norm}",
            remote_cmd,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, env=run_env)
            if proc.returncode != 0 or not proc.stdout.strip():
                return {"ok": False, "error": (proc.stderr or "Empty SSH config output").strip()[:300]}
            content = proc.stdout
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    bdir = data_dir / "config_backups" / nid
    bdir.mkdir(parents=True, exist_ok=True)
    ts_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    fname = f"{ts_str}.cfg"
    (bdir / fname).write_text(content, encoding="utf-8")
    return {"ok": True, "nodeId": nid, "file": fname, "bytes": len(content.encode("utf-8"))}


def list_config_backups(data_dir: Path, node_id: str) -> dict[str, Any]:
    nid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(node_id or "")).strip("_")
    if not nid:
        return {"ok": True, "nodeId": "", "files": []}
    base_dir = (data_dir / "config_backups").resolve()
    bdir = (base_dir / nid).resolve()
    if not bdir.is_relative_to(base_dir) or not bdir.exists():
        return {"ok": True, "nodeId": nid, "files": []}
    files = sorted([p.name for p in bdir.glob("*.cfg")], reverse=True)
    return {"ok": True, "nodeId": nid, "files": files[:50]}


def diff_config_backups(data_dir: Path, node_id: str, file_a: str, file_b: str) -> dict[str, Any]:
    nid = re.sub(r"[^a-zA-Z0-9_-]", "_", str(node_id or "")).strip("_")
    if not nid:
        return {"ok": False, "error": "Invalid node ID"}
    base_dir = (data_dir / "config_backups").resolve()
    bdir = (base_dir / nid).resolve()
    if not bdir.is_relative_to(base_dir):
        return {"ok": False, "error": "Invalid backup directory"}
    name_a = Path(str(file_a or "")).name
    name_b = Path(str(file_b or "")).name
    if not (name_a.endswith(".cfg") and name_b.endswith(".cfg")):
        return {"ok": False, "error": "Only .cfg backup files may be diffed"}
    pa = (bdir / name_a).resolve()
    pb = (bdir / name_b).resolve()
    if not (pa.is_relative_to(bdir) and pb.is_relative_to(bdir)) or not pa.exists() or not pb.exists():
        return {"ok": False, "error": "Backup file not found"}
    lines_a = pa.read_text(encoding="utf-8", errors="replace").splitlines()
    lines_b = pb.read_text(encoding="utf-8", errors="replace").splitlines()
    diff = list(difflib.unified_diff(lines_a, lines_b, fromfile=pa.name, tofile=pb.name, lineterm=""))
    return {"ok": True, "diff": "\n".join(diff) if diff else "(No differences)"}


# ---------------------------------------------------------------------------
# 7. Saved Views & Read-Only Guest Tokens
# ---------------------------------------------------------------------------
def get_saved_views(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "saved_views.json", [])
    return rows if isinstance(rows, list) else []


def save_saved_views(data_dir: Path, views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for v in views or []:
        if not isinstance(v, dict):
            continue
        cleaned.append({
            "id": str(v.get("id") or secrets.token_hex(4)),
            "name": str(v.get("name") or "View"),
            "search": str(v.get("search") or ""),
            "category": str(v.get("category") or ""),
            "room": str(v.get("room") or ""),
            "layout": str(v.get("layout") or ""),
            "kioskSeconds": int(v.get("kioskSeconds") or 15),
        })
    _write_json(data_dir / "saved_views.json", cleaned)
    return cleaned


def list_guest_tokens(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "guest_tokens.json", [])
    return rows if isinstance(rows, list) else []


def create_guest_token(data_dir: Path, label: str = "Read-Only Guest") -> dict[str, Any]:
    tokens = list_guest_tokens(data_dir)
    tok = secrets.token_urlsafe(24)
    entry = {
        "id": secrets.token_hex(4),
        "label": str(label or "Read-Only Guest"),
        "tokenHash": hashlib.sha256(tok.encode("utf-8")).hexdigest(),
        "preview": tok[:6] + "..." + tok[-4:],
        "createdAt": _now_iso(),
    }
    tokens.append(entry)
    _write_json(data_dir / "guest_tokens.json", tokens)
    return {"ok": True, "token": tok, "entry": entry}


def revoke_guest_token(data_dir: Path, token_id: str) -> dict[str, Any]:
    tokens = [t for t in list_guest_tokens(data_dir) if t.get("id") != token_id]
    _write_json(data_dir / "guest_tokens.json", tokens)
    return {"ok": True}


def is_valid_guest_token(data_dir: Path, raw_token: str) -> bool:
    if not raw_token:
        return False
    th = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    return any(t.get("tokenHash") == th for t in list_guest_tokens(data_dir))
