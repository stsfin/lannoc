"""Shared CMDB/Assets push planner & baseline store (NetBox, Snipe-IT, Atlassian JSM Assets).

Protects remote manual edits: a non-empty field on the remote system is ONLY updated when it still
matches the baseline value Z9 last pushed (or is currently empty remotely). Any field someone
changed in NetBox, Snipe-IT, or JSM Assets is listed in ``skipped_remote_edits`` and never overwritten.
"""
from __future__ import annotations

import threading
import urllib.error
from pathlib import Path
from typing import Any

from lannoc_common import first_node_ip, node_ips, now_iso, read_json, write_json

_LOCK = threading.Lock()


def _baseline_path(data_dir: Path) -> Path:
    return Path(data_dir) / "cmdb_push_baseline.json"


def _load_baseline(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_baseline_path(data_dir), {})
    return raw if isinstance(raw, dict) else {}


def get_device_baseline(data_dir: Path, provider: str, node_id: str) -> dict[str, Any]:
    key = f"{provider}:{node_id}"
    with _LOCK:
        st = _load_baseline(data_dir)
    rec = st.get(key)
    return dict(rec) if isinstance(rec, dict) else {}


def save_device_baseline(data_dir: Path, provider: str, node_id: str, remote_id: str, written_fields: dict[str, str]) -> None:
    key = f"{provider}:{node_id}"
    with _LOCK:
        st = _load_baseline(data_dir)
        prev = st.get(key) if isinstance(st.get(key), dict) else {}
        prev_fields = dict(prev.get("fields") or {}) if isinstance(prev.get("fields"), dict) else {}
        for k, v in written_fields.items():
            prev_fields[str(k)] = str(v)
        st[key] = {
            "provider": provider,
            "node_id": node_id,
            "remote_id": str(remote_id),
            "fields": prev_fields,
            "updated_at": now_iso(),
        }
        write_json(_baseline_path(data_dir), st)


def node_desired_fields(node: dict[str, Any]) -> dict[str, str]:
    """Extract canonical syncable fields from a Z9 topology node."""
    asset = node.get("asset") if isinstance(node.get("asset"), dict) else {}
    return {
        "name": str(node.get("label") or node.get("id") or "").strip()[:120],
        "serial": str(asset.get("serial") or node.get("serial") or "").strip()[:120],
        "ip": str(first_node_ip(node) or "").strip(),
        "mac": str(node.get("mac") or "").strip().upper(),
        "notes": str(node.get("notes") or asset.get("notes") or "").strip()[:500],
    }


def plan_field_updates(
    desired: dict[str, str],
    remote: dict[str, str],
    baseline_fields: dict[str, str],
    allowed_fields: tuple[str, ...],
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """Return (safe_updates, skipped_remote_edits) without ever overwriting remote manual edits."""
    to_update: dict[str, str] = {}
    skipped: list[dict[str, str]] = []
    for field in allowed_fields:
        z9_val = str(desired.get(field) or "").strip()
        if not z9_val:
            continue  # never clear a remote field just because Z9 has no value
        rem_val = str(remote.get(field) or "").strip()
        if rem_val == z9_val:
            continue
        base_val = baseline_fields.get(field)
        if not rem_val:
            # Empty on the remote side -> safe to populate
            to_update[field] = z9_val
        elif base_val is not None and rem_val == str(base_val).strip():
            # Remote side still matches what Z9 last wrote -> safe to update with Z9's newer value
            to_update[field] = z9_val
        else:
            # Remote side has a different non-empty value that Z9 did NOT write -> protect it!
            skipped.append({
                "field": field,
                "z9_value": z9_val,
                "remote_value": rem_val,
                "reason": "changed_remotely",
            })
    return to_update, skipped


def select_topology_nodes(topology: dict[str, Any], device_ids: list[str] | None) -> list[dict[str, Any]]:
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    if not device_ids:
        return []
    wanted = {str(x).strip() for x in device_ids if str(x).strip()}
    return [n for n in nodes if str(n.get("id")) in wanted or str(n.get("label") or "") in wanted]


def match_remote_record(
    node: dict[str, Any],
    baseline: dict[str, Any],
    remote_rows: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Match a topology node to an existing remote record by baseline remote_id, serial, IP, or name."""
    rem_id = str(baseline.get("remote_id") or "").strip()
    if rem_id:
        hit = next((r for r in remote_rows if str(r.get("id") or "") == rem_id), None)
        if hit is not None:
            return hit
    desired = node_desired_fields(node)
    ips = {i.lower() for i in node_ips(node) if i}
    ser = desired["serial"].lower()
    nm = desired["name"].lower()
    short_nm = nm.split(".")[0] if nm else ""
    serials, addresses, names, short = [], [], [], []
    for r in remote_rows:
        r_nm = str(r.get("name") or "").strip().lower()
        if ser and ser == str(r.get("serial") or "").strip().lower():
            serials.append(r)
        if str(r.get("ip") or "").strip().lower() in ips:
            addresses.append(r)
        if nm and r_nm == nm:
            names.append(r)
        if short_nm and r_nm.split(".")[0] == short_nm:
            short.append(r)
    # The surest mark first. Two records with the same one say nothing about which of them it is.
    return next((hits[0] for hits in (serials, addresses, names, short) if len(hits) == 1), None)


def why(exc: Exception) -> str:
    """What the other system said, not only its number."""
    said = ""
    if isinstance(exc, urllib.error.HTTPError):
        try:
            said = exc.read().decode("utf-8", errors="replace").strip()[:300]
        except OSError:
            said = ""
    return f"{exc}: {said}" if said else str(exc)


def sent_summary(created: list[Any], updated: list[Any], errors: list[dict[str, Any]]) -> dict[str, str]:
    """The text of an answer with faults: what was sent before them stays there."""
    if not errors:
        return {}
    return {"error": f"+{len(created)} · ~{len(updated)} · " + " · ".join(f"{e['label']}: {e['error']}" for e in errors[:3])}
