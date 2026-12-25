"""One file with one lock (v57_enterprise.json) for what several features keep together: tickets, status pages, standby servers,
the tabs that are hidden and the report schedules.

Hold _STATE_LOCK from _load_state to _save_state.
"""
from __future__ import annotations

import threading
from datetime import datetime as _dt, timezone
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json

_STATE_LOCK = threading.RLock()


def _now_iso_utc() -> str:
    return _dt.now(timezone.utc).isoformat()


def _state_path(data_dir: Path | str) -> Path:
    p = Path(data_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p / "v57_enterprise.json"


def _default_state() -> dict[str, Any]:
    return {
        "tickets": [],
        "psa_config": {
            "enabled": False,
            "provider": "none",
            "webhook_url": "",
            "api_token": "",
            "inbound_secret": "",  # made when the helpdesk link is saved for the first time
            "auto_push_on_create": True,
            "auto_push_on_update": True,
        },
        "config_backups": {},  # device_id -> {"device_label", "vendor", "snapshots": [...], "baseline_id": str}
        "status_pages": {},    # slug -> {slug, customer_id, title, subtitle, enabled, password_hash, show_maintenance, custom_notice, updated_at}
        "ha_config": {
            "enabled": False,
            "primary_url": "",
            "standby_urls": [],
            "last_check": None,
            "standby_status": {},
        },
        "ui_visibility": {
            # Single-user global visibility map; 'map' and 'settings' are ALWAYS forced True
            "hidden_tabs": [],
        },
        "report_schedules": [],  # [{id, name, report_types, frequency, run_hour, customer_id, channels, enabled, last_run, last_status}]
        "report_history": [],    # [{id, report_type, title, customer_id, generated_at, summary}]
    }


def _load_state(data_dir: Path | str) -> dict[str, Any]:
    p = _state_path(data_dir)
    base = _default_state()
    return {**base, **read_json(p, {}, dict)}


def _save_state(data_dir: Path | str, st: dict[str, Any]) -> None:
    p = _state_path(data_dir)
    write_json(p, st)
