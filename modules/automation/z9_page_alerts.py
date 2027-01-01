"""The alerts that open pages show (/api/v43/push/*). All are kept, and everybody sees those they chose (z9_alert_choices.py)."""
from __future__ import annotations

import secrets
import time
from typing import Any

from z9_alert_choices import chooser, listener
from z9_common import node_ips


def shown_alerts(data_dir: Any, saved: dict[str, Any], person: str) -> list[dict[str, Any]]:
    """The newest alerts that this person wants to see, newest first."""
    cfg = (saved or {}).get("v43Push")
    inbox = cfg.get("inbox") if isinstance(cfg, dict) else None
    want = chooser(data_dir, saved)
    return [ev for ev in (inbox if isinstance(inbox, list) else []) if isinstance(ev, dict)
            and ("for" not in ev or person in ev["for"]) and want(person, _KIND_OF_TITLE.get(str(ev.get("titleKey")), ""), on_page=True)][:20]


def push_alert_event(saved: dict[str, Any], title: str, message: str, severity: str = "info") -> dict[str, Any]:
    cur = saved.setdefault("v43Push", {})
    if not isinstance(cur, dict):
        cur = {}
        saved["v43Push"] = cur
    inbox = cur.setdefault("inbox", [])
    if not isinstance(inbox, list):
        inbox = []
        cur["inbox"] = inbox
    ev = {
        "id": "push_" + secrets.token_hex(4),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "title": str(title or "Z9 Control Center Alert")[:80],
        "message": str(message or "")[:240],
        "severity": str(severity or "info")[:16],
    }
    inbox.insert(0, ev)
    del inbox[25:]
    return ev


# What the page alerts are about: the choice it belongs to (z9_alert_choices.py), and the text (English, and the keys of its translation).
_PAGE_ALERTS: dict[str, tuple[str, str, str, str, str, str]] = {
    "critical_offline": ("outage", "pageAlertOffline", "{name} is offline", "", "", "critical"),
    "rogue_arp": ("unknownMac", "pageAlertMac", "{ip} ({name}) answers from an unknown device: {mac}", "", "", "critical"),
    "flow": ("flow", "pageAlertFlow", "A webhook started the flow {name}", "pageAlertFlowMsg", "From {ip}, steps: {n}", "info"),
    "ticket_new": ("ticketNew", "pageAlertTktNew", "New ticket: {name}", "", "{text}", "info"),
    "ticket_mention": ("ticket", "pageAlertMention", "{by} mentions you: {name}", "", "{text}", "info"),
    "ticket_back": ("ticket", "pageAlertTktBack", "This ticket is open again: {name}", "", "", "info"),
    "config_drift": ("drift", "pageAlertDrift", "The configuration of {name} has changed", "", "", "warn"),
}
_KIND_OF_TITLE = {title: choice for choice, title, *_ in _PAGE_ALERTS.values()}


def add_page_alert(saved: dict[str, Any], kind: str, name: str, params: dict[str, Any] | None = None, people: list[str] | None = None) -> dict[str, Any]:
    """people: only these see it, None for everybody."""
    _, title_key, title, message_key, message, severity = _PAGE_ALERTS[kind]
    vals = {**(params or {}), "name": name}
    ev = push_alert_event(saved, title.format(**vals), message.format(**vals), severity)
    ev.update({"titleKey": title_key, "messageKey": message_key, "params": vals, **({} if people is None else {"for": people})})
    return ev


def also_pushed(data_dir: Any, saved: dict[str, Any], person: str) -> list[str]:
    """The alerts that a browser of this person gets with push as well: a page there need not show them again."""
    return [_PAGE_ALERTS["critical_offline"][1]] if listener(data_dir, saved, "outage")(person) else []


def important_device_at(topology: dict[str, Any], ips: list[Any]) -> dict[str, str] | None:
    """The router, firewall or critical device that the map has at one of these addresses, if its MAC address is known."""
    want = {str(ip) for ip in ips}
    for n in topology.get("nodes") or []:
        important = n.get("critical") is True or str(n.get("category") or "").lower() in ("router", "gateway", "firewall", "modem")
        ip = next((i for i in node_ips(n) if i in want), "") if important and (n.get("mac") or n.get("macs")) else ""
        if ip:
            return {"label": str(n.get("label") or n.get("id") or ip), "ip": ip}
    return None


def _route_inbox(req: Any) -> None:
    saved, me = req.settings(), req.actor()
    req.send(200, {"ok": True, "inbox": shown_alerts(req.data_dir, saved, me), "alsoPushed": also_pushed(req.data_dir, saved, me)})


def _route_push_test(req: Any) -> None:
    """A test alert in the open pages of who asks, and of nobody else."""
    body = req.body(allow_empty=True)

    def add(cur: dict[str, Any]) -> dict[str, Any]:
        ev = push_alert_event(cur, str(body.get("title") or "Z9 Control Center Test Alert"), str(body.get("message") or "Push notification pipeline is active."),
                              str(body.get("severity") or "info"))
        ev["for"] = [req.actor()]
        return ev
    req.send(200, {"ok": True, "event": req.update_settings(add)})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v43/push/config", _route_inbox,     None),
    ("POST", "/api/v43/push/test",   _route_push_test, None),
]
