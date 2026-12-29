"""Shared by Search All, the MSP dashboard, billing and the audit bundle: endpoints, customers, tickets and the other stores.

Every list comes from the module that writes it. scope: the customers the caller's role is limited to, None for all.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

CLOSED = ("closed", "resolved", "completed", "done", "solved")


def customer_scope(req: Any) -> list[str] | None:
    from z9_rmm_agent import rmm_group_customer_scope
    return rmm_group_customer_scope(req.data_dir, req.group())


def fleet_agents(data_dir: Path, scope: list[str] | None = None) -> list[dict[str, Any]]:
    """The enrolled endpoints with what they said at their last check-in (updates_known: it has reported its updates)."""
    from z9_rmm_endpoint_tools import _load_agents, last_check_in
    from z9_rmm_roles import in_scope
    out = []
    for aid, a in (_load_agents(data_dir).get("agents") or {}).items():
        if a.get("revoked") or not in_scope(scope, a.get("customer_id"), a.get("site")):
            continue
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        out.append({**a, "agent_id": aid, **last_check_in(a), "updates_known": tel.get("pending_updates") is not None})
    return out


def fleet_customers(data_dir: Path, scope: list[str] | None = None) -> list[dict[str, Any]]:
    from z9_rmm_agent import list_customers
    return list_customers(data_dir, scope)["customers"]


def fleet_tickets(data_dir: Path, scope: list[str] | None = None) -> list[dict[str, Any]]:
    """Tickets of the ticket desk, and those sent to a helpdesk (they name no customer: only for a role that sees all)."""
    from z9_helpdesk import list_psa_tickets
    from z9_rmm_roles import in_scope
    from z9_tickets import list_tickets
    rows = [t for t in list_tickets(data_dir)["tickets"] if in_scope(scope, t.get("customer_id"), t.get("site"))]
    if scope is None:
        rows += [{"id": t.get("id"), "title": t.get("subject"), "description": t.get("description"), "status": t.get("status"),
                  "priority": t.get("priority"), "hostname": t.get("nodeIp") or t.get("nodeId"), "helpdesk": True}
                 for t in list_psa_tickets(data_dir) if isinstance(t, dict)]
    return rows


def is_open(ticket: dict[str, Any]) -> bool:
    return str(ticket.get("status") or "open").lower() not in CLOSED


def fleet_warranties(data_dir: Path, scope: list[str] | None = None) -> list[dict[str, Any]]:
    from z9_hardware_warranty import list_hardware_warranties
    rows = list_hardware_warranties(data_dir)["items"]
    if scope is None:
        return rows
    mine = {a["agent_id"] for a in fleet_agents(data_dir, scope)}
    return [r for r in rows if str(r.get("device_id") or "") in mine]


def fleet_mdm_devices(data_dir: Path, scope: list[str] | None = None) -> list[dict[str, Any]]:
    """Synced MDM devices, filtered to the caller's customer scope when restricted (unassigned devices stay hidden from scoped roles)."""
    from z9_mdm_connectors import list_mdm_devices
    rows = [d for d in list_mdm_devices(data_dir)["devices"] if isinstance(d, dict)]
    if scope is None:
        return rows
    return [d for d in rows if str(d.get("customer_id") or "") in scope]


def incidents(data_dir: Path) -> list[dict[str, Any]]:
    """The incident log, newest first."""
    from z9_incident_log import _load_incidents_raw
    return sorted(_load_incidents_raw(data_dir), key=lambda x: str(x.get("startedAt") or ""), reverse=True)


def node_kind(node: dict[str, Any]) -> str:
    """What a map device is ("switch", "router", ...). The map stores it as "category"; "type" is from files made elsewhere."""
    return str(node.get("category") or node.get("type") or "").strip().lower()


def map_nodes(topology: dict[str, Any] | None) -> list[dict[str, Any]]:
    nodes = topology.get("nodes") if isinstance(topology, dict) else None
    return [n for n in nodes if isinstance(n, dict)] if isinstance(nodes, list) else []
