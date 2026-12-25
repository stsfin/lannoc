"""The list of client networks: names and IT Glue IDs (/api/v50/workspaces). Nothing switches: map, devices and settings are shared."""
from __future__ import annotations

import re
import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_common import list_full, read_json, write_json


def _workspaces_index_path(data_dir: Path) -> Path:
    d = Path(data_dir) / "workspaces"
    d.mkdir(parents=True, exist_ok=True)
    return d / "index.json"


def list_workspaces(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    items = read_json(_workspaces_index_path(data_dir), [], list)
    if not items:
        items = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
    return {"ok": True, "workspaces": items}


def save_workspace(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = list_workspaces(saved, data_dir)["workspaces"]
    if body.get("deleteId") and str(body.get("deleteId")) != "default":
        did = str(body.get("deleteId"))
        cur = [w for w in cur if w.get("id") != did]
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
    if len(cur) > 30:
        raise list_full(30)
    write_json(_workspaces_index_path(data_dir), cur)
    return list_workspaces(saved, data_dir)


def _route_workspaces_get(req: Any) -> None:
    req.send(200, list_workspaces(req.settings(), req.data_dir))


def _route_workspaces_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_workspace(cur, req.data_dir, body)))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v50/workspaces",         _route_workspaces_get,        None),
    ("POST", "/api/v50/workspaces",         _route_workspaces_post,       None),
]
