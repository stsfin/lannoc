"""Warranties of the endpoints: asking the makers, once a week again, and what ends soon."""
from __future__ import annotations

import datetime
import re
import time
from pathlib import Path
from typing import Any

from z9_external_lookups import lookup_allowed_in
from z9_rmm_store import _load_state, _now_iso, _save_state, _STATE_LOCK


def sync_agent_warranty(data_dir: Path, agent_id: str, item: dict[str, Any]) -> None:
    """Persist an updated warranty record back onto the matching RMM agent."""
    if not agent_id or not isinstance(item, dict):
        return
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if isinstance(ag, dict):
            ag["warranty"] = item
            ag["warranty_auto_checked"] = _now_iso()
            _save_state(data_dir, st)


def _look_up_warranty(data_dir: Path, agent_id: str, vendor: str, serial: str, hostname: str, manufacturer: str) -> None:
    """Asks the maker for the warranty, on a thread of its own: that takes seconds, and neither the check-in nor the
    lock on the RMM store may wait for it."""
    try:
        from z9_hardware_warranty import lookup_hardware_warranty
        res = lookup_hardware_warranty(data_dir, vendor, serial, device_id=agent_id, hostname=hostname, manufacturer=manufacturer)
    except Exception:
        return
    if not (isinstance(res, dict) and res.get("ok") and isinstance(res.get("item"), dict)):
        return
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if ag:
            ag["warranty"] = res["item"]
            _save_state(data_dir, st)


def get_warranty_expiry_digest(data_dir: Path, within_days: int = 90, only_agents: set[str] | None = None) -> dict[str, Any]:
    """Return expired and expiring-soon hardware warranties across all active RMM endpoints (only_agents: of these)."""
    from z9_rmm_agent import list_rmm_agents
    today = datetime.date.today()
    expired: list[dict[str, Any]] = []
    expiring_soon: list[dict[str, Any]] = []
    tracked = 0
    for ag in (list_rmm_agents(data_dir).get("agents") or []):
        if ag.get("revoked") or (only_agents is not None and str(ag.get("agent_id") or "") not in only_agents):
            continue
        w = ag.get("warranty") if isinstance(ag.get("warranty"), dict) else None
        w_end = str((w or {}).get("warranty_end") or "").strip()[:10]
        if not w_end or not re.match(r"^\d{4}-\d{2}-\d{2}$", w_end):
            continue
        tracked += 1
        try:
            d_end = datetime.date.fromisoformat(w_end)
            days_left = (d_end - today).days
        except Exception:
            continue
        item = {
            "agent_id": str(ag.get("agent_id") or ""),
            "hostname": str(ag.get("hostname") or ""),
            "manufacturer": str(ag.get("manufacturer") or (w or {}).get("vendor") or ""),
            "model": str(ag.get("model") or ""),
            "serial": str(ag.get("serial") or ""),
            "warranty_end": w_end,
            "days_left": days_left,
            "customer_name": str(ag.get("customer_name") or ""),
        }
        if days_left < 0:
            expired.append(item)
        elif days_left <= within_days:
            expiring_soon.append(item)
    expired.sort(key=lambda x: x["days_left"])
    expiring_soon.sort(key=lambda x: x["days_left"])
    return {
        "ok": True,
        "within_days": within_days,
        "total_tracked": tracked,
        "expired": expired,
        "expiring_soon": expiring_soon,
        "generated_at": _now_iso(),
    }


def tick_weekly_warranty_refresh(data_dir: Path, max_per_tick: int = 10) -> int:
    """Looks up the warranties that end within 90 days or are unknown, each endpoint once per 7 days and a few per call."""
    if not lookup_allowed_in(data_dir, "warranty"):
        return 0
    now = time.time()
    soon = (datetime.date.today() + datetime.timedelta(days=90)).isoformat()

    def due(a: Any) -> bool:
        if not isinstance(a, dict) or a.get("revoked") or a.get("demo") or now - float(a.get("warranty_refresh_ts") or 0) < 7 * 86400.0:
            return False
        if not str(a.get("serial_number") or a.get("serial") or "").strip() or not str(a.get("manufacturer") or "").strip():
            return False
        end = str((a.get("warranty") if isinstance(a.get("warranty"), dict) else {}).get("warranty_end") or "").strip()[:10]
        return not end or (bool(re.match(r"^\d{4}-\d{2}-\d{2}$", end)) and end <= soon)

    with _STATE_LOCK:
        st = _load_state(data_dir)
        agents: list[dict[str, Any]] = []
        for a in (st.get("agents") or {}).values():
            if len(agents) < max_per_tick and due(a):
                a["warranty_refresh_ts"] = now
                agents.append(dict(a))
        if not agents:
            return 0
        _save_state(data_dir, st)
    refreshed = 0
    for ag in agents:
        ser = str(ag.get("serial_number") or ag.get("serial") or "").strip()
        mfg = str(ag.get("manufacturer") or "").strip()
        try:
            from z9_hardware_warranty import lookup_hardware_warranty
            aid = str(ag.get("agent_id") or "")
            res = lookup_hardware_warranty(data_dir, "auto", ser, device_id=aid, hostname=str(ag.get("hostname") or ""), manufacturer=mfg)
            if res.get("ok"):
                sync_agent_warranty(data_dir, aid, res["item"])
                refreshed += 1
        except Exception:
            pass
    return refreshed
