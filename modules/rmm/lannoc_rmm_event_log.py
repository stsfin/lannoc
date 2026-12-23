"""Z9 Control Center: the event logs the Windows agents send, one file per endpoint in rmm_event_logs/.

They are some 30 KB each. In the RMM store, which is written whole at every check-in, those of 200 endpoints would make each
check-in three times slower. The telemetry in the store only holds when an endpoint sent its log last ("event_logs_at").
Searched by query_agent_events() and the log alert rules in lannoc_rmm_agent.py.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json

MAX_EVENTS = 150


def _file(data_dir: Path, agent_id: str) -> Path:
    return Path(data_dir) / "rmm_event_logs" / (re.sub(r"[^\w-]", "_", agent_id) + ".json")


def save(data_dir: Path, agent_id: str, events: list[Any]) -> None:
    write_json(_file(data_dir, agent_id), [e for e in events if isinstance(e, dict)][:MAX_EVENTS])


def read(data_dir: Path, agent_id: str, telemetry: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The events the endpoint sent last, newest first per log; None when its agent sends none."""
    if not telemetry.get("event_logs_at"):
        return None
    events = read_json(_file(data_dir, agent_id), [])
    return events if isinstance(events, list) else []


def forget(data_dir: Path, agent_id: str) -> None:
    _file(data_dir, agent_id).unlink(missing_ok=True)
