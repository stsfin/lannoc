"""Z9 Control Center: the checks that repeat by themselves on endpoints with remote execution on.

Watched services every 5 minutes, watched files every hour (once a baseline exists), and the isolation of a host whose
firewall rules a restart removed. They run as background commands (see dispatch_signed_command): only a failed one stays
in the command history.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

WATCHED_SERVICES_EVERY_SEC = 300
FILES_EVERY_SEC = 3600
_LAST: dict[tuple[str, str, str], float] = {}


def _due(data_dir: Path, what: str, agent_id: str, every: float, now: float) -> bool:
    key = (str(data_dir), what, agent_id)
    if now - _LAST.get(key, 0.0) < every:
        return False
    _LAST[key] = now
    return True


def run_due_checks(data_dir: Path, now: float | None = None) -> dict[str, int]:
    """Sends the checks that are due. Returns how many of each kind were sent."""
    import lannoc_rmm_agent as _rmm
    import lannoc_rmm_services as _svc
    import lannoc_security_ops as _sec
    ts = time.time() if now is None else now
    sent = {"services": 0, "files": 0, "isolation": 0}
    with _rmm._STATE_LOCK:
        st = _rmm._load_state(data_dir)
    agents = [a for a in (st.get("agents") or {}).values()
              if _rmm.is_agent_online(a, ts) and (a.get("capabilities") or {}).get("remote_exec")]
    for ag in agents:
        aid = str(ag.get("agent_id") or "")
        watched = _svc.names_to_watch(_svc.get_effective_service_watchlist(st, aid, data_dir))
        if watched and _due(data_dir, "services", aid, WATCHED_SERVICES_EVERY_SEC, ts):
            sent["services"] += bool(_svc.queue_watched_check(data_dir, ag, watched).get("ok"))
        if ag.get("fim_baseline") and _due(data_dir, "files", aid, FILES_EVERY_SEC, ts):
            sent["files"] += bool(_rmm.run_fim_check(data_dir, aid, actor="schedule", background=True).get("ok"))
    for ag in _sec.isolations_to_repeat(data_dir, agents, ts):
        if _due(data_dir, "isolation", str(ag["agent_id"]), 120, ts):
            sent["isolation"] += bool(queue_isolation(data_dir, ag, True, actor="schedule", again=True).get("ok"))
    return sent


def queue_isolation(data_dir: Path, agent: dict[str, Any], isolate: bool, reason: str = "", actor: str = "admin", again: bool = False) -> dict[str, Any]:
    """Sends the firewall script that isolates a host or restores its network; the state changes when it has run."""
    import lannoc_rmm_agent as _rmm
    from lannoc_host_isolation import ISOLATE_TIMEOUT_SEC, build_isolate_host_script
    shell, script = build_isolate_host_script(str(agent.get("os") or ""), isolate)
    kind = "isolate_again" if again else ("isolate" if isolate else "restore")
    return _rmm.dispatch_signed_command(
        data_dir, str(agent.get("agent_id") or ""), script, shell=shell, script_name=f"[Security] {'Isolate' if isolate else 'Restore'} Host",
        timeout_sec=ISOLATE_TIMEOUT_SEC, actor=actor, inject_sdk=shell == "powershell", effect={"kind": kind, "reason": reason}, background=again)