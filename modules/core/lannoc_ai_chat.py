"""The chat with the local AI (/api/v45/ai/chat), with what it is told about the network."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import exact_now_iso, first_node_ip, is_node_online, KeyedError, node_ports, read_json as _read_json
from lannoc_local_ai import _ai_in_use, _ask_configured, resolve_ai_language_instruction
from lannoc_proxy_routes import list_proxy_routes
from lannoc_watchdogs import list_watchdogs


def _build_noc_context(data_dir: Path, topology: Dict[str, Any], history_path: Path) -> str:
    nodes = [n for n in topology.get("nodes") or [] if isinstance(n, dict)]
    online = [n for n in nodes if is_node_online(n)]
    offline = [n for n in nodes if n.get("online") is False]
    off_list = ", ".join(f"{n.get('label') or n.get('id')} ({first_node_ip(n) or 'no-ip'})" for n in offline[:20]) or "None"
    port_nodes = []
    for n in nodes:
        ports = node_ports(n)
        if ports:
            port_nodes.append(f"{n.get('label') or first_node_ip(n)}[{','.join(map(str, ports[:12]))}]")
    hist = _read_json(history_path, {})
    events = (hist.get("events") or [])[:12] if isinstance(hist, dict) else []
    ev_lines = "; ".join(f"{e.get('kind')}:{e.get('label') or e.get('nodeId')}({e.get('ts', '')[:16]})" for e in events) or "None"
    pr = list_proxy_routes(data_dir, nodes=nodes)
    wd = list_watchdogs(data_dir)
    return (
        f"LIVE Z9 Control Center CONTEXT ({exact_now_iso()}):\n"
        f"- Total devices: {len(nodes)} (Online: {len(online)}, Offline: {len(offline)}, Not checked: {len(nodes) - len(online) - len(offline)})\n"
        f"- Offline devices: {off_list}\n"
        f"- Devices with open ports: {', '.join(port_nodes[:25]) or 'None'}\n"
        f"- Recent network events: {ev_lines}\n"
        f"- Reverse-proxy routes: {pr['total']} total, {pr['dangling']} dangling\n"
        f"- Synthetic watchdogs: {wd['total']} total, {wd['passing']} passing, {wd['failing']} failing\n"
    )


def chat_ai_copilot(
    data_dir: Path,
    topology: Optional[Dict[str, Any]],
    history_path: Optional[Path],
    prompt: str,
    messages: Optional[List[Dict[str, str]]] = None,
    ui_lang: str = "en",
) -> Dict[str, Any]:
    cfg = _ai_in_use(data_dir)
    q = str(prompt or "").strip()
    if not q:
        raise KeyedError("errFillIn", "Fill in the field first.")
    sys_prompt = cfg["systemPrompt"]
    lang_instr = resolve_ai_language_instruction(cfg.get("responseLanguage", "auto"), ui_lang=ui_lang)
    # Callers that bring their own context (e.g. the post-mortem) pass no map.
    ctx_summary = (_build_noc_context(data_dir, topology, history_path)
                   if cfg.get("includeContext", True) and topology is not None and history_path else "")
    full_sys = "\n\n".join(p for p in (sys_prompt, lang_instr, ctx_summary) if p).strip()

    before = [{"role": m["role"], "content": str(m["content"])[:2000]} for m in (messages[-8:] if isinstance(messages, list) else [])
              if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")]
    if before and before[-1] == {"role": "user", "content": q[:2000]}:
        before.pop()  # the page sent the question with the earlier messages too
    return _ask_configured(cfg, [{"role": "system", "content": full_sys}, *before, {"role": "user", "content": q[:3000]}])


def route_v45_ai_chat(req: Any) -> None:
    body = req.body()
    saved_ai = req.settings()
    ui_lang = str(body.get("lang") or (saved_ai.get("uiPreferences") or {}).get("lang") or "en")
    req.send(200, chat_ai_copilot(
        req.data_dir,
        req.topology(),
        req.data_dir / "history.json",
        str(body.get("prompt") or ""),
        messages=body.get("messages"),
        ui_lang=ui_lang,
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v45/ai/chat", route_v45_ai_chat, None),
]
