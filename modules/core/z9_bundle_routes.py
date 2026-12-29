"""Z9 Control Center: moving an install in and out as one file.

The migration bundle (/api/v26/bundle/*, JSON: map, settings, racks and wake schedules) and the map bundle
(/api/export-bundle and /api/import-bundle, ZIP: map, pictures, history, known MAC addresses). What is a secret in the
settings, and how a bundle without them is merged, is in z9_settings_bundle.py.

A file is checked before anything changes. Saved passwords leave, and settings come in, only after a fresh confirmation.
"""
from __future__ import annotations

import datetime
import io
import json
import re
import tempfile
import zipfile
import zlib
from typing import Any

from z9_backup import checked_map, map_version
from z9_backup_routes import replace_map
from z9_common import KeyedError, append_audit, write_json
from z9_settings_bundle import export_config_bundle, put_settings_back, validate_and_extract_bundle
from z9_msp_fleet_data import customer_scope
from z9_rmm_endpoint_tools import confirmed_actor
from z9_racks import save_rack_cabinets
from z9_wake_schedules import restore_wol_config

_MB = 1024 * 1024
_MAX_JSON, _MAX_ZIP, _MAX_PART = 64 * _MB, 512 * _MB, 64 * _MB  # of a bundle, and of one file in the ZIP
# What a damaged, encrypted or oddly packed file in a ZIP raises.
_UNREADABLE = (KeyError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error)
_IMAGE_NAME = re.compile(r"[a-zA-Z0-9._-]+")


def _allowed(req: Any) -> bool:
    """A bundle holds the hosts and devices of every customer: not for read-only users, guests and limited roles."""
    if not req.is_admin():
        req.send(403, {"ok": False, "error": "Sign in as an administrator, or use an API key", "error_key": "baselineAuthReq"})
        return False
    if customer_scope(req) is not None:
        req.send(403, {"ok": False, "error_key": "standbyErrAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return False
    return True


def _length(req: Any, limit: int) -> int:
    n = max(0, int(req.headers.get("Content-Length") or 0))
    if n > limit:
        raise KeyedError("bundleErrSize", f"This file is too large. The limit is {limit // _MB} MB.", {"mb": limit // _MB})
    return n


def _not_ours() -> KeyedError:
    return KeyedError("bundleErrFile", "This is no bundle from Z9 Control Center.")


def _route_export(req: Any) -> None:
    if not _allowed(req):
        return
    secrets = str(req.query("secrets")).lower() in ("1", "true", "yes")
    if secrets:  # every saved password in one file
        if not req.http._post_session_ok():
            req.send(401, {"ok": False, "locked": True, "error_key": "baselineAuthReq", "error": "Sign in as an administrator, or use an API key"})
            return
        actor = confirmed_actor(req, {})
        if not actor:
            return
        append_audit(req.data_dir, "bundle_exported_with_secrets", actor=actor)
    req.send(200, export_config_bundle(req.service("app_version"), req.topology(), req.settings(), req.data_dir, include_secrets=secrets))


def _route_import(req: Any) -> None:
    if not _allowed(req):
        return
    try:
        bundle = json.loads(req.http.rfile.read(_length(req, _MAX_JSON)).decode("utf-8-sig"))
    except KeyedError:
        raise
    except ValueError:
        raise _not_ours() from None
    topo, settings, racks, wol = validate_and_extract_bundle(bundle)
    actor = req.actor()
    if settings is not None:  # they decide where alerts, backups and passwords go
        actor = confirmed_actor(req, bundle)
        if not actor:
            return
    done = []
    if topo is not None:
        replace_map(req, topo, "a bundle import")
        done.append("map")
    if settings is not None:
        req.service("update_and_apply_settings")(lambda cur: put_settings_back(cur, settings))
        done.append("settings")
    for name, put, data in (("racks", save_rack_cabinets, racks), ("wake schedules", restore_wol_config, wol)):
        if data is not None:
            put(req.data_dir, data)
            done.append(name)
    append_audit(req.data_dir, "bundle_imported", actor=actor, detail=", ".join(done))
    req.send(200, {"ok": True, "restoredTopology": topo is not None, "restoredSettings": settings is not None, "restored": done})


def _route_export_zip(req: Any) -> None:
    if not _allowed(req):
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
        ver = map_version(topo) or 1
        zf.writestr("manifest.json", json.dumps({"exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                                                 "version": ver, "format": "lanmap-bundle-v1"}, indent=2))
    req.send_bytes(200, "application/zip", buf.getvalue(), {"Content-Disposition": f'attachment; filename="lanmap-bundle-v{ver}.zip"'})


def _json_part(zf: zipfile.ZipFile, name: str) -> dict[str, Any] | None:
    """A JSON file of the bundle; None when it is missing or damaged."""
    try:
        if zf.getinfo(name).file_size > _MAX_PART:
            return None
        data = json.loads(zf.read(name).decode("utf-8-sig"))
        return data if isinstance(data, dict) else None
    except _UNREADABLE:
        return None


def _put_pictures(req: Any, zf: zipfile.ZipFile) -> tuple[int, int]:
    """Stores the pictures; how many, and how many files were none."""
    stored = skipped = 0
    for info in zf.infolist():
        folder, _, name = info.filename.replace("\\", "/").partition("/")
        if folder != "images" or not name:
            continue
        try:
            if info.file_size > 5 * _MB:
                raise ValueError
            req.service("images").put(name, zf.read(info))
            stored += 1
        except _UNREADABLE:
            skipped += 1
    return stored, skipped


def _route_import_zip(req: Any) -> None:
    if not _allowed(req):
        return
    left = _length(req, _MAX_ZIP)
    with tempfile.TemporaryFile() as tmp:
        while left > 0:
            chunk = req.http.rfile.read(min(left, _MB))
            if not chunk:
                break
            tmp.write(chunk)
            left -= len(chunk)
        try:
            zf = zipfile.ZipFile(tmp)
        except zipfile.BadZipFile:
            raise _not_ours() from None
        with zf:
            if "topology.json" not in zf.namelist():
                raise _not_ours()
            topo = checked_map(_json_part(zf, "topology.json"))
            history, macs = _json_part(zf, "history.json"), _json_part(zf, "mac-cache.json")
            replace_map(req, topo, "a bundle import")
            stored, skipped = _put_pictures(req, zf)
    if history is not None:
        req.service("history").replace(history)
    if macs is not None:
        write_json(req.data_dir / "mac-cache.json", macs)
    append_audit(req.data_dir, "map_bundle_imported", actor=req.actor(), detail=f"{len(topo['nodes'])} devices, {stored} pictures")
    req.send(200, {"ok": True, "version": topo["meta"]["version"], "restoredImages": stored, "skippedImages": skipped,
                   "restoredHistory": history is not None, "topology": topo})


ROUTES = [
    ("GET", "/api/v26/bundle/export", _route_export, None),
    ("POST", "/api/v26/bundle/import", _route_import, None),
    ("GET", "/api/export-bundle", _route_export_zip, None),
    ("POST", "/api/import-bundle", _route_import_zip, None),
]
