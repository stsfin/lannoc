"""The expiry calendar (/api/v24/expiry-calendar): certificates, domains, warranties and licences by date."""
from __future__ import annotations

import datetime
from typing import Any

from lannoc_common import node_ips


def _date_of(val: Any) -> datetime.date | None:
    """The day of 2026-12-31 or 2026-12-31T10:00:00Z."""
    try:
        return datetime.date.fromisoformat(str(val or "").strip()[:10])
    except ValueError:
        return None


def build_expiry_calendar(topo: dict[str, Any], tracked: list[Any], warranties: list[Any]) -> list[dict[str, Any]]:
    """What runs out, soonest first: tracked certificates and domains, the certificates a scan found on devices, and hardware warranties."""
    today = datetime.date.today()
    events: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()  # certificates listed already, by address and port

    def add(kind: str, target: str, day: datetime.date | None, detail: str = "") -> None:
        if day is None:
            return
        days = (day - today).days
        events.append({
            "kind": kind,
            "target": target,
            "expiresOn": day.isoformat(),
            "daysRemaining": days,
            "urgency": "expired" if days < 0 else "critical" if days <= 7 else "warning" if days <= 30 else "ok",
            "detail": detail,
        })

    for item in tracked:
        if not isinstance(item, dict) or not item.get("target"):
            continue
        target = str(item["target"])
        if item.get("type") == "ssl":
            port = int(item.get("port") or 443)
            seen.add((target.lower(), port))
            add("ssl", target if port == 443 else f"{target}:{port}", _date_of(item.get("expiresAt")), str(item.get("issuer") or ""))
        else:
            add("domain", target, _date_of(item.get("expiresAt")), str(item.get("registrar") or ""))
    for node in (topo.get("nodes") or []):
        if not isinstance(node, dict):
            continue
        label = str(node.get("label") or node.get("id") or "")
        for svc in node.get("services") if isinstance(node.get("services"), list) else []:
            left = svc.get("certDaysLeft") if isinstance(svc, dict) else None
            port = int(svc.get("port") or 443) if isinstance(left, int) else 0
            if isinstance(left, int) and not any((ip, port) in seen for ip in node_ips(node)):
                checked = _date_of(svc.get("checkedAt")) or today  # the days were counted then
                add("ssl", f"{label}:{port}", checked + datetime.timedelta(days=left), str(svc.get("name") or ""))
    for w in warranties:
        if isinstance(w, dict):
            add("warranty", str(w.get("hostname") or w.get("serial") or w.get("id") or ""), _date_of(w.get("warranty_end")),
                " ".join(x for x in (str(w.get("vendor") or ""), str(w.get("model") or "")) if x and x != "Auto"))

    events.sort(key=lambda e: e["daysRemaining"])
    return events


def expiry_events(req: Any, topo: dict[str, Any]) -> list[dict[str, Any]]:
    from lannoc_msp_fleet_data import customer_scope, fleet_warranties  # only the warranties the caller may see
    tracked = req.settings().get("trackedDomainsCerts")
    return build_expiry_calendar(topo, tracked if isinstance(tracked, list) else [], fleet_warranties(req.data_dir, customer_scope(req)))


def _route_expiry_calendar(req: Any) -> None:
    req.send(200, {"ok": True, "events": expiry_events(req, req.topology())})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v24/expiry-calendar",  _route_expiry_calendar,  None),
]
