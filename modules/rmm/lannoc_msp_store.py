"""What portal links, registry views and the Microsoft 365 and EDR settings share: one file (z9_phase27_ext.json) with its lock."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json


_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_phase27_ext.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "portal_tokens": [],
        "portal_tickets": [],
        "registry_snapshots": {},
        "m365_tenants": {},
        "edr_connectors": {},
        "edr_alerts": [],
    }
    base.update(read_json(p, {}, dict))
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, st)
