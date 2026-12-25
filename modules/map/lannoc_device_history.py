"""What changed on each device (/api/v26/device-history): name, addresses, ports and place."""
from __future__ import annotations

import datetime
import threading
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, node_ports, read_json as _read_json, write_json as _write_json

_hist_lock = threading.Lock()


def _dev_hist_path(data_dir: Path) -> Path:
    return Path(data_dir) / "device-history.json"


def _load_dev_hist(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    return _read_json(_dev_hist_path(data_dir), {}, dict)


def address_changes(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """The address changes of every device, oldest first: {device id: [{ts, from, to}]}."""
    with _hist_lock:
        store = _load_dev_hist(data_dir)
    return {nid: [e for e in rows if isinstance(e, dict) and e.get("field") == "ip"] for nid, rows in store.items() if isinstance(rows, list)}


def _save_dev_hist(data_dir: Path, store: dict[str, list[dict[str, Any]]]) -> None:
    _write_json(_dev_hist_path(data_dir), store)


def record_topology_changes(data_dir: Path, old_topo: dict[str, Any], new_topo: dict[str, Any]) -> int:
    """Compare old vs new topology snapshots and record per-device IP/MAC/port/firmware/status changes."""
    old_by_id = {str(n.get("id")): n for n in (old_topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    new_nodes = [n for n in (new_topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    added = 0

    with _hist_lock:
        store = _load_dev_hist(data_dir)
        for n in new_nodes:
            nid = str(n["id"])
            prev = old_by_id.get(nid)
            if not prev:
                continue
            changes: list[dict[str, Any]] = []
            # IP change
            old_ips = sorted(node_ips(prev))
            new_ips = sorted(node_ips(n))
            if old_ips != new_ips:
                changes.append({"ts": ts, "field": "ip", "from": ", ".join(old_ips) or "—", "to": ", ".join(new_ips) or "—"})
            # MAC change
            old_mac = str(prev.get("mac") or "").upper()
            new_mac = str(n.get("mac") or "").upper()
            if old_mac and new_mac and old_mac != new_mac:
                changes.append({"ts": ts, "field": "mac", "from": old_mac, "to": new_mac})
            # Online state change
            if isinstance(prev.get("online"), bool) and isinstance(n.get("online"), bool) and prev["online"] != n["online"]:
                changes.append({"ts": ts, "field": "status", "from": "online" if prev["online"] else "offline", "to": "online" if n["online"] else "offline"})
            # Ports change
            old_p, new_p = node_ports(prev), node_ports(n)
            if old_p != new_p and (len(new_p) > len(old_p) or (old_p and new_p)):
                added_p = [str(p) for p in new_p if p not in old_p]
                removed_p = [str(p) for p in old_p if p not in new_p]
                if added_p or removed_p:
                    changes.append({
                        "ts": ts,
                        "field": "ports",
                        "from": (f"-{','.join(removed_p)}" if removed_p else "—"),
                        "to": (f"+{','.join(added_p)}" if added_p else "—"),
                    })
            # Firmware change
            old_fw = str(prev.get("firmware") or "").strip()
            new_fw = str(n.get("firmware") or "").strip()
            if old_fw != new_fw and (old_fw or new_fw):
                changes.append({"ts": ts, "field": "firmware", "from": old_fw or "—", "to": new_fw or "—"})

            if changes:
                arr = store.get(nid) if isinstance(store.get(nid), list) else []
                arr.extend(changes)
                store[nid] = arr[-60:]
                added += len(changes)
        if added:
            _save_dev_hist(data_dir, store)
    return added


def _epoch(ts: Any) -> float:
    """The scans write local times with an offset, other parts UTC with a Z: as text they do not sort."""
    try:
        return datetime.datetime.fromisoformat(str(ts or "").replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def get_device_history(data_dir: Path, node_id: str, history_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    with _hist_lock:
        store = _load_dev_hist(data_dir)
    entries = [e for e in (store.get(nid) or []) if isinstance(e, dict)]
    turned = [(str(e.get("to")), _epoch(e.get("ts"))) for e in entries if e.get("field") == "status"]

    # Merge matching timeline events from history.json
    events = (history_payload or {}).get("events") if isinstance(history_payload, dict) else []
    for ev in (events or []):
        if not isinstance(ev, dict) or str(ev.get("nodeId") or "") != nid:
            continue
        kind, ts = str(ev.get("kind") or "event"), str(ev.get("ts") or ev.get("time") or "")
        if any(state == kind and abs(at - _epoch(ts)) <= 120 for state, at in turned):
            continue  # the same scan already wrote the change of state down
        entries.append({"ts": ts, "field": kind, "from": "", "to": str(ev.get("detail") or ev.get("label") or ev.get("message") or "")})

    entries.sort(key=lambda e: _epoch(e.get("ts")), reverse=True)
    return {"ok": True, "nodeId": nid, "entries": entries[:40]}


def _route_device_history(req: Any) -> None:
    req.send(200, get_device_history(req.data_dir, str(req.query("nodeId")).strip(), req.service("history").get_payload()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v26/device-history", _route_device_history, None),
]
