"""Which integrations are set up: the flow builder offers their blocks."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from lannoc_common import read_json as load_json_file
from lannoc_msp_fleet_data import _safe_list_agents


def get_integrations_status(data_dir: Path, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return configured/enabled booleans for every Flow Builder integration block."""
    def _has_cfg(fname: str, key: str = "") -> bool:
        d = load_json_file(data_dir / fname, {})
        if not isinstance(d, dict) or not d:
            return False
        if key:
            return bool(d.get(key))
        return bool(d.get("enabled") or d.get("url") or d.get("host") or d.get("api_key") or d.get("token"))

    agents = _safe_list_agents(data_dir)
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    has_smart_plug = any(
        isinstance(n, dict) and (
            str(n.get("type") or "").lower() in ("smart_plug", "plug", "pdu", "ups")
            or bool(n.get("smart_plug") or n.get("tasmota_ip") or n.get("shelly_ip"))
        )
        for n in (nodes if isinstance(nodes, list) else [])
    ) or _has_cfg("homeassistant_config.json", "url")

    smtp_cfg = load_json_file(data_dir / "email_relay_config.json", {})
    has_email = isinstance(smtp_cfg, dict) and bool(smtp_cfg.get("host") or smtp_cfg.get("smtp_host") or smtp_cfg.get("provider"))

    psa_cfg = load_json_file(data_dir / "psa_config.json", {})
    if not isinstance(psa_cfg, dict):
        psa_cfg = {}

    integrations = {
        "core": True,
        "proxmox": _has_cfg("proxmox_config.json"),
        "smart_plugs": bool(has_smart_plug),
        "ansible": _has_cfg("ansible_config.json") or _has_cfg("semaphore_config.json"),
        "semaphore": _has_cfg("semaphore_config.json"),
        "rmm": len(agents) > 0 or _has_cfg("rmm_update_policy.json"),
        "email_relay": has_email,
        "checkmk": _has_cfg("checkmk_config.json"),
        "itglue": bool(psa_cfg.get("itglue_api_key")) or _has_cfg("itglue_config.json"),
        "netbox": bool(psa_cfg.get("netbox_url")) or _has_cfg("netbox_config.json"),
        "snipeit": bool(psa_cfg.get("snipeit_url")) or _has_cfg("snipeit_config.json"),
        "jsm": bool(psa_cfg.get("jsm_url") or psa_cfg.get("jira_url")) or _has_cfg("jsm_config.json"),
        "ai_triage": _has_cfg("ai_config.json") or _has_cfg("ollama_config.json") or bool(os.environ.get("OLLAMA_HOST")),
        "unifi": _has_cfg("unifi_config.json"),
        "homeassistant": _has_cfg("homeassistant_config.json"),
        "tickets": True,
    }
    settings_hints = {
        "proxmox": {"cat": "integrations", "label": "Settings → Integrations (Proxmox)"},
        "smart_plugs": {"cat": "integrations", "label": "Settings → Integrations (Smart Plugs / HA)"},
        "ansible": {"cat": "integrations", "label": "Settings → Integrations (Ansible / Semaphore)"},
        "semaphore": {"cat": "integrations", "label": "Settings → Integrations (Semaphore)"},
        "rmm": {"cat": "rmm", "label": "Settings → MSP & RMM"},
        "email_relay": {"cat": "alerts", "label": "Settings → Alerts & Notifications (Email Relay)"},
        "checkmk": {"cat": "integrations", "label": "Settings → Integrations (Checkmk)"},
        "itglue": {"cat": "integrations", "label": "Settings → Integrations (IT Glue)"},
        "netbox": {"cat": "integrations", "label": "Settings → Integrations (NetBox)"},
        "snipeit": {"cat": "integrations", "label": "Settings → Integrations (Snipe-IT)"},
        "jsm": {"cat": "integrations", "label": "Settings → Integrations (JSM Assets)"},
        "ai_triage": {"cat": "integrations", "label": "Settings → Integrations (Local Ollama AI)"},
    }
    return {"ok": True, "integrations": integrations, "settings_hints": settings_hints}


def _route_status(req: Any) -> None:
    req.send(200, get_integrations_status(req.data_dir, req.topology()))


ROUTES = [
    ("GET", "/api/v61/integrations/status", _route_status, "flows"),
]
