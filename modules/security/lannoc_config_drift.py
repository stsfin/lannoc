"""Config drift: compares routers, firewalls, switches and access points with the state an administrator approved.

Compared are the saved configuration (the newest snapshot from Config backup), the firmware, the addresses, the VLAN and
the port forwards. Open ports are not: a scan sees them come and go.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, Callable

import lannoc_config_backup
import lannoc_maintenance
from lannoc_automation import add_page_alert
from lannoc_common import first_node_ip, node_ips, now_iso

_WATCHED = ("router", "firewall", "switch", "ap", "modem", "infra")
_EVERY_SECONDS = 15 * 60
_last_run = 0.0
# Lines that a device writes anew into every export: the time of the export or of the last change.
_NOT_CONFIG = re.compile(r"^\s*([#!;].*\d{1,2}:\d{2}|ntp clock-period\b|Current configuration\s*:)", re.I)


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def _saved_config(data_dir: Path, node_id: str) -> str | None:
    newest = lannoc_config_backup.list_snapshots(data_dir, node_id)[:1]
    text = lannoc_config_backup.read_snapshot(data_dir, node_id, newest[0]["id"]) if newest else None
    return None if text is None else _digest([ln.rstrip() for ln in text.splitlines() if not _NOT_CONFIG.match(ln)])


def _state_now(topology: dict[str, Any], data_dir: Path) -> dict[str, dict[str, Any]]:
    """Per watched device its parts; None for a part that is not known."""
    out = {}
    for n in topology.get("nodes") or []:
        nid = str(n.get("id") or "") if isinstance(n, dict) else ""
        if not nid or str(n.get("category") or "").lower() not in _WATCHED:
            continue
        parts = {
            "config": _saved_config(data_dir, nid),
            "firmware": str(n.get("firmware") or (n.get("aimesh") or {}).get("fwver") or "") or None,
            "address": sorted(node_ips(n)) or None,
            "vlan": n.get("vlan") or None,
            "forwards": _digest(n["portForwards"]) if isinstance(n.get("portForwards"), list) else None,
        }
        out[nid] = {"id": nid, "label": str(n.get("label") or nid), "category": str(n.get("category")).lower(), "parts": parts,
                    "ip": first_node_ip(n), "room": str(n.get("room") or "")}
    return out


def _baseline(saved: dict[str, Any]) -> dict[str, Any]:
    """The approved state. Entries of older versions have no parts and compared open ports too: those start over."""
    base = saved.get("v44ConfigBaseline")
    return {k: v for k, v in base.items() if isinstance(v, dict) and isinstance(v.get("parts"), dict)} if isinstance(base, dict) else {}


def get_config_drift_status(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    base, items = _baseline(saved), []
    for nid, cur in _state_now(topology, Path(data_dir)).items():
        old = (base.get(nid) or {}).get("parts")
        # A part that is known only now is not a change.
        changed = [k for k, v in cur["parts"].items() if old and v is not None and old.get(k) is not None and old[k] != v]
        quiet = bool(changed) and lannoc_maintenance.active_window_for_device(
            Path(data_dir), ip=cur["ip"], node_id=nid, label=cur["label"], room=cur["room"]) is not None
        items.append({"id": nid, "label": cur["label"], "category": cur["category"], "changed": changed, "suppressed": quiet,
                      "hasConfig": cur["parts"]["config"] is not None,
                      "status": "drifted" if changed else "clean" if old else "new" if base else "baseline_pending"})
    items.sort(key=lambda x: (x["status"] != "drifted", x["label"].lower()))
    log = saved.get("v44DriftLog")
    return {"ok": True, "initialized": bool(base), "trackedCount": len(items), "items": items,
            "driftedCount": sum(1 for x in items if x["changed"]), "history": log[:20] if isinstance(log, list) else []}


def approve_config_baseline(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    saved["v44ConfigBaseline"] = {nid: {"parts": cur["parts"], "approvedAt": now_iso()} for nid, cur in _state_now(topology, Path(data_dir)).items()}
    saved.pop("v44DriftTold", None)
    return get_config_drift_status(saved, topology, data_dir)


def run_config_drift_check(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Logs a change once and alerts about it once. During a maintenance window it only logs; the alert follows if the
    change is still there afterwards."""
    base = _baseline(saved)
    if not base:
        return approve_config_baseline(saved, topology, data_dir)
    now = _state_now(topology, Path(data_dir))
    res = get_config_drift_status(saved, topology, data_dir)
    told = dict(saved.get("v44DriftTold") or {}) if isinstance(saved.get("v44DriftTold"), dict) else {}
    log = list(saved.get("v44DriftLog") or []) if isinstance(saved.get("v44DriftLog"), list) else []
    for it in res["items"]:
        nid, before = it["id"], told.pop(it["id"], {})
        if nid in base:  # what was not known at the approval is compared from now on
            missing = {k: v for k, v in now[nid]["parts"].items() if v is not None and base[nid]["parts"].get(k) is None}
            if missing:
                base[nid] = {**base[nid], "parts": {**base[nid]["parts"], **missing}}
        if not it["changed"]:
            continue
        change = _digest({k: now[nid]["parts"][k] for k in it["changed"]})
        alerted = before.get("change") == change and before.get("alerted")
        if before.get("change") != change:
            log.insert(0, {"ts": now_iso(), "nodeId": nid, "label": it["label"], "changed": it["changed"], "suppressed": it["suppressed"]})
        if not alerted and not it["suppressed"]:
            add_page_alert(saved, "config_drift", it["label"])
            alerted = True
        told[nid] = {"change": change, "alerted": bool(alerted)}
    drifted = {it["id"] for it in res["items"] if it["changed"]}
    saved["v44ConfigBaseline"] = base
    saved["v44DriftTold"] = {k: v for k, v in told.items() if k in drifted}
    saved["v44DriftLog"] = log[:40]
    return {**res, "history": log[:20]}


def check_if_due(data_dir: Path, read_settings: Callable[[], dict[str, Any]], update_settings: Callable[[Any], Any],
                 load_topology: Callable[[], dict[str, Any]]) -> None:
    """Called by the background monitor. Does nothing until an administrator has approved a state."""
    global _last_run
    if time.monotonic() - _last_run < _EVERY_SECONDS and _last_run:
        return
    _last_run = time.monotonic()
    keys = ("v44ConfigBaseline", "v44DriftTold", "v44DriftLog")
    saved = read_settings()
    if not _baseline(saved):
        return
    topo, trial = load_topology(), json.loads(json.dumps(saved))
    run_config_drift_check(trial, topo, data_dir)
    if any((trial.get(k) or None) != (saved.get(k) or None) for k in keys):
        update_settings(lambda cur: run_config_drift_check(cur, topo, data_dir))


# ── Routes (/api/v44/config-drift: status, check, approve) ──

def _route_get(req: Any) -> None:
    req.send(200, get_config_drift_status(req.settings(), req.topology(), req.data_dir))


def _route_check(req: Any) -> None:
    topo = req.topology()
    req.send(200, req.update_settings(lambda cur: run_config_drift_check(cur, topo, req.data_dir)))


def _route_approve(req: Any) -> None:
    topo = req.topology()
    req.send(200, req.update_settings(lambda cur: approve_config_baseline(cur, topo, req.data_dir)))


ROUTES = [
    ("GET",  "/api/v44/config-drift",          _route_get,      None),
    ("POST", "/api/v44/config-drift/check",    _route_check,    None),
    ("POST", "/api/v44/config-drift/approve",  _route_approve,  None),
]
