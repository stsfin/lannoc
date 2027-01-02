#!/usr/bin/env python3
"""Z9 Control Center Phase 28.1 — Modular Deployment Profiles & Per-Module Feature Flags.

Allows running Z9 Control Center ultra-lean for Home / Raspberry Pi (`home_lite`),
balanced for SMB IT (`smb_it`), or full-featured for MSPs (`enterprise_msp`), with
granular per-module toggles persisted in `z9_modules.json`.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import read_json, write_json

_LOCK = threading.RLock()

MODULE_KEYS: tuple[str, ...] = (
    "map",
    "devices",
    "rack_ipam",
    "iot",
    "services_view",
    "stats",
    "audit",
    "flows",
    "rmm",
    "remote_desktop",
    "patching",
    "ops_radars",
    "psa_billing",
    "portal",
    "integrations",
    "dns_zones",
    "passwords",
)

PROFILES: dict[str, dict[str, bool]] = {
    "home_lite": {
        "map": True, "devices": True, "rack_ipam": False, "iot": True,
        "services_view": True, "stats": True, "audit": True, "flows": False,
        "rmm": False, "remote_desktop": False, "patching": False,
        "ops_radars": False, "psa_billing": False, "portal": False, "integrations": False,
        "dns_zones": False, "passwords": False,
    },
    "smb_it": {
        "map": True, "devices": True, "rack_ipam": True, "iot": True,
        "services_view": True, "stats": True, "audit": True, "flows": True,
        "rmm": True, "remote_desktop": True, "patching": True,
        "ops_radars": True, "psa_billing": False, "portal": False, "integrations": False,
        "dns_zones": True, "passwords": True,
    },
    "enterprise_msp": {k: True for k in MODULE_KEYS},
}


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_modules.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def get_modules_config(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        p = _store_path(data_dir)
        profile = "enterprise_msp"
        mods = dict(PROFILES["enterprise_msp"])
        updated_at = ""
        base = ""  # the profile that was chosen last, also after single switches made it "custom"
        raw = read_json(p, None, dict)
        if raw is not None:
            profile = str(raw.get("profile") or "custom")
            if isinstance(raw.get("modules"), dict):
                for k in MODULE_KEYS:
                    if k in raw["modules"]:
                        mods[k] = bool(raw["modules"][k])
            updated_at = str(raw.get("updated_at") or "")
            base = str(raw.get("base") or profile)
    # Map is always kept enabled as the core landing view
    mods["map"] = True
    return {
        "ok": True,
        "profile": profile,
        "modules": mods,
        "profiles": list(PROFILES.keys()),
        "updated_at": updated_at,
        # A server where nobody has chosen a profile keeps the top bar, like Home Lite.
        "sidebar": base in ("smb_it", "enterprise_msp"),
    }


def save_modules_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    prof = str(body.get("profile") or "").strip().lower()
    with _LOCK:
        cur = get_modules_config(data_dir)
        mods = dict(cur["modules"])
        base = prof if prof in PROFILES else str((read_json(_store_path(data_dir), None, dict) or {}).get("base") or cur["profile"])
        if prof in PROFILES:
            mods = dict(PROFILES[prof])
        else:
            prof = "custom"
        if isinstance(body.get("modules"), dict):
            for k in MODULE_KEYS:
                if k in body["modules"]:
                    mods[k] = bool(body["modules"][k])
            if prof in PROFILES and mods != PROFILES[prof]:
                prof = "custom"
        mods["map"] = True
        rec = {"profile": prof, "modules": mods, "base": base, "updated_at": _now_iso()}
        write_json(_store_path(data_dir), rec)
    return get_modules_config(data_dir)


def is_module_enabled(data_dir: Path, module_key: str) -> bool:
    if module_key not in MODULE_KEYS:
        return True
    return bool(get_modules_config(data_dir)["modules"].get(module_key, True))


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
def route_modules_get(req: Any) -> None:
    req.send(200, get_modules_config(req.data_dir))


def route_modules_save(req: Any) -> None:
    req.send(200, save_modules_config(req.data_dir, req.body(allow_empty=False)))


ROUTES = [
    ("GET", "/api/v56/modules", route_modules_get, None),
    ("POST", "/api/v56/modules/save", route_modules_save, None),
]
