"""The change log (/api/v46/changes*): planned and made changes, each with the size of the map at that time."""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import exact_now_iso, load_nodes, read_json as _read_json, write_json as _write_json


def _changes_file(data_dir: Path) -> Path:
    return data_dir / "v46_changes.json"


def list_change_requests(data_dir: Path) -> Dict[str, Any]:
    items = _read_json(_changes_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    return {"ok": True, "changes": items[:100]}


def save_change_request(data_dir: Path, topology_path: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    return _store_change_request(data_dir, load_nodes(topology_path), payload)


def add_change_request(data_dir: Path, payload: Dict[str, Any], topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """For features that log a change they made themselves (e.g. switch-port actions).

    Takes the topology already in memory instead of a path; the snapshot hash matches save_change_request."""
    nodes = topology.get("nodes", []) if isinstance(topology, dict) else []
    return _store_change_request(data_dir, nodes if isinstance(nodes, list) else [], payload)


def _store_change_request(data_dir: Path, nodes: List[Dict[str, Any]], payload: Dict[str, Any]) -> Dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "error_key": "errEnterName", "error": "Enter a name."}
    items = _read_json(_changes_file(data_dir), [])
    if not isinstance(items, list):
        items = []
    topo_hash = hashlib.sha256(json.dumps(nodes, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    cid = str(payload.get("id") or "").strip() or f"CHG-{uuid.uuid4().hex[:6].upper()}"
    entry = {
        "id": cid,
        "title": title[:120],
        "device": str(payload.get("device") or "").strip()[:60],
        "category": str(payload.get("category") or "Firmware").strip()[:32],
        "status": str(payload.get("status") or "Completed").strip()[:24],
        "note": str(payload.get("note") or "").strip()[:240],
        "snapshotNodes": len(nodes),
        "snapshotHash": topo_hash,
        "ts": exact_now_iso(),
    }
    items = [c for c in items if c.get("id") != cid]
    items.insert(0, entry)
    _write_json(_changes_file(data_dir), items[:200])
    return list_change_requests(data_dir)


def delete_change_request(data_dir: Path, chg_id: str) -> Dict[str, Any]:
    items = _read_json(_changes_file(data_dir), [])
    items = [c for c in (items if isinstance(items, list) else []) if c.get("id") != chg_id]
    _write_json(_changes_file(data_dir), items)
    return list_change_requests(data_dir)


def route_v46_changes_list(req: Any) -> None:
    req.send(200, list_change_requests(req.data_dir))


def route_v46_changes_save(req: Any) -> None:
    req.send(200, save_change_request(req.data_dir, req.topology_path(), req.body()))


def route_v46_changes_delete(req: Any) -> None:
    req.send(200, delete_change_request(req.data_dir, str(req.body().get("id") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v46/changes", route_v46_changes_list, "map"),
    ("POST", "/api/v46/changes", route_v46_changes_save, "map"),
    ("POST", "/api/v46/changes/delete", route_v46_changes_delete, "map"),
]
