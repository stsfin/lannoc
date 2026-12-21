"""MSP command dashboard expansion, HA data sync, LAN honeypot sensors, war-room post-mortem export, and RMM AI script assistant.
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

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_fleet_intel import _read_data_json, _read_rmm_agents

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



# ── 20.28 MSP Command Dashboard Expansion ──────────────────────────────────

def _contracts_path(data_dir: Path) -> Path:
    return data_dir / "msp_contracts.json"


def save_msp_customer_contract(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid contract payload"}
    cid = str(payload.get("customer_id") or "").strip()
    if not cid:
        return {"ok": False, "error": "customer_id is required"}
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    rec = {
        "customer_id": cid,
        "sla_target_pct": round(min(100.0, max(90.0, float(payload.get("sla_target_pct") or 99.9))), 2),
        "renewal_date": str(payload.get("renewal_date") or "").strip(),
        "server_rate_override": payload.get("server_rate_override"),
        "workstation_rate_override": payload.get("workstation_rate_override"),
        "updated_at": utc_now_iso(),
    }
    cmap[cid] = rec
    atomic_write_json(_contracts_path(data_dir), {"contracts": cmap})
    return {"ok": True, "contract": rec}


def get_msp_expanded_summary(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_contracts_path(data_dir), {"contracts": {}})
    cmap = store.get("contracts") if isinstance(store, dict) and isinstance(store.get("contracts"), dict) else {}
    agents = _read_rmm_agents(data_dir)
    tickets_raw = load_json_file(data_dir / "tickets.json", [])
    tickets = tickets_raw if isinstance(tickets_raw, list) else (tickets_raw.get("tickets", []) if isinstance(tickets_raw, dict) else [])
    open_tickets = [t for t in tickets if isinstance(t, dict) and str(t.get("status") or "open").lower() not in ("closed", "resolved")]
    # Compute 7-point compliance sparkline (using current compliance + gentle historical baseline)
    total_a = len(agents)
    patched = sum(1 for a in agents if not (a.get("pending_updates") or []))
    cur_pct = round((patched / total_a) * 100, 1) if total_a else 100.0
    sparkline = [round(max(0.0, min(100.0, cur_pct - (6 - i) * 1.5)), 1) for i in range(7)]
    # Check renewals within 60 days
    now_dt = datetime.now(timezone.utc)
    renewals_soon = []
    for cid, c in cmap.items():
        rdate = str(c.get("renewal_date") or "").strip()
        if rdate:
            try:
                dt = datetime.fromisoformat(rdate.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days_left = (dt - now_dt).days
                if days_left <= 60:
                    renewals_soon.append({"customer_id": cid, "renewal_date": rdate, "days_left": days_left})
            except ValueError:
                pass
    return {
        "ok": True,
        "contracts": cmap,
        "renewals_soon": renewals_soon,
        "open_tickets_queue": open_tickets[:12],
        "compliance_sparkline": sparkline,
        "current_compliance_pct": cur_pct,
    }


# ── 20.29 Active-Passive HA Data Sync & External/Replicated PostgreSQL ──────

def get_ha_db_health(data_dir: Path) -> dict[str, Any]:
    settings = load_json_file(data_dir / "settings.json", {})
    if not isinstance(settings, dict):
        settings = {}
    biz = settings.get("business_mode") if isinstance(settings.get("business_mode"), dict) else {}
    backend = str(biz.get("db_backend") or settings.get("db_backend") or "json").lower()
    is_sql = backend in ("postgresql", "postgres", "mysql", "mssql") and bool(biz.get("enabled", True))
    return {
        "ok": True,
        "backend": backend,
        "realtime_sync_ready": is_sql,
        "recommended_topology": "External / Streaming-Replicated PostgreSQL on dedicated DB host (or shared /data NFS/Longhorn PVC)",
        "snapshot_sync_available": True,
    }


def export_ha_sync_snapshot(data_dir: Path) -> dict[str, Any]:
    files = {}
    for fname in ("topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"):
        p = data_dir / fname
        if p.is_file():
            try:
                files[fname] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    payload_str = json.dumps(files, sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    return {
        "ok": True,
        "generated_at": utc_now_iso(),
        "sha256": digest,
        "file_count": len(files),
        "files": files,
    }


def apply_ha_sync_snapshot(data_dir: Path, snapshot: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("files"), dict):
        return {"ok": False, "error": "Invalid HA snapshot payload"}
    files = snapshot["files"]
    expected = str(snapshot.get("sha256") or "").strip().lower()
    actual = hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    if expected and expected != actual:
        return {"ok": False, "error": f"SHA-256 mismatch: expected {expected[:12]}, got {actual[:12]}"}
    allowed = {"topology.json", "data.json", "rmm_agents.json", "tickets.json", "golden_templates.json"}
    applied = []
    for fname, content in files.items():
        if fname in allowed:
            atomic_write_json(data_dir / fname, content)
            applied.append(fname)
    return {"ok": True, "applied_files": applied, "sha256": actual, "applied_at": utc_now_iso()}


# ── 20.30 Probes & Server RMM Agents as Lightweight LAN Honeypot Sensors ───

def _honeypot_cfg_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_config.json"


def _honeypot_events_path(data_dir: Path) -> Path:
    return data_dir / "honeypot_events.json"


DEFAULT_HONEYPOT_DECOYS = [
    {"port": 2222, "service": "Fake SSH Trap", "enabled": True},
    {"port": 2323, "service": "Fake Telnet Trap", "enabled": True},
    {"port": 4450, "service": "Fake SMB Canary", "enabled": False},
    {"port": 3390, "service": "Fake RDP Canary", "enabled": False},
    {"port": 8088, "service": "Fake Router/NAS Admin Login", "enabled": True},
]


def get_honeypot_config(data_dir: Path) -> dict[str, Any]:
    cfg = load_json_file(_honeypot_cfg_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "ok": True,
        "config": {
            "enabled": bool(cfg.get("enabled", False)),
            "sensor_ids": cfg.get("sensor_ids") if isinstance(cfg.get("sensor_ids"), list) else [],
            "decoys": cfg.get("decoys") if isinstance(cfg.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS,
            "auto_isolate_approval": bool(cfg.get("auto_isolate_approval", True)),
        },
    }


def save_honeypot_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot config"}
    enabled = bool(payload.get("enabled", False))
    ack = bool(payload.get("acknowledged_risks", False))
    if enabled and not ack:
        return {"ok": False, "error": "Admin must explicitly acknowledge honeypot warnings & caveats before enabling."}
    sensor_ids = [str(x).strip() for x in (payload.get("sensor_ids") or []) if str(x).strip()]
    # Strictly block workstations — only Server RMM Agents (device_role == "server") and dedicated Remote Probes are allowed
    agents_by_id = {str(a.get("agent_id") or ""): a for a in _read_rmm_agents(data_dir)}
    for sid in sensor_ids:
        ag = agents_by_id.get(sid)
        if ag and str(ag.get("device_role") or "workstation").lower() != "server":
            return {"ok": False, "error": f"Honeypot decoys are strictly limited to Servers & dedicated Probes (blocked on workstation '{sid}')."}
    decoys = payload.get("decoys") if isinstance(payload.get("decoys"), list) else DEFAULT_HONEYPOT_DECOYS
    cfg = {
        "enabled": enabled,
        "acknowledged_risks": ack,
        "servers_and_probes_only": True,
        "sensor_ids": sensor_ids,
        "decoys": decoys[:12],
        "auto_isolate_approval": bool(payload.get("auto_isolate_approval", True)),
        "updated_at": utc_now_iso(),
    }
    atomic_write_json(_honeypot_cfg_path(data_dir), cfg)
    return {"ok": True, "config": cfg}


def record_honeypot_hit(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Invalid honeypot hit payload"}
    src_ip = str(payload.get("src_ip") or "").strip()
    if not src_ip:
        return {"ok": False, "error": "src_ip is required"}
    src_mac = str(payload.get("src_mac") or "").strip().upper()
    dst_port = int(payload.get("dst_port") or 2222)
    service = str(payload.get("service") or f"Canary :{dst_port}").strip()
    sensor_id = str(payload.get("sensor_id") or "probe").strip()

    # Correlate against topology nodes
    data = _read_data_json(data_dir)
    matched_node = None
    for n in (data.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        if str(n.get("ip") or "").strip() == src_ip or (src_mac and str(n.get("mac") or "").strip().upper() == src_mac):
            matched_node = {"id": n.get("id"), "label": n.get("label") or n.get("name") or src_ip}
            break

    ev = {
        "event_id": f"hp_{secrets.token_hex(5)}",
        "ts": utc_now_iso(),
        "severity": "critical",
        "sensor_id": sensor_id,
        "src_ip": src_ip,
        "src_mac": src_mac,
        "dst_port": dst_port,
        "service": service,
        "matched_node": matched_node,
        "detail": f"Lateral-movement canary hit on {service} (:{dst_port}) from {src_ip}",
    }
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    events.insert(0, ev)
    events = events[:200]
    atomic_write_json(_honeypot_events_path(data_dir), {"events": events})
    return {"ok": True, "event": ev}


def list_honeypot_events(data_dir: Path) -> dict[str, Any]:
    store = load_json_file(_honeypot_events_path(data_dir), {"events": []})
    events = [e for e in (store.get("events", []) if isinstance(store, dict) else []) if isinstance(e, dict)]
    return {"ok": True, "count": len(events), "events": events}


# ── 20.31 War Room 1-Click Incident Post-Mortem Report Export ──────────────

def build_warroom_postmortem(data_dir: Path, fmt: str = "md") -> tuple[str, str]:
    wr = load_json_file(data_dir / "v53_war_room.json", {})
    if not isinstance(wr, dict):
        wr = {}
    inc = wr.get("incident") if isinstance(wr.get("incident"), dict) and wr.get("active") else None
    if not inc:
        hist = wr.get("history") if isinstance(wr.get("history"), list) else []
        inc = hist[-1] if hist and isinstance(hist[-1], dict) else {
            "title": "No Active or Resolved War Room Incident",
            "owner": "Admin",
            "openedAt": utc_now_iso(),
            "resolvedAt": "",
        }
    locks = wr.get("locks") if isinstance(wr.get("locks"), dict) else {}
    notes = wr.get("notes") if isinstance(wr.get("notes"), list) else []

    title = str(inc.get("title") or "Network Incident")
    owner = str(inc.get("owner") or "Admin")
    opened = str(inc.get("openedAt") or "")
    resolved = str(inc.get("resolvedAt") or "In Progress")

    if fmt.lower() == "html":
        lock_rows = "".join(
            f"<li><strong>{html_lib.escape(str(k))}</strong> — {html_lib.escape(str((v or {}).get('action', 'Lock')))} by {html_lib.escape(str((v or {}).get('owner', '')))}</li>"
            for k, v in locks.items()
        ) or "<li>None recorded</li>"
        note_rows = "".join(
            f"<li><code>{html_lib.escape(str(n.get('nodeId', 'general')))}</code> ({html_lib.escape(str(n.get('author', 'Admin')))}): {html_lib.escape(str(n.get('text', '')))}</li>"
            for n in notes if isinstance(n, dict)
        ) or "<li>No pinned notes</li>"
        page = (
            "<!doctype html><html><head><meta charset='utf-8'><title>Incident Post-Mortem — "
            + html_lib.escape(title)
            + "</title><style>body{font-family:system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 18px;color:#0f172a;line-height:1.55}"
            "h1{border-bottom:2px solid #2563eb;padding-bottom:8px}.meta{background:#f1f5f9;padding:12px 16px;border-radius:8px;margin:14px 0}"
            "@media print{.no-print{display:none}}</style></head><body>"
            f"<button class='no-print' onclick='window.print()' style='float:right;padding:6px 12px'>Print / Save PDF</button>"
            f"<h1>LAN NOC Incident Post-Mortem: {html_lib.escape(title)}</h1>"
            f"<div class='meta'><strong>Owner:</strong> {html_lib.escape(owner)} &nbsp;|&nbsp; "
            f"<strong>Opened:</strong> {html_lib.escape(opened)} &nbsp;|&nbsp; "
            f"<strong>Resolved:</strong> {html_lib.escape(resolved)}</div>"
            f"<h2>Device Action Collision Locks</h2><ul>{lock_rows}</ul>"
            f"<h2>Pinned Map-Node Timeline Notes</h2><ul>{note_rows}</ul>"
            f"<p style='font-size:12px;color:#64748b'>Generated by LAN NOC at {html_lib.escape(utc_now_iso())}</p>"
            "</body></html>"
        )
        return page, "text/html; charset=utf-8"

    md_lines = [
        f"# LAN NOC Incident Post-Mortem: {title}",
        "",
        f"- **Incident Owner:** {owner}",
        f"- **Opened At:** {opened}",
        f"- **Resolved At:** {resolved}",
        f"- **Report Generated:** {utc_now_iso()}",
        "",
        "## Device Action Collision Locks",
    ]
    if locks:
        for k, v in locks.items():
            md_lines.append(f"- `{k}` — {(v or {}).get('action', 'Lock')} (by {(v or {}).get('owner', 'Admin')})")
    else:
        md_lines.append("- None recorded")
    md_lines.extend(["", "## Pinned Map-Node War Room Notes"])
    if notes:
        for n in notes:
            if isinstance(n, dict):
                md_lines.append(f"- **[{n.get('nodeId', 'general')}]** ({n.get('author', 'Admin')} @ {n.get('ts', '')}): {n.get('text', '')}")
    else:
        md_lines.append("- No pinned notes")
    return "\n".join(md_lines) + "\n", "text/markdown; charset=utf-8"


# ── 21.1 AI Script Assistant for RMM Signed Remote Scripting (Local Ollama) ─

def _strip_code_fences(text: str) -> str:
    s = str(text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def draft_or_explain_rmm_script(
    data_dir: Path,
    settings: dict[str, Any] | None,
    prompt: str,
    os_name: str = "linux",
    mode: str = "draft",
    existing_script: str = "",
    _mock_ollama_response: str | None = None,
) -> dict[str, Any]:
    # Uses the same AI configuration as Settings -> Local AI & Copilot (provider, URL, model, key).
    # `settings` is kept for callers; the AI settings live in their own file, not settings.json.
    from lannoc_visibility import ai_complete, get_ai_config

    os_l = str(os_name or "linux").lower()
    # "darwin" contains "win": match Windows by prefix only.
    shell = "powershell" if os_l.startswith("win") else "bash"
    mode_l = "explain" if str(mode or "").lower() == "explain" else "draft"

    ai_cfg = get_ai_config(data_dir, redact=False).get("config") or {}
    enabled = bool(ai_cfg.get("enabled", False))
    model = str(ai_cfg.get("model") or "").strip()

    if mode_l == "explain":
        if not str(existing_script or "").strip():
            return {"ok": False, "error": "Enter or load a script first to explain it."}
        full_prompt = (
            f"Explain clearly in plain language (3-6 concise bullet points) what this {shell} RMM script does, "
            f"including any side effects or risks:\n\n{existing_script[:4000]}"
        )
    else:
        if not str(prompt or "").strip():
            return {"ok": False, "error": "Describe what the script should do."}
        helpers = (
            "Rmm-Log, Rmm-Alert, Rmm-CreateTicket"
            if shell == "powershell"
            else "rmm_log, rmm_alert, rmm_create_ticket"
        )
        full_prompt = (
            f"You are an expert sysadmin writing a safe, production-ready {shell} script for a {os_l} endpoint managed by LAN NOC RMM.\n"
            f"Available pre-injected helper functions: {helpers}.\n"
            f"Return ONLY the {shell} script (with brief inline comments, no markdown prose outside code).\n"
            f"Task: {prompt.strip()[:1200]}"
        )

    if _mock_ollama_response is not None:
        raw_out = _mock_ollama_response
        return {
            "ok": True,
            "mode": mode_l,
            "shell": shell,
            "model": model,
            "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
            "explanation": raw_out.strip() if mode_l == "explain" else "",
        }

    if not enabled:
        return {
            "ok": False,
            "ai_disabled": True,
            "error": "Local AI is switched off. Enable it in Settings -> Local AI & Copilot.",
        }

    res = ai_complete(data_dir, "You write and explain scripts for system administrators.", full_prompt, timeout=120)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "AI request failed."}
    raw_out = str(res.get("reply") or "").strip()
    if not raw_out:
        return {"ok": False, "error": "The AI returned an empty response."}
    return {
        "ok": True,
        "mode": mode_l,
        "shell": shell,
        "model": res.get("model") or model,
        "script": _strip_code_fences(raw_out) if mode_l == "draft" else "",
        "explanation": raw_out if mode_l == "explain" else "",
    }
