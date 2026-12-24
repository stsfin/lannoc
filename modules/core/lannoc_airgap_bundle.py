"""Audit bundle of a site without internet: exported there to a USB stick, imported here.

The checksum shows that the file arrived whole. It is no signature: someone who changes the file can work out a new one.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, append_audit, no_permission, now_iso, read_json, write_json
from lannoc_msp_dashboard import get_msp_dashboard_summary
from lannoc_msp_fleet_data import customer_scope, fleet_tickets, is_open, map_nodes, node_kind

FORMAT = "lannoc-airgap-audit-v1"
AUDIT_LINES = 500


def _plain(obj: Any) -> Any:
    """100.0 as 100: a browser writes it so, and the checksum has to survive saving the bundle there."""
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(v) for v in obj]
    return int(obj) if isinstance(obj, float) and obj.is_integer() else obj


def _checksum(obj: Any) -> str:
    return hashlib.sha256(json.dumps(_plain(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _audit_log(data_dir: Path) -> list[dict[str, Any]]:
    try:
        lines = (data_dir / "rmm_audit.jsonl").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for line in (x.strip() for x in lines[-AUDIT_LINES:]):
        try:
            out.append(json.loads(line))
        except ValueError:
            if line:
                out.append({"raw": line})
    return out


def export_airgap_audit_bundle(data_dir: Path, topology: dict[str, Any] | None = None, site_tag: str = "", app_version: str = "") -> dict[str, Any]:
    """The audit log, the numbers of the dashboard, the map and the open tickets."""
    msp = get_msp_dashboard_summary(data_dir, topology)
    payload = {
        "site_tag": str(site_tag or "").strip()[:64] or "airgap-site",
        "exported_at": now_iso(),
        "app_version": app_version,
        "fleet_summary": msp["fleet"],
        "patching_summary": msp["patching"],
        "security_summary": msp["security"],
        "operations_summary": msp["operations"],
        "topology_nodes": [{k: n.get(k) for k in ("id", "label", "ip", "mac", "vendor", "online")} | {"category": node_kind(n)} for n in map_nodes(topology)[:500]],
        "audit_log_entries": _audit_log(data_dir),
        "open_tickets": [t for t in fleet_tickets(data_dir) if is_open(t)][:200],
    }
    return {"ok": True, "format": FORMAT, "sha256": _checksum(payload), "payload": payload}


def _stored_sites(data_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    out = []
    for p in sorted((data_dir / "airgap_sites").glob("*.json")):
        d = read_json(p, {})
        if isinstance(d, dict) and isinstance(d.get("meta"), dict):
            out.append((p, d["meta"]))
    return out


def import_airgap_audit_bundle(data_dir: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Stores the bundle of a site; a newer one of the same site replaces it."""
    payload = bundle.get("payload") if isinstance(bundle, dict) else None
    if not isinstance(payload, dict) or bundle.get("format") != FORMAT or str(bundle.get("sha256") or "").strip().lower() != _checksum(payload):
        return {"ok": False, "error_key": "v61AirgapBad", "error": "This is no complete Z9 audit bundle, or it was changed after the export."}
    site_tag = str(payload.get("site_tag") or "airgap-site").strip()[:64]
    path = next((p for p, meta in _stored_sites(data_dir) if meta.get("site_tag") == site_tag), None)
    if path is not None and str(payload.get("exported_at") or "") < str(read_json(path, {})["meta"].get("exported_at") or ""):
        raise KeyedError("v61AirgapOlder", f"A newer bundle of {site_tag} has already been imported.", {"site": site_tag})
    if path is None:
        slug = "".join(ch if ch.isascii() and ch.isalnum() or ch in "-_" else "_" for ch in site_tag.lower()).strip("_") or "site"
        # "Plant A" and "Plant_A" are two sites.
        path = data_dir / "airgap_sites" / f"{slug}-{hashlib.sha256(site_tag.encode('utf-8')).hexdigest()[:6]}.json"
        path.parent.mkdir(parents=True, exist_ok=True)

    def size(key: str) -> int:
        return len(payload[key]) if isinstance(payload.get(key), list) else 0

    meta = {
        "site_id": path.stem,
        "site_tag": site_tag,
        "imported_at": now_iso(),
        "exported_at": str(payload.get("exported_at") or ""),
        "app_version": str(payload.get("app_version") or ""),
        "sha256": _checksum(payload),
        "verified": True,
        **{k: payload[k] if isinstance(payload.get(k), dict) else {} for k in ("fleet_summary", "patching_summary", "security_summary", "operations_summary")},
        "node_count": size("topology_nodes"),
        "audit_entry_count": size("audit_log_entries"),
        "ticket_count": size("open_tickets"),
    }
    write_json(path, {"meta": meta, "payload": payload})
    return {"ok": True, "site": meta}


def list_imported_airgap_sites(data_dir: Path) -> dict[str, Any]:
    sites = sorted((meta for _, meta in _stored_sites(data_dir)), key=lambda x: str(x.get("imported_at") or ""), reverse=True)
    return {"ok": True, "sites": sites, "count": len(sites)}


def _site(data_dir: Path, site_id: str) -> tuple[Path, dict[str, Any]] | None:
    """The file of an imported site; the id is compared, never used as a path."""
    return next(((p, meta) for p, meta in _stored_sites(data_dir) if p.stem == site_id), None)


def read_imported_site(data_dir: Path, site_id: str) -> dict[str, Any] | None:
    """What came with the bundle: the audit log (newest first), the open tickets and the devices."""
    found = _site(data_dir, site_id)
    if not found:
        return None
    payload = read_json(found[0], {}).get("payload") or {}

    def rows(key: str) -> list[dict[str, Any]]:
        return [x for x in payload.get(key) or [] if isinstance(x, dict)] if isinstance(payload.get(key), list) else []
    return {"ok": True, "site": found[1], "audit": rows("audit_log_entries")[::-1], "tickets": rows("open_tickets"), "devices": rows("topology_nodes")}


def _may_read(req: Any) -> bool:
    """A bundle holds the whole audit log with the changes to roles and settings, and every customer's data."""
    if not req.is_admin():
        req.send(403, no_permission("settings:write"))
        return False
    if customer_scope(req) is not None:
        req.send(403, {"ok": False, "error_key": "v61AirgapScope", "error": "The bundle holds every customer's data. Your role is limited to some customers."})
        return False
    return True


def _gone(req: Any) -> None:
    req.send(404, {"ok": False, "error_key": "v63ErrGone", "error": "This entry no longer exists."})


def _route_sites(req: Any) -> None:
    if _may_read(req):
        req.send(200, list_imported_airgap_sites(req.data_dir))


def _route_site(req: Any) -> None:
    if _may_read(req):
        res = read_imported_site(req.data_dir, req.query("id"))
        req.send(200, res) if res else _gone(req)


def _route_delete(req: Any) -> None:
    found = _site(req.data_dir, str(req.body().get("id") or ""))
    if not found:
        _gone(req)
        return
    found[0].unlink(missing_ok=True)
    append_audit(req.data_dir, "airgap_site_deleted", actor=req.actor(), detail=str(found[1].get("site_tag") or ""))
    req.send(200, {"ok": True})


def _route_export(req: Any) -> None:
    if _may_read(req):
        req.send(200, export_airgap_audit_bundle(req.data_dir, req.topology(), site_tag=req.query("site_tag"), app_version=req.service("app_version")))


def _route_import(req: Any) -> None:
    req.send_result(import_airgap_audit_bundle(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v61/airgap/sites",        _route_sites,  None),
    ("GET",  "/api/v61/airgap/site",         _route_site,   None),
    ("POST", "/api/v61/airgap/delete",       _route_delete, None),
    ("GET",  "/api/v61/airgap/export-audit", _route_export, None),
    ("POST", "/api/v61/airgap/import-audit", _route_import, None),
]
