#!/usr/bin/env python3
"""Z9 Control Center Phase 28.1 — Modular Deployment Profiles & Per-Module Feature Flags.

Allows running Z9 Control Center ultra-lean for Home / Raspberry Pi (`home_lite`),
balanced for SMB IT (`smb_it`), or full-featured for MSPs (`enterprise_msp`), with
granular per-module toggles persisted in `z9_modules.json`.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
)

PROFILES: dict[str, dict[str, bool]] = {
    "home_lite": {
        "map": True, "devices": True, "rack_ipam": False, "iot": True,
        "services_view": True, "stats": True, "audit": True, "flows": False,
        "rmm": False, "remote_desktop": False, "patching": False,
        "ops_radars": False, "psa_billing": False, "portal": False, "integrations": False,
        "dns_zones": False,
    },
    "smb_it": {
        "map": True, "devices": True, "rack_ipam": True, "iot": True,
        "services_view": True, "stats": True, "audit": True, "flows": True,
        "rmm": True, "remote_desktop": True, "patching": True,
        "ops_radars": True, "psa_billing": False, "portal": False, "integrations": False,
        "dns_zones": True,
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
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    profile = str(raw.get("profile") or "custom")
                    if isinstance(raw.get("modules"), dict):
                        for k in MODULE_KEYS:
                            if k in raw["modules"]:
                                mods[k] = bool(raw["modules"][k])
                    updated_at = str(raw.get("updated_at") or "")
            except Exception:
                pass
    # Map is always kept enabled as the core landing view
    mods["map"] = True
    return {
        "ok": True,
        "profile": profile,
        "modules": mods,
        "profiles": list(PROFILES.keys()),
        "updated_at": updated_at,
    }


def save_modules_config(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    prof = str(body.get("profile") or "").strip().lower()
    with _LOCK:
        cur = get_modules_config(data_dir)
        mods = dict(cur["modules"])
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
        rec = {"profile": prof, "modules": mods, "updated_at": _now_iso()}
        p = _store_path(data_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
        tmp.replace(p)
    return get_modules_config(data_dir)


def is_module_enabled(data_dir: Path, module_key: str) -> bool:
    if module_key not in MODULE_KEYS:
        return True
    return bool(get_modules_config(data_dir)["modules"].get(module_key, True))


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_modules_get(req: Any) -> None:
    req.send(200, get_modules_config(req.data_dir))


def route_modules_save(req: Any) -> None:
    req.send(200, save_modules_config(req.data_dir, req.body(allow_empty=False)))


ROUTES = [
    ("GET", "/api/v56/modules", route_modules_get, None),
    ("POST", "/api/v56/modules/save", route_modules_save, None),
]
