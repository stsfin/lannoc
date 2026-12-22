"""Which integrations are set up: the flow builder offers their blocks. Read from the settings the blocks themselves use."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from lannoc_msp_fleet_data import fleet_agents

# Where each one is set up: the settings card its block links to.
SETTINGS_CARDS = {
    "ansible": "settings-v30-ansible-card", "semaphore": "settings-v30-ansible-card", "itglue": "settings-v48-itglue-card",
    "cmdb": "settings-v49-cmdb-card", "jsm": "settings-v50-jsm-card", "ai_triage": "settings-v45-ai-card", "email_relay": "settings-reports-card",
    "proxmox": "settings-v37-quick-actions-card",
}


def get_integrations_status(data_dir: Path, saved: dict[str, Any]) -> dict[str, Any]:
    from lannoc_automation import _ai_cfg

    def has(section: str, *keys: str, switch: bool = False) -> bool:
        cfg = saved.get(section) if isinstance(saved.get(section), dict) else {}
        return (bool(cfg.get("enabled")) or not switch) and all(str(cfg.get(k) or "").strip() for k in keys)

    mail = str((saved.get("reports") or {}).get("provider") or "").lower()
    signed_in = has("reports", "refreshToken") or has("reports", "accessToken")
    return {
        "ok": True,
        "integrations": {
            "core": True,
            "rmm": bool(fleet_agents(data_dir)),
            # A Shelly plug needs only its address, which is typed into the block.
            "smart_plugs": True,
            "proxmox": has("proxmox", "host", "tokenId", "tokenSecret"),
            "ansible": shutil.which("ansible-playbook") is not None,
            "semaphore": has("ansibleBridge", "url", "token") and str(saved["ansibleBridge"].get("provider") or "") in ("semaphore", "awx"),
            "itglue": has("v48ItGlue", "apiKey", switch=True),
            "cmdb": has("v49Cmdb", "baseUrl", "apiToken", switch=True),
            "jsm": has("v50JsmAssets", "workspaceId", "apiToken", switch=True),
            "ai_triage": bool(_ai_cfg(saved)["enabled"]),
            "email_relay": has("reports", "smtpHost") if mail in ("smtp", "smtps") else mail in ("gmail", "m365", "microsoft", "graph") and signed_in,
        },
        "settings_cards": SETTINGS_CARDS,
    }


def _route_status(req: Any) -> None:
    req.send(200, get_integrations_status(req.data_dir, req.settings()))


ROUTES = [
    ("GET", "/api/v61/integrations/status", _route_status, "flows"),
]
