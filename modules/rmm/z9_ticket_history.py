"""When the state of a ticket changed, and who did it: ticket["history"] = [{"at", "by", "from", "to"}]. The dashboard counts from it."""
from __future__ import annotations

from typing import Any

from z9_enterprise_store import _now_iso_utc

DONE = ("resolved", "closed")
_MOST = 60  # changes of one ticket


def set_status(ticket: dict[str, Any], status: str, actor: str) -> None:
    before = ticket.get("status") or "open"
    ticket["status"] = status
    if before != status:
        ticket["history"] = [*(ticket.get("history") or []), {"at": _now_iso_utc(), "by": actor, "from": before, "to": status}][-_MOST:]


def reopens(change: dict[str, Any]) -> bool:
    return change.get("from") in DONE and change.get("to") not in DONE


def finishes(change: dict[str, Any]) -> bool:
    return change.get("from") not in DONE and change.get("to") in DONE
