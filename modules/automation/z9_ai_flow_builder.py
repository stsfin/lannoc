"""AI Build: writes a flow from a description, with the local AI or by keywords."""
from __future__ import annotations

import json
import re
import secrets
import urllib.parse
from typing import Any

from z9_common import KeyedError, to_float
from z9_flow_scheduler import _cron_expr
from z9_local_ai import _ai_error, _call_local_llm, _no_answer, set_v51_data_dir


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


def _prompt_time(prompt: str) -> tuple[int, int] | None:
    """The time of day stated in a prompt ("at 7", "18:30", "7:30pm", "klo 6.15") as (hour, minute), or None."""
    low = str(prompt or "").lower()
    m = (re.search(r"\b(?:at|klo|kello)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?\b", low)
         or re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
         or re.search(r"\b(\d{1,2}):(\d{2})()\b", low))
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and hour < 12:
        hour += 12
    elif m.group(3) == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    return hour, minute


# Every block of the page and the settings that it reads (the list in z9-flow-blocks.js; a test compares the two).
FLOW_BLOCKS: dict[str, tuple[str, ...]] = {
    "trigger_offline": ("target", "offlineMin"), "trigger_latency": ("target", "ms"), "trigger_cron": ("cron",), "trigger_spot_price": ("centsKwh",),
    "trigger_presence": ("target", "event"), "trigger_ups_battery": ("thresholdPct",), "trigger_ssl_expiry": ("daysLeft",), "trigger_webhook": (),
    "trigger_rmm_endpoint": ("agentId", "condition", "serviceName"), "trigger_snmp_trap": ("oidPrefix", "source", "minSeverity", "contains"),
    "trigger_win_event": ("agentId", "logName", "eventId", "level", "contains"),
    "pull_itglue": ("resource", "filter"), "pull_cmdb": ("provider",), "pull_rmm": (), "pull_tickets": (),
    "logic_if": ("field", "op", "value", "negate"), "logic_and_or": ("mode", "negate", "rules"), "logic_maint": ("target",), "logic_time_window": ("startHHMM", "endHHMM"),
    "logic_delay": ("delaySec",), "logic_ping": ("host", "port"), "logic_http_check": ("url", "expectStatus"), "logic_map_fields": ("mapSubject", "mapBody"),
    "logic_circuit_breaker": ("maxPerHour", "cooldownSec"), "logic_approval": ("prompt",), "logic_rmm_wait": ("agentId", "serviceName", "timeoutSec"),
    "act_bash_ssh": ("host", "user", "port", "keyId", "script", "maxRuntimeSec"), "act_powershell": ("psMode", "host", "user", "port", "keyId", "script", "maxRuntimeSec"), "act_ansible": ("playbook", "limit", "maxRuntimeSec"),
    "act_rmm_script": ("agentId", "shell", "script"), "rmm_check_disk": ("agentId", "drive", "min_free_pct"), "rmm_clear_temp": ("agentId", "older_than_days"),
    "rmm_restart_service": ("agentId", "service_name", "wait_seconds"), "rmm_branch": ("field", "op", "value"), "rmm_open_ticket": ("subject", "priority", "checklist"),
    "act_semaphore": ("templateId",), "act_plug": ("plug", "offSec"), "act_docker": ("container",), "act_proxmox": ("vmid",), "act_wol": ("mac",),
    "act_http_webhook": ("url", "method", "body"), "act_ticket": ("subject", "priority", "description", "checklist"), "act_postmortem": ("title", "durationMin"),
    "act_itglue_sync": (), "act_cmdb_sync": (), "act_jsm_assets_sync": (), "act_ai_analyze": ("mode", "instruction", "input"),
    "cmdb_lookup": ("query",),
    "cmdb_create": ("name", "itemType", "owner", "technical", "team", "stage", "notes"),
    "cmdb_update": ("key", "owner", "technical", "team", "stage", "notes", "specName", "specValue", "configName", "configValue", "needKey", "needRel"),
    "act_plugin_block": ("pluginId", "blockId", "input"), "act_quarantine": ("target", "reason"), "act_subflow": ("flowId",),
    "notify_alert": ("message",), "act_email": ("to", "subject", "body"), "notify_audio": ("kind", "message"),
}
_ENDPOINT_CONDITIONS = ("agent_offline", "service_down", "disk_full", "cpu_high")
_BLOCK_HINTS = (
    "trigger_offline: a device on the network is offline, down or does not answer. trigger_rmm_endpoint: only for an endpoint (a computer with the Z9 agent) or a service on it. "
    "For an event that no trigger names, such as a failed backup, use trigger_webhook. act_plug: restart a device through its smart plug; offSec is how long it has no power, 10 unless stated. "
    "act_bash_ssh: a command on another computer over SSH. notify_alert: a notification or push message; act_email only when the user asks for an email. act_ticket: open a ticket. "
    'trigger_presence event: "arrived" or "departed". trigger_rmm_endpoint condition: "agent_offline", "service_down", "disk_full" or "cpu_high"; an empty agentId means any endpoint. '
    'logic_if and rmm_branch op: "==", "!=", "contains", ">", "<"; field: "prev.output" or "exit_code". logic_and_or mode: "AND" or "OR"; rules: [{"field","op","value"}]. '
    'act_ai_analyze mode: "triage", "extract" or "summarize". priority: "low", "medium", "high" or "critical". '
    "pull_itglue and pull_cmdb read nothing yet, and act_quarantine only adds to a list: use them only when asked by name. "
)

# Settings that name something of this network. A model cannot know them.
_NAMED_SETTINGS = ("target", "host", "url", "limit", "source", "plug", "to", "agentId", "keyId", "user", "playbook", "container", "vmid", "templateId",
                   "flowId", "pluginId", "blockId", "serviceName", "service_name")


def _only_what_was_said(cfg: dict[str, Any], prompt: str) -> dict[str, Any]:
    """Leaves empty what the description does not say: addresses, names and IDs that the model made up."""
    low, out = prompt.lower(), dict(cfg)
    for k, v in cfg.items():
        said = str(v or "").strip().lower()
        if k == "mac":
            if not (re.fullmatch(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", said) and said in low):
                out[k] = ""
        elif k in _NAMED_SETTINGS and said:
            name = (urllib.parse.urlsplit(said).hostname or said) if k == "url" else re.sub(r"\.ya?ml$", "", said)
            if name not in low:
                out[k] = ""
    return out


def _flow_from_answer(answer: str, prompt: str) -> tuple[dict[str, Any] | None, str]:
    """(flow, "") or (None, what is wrong with the answer)."""
    m = re.search(r"\{.*\}", answer, re.S)
    try:
        flow = json.loads(m.group(0)) if m else None
    except ValueError:
        flow = None
    nodes = flow.get("nodes") if isinstance(flow, dict) else None
    if not isinstance(nodes, list) or not nodes or not all(isinstance(n, dict) for n in nodes):
        return None, "The answer was not the JSON object that was asked for."
    unknown = sorted({str(n.get("type")) for n in nodes if n.get("type") not in FLOW_BLOCKS})
    if unknown:
        return None, f"These types do not exist: {', '.join(unknown)}. Use only the allowed types."
    for n in nodes:
        cfg = n["cfg"] = _only_what_was_said(n["cfg"], prompt) if isinstance(n.get("cfg"), dict) else {}
        if n["type"] == "trigger_rmm_endpoint" and cfg.get("condition") not in _ENDPOINT_CONDITIONS:
            return None, f"trigger_rmm_endpoint has no condition {cfg.get('condition')}. Use one of {', '.join(_ENDPOINT_CONDITIONS)}, or trigger_webhook."
        if n["type"] == "act_plug" and (to_float(cfg.get("offSec")) or 0) < 2:
            cfg["offSec"] = 10
    return flow, ""


_PROMPT_DAYS = (("weekday", "1-5"), ("arkipäiv", "1-5"), ("arkisin", "1-5"), ("weekend", "6,0"), ("viikonlop", "6,0"),
                ("monday", "1"), ("maanantai", "1"), ("tuesday", "2"), ("tiistai", "2"), ("wednesday", "3"), ("keskiviikko", "3"),
                ("thursday", "4"), ("torstai", "4"), ("friday", "5"), ("perjantai", "5"), ("saturday", "6"), ("lauantai", "6"),
                ("sunday", "0"), ("sunnuntai", "0"))


def _prompt_has_schedule(prompt: str) -> bool:
    low = str(prompt or "").lower()
    return bool(_prompt_time(low) or _prompt_names_days(low))


def _prompt_names_days(low: str) -> bool:
    """"every day", "nightly", "arkisin": not "every device" or "a device that …" ("laite, joka …")."""
    return bool(any(k in low for k, _ in _PROMPT_DAYS)
                or re.search(r"\bevery\s+(?:other\s+)?(?:\d+\s*(?:min|hour|h\b)|minute|hour|day|night|morning|evening|afternoon|week|month)", low)
                or re.search(r"\b(?:cron|daily|nightly|mornings?|hourly|weekly|monthly)\b", low)
                or re.search(r"\b(?:päivittäin|tunneittain|viikoittain|kuukausittain|öisin|aamuisin|iltaisin)\b", low)
                or re.search(r"\bjoka\s+(?:toinen\s+)?(?:päivä|yö|aamu|ilta|tunti|viikko|kuukausi|minuutti)", low))


def _cron_from_prompt(prompt: str) -> str:
    """A cron from the prompt: "every N minutes", "hourly", or a time of day (08:00 if none) on the days it names
    (weekdays, weekends, a day name, "monthly" = the 1st, "weekly" = Monday)."""
    low = str(prompt or "").lower()
    m = re.search(r"\bevery\s+(\d+)\s*min", low)
    if m and 1 <= int(m.group(1)) <= 59:
        return f"*/{int(m.group(1))} * * * *"
    if "hourly" in low or "every hour" in low:
        return "0 * * * *"
    hour, minute = _prompt_time(low) or (8, 0)
    dow = next((v for k, v in _PROMPT_DAYS if k in low), "*")
    dom = "1" if ("monthly" in low or "every month" in low) else "*"
    if dow == "*" and dom == "*" and "weekly" in low:
        dow = "1"
    return f"{minute} {hour} {dom} * {dow}"


def _cron_with_prompt_time(expr: str, prompt: str) -> str:
    """Small models get the hour or minute wrong now and then ("18:30" -> "30 17"). When the prompt states a time and the
    model's minute and hour are plain numbers, the prompt's time is used; the model's days, months and weekdays stay."""
    t = _prompt_time(prompt)
    parts = expr.split()
    if not t or len(parts) != 5 or not (parts[0].isdigit() and parts[1].isdigit()):
        return expr
    return " ".join([str(t[1]), str(t[0])] + parts[2:])


def generate_flow_from_prompt(saved: dict[str, Any], prompt: str, lang: str = "") -> dict[str, Any]:
    p = str(prompt or "").strip()
    if not p:
        raise ValueError("Describe the automation flow you want to build")
    sys_p = (
        "You build Z9 Control Center visual automation flows as strict JSON ONLY: "
        '{"name":"...","nodes":[{"id":"n1","type":"...","label":"...","x":40,"y":120,"cfg":{}}],"edges":[{"from":"n1","to":"n2","branch":"ok"}]}. '
        "An edge has the branch \"ok\" or \"fail\" of the block it leaves. The only allowed types, each with the settings of its cfg: "
        + ", ".join(f"{k} {{{','.join(v)}}}" for k, v in FLOW_BLOCKS.items()) + ". "
        "trigger_cron: standard 5-field cron syntax \"minute hour day-of-month month day-of-week\", no seconds field; times are the user's local 24-hour time exactly as written, never convert time zones; e.g. \"15 3 1 * *\" = 03:15 on the 1st of every month. "
        + _BLOCK_HINTS +
        "Never make up an address, a host name, an ID or a file name: leave a setting that the user did not state empty (\"\")."
    )
    ask = f"Build a Z9 Control Center flow for: {p}"
    # The first answer after a pause takes long: the server loads the model first.
    ans, src = _call_local_llm(saved, sys_p, ask, timeout=90, lang=lang, json_only=True)
    flow_obj, wrong = _flow_from_answer(ans, p) if ans else (None, "")
    if wrong:  # small models invent a block name now and then: one more try, told what was wrong
        again, src2 = _call_local_llm(saved, sys_p, f"{ask}\n\nYour last answer could not be used. {wrong}\nLast answer:\n{ans[:4000]}", timeout=90, lang=lang, json_only=True)
        flow_obj = _flow_from_answer(again, p)[0] if again else None
        src = src2 if flow_obj else _no_answer("fallback_invalid_answer", KeyedError("aiErrBadFlow", "The AI did not give a usable flow."))  # the model answered, but not with a usable flow: say so, not the model's name

    if not flow_obj:
        # Without a model: whole words of the description decide, in English and Finnish. What it does not state stays empty.
        low = p.lower()
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        def _add(nt: str, lbl: str, cfg: dict[str, Any]) -> None:
            nid = f"n{len(nodes) + 1}"
            if nodes:
                edges.append({"from": nodes[-1]["id"], "to": nid, "branch": "ok"})
            nodes.append({"id": nid, "type": nt, "label": lbl, "x": 30 + 240 * len(nodes), "y": 120, "cfg": cfg})

        def _has(words: str) -> bool:
            return bool(re.search(rf"\b(?:{words})\b", low))

        ip = next(iter(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", p)), "")
        days = _prompt_names_days(low)
        if _has(r"spot|electricity prices?|power prices?|kwh|pörssisähkö\w*|sähkön hin\w*"):
            _add("trigger_spot_price", "Spot-Price Spike", {"centsKwh": 25})
        elif days:
            _add("trigger_cron", "Scheduled Trigger", {"cron": _cron_from_prompt(p)})
        elif _has(r"ups|batter(?:y|ies)|akku|akun"):
            _add("trigger_ups_battery", "UPS Low Battery", {"thresholdPct": 20})
        elif _has(r"ssl|tls|cert(?:ificate)?s?|varmen\w*|varmenteet|sertifikaat\w*"):
            _add("trigger_ssl_expiry", "SSL / Cipher Alert", {"daysLeft": 14})
        elif _has(r"disk (?:is |gets |runs )?(?:almost )?full|low disk(?: space)?|levy (?:on |tulee )?(?:melkein )?täynnä"):
            _add("trigger_rmm_endpoint", "RMM Endpoint Alert", {"agentId": "", "condition": "disk_full", "serviceName": ""})
        elif _has(r"latency|slow|viive\w*|hidas\w*"):
            _add("trigger_latency", "High Latency", {"target": ip, "ms": 150})
        elif _has(r"offline|down|unreachable|stops? (?:answering|responding)|does(?: not|n't) (?:answer|respond)|alhaalla|sammuu|ei vastaa|lakkaa vastaamasta|katoaa verkosta"):
            _add("trigger_offline", "Device Offline", {"target": ip, "offlineMin": 2})
        elif _has(r"presence|arrives?|comes? home|gets? home|leaves?(?: home)?|departs?|saapuu|tulee kotiin|lähtee(?: kotoa)?"):
            _add("trigger_presence", "Presence Event", {"target": "", "event": "departed" if _has(r"leaves?|departs?|lähtee") else "arrived"})
        elif _has(r"snmp"):
            _add("trigger_snmp_trap", "SNMP Trap Received", {"oidPrefix": "", "source": ip, "minSeverity": "warn", "contains": ""})
        elif _prompt_has_schedule(p):
            _add("trigger_cron", "Scheduled Trigger", {"cron": _cron_from_prompt(p)})
        else:  # nothing Z9 watches itself: whatever knows of it can call
            _add("trigger_webhook", "Inbound Webhook", {})

        if _has(r"ai|ollama|triage|analy[sz]\w*|tekoäly\w*|analysoi\w*"):
            _add("act_ai_analyze", "AI Triage & Summary", {"mode": "triage", "instruction": "Classify severity and summarize"})
        if _has(r"approv\w*|confirm\w*|hyväksy\w*|vahvist\w*"):
            _add("logic_approval", "Admin Approval Gate", {"prompt": "Approve automated action?"})
        restart = _has(r"restarts?|reboots?|power[- ]?cycles?|cycles?|uudelleenkäynnist\w*|käynnist\w+\b[^.,;]*\buudelleen|uudelleen\b[^.,;]*\bkäynnist\w+")
        if _has(r"wake|wol|wake-on-lan|herätä") or (_has(r"käynnistä") and not restart):
            _add("act_wol", "Wake-on-LAN", {"mac": next(iter(re.findall(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", low)), "")})
        if _has(r"ansible|playbooks?"):
            _add("act_ansible", "Ansible Playbook", {"playbook": "", "limit": "{{node.ip}}"})
        if _has(r"semaphore|awx|tower"):
            _add("act_semaphore", "Semaphore / AWX", {"templateId": ""})
        if _has(r"sub-?flow|call flow|aliprosessi\w*"):
            _add("act_subflow", "Call Sub-Flow", {"flowId": ""})
        if _has(r"docker|containers?|kontti|kontin"):
            _add("act_docker", "Docker Restart", {"container": ""})
        elif restart and _has(r"proxmox|vms?|virtual machines?|virtuaalikone\w*"):
            _add("act_proxmox", "Proxmox Reboot", {"vmid": ""})
        elif restart and _has(r"services?|palvelu\w*"):
            _add("rmm_restart_service", "Restart OS Service", {"agentId": "", "service_name": "", "wait_seconds": 5})
        elif restart or _has(r"(?:smart )?plugs?|älypistorasia\w*|pistorasia\w*"):
            _add("act_plug", "Smart Plug Cycle", {"plug": "", "offSec": 10})
        if _has(r"quarantin\w*|isolat\w*|block (?:it|the|this|that|unknown|new)|karanteeni\w*|eristä"):
            _add("act_quarantine", "Add to quarantine list", {"target": "{{node.ip}}", "reason": "Automated policy"})
        if _has(r"zendesk|jira|zoho|zammad|tickets?|tiketti\w*|tiketin"):
            _add("act_ticket", "Create Helpdesk Ticket", {"subject": p[:80], "priority": "high", "description": "{{prev.output}}"})
        if _has(r"post-?mortem|incident report|vikaraportti|tapausraportti"):
            _add("act_postmortem", "Generate Post-Mortem", {"title": "", "durationMin": 15})
        if _has(r"e-?mails?|sähköposti\w*"):
            _add("act_email", "Send Email", {"to": next(iter(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]*\w", p)), ""), "subject": p[:80], "body": "{{prev.output}}"})
        if _has(r"chimes?|voice|tts|audio|speak|announce|ääni\w*|kuuluta"):
            _add("notify_audio", "Audio Chime / TTS", {"kind": "alert", "message": "{{prev.output}}"})
        if _has(r"alert|notify|notification|tell me|ilmoit\w*|hälyt\w*") or len(nodes) < 2:
            _add("notify_alert", "Routed Alert", {"message": p[:120]})

        flow_obj = {"name": p[:60], "nodes": nodes, "edges": edges}

    for node in flow_obj.get("nodes") or []:
        if isinstance(node, dict) and node.get("type") == "trigger_cron":
            cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
            expr = _cron_with_prompt_time(_cron_expr(cfg), p) or _cron_from_prompt(p)
            node["cfg"] = {**{k: v for k, v in cfg.items() if k not in ("schedule", "cronExpression", "expression")}, "cron": expr}
    norm_nodes, norm_edges = _layout_flow_nodes(flow_obj.get("nodes") or [], flow_obj.get("edges") or [])
    flow_obj["nodes"] = norm_nodes
    flow_obj["edges"] = norm_edges
    flow_obj["id"] = "flow_" + secrets.token_hex(4)
    flow_obj["enabled"] = False  # a draft: somebody looks at it and fills in what is missing, then turns it on
    return {"ok": True, "source": src, **_ai_error(src), "flow": flow_obj}


def _route_ai_build_flow(req: Any) -> None:
    set_v51_data_dir(req.data_dir)
    body = req.body(allow_empty=True)
    req.send(200, generate_flow_from_prompt(req.settings(), str(body.get("prompt") or ""), lang=str(body.get("lang") or "")))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/v51/ai/build-flow",       _route_ai_build_flow,         None),
]
