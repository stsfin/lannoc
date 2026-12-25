"""One ticket per repeated alert, with the time it has to be answered in. It closes when the alert clears."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from lannoc_psa_store import _LOCK, _customer_of, _load, _may, _now_iso, _now_utc, _save


_PRIORITIES = ("critical", "high", "normal", "low")


def ingest_alert_dedup(data_dir: Path, alert_key: str, title: str, priority: str = "high", agent_id: str = "", customer_id: str = "",
                       i18n: dict[str, Any] | None = None, description: str = "") -> dict[str, Any]:
    """Deduplicate repeated alerts into a single open ticket; returns {action: 'created'|'grouped', ticket}."""
    akey = str(alert_key or "").strip()[:120]
    if not akey:
        return {"ok": False, "error": "alert_key required"}
    prio = str(priority or "high").lower()
    if prio not in _PRIORITIES:
        prio = "high"
    now = _now_utc()
    with _LOCK:
        st = _load(data_dir)
        sla = next((s for s in st.get("sla_policies", []) if s.get("priority") == prio), {"response_min": 60, "resolve_min": 480})
        dedup = st.setdefault("dedup_tickets", {})
        existing = dedup.get(akey)
        if existing and existing.get("status") == "open":
            existing["occurrences"] = int(existing.get("occurrences") or 1) + 1
            existing["last_seen_at"] = _now_iso(now)
            if description:
                existing["description"] = description
            if _PRIORITIES.index(prio) < _PRIORITIES.index(existing.get("priority") if existing.get("priority") in _PRIORITIES else "low"):
                # It got worse: the shorter times count from the first alert.
                since = datetime.fromisoformat(str(existing["opened_at"]).replace("Z", "+00:00"))
                existing.update(priority=prio, sla_response_due=_now_iso(since + timedelta(minutes=int(sla["response_min"]))),
                                sla_resolve_due=_now_iso(since + timedelta(minutes=int(sla["resolve_min"]))))
            _save(data_dir, st)
            return {"ok": True, "action": "grouped", "ticket": existing}
        rec = {
            "id": f"TKT-{secrets.token_hex(4).upper()}",
            "alert_key": akey,
            "title": str(title or akey)[:160],
            "description": description,
            "priority": prio,
            "agent_id": agent_id,
            "customer_id": customer_id,
            "status": "open",
            "occurrences": 1,
            "opened_at": _now_iso(now),
            "last_seen_at": _now_iso(now),
            "sla_response_due": _now_iso(now + timedelta(minutes=int(sla["response_min"]))),
            "sla_resolve_due": _now_iso(now + timedelta(minutes=int(sla["resolve_min"]))),
            "closed_at": "",
            "close_reason": "",
        }
        if isinstance(i18n, dict) and i18n.get("title_key"):
            # The console shows ui.<title_key> in the viewer's language; `title` stays English for the API.
            rec["title_key"] = str(i18n["title_key"])[:64]
            rec["title_params"] = dict(i18n.get("title_params") or {})
        dedup[akey] = rec
        _save(data_dir, st)
    return {"ok": True, "action": "created", "ticket": rec}


def resolve_alert_autoclose(data_dir: Path, alert_key: str, reason: str = "Condition cleared automatically") -> dict[str, Any]:
    akey = str(alert_key or "").strip()[:120]  # as it was saved
    with _LOCK:
        st = _load(data_dir)
        rec = st.get("dedup_tickets", {}).get(akey)
        if not rec or rec.get("status") != "open":
            return {"ok": True, "closed": False}
        rec["status"] = "closed"
        rec["closed_at"] = _now_iso()
        rec["close_reason"] = str(reason)[:160]
        _save(data_dir, st)
    return {"ok": True, "closed": True, "ticket": rec}


_SEVERITY_PRIORITY = {"critical": "critical", "crit": "critical", "err": "high", "error": "high", "high": "high",
                      "warn": "normal", "warning": "normal", "normal": "normal", "info": "low", "low": "low"}


def endpoint_alert_ticket(data_dir: Path, agent_id: str, title: str, severity: str = "warn", customer_id: str = "",
                          i18n: dict[str, Any] | None = None, description: str = "") -> dict[str, Any]:
    """Open (or group into) one PSA ticket per endpoint + alert title, so repeated alerts don't make new tickets."""
    t = str(title or "").strip()
    if not agent_id or not t:
        return {"ok": False, "error": "agent_id and title are required"}
    prio = _SEVERITY_PRIORITY.get(str(severity or "").strip().lower(), "normal")
    return ingest_alert_dedup(data_dir, f"agent:{agent_id}:{t}"[:120], t, prio, agent_id, customer_id, i18n, description)


def close_endpoint_alert_tickets(data_dir: Path, agent_id: str, title: str = "", reason: str = "Alert cleared") -> int:
    """Close the endpoint's open alert tickets: one title, or all of them when no title is given."""
    prefix = f"agent:{agent_id}:"
    closed = 0
    with _LOCK:
        st = _load(data_dir)
        for key, rec in (st.get("dedup_tickets") or {}).items():
            if not key.startswith(prefix) or rec.get("status") != "open":
                continue
            if title and key != f"{prefix}{title}"[:120]:
                continue
            rec["status"] = "closed"
            rec["closed_at"] = _now_iso()
            rec["close_reason"] = str(reason)[:160]
            closed += 1
        if closed:
            _save(data_dir, st)
    return closed


def route_psa_alerts_dedup(req: Any) -> None:
    body = req.body(allow_empty=False)
    cid = body.get("customer_id")
    if not _may(req, cid, _customer_of(req.data_dir, "dedup_tickets", str(body.get("alert_key") or "").strip()[:120], cid)):
        return
    req.send_result(
        ingest_alert_dedup(
            req.data_dir,
            str(body.get("alert_key") or ""),
            str(body.get("title") or ""),
            str(body.get("priority") or "high"),
            str(body.get("agent_id") or ""),
            str(body.get("customer_id") or ""),
        )
    )


def route_psa_alerts_autoclose(req: Any) -> None:
    body = req.body(allow_empty=False)
    if not _may(req, *[c for c in [_customer_of(req.data_dir, "dedup_tickets", str(body.get("alert_key") or "").strip()[:120], None)] if c is not None]):
        return
    req.send(
        200,
        resolve_alert_autoclose(
            req.data_dir,
            str(body.get("alert_key") or ""),
            str(body.get("reason") or "Condition cleared"),
        ),
    )


ROUTES = [
    ("POST", "/api/v56/psa/alerts/dedup", route_psa_alerts_dedup, "psa_billing"),
    ("POST", "/api/v56/psa/alerts/autoclose", route_psa_alerts_autoclose, "psa_billing"),
]
