"""Health advisor, CIDR subnet planner, executive report, maintenance windows, power outage simulator, split-DNS check, asset register, and self-healing rules.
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

from lannoc_automation_locks import rule_devices, rule_lock
from lannoc_common import Remembered, csv_cell, node_ips, number_between, to_float
from lannoc_plugins_warroom import lock_refusal
from lannoc_rack_wol import load_rack_cabinets

# Z9 Control Center v4.0 — Smart Network Health Advisor, Attack Surface Grader,
#   Visual CIDR/VLAN Planner, Executive NOC Report, Planned Maintenance Windows,
#   UPS/Power Outage Simulator, Split-DNS Diagnostics Studio,
#   MSP Hardware Asset Register, and Self-Healing Automation Rules.
#   Zero external runtime dependencies (Python 3.12 stdlib only).
# ============================================================================


RISKY_PORTS = {
    23: "Telnet (cleartext)",
    445: "SMB exposed",
    3389: "RDP exposed",
    2375: "Unauthenticated Docker API",
    5900: "VNC exposed",
}


# ── 1 & 5. Smart Network Health Advisor & Attack Surface Audit ───────────────

def build_health_advisor(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    findings: list[dict[str, Any]] = []
    risky_nodes: list[dict[str, Any]] = []
    score = 100

    # Link degree map for SPOF detection
    deg: dict[str, int] = {}
    for lk in links:
        a, b = str(lk.get("from") or ""), str(lk.get("to") or "")
        if a:
            deg[a] = deg.get(a, 0) + 1
        if b:
            deg[b] = deg.get(b, 0) + 1

    ip_seen: dict[str, list[str]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
        if ip_s and (n.get("online") or n.get("dhcpStatic")):
            ip_seen.setdefault(ip_s, []).append(lbl)

        node_risks: list[str] = []
        if n.get("unapproved"):
            score -= 6
            node_risks.append("Unapproved MAC")
            findings.append({
                "severity": "warn",
                "category": "Security",
                "title": f"Unapproved device: {lbl}",
                "detail": f"MAC {n.get('mac') or '?'} ({ip_s or 'no IP'}) has not been approved yet.",
                "nodeId": nid,
            })

        if n.get("critical") and n.get("online") is False:  # a device nobody has checked yet is not offline
            score -= 12
            findings.append({
                "severity": "high",
                "category": "Availability",
                "title": f"Critical device offline: {lbl}",
                "detail": f"{ip_s or nid} is marked critical and currently unreachable.",
                "nodeId": nid,
            })

        # Risky open ports
        # Scans store open ports in "ports"; older data used "openPorts".
        ports = sorted({int(p) for p in list(n.get("ports") or []) + list(n.get("openPorts") or []) if str(p).isdigit()})
        for p in ports:
            if p in RISKY_PORTS:
                score -= 5
                node_risks.append(f":{p} {RISKY_PORTS[p]}")
                findings.append({
                    "severity": "high" if p in (23, 2375) else "warn",
                    "category": "Attack Surface",
                    "title": f"Risky port :{p} on {lbl}",
                    "detail": f"{RISKY_PORTS[p]} detected on {ip_s or lbl}.",
                    "nodeId": nid,
                })

        if n.get("portForwards"):
            node_risks.append(f"{len(n['portForwards'])} WAN forward(s)")

        if n.get("category") in ("switch", "router") and deg.get(nid, 0) >= 4:
            # Single uplink heuristic
            findings.append({
                "severity": "info",
                "category": "Resilience (SPOF)",
                "title": f"Potential SPOF: {lbl} ({deg[nid]} links)",
                "detail": "Core switch/router connects 4+ devices; verify redundant uplink or UPS protection.",
                "nodeId": nid,
            })

        if node_risks:
            risky_nodes.append({"id": nid, "label": lbl, "ip": ip_s, "risks": node_risks})

    for ip_s, devs in ip_seen.items():
        if len(devs) > 1:
            score -= 8
            findings.append({
                "severity": "high",
                "category": "IPAM",
                "title": f"Duplicate IP conflict: {ip_s}",
                "detail": f"Assigned to multiple devices: {', '.join(devs[:4])}",
                "nodeId": "",
            })

    sec = (saved or {}).get("security") or {}
    bm = (saved or {}).get("businessMode") or {}
    if bm.get("enabled") and not sec.get("requireLogin", True):  # the login screen is on unless someone turned it off
        score -= 5
        findings.append({
            "severity": "info",
            "category": "Security",
            "title": "Business Mode active without Private Login Gate",
            "detail": "Enable 'Require Login Screen (Private Mode)' in Settings -> Security to block unauthenticated reads.",
            "nodeId": "",
        })

    score = max(0, min(100, score))
    grade = "A+" if score >= 95 else "A" if score >= 88 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 45 else "F"
    sev_order = {"high": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda x: sev_order.get(x["severity"], 3))
    return {
        "ok": True,
        "score": score,
        "grade": grade,
        "findings": findings[:30],
        "findingCount": len(findings),
        "riskyNodes": risky_nodes[:25],
    }


# ── 2. Visual CIDR / VLAN Subnet Planner ─────────────────────────────────────

def plan_cidr_subnets(supernet_str: str, new_prefix: int) -> dict[str, Any]:
    net = ipaddress.IPv4Network(str(supernet_str or "10.10.0.0/22").strip(), strict=False)
    npfx = int(new_prefix or 24)
    if npfx < net.prefixlen or npfx > 30:
        raise ValueError(f"New prefix /{npfx} must be between /{net.prefixlen} and /30")
    subs = []
    for idx, sub in enumerate(net.subnets(new_prefix=npfx)):
        if idx >= 32:
            break
        # Counted, not listed: a /8 has 16 million addresses. The longest prefix here is /30, so there are always two hosts.
        usable = sub.num_addresses - 2
        gw = str(sub.network_address + 1)
        dhcp_start = str(sub.network_address + 10) if usable > 10 else str(sub.network_address + 2)
        dhcp_end = str(sub.broadcast_address - 1)
        subs.append({
            "vlanSuggest": 10 * (idx + 1),
            "cidr": str(sub),
            "network": str(sub.network_address),
            "gateway": gw,
            "dhcpRange": f"{dhcp_start} – {dhcp_end}",
            "broadcast": str(sub.broadcast_address),
            "usable": usable,
        })
    return {"ok": True, "supernet": str(net), "newPrefix": npfx, "subnets": subs}


# ── 3. Executive NOC Report (Printable HTML) ─────────────────────────────────

_AI_TEXT = Remembered(600)


def _ai_card(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path | None) -> str:
    """The AI summary, when the AI is set up and Settings has it in the reports. A model that does not answer leaves it out."""
    from lannoc_automation import generate_ai_exec_summary, get_v51_ai_options
    opts = get_v51_ai_options(saved)
    if data_dir is None or not (opts["aiConfigured"] and opts["includeInExecReports"]):
        return ""

    def ask() -> dict[str, Any]:
        r = generate_ai_exec_summary(saved, topology, data_dir)
        return {**r, "ok": not str(r["source"]).startswith("fallback")}
    states = [[n.get("id"), n.get("online")] for n in topology.get("nodes") or []]
    res = _AI_TEXT.get([opts["model"], (saved.get("uiPreferences") or {}).get("lang"), states], ask)
    if not res["ok"]:
        return ""
    return (f'<div class="card" style="margin-bottom:16px"><h2 style="margin:0 0 8px;font-size:16px">AI summary</h2>'
            f'<div style="white-space:pre-wrap;font-size:13px">{html.escape(res["narrative"])}</div>'
            f'<small style="color:var(--muted)">Written by {html.escape(res["source"])}: check it before you pass it on.</small></div>')


def render_executive_report_html(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path | None = None) -> str:
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online"))
    adv = build_health_advisor(saved, topology)
    now_local = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")
    # Only windows running now, from the one maintenance store (modules/rmm/lannoc_maintenance.py).
    maint = [w for w in list_maintenance_windows(data_dir) if w.get("active")] if data_dir else []
    assets = list_assets(topology)
    now_s = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    f_rows = "".join(
        f'<tr><td><span class="p {html.escape(f["severity"])}">{html.escape(f["severity"].upper())}</span></td>'
        f'<td>{html.escape(f["category"])}</td><td><b>{html.escape(f["title"])}</b><br><small>{html.escape(f["detail"])}</small></td></tr>'
        for f in adv["findings"][:15]
    ) or '<tr><td colspan="3">No open recommendations — network looks healthy!</td></tr>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Z9 Control Center Executive Report</title>
<style>
  :root{{--bg:#0b1120;--panel:#111827;--surface:#0f172a;--border:#263248;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8}}
  html[data-theme="light"]{{--bg:#f8fafc;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#64748b;--accent:#0284c7}}
  html[data-theme="slate"]{{--bg:#d9e0ea;--panel:#e6ebf2;--surface:#edf1f7;--border:#bcc7d8;--text:#0f172a;--muted:#475569;--accent:#0369a1}}
  html[data-theme="paper"]{{--bg:#e8e2d5;--panel:#f2ede2;--surface:#f7f3ea;--border:#cfc6b4;--text:#1f1b16;--muted:#5c5346;--accent:#0369a1}}
  body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0;padding:28px;line-height:1.45}}
  .wrap{{max-width:1080px;margin:0 auto}}
  .kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:18px 0}}
  .kpi{{border:1px solid var(--border);border-radius:12px;padding:14px 16px;background:var(--panel)}}
  .kpi .lbl{{font-size:12px;color:var(--muted);margin-bottom:4px}}
  .kpi .v{{font-size:24px;font-weight:800;color:var(--accent)}}
  .card{{border:1px solid var(--border);border-radius:12px;padding:16px;background:var(--panel)}}
  table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:10px}}
  th,td{{border-bottom:1px solid var(--border);padding:8px 10px;text-align:left}}
  th{{background:var(--surface);color:var(--muted);font-weight:700}}
  .p{{font-size:10px;font-weight:700;padding:2px 7px;border-radius:99px}}
  .high{{background:rgba(239,68,68,.16);color:#f87171;border:1px solid rgba(239,68,68,.4)}}
  .warn{{background:rgba(245,158,11,.16);color:#fbbf24;border:1px solid rgba(245,158,11,.4)}}
  .info{{background:rgba(56,189,248,.16);color:#38bdf8;border:1px solid rgba(56,189,248,.4)}}
  .btn{{padding:7px 14px;font-size:13px;font-weight:600;cursor:pointer;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:#0b1120}}
  @media print{{:root{{--bg:#ffffff;--panel:#ffffff;--surface:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#475569;--accent:#0284c7}}.np{{display:none}}body{{padding:12px}}}}
</style>
<script>
  try {{
    const th = localStorage.getItem("lanmap_theme_v1") || localStorage.getItem("theme");
    if (["light", "slate", "paper"].includes(th)) document.documentElement.setAttribute("data-theme", th);
    const custom = JSON.parse(localStorage.getItem("lanmap_custom_theme_v1") || "null");
    if (custom && typeof custom === "object") {{
      for (const [k, v] of Object.entries(custom)) if (v) document.documentElement.style.setProperty(k, v);
    }}
  }} catch (_) {{}}
</script></head><body>
  <div class="wrap">
    <div class="np" style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <span style="font-size:12px;color:var(--muted)">Z9 Control Center</span>
      <button class="btn" onclick="window.print()">🖨 Print / Save as PDF</button>
    </div>
    <h1 style="margin:0">🗺️ Z9 Control Center — Executive Network Health Report</h1>
    <div style="color:var(--muted);font-size:13px;margin-top:4px">Generated {now_s}</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">Security &amp; Health Grade</div><div class="v">{html.escape(adv['grade'])} ({adv['score']}/100)</div></div>
      <div class="kpi"><div class="lbl">Devices Online</div><div class="v">{online} / {len(nodes)}</div></div>
      <div class="kpi"><div class="lbl">Active Maintenance</div><div class="v">{len(maint)}</div></div>
      <div class="kpi"><div class="lbl">Tracked Asset Value</div><div class="v">€{assets['totalCost']:.0f}</div></div>
    </div>
    {_ai_card(saved, topology, data_dir)}
    <div class="card">
      <h2 style="margin:0 0 8px;font-size:16px">Top Health &amp; Security Recommendations</h2>
      <table><thead><tr><th>Severity</th><th>Category</th><th>Finding</th></tr></thead><tbody>{f_rows}</tbody></table>
    </div>
  </div>
</body></html>"""


# ── 4. Planned Maintenance Windows ───────────────────────────────────────────
# The card edits the one maintenance store (modules/rmm/lannoc_maintenance.py), so its windows mute
# outage alerts like the RMM calendar's. It shows the one-off windows that cover map devices.

def list_maintenance_windows(data_dir: Path) -> list[dict[str, Any]]:
    import lannoc_maintenance as _mw
    return _mw.ops_advisor_view(Path(data_dir))


def add_maintenance_window(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    import lannoc_maintenance as _mw
    return _mw.add_ops_advisor_window(Path(data_dir), body)


def delete_maintenance_window(data_dir: Path, win_id: str) -> list[dict[str, Any]]:
    import lannoc_maintenance as _mw
    _mw.delete_window(Path(data_dir), str(win_id or ""))
    return _mw.ops_advisor_view(Path(data_dir))


# ── 6. UPS / Power Outage Simulator ──────────────────────────────────────────

def simulate_power_outage(topology: dict[str, Any], cabinets: list[dict[str, Any]], battery_wh: float = 450.0) -> dict[str, Any]:
    """Who stays on when the power goes, and for how long. The watts are those set in the Rack Designer; a device without
    them counts as a typical 25 W (server, NAS) or 12 W and is marked "estimated"."""
    nodes = (topology or {}).get("nodes") or []
    wh = number_between("wh", battery_wh, 1, 1_000_000)
    watts_by_node: dict[str, float] = {}
    for cab in cabinets or []:
        for sl in cab.get("slots") or []:
            w = to_float(sl.get("watts"))
            if sl.get("nodeId") and w and w > 0:
                watts_by_node[str(sl["nodeId"])] = watts_by_node.get(str(sl["nodeId"]), 0.0) + w

    protected = []
    unprotected = []
    total_ups_watts = 0.0
    for n in nodes:
        nid = str(n.get("id") or "")
        lbl = str(n.get("label") or n.get("name") or nid)
        cat = str(n.get("category") or "")
        on_ups = bool(n.get("upsProtected") or n.get("critical") or cat in ("router", "modem", "switch", "ups"))
        w = watts_by_node.get(nid, 25.0 if cat in ("server", "nas") else 12.0)
        if on_ups:
            total_ups_watts += w
            protected.append({"id": nid, "label": lbl, "watts": round(w, 1), "estimated": nid not in watts_by_node})
        else:
            unprotected.append({"id": nid, "label": lbl, "watts": round(w, 1), "estimated": nid not in watts_by_node})

    est_min = round((wh * 0.85 / max(5.0, total_ups_watts)) * 60.0, 1)
    return {
        "ok": True,
        "batteryWh": wh,
        "protectedLoadW": round(total_ups_watts, 1),
        "estRuntimeMin": est_min,
        "protectedCount": len(protected),
        "unprotectedCount": len(unprotected),
        "protected": protected[:30],
        "unprotected": unprotected[:30],
    }


# ── 7. Split-DNS & Resolver Diagnostics Studio (Pure UDP DNS) ────────────────

def _udp_dns_a_query(domain: str, resolver_ip: str, timeout: float = 2.0) -> list[str]:
    txid = secrets.randbelow(65535)
    header = struct.pack(">HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    # "idna" turns ä into the form that DNS uses, and refuses a part that is too long
    qname = b"".join(bytes([len(p)]) + p for p in domain.strip(".").encode("idna").split(b".") if p) + b"\x00"
    packet = header + qname + struct.pack(">HH", 1, 1)  # QTYPE=A, QCLASS=IN
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(packet, (resolver_ip, 53))
        data, _ = sock.recvfrom(1024)
    finally:
        sock.close()
    if len(data) < 12 or data[:2] != header[:2]:
        raise ValueError("Not an answer to this question")
    ancount = struct.unpack(">H", data[6:8])[0]
    idx = 12
    while idx < len(data) and data[idx] != 0:
        idx += data[idx] + 1
    idx += 5  # null + QTYPE + QCLASS
    ips: list[str] = []
    for _ in range(ancount):
        if idx + 12 > len(data):
            break
        if (data[idx] & 0xC0) == 0xC0:
            idx += 2
        else:
            while idx < len(data) and data[idx] != 0:
                idx += data[idx] + 1
            idx += 1
        if idx + 10 > len(data):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[idx:idx + 10])
        idx += 10
        if rtype == 1 and rdlen == 4 and idx + 4 <= len(data):
            ips.append(socket.inet_ntoa(data[idx:idx + 4]))
        idx += rdlen
    return ips


def run_split_dns_check(domain: str) -> dict[str, Any]:
    dom = str(domain or "").strip()
    if not dom:
        raise ValueError("Hostname / domain is required")
    local_ips: list[str] = []
    try:
        local_ips = sorted({ai[4][0] for ai in socket.getaddrinfo(dom, None, socket.AF_INET)})
    except Exception:
        pass
    answers: dict[str, list[str]] = {}  # only the resolvers that answered; an empty list means "no such name"
    for resolver in ("1.1.1.1", "8.8.8.8"):
        try:
            answers[resolver] = sorted(set(_udp_dns_a_query(dom, resolver)))
        except Exception:
            pass
    cf_ips, gg_ips = answers.get("1.1.1.1", []), answers.get("8.8.8.8", [])
    sinkholed = any(ip in ("0.0.0.0", "127.0.0.1") for ip in local_ips)
    # Split DNS: the local resolver knows a private address that the public ones do not give. Two different public
    # addresses prove nothing, because large sites answer everyone differently.
    public = {ip for ips in answers.values() for ip in ips}
    split_detected = bool(answers) and not sinkholed and any(not ipaddress.ip_address(ip).is_global and ip not in public for ip in local_ips)
    return {
        "ok": True,
        "domain": dom,
        "local": local_ips,
        "cloudflare": cf_ips,
        "google": gg_ips,
        "answered": sorted(answers),
        "sinkholed": sinkholed,
        "splitDns": split_detected,
    }


# ── 8. MSP Hardware Asset Register ───────────────────────────────────────────

def list_assets(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    rows = []
    total_cost = 0.0
    for n in nodes:
        meta = n.get("asset") if isinstance(n.get("asset"), dict) else {}
        cost = to_float(meta.get("cost")) or 0.0
        total_cost += cost
        rows.append({
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "vendor": str(n.get("vendor") or ""),
            "room": str(n.get("room") or ""),
            "serial": str(meta.get("serial") or ""),
            "purchaseDate": str(meta.get("purchaseDate") or ""),
            "warrantyEnd": str(meta.get("warrantyEnd") or ""),
            "cost": cost,
        })
    return {"ok": True, "totalCost": round(total_cost, 2), "assets": rows}


def update_node_asset(topology: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    nid = str(body.get("nodeId") or "").strip()
    node = next((n for n in (topology or {}).get("nodes") or [] if str(n.get("id")) == nid), None)
    if not node:
        raise ValueError("Device not found in topology")
    node["asset"] = {
        "serial": str(body.get("serial") or "").strip()[:64],
        "purchaseDate": str(body.get("purchaseDate") or "").strip()[:20],
        "warrantyEnd": str(body.get("warrantyEnd") or "").strip()[:20],
        "cost": number_between("cost", body.get("cost") or 0, 0, 1_000_000_000),
    }
    return {"ok": True, "nodeId": nid, "asset": node["asset"]}


def export_assets_csv(topology: dict[str, Any]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Device", "Vendor", "Location", "Serial", "Purchase Date", "Warranty End", "Cost (EUR)"])
    for r in list_assets(topology)["assets"]:
        w.writerow([csv_cell(r[k]) for k in ("label", "vendor", "room", "serial", "purchaseDate", "warrantyEnd", "cost")])
    return buf.getvalue()


# ── 9. Self-Healing Automation Rules ─────────────────────────────────────────

def list_self_heal_rules(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v40SelfHeal")
    return list(arr) if isinstance(arr, list) else []


def save_self_heal_rule(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    target = str(body.get("target") or "").strip()
    action = str(body.get("action") or "alert").strip()
    if not target:
        raise ValueError("Monitored device / target is required")
    rule = {
        "id": str(body.get("id") or secrets.token_hex(6)),
        "enabled": bool(body.get("enabled", True)),
        "target": target,
        "offlineMin": max(1, int(body.get("offlineMin") or 2)),
        "action": action,
        "actionTarget": str(body.get("actionTarget") or "").strip(),
        "cooldownMin": max(5, int(body.get("cooldownMin") or 15)),
    }
    arr = [r for r in list_self_heal_rules(saved) if r.get("id") != rule["id"]]
    arr.insert(0, rule)
    saved["v40SelfHeal"] = arr[:30]
    return rule


_SELF_HEAL_OFFLINE_SINCE: dict[str, float] = {}


def due_self_heal_rules(saved: dict[str, Any], topology: dict[str, Any]) -> list[str]:
    """Rule ids whose device has been offline for offlineMin minutes and whose cooldown has passed.
    Called by the background loop; the rules used to run only from the Run button."""
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    due: list[str] = []
    now = time.time()
    for r in list_self_heal_rules(saved):
        rid = str(r.get("id") or "")
        if not r.get("enabled", True) or not rid:
            continue
        tgt = str(r.get("target") or "").strip().lower()
        node = next((n for n in nodes if tgt in (*node_ips(n), str(n.get("id") or "").lower(), str(n.get("label") or "").lower())), None)
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        if not off:
            _SELF_HEAL_OFFLINE_SINCE.pop(rid, None)
            continue
        since = _SELF_HEAL_OFFLINE_SINCE.setdefault(rid, now)
        if now - since < max(1, int(r.get("offlineMin") or 2)) * 60:
            continue
        last = str(r.get("lastRun") or "")
        try:
            last_ts = calendar.timegm(time.strptime(last, "%Y-%m-%dT%H:%M:%SZ")) if last else 0.0
        except ValueError:
            last_ts = 0.0
        if now - last_ts < max(5, int(r.get("cooldownMin") or 15)) * 60:
            continue
        due.append(rid)
    return due


def delete_self_heal_rule(saved: dict[str, Any], rule_id: str) -> list[dict[str, Any]]:
    arr = [r for r in list_self_heal_rules(saved) if str(r.get("id")) != str(rule_id)]
    saved["v40SelfHeal"] = arr
    return arr


def _outcome(res: dict[str, Any], done: str, failed: str) -> dict[str, Any]:
    if res.get("ok"):
        return {"ok": True, "message": done}
    why = res.get("error") or res.get("message") or ""
    return {"ok": False, "message": f"{failed}: {why}" if why else failed}


def execute_self_heal_rule(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Any,
    rule_id: str,
    check_lock: bool = True,
) -> dict[str, Any]:
    """Execute a Self-Healing Automation Rule (Ansible Playbook, Semaphore/AWX Template, etc.).
    A device that somebody locked is left alone: "skipped" is True, and lastRun stays, so that the rule runs once the
    lock is gone if the device is still offline."""
    from pathlib import Path
    rules = list_self_heal_rules(saved)
    rule = next((r for r in rules if str(r.get("id")) == str(rule_id)), None)
    if not rule:
        raise ValueError("Self-healing rule not found")
    lock = rule_lock(Path(data_dir), topology, rule) if check_lock else None
    if lock:
        return {"ok": False, "skipped": True, "first": lock["first"], "message": f"Skipped: {lock['error']}"}

    action = str(rule.get("action") or "alert").strip().lower()
    action_target = str(rule.get("actionTarget") or "").strip()
    target = str(rule.get("target") or "").strip()
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    result: dict[str, Any]
    if action == "ansible_playbook":
        if not action_target:
            raise ValueError("Playbook filename is required (e.g. ping-all.yml)")
        from lannoc_ansible import run_playbook_async
        res = run_playbook_async(Path(data_dir), topology, action_target, limit_target=target)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "Failed to launch Ansible playbook")
        job = res.get("job") or {}
        result = {"ok": True, "action": action, "message": f"Ansible playbook {action_target} started (Job {job.get('id', '?')})", "job": job}
    elif action == "ansible_semaphore":
        if not action_target:
            raise ValueError("Semaphore / AWX Template ID is required")
        from lannoc_ansible import trigger_bridge_template
        res = trigger_bridge_template(saved, action_target)
        result = {"ok": True, "action": action, "message": f"Triggered {res.get('provider', 'Semaphore/AWX')} template #{action_target}", "bridge": res}
    elif action == "power_cycle":
        # These four used to answer "queued" without doing anything.
        from lannoc_ops_features import power_cycle_plug
        plug = action_target or target
        kind = "ha" if plug.startswith("switch.") else "shelly"
        res = power_cycle_plug(saved, {"kind": kind, "target": plug, "delaySec": 10})
        result = {"action": action, **_outcome(res, f"Power-cycled smart plug '{plug}'", f"Smart plug '{plug}' was not power-cycled"), "plug": res}
    elif action == "docker_restart":
        # "container" (local Docker socket) or "container@host[:port]" (Docker TCP API)
        cont, _, host = (action_target or "").partition("@")
        if not cont.strip():
            raise ValueError("Container name is required (container or container@docker-host:2375)")
        h, _, prt = host.partition(":")
        from lannoc_ops_features import run_docker_quick_action
        res = run_docker_quick_action(cont.strip(), "restart", host=h.strip(), port=int(prt or 2375))
        result = {"action": action, **_outcome(res, f"Restarted Docker container '{cont.strip()}'", f"Docker container '{cont.strip()}' was not restarted"), "docker": res}
    elif action == "proxmox_reboot":
        # "node/vmid" or "node/qemu|lxc/vmid"
        parts = [p for p in (action_target or "").split("/") if p.strip()]
        if len(parts) not in (2, 3):
            raise ValueError("Proxmox target must be node/vmid or node/lxc/vmid (e.g. pve1/105)")
        node, vt, vmid = (parts[0], "qemu", parts[1]) if len(parts) == 2 else (parts[0], parts[1], parts[2])
        from lannoc_ops_features import run_proxmox_quick_action
        res = run_proxmox_quick_action(saved, node, vt, vmid, "reboot")
        result = {"action": action, **_outcome(res, f"Rebooted Proxmox {vt} {vmid} on {node}", f"Proxmox {vt} {vmid} on {node} was not rebooted"), "proxmox": res}
    else:
        from lannoc_ops_features import send_routed_alert
        res = send_routed_alert(saved, "Self-healing rule", f"{target} has been offline for {rule.get('offlineMin')}+ minutes", severity="critical")
        sent = f"Routed alert not sent for '{target}': quiet hours" if res.get("suppressed") else f"Routed alert sent for '{target}'"
        result = {"action": "alert", **_outcome(res, sent, f"Routed alert not sent for '{target}'"), "alert": res}

    rule["lastRun"] = now_iso
    saved["v40SelfHeal"] = rules
    return result


# ── Feature router handlers (/api/v40/*) ─────────────────────────────────────

def _route_advisor(req: Any) -> None:
    req.send(200, build_health_advisor(req.settings(), req.topology()))


def _route_exec_report(req: Any) -> None:
    html_bytes = render_executive_report_html(req.settings(), req.topology(), req.data_dir).encode("utf-8")
    req.send_bytes(200, "text/html; charset=utf-8", html_bytes)


def _route_maintenance_get(req: Any) -> None:
    req.send(200, {"ok": True, "windows": list_maintenance_windows(req.data_dir)})


def _route_power_sim(req: Any) -> None:
    req.send(200, simulate_power_outage(req.topology(), load_rack_cabinets(req.data_dir), battery_wh=req.query("wh", "450") or 450))


def _route_assets_get(req: Any) -> None:
    req.send(200, list_assets(req.topology()))


def _route_assets_csv(req: Any) -> None:
    csv_bytes = export_assets_csv(req.topology()).encode("utf-8")
    req.send_bytes(200, "text/csv; charset=utf-8", csv_bytes,
                   {"Content-Disposition": 'attachment; filename="lannoc-assets.csv"'})


def _route_self_heal_get(req: Any) -> None:
    req.send(200, {"ok": True, "rules": list_self_heal_rules(req.settings())})


def _route_cidr_plan(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        res = plan_cidr_subnets(str(body.get("supernet") or "10.10.0.0/22"), int(body.get("newPrefix") or 24))
        req.send(200, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_dns_studio(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        req.send(200, run_split_dns_check(str(body.get("domain") or "")))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_maintenance_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        item = add_maintenance_window(req.data_dir, body)
        req.send(200, {"ok": True, "item": item, "windows": list_maintenance_windows(req.data_dir)})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_maintenance_delete(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        req.send(200, {"ok": True, "windows": delete_maintenance_window(req.data_dir, str(body.get("id") or ""))})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_assets_save(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        with req.service("scan_lock"):  # a scan saving its older copy of the map would undo it
            topo = req.topology()
            res = update_node_asset(topo, body)
            req.service("save_topology")(topo)
        req.send(200, res)
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_self_heal_post(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        def _mut(cur: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
            rule = save_self_heal_rule(cur, body)
            return rule, list_self_heal_rules(cur)
        rule, rules = req.update_settings(_mut)
        req.send(200, {"ok": True, "rule": rule, "rules": rules})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_self_heal_delete(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        rules = req.update_settings(lambda cur: delete_self_heal_rule(cur, str(body.get("id") or "")))
        req.send(200, {"ok": True, "rules": rules})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def _route_self_heal_run(req: Any) -> None:
    try:
        body = req.body(allow_empty=False)
        rid = str(body.get("id") or "")
        rule = next((r for r in list_self_heal_rules(req.settings()) if str(r.get("id")) == rid), None)
        if rule and lock_refusal(req, body, *rule_devices(rule)):
            return
        # The action may take a minute; every other save would wait if it ran inside update_settings.
        res = execute_self_heal_rule(req.settings(), req.topology(), req.data_dir, rid, check_lock=False)

        def _stamp(cur: dict[str, Any]) -> list[dict[str, Any]]:
            for r in cur.get("v40SelfHeal") or []:
                if isinstance(r, dict) and str(r.get("id")) == rid:
                    r["lastRun"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            return list_self_heal_rules(cur)
        req.send(200, {**res, "rules": req.update_settings(_stamp)})
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET",  "/api/v40/advisor",            _route_advisor,            None),
    ("GET",  "/api/v40/exec-report",        _route_exec_report,        None),
    ("GET",  "/api/v40/maintenance",        _route_maintenance_get,    None),
    ("GET",  "/api/v40/power-sim",          _route_power_sim,          None),
    ("GET",  "/api/v40/assets",             _route_assets_get,         None),
    ("GET",  "/api/v40/assets.csv",         _route_assets_csv,         None),
    ("GET",  "/api/v40/self-heal",          _route_self_heal_get,      None),
    ("POST", "/api/v40/cidr/plan",          _route_cidr_plan,          None),
    ("POST", "/api/v40/dns-studio",         _route_dns_studio,         None),
    ("POST", "/api/v40/maintenance",        _route_maintenance_post,   None),
    ("POST", "/api/v40/maintenance/delete", _route_maintenance_delete, None),
    ("POST", "/api/v40/assets/save",        _route_assets_save,        None),
    ("POST", "/api/v40/self-heal",          _route_self_heal_post,     None),
    ("POST", "/api/v40/self-heal/delete",   _route_self_heal_delete,   None),
    ("POST", "/api/v40/self-heal/run",      _route_self_heal_run,      None),
]
