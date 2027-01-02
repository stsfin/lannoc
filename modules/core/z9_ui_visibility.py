"""Which tabs of the top bar are hidden (/api/v57/ui-visibility). The map and the settings always stay. And which features that are made
for the sidebar are there with the top bar too."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import z9_data_store
from z9_enterprise_store import _load_state, _save_state, _STATE_LOCK

_TOGGLEABLE_TABS = ("table", "rack", "ipam", "zigbee", "services", "campus", "stats", "audit", "rmm", "tools")
_SIDEBAR_FEATURES = ("cmdb", "itam")


def get_ui_visibility(data_dir: Path | str) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        vis = dict(st.get("ui_visibility") or {"hidden_tabs": []})
    # Enforce hard invariant: 'map' and 'settings' can NEVER be hidden
    hidden = [t for t in (vis.get("hidden_tabs") or []) if t in _TOGGLEABLE_TABS]
    return {"ok": True, "hidden_tabs": hidden, "toggleable_tabs": list(_TOGGLEABLE_TABS), "locked_tabs": ["map", "settings"],
            "with_top_bar": [f for f in vis.get("with_top_bar") or [] if f in _SIDEBAR_FEATURES], "external_database": z9_data_store.is_external()}


def save_ui_visibility(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    raw = body.get("hidden_tabs")
    if not isinstance(raw, list):
        return {"ok": False, "error": "hidden_tabs must be a list"}
    # Strip 'map', 'settings', or any unknown tab id so single-user mode can never lock itself out
    hidden = sorted({str(t).strip().lower() for t in raw if str(t).strip().lower() in _TOGGLEABLE_TABS})
    with _STATE_LOCK:
        st = _load_state(data_dir)
        was = (st.get("ui_visibility") or {}).get("with_top_bar") or []
        more = body["with_top_bar"] if isinstance(body.get("with_top_bar"), list) else was
        st["ui_visibility"] = {"hidden_tabs": hidden, "with_top_bar": [f for f in _SIDEBAR_FEATURES if f in more]}
        _save_state(data_dir, st)
    return {"ok": True, "hidden_tabs": hidden, "locked_tabs": ["map", "settings"]}


def route_v57_ui_vis_get(req: Any) -> None:
    from z9_register_rights import page_rights
    req.send(200, {**get_ui_visibility(req.data_dir), "rights": page_rights(req)})


def route_v57_ui_vis_save(req: Any) -> None:
    req.send_result(save_ui_visibility(req.data_dir, req.body(allow_empty=False)))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v57/ui-visibility", route_v57_ui_vis_get, None),
    ("POST", "/api/v57/ui-visibility", route_v57_ui_vis_save, None),
]
