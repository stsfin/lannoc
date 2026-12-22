"""Merging a duplicate (re-enrolled) endpoint into the one to keep, linking an endpoint to a map device, and undoing either."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_rmm_endpoint_tools import allowed


def _merges_path(data_dir: Path) -> Path:
    return data_dir / "rmm_merges.json"


def list_rmm_merges(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_merges_path(data_dir), {"merges": []})
    items = [m for m in (store.get("merges", []) if isinstance(store, dict) else []) if isinstance(m, dict)]
    return {"ok": True, "merges": items}


def merge_rmm_or_device_records(
    data_dir: Path,
    primary_agent_id: str,
    duplicate_agent_id: str = "",
    topology_node_id: str = "",
    topology_node_label: str = "",
) -> dict[str, Any]:
    """Retire a duplicate (re-enrolled) endpoint into the one to keep, and/or link the endpoint to a LAN map
    device. Works on the live RMM state under its lock, so it cannot race with agent check-ins."""
    import lannoc_rmm_agent as _ra

    prim_id = str(primary_agent_id or "").strip()
    dup_id = str(duplicate_agent_id or "").strip()
    node_id = str(topology_node_id or "").strip()
    if not prim_id:
        return {"ok": False, "error": "primary_agent_id is required"}
    if not dup_id and not node_id:
        return {"ok": False, "error": "Provide duplicate_agent_id or topology_node_id to merge"}
    if dup_id and dup_id == prim_id:
        return {"ok": False, "error": "Cannot merge an agent with itself"}

    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
        agents_map = st.setdefault("agents", {})
        prim = agents_map.get(prim_id)
        if not isinstance(prim, dict):
            return {"ok": False, "error": f"Primary agent '{prim_id}' not found"}
        dup = agents_map.get(dup_id) if dup_id else None
        if dup_id and not isinstance(dup, dict):
            return {"ok": False, "error": f"Duplicate agent '{dup_id}' not found"}

        merged_macs = list(prim.get("merged_macs") or [])
        merged_tags = list(prim.get("tags") or [])
        prev_link = {"id": prim.get("linked_topology_node_id"), "label": prim.get("linked_topology_node_label")}
        dup_was_revoked = bool((dup or {}).get("revoked", False))
        if dup is not None:
            for m in ([dup.get("mac")] + list(dup.get("merged_macs") or [])):
                if m and m not in merged_macs:
                    merged_macs.append(m)
            for tg in (dup.get("tags") or []):
                if tg and tg not in merged_tags:
                    merged_tags.append(tg)
            if not prim.get("serial_number") and dup.get("serial_number"):
                prim["serial_number"] = dup.get("serial_number")
            dup["revoked"] = True
            dup["merged_into"] = prim_id
        if node_id:
            prim["linked_topology_node_id"] = node_id
            prim["linked_topology_node_label"] = str(topology_node_label or "").strip()[:120]
        prim["merged_macs"] = merged_macs
        prim["tags"] = merged_tags
        _ra._save_state(data_dir, st)

    merge_id = f"mrg_{secrets.token_hex(4)}"
    rec = {
        "merge_id": merge_id,
        "primary_agent_id": prim_id,
        "duplicate_agent_id": dup_id,
        "topology_node_id": node_id,
        "previous_link": prev_link,
        "merged_at": utc_now_iso(),
        "dup_was_revoked": dup_was_revoked,
    }
    mstore = load_json_file(_merges_path(data_dir), {"merges": []})
    merges = [m for m in (mstore.get("merges", []) if isinstance(mstore, dict) else []) if isinstance(m, dict)]
    merges.append(rec)
    atomic_write_json(_merges_path(data_dir), {"merges": merges})
    _ra._append_audit(data_dir, {"action": "rmm_records_merged", "merge_id": merge_id, "primary_agent_id": prim_id, "duplicate_agent_id": dup_id, "topology_node_id": node_id})
    return {"ok": True, "merge": rec}


def unmerge_rmm_record(data_dir: Path, merge_id: str) -> dict[str, Any]:
    import lannoc_rmm_agent as _ra

    mstore = load_json_file(_merges_path(data_dir), {"merges": []})
    merges = [m for m in (mstore.get("merges", []) if isinstance(mstore, dict) else []) if isinstance(m, dict)]
    rec = next((m for m in merges if m.get("merge_id") == merge_id), None)
    if not rec:
        return {"ok": False, "error": "Merge record not found"}
    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
        agents_map = st.setdefault("agents", {})
        dup_id = rec.get("duplicate_agent_id")
        if dup_id and isinstance(agents_map.get(dup_id), dict):
            agents_map[dup_id]["revoked"] = bool(rec.get("dup_was_revoked", False))
            agents_map[dup_id].pop("merged_into", None)
        prim_id = rec.get("primary_agent_id")
        prim = agents_map.get(prim_id) if prim_id else None
        if isinstance(prim, dict) and rec.get("topology_node_id") and prim.get("linked_topology_node_id") == rec.get("topology_node_id"):
            prev = rec.get("previous_link") or {}
            if prev.get("id"):
                prim["linked_topology_node_id"] = prev["id"]
                prim["linked_topology_node_label"] = prev.get("label") or ""
            else:
                prim.pop("linked_topology_node_id", None)
                prim.pop("linked_topology_node_label", None)
        _ra._save_state(data_dir, st)
    merges = [m for m in merges if m.get("merge_id") != merge_id]
    atomic_write_json(_merges_path(data_dir), {"merges": merges})
    _ra._append_audit(data_dir, {"action": "rmm_records_unmerged", "merge_id": merge_id})
    return {"ok": True, "unmerged": merge_id}


def _route_list(req: Any) -> None:
    req.send(200, list_rmm_merges(req.data_dir))


def _route_merge(req: Any) -> None:
    body = req.body()
    if not allowed(req, "rmm_agent_admin", [body.get("primary_agent_id"), body.get("duplicate_agent_id")]):
        return
    req.send_result(merge_rmm_or_device_records(
        req.data_dir, str(body.get("primary_agent_id") or ""), duplicate_agent_id=str(body.get("duplicate_agent_id") or ""),
        topology_node_id=str(body.get("topology_node_id") or ""), topology_node_label=str(body.get("topology_node_label") or "")))


def _route_unmerge(req: Any) -> None:
    body = req.body()
    if allowed(req, "rmm_agent_admin"):
        req.send_result(unmerge_rmm_record(req.data_dir, str(body.get("merge_id") or "")))


ROUTES = [
    ("GET",  "/api/v63/rmm/merges",  _route_list,    None),
    ("POST", "/api/v63/rmm/merge",   _route_merge,   None),
    ("POST", "/api/v63/rmm/unmerge", _route_unmerge, None),
]
