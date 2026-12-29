"""Z9 Control Center: map backup API routes (/api/backups/*).

Listing, creating, downloading and restoring the map backups (z9_backup.py), and the settings and *Sync now* of the
encrypted offsite copy (z9_backup_offsite.py). The Google Drive routes are in z9_gdrive_backup.py.

Sign-in and the admin check of the POST routes run in serve_map before the router. The scheduled backups stay there too,
in the background monitor.
"""
from __future__ import annotations

from typing import Any, Callable

from z9_backup import map_version
from z9_common import KeyedError
from z9_backup_offsite import load_offsite_config, save_offsite_config, sync_backup_offsite


def _back_up_first(req: Any, what: str) -> dict[str, Any] | None:
    """The current map, now also in a backup. Raises when there is no room for one; None for a map that cannot be read, where
    there is nothing to back up and a new map is what helps."""
    try:
        old = req.topology()
    except Exception as exc:
        req.service("log")(f"The map before {what} could not be read: {exc}")
        return None
    try:
        req.service("backups").create_backup(old, label="pre-replace")
    except OSError as exc:
        raise KeyedError("bakErrFirst", f"The current map could not be backed up, so nothing was changed: {exc}", {"detail": str(exc)}) from exc
    return old


def leave_demo(req: Any, topo: dict[str, Any]) -> None:
    """The enterprise demo brings internet lines, endpoints and tickets of its own. They go with it."""
    if (topo.get("meta") or {}).get("demoProfile") != "enterprise":
        from z9_demo_map import forget_demo_lines
        req.update_settings(forget_demo_lines)
        import z9_demo_fleet
        z9_demo_fleet.remove(req.data_dir)


def replace_map(req: Any, topo: dict[str, Any], what: str, before_saving: Callable[[], Any] | None = None) -> None:
    """Puts topo in the place of the map, which is backed up first. before_saving runs once that backup is there."""
    with req.service("scan_lock"):
        old = _back_up_first(req, what)
        if before_saving:
            before_saving()
        meta = topo.setdefault("meta", {})
        # Other browsers load the map when its version goes up, so it never goes back.
        meta["version"] = max(map_version(old), map_version(topo)) + 1
        meta.pop("pgVersion", None)
        req.service("save_topology")(topo)
        req.service("forget_new_macs_on_map")(topo)
        leave_demo(req, topo)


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
        raise


def _administrator(req: Any) -> bool:
    """Reads are open to every signed-in user by default; these show where the copies go and what is in them."""
    if req.is_admin():
        return True
    req.send(403, {"ok": False, "error": "Sign in as an administrator, or use an API key", "error_key": "baselineAuthReq"})
    return False


def _gone() -> dict[str, Any]:
    return KeyedError("bakErrGone", "Backup not found").refusal()


def _route_download(req: Any) -> None:
    if not _administrator(req):
        return
    name = str(req.query("name")).strip()
    try:
        raw = req.service("backups").path_of(name).read_bytes()
    except FileNotFoundError:
        req.send(404, _gone())
        return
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
    name = str(req.body().get("name") or "").strip()
    try:
        with req.service("scan_lock"):
            restored = backups.restore_backup(name, req.topology())
            (restored.get("meta") or {}).pop("pgVersion", None)
            req.service("save_topology")(restored)
            req.service("forget_new_macs_on_map")(restored)
            leave_demo(req, restored)
            items = backups.list_backups()
            ver = int((restored.get("meta") or {}).get("version") or 1)
        log(f"Restored topology v{ver} from backup {name}")
        req.send(200, {"ok": True, "version": ver, "restoredFrom": name, "topology": restored, "backups": items})
    except FileNotFoundError:
        req.send(404, _gone())


def _route_offsite_config(req: Any) -> None:
    if _administrator(req):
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
