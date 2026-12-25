"""What billing, custom fields and alert tickets share: one file (z9_psa_ext.json) with its lock."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, read_json, write_json
from lannoc_secret_fields import _encrypt_plain_secrets


_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_psa_ext.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso(dt: datetime | None = None) -> str:
    return (dt or _now_utc()).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "time_entries": [],
        "contracts": [],
        "invoices": [],
        "custom_field_defs": [],
        "custom_field_values": {},
        "sla_policies": [
            {"priority": "critical", "response_min": 15, "resolve_min": 120},
            {"priority": "high", "response_min": 60, "resolve_min": 480},
            {"priority": "normal", "response_min": 240, "resolve_min": 1440},
            {"priority": "low", "response_min": 480, "resolve_min": 4320},
        ],
        "dedup_tickets": {},
    }
    base.update(read_json(p, {}, dict))
    try:
        if _encrypt_plain_secrets(data_dir, base):  # saved by a version that did not encrypt them
            _save(data_dir, base)
    except (KeyedError, OSError):
        pass  # reading must work all the same
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, st)


def _may(req: Any, *customers: Any) -> bool:
    from lannoc_rmm_scope_gate import own_customers_only
    return own_customers_only(req, *customers)


def _customer_of(data_dir: Path, rows: str, rid: str, default: Any) -> Any:
    """The customer a contract (by id) or an alert ticket (by alert key) already belongs to, else default."""
    with _LOCK:
        have = _load(data_dir).get(rows) or []
    row = have.get(rid) if isinstance(have, dict) else next((r for r in have if r.get("id") == rid), None)
    return row.get("customer_id") if row else default
