"""Putting an offsite backup back: the file and its passphrase in, a look at what is in it, then the map, and if wanted
the settings and the endpoints.

The file holds the keys that sign commands to the endpoints and every saved password. So loading one needs an administrator
whose role sees every customer, and a fresh confirmation. The Admin PIN of this server stays: the one of the backup may be
long forgotten.
"""
from __future__ import annotations

import base64
from typing import Any

from lannoc_backup_offsite import load_offsite_config, open_snapshot_archive
from lannoc_common import KeyedError, append_audit
from lannoc_core_features import merge_bundle_settings
from lannoc_ha_snapshot import load_into
from lannoc_msp_fleet_data import customer_scope
from lannoc_rmm_endpoint_tools import confirmed_actor


def _put_settings_back(current: dict[str, Any], saved: dict[str, Any]) -> None:
    pin = (current.get("security") or {}).get("pinHash")
    merge_bundle_settings(current, saved)
    if pin:
        current["security"] = {**(current.get("security") or {}), "pinHash": pin}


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
    if body.get("check"):
        req.send(200, {"ok": True, "createdAt": str(bundle.get("created_at") or ""), "devices": len(bundle["topology"]["nodes"]),
                       "settings": settings is not None, "endpoints": len(agents["agents"]) if agents else 0})
        return
    actor = confirmed_actor(req, body)
    if not actor:
        return
    files, done = {"topology.json": bundle["topology"]}, ["map"]
    if body.get("settings") and settings is not None:
        req.service("update_and_apply_settings")(lambda cur: _put_settings_back(cur, settings))
        done.append("settings")
    if body.get("endpoints") and agents is not None:
        files["rmm_agents.json"] = agents
        done.append("endpoints")
    load_into(req, files)
    append_audit(req.data_dir, "offsite_backup_restored", actor=actor, detail=", ".join(done))
    req.send(200, {"ok": True, "restored": done})


ROUTES = [
    ("POST", "/api/backups/offsite-restore", _route_restore, None),
]
