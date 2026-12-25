"""Merging a duplicate (re-enrolled) endpoint into the one to keep, linking an endpoint to a map device, and undoing either.

The merge and its undo work on the live RMM state under its lock, so they cannot race with check-ins. What the kept endpoint
took over (network addresses, tags, serial number) is written down with the merge: undoing gives exactly that back.
"""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json
from lannoc_rmm_endpoint_tools import allowed, last_check_in, visible


def _merges_path(data_dir: Path) -> Path:
    return data_dir / "rmm_merges.json"


def _refuse(key: str, error: str, **params: str) -> dict[str, Any]:
    return {"ok": False, "error_key": key, "error": error, **({"error_params": params} if params else {})}


def list_rmm_merges(data_dir: Path) -> dict[str, Any]:
    store = read_json(_merges_path(data_dir), {})
    rows = store.get("merges") if isinstance(store, dict) else None
    return {"ok": True, "merges": [m for m in rows if isinstance(m, dict)] if isinstance(rows, list) else []}


def find_duplicate_endpoint_pairs(data_dir: Path) -> list[dict[str, Any]]:
    """Suggest pairs of active endpoints that look like the same machine enrolled twice (same hostname, MAC, or serial)."""
    import lannoc_rmm_agent as _ra
    with _ra._STATE_LOCK:
        agents = dict(_ra._load_state(data_dir).get("agents") or {})
    active = [a for a in agents.values() if isinstance(a, dict) and not a.get("revoked") and a.get("agent_id")]
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for a in active:
        host = str(a.get("hostname") or "").strip().lower()
        mac = str(a.get("mac") or "").strip().lower().replace("-", ":")
        ser = str(a.get("serial_number") or "").strip().lower()
        if host:
            buckets.setdefault(("hostname", host), []).append(a)
        if mac and len(mac) >= 12:
            buckets.setdefault(("mac", mac), []).append(a)
        if ser and len(ser) >= 4:
            buckets.setdefault(("serial", ser), []).append(a)
    pairs: list[dict[str, Any]] = []
    seen: set[frozenset[str]] = set()
    for (reason, val), group in buckets.items():
        if len(group) < 2:
            continue
        ranked = sorted(
            group,
            key=lambda x: (bool(last_check_in(x)["online"]), str(x.get("last_seen") or x.get("enrolled_at") or "")),
            reverse=True,
        )
        prim = ranked[0]
        for dup in ranked[1:]:
            pair_key = frozenset((prim["agent_id"], dup["agent_id"]))
            if pair_key in seen:
                continue
            seen.add(pair_key)
            pairs.append({
                "primary_agent_id": prim["agent_id"],
                "primary_hostname": str(prim.get("hostname") or prim["agent_id"]),
                "duplicate_agent_id": dup["agent_id"],
                "duplicate_hostname": str(dup.get("hostname") or dup["agent_id"]),
                "reason": reason,
                "matched_value": val,
            })
    return pairs[:30]


def _missing(agents: dict[str, Any], aid: str) -> dict[str, Any] | None:
    ag = agents.get(aid)
    if isinstance(ag, dict) and not ag.get("revoked"):
        return None
    return _refuse("v63ErrNoEndpoint", f"Endpoint '{aid}' is not enrolled.", id=str((ag or {}).get("hostname") or aid))


def merge_rmm_or_device_records(data_dir: Path, primary_agent_id: str, duplicate_agent_id: str = "", topology_node_id: str = "",
                                topology_node_label: str = "", actor: str = "admin") -> dict[str, Any]:
    """Retires the duplicate into the primary endpoint, and/or links the primary to a map device."""
    import lannoc_rmm_agent as _ra
    prim_id, dup_id, node_id = (str(x or "").strip() for x in (primary_agent_id, duplicate_agent_id, topology_node_id))
    if not prim_id or not (dup_id or node_id):
        return _refuse("v63ErrMergePick", "Pick the endpoint to keep, and a duplicate or a device on the map.")
    if dup_id == prim_id:
        return _refuse("v63ErrMergeSame", "Pick two different endpoints.")
    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
        agents = st.setdefault("agents", {})
        missing = _missing(agents, prim_id) or (_missing(agents, dup_id) if dup_id else None)
        if missing:
            return missing
        prim = agents[prim_id]
        if dup_id and last_check_in(agents[dup_id])["online"] and not last_check_in(prim)["online"]:
            # The retired record is refused at its next check-in: the computer itself would be lost.
            dup_name, name = (str(a.get("hostname") or i) for a, i in ((agents[dup_id], dup_id), (prim, prim_id)))
            return _refuse("mrgErrLive", f"{dup_name} is the record that checks in now, {name} does not. Keep the one that checks in and retire the other.",
                           dup=dup_name, keep=name)
        rec: dict[str, Any] = {"merge_id": f"mrg_{secrets.token_hex(4)}", "primary_agent_id": prim_id, "duplicate_agent_id": dup_id, "topology_node_id": node_id,
                               "previous_link": {"id": prim.get("linked_topology_node_id"), "label": prim.get("linked_topology_node_label")},
                               "merged_at": now_iso(), "merged_by": actor, "added_macs": [], "added_tags": [], "added_serial": ""}
        if dup_id:
            dup = agents[dup_id]
            macs, tags = list(prim.get("merged_macs") or []), list(prim.get("tags") or [])
            rec["added_macs"] = [m for m in dict.fromkeys([dup.get("mac"), *(dup.get("merged_macs") or [])]) if m and m not in macs]
            rec["added_tags"] = [t for t in dict.fromkeys(dup.get("tags") or []) if t and t not in tags]
            prim["merged_macs"], prim["tags"] = macs + rec["added_macs"], tags + rec["added_tags"]
            if not prim.get("serial_number") and dup.get("serial_number"):
                prim["serial_number"] = rec["added_serial"] = dup["serial_number"]
            added_fields: dict[str, Any] = {}
            for fld in ("customer_id", "customer", "site", "notes"):
                if not prim.get(fld) and dup.get(fld):
                    prim[fld] = dup[fld]
                    added_fields[fld] = dup[fld]
            if added_fields:
                rec["added_fields"] = added_fields
            dup_cf = dup.get("custom_fields") if isinstance(dup.get("custom_fields"), dict) else {}
            if dup_cf:
                prim_cf = prim.setdefault("custom_fields", {})
                if isinstance(prim_cf, dict):
                    added_cf = {k: v for k, v in dup_cf.items() if k not in prim_cf and v not in (None, "")}
                    if added_cf:
                        prim_cf.update(added_cf)
                        rec["added_custom_fields"] = list(added_cf.keys())
            dup["revoked"], dup["merged_into"] = True, prim_id
        if node_id:
            prim["linked_topology_node_id"], prim["linked_topology_node_label"] = node_id, str(topology_node_label or "").strip()[:120]
        _ra._save_state(data_dir, st)
        write_json(_merges_path(data_dir), {"merges": list_rmm_merges(data_dir)["merges"] + [rec]})
    _ra._append_audit(data_dir, {"action": "rmm_records_merged", "actor": actor, "merge_id": rec["merge_id"], "primary_agent_id": prim_id,
                                 "duplicate_agent_id": dup_id, "topology_node_id": node_id})
    return {"ok": True, "merge": rec}


def unmerge_rmm_record(data_dir: Path, merge_id: str, actor: str = "admin") -> dict[str, Any]:
    import lannoc_rmm_agent as _ra
    with _ra._STATE_LOCK:
        merges = list_rmm_merges(data_dir)["merges"]
        rec = next((m for m in merges if m.get("merge_id") == merge_id), None)
        if rec is None:
            return _refuse("v63ErrGone", "Merge record not found")
        st = _ra._load_state(data_dir)
        agents = st.setdefault("agents", {})
        dup, prim = agents.get(rec.get("duplicate_agent_id")), agents.get(rec.get("primary_agent_id"))
        if isinstance(dup, dict):
            dup["revoked"] = bool(rec.get("dup_was_revoked", False))  # merges made before 2026-12-22 could name a retired endpoint
            dup.pop("merged_into", None)
        if isinstance(prim, dict):
            for field, added in (("merged_macs", rec.get("added_macs")), ("tags", rec.get("added_tags"))):
                if added:
                    prim[field] = [x for x in prim.get(field) or [] if x not in added]
            if rec.get("added_serial") and prim.get("serial_number") == rec["added_serial"]:
                prim.pop("serial_number")
            for fld, val in (rec.get("added_fields") or {}).items():
                if prim.get(fld) == val:
                    prim.pop(fld, None)
            if rec.get("added_custom_fields") and isinstance(prim.get("custom_fields"), dict):
                for ck in rec["added_custom_fields"]:
                    prim["custom_fields"].pop(ck, None)
            if rec.get("topology_node_id") and prim.get("linked_topology_node_id") == rec["topology_node_id"]:
                prev = rec.get("previous_link") or {}
                for field, value in (("linked_topology_node_id", prev.get("id")), ("linked_topology_node_label", prev.get("label") if prev.get("id") else None)):
                    if value:
                        prim[field] = value
                    else:
                        prim.pop(field, None)
        _ra._save_state(data_dir, st)
        write_json(_merges_path(data_dir), {"merges": [m for m in merges if m is not rec]})
    _ra._append_audit(data_dir, {"action": "rmm_records_unmerged", "actor": actor, "merge_id": merge_id, "primary_agent_id": rec.get("primary_agent_id"),
                                 "duplicate_agent_id": rec.get("duplicate_agent_id")})
    return {"ok": True, "unmerged": merge_id}


def _route_list(req: Any) -> None:
    if allowed(req, "rmm_view"):
        req.send(200, {
            "ok": True,
            "merges": visible(req, list_rmm_merges(req.data_dir)["merges"], "primary_agent_id"),
            "suggested_duplicates": visible(req, visible(req, find_duplicate_endpoint_pairs(req.data_dir), "primary_agent_id"), "duplicate_agent_id"),
        })


def _route_merge(req: Any) -> None:
    body = req.body()
    ids = [str(body.get(k) or "") for k in ("primary_agent_id", "duplicate_agent_id")]
    if allowed(req, "rmm_agent_admin", ids):
        req.send_result(merge_rmm_or_device_records(req.data_dir, *ids, topology_node_id=str(body.get("topology_node_id") or ""),
                                                    topology_node_label=str(body.get("topology_node_label") or ""), actor=req.actor()))


def _route_unmerge(req: Any) -> None:
    mid = str(req.body().get("merge_id") or "")
    rec = next((m for m in list_rmm_merges(req.data_dir)["merges"] if m.get("merge_id") == mid), {})
    if allowed(req, "rmm_agent_admin", [rec.get("primary_agent_id"), rec.get("duplicate_agent_id")]):
        req.send_result(unmerge_rmm_record(req.data_dir, mid, actor=req.actor()))


ROUTES = [
    ("GET",  "/api/v63/rmm/merges",  _route_list,    None),
    ("POST", "/api/v63/rmm/merge",   _route_merge,   None),
    ("POST", "/api/v63/rmm/unmerge", _route_unmerge, None),
]
