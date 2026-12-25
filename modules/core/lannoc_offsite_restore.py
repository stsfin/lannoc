"""Putting an offsite backup back: the file and its passphrase in, a look at what is in it, then the map, and if wanted
the settings and the endpoints.

The file holds the keys that sign commands to the endpoints and every saved password. So loading one needs an administrator
whose role sees every customer, and a fresh confirmation. The Admin PIN of this server stays: the one of the backup may be
long forgotten.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

from lannoc_backup_offsite import _EXTRA_STATE_FILES, _SECRET_KEY_FILES, load_offsite_config, open_snapshot_archive
from lannoc_common import KeyedError, append_audit, write_json
from lannoc_settings_bundle import put_settings_back
from lannoc_ha_snapshot import load_into
from lannoc_msp_fleet_data import customer_scope
from lannoc_rmm_endpoint_tools import confirmed_actor


def _route_restore(req: Any) -> None:
    body = req.body()
    if customer_scope(req) is not None or not req.is_admin():
        req.send(403, {"ok": False, "error_key": "v63ErrHaAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return
    try:
        blob = base64.b64decode(str(body.get("data") or ""), validate=True)
    except ValueError:
        raise KeyedError("v63ErrHaFile", "This is no copy from a Z9 server.") from None
    passphrase = str(body.get("passphrase") or "") or str(load_offsite_config(req.data_dir, redact=False).get("passphrase") or "")
    bundle = open_snapshot_archive(blob, passphrase)
    settings = bundle["files"].get("settings.json")
    settings = settings if isinstance(settings, dict) else None
    agents = bundle["files"].get("rmm_agents.json")
    agents = agents if isinstance(agents, dict) and isinstance(agents.get("agents"), dict) else None
    images = bundle.get("images") if isinstance(bundle.get("images"), dict) else {}
    if body.get("check"):
        req.send(200, {
            "ok": True,
            "createdAt": str(bundle.get("created_at") or ""),
            "devices": len(bundle["topology"]["nodes"]),
            "settings": settings is not None,
            "endpoints": len(agents["agents"]) if agents else 0,
            "tickets": "v57_enterprise.json" in bundle["files"] or "z9_psa_ext.json" in bundle["files"],
            "racks": "rack_cabinets.json" in bundle["files"],
            "history": "history.json" in bundle["files"],
            "images": len(images),
        })
        return
    actor = confirmed_actor(req, body)
    if not actor:
        return
    files, done = {"topology.json": bundle["topology"]}, ["map"]
    if body.get("settings") and settings is not None:
        req.service("update_and_apply_settings")(lambda cur: put_settings_back(cur, settings))
        done.append("settings")
    if body.get("endpoints") and agents is not None:
        files["rmm_agents.json"] = agents
        done.append("endpoints")
    load_into(req, files)
    for fname in _EXTRA_STATE_FILES:
        if fname in bundle["files"]:
            write_json(req.data_dir / fname, bundle["files"][fname])
            done.append(fname.removesuffix(".json"))
    if images:
        img_dir = Path(req.data_dir) / "images"
        img_dir.mkdir(parents=True, exist_ok=True)
        restored_imgs = 0
        for name, b64 in images.items():
            clean = Path(str(name)).name
            if not clean or clean != name or clean.startswith("."):
                continue
            try:
                (img_dir / clean).write_bytes(base64.b64decode(str(b64), validate=True))
                restored_imgs += 1
            except Exception:
                pass
        if restored_imgs:
            done.append(f"images({restored_imgs})")
    skeys = bundle.get("secret_keys") if isinstance(bundle.get("secret_keys"), dict) else {}
    for kname in _SECRET_KEY_FILES:
        if isinstance(skeys.get(kname), str) and skeys[kname].strip():
            kp = Path(req.data_dir) / kname
            kp.write_text(skeys[kname].strip() + "\n", encoding="utf-8")
            try:
                os.chmod(kp, 0o600)
            except OSError:
                pass
    append_audit(req.data_dir, "offsite_backup_restored", actor=actor, detail=", ".join(done))
    req.send(200, {"ok": True, "restored": done})


ROUTES = [
    ("POST", "/api/backups/offsite-restore", _route_restore, None),
]
