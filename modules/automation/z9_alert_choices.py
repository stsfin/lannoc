"""Which alerts reach the phone and the browsers of a person: everybody chooses for themselves (My account → Notifications).

The choices are with the profile of the account (profiles.json), so they go with it when the account is deleted. The shared
channels, such as ntfy, Slack or email, follow the cards in Settings and not this."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from z9_alert_routing import get_alert_routing_config

# outage to drift are also the switches of the Alert Routing card. flow: a webhook started a flow. approval: a flow waits for a yes.
# ticketNew: a new ticket. ticket: one that concerns this person (z9_ticket_people.py).
KINDS = ("outage", "unknownMac", "sslExpiry", "drift", "flow", "approval", "ticketNew", "ticket")
# These reach the phone and the browsers of everybody: who sends them picks only people who may see the ticket. The others are about
# the whole network, and only administrators get them by push.
FOR_ALL = ("ticketNew", "ticket")
# Before everybody could choose, one card had switches for the alerts of open pages. They count for who has not chosen yet.
_OLD_PAGE_SWITCH = {"outage": "notifyCriticalOffline", "unknownMac": "notifyRogueArp", "flow": "notifyFlowTrigger"}

Wants = Callable[..., bool]


def chooser(data_dir: Path, saved: dict[str, Any]) -> Wants:
    """want(person, kind, on_page=False): whether this person wants this kind of alert. on_page: in an open page, not by push."""
    from z9_my_account import alert_choices
    mine = alert_choices(data_dir)
    events = get_alert_routing_config(saved)["events"]
    old = (saved or {}).get("v43Push")
    old = old if isinstance(old, dict) else {}

    def want(person: str, kind: str, on_page: bool = False) -> bool:
        own = mine(person)
        if kind in own:
            return bool(own[kind])
        if on_page or kind not in events:
            return bool(old.get(_OLD_PAGE_SWITCH.get(kind, ""), True))
        return bool(events[kind])
    return want


def listener(data_dir: Path, saved: dict[str, Any], kind: str) -> Callable[[str], bool]:
    """Whether the phones and browsers of a person get this kind of alert by push: they want it, and their account may still have it."""
    want, known = chooser(data_dir, saved), {}

    def listens(person: str) -> bool:
        if person not in known:
            known[person] = want(person, kind) and _may_get(saved, person, kind)
        return known[person]
    return listens


def _may_get(saved: dict[str, Any], person: str, kind: str) -> bool:
    from z9_webpush import _still_administrator
    try:
        if kind in FOR_ALL and person != "Admin PIN":
            from business_mode import account_active, accounts_on
            return accounts_on(saved) and account_active(saved, person)
        return _still_administrator(saved, person)
    except Exception:  # the database with the accounts is down: this may be the very outage that has to be told
        return True


def anyone_listens(data_dir: Path, saved: dict[str, Any], kind: str) -> bool:
    from z9_android_companion import alert_owners
    from z9_webpush import owners
    listens = listener(data_dir, saved, kind)
    return any(listens(p) for p in owners(data_dir) | alert_owners(data_dir))


def _route_choices_get(req: Any) -> None:
    """Which alerts reach your own phone and browsers."""
    want = chooser(req.data_dir, req.settings())
    req.send(200, {"ok": True, "choices": {k: want(req.actor(), k) for k in KINDS}})


def _route_choices_post(req: Any) -> None:
    """Choose which alerts reach your own phone and browsers."""
    from z9_common import KeyedError
    from z9_my_account import save_alert_choices, signed_in
    usr = signed_in(req)
    if usr is None:
        return
    if not usr["username"] and not req.service("is_pin_enabled"):  # an emergency code is nobody
        raise KeyedError("acctUsePin", "Sign in with your account first.")
    picked = req.body(allow_empty=False).get("choices")
    if not isinstance(picked, dict) or not picked or set(picked) - set(KINDS) or not all(isinstance(v, bool) for v in picked.values()):
        raise ValueError("choices must be an object with true or false for: " + ", ".join(KINDS))
    save_alert_choices(req.data_dir, usr["username"], picked)
    _route_choices_get(req)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v90/account/alerts", _route_choices_get,  None, "signed_in"),
    ("POST", "/api/v90/account/alerts", _route_choices_post, None, "signed_in"),
]
