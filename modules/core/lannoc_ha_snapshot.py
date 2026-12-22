"""A copy of the map, the endpoints, the tickets and the golden templates for a standby server.

It is a copy at one moment: nothing keeps two servers in step. It holds the keys that sign commands to the endpoints, so
taking or loading one needs an administrator whose role sees every customer, and a fresh confirmation.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_airgap_bundle import _checksum
from lannoc_backup_routes import backup_before_replacing
from lannoc_common import append_audit, now_iso, read_json, write_json
from lannoc_msp_fleet_data import customer_scope
from lannoc_rmm_endpoint_tools import confirmed_actor

# File -> (the field that has to be in it, its type). The tickets of the ticket desk are in v57_enterprise.json.
_FILES: dict[str, tuple[str, type]] = {
    "topology.json": ("nodes", list),
    "rmm_agents.json": ("agents", dict),
    "v57_enterprise.json": ("tickets", list),
    "golden_templates.json": ("templates", list),
}


def get_ha_db_health(data_dir: Path) -> dict[str, Any]:
    """Endpoints and tickets are always files in the data folder. A Business Mode database shares only the map and the users."""
    return {"ok": True, "backend": "files", "realtime_sync_ready": False, "snapshot_sync_available": True}


def export_ha_sync_snapshot(data_dir: Path) -> dict[str, Any]:
    found = {name: read_json(data_dir / name, None) for name in _FILES}
    files = {name: data for name, data in found.items() if isinstance(data, dict)}
    return {"ok": True, "generated_at": now_iso(), "sha256": _checksum(files), "file_count": len(files), "files": files}


def check_ha_sync_snapshot(snapshot: Any) -> dict[str, Any] | None:
    """Why this copy cannot be loaded, or None."""
    files = snapshot.get("files") if isinstance(snapshot, dict) else None
    if not isinstance(files, dict) or not files or not snapshot.get("sha256"):
        return {"ok": False, "error_key": "v63ErrHaFile", "error": "This is no copy from a Z9 server."}
    if str(snapshot["sha256"]).strip().lower() != _checksum(files):
        return {"ok": False, "error_key": "v63ErrHaSum", "error": "The checksum does not match: the copy is damaged or was changed."}
    for name, data in files.items():
        field, kind = _FILES.get(name, ("", dict))
        if not field or not isinstance(data, dict) or not isinstance(data.get(field), kind):
            return {"ok": False, "error_key": "v63ErrHaFile", "error": "This is no copy from a Z9 server."}
    return None


def _load_into(req: Any, files: dict[str, Any]) -> list[str]:
    """Each file is replaced under the lock of the feature that writes it."""
    import lannoc_golden_templates as golden
    import lannoc_msp_ops as desk
    import lannoc_rmm_agent as rmm
    if "topology.json" in files:
        with req.service("scan_lock"):
            backup_before_replacing(req, "a standby copy")
            topo = files["topology.json"]
            now, new = ((t.get("meta") or {}).get("version") or 1 for t in (req.topology(), topo))
            topo["meta"] = {**(topo.get("meta") or {}), "version": max(int(now), int(new)) + 1}  # open browsers see that it changed
            topo["meta"].pop("pgVersion", None)
            req.service("save_topology")(topo)
    if "rmm_agents.json" in files:
        with rmm._STATE_LOCK:
            rmm._save_state(req.data_dir, files["rmm_agents.json"])
    if "v57_enterprise.json" in files:
        with desk._STATE_LOCK:
            desk._save_state(req.data_dir, files["v57_enterprise.json"])
    if "golden_templates.json" in files:
        with golden._LOCK:
            write_json(golden._golden_path(req.data_dir), files["golden_templates.json"])
    return [name for name in _FILES if name in files]


def _administrator(req: Any, body: dict[str, Any]) -> str:
    """Who is acting, or "" after answering 403."""
    if customer_scope(req) is not None or not req.http._report_admin_ok():
        req.send(403, {"ok": False, "error_key": "v63ErrHaAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return ""
    return confirmed_actor(req, body)


def _route_health(req: Any) -> None:
    req.send(200, get_ha_db_health(req.data_dir))


def _route_export(req: Any) -> None:
    actor = _administrator(req, {})
    if actor:
        append_audit(req.data_dir, "ha_snapshot_exported", actor=actor)
        req.send(200, export_ha_sync_snapshot(req.data_dir))


def _route_apply(req: Any) -> None:
    body = req.body()
    actor = _administrator(req, body)
    if not actor:
        return
    refused = check_ha_sync_snapshot(body)
    if refused:
        req.send(400, refused)
        return
    applied = _load_into(req, body["files"])
    append_audit(req.data_dir, "ha_snapshot_loaded", actor=actor, detail=", ".join(applied))
    req.send(200, {"ok": True, "applied_files": applied, "applied_at": now_iso()})


ROUTES = [
    ("GET",  "/api/v63/ha/db-health",     _route_health, None),
    ("GET",  "/api/v63/ha/sync-snapshot", _route_export, None),
    ("POST", "/api/v63/ha/sync-snapshot", _route_apply,  None),
]
