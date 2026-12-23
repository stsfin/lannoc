"""Network health score, per-device change history, and map annotations.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import list_full, node_ips, node_ports, now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_hist_lock = threading.Lock()


# ---------------------------------------------------------------------------
# 1. Network Health Score (0 - 100)
# ---------------------------------------------------------------------------
def compute_health_score(
    topo: dict[str, Any],
    sla_data: dict[str, Any] | None = None,
    vlan_audit: dict[str, Any] | None = None,
    expiry_events: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    known = [n for n in nodes if isinstance(n.get("online"), bool)]
    offline = [n for n in known if not n["online"]]
    crit_nodes = [n for n in known if n.get("critical")]
    crit_offline = [n for n in crit_nodes if not n["online"]]

    # Weighted 100-point score. What nobody has measured is left out, and the others make up the 100.
    # - Availability: 40 pts, 30 of them for the critical devices when there are any
    # - WAN / ISP SLA: 25 pts
    # - Security / Exposed Ports audit: 20 pts
    # - SSL / Domain / Warranty expiries: 15 pts
    avail_score = None
    if known:
        gone = len(offline) / len(known)
        avail_score = round(40.0 - (30.0 * len(crit_offline) / len(crit_nodes) + 10.0 * gone if crit_nodes else 40.0 * gone), 1)

    uptime_pct, sla_met = (sla_data or {}).get("uptimePct"), (sla_data or {}).get("slaMet")
    wan_score = None if uptime_pct is None else round(max(0.0, min(25.0, uptime_pct / 4.0 - (0.0 if sla_met else 4.0))), 1)

    high_risk = int((vlan_audit or {}).get("highRiskCount", 0))
    med_risk = int((vlan_audit or {}).get("mediumRiskCount", 0))
    sec_penalty = min(20.0, high_risk * 4.0 + med_risk * 1.0)
    sec_score = round(max(0.0, 20.0 - sec_penalty), 1)

    exp_list = expiry_events or []
    expired_cnt = sum(1 for e in exp_list if e.get("urgency") == "expired")
    crit_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "critical")
    warn_exp_cnt = sum(1 for e in exp_list if e.get("urgency") == "warning")
    exp_penalty = min(15.0, expired_cnt * 6.0 + crit_exp_cnt * 3.0 + warn_exp_cnt * 1.0)
    exp_score = round(max(0.0, 15.0 - exp_penalty), 1)

    parts = [(got, most) for got, most in ((avail_score, 40), (wan_score, 25), (sec_score, 20), (exp_score, 15)) if got is not None]
    if avail_score is None and wan_score is None:  # an empty map has no health
        total_score, grade, status = None, "", "none"
    else:
        total_score = int(round(max(0.0, min(100.0, 100.0 * sum(p[0] for p in parts) / sum(p[1] for p in parts)))))
        grade = "A" if total_score >= 90 else ("B" if total_score >= 78 else ("C" if total_score >= 62 else "D"))
        status = "ok" if total_score >= 80 else ("warn" if total_score >= 60 else "err")

    return {
        "ok": True,
        "score": total_score,
        "grade": grade,
        "status": status,
        "breakdown": {
            "availability": {"score": avail_score, "max": 40, "online": len(known) - len(offline), "total": len(known), "unknown": len(nodes) - len(known), "criticalOffline": len(crit_offline)},
            "wanSla": {"score": wan_score, "max": 25, "uptimePct": uptime_pct, "slaMet": sla_met},
            "security": {"score": sec_score, "max": 20, "highRisk": high_risk, "mediumRisk": med_risk},
            "expiries": {"score": exp_score, "max": 15, "expired": expired_cnt, "critical": crit_exp_cnt, "warning": warn_exp_cnt},
        },
        "computedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------------------
# 2. Per-Device Change History
# ---------------------------------------------------------------------------
def _dev_hist_path(data_dir: Path) -> Path:
    return Path(data_dir) / "device-history.json"


def _load_dev_hist(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    p = _dev_hist_path(data_dir)
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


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


_ann_lock = threading.RLock()
MAX_NOTES = 100


def _ann_file(data_dir: Path) -> Path:
    return data_dir / "annotations.json"


def load_annotations(data_dir: Path) -> list[dict[str, Any]]:
    with _ann_lock:
        fp = _ann_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list):
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return []


def save_annotations(data_dir: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, it in enumerate(items if isinstance(items, list) else []):
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:240]
        if not text:
            continue
        try:
            x, y = (100 if it.get(k) in (None, "") else int(round(float(it[k]))) for k in ("x", "y"))
        except (TypeError, ValueError, OverflowError):
            x, y = 100, 100
        kind = str(it.get("kind") or "note").lower()
        if kind not in ("note", "jack", "warning"):
            kind = "note"
        clean.append({
            "id": str(it.get("id") or f"ann-{int(time.time() * 1000)}-{idx}")[:48],
            "x": x,
            "y": y,
            "text": text,
            "kind": kind,
            "color": str(it.get("color") or "#f59e0b")[:24],
        })
    if len(clean) > MAX_NOTES:
        raise list_full(MAX_NOTES)
    with _ann_lock:
        _write_json(_ann_file(data_dir), clean)
    return clean


def change_annotation(data_dir: Path, put: Any = None, remove: Any = None) -> list[dict[str, Any]]:
    """Adds, changes or removes one note. The others stay as they are, also those somebody else just added."""
    gone = str((put or {}).get("id") if isinstance(put, dict) else remove or "")
    with _ann_lock:
        rows = load_annotations(data_dir)
        at = next((i for i, a in enumerate(rows) if gone and a.get("id") == gone), len(rows))
        rows[at:at + 1] = [put] if isinstance(put, dict) else []
        return save_annotations(data_dir, rows)


# ---------------------------------------------------------------------------
# 4. Port-Change & New-Service Diff Baseline


# ── Routes (/api/v29/annotations: map annotations) ──

def _route_annotations_get(req: Any) -> None:
    req.send(200, {"ok": True, "annotations": load_annotations(req.data_dir)})


def _route_annotations_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    if "put" in body or "remove" in body:
        rows = change_annotation(req.data_dir, body.get("put"), body.get("remove"))
    else:
        rows = save_annotations(req.data_dir, body.get("annotations") or [])
    req.send(200, {"ok": True, "annotations": rows})


def _route_health_score(req: Any) -> None:
    from lannoc_net_audit import compute_isp_sla, compute_vlan_and_nat_audit
    from lannoc_network_tools import expiry_events
    topo = req.topology()
    sla = compute_isp_sla(req.settings(), req.service("history").get_payload(), topo, req.data_dir)
    vlans = compute_vlan_and_nat_audit(topo, (topo.get("meta") or {}).get("router"))
    req.send(200, compute_health_score(topo, sla, vlans, expiry_events(req, topo)))


def _route_device_history(req: Any) -> None:
    req.send(200, get_device_history(req.data_dir, str(req.query("nodeId")).strip(), req.service("history").get_payload()))


ROUTES = [
    ("GET",  "/api/v29/annotations",  _route_annotations_get,   None),
    ("POST", "/api/v29/annotations",  _route_annotations_post,  None),
    ("GET", "/api/v26/health-score", _route_health_score, None),
    ("GET", "/api/v26/device-history", _route_device_history, None),
]
