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

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json, first_node_ip, node_ips, node_macs, number_between
from lannoc_ups import get_ups_power_mappings

# ---------------------------------------------------------------------------
# 3. Interactive Cable & Patch-Panel Tracer + Rack Power Tree
# ---------------------------------------------------------------------------
def _link_end(link: dict[str, Any] | None, nid: str) -> str:
    """The port the link uses on this device."""
    if not link:
        return ""
    here = str(link.get("source") or link.get("from") or "") == nid
    return str(link.get("srcPort" if here else "dstPort") or link.get("port") or "")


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
                    "ip": first_node_ip(nd),
                    "port": _link_end(lnk, nid),
                    "vlan": (lnk or {}).get("vlan") or nd.get("vlan") or "",
                })
    reached = bool(path_hops)
    if not path_hops:
        nd = by_id[node_id]
        path_hops.append({"id": node_id, "label": nd.get("label") or node_id, "category": nd.get("category") or "", "ip": first_node_ip(nd), "port": "", "vlan": nd.get("vlan") or ""})

    # Find connected UPS from ups_mappings.json
    ups_map = get_ups_power_mappings(data_dir)
    powered_by = []
    for ups_id, dev_ids in ups_map.items():
        if node_id in (dev_ids or []):
            u_node = by_id.get(ups_id, {})
            powered_by.append({"upsId": ups_id, "label": u_node.get("label") or ups_id, "ip": first_node_ip(u_node)})

    # Build Rack Power Tree
    power_tree = []
    for ups_id, dev_ids in ups_map.items():
        u_node = by_id.get(ups_id, {})
        power_tree.append({
            "upsId": ups_id,
            "label": u_node.get("label") or ups_id,
            "ip": first_node_ip(u_node),
            "devices": [{"id": d, "label": (by_id.get(d) or {}).get("label") or d, "ip": first_node_ip(by_id.get(d) or {})} for d in (dev_ids or [])],
        })

    return {"ok": True, "nodeId": node_id, "reachesRouter": reached, "hops": path_hops, "poweredBy": powered_by, "powerTree": power_tree}


# ---------------------------------------------------------------------------
# 4. DHCP Lease / IP Conflict & DNS Record Explorer
# ---------------------------------------------------------------------------
DNS_CHECK_SEC = 5.0  # the answer goes out after this; names that took longer count as not found


def _dns_row(n: dict[str, Any], ptr: str, fwd: str) -> dict[str, Any]:
    ip = first_node_ip(n)
    return {
        "nodeId": n.get("id"),
        "label": str(n.get("label") or n.get("id") or ip),
        "ip": ip,
        "mac": n.get("mac") or "",
        "ptr": ptr,
        "forwardIp": fwd,
        "mismatch": bool(fwd and fwd not in node_ips(n)),
        "unmapped": bool(n.get("discovered") and not n.get("manual")),
    }


def analyze_dhcp_and_dns(topo: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    ip_owners: dict[str, list[str]] = collections.defaultdict(list)
    mac_owners: dict[str, list[str]] = collections.defaultdict(list)

    for n in nodes:
        lbl = str(n.get("label") or n.get("id") or "")
        for ip in node_ips(n):
            ip_owners[ip].append(lbl)  # two devices of the same name are still two
        for mac in node_macs(n):
            mac_owners[mac].append(lbl)

    ip_conflicts = [{"ip": ip, "devices": devs} for ip, devs in ip_owners.items() if len(devs) > 1]
    mac_conflicts = [{"mac": mac, "devices": devs} for mac, devs in mac_owners.items() if len(devs) > 1]

    # Parallel PTR / Forward DNS checks (cap at 60 nodes for speed). The system resolver has no timeout of its own to
    # set: socket.setdefaulttimeout() does not reach it and cut off every other connection of the server instead.
    check_nodes = [n for n in nodes if first_node_ip(n)][:60]

    def _dns_check(n: dict[str, Any]) -> dict[str, Any]:
        ip = first_node_ip(n)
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
        "dnsTotal": sum(1 for n in nodes if first_node_ip(n)),
    }



# ---------------------------------------------------------------------------
# 6. Hardware / Firmware Lifecycle & EOL Tracker
# ---------------------------------------------------------------------------
# Operating systems whose makers have stopped updating them for everybody (extended, paid support not counted).
_OLD_SYSTEMS = re.compile(
    r"windows (xp|vista|7|8|8\.1|10)\b|(windows )?server (2003|2008|2012)\b|centos( linux)?( release)? [5-8]\b"
    r"|ubuntu 1[0-9]\.|ubuntu 20\.04|debian( gnu/linux)? ([5-9]|1[01])\b")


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
            status = "unlisted"  # says nothing about the version: Z9 only knows a short list of old ones
            fw_l = fw.lower()
            # Flag common legacy/EOL patterns
            if re.match(r"^6\.\d+", fw_l) and ("mikrotik" in vendor.lower() or "routeros" in model.lower() or "rb" in model.lower()):
                status = "outdated"
                note = "fwOldRouterOs"
            elif _OLD_SYSTEMS.search(fw_l):
                status = "outdated"
                note = "fwOldSystem"
        rows.append({
            "nodeId": n.get("id"),
            "label": n.get("label") or n.get("id"),
            "ip": first_node_ip(n),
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

MESH_MAX_TARGETS = 64
_HOST_RE = r"[A-Za-z0-9][A-Za-z0-9.:_-]{0,252}"  # never starts with "-": a program would read that as an option


def run_mesh_latency(targets: list[dict[str, Any]], ping_fn: Callable[[str], tuple[str, int | None]], samples: int = 3) -> list[dict[str, Any]]:
    """Pings up to 64 devices at the same time, 1 to 5 times each: average time, jitter and loss."""
    samples = max(1, min(5, samples))
    clean_targets = [t for t in targets if isinstance(t, dict) and re.fullmatch(_HOST_RE, str(t.get("ip") or "").strip())][:MESH_MAX_TARGETS]

    def _probe(t: dict[str, Any]) -> dict[str, Any]:
        ip = str(t["ip"]).strip()
        rtts: list[int] = []
        for _ in range(samples):
            _ip, rtt = ping_fn(ip)
            if rtt is not None:
                rtts.append(int(rtt))
        loss_pct = round(100.0 * (samples - len(rtts)) / samples, 1)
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
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
        for res in pool.map(_probe, clean_targets):
            results.append(res)
    return results


def run_iperf3_test(target_ip: str, port: int = 5201, duration: int = 5) -> dict[str, Any]:
    """Measures the speed to an iperf3 server and back, one after the other. Without iperf3: only whether the port answers."""
    ip = str(target_ip or "").strip()
    if not ip:
        return {"ok": False, "error": "Target IP is required"}
    if not re.fullmatch(_HOST_RE, ip):
        return {"ok": False, "error": "Invalid target IP or hostname"}
    bin_path = shutil.which("iperf3")
    if bin_path:
        def one_way(*flags: str) -> dict[str, Any]:
            proc = subprocess.run([bin_path, "-c", ip, "-p", str(port), "-t", str(duration), "-J", *flags], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, timeout=duration + 10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
            data = json.loads(proc.stdout) if proc.stdout.strip() else {}
            if proc.returncode != 0 or data.get("error"):
                raise RuntimeError(data.get("error") or proc.stderr.strip() or f"iperf3 exited {proc.returncode}")
            return data.get("end") or {}

        def mbps(end: dict[str, Any]) -> float:  # what arrived, not what was sent off
            return round(float((end.get("sum_received") or {}).get("bits_per_second") or 0) / 1_000_000, 2)

        try:
            up = one_way()
            down = one_way("-R")  # the other end sends
            return {
                "ok": True,
                "tool": "iperf3",
                "target": ip,
                "port": port,
                "duration": duration,
                "uploadMbps": mbps(up),
                "downloadMbps": mbps(down),
                "retransmits": (up.get("sum_sent") or {}).get("retransmits"),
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
# 5. Expiry calendar: certificates, domains and warranties
# ---------------------------------------------------------------------------

def _date_of(val: Any) -> datetime.date | None:
    """The day of 2026-12-31 or 2026-12-31T10:00:00Z."""
    try:
        return datetime.date.fromisoformat(str(val or "").strip()[:10])
    except ValueError:
        return None


def build_expiry_calendar(topo: dict[str, Any], tracked: list[Any], warranties: list[Any]) -> list[dict[str, Any]]:
    """What runs out, soonest first: tracked certificates and domains, the certificates a scan found on devices, and hardware warranties."""
    today = datetime.date.today()
    events: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()  # certificates listed already, by address and port

    def add(kind: str, target: str, day: datetime.date | None, detail: str = "") -> None:
        if day is None:
            return
        days = (day - today).days
        events.append({
            "kind": kind,
            "target": target,
            "expiresOn": day.isoformat(),
            "daysRemaining": days,
            "urgency": "expired" if days < 0 else "critical" if days <= 7 else "warning" if days <= 30 else "ok",
            "detail": detail,
        })

    for item in tracked:
        if not isinstance(item, dict) or not item.get("target"):
            continue
        target = str(item["target"])
        if item.get("type") == "ssl":
            port = int(item.get("port") or 443)
            seen.add((target.lower(), port))
            add("ssl", target if port == 443 else f"{target}:{port}", _date_of(item.get("expiresAt")), str(item.get("issuer") or ""))
        else:
            add("domain", target, _date_of(item.get("expiresAt")), str(item.get("registrar") or ""))
    for node in (topo.get("nodes") or []):
        if not isinstance(node, dict):
            continue
        label = str(node.get("label") or node.get("id") or "")
        for svc in node.get("services") if isinstance(node.get("services"), list) else []:
            left = svc.get("certDaysLeft") if isinstance(svc, dict) else None
            port = int(svc.get("port") or 443) if isinstance(left, int) else 0
            if isinstance(left, int) and not any((ip, port) in seen for ip in node_ips(node)):
                checked = _date_of(svc.get("checkedAt")) or today  # the days were counted then
                add("ssl", f"{label}:{port}", checked + datetime.timedelta(days=left), str(svc.get("name") or ""))
    for w in warranties:
        if isinstance(w, dict):
            add("warranty", str(w.get("hostname") or w.get("serial") or w.get("id") or ""), _date_of(w.get("warranty_end")),
                " ".join(x for x in (str(w.get("vendor") or ""), str(w.get("model") or "")) if x and x != "Auto"))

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
            ips = node_ips(n)
            if ips and not is_wan_node(n):
                targets.append({"id": n.get("id"), "label": n.get("label") or ips[0], "ip": ips[0]})
    results = run_mesh_latency(targets, req.service("ping_one"), samples=int(number_between("samples", body.get("samples") or 3, 1, 5)))
    req.send(200, {"ok": True, "results": results, "total": len(targets)})


def _route_iperf3(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, run_iperf3_test(
        target_ip=str(body.get("target") or ""),
        port=int(number_between("port", body.get("port") or 5201, 1, 65535)),
        duration=int(number_between("duration", body.get("duration") or 5, 1, 15)),
    ))


def expiry_events(req: Any, topo: dict[str, Any]) -> list[dict[str, Any]]:
    from lannoc_msp_fleet_data import customer_scope, fleet_warranties  # only the warranties the caller may see
    tracked = req.settings().get("trackedDomainsCerts")
    return build_expiry_calendar(topo, tracked if isinstance(tracked, list) else [], fleet_warranties(req.data_dir, customer_scope(req)))


def _route_expiry_calendar(req: Any) -> None:
    req.send(200, {"ok": True, "events": expiry_events(req, req.topology())})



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
