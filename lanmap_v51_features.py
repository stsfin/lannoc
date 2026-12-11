#!/usr/bin/env python3
"""
LAN NOC v5.1 — Phase 10 Deeper Local AI / Self-Hosted Ollama Integration (100% Local & Optional):
1. AI Triage, Summary & Decision Node for Visual Automation Flows (act_ai_analyze)
2. Natural-Language Flow Builder ("Describe a Flow -> Auto-Build Canvas")
3. AI-Enhanced Executive NOC Report Narrative (in user's selected UI language)
4. AI Incident Write-Up & Client-Ready Incident Report Authoring (Opt-In, MD + Branded PDF + Ticket Push)
5. AI-Assisted Data Import Column Mapping & Fuzzy Device / CMDB Matching
6. AI Config-Drift Diff & CVE Remediation Explainer
7. Natural-Language Topology Map Filter & Log Search
"""

from __future__ import annotations

import csv
import difflib
import html as _html
import io
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_V51_DATA_DIR: Path | None = None


def set_v51_data_dir(data_dir: Path) -> None:
    global _V51_DATA_DIR
    _V51_DATA_DIR = Path(data_dir)


def _resolve_v51_data_dir() -> Path | None:
    if _V51_DATA_DIR is not None:
        return _V51_DATA_DIR
    for cand in (os.environ.get("DATA_DIR"), os.environ.get("LANMAP_DATA_DIR"), "/data", str(Path(__file__).resolve().parent / "data")):
        if cand and (Path(cand) / "v45_ai_copilot.json").is_file():
            return Path(cand)
    return None


def _ai_cfg(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v45Ai")
    cfg = dict(raw) if isinstance(raw, dict) else {}
    # Primary source of truth: v45_ai_copilot.json managed by Settings -> Local AI & Copilot
    ddir = _resolve_v51_data_dir()
    if ddir is not None:
        try:
            from lanmap_v45_features import get_ai_config
            v45 = (get_ai_config(ddir, redact=False) or {}).get("config") or {}
            if isinstance(v45, dict) and (v45.get("enabled") or v45.get("baseUrl")):
                cfg = {**cfg, **v45}
        except Exception:
            pass
    endpoint = str(cfg.get("baseUrl") or cfg.get("endpoint") or "http://localhost:11434").strip().rstrip("/")
    mode = str(cfg.get("provider") or cfg.get("mode") or "ollama").strip().lower()
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "endpoint": endpoint,
        "model": str(cfg.get("model") or "llama3.2").strip(),
        "apiKey": str(cfg.get("apiKey") or "").strip(),
        "mode": mode,
        "responseLanguage": str(cfg.get("responseLanguage") or "auto").strip().lower(),
    }


def get_v51_ai_options(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v51AiOpts")
    cfg = raw if isinstance(raw, dict) else {}
    base = _ai_cfg(saved)
    return {
        "ok": True,
        "aiConfigured": bool(base["enabled"] and base["endpoint"]),
        "model": base["model"],
        "autoDraftIncidents": bool(cfg.get("autoDraftIncidents", False)),
        "includeInExecReports": bool(cfg.get("includeInExecReports", True)),
        "enableFlowTriage": bool(cfg.get("enableFlowTriage", True)),
        "defaultLang": str(cfg.get("defaultLang") or "en"),
    }


def save_v51_ai_options(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v51AiOpts")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("autoDraftIncidents", "includeInExecReports", "enableFlowTriage"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "defaultLang" in body:
        cfg["defaultLang"] = str(body.get("defaultLang") or "en").strip()[:8]
    saved["v51AiOpts"] = cfg
    return get_v51_ai_options(saved)


def _call_local_llm(saved: dict[str, Any], system_prompt: str, user_prompt: str, timeout: int = 120) -> tuple[str, str]:
    """Call local Ollama or OpenAI-compatible endpoint. Returns (text, source)."""
    cfg = _ai_cfg(saved)
    if not cfg["enabled"] or not cfg["endpoint"]:
        return "", "fallback_disabled"
    try:
        from lanmap_v45_features import resolve_ai_language_instruction
        ui_lang = str(((saved.get("uiPreferences") or {}) if isinstance(saved, dict) else {}).get("lang") or "en")
        resp_lang = str(cfg.get("responseLanguage") or "auto")
        li = resolve_ai_language_instruction(resp_lang, ui_lang=ui_lang)
        if li and li not in system_prompt:
            system_prompt = f"{system_prompt}\n{li}"
    except Exception:
        pass

    ep = cfg["endpoint"]
    model = cfg["model"] or "llama3.1"
    is_oai = cfg["mode"] == "openai" or "/v1" in ep
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if cfg["apiKey"]:
        headers["Authorization"] = f"Bearer {cfg['apiKey']}"

    try:
        if is_oai:
            url = ep if ep.endswith("/chat/completions") else (ep + "/chat/completions" if ep.endswith("/v1") else ep + "/v1/chat/completions")
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
            }
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = str((((data.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip()
            return txt, f"openai:{model}"
        else:
            url = f"{ep}/api/chat"
            payload = {
                "model": model,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            txt = str(((data.get("message") or {}).get("content")) or data.get("response") or "").strip()
            return txt, f"ollama:{model}"
    except Exception:
        return "", "fallback_unreachable"


# ── 1. AI Triage, Summary & Decision Node for Flows ──────────────────────────

def ai_triage_for_flow(saved: dict[str, Any], text: str, mode: str = "triage", instruction: str = "") -> dict[str, Any]:
    raw = str(text or "").strip()[:3000]
    m = str(mode or "triage").strip().lower()
    sys_p = "You are a concise NOC triage assistant. Reply in plain text without markdown fences."
    if m == "triage":
        user_p = f"{instruction or 'Classify severity as CRITICAL, WARN, or IGNORE and give a 1-sentence reason.'}\n\nInput:\n{raw}"
    elif m == "extract":
        user_p = f"{instruction or 'Extract key host, IP, and issue into a single JSON object.'}\n\nInput:\n{raw}"
    else:
        user_p = f"{instruction or 'Summarize this NOC output into 2 concise sentences for a helpdesk ticket.'}\n\nInput:\n{raw}"

    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=20)
    if not ans:
        low = raw.lower()
        sev = "critical" if any(k in low for k in ("down", "offline", "critical", "error", "fail", "timeout", "quarantine")) else ("warn" if any(k in low for k in ("warn", "high", "expir", "spike")) else "ignore")
        ans = f"[{sev.upper()}] {raw[:180] or 'No anomalies detected.'}"
    low_ans = ans.lower()
    severity = "critical" if "critical" in low_ans else ("warn" if "warn" in low_ans else ("ignore" if "ignore" in low_ans else "warn"))
    return {
        "ok": True,
        "source": src,
        "mode": m,
        "severity": severity,
        "branch": "fail" if (m == "triage" and severity == "ignore") else "ok",
        "summary": ans[:600],
    }


# ── 2. Natural-Language Flow Builder ("Describe a Flow -> Auto-Build Canvas") ─

def _layout_flow_nodes(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute a clean left-to-right topological DAG layout (no stacked/overlapping nodes)."""
    clean_nodes: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(nodes or []):
        if not isinstance(raw, dict):
            continue
        nid = str(raw.get("id") or f"n{idx + 1}").strip() or f"n{idx + 1}"
        if nid in seen_ids:
            nid = f"{nid}_{idx + 1}"
        seen_ids.add(nid)
        n = dict(raw)
        n["id"] = nid
        if not isinstance(n.get("cfg"), dict):
            n["cfg"] = {}
        clean_nodes.append(n)

    if not clean_nodes:
        return clean_nodes, []

    node_order = {n["id"]: i for i, n in enumerate(clean_nodes)}
    clean_edges: list[dict[str, Any]] = []
    children: dict[str, list[str]] = {n["id"]: [] for n in clean_nodes}
    parents: dict[str, list[str]] = {n["id"]: [] for n in clean_nodes}
    seen_edges: set[tuple[str, str, str]] = set()
    for raw_e in (edges or []):
        if not isinstance(raw_e, dict):
            continue
        u = str(raw_e.get("from") or "").strip()
        v = str(raw_e.get("to") or "").strip()
        br = "fail" if str(raw_e.get("branch") or "ok").strip().lower() == "fail" else "ok"
        if u in node_order and v in node_order and u != v and (u, v, br) not in seen_edges:
            seen_edges.add((u, v, br))
            clean_edges.append({"from": u, "to": v, "branch": br})
            if v not in children[u]:
                children[u].append(v)
            if u not in parents[v]:
                parents[v].append(u)

    # Longest-path topological column assignment (cycle-safe)
    col: dict[str, int] = {}
    roots = [n["id"] for n in clean_nodes if not parents[n["id"]]]
    if not roots:
        roots = [clean_nodes[0]["id"]]

    max_depth = max(0, len(clean_nodes) - 1)
    queue: list[str] = []
    for r in roots:
        col[r] = 0
        queue.append(r)

    while queue:
        u = queue.pop(0)
        cu = col[u]
        for v in children[u]:
            cand = min(cu + 1, max_depth)
            if v not in col or cand > col[v]:
                if cand > cu:
                    col[v] = cand
                    queue.append(v)

    for n in clean_nodes:
        if n["id"] not in col:
            col[n["id"]] = 0

    cols: dict[int, list[dict[str, Any]]] = {}
    for n in clean_nodes:
        cols.setdefault(col[n["id"]], []).append(n)

    max_rows = max((len(v) for v in cols.values()), default=1)
    col_gap = 260
    row_gap = 145
    start_x = 40
    base_y = 120 if max_rows == 1 else 60
    total_h = max(0, (max_rows - 1) * row_gap)

    y_pos: dict[str, float] = {}
    for c in sorted(cols.keys()):
        group = cols[c]

        def _parent_avg_y(node: dict[str, Any]) -> tuple[float, int]:
            ps = [y_pos[p] for p in parents[node["id"]] if p in y_pos]
            if ps:
                return (sum(ps) / len(ps), node_order[node["id"]])
            return (1e9, node_order[node["id"]])

        group.sort(key=_parent_avg_y)

        if c > 0 and any(p in y_pos for n in group for p in parents[n["id"]]):
            # Place each node near its parent's Y, resolve overlaps, then recenter around avg desired Y
            desired_list: list[float] = []
            placed: list[tuple[dict[str, Any], float]] = []
            for idx, n in enumerate(group):
                ps = [y_pos[p] for p in parents[n["id"]] if p in y_pos]
                desired = (sum(ps) / len(ps)) if ps else (base_y + idx * row_gap)
                desired_list.append(desired)
                y_val = desired
                if placed and y_val < placed[-1][1] + row_gap:
                    y_val = placed[-1][1] + row_gap
                placed.append((n, y_val))
            if placed:
                avg_desired = sum(desired_list) / len(desired_list)
                avg_placed = sum(y for _, y in placed) / len(placed)
                shift = avg_desired - avg_placed
                if placed[0][1] + shift < base_y:
                    shift = base_y - placed[0][1]
                placed = [(n, y + shift) for n, y in placed]
            for n, y in placed:
                y_pos[n["id"]] = y
        else:
            col_h = max(0, (len(group) - 1) * row_gap)
            col_start_y = base_y + (total_h - col_h) / 2.0
            for idx, n in enumerate(group):
                y_pos[n["id"]] = col_start_y + idx * row_gap

        for n in group:
            n["x"] = int(start_x + c * col_gap)
            n["y"] = int(round(y_pos[n["id"]]))

    return clean_nodes, clean_edges


def generate_flow_from_prompt(saved: dict[str, Any], prompt: str, lang: str = "") -> dict[str, Any]:
    p = str(prompt or "").strip()
    if not p:
        raise ValueError("Describe the automation flow you want to build")
    if lang:
        saved = dict(saved or {})
        up = dict(saved.get("uiPreferences") or {}) if isinstance(saved.get("uiPreferences"), dict) else {}
        up["lang"] = lang
        saved["uiPreferences"] = up

    sys_p = (
        "You build LAN NOC visual automation flows as strict JSON ONLY: "
        '{"name":"...","nodes":[{"id":"n1","type":"...","label":"...","x":40,"y":120,"cfg":{}}],"edges":[{"from":"n1","to":"n2","branch":"ok"}]}. '
        "Allowed types: trigger_offline, trigger_latency, trigger_cron, trigger_spot_price, trigger_presence, trigger_ups_battery, trigger_ssl_expiry, trigger_webhook, "
        "pull_itglue, pull_cmdb, pull_rmm, pull_tickets, logic_maint, logic_time_window, logic_delay, logic_ping, logic_http_check, logic_map_fields, logic_circuit_breaker, logic_approval, "
        "act_ai_analyze, act_bash_ssh, act_powershell, act_ansible (cfg:{playbook,limit}), act_semaphore (cfg:{templateId}), act_subflow (cfg:{flowId}), act_plugin_block (cfg:{plugin,action}), "
        "act_plug, act_docker, act_proxmox, act_wol, act_http_webhook, act_ticket, act_postmortem, act_itglue_sync, act_cmdb_sync, act_jsm_assets_sync, act_quarantine, notify_alert, notify_audio."
    )
    ans, src = _call_local_llm(saved, sys_p, f"Build a LAN NOC flow for: {p}", timeout=30)
    flow_obj = None
    if ans:
        m = re.search(r"\{.*\}", ans, re.S)
        if m:
            try:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict) and isinstance(parsed.get("nodes"), list) and parsed["nodes"]:
                    flow_obj = parsed
            except Exception:
                pass

    if not flow_obj:
        # Smart deterministic NL parser fallback so it works even offline!
        low = p.lower()
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        x = 30
        def _add(nt: str, lbl: str, cfg: dict[str, Any]) -> str:
            nonlocal x
            nid = f"n{len(nodes) + 1}"
            nodes.append({"id": nid, "type": nt, "label": lbl, "x": x, "y": 120, "cfg": cfg})
            if len(nodes) > 1:
                edges.append({"from": f"n{len(nodes) - 1}", "to": nid, "branch": "ok"})
            x += 240
            return nid

        if any(k in low for k in ("spot", "price", "sähkö", "electric")):
            _add("trigger_spot_price", "Spot-Price Spike", {"centsKwh": 25})
        elif any(k in low for k in ("cron", "daily", "nightly", "every", "morning", "päivittäin")):
            _add("trigger_cron", "Scheduled Trigger", {"cron": "0 8 * * *"})
        elif any(k in low for k in ("ups", "battery", "akku")):
            _add("trigger_ups_battery", "UPS Low Battery", {"thresholdPct": 20})
        elif any(k in low for k in ("ssl", "cert", "cipher")):
            _add("trigger_ssl_expiry", "SSL / Cipher Alert", {"daysLeft": 14})
        elif any(k in low for k in ("presence", "arrive", "home", "leave")):
            _add("trigger_presence", "Presence Event", {"target": "Phone", "event": "arrived"})
        else:
            _add("trigger_offline", "Device Offline", {"target": "192.168.0.1", "offlineMin": 2})

        if "it glue" in low or "itglue" in low:
            _add("pull_itglue", "Pull IT Glue", {"resource": "configurations", "filter": "expiring<14d"})
            _add("logic_map_fields", "Filter & Map Fields", {"mapSubject": "IT Glue: {{item.name}}", "mapBody": "{{item.ip}} — {{prev.output}}"})
        if any(k in low for k in ("ai", "ollama", "triage", "analy")):
            _add("act_ai_analyze", "AI Triage & Summary", {"mode": "triage", "instruction": "Classify severity and summarize"})
        if any(k in low for k in ("approv", "confirm", "hyväksy")):
            _add("logic_approval", "Admin Approval Gate", {"prompt": "Approve automated action?"})
        if any(k in low for k in ("ansible", "playbook")):
            _add("act_ansible", "Ansible Playbook", {"playbook": "ping-all.yml", "limit": "{{node.ip}}"})
        if any(k in low for k in ("semaphore", "awx", "tower")):
            _add("act_semaphore", "Semaphore / AWX", {"templateId": "1"})
        if any(k in low for k in ("subflow", "sub-flow", "call flow")):
            _add("act_subflow", "Call Sub-Flow", {"flowId": ""})
        if any(k in low for k in ("plug", "reboot", "cycle", "restart")):
            _add("act_plug", "Smart Plug Cycle", {"plug": "Smart Plug", "offSec": 10})
        if any(k in low for k in ("quarantine", "block", "isolate", "karanteeni")):
            _add("act_quarantine", "Quarantine Host", {"target": "{{node.ip}}", "reason": "Automated policy"})
        if any(k in low for k in ("zendesk", "jira", "zoho", "zammad", "ticket", "tiketti")):
            _add("act_ticket", "Create Helpdesk Ticket", {"subject": "{{item.subject}}", "priority": "high", "description": "{{prev.output}}"})
        if any(k in low for k in ("postmortem", "post-mortem", "report", "raportti")):
            _add("act_postmortem", "Generate Post-Mortem", {"title": "Automated Incident Report", "durationMin": 15})
        if any(k in low for k in ("chime", "voice", "tts", "audio", "ääni")):
            _add("notify_audio", "Audio Chime / TTS", {"kind": "alert", "message": "{{prev.output}}"})
        elif len(nodes) < 2:
            _add("notify_alert", "Routed Alert", {"message": p[:120]})

        flow_obj = {"name": p[:60], "nodes": nodes, "edges": edges}

    norm_nodes, norm_edges = _layout_flow_nodes(flow_obj.get("nodes") or [], flow_obj.get("edges") or [])
    flow_obj["nodes"] = norm_nodes
    flow_obj["edges"] = norm_edges
    flow_obj["id"] = "flow_" + secrets.token_hex(4)
    flow_obj["enabled"] = True
    return {"ok": True, "source": src, "flow": flow_obj}


# ── 3. AI-Enhanced Executive NOC Report Narrative ────────────────────────────

def generate_ai_exec_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, lang: str = "en") -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is True or str(n.get("status") or "").lower() == "online")
    offline = [str(n.get("label") or n.get("ip") or n.get("id")) for n in nodes if n.get("online") is False or str(n.get("status") or "").lower() == "offline"]
    watts = 0.0
    try:
        from lanmap_v41_features import build_power_cost_summary
        pc = build_power_cost_summary(saved, topology)
        watts = float(pc.get("totalWatts") or 0.0)
    except Exception:
        pass
    facts = f"Total devices: {len(nodes)}, Online: {online}, Offline ({len(offline)}): {', '.join(offline[:8]) or 'none'}, Estimated Rack Load: {watts}W."
    sys_p = f"You are a senior Network Operations Director. Write a concise executive NOC summary in language '{lang}' with 3 short sections: Health Overview, Top Risks, and Recommended Actions."
    ans, src = _call_local_llm(saved, sys_p, facts, timeout=30)
    if not ans:
        ans = (
            f"### Health Overview\n"
            f"- Monitored **{len(nodes)}** network devices (**{online}** online, **{len(offline)}** offline).\n"
            f"- Estimated infrastructure power load: **{watts} W**.\n\n"
            f"### Top Risks\n"
            f"- {'Offline devices requiring review: ' + ', '.join(offline[:6]) if offline else 'No currently offline devices detected.'}\n"
            f"- Verify 3-2-1 backup integrity via the DR Backup Drill in Audit.\n\n"
            f"### Recommended Next Actions\n"
            f"- Review SSL/TLS & SSH Weak-Cipher Scanner findings.\n"
            f"- Confirm critical gateways have automated Self-Healing Flows enabled."
        )
    return {"ok": True, "source": src, "lang": lang, "facts": facts, "narrative": ans, "generatedAt": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}


# ── 4. AI Incident Write-Up & Full Client-Ready Incident Report (Opt-In) ─────

def draft_ai_incident_report(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    title = str(body.get("title") or "Network Incident Report").strip()[:120]
    device = str(body.get("device") or body.get("nodeId") or "Core Gateway").strip()[:80]
    duration_min = max(1, int(body.get("durationMin") or 15))
    notes = str(body.get("notes") or "").strip()[:1500]
    lang = str(body.get("lang") or "en").strip()[:8]

    nodes = (topology or {}).get("nodes") or []
    edges = (topology or {}).get("edges") or []
    node_map = {str(n.get("id")): n for n in nodes}
    matched = next((n for n in nodes if device.lower() in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), str(n.get("ip") or "").lower())), None)
    dev_ip = str((matched or {}).get("ip") or "-")
    dev_lbl = str((matched or {}).get("label") or device)

    adj: dict[str, list[str]] = {}
    for e in edges:
        a, b = str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")
        if a and b:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    blast = [f"{node_map[nb].get('label') or nb} ({node_map[nb].get('ip') or '-'})" for nb in (adj.get(str((matched or {}).get("id") or ""), [])[:10]) if nb in node_map]
    sla_pct = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)

    sys_p = (
        f"You are a senior SRE/NOC Incident Commander writing in language '{lang}'. "
        "Draft a complete, client-ready Incident Report in Markdown with sections: "
        "1) Executive Summary, 2) Chronological Timeline, 3) Downstream Blast Radius & SLA Impact, "
        "4) Root-Cause Hypothesis & Preventive Follow-Ups, 5) Customer / Management Update Email Draft."
    )
    user_p = f"Title: {title}\nPrimary Device: {dev_lbl} ({dev_ip})\nDuration: {duration_min} min (30-day SLA impact: {sla_pct}%)\nAdjacent/Downstream: {', '.join(blast) or 'none mapped'}\nOperator Notes: {notes or 'None provided'}"
    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=35)
    now_iso = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())

    if not ans:
        ans = (
            f"# {title}\n"
            f"- **Date**: {now_iso} · **Device**: {dev_lbl} (`{dev_ip}`) · **Duration**: {duration_min} min · **SLA Impact**: {sla_pct}%\n\n"
            f"## 1. Executive Summary\n"
            f"A service disruption affected **{dev_lbl}** (`{dev_ip}`) for approximately **{duration_min} minutes**. {notes or 'Connectivity has been restored and verified.'}\n\n"
            f"## 2. Chronological Timeline\n"
            f"- **T+0m**: Monitoring detected unavailability on {dev_lbl}.\n"
            f"- **T+{max(1, duration_min // 3)}m**: Diagnostics and automated recovery checks initiated.\n"
            f"- **T+{duration_min}m**: Service restored and confirmed stable.\n\n"
            f"## 3. Downstream Blast Radius & SLA Impact\n"
            + ("\n".join(f"- {b}" for b in blast) if blast else "- No directly linked downstream devices mapped.")
            + f"\n- Estimated 30-day SLA impact: **{sla_pct}%**.\n\n"
            f"## 4. Root-Cause Hypothesis & Preventive Follow-Ups\n"
            f"- [ ] Inspect device syslog/SNMP traps and config drift history around T+0m.\n"
            f"- [ ] Validate redundant uplink / failover path in Chaos Simulator.\n"
            f"- [ ] Add or tune a Self-Healing Visual Flow with Flap-Damping.\n\n"
            f"## 5. Stakeholder / Client Update Email Draft\n"
            f"Subject: [Resolved] {title} ({dev_lbl})\n\n"
            f"Hello,\n\nWe experienced a {duration_min}-minute interruption affecting {dev_lbl}. Services are now fully operational. "
            f"We are completing our root-cause review and preventive hardening.\n\nBest regards,\nNetwork Operations"
        )

    brand_name = "LAN NOC"
    logo_html = ""
    try:
        from lanmap_v48_features import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "LAN NOC"
            if br.get("reportLogoUrl"):
                logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:44px;max-width:220px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:840px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:16px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_iso)} · Source: {_html.escape(src)}</div></div></div>
<pre>{_html.escape(ans)}</pre></body></html>"""

    return {
        "ok": True,
        "id": "air_" + secrets.token_hex(4),
        "title": title,
        "device": dev_lbl,
        "ip": dev_ip,
        "durationMin": duration_min,
        "slaImpactPct": sla_pct,
        "source": src,
        "markdown": ans,
        "html": html_doc,
        "createdAt": now_iso,
    }


# ── 5. AI-Assisted Data Import Column Mapping & Fuzzy Device Matching ────────

COLUMN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "name": ("name", "hostname", "host", "device", "label", "asset", "computer", "title"),
    "ip": ("ip", "ipaddr", "ip_address", "primary_ip", "primary-ip", "address", "ipv4"),
    "mac": ("mac", "mac_address", "macaddress", "hwaddr", "ethernet"),
    "serial": ("serial", "sn", "serial_number", "serial-number", "service_tag"),
    "vendor": ("vendor", "manufacturer", "make", "brand"),
    "room": ("room", "location", "site", "rack", "floor"),
}


def ai_fuzzy_match_import(saved: dict[str, Any], topology: dict[str, Any], raw_text: str) -> dict[str, Any]:
    txt = str(raw_text or "").strip()
    if not txt:
        raise ValueError("Paste CSV or JSON rows to match")

    rows: list[dict[str, Any]] = []
    if txt.startswith("[") or txt.startswith("{"):
        parsed = json.loads(txt)
        rows = parsed if isinstance(parsed, list) else [parsed]
    else:
        reader = csv.DictReader(io.StringIO(txt))
        rows = [dict(r) for r in reader]

    # Auto-map columns
    col_map: dict[str, str] = {}
    if rows and isinstance(rows[0], dict):
        for orig_col in rows[0].keys():
            norm = re.sub(r"[^a-z0-9_-]", "", str(orig_col or "").lower())
            for target, syns in COLUMN_SYNONYMS.items():
                if norm in syns or any(s in norm for s in syns):
                    col_map[orig_col] = target
                    break

    nodes = (topology or {}).get("nodes") or []
    matches: list[dict[str, Any]] = []
    for row in rows[:50]:
        if not isinstance(row, dict):
            continue
        mapped = {col_map.get(k, k): str(v or "").strip() for k, v in row.items()}
        r_name = mapped.get("name", "")
        r_ip = mapped.get("ip", "")
        r_mac = mapped.get("mac", "").lower()

        best_node = None
        best_score = 0.0
        reason = "No match (new device)"
        for n in nodes:
            score = 0.0
            n_ip = str(n.get("ip") or "").strip()
            n_mac = str(n.get("mac") or "").strip().lower()
            n_lbl = str(n.get("label") or n.get("id") or "").strip()
            if r_mac and n_mac and r_mac == n_mac:
                score, rsn = 1.0, "Exact MAC match"
            elif r_ip and n_ip and r_ip == n_ip:
                score, rsn = 0.96, "Exact IP match"
            elif r_name and n_lbl:
                ratio = difflib.SequenceMatcher(None, r_name.lower(), n_lbl.lower()).ratio()
                if ratio > 0.55:
                    score, rsn = round(ratio * 0.92, 2), f"Fuzzy hostname ({int(ratio * 100)}%)"
                else:
                    rsn = ""
            else:
                rsn = ""
            if score > best_score:
                best_score = score
                best_node = n
                reason = rsn

        matches.append({
            "imported": mapped,
            "matchedNodeId": str(best_node.get("id") or "") if best_node else "",
            "matchedLabel": str(best_node.get("label") or "") if best_node else "",
            "matchedIp": str(best_node.get("ip") or "") if best_node else "",
            "confidencePct": int(round(best_score * 100)),
            "reason": reason,
        })

    return {"ok": True, "columnMap": col_map, "rowCount": len(matches), "matches": matches}


# ── 6. AI Config-Drift Diff & CVE Remediation Explainer ──────────────────────

def ai_explain_diff_or_cve(saved: dict[str, Any], content: str, kind: str = "diff", lang: str = "en") -> dict[str, Any]:
    raw = str(content or "").strip()[:4000]
    if not raw:
        raise ValueError("Paste a config diff or CVE finding to explain")
    sys_p = f"You are a network security engineer writing in '{lang}'. Explain the security/operational impact of this {kind} in 3 bullets and provide a concise remediation checklist or Ansible/CLI fix."
    ans, src = _call_local_llm(saved, sys_p, raw, timeout=30)
    if not ans:
        ans = (
            f"### Security & Operational Impact ({kind.upper()})\n"
            f"- Review the pasted `{kind}` excerpt ({len(raw)} chars) for exposed ports, weak ciphers, or unauthorized ACL/routing changes.\n"
            f"- Verify whether the change occurred inside a Planned Maintenance Window.\n\n"
            f"### Recommended Remediation\n"
            f"- Snapshot current running-config before applying updates.\n"
            f"- Apply vendor firmware/security patch or revert unauthorized diff via Ansible / SSH Console.\n"
            f"- *(Configure Local Ollama in Settings → 🧠 Local AI & Copilot for deep LLM line-by-line analysis.)*"
        )
    return {"ok": True, "source": src, "kind": kind, "explanation": ans}


# ── 7. Natural-Language Topology Map Filter & Search ─────────────────────────

def ai_nl_map_query(saved: dict[str, Any], topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    if not q:
        raise ValueError("Enter a natural-language query")
    nodes = (topology or {}).get("nodes") or []
    low = q.lower()

    matched_ids: list[str] = []
    # Try deterministic fast filters first + keyword matching
    want_offline = any(k in low for k in ("offline", "down", "unreachable", "pois", "alhaalla"))
    want_online = any(k in low for k in ("online", "up", "päällä")) and not want_offline
    vlan_m = re.search(r"vlan\s*(\d+)", low)
    want_vlan = vlan_m.group(1) if vlan_m else ""
    keywords = [w for w in re.findall(r"[a-z0-9._-]+", low) if len(w) >= 3 and w not in ("show", "find", "all", "highlight", "the", "devices", "hosts", "nodes", "with", "that", "are", "offline", "online", "down", "vlan", "näytä", "kaikki", "laitteet")]

    for n in nodes:
        nid = str(n.get("id") or "")
        is_up = n.get("online") is not False and str(n.get("status") or "").lower() != "offline"
        if want_offline and is_up:
            continue
        if want_online and not is_up:
            continue
        if want_vlan and str(n.get("vlan") or "") != want_vlan:
            continue
        hay = " ".join(str(n.get(k) or "") for k in ("id", "label", "ip", "mac", "vendor", "type", "category", "room", "notes", "vlan")).lower()
        if keywords and not any(kw in hay for kw in keywords):
            continue
        matched_ids.append(nid)

    # Optional concise AI summary of matching nodes
    summary = f"Matched {len(matched_ids)} of {len(nodes)} topology node(s) for \"{q}\"."
    ans, src = _call_local_llm(
        saved,
        "Reply in 1 short sentence summarizing the matched LAN devices.",
        f"Query: {q}\nMatched ({len(matched_ids)}): {', '.join(matched_ids[:15])}",
        timeout=12,
    )
    if ans:
        summary = ans[:260]
    return {"ok": True, "source": src, "query": q, "matchedIds": matched_ids, "count": len(matched_ids), "summary": summary}
