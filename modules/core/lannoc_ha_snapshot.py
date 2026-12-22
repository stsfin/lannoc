"""A copy of the map, the endpoints and the tickets for a standby server."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def get_ha_db_health(data_dir: Path) -> dict[str, Any]:
    settings = load_json_file(data_dir / "settings.json", {})
    if not isinstance(settings, dict):
        settings = {}
    biz = settings.get("business_mode") if isinstance(settings.get("business_mode"), dict) else {}
    backend = str(biz.get("db_backend") or settings.get("db_backend") or "json").lower()
    is_sql = backend in ("postgresql", "postgres", "mysql", "mssql") and bool(biz.get("enabled", True))
    return {
        "ok": True,
        "backend": backend,
        "realtime_sync_ready": is_sql,
        "recommended_topology": "External / Streaming-Replicated PostgreSQL on dedicated DB host (or shared /data NFS/Longhorn PVC)",
        "snapshot_sync_available": True,
    }


def export_ha_sync_snapshot(data_dir: Path) -> dict[str, Any]:
    files = {}
    for fname in ("topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"):
        p = data_dir / fname
        if p.is_file():
            try:
                files[fname] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    payload_str = json.dumps(files, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "generated_at": utc_now_iso(),
        "sha256": digest,
        "file_count": len(files),
        "files": files,
    }


def apply_ha_sync_snapshot(data_dir: Path, snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
        return {"ok": False, "error": "Invalid HA snapshot payload"}
    files = snapshot["files"]
    expected = str(snapshot.get("sha256") or "").strip().lower()
    actual = hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    if expected and expected != actual:
        return {"ok": False, "error": f"SHA-256 mismatch: expected {expected[:12]}, got {actual[:12]}"}
    allowed = {"topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"}
    applied = []
    for fname, content in files.items():
        if fname in allowed:
            atomic_write_json(data_dir / fname, content)
            applied.append(fname)
    return {"ok": True, "applied_files": applied, "sha256": actual, "applied_at": utc_now_iso()}


def _route_health(req: Any) -> None:
    req.send(200, get_ha_db_health(req.data_dir))


def _route_export(req: Any) -> None:
    req.send(200, export_ha_sync_snapshot(req.data_dir))


def _route_apply(req: Any) -> None:
    req.send_result(apply_ha_sync_snapshot(req.data_dir, req.body()))


ROUTES = [
    ("GET",  "/api/v63/ha/db-health",     _route_health, None),
    ("GET",  "/api/v63/ha/sync-snapshot", _route_export, None),
    ("POST", "/api/v63/ha/sync-snapshot", _route_apply,  None),
]
