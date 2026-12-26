"""Client networks (/api/v50/workspaces): each has its own map and settings file, and the server works with those of one of them."""
from __future__ import annotations

import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, list_full, read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_WS_LOCK = threading.RLock()
# Who may sign in is the same in every network: these go along at every switch.
_AUTH_KEYS = ("security", "businessMode", "oidc", "uiPreferences")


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


def workspace_paths(data_dir: Path, ws_id: str, primary: tuple[Path, Path] | None = None) -> tuple[Path, Path]:
    """The map and settings files of a client network. primary: where those of the main network are, if not in the data directory."""
    base = Path(data_dir)
    if not ws_id or ws_id == "default":
        if primary:
            return Path(primary[0]), Path(primary[1])
        return base / "topology.json", base / "settings.json"
    safe = re.sub(r"[^a-z0-9_-]", "-", str(ws_id).lower()).strip("-")[:60]
    wdir = _workspaces_dir(base) / safe
    wdir.mkdir(parents=True, exist_ok=True)
    return wdir / "topology.json", wdir / "settings.json"


def _ensure_workspace_files(data_dir: Path, ws: dict[str, Any], primary_settings: dict[str, Any] | None = None,
                            primary: tuple[Path, Path] | None = None) -> tuple[Path, Path]:
    topo_p, set_p = workspace_paths(data_dir, str(ws["id"]), primary)
    if not topo_p.exists():
        write_json(topo_p, {
            "meta": {"version": 1, "name": str(ws.get("name") or ws["id"]), "workspaceId": topo_p.parent.name},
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


def list_workspaces(data_dir: Path, primary: tuple[Path, Path] | None = None) -> dict[str, Any]:
    with _WS_LOCK:
        items = read_json(_workspaces_index_path(data_dir), [], list)
        if not items:
            items = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
        aid = active_workspace_id(data_dir)
        enriched = []
        for w in items:
            if not isinstance(w, dict) or not w.get("id"):
                continue
            topo_p, _ = workspace_paths(data_dir, str(w["id"]), primary)
            topo = read_json(topo_p, {}) if topo_p.exists() else {}
            nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []
            enriched.append({**w, "active": str(w["id"]) == aid, "nodeCount": len(nodes)})
        return {"ok": True, "activeId": aid, "workspaces": enriched}


def save_workspace(saved: dict[str, Any], data_dir: Path, body: dict[str, Any], primary: tuple[Path, Path] | None = None) -> dict[str, Any]:
    with _WS_LOCK:
        cur = read_json(_workspaces_index_path(data_dir), [], list)
        if not cur:
            cur = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
        if body.get("deleteId") and str(body.get("deleteId")) != "default":
            did = str(body.get("deleteId"))
            if did == active_workspace_id(data_dir):
                raise KeyedError("wsErrDeleteActive", "Switch to another network before deleting the active one.")
            if not any(w.get("id") == did for w in cur):
                raise KeyedError("v63ErrGone", "This client network no longer exists.")
            cur = [w for w in cur if w.get("id") != did]
            wdir = workspace_paths(data_dir, did)[0].parent
            if wdir.parent == _workspaces_dir(data_dir) and wdir.is_dir():  # never the folder of all of them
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
            if raw_id in ("default", active_workspace_id(data_dir)) or (not body.get("id") and any(w.get("id") == raw_id for w in cur)):
                raw_id = "ws-" + secrets.token_hex(3)  # a new network, not the one that has this name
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
            if len(cur) > 30:
                raise list_full(30)
            _ensure_workspace_files(data_dir, item, primary_settings=saved)
        write_json(_workspaces_index_path(data_dir), cur)
    return list_workspaces(data_dir, primary)


def switch_workspace(
    saved: dict[str, Any],
    data_dir: Path,
    workspace_id: str,
    switch_runtime: Callable[[Path, Path], dict[str, Any]],
    primary: tuple[Path, Path] | None = None,
) -> dict[str, Any]:
    """Lets the server work with the map and settings of this client network."""
    if (saved.get("businessMode") or {}).get("enabled"):
        raise KeyedError("v50WsErrBusiness", "In Business Mode the map is in the database, so the client network can't be switched.")
    wid = str(workspace_id or "default").strip()
    with _WS_LOCK:
        items = list_workspaces(data_dir, primary)["workspaces"]
        ws = next((w for w in items if str(w.get("id")) == wid), None)
        if ws is None:
            raise KeyedError("v63ErrGone", "This client network no longer exists.")
        topo_p, set_p = _ensure_workspace_files(data_dir, ws, primary_settings=saved, primary=primary)
        target_set = read_json(set_p, {})
        if isinstance(target_set, dict) and isinstance(saved, dict):
            changed = False
            for k in _AUTH_KEYS:
                if target_set.get(k) != saved.get(k):
                    changed = True
                    if k in saved:
                        target_set[k] = saved[k]
                    else:
                        target_set.pop(k, None)
            if changed:
                write_json(set_p, target_set)
        topo = switch_runtime(topo_p, set_p)
        write_json(_active_path(data_dir), {"activeId": wid, "switchedAt": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return {"ok": True, "activeId": wid, "workspace": ws, "topology": topo}


def paths_after_restart(data_dir: Path) -> tuple[Path, Path] | None:
    """The files of the client network that was open when the server stopped; None for the main network."""
    wid = active_workspace_id(data_dir)
    if wid == "default":
        return None
    topo_p, set_p = workspace_paths(data_dir, wid)
    if topo_p.exists() and set_p.exists():
        return topo_p, set_p
    write_json(_active_path(data_dir), {"activeId": "default"})
    return None


def _primary(req: Any) -> tuple[Path, Path] | None:
    return req.service("primary_paths")


def _route_workspaces_get(req: Any) -> None:
    req.send(200, list_workspaces(req.data_dir, _primary(req)))


def _route_workspaces_post(req: Any) -> None:
    req.send(200, save_workspace(req.settings(), req.data_dir, req.body(allow_empty=False), _primary(req)))


def _route_workspaces_switch(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = switch_workspace(req.settings(), req.data_dir, str(body.get("id") or "default"), req.service("switch_workspace"), _primary(req))
    append_compliance_audit(req.data_dir, req.actor(), "client_network.switch", res["activeId"])
    req.send(200, res)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v50/workspaces",         _route_workspaces_get,        None),
    ("POST", "/api/v50/workspaces",         _route_workspaces_post,       None),
    ("POST", "/api/v50/workspaces/switch",  _route_workspaces_switch,     None, "settings:write"),
]
