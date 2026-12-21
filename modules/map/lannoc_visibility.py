"""Z9 Control Center Visibility: AI copilot, post-mortems, shutdown sequencer,
and compatibility re-exports for features split into dedicated modules:
- modules/security/lannoc_watchtower_arp.py
- modules/security/lannoc_chaos_compliance.py
- modules/map/lannoc_proxy_watchdog.py
- modules/security/lannoc_canary_cve.py
- modules/map/lannoc_fed_cam_smart.py
- modules/iot/lannoc_wifi_presence_spot.py
- modules/integrations/lannoc_crypto_cmdb.py
"""
from __future__ import annotations

import datetime
import datetime as _dt
import hashlib
import html
import html as _html
import html as html_lib
import io
import json
import os
import platform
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
import uuid
import zipfile
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _resolve_secret(val: str) -> str:
    # One resolver for every provider and the Settings -> Secrets rules (lannoc_automation).
    from lannoc_automation import resolve_secret
    return resolve_secret(val)


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith("${") and s.endswith("}"):  # a reference names a secret, it is not one
        return s
    if len(s) <= 6:
        return "••••••"
    return s[:3] + "••••" + s[-3:]


def _load_topology_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _load_nodes(topology_path: Path) -> List[Dict[str, Any]]:
    topo = _read_json(topology_path, {})
    return topo.get("nodes", []) if isinstance(topo, dict) else []




def _popen_kwargs() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _resolve_secret_cfg(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"




from lannoc_watchtower_arp import (  # noqa: F401
    _inspect_tls,
    _read_arp_table,
    add_incident_entry,
    approve_arp_baseline,
    build_docker_port_map,
    check_arp_dhcp_guard,
    diff_timetravel_snapshot,
    ignore_discovery_item,
    list_discovery_inbox,
    list_runbooks_and_incidents,
    list_speed_history,
    list_ssl_watch_targets,
    list_timetravel_snapshots,
    resolve_incident_entry,
    run_speedtest_now,
    save_device_runbook,
    save_ssl_watch_targets,
    scan_ssl_watchtower,
    trace_visual_path,
)
from lannoc_chaos_compliance import (  # noqa: F401
    DNSBL_ZONES,
    _compute_infra_fingerprints,
    _http_get_text,
    _in_maintenance,
    approve_config_baseline,
    build_compliance_audit_pack_zip,
    check_public_net_intel,
    get_config_drift_status,
    run_config_drift_check,
    simulate_chaos_failover,
)
from lannoc_proxy_watchdog import (  # noqa: F401
    _CABLE_LABELS_I18N,
    _cable_file,
    _eval_json_path,
    _match_node_for_ip,
    _probe_tcp,
    _probe_tls_days,
    _proxy_file,
    _watchdog_file,
    build_cable_book_labels_html,
    delete_cable_entry,
    delete_proxy_route,
    delete_watchdog,
    import_proxy_routes,
    list_cable_book,
    list_proxy_routes,
    list_watchdogs,
    probe_proxy_routes,
    run_watchdogs,
    save_cable_entry,
    save_proxy_route,
    save_watchdog,
)
from lannoc_canary_cve import (  # noqa: F401
    _OFFLINE_CVE_DB,
    _canary_accept_loop,
    _canary_bound_ports,
    _canary_cfg_file,
    _canary_hits_file,
    _canary_lock,
    _canary_running,
    _canary_sockets,
    _discover_vlans,
    _fw_file,
    _record_canary_hit,
    clear_canary_hits,
    configure_canary,
    delete_fw_rule,
    get_canary_status,
    get_fw_matrix,
    save_fw_rule,
    scan_cve_radar,
    seed_fw_matrix,
    start_canary_listeners,
    stop_canary_listeners,
)
from lannoc_fed_cam_smart import (  # noqa: F401
    _DEFAULT_PING_TARGETS,
    _POE_CLASS_WATTS,
    _cam_file,
    _changes_file,
    _fed_file,
    _ipv6_file,
    _ping_matrix_file,
    _poe_file,
    _smart_file,
    _store_change_request,
    add_change_request,
    auto_discover_cameras,
    delete_camera,
    delete_change_request,
    delete_fed_site,
    delete_ping_target,
    delete_smart_disk,
    fetch_camera_snapshot,
    get_blame_meter,
    get_ipv6_visualizer,
    get_poe_planner,
    list_cameras,
    list_change_requests,
    list_fed_sites,
    list_ping_matrix,
    list_smart_disks,
    poll_fed_sites,
    run_ping_matrix,
    save_camera,
    save_change_request,
    save_fed_site,
    save_ipv6_config,
    save_ping_target,
    save_poe_switch,
    save_smart_disk,
)
from lannoc_wifi_presence_spot import (  # noqa: F401
    _SPOT_CACHE,
    _fetch_spot_hinta_hours,
    _fire_webhook_best_effort,
    _load_presence_state,
    _presence_log_path,
    _rssi_to_pct,
    _save_presence_state,
    _scan_linux_wifi,
    _scan_topology_router_wifi,
    _scan_unifi_wifi,
    _scan_windows_wifi,
    get_presence_dashboard,
    get_spot_price_config,
    get_spot_price_summary,
    save_presence_member,
    save_spot_price_config,
    scan_wifi_radar,
    toggle_presence_pause,
)
from lannoc_crypto_cmdb import (  # noqa: F401
    WEAK_CIPHER_RE,
    WEAK_SSH_RE,
    _cmdb_req,
    _probe_ssh_host,
    _probe_tls_host,
    get_audio_config,
    get_cmdb_config,
    run_crypto_audit,
    save_audio_config,
    save_cmdb_config,
    sync_cmdb,
    test_cmdb_connection,
)

# =============================================================================
# 2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
# =============================================================================

def _shutdown_file(data_dir: Path) -> Path:
    return data_dir / "v45_shutdown_seqs.json"


def list_shutdown_seqs(data_dir: Path) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    return {"ok": True, "sequences": seqs}


def save_shutdown_seq(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "Sequence name is required"}
    steps_in = payload.get("steps") or []
    if not isinstance(steps_in, list) or not steps_in:
        return {"ok": False, "error": "At least one shutdown step is required"}
    clean_steps = []
    for st in steps_in[:30]:
        if not isinstance(st, dict):
            continue
        clean_steps.append({
            "label": str(st.get("label") or st.get("host") or "Step").strip()[:80],
            "method": str(st.get("method") or "ssh").strip().lower(),
            "host": str(st.get("host") or "").strip(),
            "user": str(st.get("user") or "root").strip(),
            "keyId": str(st.get("keyId") or "").strip(),
            "command": str(st.get("command") or "sudo shutdown -h now").strip()[:240],
            "webhookUrl": str(st.get("webhookUrl") or "").strip(),
            "delaySec": max(0, min(600, int(st.get("delaySec") or 0))),
        })
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    sid = str(payload.get("id") or "").strip() or f"sd-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": sid,
        "name": name,
        "upsThresholdPct": max(5, min(90, int(payload.get("upsThresholdPct") or 20))),
        "enabled": bool(payload.get("enabled", True)),
        "steps": clean_steps,
        "updatedAt": _now_iso(),
    }
    seqs = [s for s in seqs if s.get("id") != sid]
    seqs.append(entry)
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "sequence": entry}


def delete_shutdown_seq(data_dir: Path, seq_id: str) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    if not isinstance(seqs, list):
        seqs = []
    before = len(seqs)
    seqs = [s for s in seqs if s.get("id") != seq_id]
    _write_json(_shutdown_file(data_dir), seqs)
    return {"ok": True, "deleted": before - len(seqs)}


def run_shutdown_seq(data_dir: Path, seq_id: str, dry_run: bool = True) -> Dict[str, Any]:
    seqs = _read_json(_shutdown_file(data_dir), [])
    seq = next((s for s in (seqs if isinstance(seqs, list) else []) if s.get("id") == seq_id), None)
    if not seq:
        return {"ok": False, "error": "Shutdown sequence not found"}
    logs: List[Dict[str, Any]] = []
    for idx, st in enumerate(seq.get("steps") or [], start=1):
        method = st.get("method", "ssh")
        host = st.get("host", "")
        delay = int(st.get("delaySec") or 0)
        if dry_run:
            logs.append({
                "step": idx,
                "label": st.get("label") or host,
                "method": method,
                "host": host,
                "delaySec": delay,
                "status": "dry-run",
                "detail": f"Would run {method} on {host or st.get('webhookUrl', '')} (wait {delay}s)",
            })
            continue
        if delay > 0:
            time.sleep(min(delay, 30))
        if method == "webhook" and st.get("webhookUrl"):
            try:
                req = urllib.request.Request(
                    st["webhookUrl"],
                    data=json.dumps({"event": "lan_noc_graceful_shutdown", "sequence": seq["name"], "step": st.get("label")}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=8) as resp:
                    logs.append({"step": idx, "label": st.get("label"), "status": "ok", "detail": f"HTTP {resp.status}"})
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label"), "status": "error", "detail": str(exc)})
        else:
            try:
                from lannoc_automation import run_remote_console  # type: ignore
                res = run_remote_console(
                    data_dir,
                    mode="ssh",
                    host=host,
                    user=st.get("user") or "root",
                    port=22,
                    key_id=st.get("keyId") or "",
                    script=st.get("command") or "sudo shutdown -h now",
                )
                logs.append({
                    "step": idx,
                    "label": st.get("label") or host,
                    "status": "ok" if res.get("exitCode") == 0 else "error",
                    "detail": (res.get("stdout") or res.get("stderr") or f"exit {res.get('exitCode')}")[:200],
                })
            except Exception as exc:
                logs.append({"step": idx, "label": st.get("label") or host, "status": "error", "detail": str(exc)})
    return {"ok": True, "sequence": seq["name"], "dryRun": bool(dry_run), "executedAt": _now_iso(), "steps": logs}



# =============================================================================
# 5. Local AI / Ollama Z9 Copilot (Optional, 100% Local)
# =============================================================================

def _ai_file(data_dir: Path) -> Path:
    return data_dir / "v45_ai_copilot.json"


_DEFAULT_AI_CFG = {
    "enabled": False,
    "provider": "ollama",
    "baseUrl": "http://127.0.0.1:11434",
    "model": "llama3.2",
    "apiKey": "",
    "systemPrompt": "You are Z9 Control Center Copilot, a concise local network operations assistant. Answer using the provided live LAN topology, events, and monitor context.",
    "includeContext": True,
    "responseLanguage": "auto",
    "summarizeTerminalSessions": False,
}

_AI_LANG_NAMES: Dict[str, str] = {
    "en": "English", "fi": "Finnish", "sv": "Swedish", "de": "German",
    "fr": "French", "es": "Spanish", "pt": "Portuguese", "it": "Italian",
    "nl": "Dutch", "da": "Danish", "nb": "Norwegian", "is": "Icelandic",
    "pl": "Polish", "cs": "Czech", "sk": "Slovak", "sl": "Slovenian",
    "hu": "Hungarian", "et": "Estonian", "lv": "Latvian", "lt": "Lithuanian",
    "el": "Greek", "bg": "Bulgarian", "uk": "Ukrainian", "sr": "Serbian",
    "sq": "Albanian", "ga": "Irish", "mt": "Maltese", "hi": "Hindi",
    "th": "Thai", "ko": "Korean", "ja": "Japanese",
}


def resolve_ai_language_instruction(resp_lang: str, ui_lang: str = "en") -> str:
    code = str(resp_lang or "auto").strip().lower()
    if code in ("", "auto"):
        code = str(ui_lang or "en").strip().lower()
    name = _AI_LANG_NAMES.get(code)
    if not name:
        return ""
    if code == "en":
        return "LANGUAGE RULE: Always write all responses, labels, titles, and summaries in English. Never switch to an unrelated language."
    return (
        f"LANGUAGE RULE: The user's configured language is {name}. "
        f"Always write all responses, flow names, node labels, and summaries strictly in {name} "
        f"(only fall back to English if the user explicitly writes their prompt in English). "
        f"Never guess or switch to any other unrelated language (such as Italian, Spanish, or French)."
    )


def get_ai_config(data_dir: Path, redact: bool = True) -> Dict[str, Any]:
    raw = _read_json(_ai_file(data_dir), {})
    cfg = dict(_DEFAULT_AI_CFG)
    if isinstance(raw, dict):
        cfg.update(raw)
    if redact:
        has_key = bool(str(cfg.get("apiKey") or "").strip())
        cfg["hasApiKey"] = has_key
        cfg["apiKeyMasked"] = _mask_secret(cfg.get("apiKey", ""))
        cfg["apiKey"] = ""
    return {"ok": True, "config": cfg}


def save_ai_config(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_ai_config(data_dir, redact=False)["config"]
    cur["enabled"] = bool(payload.get("enabled", cur.get("enabled", False)))
    cur["provider"] = str(payload.get("provider") or cur.get("provider") or "ollama").strip().lower()
    if cur["provider"] not in ("ollama", "openai"):
        cur["provider"] = "ollama"
    cur["baseUrl"] = str(payload.get("baseUrl") or cur.get("baseUrl") or "http://127.0.0.1:11434").strip().rstrip("/")
    cur["model"] = str(payload.get("model") or cur.get("model") or "llama3.2").strip()
    if payload.get("clearApiKey"):
        cur["apiKey"] = ""
    elif str(payload.get("apiKey") or "").strip():
        cur["apiKey"] = str(payload["apiKey"]).strip()
    if "systemPrompt" in payload:
        cur["systemPrompt"] = str(payload.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]).strip()[:1200]
    if "includeContext" in payload:
        cur["includeContext"] = bool(payload["includeContext"])
    if "summarizeTerminalSessions" in payload:
        cur["summarizeTerminalSessions"] = bool(payload["summarizeTerminalSessions"])
    if "responseLanguage" in payload:
        rl = str(payload.get("responseLanguage") or "auto").strip().lower()
        cur["responseLanguage"] = rl if (rl == "auto" or rl in _AI_LANG_NAMES) else "auto"
    _write_json(_ai_file(data_dir), cur)
    return get_ai_config(data_dir, redact=True)


def list_ai_models(
    data_dir: Path, base_url: Optional[str] = None, provider: Optional[str] = None, api_key: Optional[str] = None
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    prov = (provider or cfg["provider"]).strip().lower()
    url = (base_url or cfg["baseUrl"]).strip().rstrip("/")
    key = _resolve_secret(api_key if api_key else cfg.get("apiKey", ""))
    headers = {"Accept": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        endpoint = f"{url}/api/tags" if prov == "ollama" else f"{url}/v1/models"
        req = urllib.request.Request(endpoint, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
        if prov == "ollama":
            models = [m.get("name") for m in (data.get("models") or []) if m.get("name")]
        else:
            models = [m.get("id") for m in (data.get("data") or []) if m.get("id")]
        return {"ok": True, "models": models, "provider": prov, "baseUrl": url}
    except Exception as exc:
        return {"ok": False, "error": f"Could not reach {prov} at {url}: {exc}", "models": []}


def _build_noc_context(data_dir: Path, topology_path: Path, history_path: Path) -> str:
    nodes = _load_topology_nodes(topology_path)
    online = [n for n in nodes if n.get("online", True) is not False]
    offline = [n for n in nodes if n.get("online") is False]
    off_list = ", ".join(f"{n.get('label') or n.get('id')} ({n.get('ip') or 'no-ip'})" for n in offline[:20]) or "None"
    port_nodes = []
    for n in nodes:
        svcs = n.get("services") or []
        if svcs:
            ports = ",".join(str(s.get("port") or s.get("name") or "") for s in svcs[:8])
            port_nodes.append(f"{n.get('label') or n.get('ip')}[{ports}]")
    hist = _read_json(history_path, {})
    events = (hist.get("events") or [])[-12:] if isinstance(hist, dict) else []
    ev_lines = "; ".join(f"{e.get('kind')}:{e.get('label') or e.get('nodeId')}({e.get('ts', '')[:16]})" for e in events) or "None"
    pr = list_proxy_routes(data_dir, topology_path)
    wd = list_watchdogs(data_dir)
    return (
        f"LIVE Z9 Control Center CONTEXT ({_now_iso()}):\n"
        f"- Total devices: {len(nodes)} (Online: {len(online)}, Offline: {len(offline)})\n"
        f"- Offline devices: {off_list}\n"
        f"- Devices with monitored services/ports: {', '.join(port_nodes[:25]) or 'None'}\n"
        f"- Recent network events: {ev_lines}\n"
        f"- Reverse-proxy routes: {pr['total']} total, {pr['dangling']} dangling\n"
        f"- Synthetic watchdogs: {wd['total']} total, {wd['passing']} passing, {wd['failing']} failing\n"
    )


def _ai_request(prov: str, url: str, model: str, key: str, chat_msgs: List[Dict[str, str]], timeout: int = 180) -> str:
    """One chat completion against Ollama (/api/chat) or an OpenAI-compatible server; returns the reply text."""
    headers = {"Content-Type": "application/json", "User-Agent": "LAN-NOC/4.5"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if prov == "ollama":
        endpoint = f"{url}/api/chat"
        payload_obj = {"model": model, "messages": chat_msgs, "stream": False, "think": False}
        req = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "ignore"))
        except urllib.error.HTTPError as he:
            if he.code == 400:
                payload_obj.pop("think", None)
                req2 = urllib.request.Request(endpoint, data=json.dumps(payload_obj).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req2, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8", "ignore"))
            else:
                raise
        return (data.get("message") or {}).get("content") or ""
    endpoint = f"{url}/v1/chat/completions"
    body = json.dumps({"model": model, "messages": chat_msgs, "temperature": 0.2}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "ignore"))
    choices = data.get("choices") or []
    return ((choices[0].get("message") or {}).get("content") or "") if choices else ""


def ai_complete(data_dir: Path, system: str, user: str, ui_lang: str = "en", timeout: int = 180) -> Dict[str, Any]:
    """A single task for the configured Local AI (no NOC context, no chat history), e.g. a session summary."""
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI is switched off. Enable it in Settings → Local AI & Copilot."}
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    msgs = [{"role": "system", "content": "\n\n".join(x for x in (system, lang_instr) if x)}, {"role": "user", "content": user}]
    t0 = time.monotonic()
    try:
        reply = _ai_request(cfg["provider"], cfg["baseUrl"].rstrip("/"), cfg["model"], _resolve_secret(cfg.get("apiKey", "")), msgs, timeout=timeout)
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({cfg['provider']} @ {cfg['baseUrl']}): {exc}"}
    return {"ok": True, "reply": (reply or "").strip(), "model": cfg["model"], "provider": cfg["provider"], "latencyMs": int((time.monotonic() - t0) * 1000)}


def chat_ai_copilot(
    data_dir: Path,
    topology_path: Optional[Path],
    history_path: Optional[Path],
    prompt: str,
    messages: Optional[List[Dict[str, str]]] = None,
    ui_lang: str = "en",
) -> Dict[str, Any]:
    cfg = get_ai_config(data_dir, redact=False)["config"]
    if not cfg.get("enabled"):
        return {"ok": False, "error": "Local AI / Ollama Copilot is disabled. Enable it in Settings → AI / Ollama Copilot."}
    q = str(prompt or "").strip()
    if not q:
        return {"ok": False, "error": "Prompt is empty"}
    prov = cfg["provider"]
    url = cfg["baseUrl"].rstrip("/")
    model = cfg["model"]
    key = _resolve_secret(cfg.get("apiKey", ""))
    sys_prompt = cfg.get("systemPrompt") or _DEFAULT_AI_CFG["systemPrompt"]
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    # Callers that bring their own context (e.g. the post-mortem) pass no paths.
    ctx_summary = (_build_noc_context(data_dir, topology_path, history_path)
                   if cfg.get("includeContext", True) and topology_path and history_path else "")
    full_sys = "\n\n".join(p for p in (sys_prompt, lang_instr, ctx_summary) if p).strip()

    chat_msgs: List[Dict[str, str]] = [{"role": "system", "content": full_sys}]
    if isinstance(messages, list):
        for m in messages[-8:]:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content"):
                chat_msgs.append({"role": m["role"], "content": str(m["content"])[:2000]})
    chat_msgs.append({"role": "user", "content": q[:3000]})

    t0 = time.monotonic()
    try:
        reply = _ai_request(prov, url, model, key, chat_msgs)
        return {
            "ok": True,
            "reply": reply.strip() or "(Empty response from model)",
            "model": model,
            "provider": prov,
            "latencyMs": int((time.monotonic() - t0) * 1000),
        }
    except Exception as exc:
        return {"ok": False, "error": f"AI request failed ({prov} @ {url}): {exc}"}



# ── 6. Automated Incident Post-Mortem Generator ──────────────────────────────

def _postmortems_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v49_postmortems.json"


def list_postmortems(data_dir: Path) -> list[dict[str, Any]]:
    p = _postmortems_path(data_dir)
    if not p.is_file():
        return []
    try:
        arr = json.loads(p.read_text(encoding="utf-8"))
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def generate_postmortem(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    body: dict[str, Any],
) -> dict[str, Any]:
    title = str(body.get("title") or "Network Outage Post-Mortem").strip()[:120]
    node_id = str(body.get("nodeId") or "").strip()
    duration_min = max(1, int(body.get("durationMin") or 15))
    summary = str(body.get("summary") or "").strip()
    use_ollama = bool(body.get("useOllama", False))

    nodes = (topology or {}).get("nodes") or []
    edges = (topology or {}).get("edges") or []
    node_map = {str(n.get("id")): n for n in nodes}
    root_node = node_map.get(node_id) or next((n for n in nodes if str(n.get("label") or "").lower() == node_id.lower()), None)
    root_label = str((root_node or {}).get("label") or node_id or "WAN / Core Gateway")
    root_ip = str((root_node or {}).get("ip") or "-")

    # Compute downstream impact via BFS
    adj: dict[str, list[str]] = {}
    for e in edges:
        a, b = str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")
        if a and b:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    affected: list[str] = []
    if root_node:
        rid = str(root_node.get("id"))
        for nb in adj.get(rid, [])[:12]:
            if nb in node_map:
                affected.append(f"{node_map[nb].get('label') or nb} ({node_map[nb].get('ip') or '-'})")

    sla_impact = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)
    ai_note = ""
    if use_ollama:
        try:
            q = f"Write a concise 3-bullet root-cause and prevention post-mortem summary for an outage on {root_label} ({root_ip}) lasting {duration_min} minutes. Context: {summary}"
            res = chat_ai_copilot(data_dir, None, None, q)
            ai_note = str(res.get("reply") or "").strip() if res.get("ok") else f"(AI unavailable: {res.get('error')})"
        except Exception as exc:
            ai_note = f"(AI unavailable: {exc})"

    brand_name = "Z9 Control Center"
    brand_logo_html = ""
    try:
        from lannoc_msp import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "Z9 Control Center"
            if br.get("reportLogoUrl"):
                brand_logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:48px;max-width:260px;object-fit:contain;vertical-align:middle;margin-right:12px" />'
    except Exception:
        pass

    now_iso = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    md_lines = [
        f"# {title}",
        f"- **Generated by**: {brand_name} ({now_iso})",
        f"- **Primary Device**: {root_label} (`{root_ip}`)",
        f"- **Duration**: {duration_min} minutes",
        f"- **Monthly SLA Impact**: {sla_impact}%",
        "",
        "## Executive Summary",
        summary or f"Connectivity interruption detected on {root_label} (`{root_ip}`) lasting approximately {duration_min} minutes before recovery.",
        "",
        "## Neighbor / Downstream Devices Impacted",
        *(["- " + a for a in affected] if affected else ["- No adjacent downstream nodes mapped."]),
        "",
        "## Timeline",
        f"- **T+0m**: Alert triggered for {root_label}",
        f"- **T+{max(1, duration_min // 3)}m**: Diagnostics / automated recovery flow evaluated",
        f"- **T+{duration_min}m**: Service restored and reachability verified",
        "",
        "## Follow-Up Action Items",
        "- [ ] Verify redundant uplink / failover path in Chaos Simulator",
        "- [ ] Review device runbook & Self-Healing Automation Flow",
        "- [ ] Confirm alerting / ticketing escalation thresholds",
    ]
    if ai_note:
        md_lines += ["", "## Local AI Root-Cause Analysis", ai_note]

    markdown = "\n".join(md_lines)
    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:820px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
.meta{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0}}
.box{{background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:14px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{brand_logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_iso)}</div></div></div>
<div class="meta"><div class="box"><b>Device</b><br>{_html.escape(root_label)} ({_html.escape(root_ip)})</div><div class="box"><b>Duration</b><br>{duration_min} min</div><div class="box"><b>30-Day SLA Impact</b><br>{sla_impact}%</div></div>
<pre>{_html.escape(markdown)}</pre></body></html>"""

    rec = {
        "id": "pm_" + secrets.token_hex(4),
        "title": title,
        "device": root_label,
        "ip": root_ip,
        "durationMin": duration_min,
        "slaImpactPct": sla_impact,
        "createdAt": now_iso,
        "markdown": markdown,
        "html": html_doc,
    }
    arr = list_postmortems(data_dir)
    arr.insert(0, rec)
    _postmortems_path(data_dir).write_text(json.dumps(arr[:30], indent=2), encoding="utf-8")
    return {"ok": True, "postmortem": rec}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v45_shutdown_list(req: Any) -> None:
    req.send(200, list_shutdown_seqs(req.data_dir))


def route_v45_shutdown_save(req: Any) -> None:
    req.send(200, save_shutdown_seq(req.data_dir, req.body()))


def route_v45_shutdown_delete(req: Any) -> None:
    req.send(200, delete_shutdown_seq(req.data_dir, str(req.body().get("id") or "")))


def route_v45_shutdown_run(req: Any) -> None:
    body = req.body()
    req.send(200, run_shutdown_seq(req.data_dir, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True))))


def route_v45_ai_config_get(req: Any) -> None:
    req.send(200, get_ai_config(req.data_dir, redact=True))


def route_v45_ai_config_save(req: Any) -> None:
    req.send(200, save_ai_config(req.data_dir, req.body()))


def route_v45_ai_models(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, list_ai_models(
        req.data_dir,
        base_url=body.get("baseUrl"),
        provider=body.get("provider"),
        api_key=body.get("apiKey"),
    ))


def route_v45_ai_chat(req: Any) -> None:
    body = req.body()
    saved_ai = req.settings()
    ui_lang = str(body.get("lang") or (saved_ai.get("uiPreferences") or {}).get("lang") or "en")
    req.send(200, chat_ai_copilot(
        req.data_dir,
        req.topology_path(),
        req.data_dir / "history.json",
        str(body.get("prompt") or ""),
        messages=body.get("messages"),
        ui_lang=ui_lang,
    ))


def route_v49_postmortem_list(req: Any) -> None:
    req.send(200, {"ok": True, "postmortems": list_postmortems(req.data_dir)})


def route_v49_postmortem_generate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, generate_postmortem(req.settings(), req.topology(), req.data_dir, body))


ROUTES = [
    ("GET", "/api/v45/shutdown-seqs", route_v45_shutdown_list, "flows"),
    ("POST", "/api/v45/shutdown-seqs", route_v45_shutdown_save, "flows"),
    ("POST", "/api/v45/shutdown-seqs/delete", route_v45_shutdown_delete, "flows"),
    ("POST", "/api/v45/shutdown-seqs/run", route_v45_shutdown_run, "flows"),
    ("GET", "/api/v45/ai/config", route_v45_ai_config_get, None),
    ("POST", "/api/v45/ai/config", route_v45_ai_config_save, None),
    ("POST", "/api/v45/ai/models", route_v45_ai_models, None),
    ("POST", "/api/v45/ai/chat", route_v45_ai_chat, None),
    ("GET", "/api/v49/postmortem/list", route_v49_postmortem_list, "ops_radars"),
    ("POST", "/api/v49/postmortem/generate", route_v49_postmortem_generate, "ops_radars"),
]

