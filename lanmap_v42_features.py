#!/usr/bin/env python3
"""
LAN NOC v4.2 — Phase 2 Visibility, Security & Operations Engine (zero-dependency Python 3.12 stdlib):
1. SSL/TLS Certificate & Domain Watchtower (stdlib ssl live cert inspection)
2. Rogue DHCP & ARP Spoof Guard (IP<->MAC baseline + flip / conflict detection)
3. Scheduled WAN & LAN Speedtest Tracker (HTTP throughput + latency history)
4. Docker Compose & Port-Map Visualizer (container -> network -> port collision audit)
5. Topology Time-Travel / Visual Diff (Git snapshot history & node/edge diff)
6. Visual Path & Hop Tracer (BFS topology path + OS tracert/traceroute)
7. Discovered Devices Inbox (Approve / Ignore queue for unplaced hosts)
8. Incident Timeline & Device Runbooks (per-device Markdown runbooks + post-mortem log)
"""

from __future__ import annotations

import datetime
import json
import platform
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any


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
    repo = Path(data_dir) / "git-backup"
    if not (repo / ".git").is_dir() or not shutil.which("git"):
        return {"ok": True, "available": False, "snapshots": []}
    try:
        cp = subprocess.run(
            ["git", "-C", str(repo), "log", "-n", "25", "--pretty=format:%H|%ci|%s"],
            capture_output=True, text=True, timeout=5,
        )
        snaps = []
        for ln in (cp.stdout or "").splitlines():
            parts = ln.split("|", 2)
            if len(parts) == 3:
                snaps.append({"sha": parts[0][:10], "fullSha": parts[0], "date": parts[1][:19], "msg": parts[2]})
        return {"ok": True, "available": True, "snapshots": snaps}
    except Exception as exc:
        return {"ok": False, "available": False, "error": str(exc), "snapshots": []}


def diff_timetravel_snapshot(data_dir: Path, current_topo: dict[str, Any], sha: str) -> dict[str, Any]:
    safe_sha = re.sub(r"[^0-9a-fA-F]", "", str(sha or ""))
    repo = Path(data_dir) / "git-backup"
    if not safe_sha or not (repo / ".git").is_dir():
        raise ValueError("Valid snapshot SHA and Git backup repo required")
    cp = subprocess.run(
        ["git", "-C", str(repo), "show", f"{safe_sha}:topology.json"],
        capture_output=True, text=True, timeout=5,
    )
    if cp.returncode != 0:
        raise RuntimeError("Snapshot topology.json not found in commit")
    old_topo = json.loads(cp.stdout)
    old_nodes = {str(n.get("id")): n for n in (old_topo.get("nodes") or [])}
    cur_nodes = {str(n.get("id")): n for n in ((current_topo or {}).get("nodes") or [])}
    added = [{"id": k, "label": str(v.get("label") or k)} for k, v in cur_nodes.items() if k not in old_nodes]
    removed = [{"id": k, "label": str(v.get("label") or k)} for k, v in old_nodes.items() if k not in cur_nodes]
    changed = []
    for k in set(old_nodes) & set(cur_nodes):
        if old_nodes[k].get("ip") != cur_nodes[k].get("ip") or old_nodes[k].get("room") != cur_nodes[k].get("room"):
            changed.append({"id": k, "label": str(cur_nodes[k].get("label") or k), "oldIp": old_nodes[k].get("ip"), "newIp": cur_nodes[k].get("ip")})
    return {"ok": True, "sha": safe_sha[:10], "added": added, "removed": removed, "changed": changed}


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

def list_runbooks_and_incidents(saved: dict[str, Any]) -> dict[str, Any]:
    rbs = (saved or {}).get("v42Runbooks")
    incs = (saved or {}).get("v42Incidents")
    return {
        "ok": True,
        "runbooks": dict(rbs) if isinstance(rbs, dict) else {},
        "incidents": list(incs) if isinstance(incs, list) else [],
    }


def save_device_runbook(saved: dict[str, Any], node_id: str, markdown: str) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    if not nid:
        raise ValueError("Device ID is required")
    rbs = dict((saved or {}).get("v42Runbooks") or {})
    rbs[nid] = str(markdown or "")[:8000]
    saved["v42Runbooks"] = rbs
    return {"ok": True, "nodeId": nid, "runbooks": rbs}


def add_incident_entry(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    title = str(body.get("title") or "").strip()[:120]
    if not title:
        raise ValueError("Incident title is required")
    item = {
        "id": "inc_" + secrets.token_hex(5),
        "ts": time.strftime("%Y-%m-%d %H:%M", time.localtime()),
        "title": title,
        "severity": str(body.get("severity") or "warn"),
        "node": str(body.get("node") or "").strip(),
        "notes": str(body.get("notes") or "").strip()[:600],
        "resolved": bool(body.get("resolved", False)),
    }
    arr = list((saved or {}).get("v42Incidents") or [])
    arr.insert(0, item)
    saved["v42Incidents"] = arr[:50]
    return {"ok": True, "incident": item, "incidents": saved["v42Incidents"]}


def resolve_incident_entry(saved: dict[str, Any], inc_id: str) -> list[dict[str, Any]]:
    arr = list((saved or {}).get("v42Incidents") or [])
    for it in arr:
        if str(it.get("id")) == str(inc_id):
            it["resolved"] = not bool(it.get("resolved"))
    saved["v42Incidents"] = arr
    return arr
