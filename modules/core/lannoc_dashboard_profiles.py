"""Z9 Control Center: shareable dashboard profiles, which tabs a view shows and whether it is read-only (/api/v29/profiles)."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

_prof_lock = threading.Lock()
ALL_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "stats", "settings")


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
        fp = _profiles_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list) and raw:
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return _default_profiles()


def save_profiles(data_dir: Path, profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, p in enumerate(profiles if isinstance(profiles, list) else []):
        if not isinstance(p, dict):
            continue
        pid = re.sub(r"[^a-z0-9_-]", "", str(p.get("id") or f"profile-{idx + 1}").lower())[:32] or f"profile-{idx + 1}"
        name = str(p.get("name") or pid).strip()[:64]
        tabs = [t for t in (p.get("tabs") or ["map"]) if t in ALL_TABS]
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
    if not clean:
        clean = _default_profiles()
    with _prof_lock:
        _profiles_file(data_dir).write_text(json.dumps(clean[:20], indent=2), encoding="utf-8")
    return clean


def _route_list(req: Any) -> None:
    req.send(200, {"ok": True, "profiles": load_profiles(req.data_dir)})


def _route_save(req: Any) -> None:
    body = req.http._read_json_body(allow_empty=False) or {}
    req.send(200, {"ok": True, "profiles": save_profiles(req.data_dir, body.get("profiles") or [])})


ROUTES = [
    ("GET", "/api/v29/profiles", _route_list, None),
    ("POST", "/api/v29/profiles", _route_save, None),
]
