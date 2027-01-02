"""The expiry calendar (/api/v24/expiry-calendar): certificates, domains, warranties and licences by date."""
from __future__ import annotations

import datetime
from typing import Any

from z9_common import node_ips


def _date_of(val: Any) -> datetime.date | None:
    """The day of 2026-12-31 or 2026-12-31T10:00:00Z."""
    try:
        return datetime.date.fromisoformat(str(val or "").strip()[:10])
    except ValueError:
        return None


def build_expiry_calendar(
    topo: dict[str, Any],
    tracked: list[Any],
    warranties: list[Any],
    licenses: list[Any] = (),
    vault_certs: list[Any] = (),
    vault_rotations: list[Any] = (),
) -> list[dict[str, Any]]:
    """What runs out, soonest first: tracked certificates and domains, the certificates a scan found on devices, hardware warranties and software licenses."""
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
    for lic in licenses:
        add("license", str(lic.get("name") or ""), _date_of(lic.get("until")), str(lic.get("vendor") or ""))
    for vc in vault_certs:
        if isinstance(vc, dict):
            add("ssl", str(vc.get("name") or vc.get("commonName") or ""), _date_of(vc.get("notAfter")), str(vc.get("issuer") or ""))
    for vr in vault_rotations:
        if isinstance(vr, dict):
            add("password", str(vr.get("folder") or ""), _date_of(vr.get("rotateAt")))

    events.sort(key=lambda e: e["daysRemaining"])
    return events


def _from_passwords(req: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Certificates and passwords with a date, in the folders of the account that asks."""
    from z9_modules import is_module_enabled
    from z9_passwords_items import dates_for
    from z9_passwords_store import load, person
    account = req.http.signed_account() if hasattr(getattr(req, "http", None), "signed_account") and is_module_enabled(req.data_dir, "passwords") else None
    who = person(req.settings(), str(account["username"]), load(req.data_dir)) if account else None
    return dates_for(req.data_dir, who) if who else ([], [])


def expiry_events(req: Any, topo: dict[str, Any]) -> list[dict[str, Any]]:
    """Of what the caller may see. The warranties are those of the assets: typed in, or looked up at the maker."""
    from z9_cmdb_items import items_for
    from z9_itam_assets import OUT
    from z9_itam_licenses import licenses_for
    from z9_msp_fleet_data import customer_scope, fleet_warranties
    scope, tracked = customer_scope(req), req.settings().get("trackedDomainsCerts")
    items = items_for(req.data_dir, topo, scope)
    known = {i["agentId"] for i in items if i.get("agentId")}
    warranties = [{"hostname": i["name"], "vendor": i.get("vendor"), "model": i.get("model"), "warranty_end": i["warrantyEnd"]} for i in items if i.get("warrantyEnd") and i["stage"] not in OUT]
    warranties += [w for w in fleet_warranties(req.data_dir, scope) if str(w.get("device_id") or "") not in known]  # looked up by hand
    v_certs, v_rots = _from_passwords(req)
    return build_expiry_calendar(topo, tracked if isinstance(tracked, list) else [], warranties, licenses_for(req.data_dir, scope), v_certs, v_rots)


def _route_expiry_calendar(req: Any) -> None:
    req.send(200, {"ok": True, "events": expiry_events(req, req.topology())})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v24/expiry-calendar",  _route_expiry_calendar,  None),
]
