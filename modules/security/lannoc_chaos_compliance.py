"""Chaos Failover Simulator, Compliance Audit Pack ZIP, and DNSBL/Public Net Intel.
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

from lannoc_common import ip_or_blank, node_ips
from lannoc_watchtower_arp import (
    check_arp_dhcp_guard,
    list_runbooks_and_incidents,
    scan_ssl_watchtower,
)


import lannoc_asset_register
import lannoc_health_advisor
from lannoc_config_drift import get_config_drift_status
import lannoc_automation as v41
import lannoc_automation as v43


# ── 1. Chaos / Failover Simulator ────────────────────────────────────────────

def simulate_chaos_failover(
    saved: dict[str, Any],
    topology: dict[str, Any],
    cut_node_ids: list[str] | None = None,
    cut_link_keys: list[str] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    links = [lk for lk in (topology.get("links") or []) if isinstance(lk, dict)]
    cut_nodes, cut_links = (
        {str(x) for x in (ids if isinstance(ids, (list, tuple, set)) else [ids]) if x} for ids in (cut_node_ids, cut_link_keys))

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

    # The network hangs on the internet; without it on the map, on the modem, and else on the routers.
    orig_roots: list[str] = []
    for names in (("wan",), ("modem", "modem-isp"), ("router", "firewall", "gw-1")):
        found = [nid for nid, n in node_map.items() if str(n.get("category") or "").lower() in names or nid in names]
        if any(adj_orig[nid] for nid in found):
            orig_roots = found
            break
    orig_roots = orig_roots or list(node_map)[:1]
    roots = [nid for nid in orig_roots if nid not in cut_nodes]

    def _bfs(graph: dict[str, set[str]], start_ids: list[str]) -> dict[str, int]:
        """{device: steps from the start}"""
        seen = {nid: 0 for nid in start_ids}
        q = deque(start_ids)
        while q:
            cur = q.popleft()
            for nb in graph.get(cur, ()):
                if nb not in seen:
                    seen[nb] = seen[cur] + 1
                    q.append(nb)
        return seen

    before = _bfs(adj_orig, orig_roots)
    reachable_before, reachable_after = set(before), set(_bfs(adj, roots))

    isolated = sorted(
        [
            {
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "ip": next(iter(node_ips(node_map[nid])), ""),
                "critical": bool(node_map[nid].get("critical")),
                "category": str(node_map[nid].get("category") or ""),
            }
            for nid in (reachable_before - reachable_after - cut_nodes)
        ],
        key=lambda x: (not x["critical"], x["label"].lower()),
    )

    # Devices that lost their way to the internet and still reach it another way
    failover_survived = []
    for nid in sorted(reachable_after):
        if any(before[nb] < before.get(nid, 0) for nb in adj_orig[nid] - adj[nid] if nb in before):
            failover_survived.append({
                "id": nid,
                "label": str(node_map[nid].get("label") or nid),
                "remainingLinks": len(adj[nid]),
            })

    # The automations that would start: "device offline" for one of these, by its id, name or address, as the engine compares
    gone = set()
    for nid in (cut_nodes & set(node_map)) | {x["id"] for x in isolated}:
        gone |= {str(t).strip().lower() for t in (nid, node_map[nid].get("label"), *node_ips(node_map[nid])) if t}
    triggered_flows = []
    for fl in v41.list_flows(saved):
        targets = [str((fn.get("cfg") or {}).get("target") or "").strip() for fn in (fl.get("nodes") or [])
                   if isinstance(fn, dict) and fn.get("type") == "trigger_offline"]
        hit = next((tgt for tgt in targets if tgt.lower() in gone), "")
        if hit and fl.get("enabled", True):
            triggered_flows.append({"id": fl.get("id"), "name": fl.get("name"), "target": hit})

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
    advisor = lannoc_health_advisor.build_health_advisor(saved, topology)
    from lannoc_backup_audit import build_backup_audit
    backup = build_backup_audit(saved, data_dir)
    ssl_rep = scan_ssl_watchtower(saved)
    arp_rep = check_arp_dhcp_guard(saved, topology)
    runbooks = list_runbooks_and_incidents(saved, data_dir)
    assets_csv = lannoc_asset_register.export_assets_csv(topology)
    drift = get_config_drift_status(saved, topology, data_dir)

    today = time.strftime("%Y-%m-%d", time.gmtime())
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
        ("ARP Baseline Guard", bool(arp_rep["liveArpCount"]) and not arp_rep["alerts"], f"{len(arp_rep['alerts'])} alerts" if arp_rep["liveArpCount"] else "Not checked: the address table of the server is empty"),
        ("TLS Certificate Watchtower", bool(tls_res) and not tls_bad, f"{len(tls_res)} endpoints tracked, {len(tls_bad)} expiring within 7 days or unreachable" if tls_res else "No TLS endpoints tracked"),
        ("Config Drift Baseline Clean", drift["initialized"] and not drift["driftedCount"],
         f"{drift['driftedCount']} drifted devices" if drift["initialized"] else "No baseline approved yet"),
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
    return buf.getvalue(), f"Z9-Compliance-Pack-{today}.zip"


# ── 3. Public IPv4/IPv6 ASN, Peering & DNSBL Monitor ─────────────────────────

DNSBL_ZONES = [
    ("Spamhaus ZEN", "zen.spamhaus.org"),
    ("SpamCop", "bl.spamcop.net"),
    ("Barracuda", "b.barracudacentral.org"),
]


def _http_get_text(url: str, timeout: float = 4.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Z9-Control-Center"})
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
            ipv4, ipv6 = ip_or_blank(j.get("ip"), 4), ip_or_blank(j.get("ip"), 6)
            conn = j.get("connection") if isinstance(j.get("connection"), dict) else {}
            if conn.get("asn"):
                asn = f"AS{conn['asn']}"
            org = str(conn.get("isp") or conn.get("org") or "")
            country = str(j.get("country_code") or "")
    except Exception:
        pass

    if not ipv4:
        try:
            ipv4 = ip_or_blank(_http_get_text("https://api.ipify.org", timeout=3.5), 4)
        except Exception:
            pass

    try:
        ipv6 = ip_or_blank(_http_get_text("https://api6.ipify.org", timeout=2.5), 6) or ipv6
    except Exception:
        pass

    if ipv4 or ipv6:
        try:
            rdns = socket.gethostbyaddr(ipv4 or ipv6)[0]
        except Exception:
            rdns = ""

    dnsbl: list[dict[str, Any]] = []
    if ipv4:
        from lannoc_dnsbl_audit import lookup_dnsbl
        for label, zone in DNSBL_ZONES:
            listed, ans = lookup_dnsbl(ipv4, zone)
            dnsbl.append({"name": label, "zone": zone, "listed": bool(listed), "checked": listed is not None, "code": ans if listed else ""})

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


# ── Routes ──

def _route_compliance_pack(req: Any) -> None:
    # Holds the full topology, asset register and backup / TLS state: administrators only (as backups).
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "baselineAuthReq", "error": "Admin PIN or API Key required"})
        return
    data, fname = build_compliance_audit_pack_zip(req.settings(), req.topology(), req.data_dir)
    req.send_bytes(200, "application/zip", data, {"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"})


def _route_net_intel(req: Any) -> None:
    req.send(200, check_public_net_intel())


def _route_simulate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, simulate_chaos_failover(req.settings(), req.topology(), body.get("cutNodeIds") or [], body.get("cutLinkKeys") or []))


ROUTES = [
    ("GET", "/api/v44/compliance-pack", _route_compliance_pack, None),
    ("GET", "/api/v44/net-intel", _route_net_intel, None),
    ("POST", "/api/v44/chaos/simulate", _route_simulate, None),
]
