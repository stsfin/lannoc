"""Shared by Search All, the MSP dashboard, billing and the audit bundle: reads endpoints, customers, tickets and the other stores."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import read_json as load_json_file


def _safe_list_agents(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "rmm_agents.json", {})
    if isinstance(raw, dict):
        if isinstance(raw.get("agents"), list):
            return [a for a in raw["agents"] if isinstance(a, dict)]
        if isinstance(raw.get("agents"), dict):
            return [v for v in raw["agents"].values() if isinstance(v, dict)]
        # Some builds store agents keyed directly by agent_id
        vals = [v for v in raw.values() if isinstance(v, dict) and (v.get("agent_id") or v.get("hostname"))]
        if vals:
            return vals
    if isinstance(raw, list):
        return [a for a in raw if isinstance(a, dict)]
    return []


def _safe_list_customers(data_dir: Path) -> list[dict[str, Any]]:
    # Customers are stored inside rmm_agents.json["customers"] (fallback to legacy rmm_customers.json)
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for fname in ("rmm_agents.json", "rmm_customers.json"):
        raw = load_json_file(data_dir / fname, {})
        items = raw.get("customers") if isinstance(raw, dict) else raw
        if isinstance(items, list):
            for c in items:
                if isinstance(c, dict):
                    cid = str(c.get("id") or c.get("name") or "")
                    if cid and cid not in seen:
                        seen.add(cid)
                        out.append(c)
    return out


def _safe_list_tickets(data_dir: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for fname in ("tickets.json", "change_requests.json", "v60_portal_tickets.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("tickets") if isinstance(raw, dict) else raw
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    out.append(it)
    return out


def _safe_list_wiki(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_runbook_wiki.json", {})
    items = raw.get("articles") if isinstance(raw, dict) else raw
    return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []


def _safe_list_mdm(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_mdm_devices.json", {})
    items = raw.get("devices") if isinstance(raw, dict) else raw
    return [d for d in items if isinstance(d, dict)] if isinstance(items, list) else []


def _safe_list_warranties(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "v60_hardware_warranties.json", {})
    items = raw.get("warranties") if isinstance(raw, dict) else raw
    if isinstance(items, dict):
        return [v for v in items.values() if isinstance(v, dict)]
    return [w for w in items if isinstance(w, dict)] if isinstance(items, list) else []


def _safe_list_flows(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(data_dir / "automation_flows.json", {})
    items = raw.get("flows") if isinstance(raw, dict) else raw
    return [f for f in items if isinstance(f, dict)] if isinstance(items, list) else []


def _safe_list_alerts(data_dir: Path) -> list[dict[str, Any]]:
    for fname in ("alerts_history.json", "alert_log.json", "events.json"):
        raw = load_json_file(data_dir / fname, [])
        items = raw.get("alerts") or raw.get("events") if isinstance(raw, dict) else raw
        if isinstance(items, list) and items:
            return [a for a in items if isinstance(a, dict)]
    return []



