"""Z9 Control Center: shareable dashboard profiles, which tabs a view shows and whether it is read-only (/api/v29/profiles)."""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

from lannoc_common import list_full, read_json, write_json

_prof_lock = threading.Lock()
ALL_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "stats", "audit", "flows", "rmm", "tools", "settings")
MAX_PROFILES = 20


def _profiles_file(data_dir: Path) -> Path:
    return data_dir / "dashboard_profiles.json"


def _default_profiles() -> list[dict[str, Any]]:
    return [
        {
            "id": "family",
            "name": "Family / Guest Status",
            "tabs": ["map", "zigbee", "stats"],
            "readOnly": True,
            "defaultTab": "map",
        },
        {
            "id": "noc-wallboard",
            "name": "NOC Operations (Read-Only)",
            "tabs": ["map", "rack", "services", "stats"],
            "readOnly": True,
            "defaultTab": "stats",
        },
    ]


def load_profiles(data_dir: Path) -> list[dict[str, Any]]:
    with _prof_lock:
        raw = read_json(_profiles_file(data_dir), None)
    return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else _default_profiles()


def save_profiles(data_dir: Path, profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(profiles, list):
        raise ValueError("profiles must be a list")
    clean: list[dict[str, Any]] = []
    taken: set[str] = set()
    for idx, p in enumerate(profiles):
        if not isinstance(p, dict):
            continue
        pid = re.sub(r"[^a-z0-9_-]", "", str(p.get("id") or f"profile-{idx + 1}").lower())[:32] or f"profile-{idx + 1}"
        base, again = pid[:28], 2
        while pid in taken:  # the link opens the profile by its id
            pid, again = f"{base}-{again}", again + 1
        taken.add(pid)
        name = str(p.get("name") or pid).strip()[:64]
        tabs = [t for t in (p["tabs"] if isinstance(p.get("tabs"), list) else ["map"]) if t in ALL_TABS]
        if not tabs:
            tabs = ["map"]
        def_tab = str(p.get("defaultTab") or tabs[0])
        if def_tab not in tabs:
            def_tab = tabs[0]
        clean.append({
            "id": pid,
            "name": name,
            "tabs": tabs,
            "readOnly": bool(p.get("readOnly", True)),
            "defaultTab": def_tab,
        })
    if len(clean) > MAX_PROFILES:
        raise list_full(MAX_PROFILES)
    with _prof_lock:
        write_json(_profiles_file(data_dir), clean)
    return clean


def _route_list(req: Any) -> None:
    req.send(200, {"ok": True, "profiles": load_profiles(req.data_dir)})


def _route_save(req: Any) -> None:
    req.send(200, {"ok": True, "profiles": save_profiles(req.data_dir, req.body().get("profiles"))})


ROUTES = [
    ("GET", "/api/v29/profiles", _route_list, None),
    ("POST", "/api/v29/profiles", _route_save, None),
]
