"""The alerts that open pages show, and which of them are switched on (/api/v43/push/*)."""
from __future__ import annotations

import secrets
import time
from typing import Any

from z9_common import node_ips


def get_push_config(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v43Push")
    if not isinstance(cfg, dict):
        cfg = {}
    inbox = cfg.get("inbox") if isinstance(cfg.get("inbox"), list) else []
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "notifyCriticalOffline": bool(cfg.get("notifyCriticalOffline", True)),
        "notifyFlowTrigger": bool(cfg.get("notifyFlowTrigger", True)),
        "notifyRogueArp": bool(cfg.get("notifyRogueArp", True)),
        "inbox": inbox[:20],
    }


def save_push_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = saved.get("v43Push")
    if not isinstance(cur, dict):
        cur = {}
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "notifyCriticalOffline" in body:
        cur["notifyCriticalOffline"] = bool(body.get("notifyCriticalOffline"))
    if "notifyFlowTrigger" in body:
        cur["notifyFlowTrigger"] = bool(body.get("notifyFlowTrigger"))
    if "notifyRogueArp" in body:
        cur["notifyRogueArp"] = bool(body.get("notifyRogueArp"))
    cur.pop("subscriptions", None)  # older versions kept made-up ones: nothing was ever sent to them
    saved["v43Push"] = cur
    return get_push_config(saved)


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


# What the page alerts are about: the switch in the card, and the text (English, and the keys of its translation).
_PAGE_ALERTS: dict[str, tuple[str, str, str, str, str, str]] = {
    "critical_offline": ("notifyCriticalOffline", "pageAlertOffline", "{name} is offline", "", "", "critical"),
    "rogue_arp": ("notifyRogueArp", "pageAlertMac", "{ip} ({name}) answers from an unknown device: {mac}", "", "", "critical"),
    "flow": ("notifyFlowTrigger", "pageAlertFlow", "A webhook started the flow {name}", "pageAlertFlowMsg", "From {ip}, steps: {n}", "info"),
    "config_drift": ("", "pageAlertDrift", "The configuration of {name} has changed", "", "", "warn"),
}


def wants_page_alert(saved: dict[str, Any], kind: str) -> bool:
    return bool(get_push_config(saved).get(_PAGE_ALERTS[kind][0]))


def add_page_alert(saved: dict[str, Any], kind: str, name: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    _, title_key, title, message_key, message, severity = _PAGE_ALERTS[kind]
    vals = {**(params or {}), "name": name}
    ev = push_alert_event(saved, title.format(**vals), message.format(**vals), severity)
    ev.update({"titleKey": title_key, "messageKey": message_key, "params": vals})
    return ev


def also_pushed(data_dir: Any, saved: dict[str, Any]) -> list[str]:
    """The alerts that go to the phones and browsers with push as well: a page there need not show them again."""
    from z9_alert_followup import push_wants
    return [_PAGE_ALERTS["critical_offline"][1]] if push_wants(data_dir, saved, "outage") else []


def important_device_at(topology: dict[str, Any], ips: list[Any]) -> dict[str, str] | None:
    """The router, firewall or critical device that the map has at one of these addresses, if its MAC address is known."""
    want = {str(ip) for ip in ips}
    for n in topology.get("nodes") or []:
        important = n.get("critical") is True or str(n.get("category") or "").lower() in ("router", "gateway", "firewall", "modem")
        ip = next((i for i in node_ips(n) if i in want), "") if important and (n.get("mac") or n.get("macs")) else ""
        if ip:
            return {"label": str(n.get("label") or n.get("id") or ip), "ip": ip}
    return None


def _route_push_config_get(req: Any) -> None:
    saved = req.settings()
    req.send(200, {"ok": True, **get_push_config(saved), "alsoPushed": also_pushed(req.data_dir, saved)})


def _route_push_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, **req.update_settings(lambda cur: save_push_config(cur, body))})


def _route_push_test(req: Any) -> None:
    body = req.body(allow_empty=True)

    def _mut(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        ev = push_alert_event(
            cur,
            str(body.get("title") or "Z9 Control Center Test Alert"),
            str(body.get("message") or "Push notification pipeline is active."),
            str(body.get("severity") or "info"),
        )
        return ev, get_push_config(cur)
    ev, push = req.update_settings(_mut)
    req.send(200, {"ok": True, "event": ev, "push": push})


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v43/push/config",          _route_push_config_get,       None),
    ("POST", "/api/v43/push/config",          _route_push_config_post,      None),
    ("POST", "/api/v43/push/test",            _route_push_test,             None),
]
