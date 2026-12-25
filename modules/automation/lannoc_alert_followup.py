"""Z9 Control Center: what else happens when an alert is raised.

The alert dispatcher (modules/map/lannoc_alerts.py) sends the main notification. This module sends the same alert to the
channel of the *Alert Routing* card when its switch for that kind of event is on, and opens a helpdesk ticket for an outage
when the *Ticketing* card asks for one. resolve_recovered() closes those tickets once the device is back.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_alerts import alert_subject
from lannoc_helpdesk import create_psa_ticket, list_psa_tickets, resolve_ticket
from lannoc_alert_routing import get_alert_routing_config, is_waiting, send_routed_alert

# kind of alert -> switch on the Alert Routing card
EVENT_OF_KIND = {"critical_offline": "outage", "wan_down": "outage", "wan_restored": "outage", "service_down": "outage", "service_up": "outage", "new_mac": "unknownMac",
                 "tls_expiring": "sslExpiry", "baseline_drift": "drift", "config_changed": "drift"}
OUTAGE_SOURCE = "outage"
# An unknown device, a certificate or a drift is reported at every scan for as long as it stands: once a day is enough.
REPEAT_SEC = {"outage": 900, "unknownMac": 86400, "sslExpiry": 86400, "drift": 86400}

_LOCK = threading.Lock()
_LAST_SENT: dict[tuple[str, str], float] = {}
_LAST_PUSH: dict[tuple[str, str], float] = {}


def wants(saved: dict[str, Any], event: str) -> bool:
    """Whether the Alert Routing channel is on, has an address, and wants this kind of event."""
    cfg = get_alert_routing_config(saved, mask_secret=False)
    return bool(cfg.get("enabled") and cfg.get("url") and cfg["events"].get(event))


def _tickets_wanted(saved: dict[str, Any], switch: str) -> bool:
    cfg = (saved or {}).get("v48Ticketing")
    return isinstance(cfg, dict) and bool(cfg.get("enabled")) and bool(cfg.get(switch, True))


def _due_in(store: dict[tuple[str, str], float], kind: str, node_id: str, event: str) -> bool:
    now = time.monotonic()
    with _LOCK:
        last = store.get((kind, node_id))
        if last is not None and now - last < REPEAT_SEC[event]:
            return False
        store[(kind, node_id)] = now
        return True


def _due(kind: str, node_id: str, event: str) -> bool:
    return _due_in(_LAST_SENT, kind, node_id, event)


def follow_up(data_dir: Path, saved: dict[str, Any], kind: str, node_id: str, label: str, message: str,
              log: Callable[[str], Any] = print, tickets_on: bool = True) -> dict[str, bool]:
    """Sends and opens what the settings ask for. Returns what was done."""
    event = EVENT_OF_KIND.get(kind)
    done = {"routed": False, "ticket": False}
    if not event:
        return done
    text = message or label
    subject = alert_subject(kind, node_id, label, message)
    title = f"{kind.replace('_', ' ').capitalize()}: {label}"
    if wants(saved, event) and _due(kind, subject, event):
        try:
            res = send_routed_alert(saved, title, text,
                                    severity="critical" if event == "outage" else "warning")
            done["routed"] = not res.get("suppressed")
        except Exception as exc:
            if not is_waiting(title, text):  # one that waits is sent by itself, so the next scan must not send it again
                with _LOCK:
                    _LAST_SENT.pop((kind, subject), None)
            log(f"Alert routing failed ({kind}, {label}): {type(exc).__name__}")
    try:
        from lannoc_mobile_push import is_mobile_push_configured, send_mobile_push
        if is_mobile_push_configured(data_dir) and _due_in(_LAST_PUSH, kind, subject, event):
            pres = send_mobile_push(data_dir, f"[Z9] {title}", text, priority=5 if event == "outage" else 4)
            if pres.get("ok"):
                done["push"] = True
            else:
                with _LOCK:
                    _LAST_PUSH.pop((kind, subject), None)
                log(f"Mobile push failed ({kind}, {label}): {pres.get('error') or 'unknown error'}")
    except Exception as exc:
        with _LOCK:
            _LAST_PUSH.pop((kind, subject), None)
        log(f"Mobile push failed ({kind}, {label}): {type(exc).__name__}")
    if tickets_on and event == "outage" and kind not in ("wan_restored", "service_up") and _tickets_wanted(saved, "autoCreateOnOutage"):
        try:
            create_psa_ticket(saved, data_dir, text, text, node_id=node_id or label, source=OUTAGE_SOURCE)
            done["ticket"] = True
        except Exception as exc:
            log(f"Ticket for an outage failed ({label}): {exc}")
    return done


def start(data_dir: Path, read_settings: Callable[[], dict[str, Any]], kind: str, node_id: str, label: str, message: str,
          log: Callable[[str], Any] = print, tickets_on: Callable[[], bool] = lambda: True) -> threading.Thread | None:
    """follow_up() in the background: alerts are raised in the middle of a scan, which must not wait for a helpdesk."""
    if kind not in EVENT_OF_KIND:
        return None

    def run() -> None:
        try:
            follow_up(data_dir, read_settings(), kind, node_id, label, message, log, tickets_on())
        except Exception as exc:
            log(f"Alert follow-up failed ({kind}): {exc}")

    th = threading.Thread(target=run, daemon=True, name="alert-followup")
    th.start()
    return th


def _back(ticket: dict[str, Any], nodes: dict[str, dict[str, Any]]) -> bool:
    nid = str(ticket.get("nodeId") or "")
    if nid == "wan":
        wan = [n for n in nodes.values() if str(n.get("category") or "").lower() == "wan"]
        return any(n.get("online") is True for n in wan)
    node = nodes.get(nid)
    if not node or node.get("online") is not True:
        return False
    return not any(isinstance(s, dict) and s.get("ok") is False for s in (node.get("services") or []))


def resolve_recovered(data_dir: Path, saved: dict[str, Any], topology: dict[str, Any]) -> int:
    """Closes the tickets of outages that are over (the device answers and none of its services is down)."""
    if not _tickets_wanted(saved, "autoResolveOnRecovery"):
        return 0
    open_ones = [t for t in list_psa_tickets(data_dir) if t.get("status") == "open" and t.get("source") == OUTAGE_SOURCE]
    if not open_ones:
        return 0
    nodes = {str(n.get("id")): n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)}
    done = 0
    for t in open_ones:
        if _back(t, nodes):
            resolve_ticket(saved, data_dir, str(t.get("id")), "The device is back online.")
            done += 1
    return done
