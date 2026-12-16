#!/usr/bin/env python3
"""LAN NOC v2.6.0 Feature Suite (Python 3.12 stdlib only):
- Network Health Score (0-100) combining critical uptime, WAN SLA, security audit & expiries
- Per-Device Change History (IP, MAC, ports, firmware, online/offline timeline)
- One-Click Config Export / Import Migration Bundle (Docker <-> Windows)
"""

from __future__ import annotations

import datetime
import json
import threading
from pathlib import Path
from typing import Any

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
    total_nodes = len(nodes)
    online_nodes = sum(1 for n in nodes if n.get("online") is not False)
    crit_nodes = [n for n in nodes if n.get("critical")]
    crit_offline = [n for n in crit_nodes if n.get("online") is False]

    # Weighted 100-point score:
    # - Critical & fleet availability: 40 pts
    # - WAN / ISP SLA: 25 pts
    # - Security / Exposed Ports audit: 20 pts
    # - SSL / Domain / Warranty expiries: 15 pts
    avail_score = 40.0
    if crit_nodes:
        avail_score -= min(30.0, (len(crit_offline) / len(crit_nodes)) * 30.0)
    if total_nodes > 0:
        offline_ratio = (total_nodes - online_nodes) / total_nodes
        avail_score -= min(10.0, offline_ratio * 10.0)
    avail_score = max(0.0, round(avail_score, 1))

    uptime_pct = float((sla_data or {}).get("uptimePct", 100.0))
    sla_met = bool((sla_data or {}).get("slaMet", True))
    wan_score = round(max(0.0, min(25.0, (uptime_pct / 100.0) * 25.0 - (0.0 if sla_met else 4.0))), 1)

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

    total_score = int(round(max(0.0, min(100.0, avail_score + wan_score + sec_score + exp_score))))
    grade = "A" if total_score >= 90 else ("B" if total_score >= 78 else ("C" if total_score >= 62 else "D"))
    status = "ok" if total_score >= 80 else ("warn" if total_score >= 60 else "err")

    return {
        "ok": True,
        "score": total_score,
        "grade": grade,
        "status": status,
        "breakdown": {
            "availability": {"score": avail_score, "max": 40, "online": online_nodes, "total": total_nodes, "criticalOffline": len(crit_offline)},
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


def _save_dev_hist(data_dir: Path, store: dict[str, list[dict[str, Any]]]) -> None:
    p = _dev_hist_path(data_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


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
            old_ips = sorted(str(x) for x in (prev.get("ips") or []) if x)
            new_ips = sorted(str(x) for x in (n.get("ips") or []) if x)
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
            old_p = sorted(int(x) for x in (prev.get("ports") or []) if str(x).isdigit())
            new_p = sorted(int(x) for x in (n.get("ports") or []) if str(x).isdigit())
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


def get_device_history(data_dir: Path, node_id: str, history_payload: dict[str, Any] | None = None) -> dict[str, Any]:
    nid = str(node_id or "").strip()
    with _hist_lock:
        store = _load_dev_hist(data_dir)
    entries = list(store.get(nid) or [])

    # Merge matching timeline events from history.json
    events = (history_payload or {}).get("events") if isinstance(history_payload, dict) else []
    for ev in (events or []):
        if isinstance(ev, dict) and str(ev.get("nodeId") or "") == nid:
            entries.append({
                "ts": str(ev.get("ts") or ev.get("time") or ""),
                "field": str(ev.get("kind") or "event"),
                "from": "",
                "to": str(ev.get("message") or ""),
            })

    entries.sort(key=lambda e: str(e.get("ts") or ""), reverse=True)
    return {"ok": True, "nodeId": nid, "entries": entries[:40]}


# ---------------------------------------------------------------------------
# 3. One-Click Config Export / Import Migration Bundle
# ---------------------------------------------------------------------------
SECRET_KEY_TOKENS = ("pass", "password", "secret", "token", "apikey", "api_key", "key", "webhook")


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            kl = str(k).lower()
            if any(tok in kl for tok in SECRET_KEY_TOKENS) and isinstance(v, str) and v:
                out[k] = ""
            else:
                out[k] = _strip_secrets(v)
        return out
    if isinstance(obj, list):
        return [_strip_secrets(x) for x in obj]
    return obj


def export_config_bundle(
    app_version: str,
    topo: dict[str, Any],
    settings: dict[str, Any],
    data_dir: Path,
    include_secrets: bool = False,
) -> dict[str, Any]:
    racks_p = Path(data_dir) / "racks.json"
    wol_p = Path(data_dir) / "wol-automation.json"
    racks = json.loads(racks_p.read_text(encoding="utf-8")) if racks_p.is_file() else None
    wol = json.loads(wol_p.read_text(encoding="utf-8")) if wol_p.is_file() else None
    safe_settings = dict(settings) if include_secrets else _strip_secrets(settings)
    return {
        "ok": True,
        "format": "lan-noc-bundle-v1",
        "version": app_version,
        "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "includesSecrets": bool(include_secrets),
        "topology": topo,
        "settings": safe_settings,
        "racks": racks,
        "wolAutomation": wol,
    }


def validate_and_extract_bundle(bundle: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("Invalid bundle payload")
    topo = bundle.get("topology") if isinstance(bundle.get("topology"), dict) and isinstance(bundle["topology"].get("nodes"), list) else None
    settings = bundle.get("settings") if isinstance(bundle.get("settings"), dict) else None
    racks = bundle.get("racks") if isinstance(bundle.get("racks"), (dict, list)) else None
    wol = bundle.get("wolAutomation") if isinstance(bundle.get("wolAutomation"), dict) else None
    if topo is None and settings is None:
        raise ValueError("Bundle must contain topology and/or settings")
    return topo, settings, racks, wol
