"""Chaos Failover Simulator, Compliance Audit Pack ZIP, DNSBL/Public Net Intel, and Config Drift Check.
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

from lannoc_watchtower_arp import (
    check_arp_dhcp_guard,
    list_runbooks_and_incidents,
    scan_ssl_watchtower,
)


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
    runbooks = list_runbooks_and_incidents(saved, data_dir)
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


def _in_maintenance(data_dir: Path, item: dict[str, Any]) -> bool:
    """A maintenance window from the one store is running for this device (it used to ignore start and end)."""
    import lannoc_maintenance as _mw
    return _mw.active_window_for_device(Path(data_dir), ip=str(item.get("ip") or ""), node_id=str(item.get("id") or ""),
                                         label=str(item.get("label") or ""), room=str(item.get("room") or "")) is not None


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
    by_id = {str(n.get("id")): n for n in (topology.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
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
            "suppressed": st == "drifted" and _in_maintenance(data_dir, {**cur, "ip": str(by_id.get(nid, {}).get("ip") or (by_id.get(nid, {}).get("ips") or [""])[0]), "room": str(by_id.get(nid, {}).get("room") or "")}),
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


# ── Routes (/api/v44/config-drift: status, check, approve baseline) ──

def _route_config_drift_get(req: Any) -> None:
    saved = req.settings()
    req.send(200, get_config_drift_status(saved, req.topology(), req.data_dir))


def _route_config_drift_check(req: Any) -> None:
    req.send(200, req.update_settings(lambda cur: run_config_drift_check(cur, req.topology(), req.data_dir)))


def _route_config_drift_approve(req: Any) -> None:
    req.send(200, req.update_settings(lambda cur: approve_config_baseline(cur, req.topology(), req.data_dir)))


def _route_compliance_pack(req: Any) -> None:
    # Holds the full topology, asset register and backup / TLS state: administrators only (as backups).
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error": "Only an administrator can download the compliance pack."})
        return
    data, fname = build_compliance_audit_pack_zip(req.settings(), req.topology(), req.data_dir)
    req.send_bytes(200, "application/zip", data, {"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"})


def _route_net_intel(req: Any) -> None:
    req.send(200, check_public_net_intel())


def _route_simulate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, simulate_chaos_failover(req.settings(), req.topology(), body.get("cutNodeIds") or [], body.get("cutLinkKeys") or []))


ROUTES = [
    ("GET",  "/api/v44/config-drift",          _route_config_drift_get,      None),
    ("POST", "/api/v44/config-drift/check",    _route_config_drift_check,    None),
    ("POST", "/api/v44/config-drift/approve",  _route_config_drift_approve,  None),
    ("GET", "/api/v44/compliance-pack", _route_compliance_pack, None),
    ("GET", "/api/v44/net-intel", _route_net_intel, None),
    ("POST", "/api/v44/chaos/simulate", _route_simulate, None),
]
