"""The file with the last log lines, containers and accepted administrators of each endpoint (rmm_fleet_ops.json), and its lock."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json


_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _fleet_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_fleet_ops.json"


def _load_fleet(data_dir: Path) -> dict[str, Any]:
    p = _fleet_path(data_dir)
    base: dict[str, Any] = {
        "logs_by_agent": {},
        "admin_baselines": {},
        "admin_drift_alerts": [],
        "containers_by_agent": {},
    }
    base.update(read_json(p, {}, dict))
    return base


def _save_fleet(data_dir: Path, st: dict[str, Any]) -> None:
    p = _fleet_path(data_dir)
    write_json(p, st)


def forget_endpoint(data_dir: Path, agent_id: str) -> None:
    """The endpoint was deleted: its log lines, containers and accepted administrators go with it."""
    with _LOCK:
        st = _load_fleet(data_dir)
        gone = [st[k].pop(agent_id, None) for k in ("logs_by_agent", "containers_by_agent", "admin_baselines")]
        alerts = [a for a in st["admin_drift_alerts"] if a.get("agent_id") != agent_id]
        if any(gone) or len(alerts) != len(st["admin_drift_alerts"]):
            st["admin_drift_alerts"] = alerts
            _save_fleet(data_dir, st)
