"""SSL/TLS Watchtower, ARP/DHCP Guard, Docker port map, Time-Travel diff, Visual Path Tracer, Discovery Inbox, and Runbooks.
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

# ── 1. SSL/TLS Certificate & Domain Watchtower ───────────────────────────────

def _inspect_tls(host: str, port: int = 443, timeout: float = 3.5) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert(binary_form=False) or {}
                if not cert:
                    # Retry with CERT_REQUIRED to get parsed dict when valid CA
                    ctx2 = ssl.create_default_context()
                    with socket.create_connection((host, port), timeout=timeout) as s2:
                        with ctx2.wrap_socket(s2, server_hostname=host) as ss2:
                            cert = ss2.getpeercert() or {}
                not_after = cert.get("notAfter") or ""
                days_left = None
                if not_after:
                    try:
                        exp = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z")
                        days_left = (exp - datetime.datetime.utcnow()).days
                    except Exception:
                        pass
                issuer = ""
                for rdn in cert.get("issuer") or ():
                    for k, v in rdn:
                        if k in ("organizationName", "commonName"):
                            issuer = str(v)
                status = "ok"
                if days_left is not None:
                    if days_left <= 7:
                        status = "critical"
                    elif days_left <= 14:
                        status = "warn"
                return {
                    "host": host, "port": port, "ok": True,
                    "issuer": issuer or "Self-Signed / Unknown",
                    "notAfter": not_after, "daysLeft": days_left, "status": status,
                }
    except Exception as exc:
        return {"host": host, "port": port, "ok": False, "status": "err", "error": str(exc)[:100]}


def list_ssl_watch_targets(saved: dict[str, Any]) -> list[str]:
    arr = (saved or {}).get("v42SslTargets")
    if isinstance(arr, list) and arr:
        return [str(x) for x in arr[:25]]
    return ["github.com:443", "cloudflare.com:443"]


def save_ssl_watch_targets(saved: dict[str, Any], targets: list[str]) -> list[str]:
    clean = [str(t).strip() for t in (targets or []) if str(t).strip()][:25]
    saved["v42SslTargets"] = clean
    return clean


def scan_ssl_watchtower(saved: dict[str, Any]) -> dict[str, Any]:
    results = []
    for raw in list_ssl_watch_targets(saved):
        h = raw.replace("https://", "").replace("http://", "").split("/")[0]
        host, port = (h.rsplit(":", 1)[0], int(h.rsplit(":", 1)[1])) if ":" in h and h.rsplit(":", 1)[1].isdigit() else (h, 443)
        results.append(_inspect_tls(host, port))
    return {"ok": True, "targets": list_ssl_watch_targets(saved), "results": results}


# ── 2. Rogue DHCP & ARP Spoof Guard ──────────────────────────────────────────

def _read_arp_table() -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        cp = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=4)
        for line in (cp.stdout or "").splitlines():
            m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F:-]{17})", line)
            if m:
                out.append({"ip": m.group(1), "mac": m.group(2).replace("-", ":").upper()})
    except Exception:
        pass
    return out


def check_arp_dhcp_guard(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    baseline: dict[str, str] = dict((saved or {}).get("v42ArpBaseline") or {})
    if not baseline:
        for n in (topology or {}).get("nodes") or []:
            ip = str(n.get("ip") or "").strip()
            mac = str(n.get("mac") or "").strip().replace("-", ":").upper()
            if ip and mac:
                baseline[ip] = mac

    live = _read_arp_table()
    alerts: list[dict[str, Any]] = []
    seen_macs: dict[str, list[str]] = {}
    for row in live:
        ip, mac = row["ip"], row["mac"]
        if mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"):
            continue
        seen_macs.setdefault(mac, []).append(ip)
        if ip in baseline and baseline[ip] != mac:
            alerts.append({"severity": "high", "type": "ARP_FLIP", "ip": ip, "expectedMac": baseline[ip], "seenMac": mac, "detail": f"IP {ip} changed MAC {baseline[ip]} → {mac}"})

    # Flag potential ARP spoof (same MAC claiming >3 distinct LAN IPs)
    for mac, ips in seen_macs.items():
        if len(set(ips)) >= 4:
            alerts.append({"severity": "warn", "type": "MULTI_IP_MAC", "mac": mac, "ips": sorted(set(ips))[:6], "detail": f"MAC {mac} owns {len(set(ips))} IPs (router/VM host or ARP spoof)"})

    return {"ok": True, "baselineCount": len(baseline), "liveArpCount": len(live), "alerts": alerts}


def approve_arp_baseline(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    base: dict[str, str] = {}
    for n in (topology or {}).get("nodes") or []:
        ip = str(n.get("ip") or "").strip()
        mac = str(n.get("mac") or "").strip().replace("-", ":").upper()
        if ip and mac:
            base[ip] = mac
    for row in _read_arp_table():
        if row["mac"] not in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"):
            base[row["ip"]] = row["mac"]
    saved["v42ArpBaseline"] = base
    return {"ok": True, "baselineCount": len(base)}


# ── 3. Scheduled WAN & LAN Speedtest Tracker ─────────────────────────────────

def list_speed_history(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v42SpeedHistory")
    return list(arr) if isinstance(arr, list) else []


def run_speedtest_now(saved: dict[str, Any]) -> dict[str, Any]:
    t0 = time.monotonic()
    ping_ms = 0.0
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=3.0):
            ping_ms = round((time.monotonic() - t0) * 1000.0, 1)
    except Exception:
        ping_ms = -1.0

    dl_mbps = 0.0
    err_note = ""
    ctx = ssl._create_unverified_context()
    for url in (
        "https://speed.cloudflare.com/__down?bytes=5000000",
        "https://proof.ovh.net/files/1Mb.dat",
    ):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LAN-NOC/4.2"})
            d0 = time.monotonic()
            with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
                data = resp.read()
            dt = max(0.05, time.monotonic() - d0)
            if len(data) > 10000:
                dl_mbps = round((len(data) * 8.0) / (dt * 1_000_000.0), 1)
                err_note = ""
                break
        except Exception as exc:
            err_note = str(exc)[:100]

    rec = {
        "ts": time.strftime("%Y-%m-%d %H:%M", time.localtime()),
        "pingMs": ping_ms,
        "downMbps": dl_mbps,
        "error": err_note,
    }
    hist = list_speed_history(saved)
    hist.append(rec)
    saved["v42SpeedHistory"] = hist[-24:]
    return {"ok": True, "latest": rec, "history": saved["v42SpeedHistory"]}


# ── 4. Docker Compose & Port-Map Visualizer ──────────────────────────────────

def build_docker_port_map(topology: dict[str, Any]) -> dict[str, Any]:
    containers: list[dict[str, Any]] = []
    port_owners: dict[str, list[str]] = {}
    for n in (topology or {}).get("nodes") or []:
        if str(n.get("category") or "") == "docker" or n.get("dockerContainer") or "docker" in str(n.get("source") or "").lower():
            cname = str(n.get("label") or n.get("id") or "container")
            ports = n.get("ports") if isinstance(n.get("ports"), list) else []
            net = str(n.get("vlan") or n.get("network") or "bridge")
            status = str(n.get("status") or "online")
            for p in ports:
                port_owners.setdefault(str(p), []).append(cname)
            containers.append({"id": n.get("id"), "name": cname, "network": net, "status": status, "ports": ports, "ip": n.get("ip") or ""})

    collisions = [{"port": p, "containers": cs} for p, cs in port_owners.items() if len(cs) > 1]
    return {"ok": True, "containers": containers[:60], "collisions": collisions}


# ── 5. Topology Time-Travel / Visual Diff ────────────────────────────────────

def list_timetravel_snapshots(data_dir: Path) -> dict[str, Any]:
    """Git topology backup commits; moved to modules/map/lannoc_time_travel.py."""
    from lannoc_time_travel import list_git_snapshots
    return list_git_snapshots(data_dir)


def diff_timetravel_snapshot(data_dir: Path, current_topo: dict[str, Any], sha: str) -> dict[str, Any]:
    """A Git commit against the live map; moved to modules/map/lannoc_time_travel.py."""
    from lannoc_time_travel import diff_git_against_live
    return diff_git_against_live(data_dir, current_topo, sha)


# ── 6. Visual Path & Hop Tracer ──────────────────────────────────────────────

def trace_visual_path(topology: dict[str, Any], from_id: str, to_id: str, external_host: str = "") -> dict[str, Any]:
    if external_host:
        safe_h = re.sub(r"[^a-zA-Z0-9._:-]", "", external_host.strip())
        if not safe_h:
            raise ValueError("External host is required")
        is_win = platform.system().lower() == "windows"
        cmd = ["tracert", "-d", "-h", "10", "-w", "800", safe_h] if is_win else ["traceroute", "-n", "-m", "10", "-w", "1", safe_h]
        try:
            cp = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
            hops = []
            for ln in (cp.stdout or "").splitlines():
                m = re.search(r"^\s*(\d+)\s+.*?(\d{1,3}(?:\.\d{1,3}){3})", ln)
                if m:
                    ms_m = re.search(r"(\d+(?:\.\d+)?)\s*ms", ln)
                    hops.append({"hop": int(m.group(1)), "ip": m.group(2), "ms": ms_m.group(1) if ms_m else "*"})
            return {"ok": True, "mode": "external", "target": safe_h, "hops": hops}
        except Exception as exc:
            return {"ok": False, "mode": "external", "error": str(exc), "hops": []}

    nodes = {str(n.get("id")): n for n in ((topology or {}).get("nodes") or [])}
    adj: dict[str, list[str]] = {k: [] for k in nodes}
    for e in (topology or {}).get("edges") or []:
        u, v = str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")
        if u in adj and v in adj:
            adj[u].append(v)
            adj[v].append(u)

    if from_id not in nodes or to_id not in nodes:
        raise ValueError("Select both source and destination devices")
    q: list[list[str]] = [[from_id]]
    seen = {from_id}
    found: list[str] = []
    while q:
        path = q.pop(0)
        cur = path[-1]
        if cur == to_id:
            found = path
            break
        for nxt in adj.get(cur, []):
            if nxt not in seen:
                seen.add(nxt)
                q.append(path + [nxt])
    hops = [{"id": nid, "label": str(nodes[nid].get("label") or nid), "ip": str(nodes[nid].get("ip") or "")} for nid in found]
    return {"ok": True, "mode": "topology", "reachable": bool(found), "hops": hops}


# ── 7. Discovered Devices Inbox ──────────────────────────────────────────────

def list_discovery_inbox(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    known_ips = {str(n.get("ip") or "").strip() for n in ((topology or {}).get("nodes") or []) if n.get("ip")}
    known_macs = {str(n.get("mac") or "").strip().replace("-", ":").upper() for n in ((topology or {}).get("nodes") or []) if n.get("mac")}
    ignored = set((saved or {}).get("v42IgnoredDiscovery") or [])
    items = []
    for row in _read_arp_table():
        ip, mac = row["ip"], row["mac"]
        if mac in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00") or ip.endswith(".255") or ip.startswith(("224.", "239.")):
            continue
        if ip in known_ips or mac in known_macs or mac in ignored or ip in ignored:
            continue
        items.append({"ip": ip, "mac": mac})
    return {"ok": True, "items": items[:40], "ignoredCount": len(ignored)}


def ignore_discovery_item(saved: dict[str, Any], key: str) -> dict[str, Any]:
    arr = list(set((saved or {}).get("v42IgnoredDiscovery") or []))
    if key:
        arr.append(str(key).strip().upper())
    saved["v42IgnoredDiscovery"] = sorted(set(arr))[:200]
    return {"ok": True, "ignoredCount": len(saved["v42IgnoredDiscovery"])}


# ── 8. Incident Timeline & Device Runbooks ───────────────────────────────────

def list_runbooks_and_incidents(saved: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
    """Runbooks from settings; incidents from the incident log (incidents.json) when data_dir is given.
    Without data_dir only a not-yet-moved settings["v42Incidents"] list can be shown."""
    rbs = (saved or {}).get("v42Runbooks")
    if data_dir is not None:
        from lannoc_incident_log import runbook_incidents
        incidents = runbook_incidents(Path(data_dir))
    else:
        incs = (saved or {}).get("v42Incidents")
        incidents = list(incs) if isinstance(incs, list) else []
    return {
        "ok": True,
        "runbooks": dict(rbs) if isinstance(rbs, dict) else {},
        "incidents": incidents,
    }


def save_device_runbook(saved: dict[str, Any], node_id: str, markdown: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    if not nid:
        raise ValueError("Device ID is required")
    rbs = dict((saved or {}).get("v42Runbooks") or {})
    rbs[nid] = str(markdown or "")[:8000]
    saved["v42Runbooks"] = rbs
    return {"ok": True, "nodeId": nid, "runbooks": rbs}


def add_incident_entry(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Runbook card's add: the incident goes into the incident log (incidents.json)."""
    from lannoc_incident_log import add_runbook_incident
    return add_runbook_incident(Path(data_dir), body)


def resolve_incident_entry(data_dir: Path, inc_id: str) -> list[dict[str, Any]]:
    """Runbook card's resolve button: flips open <-> resolved in the incident log."""
    from lannoc_incident_log import toggle_runbook_incident
    return toggle_runbook_incident(Path(data_dir), inc_id)


# ── Routes (/api/v42: SSL watchtower, ARP/DHCP guard, Docker port map, path trace, discovery inbox, runbooks) ──

def _route_ssl(req: Any) -> None:
    req.send(200, scan_ssl_watchtower(req.settings()))


def _route_ssl_targets(req: Any) -> None:
    body = req.body(allow_empty=False)

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        save_ssl_watch_targets(cur, body.get("targets") or [])
        return cur
    req.send(200, scan_ssl_watchtower(req.update_settings(_mut)))


def _route_arp_guard(req: Any) -> None:
    saved = req.settings()
    req.send(200, check_arp_dhcp_guard(saved, req.topology()))


def _route_arp_guard_approve(req: Any) -> None:
    topo = req.topology()
    req.send(200, req.update_settings(lambda cur: approve_arp_baseline(cur, topo)))


def _route_docker_map(req: Any) -> None:
    req.send(200, build_docker_port_map(req.topology()))


def _route_path_trace(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, trace_visual_path(req.topology(), str(body.get("fromId") or ""), str(body.get("toId") or ""), str(body.get("externalHost") or "")))


def _route_inbox(req: Any) -> None:
    saved = req.settings()
    req.send(200, list_discovery_inbox(saved, req.topology()))


def _route_inbox_ignore(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: ignore_discovery_item(cur, str(body.get("key") or ""))))


def _route_runbooks(req: Any) -> None:
    req.send(200, list_runbooks_and_incidents(req.settings(), req.data_dir))


def _route_runbooks_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_device_runbook(cur, str(body.get("nodeId") or ""), str(body.get("markdown") or ""))))


def _route_incidents_add(req: Any) -> None:
    req.send(200, add_incident_entry(req.data_dir, req.body(allow_empty=False)))


def _route_incidents_resolve(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "incidents": resolve_incident_entry(req.data_dir, str(body.get("id") or ""))})


ROUTES = [
    ("GET",  "/api/v42/ssl",                _route_ssl,                None),
    ("GET",  "/api/v42/arp-guard",          _route_arp_guard,          None),
    ("GET",  "/api/v42/docker-map",         _route_docker_map,         None),
    ("GET",  "/api/v42/inbox",              _route_inbox,              None),
    ("GET",  "/api/v42/runbooks",           _route_runbooks,           None),
    ("POST", "/api/v42/ssl/targets",        _route_ssl_targets,        None),
    ("POST", "/api/v42/arp-guard/approve",  _route_arp_guard_approve,  None),
    ("POST", "/api/v42/path-trace",         _route_path_trace,         None),
    ("POST", "/api/v42/inbox/ignore",       _route_inbox_ignore,       None),
    ("POST", "/api/v42/runbooks/save",      _route_runbooks_save,      None),
    ("POST", "/api/v42/incidents/add",      _route_incidents_add,      None),
    ("POST", "/api/v42/incidents/resolve",  _route_incidents_resolve,  None),
]
