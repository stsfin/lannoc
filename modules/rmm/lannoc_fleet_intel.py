"""RMM session replay, golden device templates, FinOps radar, rack thermal/PDU heatmap, mesh overlay, custom dashboards, alert grouping, and device merge.
Extracted from modules/rmm/lannoc_rmm_features.py.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import html as _html
import html as html_lib
import ipaddress
import json
import math
import re
import secrets
import socket
import sys as _sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"



# LAN NOC Phase 20.16–20.28 Backend Features (v63).
#   Covers:
#     - 20.16 RMM Session Replay & Audit Playback (RD keyframes & PTY transcripts)
#     - 20.17 Golden Device Templates & Config Drift Auto-Remediation
#     - 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar
#     - 20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap
#     - 20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map
#     - 20.21 Custom Drag-and-Drop Dashboard Builder
#     - 20.22 Root-Cause Alert Grouping, Flapping Suppression & On-Call Escalation
#     - 20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication
#     - 20.28 MSP Command Dashboard Expansion (SLA, Contracts, Sparklines, Triage)
# ============================================================================

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json


def _read_data_json(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "data.json", {})
    return raw if isinstance(raw, dict) else {}


def _read_rmm_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        agents = raw.get("agents")
        if isinstance(agents, dict):
            return [dict(v, agent_id=v.get("agent_id") or k) for k, v in agents.items() if isinstance(v, dict)]
        if isinstance(agents, list):
            return [a for a in agents if isinstance(a, dict)]
    return []


# ── 20.16 RMM Session Replay & Audit Playback ──────────────────────────────

def _replays_path(data_dir: Path) -> Path:
    return data_dir / "rmm_session_replays.json"


def record_session_replay_event(
    data_dir: Path,
    session_id: str,
    kind: str = "rd",
    agent_id: str = "",
    operator: str = "Admin",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sid = str(session_id or "").strip() or f"sess_{secrets.token_hex(6)}"
    kind_clean = "pty" if str(kind).lower() == "pty" else "rd"
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    if not isinstance(store, dict):
        store = {"enabled": True, "sessions": {}}
    sessions = store.setdefault("sessions", {})
    if not isinstance(sessions, dict):
        sessions = {}
        store["sessions"] = sessions
    sess = sessions.get(sid)
    if not isinstance(sess, dict):
        sess = {
            "session_id": sid,
            "kind": kind_clean,
            "agent_id": str(agent_id or ""),
            "operator": str(operator or "Admin"),
            "started_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
            "events": [],
        }
    sess["updated_at"] = utc_now_iso()
    if agent_id:
        sess["agent_id"] = str(agent_id)
    ev = {"ts": utc_now_iso(), **(payload if isinstance(payload, dict) else {})}
    # Keep bounded ring buffer (max 40 keyframes/chunks per session)
    events = sess.get("events") if isinstance(sess.get("events"), list) else []
    events.append(ev)
    if len(events) > 40:
        events = events[-40:]
    sess["events"] = events
    sessions[sid] = sess
    # Keep at most 50 newest sessions
    if len(sessions) > 50:
        ordered = sorted(sessions.items(), key=lambda kv: str((kv[1] or {}).get("updated_at", "")))
        for old_k, _ in ordered[:-50]:
            sessions.pop(old_k, None)
    atomic_write_json(_replays_path(data_dir), store)
    return {"ok": True, "session_id": sid, "event_count": len(events)}


def list_session_replays(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    items = []
    for sid, s in (sessions.items() if isinstance(sessions, dict) else []):
        if not isinstance(s, dict):
            continue
        evs = s.get("events") if isinstance(s.get("events"), list) else []
        items.append({
            "session_id": sid,
            "kind": s.get("kind", "rd"),
            "agent_id": s.get("agent_id", ""),
            "operator": s.get("operator", "Admin"),
            "started_at": s.get("started_at", ""),
            "updated_at": s.get("updated_at", ""),
            "event_count": len(evs),
        })
    items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return {"ok": True, "enabled": bool(store.get("enabled", True)) if isinstance(store, dict) else True, "sessions": items}


def get_session_replay(data_dir: Path, session_id: str) -> dict[str, Any]:
    store = load_json_file(_replays_path(data_dir), {"enabled": True, "sessions": {}})
    sessions = store.get("sessions", {}) if isinstance(store, dict) else {}
    sess = sessions.get(str(session_id or "").strip()) if isinstance(sessions, dict) else None
    if not isinstance(sess, dict):
        return {"ok": False, "error": "Session replay not found"}
    return {"ok": True, "session": sess}


# ── 20.17 Golden Device Templates & Config Drift Auto-Remediation ──────────

def _golden_path(data_dir: Path) -> Path:
    return data_dir / "golden_templates.json"


def list_golden_templates(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = raw.get("templates", []) if isinstance(raw, dict) else []
    return {"ok": True, "templates": [t for t in tpls if isinstance(t, dict)]}


def save_golden_template(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid template payload"}
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Template name is required"}
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict)]
    tid = str(payload.get("id") or "").strip() or f"gtpl_{secrets.token_hex(4)}"
    tpl = {
        "id": tid,
        "name": name,
        "scope": str(payload.get("scope") or "all").strip(),
        "customer_id": str(payload.get("customer_id") or "").strip(),
        "desired": {
            "required_services": [str(x).strip() for x in (payload.get("required_services") or []) if str(x).strip()],
            "dns_servers": [str(x).strip() for x in (payload.get("dns_servers") or []) if str(x).strip()],
            "usb_storage_blocked": bool(payload.get("usb_storage_blocked", False)),
            "bitlocker_required": bool(payload.get("bitlocker_required", False)),
            "max_pending_updates": max(0, int(payload.get("max_pending_updates") or 5)),
            "vlan_id": str(payload.get("vlan_id") or "").strip(),
        },
        "updated_at": utc_now_iso(),
    }
    replaced = False
    for i, existing in enumerate(tpls):
        if existing.get("id") == tid:
            tpls[i] = tpl
            replaced = True
            break
    if not replaced:
        tpls.append(tpl)
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "template": tpl}


def delete_golden_template(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    store = load_json_file(_golden_path(data_dir), {"templates": []})
    tpls = [t for t in (store.get("templates", []) if isinstance(store, dict) else []) if isinstance(t, dict) and t.get("id") != tpl_id]
    atomic_write_json(_golden_path(data_dir), {"templates": tpls})
    return {"ok": True, "deleted": tpl_id}


def evaluate_golden_drift(data_dir: Path, tpl_id: str) -> dict[str, Any]:
    tpls = list_golden_templates(data_dir)["templates"]
    tpl = next((t for t in tpls if t.get("id") == tpl_id), None)
    if not tpl:
        return {"ok": False, "error": "Golden template not found"}
    desired = tpl.get("desired") or {}
    agents = _read_rmm_agents(data_dir)
    results = []
    compliant = 0
    for a in agents:
        if tpl.get("customer_id") and a.get("customer_id") != tpl.get("customer_id"):
            continue
        drifts = []
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        if desired.get("bitlocker_required"):
            enc = str(tel.get("encryption_status") or a.get("encryption_status") or "").lower()
            if enc not in ("encrypted", "on", "enabled", "active", "protected"):
                drifts.append({"field": "encryption", "expected": "encrypted", "actual": enc or "unknown"})
        max_upd = int(desired.get("max_pending_updates", 5))
        pend = len(a.get("pending_updates") or []) if isinstance(a.get("pending_updates"), list) else int(tel.get("pending_updates") or 0)
        if pend > max_upd:
            drifts.append({"field": "pending_updates", "expected": f"<= {max_upd}", "actual": pend})
        if desired.get("usb_storage_blocked"):
            usb_pol = a.get("usb_policy") if isinstance(a.get("usb_policy"), dict) else {}
            if not usb_pol.get("block_storage"):
                drifts.append({"field": "usb_storage_blocked", "expected": True, "actual": False})
        req_svcs = desired.get("required_services") or []
        if req_svcs:
            svcs = tel.get("services") if isinstance(tel.get("services"), list) else []
            running = {str(s.get("name") or s).lower() for s in svcs if isinstance(s, str) or (isinstance(s, dict) and str(s.get("status", "")).lower() in ("running", "active"))}
            for rs in req_svcs:
                if rs.lower() not in running:
                    drifts.append({"field": f"service:{rs}", "expected": "running", "actual": "stopped/missing"})
        if not drifts:
            compliant += 1
        results.append({
            "agent_id": a.get("agent_id", ""),
            "hostname": a.get("hostname") or a.get("name") or a.get("agent_id", ""),
            "compliant": len(drifts) == 0,
            "drifts": drifts,
        })
    total = len(results)
    return {
        "ok": True,
        "template_id": tpl_id,
        "template_name": tpl.get("name", ""),
        "total_checked": total,
        "compliant_count": compliant,
        "compliance_pct": round((compliant / total) * 100, 1) if total else 100.0,
        "results": results,
    }


def remediate_golden_drift(data_dir: Path, tpl_id: str, agent_ids: list[str] | None = None) -> dict[str, Any]:
    ev = evaluate_golden_drift(data_dir, tpl_id)
    if not ev.get("ok"):
        return ev
    target_set = {str(x) for x in (agent_ids or []) if str(x).strip()}
    queued = []
    for r in ev.get("results", []):
        if r.get("compliant"):
            continue
        aid = r.get("agent_id", "")
        if target_set and aid not in target_set:
            continue
        queued.append({"agent_id": aid, "hostname": r.get("hostname"), "actions": [d["field"] for d in r.get("drifts", [])], "queued_at": utc_now_iso()})
    return {"ok": True, "template_id": tpl_id, "queued_count": len(queued), "queued": queued}


# ── 20.18 Cloud & Proxmox Idle VM / Container FinOps Radar ─────────────────

def scan_finops_idle_resources(data_dir: Path, cpu_threshold_pct: float = 2.0, idle_days: int = 14) -> dict[str, Any]:
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    agents = _read_rmm_agents(data_dir)
    findings = []
    seen_ids: set[str] = set()

    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or n.get("category") or "").lower()
        name = str(n.get("label") or n.get("name") or n.get("ip") or n.get("id") or "VM")
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_vm = any(k in ntype for k in ("vm", "container", "lxc", "docker", "proxmox", "cloud", "aws", "azure", "gcp"))
        if not is_vm and not meta.get("proxmox_vmid") and not meta.get("cloud_provider"):
            continue
        cpu = meta.get("cpu_avg_14d", meta.get("cpu_pct"))
        status = str(n.get("status") or meta.get("vm_status") or "").lower()
        orphaned_gb = float(meta.get("orphaned_disk_gb") or 0)
        reason = ""
        est_monthly_eur = 0.0
        if status in ("stopped", "exited", "halted", "offline"):
            reason = f"Stopped VM/container still reserving storage ({meta.get('disk_gb', 40)} GB)"
            est_monthly_eur = round(max(4.0, float(meta.get("disk_gb") or 40) * 0.12), 2)
        elif cpu is not None and float(cpu) < float(cpu_threshold_pct):
            reason = f"Idle compute ({float(cpu):.1f}% avg CPU < {cpu_threshold_pct}% over {idle_days}d)"
            est_monthly_eur = round(max(8.0, float(meta.get("vcpus") or 2) * 7.5 + float(meta.get("ram_gb") or 4) * 2.0), 2)
        elif orphaned_gb > 0:
            reason = f"Orphaned unattached disk ({orphaned_gb:.0f} GB)"
            est_monthly_eur = round(orphaned_gb * 0.10, 2)
        if reason:
            nid = str(n.get("id") or name)
            seen_ids.add(nid)
            findings.append({
                "id": nid,
                "name": name,
                "provider": str(meta.get("cloud_provider") or ("Proxmox" if meta.get("proxmox_vmid") or "proxmox" in ntype else "Docker/VM")),
                "reason": reason,
                "est_monthly_eur": est_monthly_eur,
                "recommendation": "Rightsize or archive snapshot and reclaim resources",
            })

    for a in agents:
        aid = str(a.get("agent_id") or "")
        if not aid or aid in seen_ids:
            continue
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        cpu = tel.get("cpu_pct")
        if cpu is not None and float(cpu) < float(cpu_threshold_pct) and str(a.get("device_role") or "").lower() == "server":
            findings.append({
                "id": aid,
                "name": str(a.get("hostname") or aid),
                "provider": "RMM Server",
                "reason": f"Low CPU utilization ({float(cpu):.1f}% < {cpu_threshold_pct}%)",
                "est_monthly_eur": 12.0,
                "recommendation": "Consolidate workload or schedule off-hours Green Energy sleep",
            })

    total_savings = round(sum(f["est_monthly_eur"] for f in findings), 2)
    return {
        "ok": True,
        "cpu_threshold_pct": float(cpu_threshold_pct),
        "idle_days": int(idle_days),
        "finding_count": len(findings),
        "est_monthly_savings_eur": total_savings,
        "est_annual_savings_eur": round(total_savings * 12, 2),
        "findings": findings,
    }


# ── 20.19 Interactive Rack Thermal & PDU Power-Budget Heatmap ──────────────

def compute_rack_thermal_power(data_dir: Path, rack_id: str = "", voltage: float = 230.0, circuit_amps: float = 16.0) -> dict[str, Any]:
    """Power and heat per rack, from the racks drawn in the Rack Elevation Designer (rack_cabinets.json).

    Watts are the values set per mounted device (or synced from Home Assistant). Heat is the physical
    conversion of those watts (1 W = 3.412 BTU/h). Temperatures are shown only when a device linked to a map
    node has a measured value in its metadata; nothing is estimated.
    """
    from lannoc_core_features import load_rack_cabinets

    topo = load_json_file(data_dir / "topology.json", {})
    nodes = topo.get("nodes") if isinstance(topo, dict) and isinstance(topo.get("nodes"), list) else []
    node_by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict) and n.get("id")}

    def measured(node: dict[str, Any] | None, *keys: str) -> float | None:
        meta = (node or {}).get("meta") if isinstance((node or {}).get("meta"), dict) else {}
        for k in keys:
            try:
                v = float(meta.get(k))
            except (TypeError, ValueError):
                continue
            if -20.0 < v < 120.0:
                return v
        return None

    racks_out = []
    for cab in load_rack_cabinets(data_dir):
        if not isinstance(cab, dict):
            continue
        rid = str(cab.get("id") or "")
        if rack_id and rid != rack_id:
            continue
        rk_v = float(cab.get("voltage") or voltage or 230.0)
        rk_a = float(cab.get("circuitAmps") or cab.get("circuit_amps") or circuit_amps or 16.0)
        budget_w = round(rk_v * rk_a, 1)
        slots, total_w, feed_w = [], 0.0, {"pdu-a": 0.0, "pdu-b": 0.0}
        temps: list[float] = []
        for sl in cab.get("slots") or []:
            if not isinstance(sl, dict):
                continue
            w = max(0.0, float(sl.get("watts") or 0))
            total_w += w
            dual = bool(sl.get("dualPsu"))
            psu_a = str(sl.get("psuA") or "pdu-a").lower()
            psu_b = str(sl.get("psuB") or ("pdu-b" if dual else "none")).lower()
            if dual and psu_a != psu_b and psu_b in feed_w:
                feed_w[psu_a if psu_a in feed_w else "pdu-a"] += w / 2
                feed_w[psu_b] += w / 2
            else:
                feed_w["pdu-b" if psu_a == "pdu-b" else "pdu-a"] += w
            node = node_by_id.get(str(sl.get("nodeId") or ""))
            inlet = measured(node, "inlet_temp_c", "temp_c")
            exhaust = measured(node, "exhaust_temp_c")
            for v in (inlet, exhaust):
                if v is not None:
                    temps.append(v)
            hot = max([v for v in (inlet, exhaust) if v is not None], default=None)
            slots.append({
                "slot_id": str(sl.get("id") or ""),
                "node_id": str(sl.get("nodeId") or ""),
                "label": str(sl.get("label") or (node or {}).get("label") or "Device"),
                "u": int(sl.get("startU") or 1),
                "height_u": int(sl.get("heightU") or 1),
                "side": str(sl.get("side") or "front"),
                "watts": round(w, 1),
                "amps": round(w / rk_v, 2) if rk_v else 0.0,
                "btu_h": round(w * 3.412),
                "inlet_c": inlet,
                "exhaust_c": exhaust,
                "thermal_state": None if hot is None else ("critical" if hot >= 48 else ("warn" if hot >= 38 else "ok")),
            })
        load_pct = round((total_w / budget_w) * 100, 1) if budget_w > 0 else 0.0
        feed_pct = {k: round((v / budget_w) * 100, 1) if budget_w else 0.0 for k, v in feed_w.items()}
        worst = max(load_pct, *feed_pct.values())
        racks_out.append({
            "rack_id": rid,
            "name": str(cab.get("name") or rid),
            "voltage": rk_v,
            "circuit_amps": rk_a,
            "budget_watts": budget_w,
            "total_watts": round(total_w, 1),
            "total_amps": round(total_w / rk_v, 2) if rk_v else 0.0,
            "load_pct": load_pct,
            # Each PDU is assumed to be on its own circuit of the same size.
            "feeds": {k: {"watts": round(v, 1), "amps": round(v / rk_v, 2) if rk_v else 0.0, "load_pct": feed_pct[k]} for k, v in feed_w.items()},
            "overload_status": "critical" if worst >= 95 else ("warn" if worst >= 80 else "ok"),
            "heat_btu_h": round(total_w * 3.412),
            "max_temp_c": round(max(temps), 1) if temps else None,
            "temp_sensors": len(temps),
            "slots": slots,
        })
    return {"ok": True, "racks": racks_out}


# ── 20.20 Zero-Trust WireGuard & Tailscale Mesh Overlay Map ────────────────

def _mesh_path(data_dir: Path) -> Path:
    return data_dir / "mesh_overlay.json"


def get_mesh_overlay(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    manual_peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    discovered = []
    ts_net = ipaddress.ip_network("100.64.0.0/10")
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ip_str = str(n.get("ip") or "").strip()
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_ts = False
        try:
            if ip_str and ipaddress.ip_address(ip_str) in ts_net:
                is_ts = True
        except ValueError:
            pass
        if is_ts or meta.get("tailscale_ip") or meta.get("wireguard_pubkey"):
            discovered.append({
                "id": f"auto_{n.get('id')}",
                "node_id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("name") or ip_str),
                "mesh_type": "tailscale" if (is_ts or meta.get("tailscale_ip")) else "wireguard",
                "mesh_ip": str(meta.get("tailscale_ip") or meta.get("wireguard_ip") or ip_str),
                "endpoint": str(meta.get("wireguard_endpoint") or ""),
                "status": str(n.get("status") or "online"),
                "auto": True,
            })
    all_peers = manual_peers + discovered
    tunnels = []
    if len(all_peers) >= 2:
        hub = all_peers[0]
        for p in all_peers[1:]:
            tunnels.append({
                "from": hub.get("node_id") or hub.get("id"),
                "to": p.get("node_id") or p.get("id"),
                "mesh_type": p.get("mesh_type", "wireguard"),
                "encrypted": True,
            })
    return {"ok": True, "peers": all_peers, "tunnels": tunnels, "peer_count": len(all_peers)}


def save_mesh_peer(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid peer payload"}
    label = str(payload.get("label") or "").strip()
    mesh_ip = str(payload.get("mesh_ip") or "").strip()
    if not label or not mesh_ip:
        return {"ok": False, "error": "label and mesh_ip are required"}
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict)]
    pid = str(payload.get("id") or "").strip() or f"mesh_{secrets.token_hex(4)}"
    peer = {
        "id": pid,
        "node_id": str(payload.get("node_id") or "").strip(),
        "label": label,
        "mesh_type": "tailscale" if str(payload.get("mesh_type") or "").lower() == "tailscale" else "wireguard",
        "mesh_ip": mesh_ip,
        "endpoint": str(payload.get("endpoint") or "").strip(),
        "public_key": str(payload.get("public_key") or "").strip(),
        "status": "online",
        "updated_at": utc_now_iso(),
    }
    peers = [p for p in peers if p.get("id") != pid]
    peers.append(peer)
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "peer": peer}


def delete_mesh_peer(data_dir: Path, peer_id: str) -> dict[str, Any]:
    store = load_json_file(_mesh_path(data_dir), {"peers": []})
    peers = [p for p in (store.get("peers", []) if isinstance(store, dict) else []) if isinstance(p, dict) and p.get("id") != peer_id]
    atomic_write_json(_mesh_path(data_dir), {"peers": peers})
    return {"ok": True, "deleted": peer_id}


# ── 20.21 Custom Drag-and-Drop Dashboard Builder ───────────────────────────

def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


DEFAULT_WIDGET_CATALOG = [
    {"type": "kpi_uptime", "title": "Fleet Uptime & Online KPI", "size": "sm"},
    {"type": "rmm_patch_ring", "title": "RMM Patch Compliance Ring", "size": "sm"},
    {"type": "open_tickets", "title": "Open Tickets & SLA Queue", "size": "md"},
    {"type": "top_talkers", "title": "NetFlow Top Bandwidth Talkers", "size": "md"},
    {"type": "warranty_expiry", "title": "Expiring Hardware Warranties", "size": "sm"},
    {"type": "finops_savings", "title": "FinOps Idle VM Savings Radar", "size": "sm"},
    {"type": "sparkline_latency", "title": "WAN Latency & Bufferbloat", "size": "md"},
    {"type": "alert_feed", "title": "Root-Cause Correlated Alerts", "size": "md"},
]


def list_custom_dashboards(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    return {"ok": True, "catalog": DEFAULT_WIDGET_CATALOG, "dashboards": items}


def save_custom_dashboard(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid dashboard payload"}
    name = str(payload.get("name") or "Custom NOC Dashboard").strip()
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict)]
    did = str(payload.get("id") or "").strip() or f"dash_{secrets.token_hex(4)}"
    widgets = payload.get("widgets") if isinstance(payload.get("widgets"), list) else DEFAULT_WIDGET_CATALOG[:4]
    dash = {
        "id": did,
        "name": name,
        "shareable": bool(payload.get("shareable", True)),
        "widgets": widgets[:16],
        "updated_at": utc_now_iso(),
    }
    items = [d for d in items if d.get("id") != did]
    items.append(dash)
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
    return {"ok": True, "dashboard": dash}


def delete_custom_dashboard(data_dir: Path, dash_id: str) -> dict[str, Any]:
    store = load_json_file(_dashboards_path(data_dir), {"dashboards": []})
    items = [d for d in (store.get("dashboards", []) if isinstance(store, dict) else []) if isinstance(d, dict) and d.get("id") != dash_id]
    atomic_write_json(_dashboards_path(data_dir), {"dashboards": items})
    return {"ok": True, "deleted": dash_id}


# ── 20.22 Root-Cause Alert Grouping, Flapping Suppression & Escalation ─────

def _corr_path(data_dir: Path) -> Path:
    return data_dir / "alert_correlation.json"


def get_alert_correlation_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_corr_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", True)),
            "flapping_threshold": int(cfg.get("flapping_threshold", 4)),
            "flapping_window_min": int(cfg.get("flapping_window_min", 15)),
            "escalation_chain": cfg.get("escalation_chain") or [
                {"tier": 1, "delay_min": 0, "channel": "Slack / ntfy"},
                {"tier": 2, "delay_min": 15, "channel": "Email / Teams"},
                {"tier": 3, "delay_min": 30, "channel": "On-Call Webhook"},
            ],
        },
    }


def save_alert_correlation_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid config"}
    cfg = {
        "enabled": bool(payload.get("enabled", True)),
        "flapping_threshold": max(2, int(payload.get("flapping_threshold") or 4)),
        "flapping_window_min": max(1, int(payload.get("flapping_window_min") or 15)),
        "escalation_chain": payload.get("escalation_chain") if isinstance(payload.get("escalation_chain"), list) else get_alert_correlation_config(data_dir)["config"]["escalation_chain"],
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_corr_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def evaluate_alert_correlation(data_dir: Path, alerts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    cfg = get_alert_correlation_config(data_dir)["config"]
    data = _read_data_json(data_dir)
    nodes = {str(n.get("id")): n for n in (data.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    # Build parent map from links and parentId
    parent_of: dict[str, str] = {}
    for nid, n in nodes.items():
        if n.get("parentId"):
            parent_of[nid] = str(n.get("parentId"))
    for lk in (data.get("links") or []):
        if not isinstance(lk, dict):
            continue
        src = str(lk.get("from") or lk.get("source") or "")
        dst = str(lk.get("to") or lk.get("target") or "")
        if src and dst and dst not in parent_of:
            parent_of[dst] = src

    raw_alerts = alerts if isinstance(alerts, list) else []
    if not raw_alerts:
        # Derive active offline alerts from topology nodes
        for nid, n in nodes.items():
            if str(n.get("status") or "").lower() == "offline":
                raw_alerts.append({"node_id": nid, "label": n.get("label") or nid, "severity": "critical", "transitions": int((n.get("meta") or {}).get("state_flaps") or 1)})

    alert_node_ids = {str(a.get("node_id") or "") for a in raw_alerts if a.get("node_id")}
    root_groups: dict[str, dict[str, Any]] = {}
    flapping_suppressed = []
    standalone = []
    flap_lim = int(cfg["flapping_threshold"])

    for a in raw_alerts:
        nid = str(a.get("node_id") or "")
        transitions = int(a.get("transitions") or 0)
        if transitions >= flap_lim:
            flapping_suppressed.append({**a, "suppressed_reason": f"Flapping ({transitions} transitions >= {flap_lim})"})
            continue
        # Walk up ancestors to find highest alerting parent
        cur = nid
        root = nid
        visited = {cur}
        while cur in parent_of and parent_of[cur] not in visited:
            p = parent_of[cur]
            visited.add(p)
            if p in alert_node_ids:
                root = p
            cur = p
        if root and root != nid:
            grp = root_groups.setdefault(root, {
                "root_node_id": root,
                "root_label": str((nodes.get(root) or {}).get("label") or root),
                "muted_downstream": [],
            })
            grp["muted_downstream"].append({"node_id": nid, "label": str(a.get("label") or nid)})
        else:
            standalone.append(a)

    muted_total = sum(len(g["muted_downstream"]) for g in root_groups.values())
    return {
        "ok": True,
        "input_alert_count": len(raw_alerts),
        "root_alert_count": len(standalone),
        "muted_downstream_count": muted_total,
        "flapping_suppressed_count": len(flapping_suppressed),
        "groups": list(root_groups.values()),
        "flapping_suppressed": flapping_suppressed,
        "root_alerts": standalone,
        "escalation_chain": cfg["escalation_chain"],
    }


# ── 20.25 Manual RMM Endpoint & Topology Device Merge / Deduplication ──────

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


