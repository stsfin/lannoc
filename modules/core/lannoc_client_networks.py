"""Client networks (/api/v50/workspaces): each network has its own map (topology.json), devices and settings."""
from __future__ import annotations

import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, list_full, read_json, write_json

_WS_LOCK = threading.RLock()
# Auth/security keys copied from the primary settings when seeding a new workspace so switching never locks the admin out.
_AUTH_KEYS = ("security", "businessMode", "sso", "uiPreferences")


def _workspaces_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "workspaces"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _workspaces_index_path(data_dir: Path) -> Path:
    return _workspaces_dir(data_dir) / "index.json"


def _active_path(data_dir: Path) -> Path:
    return _workspaces_dir(data_dir) / "active.json"


def active_workspace_id(data_dir: Path) -> str:
    raw = read_json(_active_path(data_dir), {"activeId": "default"})
    aid = str((raw if isinstance(raw, dict) else {}).get("activeId") or "default").strip()
    return aid or "default"


def workspace_paths(data_dir: Path, ws_id: str) -> tuple[Path, Path]:
    """Return (topology_path, settings_path) for a client network."""
    base = Path(data_dir)
    if not ws_id or ws_id == "default":
        return base / "topology.json", base / "settings.json"
    safe = re.sub(r"[^a-z0-9_-]", "-", str(ws_id).lower()).strip("-")[:60]
    wdir = _workspaces_dir(base) / safe
    wdir.mkdir(parents=True, exist_ok=True)
    return wdir / "topology.json", wdir / "settings.json"


def _ensure_workspace_files(data_dir: Path, ws: dict[str, Any], primary_settings: dict[str, Any] | None = None) -> tuple[Path, Path]:
    topo_p, set_p = workspace_paths(data_dir, str(ws["id"]))
    if not topo_p.exists():
        write_json(topo_p, {
            "meta": {"version": 1, "name": str(ws.get("name") or ws["id"]), "workspaceId": str(ws["id"])},
            "nodes": [],
            "links": [],
            "zones": [],
        })
    if not set_p.exists():
        base_set = primary_settings if isinstance(primary_settings, dict) else read_json(Path(data_dir) / "settings.json", {})
        seeded = {k: base_set[k] for k in _AUTH_KEYS if isinstance(base_set, dict) and k in base_set}
        if ws.get("itglueOrgId"):
            seeded["v48ItGlue"] = {"orgId": str(ws["itglueOrgId"])}
        write_json(set_p, seeded)
    return topo_p, set_p


def list_workspaces(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    del saved
    with _WS_LOCK:
        items = read_json(_workspaces_index_path(data_dir), [], list)
        if not items:
            items = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
        aid = active_workspace_id(data_dir)
        enriched = []
        for w in items:
            if not isinstance(w, dict) or not w.get("id"):
                continue
            topo_p, _ = workspace_paths(data_dir, str(w["id"]))
            topo = read_json(topo_p, {}) if topo_p.exists() else {}
            nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []
            enriched.append({**w, "active": str(w["id"]) == aid, "nodeCount": len(nodes)})
        return {"ok": True, "activeId": aid, "workspaces": enriched}


def save_workspace(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    with _WS_LOCK:
        cur = read_json(_workspaces_index_path(data_dir), [], list)
        if not cur:
            cur = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
        if body.get("deleteId") and str(body.get("deleteId")) != "default":
            did = str(body.get("deleteId"))
            if did == active_workspace_id(data_dir):
                raise KeyedError("wsErrDeleteActive", "Switch to another network before deleting the active one.")
            cur = [w for w in cur if w.get("id") != did]
            wdir = _workspaces_dir(data_dir) / re.sub(r"[^a-z0-9_-]", "-", did.lower()).strip("-")[:60]
            if wdir.is_dir():
                shutil.rmtree(wdir, ignore_errors=True)
        elif body.get("renameId") and str(body.get("newName") or "").strip():
            rid = str(body.get("renameId"))
            new_name = str(body.get("newName") or "").strip()[:60]
            for w in cur:
                if w.get("id") == rid:
                    w["name"] = new_name
                    if rid != "default":
                        w["client"] = new_name
                    if "itglueOrgId" in body:
                        w["itglueOrgId"] = str(body.get("itglueOrgId") or "").strip()
                    break
        else:
            name = str(body.get("name") or "New Client").strip()[:60]
            slug = re.sub(r"[^a-z0-9_-]", "-", name.lower()).strip("-") or ("ws-" + secrets.token_hex(3))
            raw_id = str(body.get("id") or slug).strip().lower()
            safe_id = re.sub(r"[^a-z0-9_-]", "-", raw_id).strip("-")[:60] or slug
            item = {
                "id": safe_id,
                "name": name,
                "client": str(body.get("client") or name).strip()[:60],
                "itglueOrgId": str(body.get("itglueOrgId") or "").strip(),
                "notes": str(body.get("notes") or "").strip()[:200],
                "createdAt": time.strftime("%Y-%m-%d"),
            }
            cur = [w for w in cur if w.get("id") != item["id"]]
            cur.append(item)
            _ensure_workspace_files(data_dir, item, primary_settings=saved)
        if len(cur) > 30:
            raise list_full(30)
        write_json(_workspaces_index_path(data_dir), cur)
    return list_workspaces(saved, data_dir)


def switch_workspace(
    saved: dict[str, Any],
    data_dir: Path,
    workspace_id: str,
    switch_runtime: Callable[[Path, Path], dict[str, Any]],
) -> dict[str, Any]:
    """Switch the server's active topology.json and settings.json to the chosen client network."""
    wid = str(workspace_id or "default").strip()
    with _WS_LOCK:
        items = list_workspaces(saved, data_dir)["workspaces"]
        ws = next((w for w in items if str(w.get("id")) == wid), None)
        if ws is None:
            raise KeyedError("v63ErrGone", "This client network no longer exists.")
        topo_p, set_p = _ensure_workspace_files(data_dir, ws, primary_settings=saved)
        # Keep auth/security settings in sync so switching never signs the admin out
        target_set = read_json(set_p, {})
        if isinstance(target_set, dict) and isinstance(saved, dict):
            changed = False
            for k in _AUTH_KEYS:
                if k in saved and target_set.get(k) != saved[k]:
                    target_set[k] = saved[k]
                    changed = True
            if changed:
                write_json(set_p, target_set)
        topo = switch_runtime(topo_p, set_p)
        write_json(_active_path(data_dir), {"activeId": wid, "switchedAt": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return {"ok": True, "activeId": wid, "workspace": ws, "topology": topo}


def _route_workspaces_get(req: Any) -> None:
    req.send(200, list_workspaces(req.settings(), req.data_dir))


def _route_workspaces_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, save_workspace(req.settings(), req.data_dir, body))


def _route_workspaces_switch(req: Any) -> None:
    body = req.body(allow_empty=False)
    wid = str(body.get("id") or body.get("workspaceId") or "default").strip()
    req.send(200, switch_workspace(req.settings(), req.data_dir, wid, req.service("switch_workspace")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v50/workspaces",         _route_workspaces_get,        None, "signed_in"),
    ("POST", "/api/v50/workspaces",         _route_workspaces_post,       None, "settings:write"),
    ("POST", "/api/v50/workspaces/switch",  _route_workspaces_switch,     None, "settings:write"),
]
