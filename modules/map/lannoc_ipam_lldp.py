"""IPAM Pro, NetBox CSV import/export, ping matrix, change feed, LLDP/CDP discovery, routing tunnels, port matrix, and QR SVG.
Extracted from modules/automation/lannoc_ops_features.py.
"""
from __future__ import annotations

import base64
import calendar
import concurrent.futures
import csv
import datetime
import hashlib
import hmac
import html
import http.client
import io
import ipaddress
import json
import pathlib
import platform
import re
import secrets
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from lannoc_common import csv_cell, node_ips
from lannoc_lldp import _index as _device_index, _port_number
from lannoc_unifi import saved_neighbours
from snmp_client import poll_lldp_cdp_neighbors, snmp_get

# ── 3. IPAM Pro (Utilization, Next Free IP, Conflicts & NetBox CSV) ──────────

def _node_ips(n: dict[str, Any]) -> list[str]:
    ips = [str(x).strip() for x in (n.get("ips") or []) if x]
    prim = str(n.get("ip") or "").strip()
    if prim and prim not in ips:
        ips.insert(0, prim)
    return ips


def _configured_networks(topology: dict[str, Any]) -> list[Any]:
    meta = (topology or {}).get("meta") or {}
    out: list[Any] = []
    for raw in [x.get("cidr") if isinstance(x, dict) else x for x in (meta.get("networks") or [])] + [meta.get("subnet")]:
        try:
            net = ipaddress.ip_network(str(raw or "").strip(), strict=False)
        except ValueError:
            continue
        if net.version == 4 and net.prefixlen >= 8 and net not in out:
            out.append(net)
    return out


def _dhcp_pool(topology: dict[str, Any]) -> tuple[int, int] | None:
    pool = (((topology or {}).get("meta") or {}).get("router") or {}).get("dhcpPool")
    if not isinstance(pool, dict):
        return None
    try:
        lo, hi = ipaddress.IPv4Address(str(pool.get("start")).strip()), ipaddress.IPv4Address(str(pool.get("end")).strip())
        return int(min(lo, hi)), int(max(lo, hi))
    except ValueError:
        return None


def build_ipam_pro_summary(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    nets = _configured_networks(topology)
    pool = _dhcp_pool(topology)
    subnets: dict[str, dict[str, Any]] = {}
    ip_to_online_nodes: dict[str, list[tuple[str, str, str]]] = {}
    mac_to_nodes: dict[str, dict[str, str]] = {}

    def net_for(addr: ipaddress.IPv4Address) -> Any:
        best = None
        for net in nets:
            if addr in net and (best is None or net.prefixlen > best.prefixlen):
                best = net
        # not in a configured network: assume a /24 (as before)
        return best or ipaddress.IPv4Network(f"{addr}/24", strict=False)

    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid or "?")
        raw_mac = str(n.get("mac") or "").strip().upper()
        single_macs = [m.strip() for m in re.split(r"[/,\s]+", raw_mac) if re.match(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$", m.strip())]
        ips = _node_ips(n)
        primary_ip = ips[0] if ips else ""
        if primary_ip:
            try:
                ipaddress.IPv4Address(primary_ip)
                if n.get("online") or n.get("dhcpStatic"):
                    ip_to_online_nodes.setdefault(primary_ip, []).append((nid or lbl, lbl, single_macs[0] if single_macs else ""))
            except ValueError:
                pass
            for sm in single_macs:
                mac_to_nodes.setdefault(sm, {})[nid or lbl] = primary_ip
        for ip_s in ips:
            try:
                addr = ipaddress.IPv4Address(ip_s)
            except ValueError:
                continue
            net = net_for(addr)
            s = subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})
            s["used"].add(int(addr))
            if n.get("online"):
                s["online"] += 1
            if n.get("dhcpStatic"):
                s["static"] += 1

    conflicts = []
    for ip, entries in ip_to_online_nodes.items():
        ids = list(dict.fromkeys(e[0] for e in entries))
        macs = {e[2] for e in entries}
        # Two or more devices on one IP is a conflict unless every record carries the same MAC (one device
        # listed twice). It used to be hidden whenever only one of the two had a MAC.
        if len(ids) > 1 and not (len(macs) == 1 and "" not in macs):
            conflicts.append({"ip": ip, "devices": list(dict.fromkeys(e[1] for e in entries))})

    mac_flaps = [
        {"mac": m, "ips": sorted(set(node_ips.values()))}
        for m, node_ips in mac_to_nodes.items()
        if len(node_ips) > 1 and len(set(node_ips.values())) > 1
    ]

    for net in nets:  # configured but still empty networks are worth listing too
        subnets.setdefault(str(net), {"net": net, "used": set(), "online": 0, "static": 0})

    subnet_list = []
    for cidr, info in sorted(subnets.items(), key=lambda kv: (int(kv[1]["net"].network_address), kv[1]["net"].prefixlen)):
        net = info["net"]
        if net.prefixlen >= 31:
            first, last = int(net.network_address), int(net.broadcast_address)
        else:
            first, last = int(net.network_address) + 1, int(net.broadcast_address) - 1
        size = max(0, last - first + 1)
        used = {u for u in info["used"] if first <= u <= last}
        next_free = None
        for v in range(first, last + 1):
            if v in used or (pool and pool[0] <= v <= pool[1]):
                continue  # skip addresses in use and the DHCP pool (the router hands those out)
            if net.prefixlen < 31 and v == first:
                continue  # usually the gateway
            next_free = str(ipaddress.IPv4Address(v))
            break
        subnet_list.append({
            "cidr": cidr,
            "size": size,
            "used": len(used),
            "free": max(0, size - len(used)),
            "pct": round((len(used) / size) * 100.0, 1) if size else 0.0,
            "online": info["online"],
            "static": info["static"],
            "nextFreeIp": next_free,
        })

    return {
        "ok": True,
        "subnets": subnet_list,
        "conflicts": conflicts[:20],
        "macFlaps": mac_flaps[:20],
    }


def export_netbox_csv(topology: dict[str, Any]) -> str:
    """NetBox IP-address import columns. Role / tenant were filled with our category and room, which NetBox rejects
    (its IP roles are loopback, vip, ...); every address got /24; only the first IPv4 was exported."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["address", "status", "dns_name", "description"])
    nets = _configured_networks(topology)
    for n in (topology or {}).get("nodes") or []:
        name = str(n.get("label") or n.get("name") or "")
        desc = str(n.get("notes") or n.get("vendor") or "")
        for ip_s in _node_ips(n):
            try:
                addr = ipaddress.ip_address(ip_s)
            except ValueError:
                continue
            if addr.version == 4:
                plen = max((nt.prefixlen for nt in nets if addr in nt), default=24)
            else:
                plen = 64
            w.writerow([f"{addr}/{plen}", "active", csv_cell(name), csv_cell(desc)])
    return buf.getvalue()


def import_netbox_csv(csv_text: str, topology: dict[str, Any]) -> dict[str, Any]:
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    # NetBox and spreadsheets differ in header case and spacing ("Address", "DNS name"): normalise them
    norm = lambda k: re.sub(r"[^a-z0-9]", "", str(k or "").lower())
    nodes = topology.setdefault("nodes", [])
    # Nodes keep their addresses in "ips"; matching on "ip" only turned every row into a duplicate node.
    by_ip: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for ip_s in _node_ips(n):
            by_ip.setdefault(ip_s, n)
    added = updated = skipped = 0
    seen_address_column = False
    for raw_row in reader:
        row = {norm(k): (v or "").strip() for k, v in raw_row.items() if k}
        raw_addr = row.get("address") or row.get("ipaddress") or row.get("ip") or ""
        if raw_addr:
            seen_address_column = True
        ip_s = raw_addr.split("/", 1)[0].strip()
        try:
            ip_s = str(ipaddress.ip_address(ip_s))
        except ValueError:
            skipped += 1
            continue
        name = row.get("dnsname") or row.get("name") or row.get("hostname") or ip_s
        desc = row.get("description") or row.get("notes") or ""
        if ip_s in by_ip:
            node = by_ip[ip_s]
            changed = False
            if desc and not node.get("notes"):
                node["notes"] = desc
                changed = True
            if name and name != ip_s and not node.get("label"):
                node["label"] = name
                changed = True
            updated += 1 if changed else 0
        else:
            nodes.append({
                "id": f"csv-{re.sub(r'[^0-9a-fA-F]', '-', ip_s)}",
                "label": name,
                "name": name,
                "ips": [ip_s],
                "room": row.get("room") or row.get("site") or "Imported",
                "category": "unknown",
                # the CSV's status says nothing about whether the device is reachable now
                "notes": desc,
                "x": 140 + (len(nodes) % 8) * 140,
                "y": 120 + (len(nodes) // 8) * 90,
            })
            by_ip[ip_s] = nodes[-1]
            added += 1
    if not seen_address_column and (added + updated) == 0:
        return {"ok": False, "error": "No address column found: the CSV needs an 'address' (or 'ip') column.", "added": 0, "updated": 0}
    return {"ok": True, "added": added, "updated": updated, "skipped": skipped}


# ── 4. Continuous Ping & Jitter Matrix ───────────────────────────────────────

_PING_HISTORY: dict[str, list[float | None]] = {}


def _probe_target(ip_s: str, timeout: float = 1.5) -> float | None:
    is_win = platform.system().lower().startswith("win")
    cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip_s] if is_win else ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip_s]
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 1.0)
        # Windows also returns 0 when a router answers "destination unreachable"; only a real answer has a TTL (IPv4).
        if proc.returncode == 0 and (not is_win or ":" in ip_s or "TTL=" in proc.stdout.upper()):
            m = re.search(r"[=<]\s*([\d.]+)\s*ms", proc.stdout, re.I)  # the word before it is translated on Windows
            return round(float(m.group(1)), 1) if m else round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception:
        pass
    # TCP fallback on 443/80/53
    for port in (443, 80, 53):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((ip_s, port), timeout=timeout):
                return round((time.perf_counter() - t0) * 1000.0, 1)
        except Exception:
            continue
    return None


def run_ping_matrix(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    custom = ((saved or {}).get("pingMatrix") or {}).get("targets") or []
    targets: list[tuple[str, str]] = []
    seen: set[str] = set()
    for t_item in custom:
        if isinstance(t_item, dict) and t_item.get("ip"):
            ip_s = str(t_item["ip"]).strip()
            if ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(t_item.get("label") or ip_s), ip_s))
    # Auto-seed from critical/router/switch nodes + 1.1.1.1 & 8.8.8.8
    for n in (topology or {}).get("nodes") or []:
        if len(targets) >= 10:
            break
        if n.get("critical") or n.get("category") in ("router", "modem", "switch"):
            ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
            if ip_s and ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(n.get("label") or n.get("name") or ip_s), ip_s))
    for lbl, ip_s in (("Cloudflare DNS", "1.1.1.1"), ("Google DNS", "8.8.8.8")):
        if ip_s not in seen and len(targets) < 12:
            seen.add(ip_s)
            targets.append((lbl, ip_s))

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(targets)))) as ex:
        futs = {ex.submit(_probe_target, ip_s): (lbl, ip_s) for lbl, ip_s in targets}
        for fut in concurrent.futures.as_completed(futs):
            lbl, ip_s = futs[fut]
            ms = fut.result()
            hist = _PING_HISTORY.setdefault(ip_s, [])
            hist.append(ms)
            if len(hist) > 12:
                del hist[:-12]
            ok_vals = [v for v in hist if v is not None]
            loss_pct = round(100.0 * (len(hist) - len(ok_vals)) / max(1, len(hist)), 1)
            avg_ms = round(sum(ok_vals) / len(ok_vals), 1) if ok_vals else None
            jitter = round(sum(abs(ok_vals[i] - ok_vals[i - 1]) for i in range(1, len(ok_vals))) / max(1, len(ok_vals) - 1), 1) if len(ok_vals) >= 2 else 0.0
            rows.append({
                "label": lbl,
                "ip": ip_s,
                "ms": ms,
                "avgMs": avg_ms,
                "jitterMs": jitter,
                "lossPct": loss_pct,
                "history": list(hist),
            })
    rows.sort(key=lambda r: (r["ms"] is None, r["label"].lower()))
    return {"ok": True, "targets": rows, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")}


# ── 5. Visual Network Change Feed ("What Changed?") ──────────────────────────

def _event_time(value: Any) -> float:
    """Seconds since 1970 of a time stored as a number or as text, or 0 when it cannot be read."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        return datetime.datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def build_network_change_feed(data_dir: pathlib.Path, days: int = 30, query: str = "") -> dict[str, Any]:
    cutoff = time.time() - max(1, int(days or 30)) * 86400
    q = str(query or "").strip().lower()
    events: list[dict[str, Any]] = []

    # 1. topology-changes.json / history.json
    for fname in ("topology-changes.json", "history.json"):
        p = data_dir / fname
        if not p.is_file():
            continue
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        items = raw if isinstance(raw, list) else (raw.get("events") or raw.get("changes") or [])
        for it in items:
            if not isinstance(it, dict):
                continue
            ts_val = it.get("ts") or it.get("timestamp") or ""
            ts_num = _event_time(ts_val)
            if ts_num and ts_num < cutoff:
                continue
            msg = str(it.get("message") or it.get("summary") or it.get("detail") or it.get("event") or "").strip()
            kind = str(it.get("type") or it.get("kind") or it.get("action") or "change").strip()
            node_id = str(it.get("nodeId") or it.get("id") or "").strip()
            label = str(it.get("label") or it.get("device") or it.get("name") or "").strip()
            if not msg and not label:
                continue
            hay = f"{kind} {label} {msg}".lower()
            if q and q not in hay:
                continue
            ts_str = (
                datetime.datetime.fromtimestamp(ts_num).strftime("%Y-%m-%d %H:%M")
                if ts_num else str(ts_val)[:19]
            )
            events.append({
                "ts": ts_str,
                "kind": kind,
                "nodeId": node_id,
                "label": label,
                "message": msg or kind,
            })

    events.sort(key=lambda e: e.get("ts") or "", reverse=True)
    return {"ok": True, "total": len(events), "events": events[:200]}


# ============================================================================
# Z9 Control Center v3.9.0 — LLDP/CDP Auto-Wiring, Standalone /status Page + Uptime Kuma Sync,
#   Oxidized-Lite Config Diff Viewer, BGP/OSPF & Multi-Cloud Tunnel Overlay,
#   and Interactive Patch-Panel & QR Cable Label Matrix.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


# ── 1. LLDP / CDP Neighbor Auto-Wiring ───────────────────────────────────────

def _find_node(nodes: list[dict[str, Any]], by_mac: dict[str, dict[str, Any]], norm: Any, device: dict[str, Any]) -> dict[str, Any] | None:
    """The map device of a UniFi device: by any of its MAC addresses, else by address."""
    hit = next((by_mac[norm(m)] for m in device["macs"] if norm(m) in by_mac), None)
    return hit or next((n for n in nodes if isinstance(n, dict) and set(node_ips(n)) & set(device["ips"])), None)


def discover_lldp_cdp_links(topology: dict[str, Any], ask: dict[str, Any] | None = None, normalize_mac: Any = None, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """The links that the neighbour tables (LLDP and CDP over SNMP) of the switches, routers and access points show.
    `ask` holds community, version, port and timeout from the SNMP card. The UniFi consoles in `settings` give their neighbour
    tables without SNMP. Nothing is changed: the page shows the list."""
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    existing_pairs = set()
    for lk in links:
        a, b = str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")
        if a and b:
            existing_pairs.add(tuple(sorted((a, b))))

    norm = normalize_mac or (lambda m: str(m or "").strip().upper().replace("-", ":"))
    by_mac, by_name = _device_index([n for n in nodes if isinstance(n, dict)], norm)
    discovered: list[dict[str, Any]] = []
    unifi, unifi_failed = saved_neighbours(settings or {})
    unifi_nodes = [_find_node(nodes, by_mac, norm, u) for u in unifi]
    told = {str(n.get("id")) for n in unifi_nodes if n}  # no need to ask these over SNMP
    infra = [(n, node_ips(n)[0]) for n in nodes if n.get("category") in ("switch", "router", "ap", "unmanaged_switch") and node_ips(n) and str(n.get("id")) not in told][:24]

    def neighbours(host: str) -> list[dict[str, str]] | None:
        """None: the device does not answer over SNMP. The poll itself gives an empty list for that too."""
        opts = ask or {"timeout": 1.2}
        try:
            found = poll_lldp_cdp_neighbors(host, **opts)
            if not found:
                snmp_get(host, ["1.3.6.1.2.1.1.3.0"], **opts)
            return found
        except Exception:  # no answer, or an address SNMP cannot use
            return None

    # 1a. Neighbour tables, several devices at a time: one that does not answer costs seconds
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        answers = list(pool.map(neighbours, [ip for _, ip in infra]))
    not_on_map: list[dict[str, str]] = []
    heard = [(sw, "", found) for (sw, _ip), found in zip(infra, answers)] + [(n, u["name"], u["neighbours"]) for n, u in zip(unifi_nodes, unifi)]
    for sw, sw_name, found in heard:
        if sw is None and found:
            not_on_map.append({"name": sw_name, "mac": "", "port": "", "seenBy": ""})
        for nb in found or []:
            name = str(nb.get("remoteName") or "").strip().lower()
            target = by_mac.get(norm(nb.get("remoteMac") or "") or "-") or (by_name.get(name) or by_name.get(name.split(".")[0]) if name else None)
            if not target:
                not_on_map.append({"name": str(nb.get("remoteName") or ""), "mac": str(nb.get("remoteMac") or ""), "port": str(nb.get("remotePort") or ""),
                                   "seenBy": sw_name or str((sw or {}).get("label") or "")})
            if not target or not sw or target.get("id") == sw.get("id"):
                continue
            discovered.append({
                "srcId": str(sw["id"]),
                "srcLabel": str(sw.get("label") or sw.get("name") or sw["id"]),
                "dstId": str(target["id"]),
                "dstLabel": str(target.get("label") or target.get("name") or target["id"]),
                "srcPort": str(nb.get("localPort") or ""),
                "dstPort": str(nb.get("remotePort") or ""),
                "protocol": str(nb.get("protocol") or "LLDP"),
                "alreadyExists": tuple(sorted((str(sw["id"]), str(target["id"])))) in existing_pairs,
            })

    # 1b. Topology uplink/parent metadata heuristic (unwired nodes sharing uplinkId or switchPort)
    for n in nodes:
        nid = str(n.get("id") or "")
        up = str(n.get("uplinkId") or n.get("parentId") or "").strip()
        if nid and up and up != nid:
            dst = next((x for x in nodes if str(x.get("id")) == up), None)
            if dst:
                pair = tuple(sorted((nid, up)))
                if pair not in existing_pairs:
                    discovered.append({
                        "srcId": up,
                        "srcLabel": str(dst.get("label") or dst.get("name") or up),
                        "dstId": nid,
                        "dstLabel": str(n.get("label") or n.get("name") or nid),
                        "srcPort": str(n.get("switchPort") or ""),
                        "protocol": "Metadata",
                        "alreadyExists": False,
                    })

    # Both ends of a cable report it: list it once
    seen_p = set()
    unique = []
    for d in discovered:
        k = tuple(sorted((d["srcId"], d["dstId"])))
        if k not in seen_p:
            seen_p.add(k)
            unique.append(d)

    return {"ok": True, "probedSwitches": len(infra) + len(unifi) + unifi_failed, "answered": sum(1 for a in answers if a is not None) + len(unifi),
            "links": unique, "notOnMap": not_on_map[:40]}


def apply_discovered_links(topology: dict[str, Any], to_add: list[dict[str, Any]]) -> dict[str, Any]:
    links = topology.setdefault("links", [])
    existing = {tuple(sorted((str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")))) for lk in links if isinstance(lk, dict)}
    known = {str(n.get("id")) for n in (topology.get("nodes") or []) if isinstance(n, dict)}
    added = 0
    for item in to_add if isinstance(to_add, list) else []:
        if not isinstance(item, dict) or str(item.get("srcId")) not in known or str(item.get("dstId")) not in known:
            continue
        src = str(item.get("srcId") or "").strip()
        dst = str(item.get("dstId") or "").strip()
        if not src or not dst or src == dst:
            continue
        pair = tuple(sorted((src, dst)))
        if pair in existing:
            continue
        lk: dict[str, Any] = {
            "id": f"lldp-{src}-{dst}-{len(links) + 1}",
            "from": src,
            "to": dst,
            "type": "ethernet",
            "label": f"{str(item.get('protocol') or 'LLDP')[:12]}: {str(item.get('srcPort') or '?')[:40]} ↔ {str(item.get('dstPort') or '?')[:40]}",
        }
        for key in ("srcPort", "dstPort"):
            if _port_number(item.get(key)):
                lk[key] = _port_number(item.get(key))
        links.append(lk)
        existing.add(pair)
        added += 1
    return {"ok": True, "added": added, "totalLinks": len(links)}



# ── 4. BGP / OSPF & Multi-Cloud VPN Tunnel Summary ───────────────────────────

def build_routing_tunnels_overview(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    tunnels: list[dict[str, Any]] = []
    # Check configured cloud & VPN integrations
    az = (saved or {}).get("azure") or {}
    if az.get("enabled"):
        tunnels.append({"provider": "Azure", "name": "Azure S2S VPN / ExpressRoute", "state": "configured", "detail": az.get("subscriptionId") or "Subscription"})
    gcp = (saved or {}).get("gcp") or {}
    if gcp.get("enabled"):
        tunnels.append({"provider": "GCP", "name": "Google Cloud VPN", "state": "configured", "detail": gcp.get("projectId") or "Project"})
    v33 = (saved or {}).get("v33Cloud") or {}
    if (v33.get("aws") or {}).get("enabled"):
        tunnels.append({"provider": "AWS", "name": "AWS Site-to-Site VPN", "state": "configured", "detail": (v33.get("aws") or {}).get("region") or "eu-north-1"})
    if (v33.get("cloudflare") or {}).get("enabled"):
        tunnels.append({"provider": "Cloudflare", "name": "Cloudflare Zero Trust Tunnels", "state": "configured", "detail": "cloudflared"})
    vpn = (saved or {}).get("vpnMesh") or {}
    if vpn.get("enabled"):
        tunnels.append({"provider": str(vpn.get("provider") or "Tailscale").title(), "name": "Live VPN Mesh", "state": "configured", "detail": vpn.get("tailnet") or "Mesh"})

    # Links on the map marked as vpn / wan / bgp. Their state is that of the two devices: nothing measures the tunnel itself.
    by_id = {str(n.get("id")): n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)}
    for lk in (topology or {}).get("links") or []:
        ltype = str(lk.get("type") or "").lower()
        if any(k in ltype for k in ("vpn", "wan", "bgp", "ospf", "tunnel")):
            ends = [by_id.get(str(lk.get(k) or "")) or {} for k in ("from", "to")]
            on = [e.get("online") for e in ends]
            tunnels.append({
                "provider": ltype.upper(),
                "name": " ↔ ".join(str(e.get("label") or lk.get(k) or "?") for e, k in zip(ends, ("from", "to"))),
                "state": "down" if False in on else "up" if on == [True, True] else "configured",
                "detail": str(lk.get("label") or ""),
            })
    return {"ok": True, "tunnels": tunnels[:30]}


# ── 5. Interactive Patch-Panel & QR Cable Label Matrix ───────────────────────

def build_port_matrix(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    rows: list[dict[str, Any]] = []
    # Cables only: Wi-Fi, mesh backhaul, virtual and Zigbee/Matter links are not something you label.
    wireless = ("wifi", "wireless", "wlan", "backhaul", "mesh", "virtual", "vpn", "zigbee", "matter", "thread", "bluetooth", "ble", "zwave", "z-wave")
    import hashlib as _hl
    for lk in links:
        if str(lk.get("type") or "ethernet").strip().lower() in wireless:
            continue
        src_id = str(lk.get("from") or lk.get("source") or "")
        dst_id = str(lk.get("to") or lk.get("target") or "")
        sn = by_id.get(src_id) or {}
        dn = by_id.get(dst_id) or {}
        # Stable id: it was the link's position in the list, so adding or removing a link renumbered printed labels.
        ends = sorted([f"{src_id}:{lk.get('srcPort') or ''}", f"{dst_id}:{lk.get('dstPort') or ''}"])
        cable_id = str(lk.get("cableId") or "").strip() or "CBL-" + _hl.sha1("|".join(ends).encode("utf-8")).hexdigest()[:6].upper()
        rows.append({
            "cableId": cable_id,
            "srcId": src_id,
            "srcName": str(sn.get("label") or sn.get("name") or src_id),
            "srcPort": str(lk.get("srcPort") or "—"),
            "dstId": dst_id,
            "dstName": str(dn.get("label") or dn.get("name") or dst_id),
            "dstPort": str(lk.get("dstPort") or "—"),
            "dstIp": str(dn.get("ip") or ((dn.get("ips") or [""])[0])),
            "type": str(lk.get("type") or "ethernet"),
            "vlan": str(lk.get("vlan") or dn.get("vlan") or ""),
            "online": dn.get("online") if isinstance(dn.get("online"), bool) else None,
        })
    rows.sort(key=lambda r: (r["srcName"].lower(), r["srcPort"], r["dstName"].lower()))
    return {"ok": True, "rows": rows}


def qr_svg(text: str, px: int = 84) -> str:
    """A real, scannable QR code (byte mode, ECC L) as SVG with the standard 4-module quiet zone."""
    from lannoc_guest_wifi import encode_qr_matrix
    m = encode_qr_matrix(str(text or ""))
    n = len(m) + 8
    cells = "".join(f'<rect x="{c + 4}" y="{r + 4}" width="1" height="1"/>' for r, row in enumerate(m) for c, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><g fill="#000">{cells}</g></svg>')


# ── Feature router handlers (/api/v38/ipam/*, ping-matrix, changes) ──────────

def _route_ipam_summary(req: Any) -> None:
    req.send(200, build_ipam_pro_summary(req.topology()))


def _route_ipam_netbox_csv(req: Any) -> None:
    csv_bytes = export_netbox_csv(req.topology()).encode("utf-8")
    req.send_bytes(200, "text/csv; charset=utf-8", csv_bytes,
                   {"Content-Disposition": 'attachment; filename="lannoc-netbox-ipam.csv"'})


def _route_ping_matrix(req: Any) -> None:
    req.send(200, run_ping_matrix(req.settings(), req.topology()))


def _route_changes(req: Any) -> None:
    days_q = int(req.query("days", "30") or 30)
    q_txt = req.query("q", "")
    req.send(200, build_network_change_feed(req.data_dir, days=days_q, query=q_txt))


def _route_ipam_import_csv(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        with req.service("scan_lock"):  # a scan saving its older copy of the map would undo the import
            topo = req.topology()
            res = import_netbox_csv(str(body.get("csv") or ""), topo)
            if res.get("ok") and (res.get("added") or res.get("updated")):
                req.service("save_topology")(topo)
        req.send(200 if res.get("ok") else 400, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})



# ── Routes (/api/v39: LLDP/CDP discovery, routing tunnels, port matrix) ──

def _route_lldp_discover(req: Any) -> None:
    try:
        cfg = req.service("network_clients")["snmp"]["client"]
        ask = {"community": cfg.community or "public", "version": cfg.version or "v2c", "port": cfg.port or 161,
               "timeout": max(0.5, min(5.0, float(cfg.timeout_sec or 2.0)))}
        req.send(200, discover_lldp_cdp_links(req.topology(), ask, req.service("home_router")["normalize_mac"], req.settings()))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_lldp_apply(req: Any) -> None:
    body = req.body(allow_empty=False)
    with req.service("scan_lock"):
        topo = req.topology()
        res = apply_discovered_links(topo, body.get("links") or [])
        if res.get("added"):
            req.service("save_topology")(topo)
    req.send(200, res)


def _route_routing_tunnels(req: Any) -> None:
    saved = req.settings()
    req.send(200, build_routing_tunnels_overview(saved, req.topology()))


def _route_port_matrix(req: Any) -> None:
    res = build_port_matrix(req.topology())
    if req.query("qr") == "1":
        # QR codes for printed cable labels (scan opens the far-end device)
        from lannoc_ops_features import qr_svg as _qr_svg
        base = req.query("base")[:120]
        made: dict[str, str] = {}
        for r in (res.get("rows") or [])[:1000]:
            dst = str(r.get("dstId") or "")
            if dst not in made:
                made[dst] = _qr_svg(f"{base}/?node={urllib.parse.quote(dst, safe='')}", 72)
            r["qr"] = made[dst]
    req.send(200, res)

ROUTES = [
    ("GET",  "/api/v38/ipam/summary",    _route_ipam_summary,    None),
    ("GET",  "/api/v38/ipam/netbox.csv", _route_ipam_netbox_csv, None),
    ("GET",  "/api/v38/ping-matrix",     _route_ping_matrix,     None),
    ("GET",  "/api/v38/changes",         _route_changes,         None),
    ("POST", "/api/v38/ipam/import-csv", _route_ipam_import_csv, None),
    ("GET",  "/api/v39/lldp/discover",   _route_lldp_discover,   None),
    ("GET",  "/api/v39/routing-tunnels", _route_routing_tunnels, None),
    ("GET",  "/api/v39/port-matrix",     _route_port_matrix,     None),
    ("POST", "/api/v39/lldp/apply",      _route_lldp_apply,      None),
]


# ============================================================================
