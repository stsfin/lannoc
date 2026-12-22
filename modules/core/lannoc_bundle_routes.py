"""Z9 Control Center: moving an install in and out as one file.

The migration bundle (/api/v26/bundle/*, JSON: map, settings, racks and wake schedules) and the map bundle
(/api/export-bundle and /api/import-bundle, ZIP: map, pictures, history). What is a secret in the settings, and how a bundle
without them is merged, is in lannoc_core_features.py.

Sign-in and the admin check of the POST routes run in serve_map before the router; the exports check for an administrator
here, because they are GET.
"""
from __future__ import annotations

import datetime
import io
import json
import re
import zipfile
from typing import Any

from lannoc_backup_routes import backup_before_replacing
from lannoc_core_features import export_config_bundle, merge_bundle_settings, validate_and_extract_bundle

_MAX_ZIP = 25 * 1024 * 1024
_MAX_IMAGE = 5 * 1024 * 1024
_IMAGE_NAME = re.compile(r"[a-zA-Z0-9._-]+")


def _route_export(req: Any) -> None:
    if not req.http._report_admin_ok():  # hosts, users and the like: not for read-only users and guests
        req.send(403, {"ok": False, "error": "Admin PIN or API Key required"})
        return
    secrets = str(req.query("secrets")).lower() in ("1", "true", "yes")
    if secrets and not req.http._post_session_ok():
        req.send(401, {"ok": False, "locked": True, "error": "Admin authentication required to export secrets"})
        return
    req.send(200, export_config_bundle(req.service("app_version"), req.topology(), req.settings(), req.data_dir, include_secrets=secrets))


def _route_import(req: Any) -> None:
    topo, settings, racks, wol = validate_and_extract_bundle(req.http._read_json_body(allow_empty=False) or {})
    if topo is not None:
        with req.service("scan_lock"):
            backup_before_replacing(req, "a bundle import")
            (topo.get("meta") or {}).pop("pgVersion", None)
            req.service("save_topology")(topo)
    if settings is not None:
        req.service("update_and_apply_settings")(lambda cur: merge_bundle_settings(cur, settings))
    for name, data in (("racks.json", racks), ("wol-automation.json", wol)):
        if data is not None:
            (req.data_dir / name).write_text(json.dumps(data, indent=2), encoding="utf-8")
    req.send(200, {"ok": True, "restoredTopology": topo is not None, "restoredSettings": settings is not None})


def _route_export_zip(req: Any) -> None:
    if req.service("is_pin_enabled") and not req.service("admin_token_valid")(req.headers.get("X-LanMap-Token")):
        req.send(401, {"ok": False, "error": "Admin PIN required"})
        return
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        topo = req.topology()
        zf.writestr("topology.json", json.dumps(topo, indent=2, ensure_ascii=False))
        for name in ("mac-cache.json", "history.json"):
            if (req.data_dir / name).is_file():
                zf.write(req.data_dir / name, name)
        img_dir = req.data_dir / "images"
        for p in img_dir.iterdir() if img_dir.is_dir() else ():
            if p.is_file() and _IMAGE_NAME.fullmatch(p.name):
                zf.write(p, f"images/{p.name}")
        ver = int((topo.get("meta") or {}).get("version") or 1)
        zf.writestr("manifest.json", json.dumps({"exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                                 "version": ver, "format": "lanmap-bundle-v1"}, indent=2))
    data, http = buf.getvalue(), req.http
    http.send_response(200)
    for k, v in (("Content-Type", "application/zip"), ("Content-Disposition", f'attachment; filename="lanmap-bundle-v{ver}.zip"'),
                 ("Content-Length", str(len(data))), ("Cache-Control", "no-store")):
        http.send_header(k, v)
    http.end_headers()
    http.wfile.write(data)


def _route_import_zip(req: Any) -> None:
    try:
        length = int(req.headers.get("Content-Length", "0"))
        if length <= 0 or length > _MAX_ZIP:
            req.send(400, {"ok": False, "error": "Invalid bundle size (max 25 MB)"})
            return
        with zipfile.ZipFile(io.BytesIO(req.http.rfile.read(length)), "r") as zf:
            if "topology.json" not in zf.namelist():
                req.send(400, {"ok": False, "error": "Bundle missing topology.json"})
                return
            topo = json.loads(zf.read("topology.json").decode("utf-8"))
            if not isinstance(topo, dict) or not isinstance(topo.get("nodes"), list):
                req.send(400, {"ok": False, "error": "Invalid topology.json in bundle"})
                return
            with req.service("scan_lock"):
                backup_before_replacing(req, "a bundle import")
                meta = topo.setdefault("meta", {})
                meta["version"] = int(meta.get("version") or 1) + 1
                meta.pop("pgVersion", None)
                req.service("save_topology")(topo)
            img_dir = req.data_dir / "images"
            img_dir.mkdir(parents=True, exist_ok=True)
            restored = 0
            for info in zf.infolist():
                folder, _, name = info.filename.replace("\\", "/").partition("/")
                if folder == "images" and _IMAGE_NAME.fullmatch(name) and info.file_size <= _MAX_IMAGE:
                    (img_dir / name).write_bytes(zf.read(info.filename))
                    restored += 1
        req.send(200, {"ok": True, "version": int(meta["version"]), "restoredImages": restored, "topology": topo})
    except zipfile.BadZipFile:
        req.send(400, {"ok": False, "error": "Invalid ZIP archive"})
    except Exception as exc:
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/api/v26/bundle/export", _route_export, None),
    ("POST", "/api/v26/bundle/import", _route_import, None),
    ("GET", "/api/export-bundle", _route_export_zip, None),
    ("POST", "/api/import-bundle", _route_import_zip, None),
]
