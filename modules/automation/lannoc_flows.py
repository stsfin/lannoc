"""The saved flows, the templates and the history of runs."""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full, read_json, write_json

DEFAULT_STARTER_FLOW: dict[str, Any] = {
    "id": "flow_ont_recovery",
    "name": "Fiber ONT Auto-Recovery",
    "enabled": False,  # an example: its plug and addresses are made up
    "nodes": [
        {"id": "n1", "type": "trigger_offline", "label": "Device Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
        {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 270, "y": 120, "cfg": {"target": "Fiber ONT"}},
        {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 510, "y": 120, "cfg": {"plug": "Shelly ONT Power", "offSec": 10}},
        {"id": "n4", "type": "logic_ping", "label": "Wait & Ping Check", "x": 750, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80, "delaySec": 5}},
        {"id": "n5", "type": "notify_alert", "label": "Recovered Alert", "x": 1010, "y": 40, "cfg": {"message": "Fiber ONT recovered automatically!"}},
        {"id": "n6", "type": "act_ansible", "label": "Ansible Failover", "x": 1010, "y": 210, "cfg": {"playbook": "ping-all.yml", "limit": ""}},
    ],
    "edges": [
        {"from": "n1", "to": "n2", "branch": "ok"},
        {"from": "n2", "to": "n3", "branch": "ok"},
        {"from": "n3", "to": "n4", "branch": "ok"},
        {"from": "n4", "to": "n5", "branch": "ok"},
        {"from": "n4", "to": "n6", "branch": "fail"},
    ],
}

FLOW_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl_wan_ticket",
        "name": "WAN Outage → Plug Reboot → Verify → Ticket",
        "description": "Auto-cycle smart plug on WAN outage, re-verify reachability, and open a Zendesk/Jira ticket if still down.",
        "nodes": [
            {"id": "n1", "type": "trigger_offline", "label": "WAN Gateway Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
            {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 260, "y": 120, "cfg": {"target": "Gateway"}},
            {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 490, "y": 120, "cfg": {"plug": "Modem Plug", "offSec": 15}},
            {"id": "n4", "type": "logic_ping", "label": "Verify Online", "x": 720, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80}},
            {"id": "n5", "type": "notify_audio", "label": "Recovery Chime", "x": 960, "y": 40, "cfg": {"kind": "recovery", "message": "WAN Gateway recovered!"}},
            {"id": "n6", "type": "act_ticket", "label": "Open Helpdesk Ticket", "x": 960, "y": 210, "cfg": {"subject": "WAN Gateway Unreachable", "priority": "urgent", "description": "Auto-reboot failed to restore WAN connectivity."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
            {"from": "n4", "to": "n6", "branch": "fail"},
        ],
    },
    {
        "id": "tpl_spot_price",
        "name": "Spot-Price Spike → Time Gate → Shed Load",
        "description": "Trigger when electricity spot price exceeds threshold, check daytime window, and run SSH/Webhook power-saving action.",
        "nodes": [
            {"id": "n1", "type": "trigger_spot_price", "label": "Spot Price Spike", "x": 30, "y": 120, "cfg": {"centsKwh": 25}},
            {"id": "n2", "type": "logic_time_window", "label": "Daytime Window", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "22:00"}},
            {"id": "n3", "type": "act_http_webhook", "label": "HA Power-Save Hook", "x": 520, "y": 120, "cfg": {"url": "http://homeassistant.local:8123/api/webhook/noc_save", "method": "POST", "body": "{\"mode\":\"eco\"}"}},
            {"id": "n4", "type": "notify_alert", "label": "Spot Spike Alert", "x": 770, "y": 120, "cfg": {"message": "Electricity spot price spike — eco mode enabled."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_ups_postmortem",
        "name": "UPS Low Battery → Shutdown → Post-Mortem",
        "description": "Gracefully alert, run Proxmox/NAS shutdown script, and auto-generate an Incident Post-Mortem.",
        "nodes": [
            {"id": "n1", "type": "trigger_ups_battery", "label": "UPS Battery < 20%", "x": 30, "y": 120, "cfg": {"thresholdPct": 20}},
            {"id": "n2", "type": "notify_audio", "label": "Critical Voice Alert", "x": 270, "y": 120, "cfg": {"kind": "critical", "message": "UPS battery critical. Initiating graceful shutdown."}},
            {"id": "n3", "type": "act_bash_ssh", "label": "Shutdown Non-Critical", "x": 520, "y": 120, "cfg": {"host": "192.168.0.10", "user": "root", "port": 22, "script": "echo 'Graceful shutdown triggered'"}},
            {"id": "n4", "type": "act_postmortem", "label": "Generate Post-Mortem", "x": 770, "y": 120, "cfg": {"title": "UPS Battery Power Event", "durationMin": 20}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_presence_wol",
        "name": "Presence Arrived → Wake Workstation",
        "description": "When a tracked phone arrives on the LAN, wake a desktop workstation via WoL and notify.",
        "nodes": [
            {"id": "n1", "type": "trigger_presence", "label": "Member Arrived Home", "x": 30, "y": 120, "cfg": {"target": "Phone", "event": "arrived"}},
            {"id": "n2", "type": "logic_time_window", "label": "Active Hours", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "23:00"}},
            {"id": "n3", "type": "act_wol", "label": "Wake Workstation", "x": 520, "y": 120, "cfg": {"mac": "AA:BB:CC:DD:EE:FF"}},
            {"id": "n4", "type": "notify_alert", "label": "Welcome Alert", "x": 770, "y": 120, "cfg": {"message": "Workstation WoL packet sent on arrival."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_nightly_cmdb",
        "name": "Nightly Schedule → IT Glue & CMDB Sync",
        "description": "Scheduled nightly sync of topology, racks, and VLANs to IT Glue and NetBox/Snipe-IT.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Nightly 03:00", "x": 30, "y": 120, "cfg": {"cron": "0 3 * * *"}},
            {"id": "n2", "type": "act_itglue_sync", "label": "Sync IT Glue Docs", "x": 280, "y": 60, "cfg": {}},
            {"id": "n3", "type": "act_cmdb_sync", "label": "Compare with NetBox/Snipe-IT", "x": 280, "y": 190, "cfg": {}},
            {"id": "n4", "type": "notify_alert", "label": "Sync Complete", "x": 560, "y": 120, "cfg": {"message": "Nightly MSP & CMDB documentation sync finished."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n1", "to": "n3", "branch": "ok"},
            {"from": "n2", "to": "n4", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_itglue_zendesk",
        "name": "IT Glue Pull → Filter/Map → Push Zendesk/Jira Ticket",
        "description": "Cross-integration MSP pipeline: pull IT Glue assets/expiries, filter & map fields into {{item.*}}, and push a Zendesk/Jira ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Daily 08:00", "x": 30, "y": 120, "cfg": {"cron": "0 8 * * *"}},
            {"id": "n2", "type": "pull_itglue", "label": "Pull IT Glue Assets", "x": 260, "y": 120, "cfg": {"resource": "configurations", "filter": "expiring<14d"}},
            {"id": "n3", "type": "logic_map_fields", "label": "Filter & Map Fields", "x": 500, "y": 120, "cfg": {"condition": "count>0", "mapSubject": "IT Glue Alert: {{item.name}}", "mapBody": "IP {{item.ip}} requires review ({{prev.output}})"}},
            {"id": "n4", "type": "act_ticket", "label": "Push Zendesk / Jira Ticket", "x": 760, "y": 120, "cfg": {"subject": "{{item.subject}}", "priority": "high", "description": "{{item.body}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_honeypot_quarantine",
        "name": "Honeypot Alert → Circuit-Breaker → Approval → Quarantine",
        "description": "Guard against flapping, request Admin approval, then quarantine rogue host and open a P1 ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_webhook", "label": "Honeypot / ARP Alert", "x": 30, "y": 120, "cfg": {"target": "192.168.1.99"}},
            {"id": "n2", "type": "logic_circuit_breaker", "label": "Flap Guard (3/hr)", "x": 260, "y": 120, "cfg": {"maxPerHour": 3, "cooldownSec": 300}},
            {"id": "n3", "type": "logic_approval", "label": "Admin Approval Gate", "x": 500, "y": 120, "cfg": {"prompt": "Quarantine suspicious host {{node.ip}}?"}},
            {"id": "n4", "type": "act_quarantine", "label": "Quarantine Host", "x": 750, "y": 60, "cfg": {"target": "{{node.ip}}", "reason": "Honeypot tripwire"}},
            {"id": "n5", "type": "act_ticket", "label": "Open P1 Security Ticket", "x": 750, "y": 190, "cfg": {"subject": "Security: {{node.ip}} quarantined", "priority": "urgent", "description": "{{prev.output}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
        ],
    },
]


def list_flow_templates() -> list[dict[str, Any]]:
    return json.loads(json.dumps(FLOW_TEMPLATES))


def _flow_history_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v41_flow_history.json"


def list_flow_history(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_flow_history_path(data_dir), [])
    return arr if isinstance(arr, list) else []


_FLOW_FILE_LOCK = threading.Lock()  # history and approvals


def _record_flow_history(data_dir: Path, entry: dict[str, Any]) -> None:
    with _FLOW_FILE_LOCK:
        try:
            write_json(_flow_history_path(data_dir), [entry, *list_flow_history(data_dir)][:40])
        except OSError as exc:
            print(f"[flows] history not saved: {exc}", flush=True)


def list_flows(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41Flows")
    if isinstance(arr, list):
        return list(arr)
    return [json.loads(json.dumps(DEFAULT_STARTER_FLOW))]


MAX_FLOWS, MAX_FLOW_NODES, MAX_FLOW_EDGES = 25, 60, 120


def save_flow(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    fid = str(body.get("id") or ("flow_" + secrets.token_hex(5))).strip()
    name = str(body.get("name") or "Untitled Flow").strip()[:80]
    nodes = body.get("nodes") if isinstance(body.get("nodes"), list) else []
    edges = body.get("edges") if isinstance(body.get("edges"), list) else []
    if body.get("limited"):  # what a visitor gets has no blocks: saving it would empty the flow
        raise KeyedError("errFlowLimited", "Sign in as an administrator to see and change flows.")
    if len(nodes) > MAX_FLOW_NODES or len(edges) > MAX_FLOW_EDGES:
        raise KeyedError("errFlowTooBig", f"A flow can have {MAX_FLOW_NODES} blocks and {MAX_FLOW_EDGES} connections. Split it with a sub-flow.",
                         {"nodes": MAX_FLOW_NODES, "edges": MAX_FLOW_EDGES})
    if not all(isinstance(n, dict) and n.get("id") for n in nodes) or not all(isinstance(e, dict) for e in edges):
        raise KeyedError("errFlowJson", "This is not a flow that Z9 can read.")
    flow = {
        "id": fid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "nodes": nodes,
        "edges": edges,
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    arr = [f for f in list_flows(saved) if str(f.get("id")) != fid]
    if len(arr) >= MAX_FLOWS:
        raise list_full(MAX_FLOWS)
    arr.insert(0, flow)
    saved["v41Flows"] = arr
    return flow


def delete_flow(saved: dict[str, Any], flow_id: str) -> list[dict[str, Any]]:
    arr = [f for f in list_flows(saved) if str(f.get("id")) != str(flow_id)]
    saved["v41Flows"] = arr
    if isinstance(saved.get("v43FlowWebhooks"), dict):
        saved["v43FlowWebhooks"].pop(str(flow_id), None)
    return list(arr)


def _route_flows_get(req: Any) -> None:
    flows = list_flows(req.settings())
    if not req.is_admin():  # blocks hold scripts, addresses and webhook keys; the app and the wallboard need names and triggers
        flows = [{"id": f.get("id"), "name": f.get("name"), "enabled": f.get("enabled", True), "limited": True, "edges": [], "nodes": [
            {"id": n.get("id"), "type": n.get("type"), "label": n.get("label"), "cfg": {k: v for k, v in (n.get("cfg") or {}).items() if k == "cron"}}
            for n in f.get("nodes") or [] if str(n.get("type") or "").startswith("trigger_")]} for f in flows]
    req.send(200, {"ok": True, "flows": flows})


def _route_flows_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    fl, flows = req.update_settings(lambda cur: (save_flow(cur, body), list_flows(cur)))
    req.send(200, {"ok": True, "flow": fl, "flows": flows})


def _route_flows_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "flows": req.update_settings(lambda cur: delete_flow(cur, str(body.get("id") or "")))})


def _route_flow_templates(req: Any) -> None:
    req.send(200, {"ok": True, "templates": list_flow_templates()})


def _route_flow_history(req: Any) -> None:
    rows, admin = list_flow_history(req.data_dir), req.is_admin()
    req.send(200, {"ok": True, "history": [r if admin else {k: v for k, v in r.items() if k != "failed"} for r in rows]})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v41/flows",              _route_flows_get,             "flows"),
    ("GET",  "/api/v41/flows/templates",    _route_flow_templates,        "flows"),
    ("GET",  "/api/v41/flows/history",      _route_flow_history,          "flows"),
    ("POST", "/api/v41/flows",              _route_flows_post,            "flows"),
    ("POST", "/api/v41/flows/delete",       _route_flows_delete,          "flows"),
]
