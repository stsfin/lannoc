"""Z9 Control Center: map backup API routes (/api/backups/*).

Listing, creating, downloading and restoring the map backups (lannoc_backup.py), and the settings and *Sync now* of the
encrypted offsite copy (lannoc_backup_offsite.py). The Google Drive routes are in lannoc_gdrive_backup.py.

Sign-in and the admin check of the POST routes run in serve_map before the router. The scheduled backups stay there too,
in the background monitor.
"""
from __future__ import annotations

import re
from typing import Any

from lannoc_backup import BackupValidationError
from lannoc_backup_offsite import load_offsite_config, save_offsite_config, sync_backup_offsite


def backup_before_replacing(req: Any, what: str) -> None:
    """Backs up the map that something is about to replace (call under the scan lock)."""
    try:
        req.service("backups").create_backup(req.topology(), label="pre-replace")
    except Exception as exc:
        req.service("log")(f"Backup before {what} failed: {exc}")


def _route_list(req: Any) -> None:
    req.send(200, {"ok": True, "backups": req.service("backups").list_backups()})


def _route_create(req: Any) -> None:
    log, backups = req.service("log"), req.service("backups")
    try:
        with req.service("scan_lock"):
            created = backups.create_backup(req.topology(), label="manual")
            items = backups.list_backups()
        log(f"Created manual topology backup {created['name']}")
        req.send(200, {"ok": True, "backup": created, "backups": items})
    except Exception as exc:
        log(f"Backup create error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


def _route_download(req: Any) -> None:
    if req.service("is_pin_enabled") and not req.service("admin_token_valid")(req.headers.get("X-LanMap-Token")):
        req.send(401, {"ok": False, "error": "Admin PIN required"})
        return
    name = str(req.query("name")).strip()
    if not name or not re.fullmatch(r"[A-Za-z0-9._-]+\.json", name):
        req.send(400, {"ok": False, "error": "Invalid backup name"})
        return
    bak_dir = (req.data_dir / "backups").resolve()
    bak_path = (bak_dir / name).resolve()
    if bak_path.parent != bak_dir or not bak_path.is_file():
        req.send(404, {"ok": False, "error": "Backup not found"})
        return
    raw = bak_path.read_bytes()
    http = req.http
    http.send_response(200)
    http.send_header("Content-Type", "application/json; charset=utf-8")
    http.send_header("Content-Disposition", f'attachment; filename="{name}"')
    http.send_header("Content-Length", str(len(raw)))
    http.send_header("Cache-Control", "no-store")
    http.end_headers()
    http.wfile.write(raw)


def _route_restore(req: Any) -> None:
    log, backups = req.service("log"), req.service("backups")
    try:
        body = req.body()
        if not body.get("name"):
            req.send(400, {"ok": False, "error": "Backup name is required"})
            return
        name = str(body["name"]).strip()
        with req.service("scan_lock"):
            restored = backups.restore_backup(name, req.topology())
            (restored.get("meta") or {}).pop("pgVersion", None)
            req.service("save_topology")(restored)
            req.service("forget_new_macs_on_map")(restored)
            items = backups.list_backups()
            ver = int((restored.get("meta") or {}).get("version") or 1)
        log(f"Restored topology v{ver} from backup {name}")
        req.send(200, {"ok": True, "version": ver, "restoredFrom": name, "topology": restored, "backups": items})
    except BackupValidationError as exc:
        req.send(400, {"ok": False, "error": str(exc)})
    except FileNotFoundError as exc:
        req.send(404, {"ok": False, "error": str(exc)})
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        log(f"Backup restore error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


def _route_offsite_config(req: Any) -> None:
    req.send(200, {"ok": True, "config": load_offsite_config(req.data_dir, redact=True)})


def _route_offsite_config_save(req: Any) -> None:
    req.send_result(save_offsite_config(req.data_dir, req.body()))


def _route_offsite_sync(req: Any) -> None:
    with req.service("scan_lock"):
        topo = req.topology()
    req.send_result(sync_backup_offsite(req.data_dir, topo, force=True))


ROUTES = [
    ("GET", "/api/backups", _route_list, None),
    ("POST", "/api/backups", _route_create, None),
    ("GET", "/api/backups/download", _route_download, None),
    ("POST", "/api/backups/restore", _route_restore, None),
    ("GET", "/api/backups/offsite-config", _route_offsite_config, None),
    ("POST", "/api/backups/offsite-config", _route_offsite_config_save, None),
    ("POST", "/api/backups/offsite-sync", _route_offsite_sync, None),
]
