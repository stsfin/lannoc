"""Audit bundle of a site without internet: exported there to a USB stick, imported here."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json as load_json_file, write_json as save_json_file
from lannoc_msp_fleet_data import _safe_list_tickets
from lannoc_msp_dashboard import get_msp_dashboard_summary


def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def export_airgap_audit_bundle(
    data_dir: Path,
    topology: dict[str, Any] | None = None,
    site_tag: str = "airgap-site",
    app_version: str = "5.7.0",
) -> dict[str, Any]:
    """Build a SHA-256 verifiable USB Audit-Pull bundle (audit log, compliance, topology, tickets)."""
    audit_lines: list[dict[str, Any]] = []
    audit_path = data_dir / "rmm_audit.jsonl"
    if audit_path.exists():
        try:
            lines = audit_path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
            for ln in lines:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    audit_lines.append(json.loads(ln))
                except Exception:
                    audit_lines.append({"raw": ln})
        except Exception:
            pass

    msp = get_msp_dashboard_summary(data_dir, topology)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    slim_nodes = [
        {
            "id": n.get("id"),
            "label": n.get("label"),
            "ip": n.get("ip"),
            "mac": n.get("mac"),
            "type": n.get("type"),
            "vendor": n.get("vendor"),
            "online": n.get("online", True),
        }
        for n in (nodes if isinstance(nodes, list) else [])[:500]
        if isinstance(n, dict)
    ]

    payload = {
        "site_tag": str(site_tag or "airgap-site").strip()[:64],
        "exported_at": now_iso(),
        "app_version": app_version,
        "fleet_summary": msp["fleet"],
        "patching_summary": msp["patching"],
        "security_summary": msp["security"],
        "operations_summary": msp["operations"],
        "topology_nodes": slim_nodes,
        "audit_log_entries": audit_lines,
        "open_tickets": _safe_list_tickets(data_dir)[:200],
    }
    digest = _canonical_sha256(payload)
    return {
        "ok": True,
        "format": "lannoc-airgap-audit-v1",
        "sha256": digest,
        "payload": payload,
    }


def import_airgap_audit_bundle(data_dir: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Verify SHA-256 manifest of an imported USB Audit-Pull bundle and store it as a remote site."""
    if not isinstance(bundle, dict) or bundle.get("format") != "lannoc-airgap-audit-v1":
        return {"ok": False, "error": "Invalid bundle format (expected lannoc-airgap-audit-v1)"}
    payload = bundle.get("payload")
    expected_sha = str(bundle.get("sha256") or "").strip().lower()
    if not isinstance(payload, dict) or len(expected_sha) != 64:
        return {"ok": False, "error": "Missing payload or SHA-256 manifest"}
    actual_sha = _canonical_sha256(payload)
    if actual_sha != expected_sha:
        return {"ok": False, "error": "SHA-256 integrity check failed — bundle may be corrupted or tampered"}

    site_tag = str(payload.get("site_tag") or "airgap-site").strip()[:64]
    safe_slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in site_tag.lower()).strip("_") or "airgap_site"
    sites_dir = data_dir / "airgap_sites"
    sites_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "site_id": safe_slug,
        "site_tag": site_tag,
        "imported_at": now_iso(),
        "exported_at": str(payload.get("exported_at") or ""),
        "app_version": str(payload.get("app_version") or ""),
        "sha256": actual_sha,
        "verified": True,
        "fleet_summary": payload.get("fleet_summary") or {},
        "patching_summary": payload.get("patching_summary") or {},
        "security_summary": payload.get("security_summary") or {},
        "operations_summary": payload.get("operations_summary") or {},
        "node_count": len(payload.get("topology_nodes") or []),
        "audit_entry_count": len(payload.get("audit_log_entries") or []),
        "ticket_count": len(payload.get("open_tickets") or []),
    }
    save_json_file(sites_dir / f"{safe_slug}.json", {"meta": record, "payload": payload})
    return {"ok": True, "site": record}


def list_imported_airgap_sites(data_dir: Path) -> dict[str, Any]:
    sites_dir = data_dir / "airgap_sites"
    sites: list[dict[str, Any]] = []
    if sites_dir.exists():
        for p in sorted(sites_dir.glob("*.json")):
            d = load_json_file(p, {})
            if isinstance(d, dict) and isinstance(d.get("meta"), dict):
                sites.append(d["meta"])
    sites.sort(key=lambda x: str(x.get("imported_at") or ""), reverse=True)
    return {"ok": True, "sites": sites, "count": len(sites)}


def _route_sites(req: Any) -> None:
    req.send(200, list_imported_airgap_sites(req.data_dir))


def _route_export(req: Any) -> None:
    req.send(200, export_airgap_audit_bundle(req.data_dir, req.topology(), site_tag=req.query("site_tag", "airgap-site")))


def _route_import(req: Any) -> None:
    req.send_result(import_airgap_audit_bundle(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v61/airgap/sites",        _route_sites,  None),
    ("GET",  "/api/v61/airgap/export-audit", _route_export, None),
    ("POST", "/api/v61/airgap/import-audit", _route_import, None),
]
