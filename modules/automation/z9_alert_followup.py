"""Z9 Control Center: what else happens when an alert is raised.

The alert dispatcher (modules/map/z9_alerts.py) sends the main notification. This module sends the same alert to the
channel of the *Alert Routing* card and to ntfy or Gotify when the switch of that card for this kind of event is on, to the
phones and browsers of the people who chose it (z9_alert_choices.py), and opens a helpdesk ticket for an outage when the
*Ticketing* card asks for one. The quiet hours of the *Alert Routing* card count for all of them. resolve_recovered() closes those tickets once the device is back.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

from z9_alerts import alert_subject
from z9_helpdesk import create_psa_ticket, list_psa_tickets, resolve_ticket
from z9_alert_routing import get_alert_routing_config, is_in_quiet_hours, is_waiting, send_routed_alert
from z9_alert_choices import anyone_listens, listener
from z9_mobile_push import has_push_server, send_mobile_push

# kind of alert -> switch on the Alert Routing card
EVENT_OF_KIND = {"critical_offline": "outage", "wan_down": "outage", "wan_restored": "outage", "service_down": "outage", "service_up": "outage", "new_mac": "unknownMac",
                 "tls_expiring": "sslExpiry", "acme_renew_failed": "sslExpiry", "acme_renew_recovered": "sslExpiry",
                 "license_ending": "sslExpiry", "license_over": "sslExpiry",
                 "baseline_drift": "drift", "config_changed": "drift",
                 "golden_template_drift": "drift", "config_compliance_drift": "drift",
                 "rogue_dhcp": "unknownMac", "known_bad_address": "unknownMac", "break_glass_used": "unknownMac"}
OUTAGE_SOURCE = "outage"
# An unknown device, a certificate or a drift is reported at every scan for as long as it stands: once a day is enough.
REPEAT_SEC = {"outage": 900, "unknownMac": 86400, "sslExpiry": 86400, "drift": 86400}

GOOD_NEWS = ("wan_restored", "service_up", "acme_renew_recovered")
# An outage is told once. When the internet is what is down, the message has to be tried again.
PUSH_RETRY_SEC = (30, 120, 600)

_LOCK = threading.Lock()
_LAST_SENT: dict[tuple[str, str], float] = {}
_LAST_PUSH: dict[tuple[str, str], float] = {}


def wants(saved: dict[str, Any], event: str) -> bool:
    """Whether the Alert Routing channel is on, has an address, and wants this kind of event."""
    cfg = get_alert_routing_config(saved, mask_secret=False)
    return bool(cfg.get("enabled") and cfg.get("url") and cfg["events"].get(event))


def shared_push_wants(data_dir: Path, saved: dict[str, Any], event: str) -> bool:
    """Whether this kind of event goes to ntfy or Gotify."""
    return bool(get_alert_routing_config(saved)["events"].get(event)) and has_push_server(data_dir)


def push_wants(data_dir: Path, saved: dict[str, Any], event: str) -> bool:
    """Whether this kind of event goes to ntfy, Gotify, or the phone or browser of somebody who chose it."""
    return shared_push_wants(data_dir, saved, event) or anyone_listens(data_dir, saved, event)


def anyone_wants(data_dir: Path, saved: dict[str, Any], event: str) -> bool:
    return wants(saved, event) or push_wants(data_dir, saved, event)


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


def _forget(store: dict[tuple[str, str], float], kind: str, subject: str) -> None:
    """The next scan may tell it again."""
    with _LOCK:
        store.pop((kind, subject), None)


def _push(data_dir: Path, saved: dict[str, Any], kind: str, subject: str, title: str, text: str, priority: int, log: Callable[[str], Any], tries: int = 0) -> bool:
    try:
        res = send_mobile_push(data_dir, title, text, priority=priority, shared=shared_push_wants(data_dir, saved, EVENT_OF_KIND[kind]),
                               listens=listener(data_dir, saved, EVENT_OF_KIND[kind]))
    except Exception as exc:
        res = {"ok": False, "error": type(exc).__name__}
    if res.get("errors") or not res.get("ok"):
        log(f"Mobile push failed ({title}): {'; '.join(res.get('errors') or []) or res.get('error') or 'unknown error'}")
    if res.get("ok"):
        return True
    if tries < len(PUSH_RETRY_SEC):
        again = threading.Timer(PUSH_RETRY_SEC[tries], _push, (data_dir, saved, kind, subject, title, text, priority, log, tries + 1))
        again.daemon = True
        again.start()
    else:
        _forget(_LAST_PUSH, kind, subject)
    return False


def follow_up(data_dir: Path, saved: dict[str, Any], kind: str, node_id: str, label: str, message: str,
              log: Callable[[str], Any] = print, tickets_on: bool = True) -> dict[str, bool]:
    """Sends and opens what the settings ask for. Returns what was done."""
    event = EVENT_OF_KIND.get(kind)
    done = {"routed": False, "ticket": False}
    if not event:
        return done
    from z9_page_text import fmt_text, resolve_report_lang
    lang = resolve_report_lang(saved)
    text = message or label
    subject = alert_subject(kind, node_id, label, message)
    kind_key = {
        "critical_offline": "repAlertCritOff",
        "wan_down": "repAlertWanDown",
        "wan_restored": "repAlertWanUp",
        "service_down": "repAlertSvcDown",
        "service_up": "repAlertSvcUp",
        "new_mac": "repAlertNewMac",
        "tls_expiring": "repAlertTlsExp",
        "baseline_drift": "repAlertDrift",
        "license_ending": "repAlertLicEnd",
        "license_over": "repAlertLicOver",
    }.get(kind, "")
    kind_lbl = fmt_text(lang, kind_key, kind.replace("_", " ").capitalize()) if kind_key else kind.replace("_", " ").capitalize()
    title = f"{kind_lbl}: {label}"
    if wants(saved, event) and _due(kind, subject, event):
        try:
            res = send_routed_alert(saved, title, text,
                                    severity="critical" if event == "outage" else "warning")
            done["routed"] = not res.get("suppressed")
            if res.get("suppressed"):  # an unknown device found at night is told in the morning
                _forget(_LAST_SENT, kind, subject)
        except Exception as exc:
            if not is_waiting(title, text):  # one that waits is sent by itself, so the next scan must not send it again
                _forget(_LAST_SENT, kind, subject)
            log(f"Alert routing failed ({kind}, {label}): {type(exc).__name__}")
    cfg = get_alert_routing_config(saved)
    loud = event == "outage" and kind not in GOOD_NEWS
    quiet = is_in_quiet_hours(cfg) and not (event == "outage" and cfg.get("bypassCritical", True))
    if push_wants(data_dir, saved, event) and not quiet and _due_in(_LAST_PUSH, kind, subject, event):
        done["push"] = _push(data_dir, saved, kind, subject, f"[Z9] {title}", text, 5 if loud else 3 if kind in GOOD_NEWS else 4, log)
    if tickets_on and event == "outage" and kind not in GOOD_NEWS and _tickets_wanted(saved, "autoCreateOnOutage"):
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
    from z9_page_text import fmt_text, resolve_report_lang
    lang = resolve_report_lang(saved)
    note = fmt_text(lang, "repTicketBackOnline", "The device is back online.")
    done = 0
    for t in open_ones:
        if _back(t, nodes):
            resolve_ticket(saved, data_dir, str(t.get("id")), note)
            done += 1
    return done
