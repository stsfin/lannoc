"""Z9 Control Center: the event logs the Windows agents send, one file per endpoint in rmm_event_logs/.

They are some 30 KB each. In the RMM store, which is written whole at every check-in, those of 200 endpoints would make each
check-in three times slower. The telemetry in the store only holds when an endpoint sent its log last ("event_logs_at").
Searched by query_agent_events() and the log alert rules (lannoc_rmm_log_alerts.py).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json
from lannoc_rmm_store import _load_state_ro, _STATE_LOCK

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


def query_agent_events(
    data_dir: Path,
    agent_id: str = "",
    log_name: str = "",
    level: str = "",
    event_id: str = "",
    source: str = "",
    q: str = "",
    limit: int = 100,
    only_agents: set[str] | None = None,
) -> dict[str, Any]:
    """Events of one or all endpoints, newest first. only_agents: the endpoints the caller may see (None = all)."""
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        agents = st.get("agents") or {}
        ln_f = (log_name or "").strip().lower()
        lv_f = (level or "").strip().lower()
        eid_f = str(event_id or "").strip()
        src_f = (source or "").strip().lower()
        q_f = (q or "").strip().lower()

        matched: list[dict[str, Any]] = []
        for aid, ag in agents.items():
            if agent_id and aid != agent_id and str(ag.get("hostname") or "").lower() != agent_id.lower():
                continue
            if only_agents is not None and aid not in only_agents:
                continue
            tel = ag.get("telemetry") or {}
            raw_evts = read(data_dir, aid, tel)
            if raw_evts is None:
                raw_evts = []
                # Agents that send no event log: rows from their short list of errors. It has no times, and the time of the
                # check-in would make every old error look new at each one.
                for s in tel.get("critical_events") or []:
                    txt = str(s)
                    eid_m = txt.split(":", 1)[0].strip() if ":" in txt else ""
                    raw_evts.append({
                        "time": "",
                        "log": "System",
                        "level": "Error",
                        "event_id": eid_m if eid_m.isdigit() else "",
                        "source": txt.split(":", 1)[1].split(" - ", 1)[0].strip()[:60] if ":" in txt else "",
                        "message": txt,
                    })
            for ev in raw_evts:
                if not isinstance(ev, dict):
                    continue
                ev_log = str(ev.get("log") or "System")
                ev_lvl = str(ev.get("level") or "Error")
                ev_id = str(ev.get("event_id") or "")
                ev_src = str(ev.get("source") or "")
                ev_msg = str(ev.get("message") or "")
                if ln_f and ln_f != "all" and ev_log.lower() != ln_f:
                    continue
                if lv_f and lv_f != "all" and ev_lvl.lower() != lv_f:
                    continue
                if eid_f and ev_id != eid_f:
                    continue
                if src_f and src_f not in ev_src.lower():
                    continue
                if q_f and q_f not in f"{ev_id} {ev_src} {ev_msg} {ev_log}".lower():
                    continue
                matched.append({
                    "agent_id": aid,
                    "hostname": ag.get("hostname") or aid,
                    "time": str(ev.get("time") or ""),
                    "log": ev_log,
                    "level": ev_lvl,
                    "event_id": ev_id,
                    "source": ev_src,
                    "message": ev_msg[:500],
                })
        matched.sort(key=lambda e: e["time"], reverse=True)
        return {"ok": True, "events": matched[:max(1, min(int(limit or 100), 300))], "total": len(matched)}
