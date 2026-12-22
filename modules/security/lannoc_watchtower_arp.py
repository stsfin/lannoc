"""ARP guard, path tracer, discovery inbox, runbooks, and the certificate check of the compliance pack.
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

from lannoc_cert_info import days_left as cert_days_left, decode_certificate

from lannoc_common import KeyedError, clean_mac, first_node_ip, node_ips, node_macs

# ── 1. SSL/TLS Certificate & Domain Watchtower ───────────────────────────────

def _inspect_tls(host: str, port: int = 443, timeout: float = 3.5) -> dict[str, Any]:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = decode_certificate(ssock.getpeercert(binary_form=True))
                not_after = cert.get("notAfter") or ""
                days_left = cert_days_left(cert)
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
    """host:port of the certificates tracked on the Domains & SSL card, and of targets saved by an older version."""
    saved = saved or {}
    tracked = [f"{x['target']}:{x.get('port') or 443}" for x in saved.get("trackedDomainsCerts") or []
               if isinstance(x, dict) and x.get("target") and str(x.get("type") or "").lower() == "ssl"]
    old = saved.get("v42SslTargets") if isinstance(saved.get("v42SslTargets"), list) else []
    return list(dict.fromkeys([*tracked, *(str(x).strip() for x in old if str(x).strip())]))[:25]


def scan_ssl_watchtower(saved: dict[str, Any]) -> dict[str, Any]:
    results = []
    for raw in list_ssl_watch_targets(saved):
        h = raw.replace("https://", "").replace("http://", "").split("/")[0]
        host, port = (h.rsplit(":", 1)[0], int(h.rsplit(":", 1)[1])) if ":" in h and h.rsplit(":", 1)[1].isdigit() else (h, 443)
        results.append(_inspect_tls(host, port))
    return {"ok": True, "targets": list_ssl_watch_targets(saved), "results": results}


# ── 2. ARP Spoof Guard ───────────────────────────────────────────────────────

def _parse_arp(text: str) -> list[dict[str, str]]:
    """The devices in the output of "arp -a" (Windows, Linux, macOS), "ip neigh" or /proc/net/arp; no groups or broadcasts."""
    rows: dict[str, str] = {}
    for line in str(text or "").splitlines():
        ip = re.search(r"\((\d{1,3}(?:\.\d{1,3}){3})\)", line) or re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
        hw = re.search(r"(?<![\w:-])[0-9a-fA-F]{1,2}(?:[:-][0-9a-fA-F]{1,2}){5}(?![\w:-])", line)
        mac = clean_mac(":".join(x.zfill(2) for x in re.split("[:-]", hw.group(0)))) if hw else ""  # macOS writes 2:0:0:0:0:1
        if ip and mac and not int(mac[:2], 16) & 1:
            rows.setdefault(ip.group(1), mac)
    return [{"ip": ip, "mac": mac} for ip, mac in rows.items()]


def _read_arp_table() -> list[dict[str, str]]:
    cmds = [["arp", "-a"]] if platform.system() == "Windows" else [["ip", "-4", "neigh", "show"], ["arp", "-an"]]
    for cmd in cmds:
        try:
            rows = _parse_arp(subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=4).stdout)
        except (OSError, subprocess.SubprocessError):
            continue
        if rows:
            return rows
    try:
        return _parse_arp(Path("/proc/net/arp").read_text(encoding="utf-8"))
    except OSError:
        return []


def check_arp_dhcp_guard(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Compares the address table of the Z9 server with the approved baseline, or with the map until one is approved."""
    approved = (saved or {}).get("v42ArpBaseline")
    baseline: dict[str, list[str]] = {}
    if isinstance(approved, dict) and approved:
        baseline = {str(ip): [clean_mac(m) for m in str(macs).split(" / ") if clean_mac(m)] for ip, macs in approved.items()}
        baseline = {ip: macs for ip, macs in baseline.items() if macs}
    else:
        for n in (topology or {}).get("nodes") or []:
            for ip in node_ips(n) if node_macs(n) else ():
                baseline.setdefault(ip, []).extend(node_macs(n))

    live = _read_arp_table()
    alerts: list[dict[str, Any]] = []
    owners: dict[str, list[str]] = {}
    for row in live:
        ip, mac = row["ip"], row["mac"]
        owners.setdefault(mac, []).append(ip)
        if ip in baseline and mac not in baseline[ip]:
            alerts.append({"severity": "high", "type": "ARP_FLIP", "ip": ip, "expectedMac": " / ".join(baseline[ip]), "seenMac": mac})
    for mac, ips in owners.items():
        if len(ips) >= 4:
            alerts.append({"severity": "warn", "type": "MULTI_IP_MAC", "mac": mac, "count": len(ips), "ips": sorted(ips)[:6]})
    return {"ok": True, "baselineCount": len(baseline), "liveArpCount": len(live), "alerts": alerts}


def approve_arp_baseline(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    base = {ip: " / ".join(node_macs(n)) for n in (topology or {}).get("nodes") or [] if node_macs(n) for ip in node_ips(n)}
    base.update({row["ip"]: row["mac"] for row in _read_arp_table() if row["mac"] not in base.get(row["ip"], "")})
    saved["v42ArpBaseline"] = base
    return {"ok": True, "baselineCount": len(base)}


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
        safe_h = re.sub(r"[^a-zA-Z0-9._:-]", "", external_host.strip()).lstrip("-")
        if not safe_h:
            raise KeyedError("v47PtHint", "Enter an address or a host name.")
        is_win = platform.system().lower() == "windows"
        cmd = ["tracert", "-d", "-h", "10", "-w", "800", safe_h] if is_win else ["traceroute", "-n", "-m", "10", "-w", "1", safe_h]
        try:
            out: Any = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=25).stdout
        except subprocess.TimeoutExpired as exc:  # the hops found so far
            out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout
        except FileNotFoundError:
            raise KeyedError("v43SecErrCli", f"The command {cmd[0]} is not installed on the Z9 server.", {"name": cmd[0]}) from None
        hops = []
        for ln in str(out or "").splitlines():
            m = re.match(r"\s*(\d+)\s+\S", ln)
            if m:
                ip = re.search(r"\d{1,3}(?:\.\d{1,3}){3}", ln[m.end(1):])
                ms = re.search(r"(\d+(?:\.\d+)?)\s*ms", ln)
                hops.append({"hop": int(m.group(1)), "ip": ip.group(0) if ip else "*", "ms": ms.group(1) if ms else "*"})
        while hops and hops[-1]["ip"] == "*":
            hops.pop()
        return {"ok": True, "mode": "external", "target": safe_h, "hops": hops}

    nodes = {str(n.get("id")): n for n in ((topology or {}).get("nodes") or [])}
    adj: dict[str, list[str]] = {k: [] for k in nodes}
    for e in (topology or {}).get("links") or []:
        u, v = str(e.get("from") or ""), str(e.get("to") or "")
        if u in adj and v in adj:
            adj[u].append(v)
            adj[v].append(u)

    if from_id not in nodes or to_id not in nodes or from_id == to_id:
        raise KeyedError("v43ErrRiserNodes", "Choose two different devices that are on the map.")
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
    hops = [{"id": nid, "label": str(nodes[nid].get("label") or nid), "ip": first_node_ip(nodes[nid])} for nid in found]
    return {"ok": True, "mode": "topology", "reachable": bool(found), "hops": hops}


# ── 7. Discovered Devices Inbox ──────────────────────────────────────────────

def list_discovery_inbox(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    known = {x for n in nodes for x in (*node_ips(n), *node_macs(n))}
    ignored = set((saved or {}).get("v42IgnoredDiscovery") or [])
    items = [row for row in _read_arp_table() if not {row["ip"], row["mac"]} & (known | ignored)]
    return {"ok": True, "items": items[:40], "total": len(items), "ignoredCount": len(ignored)}


def ignore_discovery_item(saved: dict[str, Any], key: str, reset: bool = False) -> dict[str, Any]:
    old = [] if reset else [str(x) for x in (saved or {}).get("v42IgnoredDiscovery") or []]
    key = str(key or "").strip().upper()
    saved["v42IgnoredDiscovery"] = ([x for x in old if x != key] + ([key] if key else []))[-500:]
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
    if not rbs[nid].strip():
        del rbs[nid]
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


# ── Routes (/api/v42: ARP guard, path trace, discovery inbox, runbooks) ──

def _route_arp_guard(req: Any) -> None:
    saved = req.settings()
    req.send(200, check_arp_dhcp_guard(saved, req.topology()))


def _route_arp_guard_approve(req: Any) -> None:
    topo = req.topology()
    req.send(200, req.update_settings(lambda cur: approve_arp_baseline(cur, topo)))


def _route_path_trace(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, trace_visual_path(req.topology(), str(body.get("fromId") or ""), str(body.get("toId") or ""), str(body.get("externalHost") or "")))


def _route_inbox(req: Any) -> None:
    saved = req.settings()
    req.send(200, list_discovery_inbox(saved, req.topology()))


def _route_inbox_ignore(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: ignore_discovery_item(cur, str(body.get("key") or ""), bool(body.get("reset")))))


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
    ("GET",  "/api/v42/arp-guard",          _route_arp_guard,          None),
    ("GET",  "/api/v42/inbox",              _route_inbox,              None),
    ("GET",  "/api/v42/runbooks",           _route_runbooks,           None),
    ("POST", "/api/v42/arp-guard/approve",  _route_arp_guard_approve,  None),
    ("POST", "/api/v42/path-trace",         _route_path_trace,         None),
    ("POST", "/api/v42/inbox/ignore",       _route_inbox_ignore,       None),
    ("POST", "/api/v42/runbooks/save",      _route_runbooks_save,      None),
    ("POST", "/api/v42/incidents/add",      _route_incidents_add,      None),
    ("POST", "/api/v42/incidents/resolve",  _route_incidents_resolve,  None),
]
