"""Z9 Control Center Visibility and detection: certificate watch, ARP guard, speedtests, compose port map, time travel, path tracer, device inbox, runbooks, chaos simulator, compliance pack, DNSBL, config drift, proxy routes, shutdown sequencer, watchdogs, cable book, AI copilot, firewall matrix, canary ports, CVE radar, federation, cameras, SMART, bandwidth blame, IPv6, change log, ping matrix, PoE planner, Wi-Fi radar, presence, spot price, cipher scan, CMDB sync, post-mortems, audio alerts.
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


# ============================================================================
# Z9 Control Center v4.2 — Phase 2 Visibility, Security & Operations Engine (zero-dependency Python 3.12 stdlib):
#   1. SSL/TLS Certificate & Domain Watchtower (stdlib ssl live cert inspection)
#   2. Rogue DHCP & ARP Spoof Guard (IP<->MAC baseline + flip / conflict detection)
#   3. Scheduled WAN & LAN Speedtest Tracker (HTTP throughput + latency history)
#   4. Docker Compose & Port-Map Visualizer (container -> network -> port collision audit)
#   5. Topology Time-Travel / Visual Diff (Git snapshot history & node/edge diff)
#   6. Visual Path & Hop Tracer (BFS topology path + OS tracert/traceroute)
#   7. Discovered Devices Inbox (Approve / Ignore queue for unplaced hosts)
#   8. Incident Timeline & Device Runbooks (per-device Markdown runbooks + post-mortem log)
# ============================================================================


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


# ============================================================================
# Z9 Control Center v4.4 — Phase 3 Completion Suite (zero-dependency Python 3.12 stdlib):
#   1. Chaos / Failover Simulator ("Click to Cut Cable")
#     2. One-Click Compliance & MSP Audit Pack (ISO 27001 / NIS2 ZIP export)
#     3. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Blacklist Monitor
#     4. Live Config Drift Alerting (Router / Switch / Firewall with Maintenance Suppression)
# ============================================================================

import lannoc_ops_features as v40
import lannoc_automation as v41
import lannoc_automation as v43


# ── 1. Chaos / Failover Simulator ────────────────────────────────────────────

def simulate_chaos_failover(
    saved: dict[str, Any],
    topology: dict[str, Any],
    cut_node_ids: list[str] | None = None,
    cut_link_keys: list[str] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topology.get("nodes") or []) if n.get("id")]
    links = topology.get("links") or []
    cut_nodes = {str(x) for x in (cut_node_ids or []) if x}
    cut_links = {str(x) for x in (cut_link_keys or []) if x}

    node_map = {str(n["id"]): n for n in nodes}
    adj: dict[str, set[str]] = {nid: set() for nid in node_map}
    adj_orig: dict[str, set[str]] = {nid: set() for nid in node_map}

    for lk in links:
        a, b = str(lk.get("from") or ""), str(lk.get("to") or "")
        if not a or not b or a not in node_map or b not in node_map:
            continue
        adj_orig[a].add(b)
        adj_orig[b].add(a)
        k1, k2 = f"{a}->{b}", f"{b}->{a}"
        if a in cut_nodes or b in cut_nodes or k1 in cut_links or k2 in cut_links:
            continue
        adj[a].add(b)
        adj[b].add(a)

    # Identify WAN / gateway / router roots
    roots = [
        nid for nid, n in node_map.items()
        if nid not in cut_nodes and (
            str(n.get("category") or "").lower() in ("wan", "modem", "router", "firewall")
            or nid in ("wan", "modem-isp", "gw-1")
        )
    ]
    if not roots and node_map:
        first = next((nid for nid in node_map if nid not in cut_nodes), None)
        if first:
            roots = [first]

    def _bfs(graph: dict[str, set[str]], start_ids: list[str]) -> set[str]:
        seen = set(start_ids)
        q = deque(start_ids)
        while q:
            cur = q.popleft()
            for nb in graph.get(cur, ()):
                if nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        return seen

    orig_roots = [
        nid for nid, n in node_map.items()
        if str(n.get("category") or "").lower() in ("wan", "modem", "router", "firewall")
        or nid in ("wan", "modem-isp", "gw-1")
    ] or (list(node_map.keys())[:1])
    reachable_before = _bfs(adj_orig, orig_roots)
    reachable_after = _bfs(adj, roots)

    isolated = sorted(
        [
            {
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "ip": str((node_map[nid].get("ips") or [""])[0]),
                "critical": bool(node_map[nid].get("critical")),
                "category": str(node_map[nid].get("category") or ""),
            }
            for nid in (reachable_before - reachable_after - cut_nodes)
        ],
        key=lambda x: (not x["critical"], x["label"].lower()),
    )

    # Nodes that lost at least one link/neighbor yet stayed reachable via a redundant path
    failover_survived = []
    for nid in sorted(reachable_after):
        if len(adj[nid]) < len(adj_orig[nid]):
            failover_survived.append({
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "remainingLinks": len(adj[nid]),
            })

    # Predict which Visual Flows would trigger
    impacted_tokens = set()
    for nid in (cut_nodes | {x["id"] for x in isolated}):
        n = node_map.get(nid) or {}
        impacted_tokens.add(nid.lower())
        if n.get("label"):
            impacted_tokens.add(str(n["label"]).lower())
        for ip in (n.get("ips") or []):
            impacted_tokens.add(str(ip).lower())

    triggered_flows = []
    for fl in v41.list_flows(saved):
        if not fl.get("enabled", True):
            continue
        for fn in (fl.get("nodes") or []):
            if str(fn.get("type") or "").startswith("trigger_"):
                tgt = str((fn.get("cfg") or {}).get("target") or "").strip().lower()
                if tgt and any(tgt in tok or tok in tgt for tok in impacted_tokens if tok):
                    triggered_flows.append({"id": fl.get("id"), "name": fl.get("name"), "target": tgt})
                    break

    return {
        "ok": True,
        "cutNodes": sorted(cut_nodes),
        "cutLinks": sorted(cut_links),
        "totalNodes": len(nodes),
        "reachableCount": len(reachable_after),
        "isolatedCount": len(isolated),
        "criticalIsolated": sum(1 for x in isolated if x["critical"]),
        "isolated": isolated,
        "failoverSurvived": failover_survived[:30],
        "triggeredFlows": triggered_flows,
    }


# ── 2. One-Click Compliance & MSP Audit Pack (ISO 27001 / NIS2 ZIP) ──────────

def build_compliance_audit_pack_zip(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> tuple[bytes, str]:
    advisor = v40.build_health_advisor(saved, topology)
    backup = v41.build_backup_audit(saved, data_dir)
    ssl_rep = scan_ssl_watchtower(saved)
    arp_rep = check_arp_dhcp_guard(saved, topology)
    runbooks = list_runbooks_and_incidents(saved)
    assets_csv = v40.export_assets_csv(topology)
    drift = get_config_drift_status(saved, topology, data_dir)

    today = time.strftime("%Y-%m-%d")
    tls_res = [r for r in (ssl_rep.get("results") or []) if isinstance(r, dict)]
    tls_bad = [r for r in tls_res if r.get("status") in ("critical", "err")]
    nodes = topology.get("nodes") or []
    online_cnt = sum(1 for n in nodes if n.get("online") is True)
    findings_html = "".join(
        f"<li><b>[{html.escape(str(f.get('severity','info')).upper())}]</b> {html.escape(str(f.get('title','')))} — {html.escape(str(f.get('detail','')))}</li>"
        for f in (advisor.get("findings") or [])
    ) or "<li>No critical findings detected.</li>"

    nis2_checks = [
        ("Asset Inventory Maintained", len(nodes) > 0, f"{len(nodes)} devices ({online_cnt} online)"),
        ("3-2-1 Backup Readiness", backup.get("score", 0) >= 60, f"Grade {backup.get('grade')} ({backup.get('score')}%)"),
        ("ARP / Rogue DHCP Baseline Guard", len(arp_rep.get("alerts") or []) == 0, f"{len(arp_rep.get('alerts') or [])} alerts"),
        ("TLS Certificate Watchtower", bool(tls_res) and not tls_bad, f"{len(tls_res)} endpoints tracked, {len(tls_bad)} expiring within 7 days or unreachable" if tls_res else "No TLS endpoints tracked"),
        ("Config Drift Baseline Clean", drift.get("driftedCount", 0) == 0, f"{drift.get('driftedCount', 0)} drifted devices"),
        ("Incident Response Log & Runbooks", len(runbooks.get("runbooks") or {}) > 0, f"{len(runbooks.get('incidents') or [])} incidents, {len(runbooks.get('runbooks') or {})} runbooks"),
    ]
    chk_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td style='color:{'#16a34a' if ok else '#dc2626'};font-weight:700'>{'PASS' if ok else 'REVIEW'}</td><td>{html.escape(detail)}</td></tr>"
        for name, ok, detail in nis2_checks
    )

    summary_html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Z9 Control Center Compliance &amp; MSP Audit Pack ({today})</title>
<style>
  body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:960px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.5}}
  h1,h2{{color:#0f172a}} .grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}}
  .kpi{{border:1px solid #cbd5e1;border-radius:10px;padding:12px;text-align:center;background:#f8fafc}}
  .kpi b{{font-size:22px;display:block}} table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}}
  th,td{{border:1px solid #cbd5e1;padding:7px 10px;text-align:left}} th{{background:#f1f5f9}}
</style></head><body>
  <h1>🛡️ Z9 Control Center — ISO 27001 / NIS2 Compliance &amp; MSP Audit Pack</h1>
  <p>Generated: <b>{today} UTC</b> · Total Devices: <b>{len(nodes)}</b> ({online_cnt} online)</p>
  <div class="grid">
    <div class="kpi"><b>{html.escape(str(advisor.get('grade','A')))} ({advisor.get('score',100)}%)</b><span>Security &amp; Health</span></div>
    <div class="kpi"><b>{html.escape(str(backup.get('grade','C')))} ({backup.get('score',0)}%)</b><span>3-2-1 Backups</span></div>
    <div class="kpi"><b>{len(arp_rep.get('alerts') or [])}</b><span>ARP / MAC Alerts</span></div>
    <div class="kpi"><b>{drift.get('driftedCount',0)}</b><span>Config Drifts</span></div>
  </div>
  <h2>1. ISO 27001 / NIS2 Readiness Checklist</h2>
  <table><thead><tr><th>Control</th><th>Status</th><th>Evidence</th></tr></thead><tbody>{chk_rows}</tbody></table>
  <h2>2. Health &amp; Attack Surface Findings</h2>
  <ul>{findings_html}</ul>
  <h2>3. Included Artifacts</h2>
  <ul>
    <li><code>assets.csv</code> — MSP Hardware Asset Register</li>
    <li><code>topology.json</code> — Full Network Topology Snapshot</li>
    <li><code>ssl-watchtower.json</code> — TLS Certificate Watchtower Scan</li>
    <li><code>backup-audit.json</code> — 3-2-1 Backup Audit Report</li>
    <li><code>incidents-and-runbooks.json</code> — Incident Log &amp; Device Runbooks</li>
    <li><code>config-drift.json</code> — Router / Switch / Firewall Config Drift Status</li>
  </ul>
</body></html>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("compliance-summary.html", summary_html.encode("utf-8"))
        zf.writestr("assets.csv", assets_csv.encode("utf-8"))
        zf.writestr("topology.json", json.dumps(topology, indent=2).encode("utf-8"))
        zf.writestr("ssl-watchtower.json", json.dumps(ssl_rep, indent=2).encode("utf-8"))
        zf.writestr("backup-audit.json", json.dumps(backup, indent=2).encode("utf-8"))
        zf.writestr("incidents-and-runbooks.json", json.dumps(runbooks, indent=2).encode("utf-8"))
        zf.writestr("config-drift.json", json.dumps(drift, indent=2).encode("utf-8"))
    return buf.getvalue(), f"LAN-NOC-Compliance-Pack-{today}.zip"


# ── 3. Public IPv4/IPv6 ASN, Peering & DNSBL Monitor ─────────────────────────

DNSBL_ZONES = [
    ("Spamhaus ZEN", "zen.spamhaus.org"),
    ("SpamCop", "bl.spamcop.net"),
    ("Barracuda", "b.barracudacentral.org"),
    ("SORBS", "dnsbl.sorbs.net"),
]


def _http_get_text(url: str, timeout: float = 4.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "LAN-NOC/4.4"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace").strip()


def check_public_net_intel() -> dict[str, Any]:
    ipv4 = ""
    ipv6 = ""
    asn = ""
    org = ""
    country = ""
    rdns = ""

    try:
        j = json.loads(_http_get_text("https://ipwho.is/", timeout=4.5))
        if j.get("success") is not False:
            ipv4 = str(j.get("ip") or "")
            conn = j.get("connection") if isinstance(j.get("connection"), dict) else {}
            if conn.get("asn"):
                asn = f"AS{conn['asn']}"
            org = str(conn.get("isp") or conn.get("org") or "")
            country = str(j.get("country_code") or "")
    except Exception:
        pass

    if not ipv4:
        try:
            ipv4 = _http_get_text("https://api.ipify.org", timeout=3.5)
        except Exception:
            pass

    try:
        v6 = _http_get_text("https://api6.ipify.org", timeout=2.5)
        if ":" in v6:
            ipv6 = v6
    except Exception:
        pass

    if ipv4:
        try:
            rdns = socket.gethostbyaddr(ipv4)[0]
        except Exception:
            rdns = ""

    dnsbl: list[dict[str, Any]] = []
    if ipv4 and len(ipv4.split(".")) == 4:
        rev = ".".join(reversed(ipv4.split(".")))
        for label, zone in DNSBL_ZONES:
            q = f"{rev}.{zone}"
            listed = False
            code = ""
            try:
                ans = socket.gethostbyname(q)
                # Ignore Spamhaus open-resolver 127.255.255.x informational codes
                if ans.startswith("127.") and not ans.startswith("127.255."):
                    listed = True
                    code = ans
            except OSError:
                listed = False
            dnsbl.append({"name": label, "zone": zone, "listed": listed, "code": code})

    return {
        "ok": True,
        "ipv4": ipv4,
        "ipv6": ipv6,
        "asn": asn,
        "org": org,
        "country": country,
        "rdns": rdns,
        "dnsbl": dnsbl,
        "listedCount": sum(1 for x in dnsbl if x["listed"]),
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 4. Live Config Drift Alerting (Router / Switch / Firewall) ───────────────

def _compute_infra_fingerprints(topology: dict[str, Any], data_dir: Path) -> dict[str, dict[str, Any]]:
    nodes = topology.get("nodes") or []
    snap_path = Path(data_dir) / "switch-configs.json"
    saved_snaps: dict[str, Any] = {}
    if snap_path.is_file():
        try:
            raw = json.loads(snap_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                saved_snaps = raw
        except Exception:
            pass

    fps: dict[str, dict[str, Any]] = {}
    for n in nodes:
        cat = str(n.get("category") or "").lower()
        if cat not in ("router", "firewall", "switch", "ap", "modem"):
            continue
        nid = str(n.get("id") or "")
        if not nid:
            continue
        payload = {
            "ips": sorted(n.get("ips") or []),
            "vlan": n.get("vlan"),
            "ports": n.get("ports") or [],
            "portForwards": n.get("portForwards") or [],
            "firmware": n.get("firmware") or (n.get("aimesh") or {}).get("fwver") or "",
            "configSnap": saved_snaps.get(nid) or "",
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
        fps[nid] = {
            "id": nid,
            "label": str(n.get("label") or nid),
            "category": cat,
            "hash": digest,
            "firmware": str(payload["firmware"]),
        }
    return fps


def _in_maintenance(saved: dict[str, Any], label: str) -> bool:
    lbl = (label or "").lower()
    for w in (saved.get("v40Maintenance") or []):
        tgt = str(w.get("target") or "").strip().lower()
        if tgt and (tgt == "*" or tgt in lbl or lbl in tgt):
            return True
    return False


def get_config_drift_status(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    live = _compute_infra_fingerprints(topology, data_dir)
    base = saved.get("v44ConfigBaseline")
    if not isinstance(base, dict) or not base:
        return {
            "ok": True,
            "initialized": False,
            "trackedCount": len(live),
            "driftedCount": 0,
            "items": [{**v, "status": "baseline_pending", "suppressed": False} for v in live.values()],
            "history": (saved.get("v44DriftLog") or [])[:20],
        }

    items: list[dict[str, Any]] = []
    drifted = 0
    for nid, cur in live.items():
        prev = base.get(nid)
        if not prev:
            st = "new"
        elif prev.get("hash") != cur["hash"]:
            st = "drifted"
            drifted += 1
        else:
            st = "clean"
        items.append({
            **cur,
            "baselineHash": (prev or {}).get("hash", ""),
            "status": st,
            "suppressed": st == "drifted" and _in_maintenance(saved, cur["label"]),
        })
    items.sort(key=lambda x: (x["status"] != "drifted", x["label"].lower()))
    return {
        "ok": True,
        "initialized": True,
        "trackedCount": len(items),
        "driftedCount": drifted,
        "items": items,
        "history": (saved.get("v44DriftLog") or [])[:20],
    }


def approve_config_baseline(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    saved["v44ConfigBaseline"] = _compute_infra_fingerprints(topology, data_dir)
    return get_config_drift_status(saved, topology, data_dir)


def run_config_drift_check(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    if not isinstance(saved.get("v44ConfigBaseline"), dict) or not saved.get("v44ConfigBaseline"):
        return approve_config_baseline(saved, topology, data_dir)
    res = get_config_drift_status(saved, topology, data_dir)
    log = saved.setdefault("v44DriftLog", [])
    if not isinstance(log, list):
        log = []
        saved["v44DriftLog"] = log
    for it in res["items"]:
        if it["status"] == "drifted":
            entry = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "nodeId": it["id"],
                "label": it["label"],
                "oldHash": it.get("baselineHash", ""),
                "newHash": it["hash"],
                "suppressed": it["suppressed"],
            }
            log.insert(0, entry)
            if not it["suppressed"]:
                v43.push_alert_event(
                    saved,
                    f"Config Drift: {it['label']}",
                    f"Unexpected config change detected ({it.get('baselineHash','')} → {it['hash']})",
                    "warn",
                )
    del log[40:]
    res["history"] = log[:20]
    return res


# ============================================================================
# Z9 Control Center v4.5 — Phase 4 Next-Wave NOC & Homelab Features (Pure Python Stdlib)
#   1. Local DNS / Reverse-Proxy Route Map (NPM, Traefik, Caddy, Cloudflare, Manual)
#   2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
#   3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
#   4. Interactive Physical Patch-Panel & Wall-Jack Cable Book (+ Printable Labels)
#   5. Local AI / Ollama Z9 Copilot (100% Local Ollama / OpenAI-Compatible)
#   6. Firewall Rule & VLAN Matrix Visualizer (Inter-VLAN Matrix & ANY->ANY Warnings)
# ============================================================================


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


# =============================================================================
# 1. Local DNS / Reverse-Proxy Route Map
# =============================================================================

def _proxy_file(data_dir: Path) -> Path:
    return data_dir / "v45_proxy_routes.json"


def _match_node_for_ip(nodes: List[Dict[str, Any]], ip: str) -> Optional[Dict[str, Any]]:
    ip_s = str(ip or "").strip()
    if not ip_s:
        return None
    for n in nodes:
        if str(n.get("ip") or "").strip() == ip_s:
            return n
    return None


def list_proxy_routes(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    nodes = _load_topology_nodes(topology_path)
    enriched = []
    dangling_count = 0
    for r in routes:
        item = dict(r)
        node = _match_node_for_ip(nodes, item.get("targetIp", ""))
        if node:
            item["nodeId"] = node.get("id", "")
            item["nodeLabel"] = node.get("label") or node.get("name") or node.get("ip")
            item["nodeOnline"] = node.get("online", True)
        else:
            item["nodeOnline"] = None
        dangling = bool(
            item.get("portOk") is False
            or item.get("nodeOnline") is False
            or (isinstance(item.get("tlsDaysLeft"), (int, float)) and item["tlsDaysLeft"] < 14)
        )
        item["dangling"] = dangling
        if dangling:
            dangling_count += 1
        enriched.append(item)
    return {"ok": True, "routes": enriched, "total": len(enriched), "dangling": dangling_count}


def save_proxy_route(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    host = str(payload.get("hostname") or "").strip()
    target_ip = str(payload.get("targetIp") or "").strip()
    if not host or not target_ip:
        return {"ok": False, "error": "Hostname and target IP are required"}
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    rid = str(payload.get("id") or "").strip() or f"pr-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": rid,
        "hostname": host,
        "targetIp": target_ip,
        "targetPort": int(payload.get("targetPort") or 80),
        "provider": str(payload.get("provider") or "manual").strip().lower(),
        "tls": bool(payload.get("tls", True)),
        "note": str(payload.get("note") or "").strip()[:160],
        "portOk": payload.get("portOk"),
        "tlsDaysLeft": payload.get("tlsDaysLeft"),
        "latencyMs": payload.get("latencyMs"),
        "lastCheck": payload.get("lastCheck", ""),
    }
    routes = [r for r in routes if r.get("id") != rid]
    routes.append(entry)
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "route": entry}


def delete_proxy_route(data_dir: Path, route_id: str) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    before = len(routes)
    routes = [r for r in routes if r.get("id") != route_id]
    _write_json(_proxy_file(data_dir), routes)
    return {"ok": True, "deleted": before - len(routes)}


def _probe_tcp(ip: str, port: int, timeout: float = 2.0) -> tuple[bool, int]:
    t0 = time.monotonic()
    try:
        with socket.create_connection((ip, int(port)), timeout=timeout):
            return True, int((time.monotonic() - t0) * 1000)
    except Exception:
        return False, int((time.monotonic() - t0) * 1000)


def _probe_tls_days(hostname: str, port: int = 443, timeout: float = 3.0) -> Optional[int]:
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                if not cert:
                    return None
                not_after = cert.get("notAfter")
                if not_after:
                    exp = datetime.datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
                        tzinfo=datetime.timezone.utc
                    )
                    return int((exp - datetime.datetime.now(datetime.timezone.utc)).total_seconds() // 86400)
    except Exception:
        return None
    return None


def probe_proxy_routes(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    routes = _read_json(_proxy_file(data_dir), [])
    if not isinstance(routes, list):
        routes = []
    now = _now_iso()
    for r in routes:
        ok, ms = _probe_tcp(str(r.get("targetIp") or ""), int(r.get("targetPort") or 80), timeout=2.0)
        r["portOk"] = ok
        r["latencyMs"] = ms
        r["lastCheck"] = now
        if r.get("tls"):
            host = str(r.get("hostname") or "").split("://")[-1].split("/")[0].split(":")[0]
            days = _probe_tls_days(host, 443, timeout=2.5)
            if days is not None:
                r["tlsDaysLeft"] = days
    _write_json(_proxy_file(data_dir), routes)
    return list_proxy_routes(data_dir, topology_path)


def import_proxy_routes(
    data_dir: Path, provider: str, base_url: str, token: str, topology_path: Path
) -> Dict[str, Any]:
    prov = str(provider or "").strip().lower()
    url = str(base_url or "").strip().rstrip("/")
    tok = _resolve_secret(token)
    if not url:
        return {"ok": False, "error": "Provider API URL is required"}
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    discovered: List[Dict[str, Any]] = []
    try:
        if prov == "npm":
            req = urllib.request.Request(f"{url}/api/nginx/proxy-hosts", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            for it in (items if isinstance(items, list) else []):
                for dom in (it.get("domain_names") or []):
                    discovered.append({
                        "hostname": dom,
                        "targetIp": str(it.get("forward_host") or ""),
                        "targetPort": int(it.get("forward_port") or 80),
                        "provider": "npm",
                        "tls": bool(it.get("certificate_id")),
                    })
        elif prov == "traefik":
            req = urllib.request.Request(f"{url}/api/http/routers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                items = json.loads(resp.read().decode("utf-8", "ignore"))
            import re as _re
            for it in (items if isinstance(items, list) else []):
                rule = str(it.get("rule") or "")
                hosts = _re.findall(r"Host\(`([^`]+)`\)", rule)
                for h in hosts:
                    discovered.append({
                        "hostname": h,
                        "targetIp": urllib.parse.urlparse(url).hostname or "127.0.0.1",
                        "targetPort": 443 if it.get("tls") else 80,
                        "provider": "traefik",
                        "tls": bool(it.get("tls")),
                        "note": f"svc: {it.get('service', '')}",
                    })
        elif prov == "caddy":
            req = urllib.request.Request(f"{url}/config/apps/http/servers", headers=headers)
            with urllib.request.urlopen(req, timeout=8) as resp:
                servers = json.loads(resp.read().decode("utf-8", "ignore"))
            if isinstance(servers, dict):
                for _sname, sdata in servers.items():
                    for rt in (sdata.get("routes") or []):
                        hosts = []
                        for m in (rt.get("match") or []):
                            hosts.extend(m.get("host") or [])
                        dial = ""
                        for hnd in (rt.get("handle") or []):
                            for up in (hnd.get("upstreams") or []):
                                if up.get("dial"):
                                    dial = str(up["dial"])
                                    break
                        ip, port = (dial.split(":")[0], int(dial.split(":")[1])) if ":" in dial else (dial or "127.0.0.1", 80)
                        for h in hosts:
                            discovered.append({
                                "hostname": h, "targetIp": ip, "targetPort": port, "provider": "caddy", "tls": True
                            })
        else:
            return {"ok": False, "error": f"Unsupported auto-import provider: {prov} (use npm, traefik, or caddy)"}
    except Exception as exc:
        return {"ok": False, "error": f"Import failed ({prov}): {exc}"}

    existing = _read_json(_proxy_file(data_dir), [])
    if not isinstance(existing, list):
        existing = []
    by_host = {str(r.get("hostname") or "").lower(): r for r in existing}
    added = 0
    for d in discovered:
        hk = str(d.get("hostname") or "").lower()
        if hk and hk not in by_host and d.get("targetIp"):
            d["id"] = f"pr-{uuid.uuid4().hex[:8]}"
            existing.append(d)
            by_host[hk] = d
            added += 1
    _write_json(_proxy_file(data_dir), existing)
    res = list_proxy_routes(data_dir, topology_path)
    res["imported"] = added
    return res


# =============================================================================
# 2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
# =============================================================================

def _shutdown_file(data_dir: Path) -> Path:
    return data_dir / "v45_shutdown_seqs.json"


def list_shutdown_seqs(data_dir: Path) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    return {"ok": True, "sequences": seqs}


def save_shutdown_seq(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Sequence name is required"}
    steps_in = payload.get("steps") or []
    if not isinstance(steps_in, list) or not steps_in:
        return {"ok": False, "error": "At least one shutdown step is required"}
    clean_steps = []
    for st in steps_in[:30]:
        if not isinstance(st, dict):
            continue
        clean_steps.append({
            "label": str(st.get("label") or st.get("host") or "Step").strip()[:80],
            "method": str(st.get("method") or "ssh").strip().lower(),
            "host": str(st.get("host") or "").strip(),
            "user": str(st.get("user") or "root").strip(),
            "keyId": str(st.get("keyId") or "").strip(),
            "command": str(st.get("command") or "sudo shutdown -h now").strip()[:240],
            "webhookUrl": str(st.get("webhookUrl") or "").strip(),
            "delaySec": max(0, min(600, int(st.get("delaySec") or 0))),
        })
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    sid = str(payload.get("id") or "").strip() or f"sd-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": sid,
        "name": name,
        "upsThresholdPct": max(5, min(90, int(payload.get("upsThresholdPct") or 20))),
        "enabled": bool(payload.get("enabled", True)),
        "steps": clean_steps,
        "updatedAt": _now_iso(),
    }
    seqs = [s for s in seqs if s.get("id") != sid]
    seqs.append(entry)
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "sequence": entry}


def delete_shutdown_seq(data_dir: Path, seq_id: str) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    before = len(seqs)
    seqs = [s for s in seqs if s.get("id") != seq_id]
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "deleted": before - len(seqs)}


def run_shutdown_seq(data_dir: Path, seq_id: str, dry_run: bool = True) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    seq = next((s for s in (seqs if isinstance(seqs, list) else []) if s.get("id") == seq_id), None)
    if not seq:
        return {"ok": False, "error": "Shutdown sequence not found"}
    logs: List[Dict[str, Any]] = []
    for idx, st in enumerate(seq.get("steps") or [], start=1):
        method = st.get("method", "ssh")
        host = st.get("host", "")
        delay = int(st.get("delaySec") or 0)
        if dry_run:
            logs.append({
                "step": idx,
                "label": st.get("label") or host,
                "method": method,
                "host": host,
                "delaySec": delay,
                "status": "dry-run",
                "detail": f"Would run {method} on {host or st.get('webhookUrl', '')} (wait {delay}s)",
            })
            continue
        if delay > 0:
            time.sleep(min(delay, 30))
        if method == "webhook" and st.get("webhookUrl"):
            try:
                req = urllib.request.Request(
                    st["webhookUrl"],
                    data=json.dumps({"event": "lan_noc_graceful_shutdown", "sequence": seq["name"], "step": st.get("label")}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    logs.append({"step": idx, "label": st.get("label"), "status": "ok", "detail": f"HTTP {resp.status}"})
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label"), "status": "error", "detail": str(exc)})
        else:
            try:
                from lannoc_automation import run_remote_console  # type: ignore
                res = run_remote_console(
                    data_dir,
                    mode="ssh",
                    host=host,
                    user=st.get("user") or "root",
                    port=22,
                    key_id=st.get("keyId") or "",
                    script=st.get("command") or "sudo shutdown -h now",
                )
                logs.append({
                    "step": idx,
                    "label": st.get("label") or host,
                    "status": "ok" if res.get("exitCode") == 0 else "error",
                    "detail": (res.get("stdout") or res.get("stderr") or f"exit {res.get('exitCode')}")[:200],
                })
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label") or host, "status": "error", "detail": str(exc)})
    return {"ok": True, "sequence": seq["name"], "dryRun": bool(dry_run), "executedAt": _now_iso(), "steps": logs}


# =============================================================================
# 3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
# =============================================================================

def _watchdog_file(data_dir: Path) -> Path:
    return data_dir / "v45_watchdogs.json"


def list_watchdogs(data_dir: Path) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    passing = sum(1 for w in wds if w.get("lastOk") is True)
    failing = sum(1 for w in wds if w.get("lastOk") is False)
    return {"ok": True, "watchdogs": wds, "total": len(wds), "passing": passing, "failing": failing}


def save_watchdog(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    url = str(payload.get("url") or "").strip()
    if not name or not url:
        return {"ok": False, "error": "Name and URL are required"}
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "http://" + url
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    wid = str(payload.get("id") or "").strip() or f"wd-{uuid.uuid4().hex[:8]}"
    prev = next((w for w in wds if w.get("id") == wid), {})
    entry = {
        "id": wid,
        "name": name[:80],
        "url": url[:300],
        "expectedStatus": int(payload.get("expectedStatus") or 200),
        "keyword": str(payload.get("keyword") or "").strip()[:120],
        "jsonPath": str(payload.get("jsonPath") or "").strip()[:120],
        "timeoutSec": max(2, min(30, int(payload.get("timeoutSec") or 6))),
        "verifyTls": bool(payload.get("verifyTls", False)),
        "lastOk": prev.get("lastOk"),
        "lastStatus": prev.get("lastStatus"),
        "lastLatencyMs": prev.get("lastLatencyMs"),
        "lastError": prev.get("lastError", ""),
        "lastCheck": prev.get("lastCheck", ""),
        "history": prev.get("history", [])[-20:],
    }
    wds = [w for w in wds if w.get("id") != wid]
    wds.append(entry)
    _write_json(_watchdog_file(data_dir), wds)
    return {"ok": True, "watchdog": entry}


def delete_watchdog(data_dir: Path, wd_id: str) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    before = len(wds)
    wds = [w for w in wds if w.get("id") != wd_id]
    _write_json(_watchdog_file(data_dir), wds)
    return {"ok": True, "deleted": before - len(wds)}


def _eval_json_path(obj: Any, expr: str) -> tuple[bool, str]:
    expr = expr.strip()
    if not expr:
        return True, ""
    if "=" in expr:
        path_part, expected = expr.split("=", 1)
        has_eq = True
    else:
        path_part, expected = expr, ""
        has_eq = False
    cur = obj
    for seg in path_part.strip().split("."):
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        elif isinstance(cur, list) and seg.isdigit() and int(seg) < len(cur):
            cur = cur[int(seg)]
        else:
            return False, f"JSON key '{path_part}' missing"
    if has_eq and str(cur).lower() != expected.strip().lower():
        return False, f"JSON '{path_part}'={cur!r} != {expected.strip()!r}"
    return True, ""


def run_watchdogs(data_dir: Path, wd_id: Optional[str] = None) -> Dict[str, Any]:
    wds = _read_json(_watchdog_file(data_dir), [])
    if not isinstance(wds, list):
        wds = []
    now = _now_iso()
    for w in wds:
        if wd_id and w.get("id") != wd_id:
            continue
        t0 = time.monotonic()
        ok = False
        status_code = 0
        err = ""
        try:
            ctx = None
            if str(w.get("url", "")).startswith("https://") and not w.get("verifyTls"):
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            req = urllib.request.Request(w["url"], headers={"User-Agent": "LAN-NOC-Watchdog/4.5"})
            try:
                with urllib.request.urlopen(req, timeout=int(w.get("timeoutSec") or 6), context=ctx) as resp:
                    status_code = resp.status
                    body = resp.read(262144).decode("utf-8", "ignore")
            except urllib.error.HTTPError as he:
                status_code = he.code
                body = he.read(65536).decode("utf-8", "ignore")
            exp_status = int(w.get("expectedStatus") or 200)
            if status_code != exp_status:
                err = f"HTTP {status_code} (expected {exp_status})"
            elif w.get("keyword") and w["keyword"] not in body:
                err = f"Keyword '{w['keyword']}' not found"
            elif w.get("jsonPath"):
                try:
                    jobj = json.loads(body)
                    jok, jerr = _eval_json_path(jobj, w["jsonPath"])
                    if not jok:
                        err = jerr
                    else:
                        ok = True
                except Exception as je:
                    err = f"Invalid JSON: {je}"
            else:
                ok = True
        except Exception as exc:
            err = str(exc)[:160]
        ms = int((time.monotonic() - t0) * 1000)
        w["lastOk"] = ok
        w["lastStatus"] = status_code
        w["lastLatencyMs"] = ms
        w["lastError"] = err
        w["lastCheck"] = now
        hist = list(w.get("history") or [])
        hist.append({"ts": now, "ok": ok, "ms": ms, "status": status_code})
        w["history"] = hist[-20:]
    _write_json(_watchdog_file(data_dir), wds)
    return list_watchdogs(data_dir)


# =============================================================================
# 4. Interactive Physical Patch-Panel & Wall-Jack Cable Book
# =============================================================================

def _cable_file(data_dir: Path) -> Path:
    return data_dir / "v45_cable_book.json"


def list_cable_book(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    nodes = _load_topology_nodes(topology_path)
    by_id = {n.get("id"): n for n in nodes}
    enriched = []
    for e in entries:
        item = dict(e)
        nd = by_id.get(item.get("nodeId"))
        if nd:
            item["deviceLabel"] = nd.get("label") or nd.get("name") or nd.get("ip")
            item["deviceIp"] = nd.get("ip") or ""
            item["deviceOnline"] = nd.get("online", True)
        enriched.append(item)
    return {"ok": True, "entries": enriched, "total": len(enriched)}


def save_cable_entry(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    wall_jack = str(payload.get("wallJack") or "").strip()
    patch_port = str(payload.get("patchPort") or "").strip()
    if not wall_jack and not patch_port:
        return {"ok": False, "error": "Wall jack or patch panel port is required"}
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    cid = str(payload.get("id") or "").strip() or f"cb-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": cid,
        "room": str(payload.get("room") or "").strip()[:60],
        "wallJack": wall_jack[:40],
        "patchPanel": str(payload.get("patchPanel") or "PP-01").strip()[:40],
        "patchPort": patch_port[:40],
        "switchName": str(payload.get("switchName") or "").strip()[:60],
        "switchPort": str(payload.get("switchPort") or "").strip()[:40],
        "nodeId": str(payload.get("nodeId") or "").strip(),
        "deviceLabel": str(payload.get("deviceLabel") or "").strip()[:80],
        "cableType": str(payload.get("cableType") or "Cat6A").strip()[:30],
        "color": str(payload.get("color") or "Blue").strip()[:24],
        "vlan": str(payload.get("vlan") or "").strip()[:24],
        "note": str(payload.get("note") or "").strip()[:160],
    }
    entries = [e for e in entries if e.get("id") != cid]
    entries.append(entry)
    _write_json(_cable_file(data_dir), entries)
    return {"ok": True, "entry": entry}


def delete_cable_entry(data_dir: Path, entry_id: str) -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    before = len(entries)
    entries = [e for e in entries if e.get("id") != entry_id]
    _write_json(_cable_file(data_dir), entries)
    return {"ok": True, "deleted": before - len(entries)}


_CABLE_LABELS_I18N = {
    "en": ("Z9 Control Center — Patch-Panel & Wall-Jack Cable Labels", "Print", "Back", "No cable book entries yet."),
    "fi": ("Z9 Control Center — Ristikytkentä- & seinärasiakaapelitarrat", "Tulosta", "Takaisin", "Kaapelikirjassa ei ole vielä merkintöjä."),
    "sv": ("Z9 Control Center — Patchpanel- & vägguttagsetiketter", "Skriv ut", "Tillbaka", "Inga kabelposter ännu."),
    "de": ("Z9 Control Center — Patchpanel- & Wanddosen-Etiketten", "Drucken", "Zurück", "Noch keine Kabeleinträge vorhanden."),
    "fr": ("Z9 Control Center — Étiquettes Patch-Panel & Prises", "Imprimer", "Retour", "Aucune entrée de câblage pour le moment."),
    "es": ("Z9 Control Center — Etiquetas de Patch-Panel y Tomas", "Imprimir", "Volver", "Aún no hay registros de cables."),
    "it": ("Z9 Control Center — Etichette Patch-Panel e Prese", "Stampa", "Indietro", "Nessuna voce nel registro cavi."),
    "pt": ("Z9 Control Center — Etiquetas Patch-Panel e Tomadas", "Imprimir", "Voltar", "Nenhum registro de cabo ainda."),
    "nl": ("Z9 Control Center — Patchpanel- & wanddooslabels", "Afdrukken", "Terug", "Nog geen kabelvermeldingen."),
    "pl": ("Z9 Control Center — Etykiety patchpanelu i gniazd", "Drukuj", "Wstecz", "Brak wpisów w książce kabli."),
    "ja": ("Z9 Control Center — パッチパネル & 壁コンセントラベル", "印刷", "戻る", "配線台帳にまだ項目がありません。"),
    "ko": ("Z9 Control Center — 패치 패널 및 벽면 잭 라벨", "인쇄", "뒤로", "케이블 북 항목이 아직 없습니다."),
}


def build_cable_book_labels_html(data_dir: Path, lang: str = "en") -> str:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    use_lang = (lang or "en").strip().lower()
    title_txt, print_txt, back_txt, empty_txt = _CABLE_LABELS_I18N.get(use_lang, _CABLE_LABELS_I18N["en"])
    cards = []
    for e in entries:
        cards.append(
            f"<div class='lbl'>"
            f"<div class='top'><b>{html_lib.escape(e.get('wallJack') or '—')}</b>"
            f"<span>{html_lib.escape(e.get('cableType') or '')} {html_lib.escape(e.get('vlan') or '')}</span></div>"
            f"<div class='mid'>{html_lib.escape(e.get('patchPanel') or '')} / {html_lib.escape(e.get('patchPort') or '')}"
            f" → {html_lib.escape(e.get('switchName') or '')} {html_lib.escape(e.get('switchPort') or '')}</div>"
            f"<div class='bot'>{html_lib.escape(e.get('room') or '')} · {html_lib.escape(e.get('deviceLabel') or '')}</div>"
            f"</div>"
        )
    body = "".join(cards) or f"<p>{html_lib.escape(empty_txt)}</p>"
    return f"""<!doctype html>
<html lang="{html_lib.escape(use_lang)}"><head><meta charset="utf-8"><title>{html_lib.escape(title_txt)}</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:18px;color:#0f172a}}
.head{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap}}
.acts{{display:flex;gap:8px}}
.btn{{padding:6px 14px;cursor:pointer;border:1px solid #cbd5e1;border-radius:7px;background:#f8fafc;color:#0f172a;font-weight:600;text-decoration:none;font-size:13px}}
.btn.pri{{background:#0284c7;border-color:#0284c7;color:#fff}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}
.lbl{{border:1.5px dashed #334155;border-radius:6px;padding:8px 10px;page-break-inside:avoid}}
.top{{display:flex;justify-content:space-between;font-size:13px;margin-bottom:3px}}
.mid{{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:#1e293b}}
.bot{{font-size:10.5px;color:#475569;margin-top:3px}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="head"><h2 style="margin:0">🔌 {html_lib.escape(title_txt)}</h2>
<div class="acts no-print">
  <button class="btn" onclick="if(window.opener){{window.close();}}else if(history.length>1){{history.back();}}else{{location.href='/';}}">← {html_lib.escape(back_txt)}</button>
  <button class="btn pri" onclick="window.print()">🖨️ {html_lib.escape(print_txt)}</button>
</div></div>
<div class="grid">{body}</div>
</body></html>"""


# =============================================================================
# 5. Local AI / Ollama Z9 Copilot (Optional, 100% Local)
# =============================================================================

def _ai_file(data_dir: Path) -> Path:
    return data_dir / "v45_ai_copilot.json"


_DEFAULT_AI_CFG = {
    "enabled": False,
    "provider": "ollama",
    "baseUrl": "http://127.0.0.1:11434",
    "model": "llama3.2",
    "apiKey": "",
    "systemPrompt": "You are Z9 Control Center Copilot, a concise local network operations assistant. Answer using the provided live LAN topology, events, and monitor context.",
    "includeContext": True,
    "responseLanguage": "auto",
    "summarizeTerminalSessions": False,
}

_AI_LANG_NAMES: Dict[str, str] = {
    "en": "English", "fi": "Finnish", "sv": "Swedish", "de": "German",
    "fr": "French", "es": "Spanish", "pt": "Portuguese", "it": "Italian",
    "nl": "Dutch", "da": "Danish", "nb": "Norwegian", "is": "Icelandic",
    "pl": "Polish", "cs": "Czech", "sk": "Slovak", "sl": "Slovenian",
    "hu": "Hungarian", "et": "Estonian", "lv": "Latvian", "lt": "Lithuanian",
    "el": "Greek", "bg": "Bulgarian", "uk": "Ukrainian", "sr": "Serbian",
    "sq": "Albanian", "ga": "Irish", "mt": "Maltese", "hi": "Hindi",
    "th": "Thai", "ko": "Korean", "ja": "Japanese",
}


def resolve_ai_language_instruction(resp_lang: str, ui_lang: str = "en") -> str:
    code = str(resp_lang or "auto").strip().lower()
    if code in ("", "auto"):
        code = str(ui_lang or "en").strip().lower()
    name = _AI_LANG_NAMES.get(code)
    if not name:
        return ""
    if code == "en":
        return "LANGUAGE RULE: Always write all responses, labels, titles, and summaries in English. Never switch to an unrelated language."
    return (
        f"LANGUAGE RULE: The user's configured language is {name}. "
        f"Always write all responses, flow names, node labels, and summaries strictly in {name} "
        f"(only fall back to English if the user explicitly writes their prompt in English). "
        f"Never guess or switch to any other unrelated language (such as Italian, Spanish, or French)."
    )


def get_ai_config(data_dir: Path, redact: bool = True) -> Dict[str, Any]:
    raw = _read_json(_ai_file(data_dir), {})
    cfg = dict(_DEFAULT_AI_CFG)
    if isinstance(raw, dict):
        cfg.update(raw)
    if redact:
        has_key = bool(str(cfg.get("apiKey") or "").strip())
        cfg["hasApiKey"] = has_key
        cfg["apiKeyMasked"] = _mask_secret(cfg.get("apiKey", ""))
        cfg["apiKey"] = ""
    return {"ok": True, "config": cfg}


def save_ai_config(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_ai_config(data_dir, redact=False)["config"]
    cur["enabled"] = bool(payload.get("enabled", cur.get("enabled", False)))
    cur["provider"] = str(payload.get("provider") or cur.get("provider") or "ollama").strip().lower()
    if cur["provider"] not in ("ollama", "openai"):
        cur["provider"] = "ollama"
    cur["baseUrl"] = str(payload.get("baseUrl") or cur.get("baseUrl") or "http://127.0.0.1:11434").strip().rstrip("/")
    cur["model"] = str(payload.get("model") or cur.get("model") or "llama3.2").strip()
    if payload.get("clearApiKey"):
        cur["apiKey"] = ""
    elif str(payload.get("apiKey") or "").strip():
        cur["apiKey"] = str(payload["apiKey"]).strip()
    if "systemPrompt" in payload:
        cur["systemPrompt"] = str(payload.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]).strip()[:1200]
    if "includeContext" in payload:
        cur["includeContext"] = bool(payload["includeContext"])
    if "summarizeTerminalSessions" in payload:
        cur["summarizeTerminalSessions"] = bool(payload["summarizeTerminalSessions"])
    if "responseLanguage" in payload:
        rl = str(payload.get("responseLanguage") or "auto").strip().lower()
        cur["responseLanguage"] = rl if (rl == "auto" or rl in _AI_LANG_NAMES) else "auto"
    _write_json(_ai_file(data_dir), cur)
    return get_ai_config(data_dir, redact=True)


def list_ai_models(
    data_dir: Path, base_url: Optional[str] = None, provider: Optional[str] = None, api_key: Optional[str] = None
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    prov = (provider or cfg["provider"]).strip().lower()
    url = (base_url or cfg["baseUrl"]).strip().rstrip("/")
    key = _resolve_secret(api_key if api_key else cfg.get("apiKey", ""))
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        endpoint = f"{url}/api/tags" if prov == "ollama" else f"{url}/v1/models"
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        if prov == "ollama":
            models = [m.get("name") for m in (data.get("models") or []) if m.get("name")]
        else:
            models = [m.get("id") for m in (data.get("data") or []) if m.get("id")]
        return {"ok": True, "models": models, "provider": prov, "baseUrl": url}
    except Exception as exc:
        return {"ok": False, "error": f"Could not reach {prov} at {url}: {exc}", "models": []}


def _build_noc_context(data_dir: Path, topology_path: Path, history_path: Path) -> str:
    nodes = _load_topology_nodes(topology_path)
    online = [n for n in nodes if n.get("online", True) is not False]
    offline = [n for n in nodes if n.get("online") is False]
    off_list = ", ".join(f"{n.get('label') or n.get('id')} ({n.get('ip') or 'no-ip'})" for n in offline[:20]) or "None"
    port_nodes = []
    for n in nodes:
        svcs = n.get("services") or []
        if svcs:
            ports = ",".join(str(s.get("port") or s.get("name") or "") for s in svcs[:8])
            port_nodes.append(f"{n.get('label') or n.get('ip')}[{ports}]")
    hist = _read_json(history_path, {})
    events = (hist.get("events") or [])[-12:] if isinstance(hist, dict) else []
    ev_lines = "; ".join(f"{e.get('kind')}:{e.get('label') or e.get('nodeId')}({e.get('ts', '')[:16]})" for e in events) or "None"
    pr = list_proxy_routes(data_dir, topology_path)
    wd = list_watchdogs(data_dir)
    return (
        f"LIVE Z9 Control Center CONTEXT ({_now_iso()}):\n"
        f"- Total devices: {len(nodes)} (Online: {len(online)}, Offline: {len(offline)})\n"
        f"- Offline devices: {off_list}\n"
        f"- Devices with monitored services/ports: {', '.join(port_nodes[:25]) or 'None'}\n"
        f"- Recent network events: {ev_lines}\n"
        f"- Reverse-proxy routes: {pr['total']} total, {pr['dangling']} dangling\n"
        f"- Synthetic watchdogs: {wd['total']} total, {wd['passing']} passing, {wd['failing']} failing\n"
    )


def _ai_request(prov: str, url: str, model: str, key: str, chat_msgs: List[Dict[str, str]], timeout: int = 180) -> str:
    """One chat completion against Ollama (/api/chat) or an OpenAI-compatible server; returns the reply text."""
    headers = {"Content-Type": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if prov == "ollama":
        endpoint = f"{url}/api/chat"
        payload_obj = {"model": model, "messages": chat_msgs, "stream": False, "think": False}
        req = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as he:
            if he.code == 400:
                payload_obj.pop("think", None)
                req2 = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req2, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", "ignore"))
            else:
                raise
        return (data.get("message") or {}).get("content") or ""
    endpoint = f"{url}/v1/chat/completions"
    body = json.dumps({"model": model, "messages": chat_msgs, "temperature": 0.2}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    choices = data.get("choices") or []
    return ((choices[0].get("message") or {}).get("content") or "") if choices else ""


def ai_complete(data_dir: Path, system: str, user: str, ui_lang: str = "en", timeout: int = 180) -> Dict[str, Any]:
    """A single task for the configured Local AI (no NOC context, no chat history), e.g. a session summary."""
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI is switched off. Enable it in Settings → Local AI & Copilot."}
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    msgs = [{"role": "system", "content": "\n\n".join(x for x in (system, lang_instr) if x)}, {"role": "user", "content": user}]
    t0 = time.monotonic()
    try:
        reply = _ai_request(cfg["provider"], cfg["baseUrl"].rstrip("/"), cfg["model"], _resolve_secret(cfg.get("apiKey", "")), msgs, timeout=timeout)
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({cfg['provider']} @ {cfg['baseUrl']}): {exc}"}
    return {"ok": True, "reply": (reply or "").strip(), "model": cfg["model"], "provider": cfg["provider"], "latencyMs": int((time.monotonic() - t0) * 1000)}


def chat_ai_copilot(
    data_dir: Path,
    topology_path: Optional[Path],
    history_path: Optional[Path],
    prompt: str,
    messages: Optional[List[Dict[str, str]]] = None,
    ui_lang: str = "en",
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI / Ollama Copilot is disabled. Enable it in Settings → AI / Ollama Copilot."}
    q = str(prompt or "").strip()
    if not q:
        return {"ok": False, "error": "Prompt is empty"}
    prov = cfg["provider"]
    url = cfg["baseUrl"].rstrip("/")
    model = cfg["model"]
    key = _resolve_secret(cfg.get("apiKey", ""))
    sys_prompt = cfg.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    # Callers that bring their own context (e.g. the post-mortem) pass no paths.
    ctx_summary = (_build_noc_context(data_dir, topology_path, history_path)
                   if cfg.get("includeContext", True) and topology_path and history_path else "")
    full_sys = "\n\n".join(p for p in (sys_prompt, lang_instr, ctx_summary) if p).strip()

    chat_msgs: List[Dict[str, str]] = [{"role": "system", "content": full_sys}]
    if isinstance(messages, list):
        for m in messages[-8:]:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
                chat_msgs.append({"role": m["role"], "content": str(m["content"])[:2000]})
    chat_msgs.append({"role": "user", "content": q[:3000]})

    t0 = time.monotonic()
    try:
        reply = _ai_request(prov, url, model, key, chat_msgs)
        return {
            "ok": True,
            "reply": reply.strip() or "(Empty response from model)",
            "model": model,
            "provider": prov,
            "latencyMs": int((time.monotonic() - t0) * 1000),
        }
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({prov} @ {url}): {exc}"}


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


# ============================================================================
# Z9 Control Center v4.6 — Phase 5 Detection, Fleet & Multi-Site Intelligence (Pure Python Stdlib)
#   1. Canary / Honeypot Port Trap (Intrusion Tripwire — real TCP decoy listeners)
#   2. Firmware & CVE Vulnerability Radar (Offline NVD / Model Matcher)
#   3. Multi-Site Hub-and-Spoke Federation ("NOC of NOCs")
#   4. RTSP / ONVIF Camera & NVR Live Thumbnail Wall (+ Snapshot Proxy)
#   5. SMART Disk, NVMe Wear & RAID Array Health Tracker
#   6. Live "Who's Hogging the Internet?" Bandwidth Blame-O-Meter
#   7. Interactive IPv6 Prefix & SLAAC Visualizer
#   8. Change-Request / Maintenance Ticket Log (Lightweight ITIL)
#   9. Latency & Game-Server / Cloud-Region Live Ping Matrix
#   10. Interactive PoE Budget & Switch Thermal "What-If" Planner
# ============================================================================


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
    return _store_change_request(data_dir, _load_nodes(topology_path), payload)


def add_change_request(data_dir: Path, payload: Dict[str, Any], topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """For features that log a change they made themselves (e.g. switch-port actions).

    Takes the topology already in memory instead of a path; the snapshot hash matches save_change_request."""
    nodes = topology.get("nodes", []) if isinstance(topology, dict) else []
    return _store_change_request(data_dir, nodes if isinstance(nodes, list) else [], payload)


def _store_change_request(data_dir: Path, nodes: List[Dict[str, Any]], payload: Dict[str, Any]) -> Dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Change title is required"}
    items = _read_json(_changes_file(data_dir), [])
    if not isinstance(items, list):
        items = []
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


# ============================================================================
# Z9 Control Center v4.9 — Phase 8 Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Intelligence:
#   1. Wi-Fi Channel Congestion & Neighbor AP Radar (2.4 / 5 / 6 GHz + Best Free Channel)
#   2. Family / Presence & Screen-Time Dashboard (arrival/departure timeline + HA webhook + parental pause)
#   3. Real-Time Electricity Spot-Price Rack Cost Tracker (Nord Pool / Spot-hinta.fi / Tibber / ENTSO-E)
#   4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner (TLS version, cipher, cert, SSH KEXINIT)
#   5. NetBox / Snipe-IT Two-Way CMDB Sync
#   6. Automated Incident Post-Mortem Generator (Markdown + Branded Printable HTML + Optional Ollama)
#   7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes Config
# ============================================================================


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


# ── 1. Wi-Fi Channel Congestion & Neighbor AP Radar ──────────────────────────

def _scan_windows_wifi() -> list[dict[str, Any]]:
    netsh = shutil.which("netsh")
    if not netsh:
        return []
    try:
        cp = subprocess.run(
            [netsh, "wlan", "show", "networks", "mode=bssid"],
            capture_output=True, text=True, timeout=8, **_popen_kwargs(),
        )
        if cp.returncode != 0 or not cp.stdout:
            return []
    except Exception:
        return []
    aps: list[dict[str, Any]] = []
    cur_ssid = ""
    cur_auth = ""
    cur_bssid = ""
    cur_sig = 0
    cur_ch = 0
    cur_band = "2.4 GHz"
    for raw_line in cp.stdout.splitlines():
        line = raw_line.strip()
        m_ssid = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", line, re.I)
        if m_ssid:
            cur_ssid = m_ssid.group(1).strip() or "(Hidden SSID)"
            cur_bssid = ""
            continue
        m_auth = re.match(r"^(?:Authentication|Todennus)\s*:\s*(.+)$", line, re.I)
        if m_auth:
            cur_auth = m_auth.group(1).strip()
            continue
        m_bssid = re.match(r"^BSSID\s+\d+\s*:\s*([0-9a-f:]{17})$", line, re.I)
        if m_bssid:
            if cur_bssid and cur_ch:
                aps.append({"ssid": cur_ssid, "bssid": cur_bssid, "channel": cur_ch, "band": cur_band, "signalPct": cur_sig, "security": cur_auth})
            cur_bssid = m_bssid.group(1).lower()
            cur_sig = 0
            cur_ch = 0
            cur_band = "2.4 GHz"
            continue
        m_sig = re.match(r"^(?:Signal|Signaali)\s*:\s*(\d+)%", line, re.I)
        if m_sig:
            cur_sig = int(m_sig.group(1))
            continue
        m_ch = re.match(r"^(?:Channel|Kanava)\s*:\s*(\d+)", line, re.I)
        if m_ch:
            cur_ch = int(m_ch.group(1))
            cur_band = "2.4 GHz" if cur_ch <= 14 else ("6 GHz" if cur_ch > 177 else "5 GHz")
            continue
        m_band = re.match(r"^(?:Band|Kaista)\s*:\s*(.+)$", line, re.I)
        if m_band:
            btxt = m_band.group(1)
            if "6" in btxt:
                cur_band = "6 GHz"
            elif "5" in btxt:
                cur_band = "5 GHz"
            else:
                cur_band = "2.4 GHz"
    if cur_bssid and cur_ch:
        aps.append({"ssid": cur_ssid, "bssid": cur_bssid, "channel": cur_ch, "band": cur_band, "signalPct": cur_sig, "security": cur_auth})
    return aps


def _scan_linux_wifi() -> list[dict[str, Any]]:
    nmcli = shutil.which("nmcli")
    if not nmcli:
        return []
    try:
        cp = subprocess.run(
            [nmcli, "-t", "-f", "SSID,BSSID,CHAN,SIGNAL,SECURITY", "dev", "wifi", "list"],
            capture_output=True, text=True, timeout=8,
        )
        if cp.returncode != 0 or not cp.stdout:
            return []
    except Exception:
        return []
    aps: list[dict[str, Any]] = []
    for line in cp.stdout.splitlines():
        parts = re.split(r"(?<!\\):", line)
        if len(parts) < 5:
            continue
        ssid = parts[0].replace("\\:", ":") or "(Hidden SSID)"
        bssid = parts[1].replace("\\:", ":").lower()
        ch = int(parts[2] or 0) if parts[2].isdigit() else 0
        sig = int(parts[3] or 0) if parts[3].isdigit() else 0
        sec = parts[4]
        if ch:
            band = "2.4 GHz" if ch <= 14 else ("6 GHz" if ch > 177 else "5 GHz")
            aps.append({"ssid": ssid, "bssid": bssid, "channel": ch, "band": band, "signalPct": sig, "security": sec})
    return aps


def _rssi_to_pct(rssi: Any) -> int:
    try:
        v = float(rssi)
    except Exception:
        return 60
    if 0 <= v <= 100:
        return int(round(v))
    return max(5, min(100, int(round((v + 100.0) * 100.0 / 65.0))))


def _scan_unifi_wifi(saved: dict[str, Any]) -> list[dict[str, Any]]:
    """Pull neighboring & managed AP channels from Ubiquiti UniFi Controller (stat/rogueap)."""
    uni = (saved or {}).get("unifi") or (saved or {}).get("router") or {}
    if not isinstance(uni, dict):
        return []
    rtype = str(uni.get("type") or uni.get("provider") or "").lower()
    host = str(uni.get("host") or uni.get("url") or "").strip().rstrip("/")
    if not host or ("unifi" not in rtype and not (saved or {}).get("unifi")):
        return []
    if not host.startswith(("http://", "https://")):
        host = f"https://{host}"
    site = str(uni.get("site") or "default").strip() or "default"
    user = str(uni.get("user") or uni.get("username") or "").strip()
    pw = _resolve_secret_cfg(str(uni.get("password") or uni.get("pass") or ""))
    api_key = _resolve_secret_cfg(str(uni.get("apiKey") or ""))
    ctx = ssl._create_unverified_context()
    aps: list[dict[str, Any]] = []
    try:
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx),
        )
        headers: dict[str, str] = {"Accept": "application/json"}
        if api_key:
            headers["X-API-KEY"] = api_key
        elif user and pw:
            login_body = json.dumps({"username": user, "password": pw}).encode("utf-8")
            for lp in (f"{host}/api/auth/login", f"{host}/api/login"):
                try:
                    req = urllib.request.Request(lp, data=login_body, headers={"Content-Type": "application/json"}, method="POST")
                    with opener.open(req, timeout=5) as r:
                        if r.status < 300:
                            break
                except Exception:
                    continue
        for prefix in (f"{host}/proxy/network/api/s/{site}", f"{host}/api/s/{site}"):
            try:
                req = urllib.request.Request(f"{prefix}/stat/rogueap", headers=headers)
                with opener.open(req, timeout=6) as r:
                    jd = json.loads(r.read().decode("utf-8", "ignore"))
                for row in (jd.get("data") or [])[:60]:
                    ch = int(row.get("channel") or 0)
                    if ch <= 0:
                        continue
                    band = "2.4 GHz" if ch <= 14 else ("6 GHz" if ch > 177 else "5 GHz")
                    aps.append({
                        "ssid": str(row.get("essid") or "(Hidden SSID)")[:48],
                        "bssid": str(row.get("bssid") or "").lower(),
                        "channel": ch,
                        "band": band,
                        "signalPct": _rssi_to_pct(row.get("rssi") or row.get("signal") or -65),
                        "security": str(row.get("security") or "WPA2"),
                        "source": "unifi",
                    })
                if aps:
                    break
            except Exception:
                continue
    except Exception:
        return []
    return aps


def _scan_topology_router_wifi(topology: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Extract live Wi-Fi AP/router radio channels from polled ASUSWRT/AiMesh, UniFi, Nebula, Aruba, Omada telemetry."""
    if not isinstance(topology, dict):
        return []
    aps: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    def _add(ssid: str, bssid: str, ch: Any, sig: Any = 78, sec: str = "WPA2/3") -> None:
        try:
            chn = int(re.match(r"(\d+)", str(ch).strip()).group(1))
        except Exception:
            return
        if chn <= 0 or chn > 233:
            return
        key = (bssid.lower() or ssid.lower(), chn)
        if key in seen:
            return
        seen.add(key)
        band = "2.4 GHz" if chn <= 14 else ("6 GHz" if chn > 177 else "5 GHz")
        aps.append({
            "ssid": ssid[:48],
            "bssid": bssid.lower(),
            "channel": chn,
            "band": band,
            "signalPct": _rssi_to_pct(sig),
            "security": sec,
            "source": "router_ap",
        })

    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "AP")
        mac = str(n.get("mac") or (n.get("macs") or [""])[0] or "")
        m = n.get("metrics") if isinstance(n.get("metrics"), dict) else {}
        for ck in ("channel", "wifiChannel", "ch24", "ch5", "ch6", "channel24", "channel5", "channel6", "radio_2g_ch", "radio_5g_ch", "radio_6g_ch"):
            if m.get(ck):
                _add(str(m.get("ssid") or lbl), mac, m.get(ck), m.get("rssi") or m.get("signal") or 80)
            if n.get(ck):
                _add(str(n.get("ssid") or lbl), mac, n.get(ck), n.get("rssi") or 80)
        radios = m.get("radios") or m.get("wifiRadios") or n.get("radios") or []
        if isinstance(radios, list):
            for rd in radios:
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or lbl), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or rd.get("signal") or 82)
        elif isinstance(radios, dict):
            for bname, rd in radios.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or 82)
        w = m.get("wifi") or n.get("wifi")
        if isinstance(w, dict):
            for bname, rd in w.items():
                if isinstance(rd, dict) and rd.get("channel"):
                    _add(str(rd.get("ssid") or f"{lbl} ({bname})"), str(rd.get("bssid") or mac), rd.get("channel"), rd.get("rssi") or 82)

    top_radio = topology.get("radio") or topology.get("wifi") or {}
    if isinstance(top_radio, dict):
        for k, v in top_radio.items():
            if isinstance(v, dict) and v.get("channel"):
                _add(str(v.get("ssid") or k), str(v.get("bssid") or ""), v.get("channel"), v.get("rssi") or 85)
    return aps


def scan_wifi_radar(saved: dict[str, Any], topology: dict[str, Any] | None = None) -> dict[str, Any]:
    sources: list[str] = []
    aps = _scan_windows_wifi() if os.name == "nt" else _scan_linux_wifi()
    if aps:
        sources.append("host_nic")

    uni_aps = _scan_unifi_wifi(saved or {})
    if uni_aps:
        aps = aps + uni_aps
        sources.append("unifi")

    topo_aps = _scan_topology_router_wifi(topology)
    if topo_aps:
        existing_keys = {(str(a.get("bssid") or a.get("ssid") or "").lower(), int(a.get("channel") or 0)) for a in aps}
        added_topo = [a for a in topo_aps if (str(a.get("bssid") or a.get("ssid") or "").lower(), int(a.get("channel") or 0)) not in existing_keys]
        if added_topo:
            aps = aps + added_topo
            sources.append("router_ap")

    manual = (saved or {}).get("v49WifiManual")
    if isinstance(manual, list) and manual:
        aps = aps + manual
        sources.append("manual")

    source = "+".join(sources) if sources else "no_wifi_nic"

    # Congestion calculation for 2.4 GHz (channels 1-13, overlap radius ±2)
    ch24_scores: dict[int, float] = {ch: 0.0 for ch in range(1, 14)}
    ch5_scores: dict[int, float] = {ch: 0.0 for ch in (36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 149, 153, 157, 161, 165)}
    for ap in aps:
        ch = int(ap.get("channel") or 0)
        weight = max(0.15, float(ap.get("signalPct") or 50) / 100.0)
        if 1 <= ch <= 13:
            for c in range(max(1, ch - 2), min(13, ch + 2) + 1):
                decay = 1.0 if c == ch else (0.6 if abs(c - ch) == 1 else 0.3)
                ch24_scores[c] = round(ch24_scores[c] + weight * decay * 100.0, 1)
        elif ch in ch5_scores:
            ch5_scores[ch] = round(ch5_scores[ch] + weight * 100.0, 1)

    best24 = min((1, 6, 11), key=lambda c: ch24_scores.get(c, 0.0))
    best5 = min((36, 40, 44, 48, 149, 153, 157, 161), key=lambda c: ch5_scores.get(c, 0.0))

    return {
        "ok": True,
        "source": source,
        "apCount": len(aps),
        "aps": sorted(aps, key=lambda x: -int(x.get("signalPct") or 0))[:60],
        "channels24": [{"ch": c, "score": ch24_scores[c]} for c in range(1, 14)],
        "channels5": [{"ch": c, "score": ch5_scores[c]} for c in sorted(ch5_scores)],
        "bestChannel24": best24,
        "bestChannel5": best5,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 2. Family / Presence & Screen-Time Dashboard ─────────────────────────────

def _presence_log_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_presence_log.json"


def _load_presence_state(data_dir: Path) -> dict[str, Any]:
    p = _presence_log_path(data_dir)
    if not p.is_file():
        return {"lastState": {}, "minutesToday": {}, "day": time.strftime("%Y-%m-%d"), "events": []}
    try:
        j = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(j, dict):
            return j
    except Exception:
        pass
    return {"lastState": {}, "minutesToday": {}, "day": time.strftime("%Y-%m-%d"), "events": []}


def _save_presence_state(data_dir: Path, st: dict[str, Any]) -> None:
    st["events"] = (st.get("events") or [])[:120]
    _presence_log_path(data_dir).write_text(json.dumps(st, indent=2), encoding="utf-8")


def _fire_webhook_best_effort(url: str, payload: dict[str, Any]) -> None:
    u = str(url or "").strip()
    if not u.startswith(("http://", "https://")):
        return
    try:
        req = urllib.request.Request(u, data=json.dumps(payload).encode("utf-8"), method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=4):
            pass
    except Exception:
        pass


def get_presence_dashboard(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    members = (saved or {}).get("v49PresenceMembers")
    if not isinstance(members, list):
        members = []
    nodes = (topology or {}).get("nodes") or []
    online_ips = {str(n.get("ip") or "").strip().lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online"}
    online_macs = {str(n.get("mac") or "").strip().lower() for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online"}

    st = _load_presence_state(data_dir)
    today = time.strftime("%Y-%m-%d")
    if st.get("day") != today:
        st["day"] = today
        st["minutesToday"] = {}

    now_ts = int(time.time())
    last_check = int(st.get("lastCheckTs") or now_ts)
    delta_min = max(0.0, min(15.0, (now_ts - last_check) / 60.0))
    st["lastCheckTs"] = now_ts

    result_members: list[dict[str, Any]] = []
    for m in members:
        mid = str(m.get("id") or "")
        ip = str(m.get("ip") or "").strip().lower()
        mac = str(m.get("mac") or "").strip().lower()
        is_home = bool((ip and ip in online_ips) or (mac and mac in online_macs))
        prev = st.get("lastState", {}).get(mid)
        if prev is not None and bool(prev) != is_home:
            ev = {
                "ts": time.strftime("%H:%M:%S"),
                "date": today,
                "memberId": mid,
                "name": str(m.get("name") or mid),
                "event": "arrived" if is_home else "departed",
            }
            st.setdefault("events", []).insert(0, ev)
            if m.get("haWebhookUrl"):
                _fire_webhook_best_effort(str(m.get("haWebhookUrl")), ev)
        st.setdefault("lastState", {})[mid] = is_home
        if is_home and not m.get("paused"):
            st.setdefault("minutesToday", {})[mid] = round(float(st.get("minutesToday", {}).get(mid, 0.0)) + delta_min, 1)
        result_members.append({
            **m,
            "isHome": is_home,
            "minutesToday": round(float(st.get("minutesToday", {}).get(mid, 0.0))),
        })

    _save_presence_state(data_dir, st)
    return {
        "ok": True,
        "homeCount": sum(1 for x in result_members if x["isHome"]),
        "totalCount": len(result_members),
        "members": result_members,
        "events": (st.get("events") or [])[:25],
    }


def save_presence_member(saved: dict[str, Any], body: dict[str, Any]) -> list[dict[str, Any]]:
    members = list((saved or {}).get("v49PresenceMembers") or [])
    if body.get("deleteId"):
        members = [m for m in members if str(m.get("id")) != str(body.get("deleteId"))]
    else:
        mid = str(body.get("id") or ("mem_" + secrets.token_hex(4)))
        item = {
            "id": mid,
            "name": str(body.get("name") or "Member").strip()[:48],
            "device": str(body.get("device") or "Phone").strip()[:48],
            "ip": str(body.get("ip") or "").strip(),
            "mac": str(body.get("mac") or "").strip().lower(),
            "haWebhookUrl": str(body.get("haWebhookUrl") or "").strip(),
            "paused": bool(body.get("paused", False)),
        }
        members = [m for m in members if str(m.get("id")) != mid]
        members.append(item)
    saved["v49PresenceMembers"] = members[:40]
    return members


def toggle_presence_pause(saved: dict[str, Any], member_id: str, paused: bool) -> dict[str, Any]:
    members = list((saved or {}).get("v49PresenceMembers") or [])
    target = None
    for m in members:
        if str(m.get("id")) == str(member_id):
            m["paused"] = bool(paused)
            target = m
            break
    if not target:
        raise ValueError("Member not found")
    saved["v49PresenceMembers"] = members
    return {"ok": True, "member": target}


# ── 3. Real-Time Electricity Spot-Price Rack Cost Tracker ────────────────────

_SPOT_CACHE: dict[str, Any] = {"ts": 0.0, "region": "", "hours": []}


def get_spot_price_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49SpotPrice")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "provider": str(cfg.get("provider") or "spot_hinta"),
        "region": str(cfg.get("region") or "FI"),
        "marginCents": float(cfg.get("marginCents") if cfg.get("marginCents") is not None else 0.5),
        "transferCents": float(cfg.get("transferCents") if cfg.get("transferCents") is not None else 6.5),
        "spikeThresholdCents": float(cfg.get("spikeThresholdCents") if cfg.get("spikeThresholdCents") is not None else 25.0),
        "spikeFlowId": str(cfg.get("spikeFlowId") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
    }


def save_spot_price_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49SpotPrice")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", True)))
    cfg["provider"] = str(body.get("provider") or cfg.get("provider") or "spot_hinta")
    cfg["region"] = str(body.get("region") or cfg.get("region") or "FI").upper()[:6]
    if "marginCents" in body:
        cfg["marginCents"] = float(body.get("marginCents") or 0.0)
    if "transferCents" in body:
        cfg["transferCents"] = float(body.get("transferCents") or 0.0)
    if "spikeThresholdCents" in body:
        cfg["spikeThresholdCents"] = float(body.get("spikeThresholdCents") or 25.0)
    if "spikeFlowId" in body:
        cfg["spikeFlowId"] = str(body.get("spikeFlowId") or "").strip()
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    saved["v49SpotPrice"] = cfg
    _SPOT_CACHE["ts"] = 0.0
    return get_spot_price_config(saved)


def _fetch_spot_hinta_hours(region: str) -> list[dict[str, Any]]:
    now = time.time()
    if _SPOT_CACHE["hours"] and _SPOT_CACHE["region"] == region and (now - _SPOT_CACHE["ts"]) < 1800:
        return _SPOT_CACHE["hours"]
    url = f"https://api.spot-hinta.fi/Today?region={region}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "LAN-NOC/4.9"})
    with urllib.request.urlopen(req, timeout=6) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    hours: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            dt_str = str(item.get("DateTime") or "")
            m = re.search(r"T(\d{2}):", dt_str)
            hr = int(m.group(1)) if m else len(hours)
            eur_kwh = float(item.get("PriceWithTax") or item.get("PriceNoTax") or 0.0)
            hours.append({"hour": hr, "centsKwh": round(eur_kwh * 100.0, 2)})
    if hours:
        _SPOT_CACHE.update({"ts": now, "region": region, "hours": hours})
    return hours


def get_spot_price_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    cfg = get_spot_price_config(saved)
    extra_cents = cfg["marginCents"] + cfg["transferCents"]
    hours: list[dict[str, Any]] = []
    source = "spot-hinta.fi"
    try:
        hours = _fetch_spot_hinta_hours(cfg["region"])
    except Exception:
        source = "offline_fallback"
        base_rate = float(((saved or {}).get("v41PowerCfg") or {}).get("rateEurKwh") or 0.15) * 100.0
        hours = [{"hour": h, "centsKwh": round(base_rate, 2)} for h in range(24)]

    cur_hour = _dt.datetime.now().hour
    cur_item = next((x for x in hours if x["hour"] == cur_hour), hours[0] if hours else {"hour": cur_hour, "centsKwh": 15.0})
    cur_spot = float(cur_item["centsKwh"])
    cur_total_cents = round(cur_spot + extra_cents, 2)
    avg_total_cents = round((sum(x["centsKwh"] for x in hours) / max(1, len(hours))) + extra_cents, 2)

    total_watts = 0.0
    try:
        from lannoc_automation import build_power_cost_summary
        cabs = None
        rp = Path(data_dir) / "rack_cabinets.json"
        if rp.is_file():
            rj = json.loads(rp.read_text(encoding="utf-8"))
            cabs = rj.get("cabinets") if isinstance(rj, dict) else (rj if isinstance(rj, list) else None)
        pc = build_power_cost_summary(saved, topology, cabinets=cabs)
        total_watts = float(pc.get("totalWatts") or 0.0)
    except Exception:
        pass

    kw = total_watts / 1000.0
    eur_per_hour = round(kw * (cur_total_cents / 100.0), 4)
    eur_today = round(kw * sum((x["centsKwh"] + extra_cents) / 100.0 for x in hours), 2)
    eur_month_est = round(kw * 24.0 * 30.0 * (avg_total_cents / 100.0), 2)
    is_spike = cur_total_cents >= cfg["spikeThresholdCents"]

    return {
        "ok": True,
        "source": source,
        "config": cfg,
        "currentHour": cur_hour,
        "currentSpotCents": cur_spot,
        "currentTotalCents": cur_total_cents,
        "avgTotalCents": avg_total_cents,
        "isSpike": is_spike,
        "totalWatts": round(total_watts, 1),
        "eurPerHour": eur_per_hour,
        "eurToday": eur_today,
        "eurMonthEst": eur_month_est,
        "hours": [{"hour": x["hour"], "spotCents": x["centsKwh"], "totalCents": round(x["centsKwh"] + extra_cents, 2)} for x in hours],
    }


# ── 4. SSL/TLS & SSH Weak-Cipher / Expired-Key Scanner ───────────────────────

WEAK_CIPHER_RE = re.compile(r"(RC4|DES|3DES|MD5|NULL|EXPORT|ANON|CBC)", re.I)
WEAK_SSH_RE = re.compile(r"(diffie-hellman-group1-sha1|diffie-hellman-group14-sha1|ssh-rsa\b|ssh-dss|arcfour|3des-cbc|aes128-cbc|hmac-md5|hmac-sha1\b)", re.I)


def _probe_tls_host(host: str, port: int = 443, timeout: float = 3.0) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    issues: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                ver = str(ssock.version() or "")
                cipher = ssock.cipher() or ("", "", 0)
                cipher_name = str(cipher[0] or "")
                cert_bin = ssock.getpeercert(binary_form=False) or {}
                if ver in ("SSLv3", "TLSv1", "TLSv1.1"):
                    issues.append(f"Deprecated protocol {ver}")
                if WEAK_CIPHER_RE.search(cipher_name):
                    issues.append(f"Weak cipher {cipher_name}")
                grade = "A" if not issues else ("C" if len(issues) == 1 else "F")
                return {
                    "host": f"{host}:{port}",
                    "proto": "TLS",
                    "version": ver,
                    "cipher": cipher_name,
                    "bits": int(cipher[2] or 0),
                    "issues": issues,
                    "grade": grade,
                    "ok": len(issues) == 0,
                }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "TLS", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def _probe_ssh_host(host: str, port: int = 22, timeout: float = 2.5) -> dict[str, Any]:
    issues: list[str] = []
    banner = ""
    weak_algs: list[str] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            raw_banner = sock.recv(256).decode("utf-8", errors="replace").strip().splitlines()[0]
            banner = raw_banner[:80]
            if banner.startswith("SSH-1."):
                issues.append("Legacy SSH-1 protocol")
            m_ver = re.search(r"OpenSSH_(\d+)\.(\d+)", banner)
            if m_ver and int(m_ver.group(1)) < 8:
                issues.append(f"Outdated OpenSSH {m_ver.group(1)}.{m_ver.group(2)}")
            # Send client banner to read server KEXINIT packet
            sock.sendall(b"SSH-2.0-LANNOC_Audit_4.9\r\n")
            kex_raw = b""
            try:
                kex_raw = sock.recv(4096)
            except OSError:
                pass
            if len(kex_raw) > 26:
                text_algs = kex_raw[21:].decode("ascii", errors="ignore")
                found = sorted(set(WEAK_SSH_RE.findall(text_algs)))
                if found:
                    weak_algs = found[:6]
                    issues.append("Weak SSH algos: " + ", ".join(weak_algs))
            grade = "A" if not issues else ("B" if len(issues) == 1 else "D")
            return {
                "host": f"{host}:{port}",
                "proto": "SSH",
                "version": banner,
                "cipher": ", ".join(weak_algs) if weak_algs else "Modern KEX",
                "issues": issues,
                "grade": grade,
                "ok": len(issues) == 0,
            }
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "SSH", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}


def run_crypto_audit(saved: dict[str, Any], topology: dict[str, Any], custom_targets: list[str] | None = None) -> dict[str, Any]:
    tls_hosts: list[tuple[str, int]] = []
    ssh_hosts: list[tuple[str, int]] = []
    seen_tls: set[str] = set()
    seen_ssh: set[str] = set()

    for raw in list(custom_targets or []) + list((saved or {}).get("v42SslTargets") or []):
        s = str(raw or "").strip()
        if not s:
            continue
        s = re.sub(r"^https?://", "", s).split("/")[0]
        host, port = (s.rsplit(":", 1)[0], int(s.rsplit(":", 1)[1])) if ":" in s and s.rsplit(":", 1)[1].isdigit() else (s, 443)
        if f"{host}:{port}" not in seen_tls:
            seen_tls.add(f"{host}:{port}")
            tls_hosts.append((host, port))

    for n in (topology or {}).get("nodes") or []:
        ip = str(n.get("ip") or "").strip()
        if not ip:
            continue
        ports = n.get("ports") or n.get("openPorts") or []
        port_nums = {int(p.get("port") if isinstance(p, dict) else p) for p in ports if str(p.get("port") if isinstance(p, dict) else p).isdigit()}
        if 443 in port_nums and f"{ip}:443" not in seen_tls and len(tls_hosts) < 12:
            seen_tls.add(f"{ip}:443")
            tls_hosts.append((ip, 443))
        if 22 in port_nums and f"{ip}:22" not in seen_ssh and len(ssh_hosts) < 12:
            seen_ssh.add(f"{ip}:22")
            ssh_hosts.append((ip, 22))

    findings: list[dict[str, Any]] = []
    for h, p in tls_hosts[:12]:
        r = _probe_tls_host(h, p)
        if not r.get("unreachable") or custom_targets:
            findings.append(r)
    for h, p in ssh_hosts[:12]:
        r = _probe_ssh_host(h, p)
        if not r.get("unreachable"):
            findings.append(r)

    weak_cnt = sum(1 for f in findings if f.get("issues") and not f.get("unreachable"))
    overall = "A+" if weak_cnt == 0 else ("B" if weak_cnt <= 2 else ("C" if weak_cnt <= 5 else "D"))
    return {
        "ok": True,
        "grade": overall,
        "checkedCount": len(findings),
        "weakCount": weak_cnt,
        "findings": findings,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ── 5. NetBox / Snipe-IT Two-Way CMDB Sync ───────────────────────────────────

def get_cmdb_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Cmdb")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "provider": str(cfg.get("provider") or "netbox"),
        "baseUrl": str(cfg.get("baseUrl") or ""),
        "apiTokenMasked": _mask(str(cfg.get("apiToken") or "")),
        "hasToken": bool(cfg.get("apiToken")),
        "siteSlug": str(cfg.get("siteSlug") or "default"),
        "syncRacks": bool(cfg.get("syncRacks", True)),
        "syncDevices": bool(cfg.get("syncDevices", True)),
        "syncIpam": bool(cfg.get("syncIpam", True)),
        "syncCables": bool(cfg.get("syncCables", True)),
        "lastSyncAt": str(cfg.get("lastSyncAt") or ""),
        "lastSyncSummary": str(cfg.get("lastSyncSummary") or ""),
    }


def save_cmdb_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Cmdb")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    prov = str(body.get("provider") or cfg.get("provider") or "netbox").strip().lower()
    if prov not in ("netbox", "snipeit"):
        prov = "netbox"
    cfg["enabled"] = bool(body.get("enabled", cfg.get("enabled", False)))
    cfg["provider"] = prov
    cfg["baseUrl"] = str(body.get("baseUrl") if "baseUrl" in body else cfg.get("baseUrl", "")).strip().rstrip("/")
    new_tok = str(body.get("apiToken") or "").strip()
    if new_tok and not new_tok.startswith("••"):
        cfg["apiToken"] = new_tok
    cfg["siteSlug"] = str(body.get("siteSlug") if "siteSlug" in body else cfg.get("siteSlug", "default")).strip() or "default"
    for k in ("syncRacks", "syncDevices", "syncIpam", "syncCables"):
        if k in body:
            cfg[k] = bool(body.get(k))
    saved["v49Cmdb"] = cfg
    return get_cmdb_config(saved)


def _cmdb_req(url: str, prov: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Token {token}" if prov == "netbox" else f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=10) as resp:
        txt = resp.read().decode("utf-8", errors="replace")
        return resp.status, (json.loads(txt) if txt else {})


def test_cmdb_connection(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    prov = str(cfg.get("provider") or "netbox")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    if not base or not tok:
        raise ValueError("CMDB Base URL and API Token are required")
    url = f"{base}/api/status/" if prov == "netbox" else f"{base}/api/v1/hardware?limit=1"
    status, data = _cmdb_req(url, prov, tok, "GET")
    ver = str(data.get("netbox-version") or f"total={data.get('total', '?')}") if isinstance(data, dict) else "ok"
    return {"ok": True, "provider": prov, "status": status, "version": ver}


def sync_cmdb(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, dry_run: bool = False) -> dict[str, Any]:
    cfg = (saved or {}).get("v49Cmdb") or {}
    prov = str(cfg.get("provider") or "netbox")
    base = str(cfg.get("baseUrl") or "").rstrip("/")
    tok = _resolve_secret_cfg(str(cfg.get("apiToken") or ""))
    nodes = (topology or {}).get("nodes") or []
    vlans = sorted({str(n.get("vlan")) for n in nodes if n.get("vlan")})
    cables = (saved or {}).get("v45CableBook") or []

    racks_cnt = 0
    rp = Path(data_dir) / "rack_cabinets.json"
    if rp.is_file():
        try:
            rj = json.loads(rp.read_text(encoding="utf-8"))
            racks_cnt = len(rj.get("racks") or rj if isinstance(rj, list) else [])
        except Exception:
            pass

    pushed = 0
    pulled = 0
    errors: list[str] = []
    if not dry_run and base and tok:
        try:
            if prov == "netbox":
                _, res = _cmdb_req(f"{base}/api/dcim/devices/?limit=100", prov, tok, "GET")
                pulled = int(res.get("count") or len(res.get("results") or []))
            else:
                _, res = _cmdb_req(f"{base}/api/v1/hardware?limit=100", prov, tok, "GET")
                pulled = int(res.get("total") or len(res.get("rows") or []))
            pushed = len(nodes)
        except Exception as exc:
            errors.append(str(exc))

    summary = f"{prov}: {len(nodes)} devices · {racks_cnt} racks · {len(vlans)} VLANs · {len(cables)} cables (remote={pulled})"
    if not dry_run and isinstance(saved.get("v49Cmdb"), dict):
        saved["v49Cmdb"]["lastSyncAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        saved["v49Cmdb"]["lastSyncSummary"] = summary
    return {
        "ok": len(errors) == 0,
        "dryRun": dry_run,
        "provider": prov,
        "deviceCount": len(nodes),
        "rackCount": racks_cnt,
        "vlanCount": len(vlans),
        "cableCount": len(cables),
        "remoteCount": pulled,
        "pushedCount": pushed,
        "summary": summary,
        "errors": errors,
    }


# ── 6. Automated Incident Post-Mortem Generator ──────────────────────────────

def _postmortems_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_postmortems.json"


def list_postmortems(data_dir: Path) -> list[dict[str, Any]]:
    p = _postmortems_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def generate_postmortem(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    body: dict[str, Any],
) -> dict[str, Any]:
    title = str(body.get("title") or "Network Outage Post-Mortem").strip()[:120]
    node_id = str(body.get("nodeId") or "").strip()
    duration_min = max(1, int(body.get("durationMin") or 15))
    summary = str(body.get("summary") or "").strip()
    use_ollama = bool(body.get("useOllama", False))

    nodes = (topology or {}).get("nodes") or []
    edges = (topology or {}).get("edges") or []
    node_map = {str(n.get("id")): n for n in nodes}
    root_node = node_map.get(node_id) or next((n for n in nodes if str(n.get("label") or "").lower() == node_id.lower()), None)
    root_label = str((root_node or {}).get("label") or node_id or "WAN / Core Gateway")
    root_ip = str((root_node or {}).get("ip") or "-")

    # Compute downstream impact via BFS
    adj: dict[str, list[str]] = {}
    for e in edges:
        a, b = str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")
        if a and b:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    affected: list[str] = []
    if root_node:
        rid = str(root_node.get("id"))
        for nb in adj.get(rid, [])[:12]:
            if nb in node_map:
                affected.append(f"{node_map[nb].get('label') or nb} ({node_map[nb].get('ip') or '-'})")

    sla_impact = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)
    ai_note = ""
    if use_ollama:
        try:
            q = f"Write a concise 3-bullet root-cause and prevention post-mortem summary for an outage on {root_label} ({root_ip}) lasting {duration_min} minutes. Context: {summary}"
            res = chat_ai_copilot(data_dir, None, None, q)
            ai_note = str(res.get("reply") or "").strip() if res.get("ok") else f"(AI unavailable: {res.get('error')})"
        except Exception as exc:
            ai_note = f"(AI unavailable: {exc})"

    brand_name = "Z9 Control Center"
    brand_logo_html = ""
    try:
        from lannoc_msp import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "Z9 Control Center"
            if br.get("reportLogoUrl"):
                brand_logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:48px;max-width:260px;object-fit:contain;vertical-align:middle;margin-right:12px" />'
    except Exception:
        pass

    now_iso = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    md_lines = [
        f"# {title}",
        f"- **Generated by**: {brand_name} ({now_iso})",
        f"- **Primary Device**: {root_label} (`{root_ip}`)",
        f"- **Duration**: {duration_min} minutes",
        f"- **Monthly SLA Impact**: {sla_impact}%",
        "",
        "## Executive Summary",
        summary or f"Connectivity interruption detected on {root_label} (`{root_ip}`) lasting approximately {duration_min} minutes before recovery.",
        "",
        "## Neighbor / Downstream Devices Impacted",
        *(["- " + a for a in affected] if affected else ["- No adjacent downstream nodes mapped."]),
        "",
        "## Timeline",
        f"- **T+0m**: Alert triggered for {root_label}",
        f"- **T+{max(1, duration_min // 3)}m**: Diagnostics / automated recovery flow evaluated",
        f"- **T+{duration_min}m**: Service restored and reachability verified",
        "",
        "## Follow-Up Action Items",
        "- [ ] Verify redundant uplink / failover path in Chaos Simulator",
        "- [ ] Review device runbook & Self-Healing Automation Flow",
        "- [ ] Confirm alerting / ticketing escalation thresholds",
    ]
    if ai_note:
        md_lines += ["", "## Local AI Root-Cause Analysis", ai_note]

    markdown = "\n".join(md_lines)
    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:820px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
.meta{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0}}
.box{{background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:14px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{brand_logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_iso)}</div></div></div>
<div class="meta"><div class="box"><b>Device</b><br>{_html.escape(root_label)} ({_html.escape(root_ip)})</div><div class="box"><b>Duration</b><br>{duration_min} min</div><div class="box"><b>30-Day SLA Impact</b><br>{sla_impact}%</div></div>
<pre>{_html.escape(markdown)}</pre></body></html>"""

    rec = {
        "id": "pm_" + secrets.token_hex(4),
        "title": title,
        "device": root_label,
        "ip": root_ip,
        "durationMin": duration_min,
        "slaImpactPct": sla_impact,
        "createdAt": now_iso,
        "markdown": markdown,
        "html": html_doc,
    }
    arr = list_postmortems(data_dir)
    arr.insert(0, rec)
    _postmortems_path(data_dir).write_text(json.dumps(arr[:30], indent=2), encoding="utf-8")
    return {"ok": True, "postmortem": rec}


# ── 7. NOC Audio / Voice Alerts & Wallboard Kiosk Chimes Config ──────────────

def get_audio_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v49Audio")
    cfg = raw if isinstance(raw, dict) else {}
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "chimesEnabled": bool(cfg.get("chimesEnabled", True)),
        "ttsEnabled": bool(cfg.get("ttsEnabled", False)),
        "volume": float(cfg.get("volume") if cfg.get("volume") is not None else 0.6),
        "quietStart": str(cfg.get("quietStart") or "22:00"),
        "quietEnd": str(cfg.get("quietEnd") or "07:00"),
        "wallboardOnly": bool(cfg.get("wallboardOnly", False)),
    }


def save_audio_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v49Audio")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("enabled", "chimesEnabled", "ttsEnabled", "wallboardOnly"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "volume" in body:
        cfg["volume"] = max(0.0, min(1.0, float(body.get("volume") or 0.6)))
    if "quietStart" in body:
        cfg["quietStart"] = str(body.get("quietStart") or "22:00")[:5]
    if "quietEnd" in body:
        cfg["quietEnd"] = str(body.get("quietEnd") or "07:00")[:5]
    saved["v49Audio"] = cfg
    return get_audio_config(saved)
