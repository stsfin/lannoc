"""Cable/patch-panel path tracer, DHCP/DNS explorer, firmware EOL, mesh latency, iPerf3, and expiry calendar.
Extracted from modules/core/lannoc_core_features.py.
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

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_ups import get_ups_power_mappings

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
DNS_CHECK_SEC = 5.0  # the answer goes out after this; names that took longer count as not found


def _dns_row(n: dict[str, Any], ptr: str, fwd: str) -> dict[str, Any]:
    ip = str(n.get("ip") or "").strip()
    return {
        "nodeId": n.get("id"),
        "label": str(n.get("label") or n.get("id") or ip),
        "ip": ip,
        "mac": n.get("mac") or "",
        "ptr": ptr,
        "forwardIp": fwd,
        "mismatch": bool(fwd and fwd != ip),
        "unmapped": bool(n.get("discovered") and not n.get("manual")),
    }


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

    # Parallel PTR / Forward DNS checks (cap at 60 nodes for speed). The system resolver has no timeout of its own to
    # set: socket.setdefaulttimeout() does not reach it and cut off every other connection of the server instead.
    check_nodes = [n for n in nodes if n.get("ip")][:60]

    def _dns_check(n: dict[str, Any]) -> dict[str, Any]:
        ip = str(n.get("ip") or "").strip()
        ptr = ""
        fwd = ""
        try:
            ptr = socket.gethostbyaddr(ip)[0]
            try:
                fwd = socket.gethostbyname(ptr)
            except Exception:
                pass
        except Exception:
            pass
        return _dns_row(n, ptr, fwd)

    dns_rows: list[dict[str, Any]] = []
    if check_nodes:
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(check_nodes), thread_name_prefix="ptr")
        jobs = [pool.submit(_dns_check, n) for n in check_nodes]
        concurrent.futures.wait(jobs, timeout=DNS_CHECK_SEC)
        pool.shutdown(wait=False, cancel_futures=True)
        dns_rows = [j.result() if j.done() and not j.cancelled() else _dns_row(n, "", "") for n, j in zip(check_nodes, jobs)]

    return {
        "ok": True,
        "ipConflicts": ip_conflicts,
        "macConflicts": mac_conflicts,
        "dnsRows": dns_rows,
    }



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


# ── Routes (/api/v24: mesh ping, iperf3, expiry calendar) ──

def _route_mesh_ping(req: Any) -> None:
    body = req.body(allow_empty=True)
    topo = req.topology()
    targets = body.get("targets")
    if not isinstance(targets, list) or not targets:
        is_wan_node = req.service("is_wan_node")
        targets = []
        for n in (topo.get("nodes") or []):
            ips = n.get("ips") or ([n.get("ip")] if n.get("ip") else [])
            if ips and not is_wan_node(n):
                targets.append({"id": n.get("id"), "label": n.get("label") or ips[0], "ip": ips[0]})
    results = run_mesh_latency(targets, req.service("ping_one"), samples=int(body.get("samples") or 3))
    req.send(200, {"ok": True, "results": results})


def _route_iperf3(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, run_iperf3_test(
        target_ip=str(body.get("target") or ""),
        port=int(body.get("port") or 5201),
        duration=int(body.get("duration") or 5),
        reverse=bool(body.get("reverse")),
    ))


def _route_expiry_calendar(req: Any) -> None:
    req.send(200, {"ok": True, "events": build_expiry_calendar(req.data_dir, req.topology())})



# ── Routes (/api/noc: cable trace, DHCP/DNS explorer, firmware EOL) ──

def _route_trace_path(req: Any) -> None:
    req.send(200, trace_node_path(req.data_dir, req.topology(), req.query("nodeId")))


def _route_dhcp_dns(req: Any) -> None:
    req.send(200, analyze_dhcp_and_dns(req.topology()))


def _route_firmware_eol(req: Any) -> None:
    req.send(200, analyze_firmware_eol(req.data_dir, req.topology()))


ROUTES = [
    ("POST", "/api/v24/perf/mesh-ping",   _route_mesh_ping,        None),
    ("POST", "/api/v24/perf/iperf3",      _route_iperf3,           None),
    ("GET",  "/api/v24/expiry-calendar",  _route_expiry_calendar,  None),
    ("GET",  "/api/noc/trace-path",       _route_trace_path,       None),
    ("GET",  "/api/noc/dhcp-dns",         _route_dhcp_dns,         None),
    ("GET",  "/api/noc/firmware-eol",     _route_firmware_eol,     None),
]
