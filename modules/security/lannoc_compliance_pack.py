"""The compliance pack (/api/v44/compliance-pack): one ZIP with the evidence for ISO 27001 and NIS2."""
from __future__ import annotations

import html
import io
import json
import lannoc_asset_register
import lannoc_health_advisor
import time
import zipfile
from pathlib import Path
from typing import Any

from lannoc_config_drift import get_config_drift_status
from lannoc_arp_guard import check_arp_dhcp_guard
from lannoc_certificate_watch import scan_ssl_watchtower
from lannoc_device_runbook import list_runbooks_and_incidents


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


def _route_compliance_pack(req: Any) -> None:
    # Holds the full topology, asset register and backup / TLS state: administrators only (as backups).
    if not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "baselineAuthReq", "error": "Admin PIN or API Key required"})
        return
    data, fname = build_compliance_audit_pack_zip(req.settings(), req.topology(), req.data_dir)
    req.send_bytes(200, "application/zip", data, {"Content-Disposition": f'attachment; filename="{fname}"', "Cache-Control": "no-store"})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v44/compliance-pack", _route_compliance_pack, None),
]
