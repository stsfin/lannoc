"""What the rules for endpoints, the probes and the Quick Jobs share: one file (z9_noc_pro.json) with its lock."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json


_LOCK = threading.RLock()


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_noc_pro.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_store_path(data_dir), {})
    return {"auto_rules": [], "custom_probes": [], "quick_jobs": [], "rule_given": {}, **(raw if isinstance(raw, dict) else {})}


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    write_json(_store_path(data_dir), st)


def _agents(req: Any) -> list[dict[str, Any]]:
    from lannoc_rmm_agent import list_rmm_agents
    return [a for a in list_rmm_agents(req.data_dir).get("agents") or [] if not a.get("revoked")]


def _for_everybody(req: Any) -> bool:
    """Rules and probes work for every customer: a role limited to some of them cannot change these."""
    from lannoc_rmm_scope_gate import own_customers_only
    return own_customers_only(req, "")
