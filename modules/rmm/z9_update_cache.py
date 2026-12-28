"""Update cache of a site: a server keeps the updates its site downloads (agent-rust/src/agent/update_cache.rs).

The server is told at check-in to keep them and how much space it may use; the Windows and Linux endpoints of the same
customer and site are told its address. Apple devices find the cache of a Mac by themselves."""
from __future__ import annotations

import ipaddress
import time
from pathlib import Path
from typing import Any

from z9_rmm_store import _append_audit, _load_state, _save_state, _STATE_LOCK, is_agent_online, os_kind

FEATURE = "update-cache"
MIN_GB, MAX_GB, USUAL_GB = 5, 4000, 50
MAX_HOSTS = 4
_LANS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]  # what the agent lets in


def _can(ag: dict[str, Any]) -> bool:
    return FEATURE in (ag.get("features") or []) and bool((ag.get("capabilities") or {}).get("remote_exec")) and not ag.get("revoked")


def _is_server(ag: dict[str, Any]) -> bool:
    return str(ag.get("device_role") or "").lower() == "server"


def _number(v: Any) -> int:
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1 << 60 else 0


def reported(raw: Any) -> dict[str, Any] | None:
    """What the agent says about its cache, as it is kept with the endpoint."""
    if not isinstance(raw, dict):
        return None
    out = _state(raw, "used_bytes", "from_cache_bytes", "from_internet_bytes")
    if isinstance(raw.get("apple"), dict):
        out["apple"] = _state(raw["apple"], "used_bytes", "to_clients_bytes", "from_internet_bytes")
    return out


def _state(raw: dict[str, Any], *numbers: str) -> dict[str, Any]:
    return {"running": raw.get("running") is True, "error": str(raw.get("error") or "")[:200], **{k: _number(raw.get(k)) for k in numbers}}


def save_settings(data_dir: Path, agent_id: str, enabled: bool, max_gb: Any, actor: str = "admin") -> dict[str, Any]:
    try:
        size = int(max_gb)
    except (TypeError, ValueError):
        size = 0
    if enabled and not MIN_GB <= size <= MAX_GB:
        return {"ok": False, "error_key": "updCacheErrSize", "error_params": {"a": MIN_GB, "b": MAX_GB}, "error": f"Enter a size between {MIN_GB} and {MAX_GB} GB."}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        if enabled and not _is_server(ag):
            return {"ok": False, "error_key": "updCacheErrRole", "error": "Only an endpoint with the role server can keep updates for others."}
        if enabled and not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
        if enabled and not _can(ag):
            return {"ok": False, "error_key": "updCacheErrOld", "error": "The agent of this endpoint is too old for this. Update it first."}
        old = ag.get("update_cache") or {}
        ag["update_cache"] = {"enabled": bool(enabled), "max_gb": size if enabled else int(old.get("max_gb") or USUAL_GB)}
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "agent_update_cache", "agent_id": agent_id, "hostname": ag.get("hostname", ""), **ag["update_cache"]})
        return {"ok": True, "agent_id": agent_id, "update_cache": ag["update_cache"]}


def _keeps_updates(ag: dict[str, Any]) -> bool:
    return bool((ag.get("update_cache") or {}).get("enabled")) and _is_server(ag) and _can(ag)


def _place(ag: dict[str, Any]) -> tuple[str, str]:
    return str(ag.get("customer_id") or ""), str(ag.get("site") or "").strip().lower()


def _address(ag: dict[str, Any]) -> str:
    try:
        ip = ipaddress.ip_address(str(ag.get("ip") or ""))
    except ValueError:
        return ""
    return str(ip) if ip.version == 4 and any(ip in n for n in _LANS) else ""


def for_check_in(agents: dict[str, Any], ag: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """The part of the answer to a check-in: what this server keeps, and where this computer finds its updates.
    A cache that does not run or is off is left out, so that nobody waits for it."""
    if not _can(ag):
        return {}
    now = time.time() if now is None else now
    out: dict[str, Any] = {"update_cache": {"max_gb": int(ag["update_cache"]["max_gb"])} if _keeps_updates(ag) else None}
    if os_kind(str(ag.get("os") or "")) in ("windows", "linux"):
        near = [a for a in agents.values() if (a.get("update_cache") or {}).get("enabled") and _keeps_updates(a) and _place(a) == _place(ag)
                and is_agent_online(a, now) and ((a.get("telemetry") or {}).get("update_cache") or {}).get("running")]
        out["update_cache_host"] = ",".join(sorted({_address(a) for a in near} - {""})[:MAX_HOSTS])
    return out


def _route_save(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed
    body = req.body()
    aid = str(body.get("agent_id") or "")
    if allowed(req, "rmm_agent_admin", [aid]):
        req.send_result(save_settings(req.data_dir, aid, body.get("enabled") is True, body.get("max_gb"), actor=req.actor()))


ROUTES = [("POST", "/api/v56/rmm-agent/update-cache", _route_save, "rmm")]
