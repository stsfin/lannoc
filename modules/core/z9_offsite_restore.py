"""Putting an offsite backup back: the file and its passphrase in, a look at what is in it, then the map, and if wanted
the settings and the endpoints. Racks, history and pictures come with the map; tickets, customers and the wiki with the endpoints.

The file holds the keys that sign commands to the endpoints and every saved password. So loading one needs an administrator
whose role sees every customer, and a fresh confirmation. The Admin PIN of this server stays: the one of the backup may be
long forgotten.
"""
from __future__ import annotations

import base64
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from z9_backup_offsite import _EXTRA_STATE_FILES, load_offsite_config, open_snapshot_archive
from z9_common import KeyedError, append_audit, write_json
from z9_settings_bundle import put_settings_back
from z9_ha_snapshot import check_accounts, load_accounts, load_into
from z9_msp_fleet_data import customer_scope
from z9_rmm_endpoint_tools import confirmed_actor
from z9_secret_box import KEY_FILENAME, decrypt_text, encrypt_text, is_encrypted


_PSA_KEY = ".psa_secrets.key"
_WITH_THE_MAP = ("rack_cabinets.json", "history.json")
_PURPOSES = ("bitlocker-recovery-v1", "filevault-recovery-v1", "runbook-secret-v1")


def _write_key(path: Path, text: str) -> None:
    new = path.with_name(path.name + ".new")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        fh.write(text.strip() + "\n")
    os.replace(new, path)


def _with_own_key(data_dir: Path, data: Any, old_key: str) -> Any:
    """What the server of the backup encrypted with its key, encrypted with the key of this one. Putting its key file here
    instead would make everything unreadable that this server has encrypted and that is not in the backup."""
    if not old_key.strip():
        return data
    with tempfile.TemporaryDirectory(prefix="z9_restore_") as tmp:
        _write_key(Path(tmp) / KEY_FILENAME, old_key)

        def change(value: Any) -> Any:
            if isinstance(value, dict):
                return {k: change(v) for k, v in value.items()}
            if isinstance(value, list):
                return [change(v) for v in value]
            if is_encrypted(value):
                for purpose in _PURPOSES:  # each value opens only with the purpose it was closed for
                    if plain := decrypt_text(Path(tmp), value, purpose=purpose):
                        return encrypt_text(data_dir, plain, purpose=purpose)
            return value
        return change(data)


def apply_snapshot_bundle(req: Any, bundle: dict[str, Any], *, restore_settings: bool = True, restore_endpoints: bool = True) -> list[str]:
    """Restore map, settings, accounts, endpoints, extra state files, and images from a validated snapshot bundle."""
    settings = bundle["files"].get("settings.json")
    settings = settings if isinstance(settings, dict) else None
    agents = bundle["files"].get("rmm_agents.json")
    agents = agents if isinstance(agents, dict) and isinstance(agents.get("agents"), dict) else None
    images = bundle.get("images") if isinstance(bundle.get("images"), dict) else {}
    files, done = {"topology.json": bundle["topology"]}, ["map"]
    if restore_settings and settings is not None:
        req.service("update_and_apply_settings")(lambda cur: put_settings_back(cur, settings))
        done.append("settings")
    if restore_endpoints and agents is not None:
        files["rmm_agents.json"] = agents
        done.append("endpoints")
    skeys = bundle.get("secret_keys") if isinstance(bundle.get("secret_keys"), dict) else {}
    extra = {n: _with_own_key(req.data_dir, bundle["files"][n], str(skeys.get(KEY_FILENAME) or ""))
             for n in _EXTRA_STATE_FILES if n in bundle["files"] and (n in _WITH_THE_MAP or restore_endpoints)}
    if "rmm_agents.json" in files:
        files["rmm_agents.json"] = _with_own_key(req.data_dir, agents, str(skeys.get(KEY_FILENAME) or ""))
    if "v57_enterprise.json" in extra:
        files["v57_enterprise.json"] = extra.pop("v57_enterprise.json")
        done.append("v57_enterprise")
    load_into(req, {"files": files})
    if restore_settings and bundle.get("accounts") and load_accounts(req, bundle["accounts"]):
        done.append("accounts")
    for fname, data in extra.items():
        if fname == "laps_escrow_v30.json":  # the passwords changed since the backup must not be replaced by older ones
            from z9_laps import restore_laps_escrow
            if restore_laps_escrow(req.data_dir, data, str(skeys.get("laps_master.key") or "")):
                done.append("laps_escrow_v30")
            continue
        if fname == "z9_psa_ext.json" and skeys.get(_PSA_KEY):  # only this file is encrypted with it: they belong together
            _write_key(Path(req.data_dir) / _PSA_KEY, str(skeys[_PSA_KEY]))
        write_json(req.data_dir / fname, data)
        done.append(fname.removesuffix(".json"))
    pictures = bundle.get("ticket_pictures") if "v57_enterprise.json" in files and isinstance(bundle.get("ticket_pictures"), dict) else {}
    articles = bundle.get("wiki_images") if "runbook_wiki.json" in extra and isinstance(bundle.get("wiki_images"), dict) else {}
    for folder, some in (("images", images), ("ticket_pictures", pictures), ("wiki_images", articles)):
        if not some:
            continue
        img_dir = Path(req.data_dir) / folder
        img_dir.mkdir(parents=True, exist_ok=True)
        restored_imgs = 0
        for name, b64 in some.items():
            clean = Path(str(name)).name
            if not clean or clean != name or clean.startswith("."):
                continue
            try:
                (img_dir / clean).write_bytes(base64.b64decode(str(b64), validate=True))
                restored_imgs += 1
            except (OSError, ValueError) as exc:
                print(f"[offsite restore] image not restored: {clean}: {exc}", file=sys.stderr, flush=True)
        if restored_imgs:
            done.append(f"{folder}({restored_imgs})")
    return done


def _route_restore(req: Any) -> None:
    body = req.body()
    if customer_scope(req) is not None or not req.is_admin():
        req.send(403, {"ok": False, "error_key": "standbyErrAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return
    try:
        blob = base64.b64decode(str(body.get("data") or ""), validate=True)
    except ValueError:
        raise KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.") from None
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
    if bundle.get("accounts") and not check_accounts(bundle["accounts"]):
        raise KeyedError("standbyErrHaFile", "This is no copy from a Z9 server.")
    actor = confirmed_actor(req, body)
    if not actor:
        return
    done = apply_snapshot_bundle(req, bundle, restore_settings=bool(body.get("settings")), restore_endpoints=bool(body.get("endpoints")))
    append_audit(req.data_dir, "offsite_backup_restored", actor=actor, detail=", ".join(done))
    req.send(200, {"ok": True, "restored": done})


ROUTES = [
    ("POST", "/api/backups/offsite-restore", _route_restore, None),
]
