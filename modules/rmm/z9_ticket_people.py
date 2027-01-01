"""Who is told about a ticket: everybody about a new one, whoever a note names with @username, and whoever has one that comes back.

It reaches the open pages of these people, their phones and their browsers. Everybody chooses in My account
(z9_alert_choices.py). Nobody hears of a ticket that their account may not see.
"""
from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Callable

ReadSettings = Callable[[], dict[str, Any]]
UpdateSettings = Callable[[Callable[[dict[str, Any]], Any]], Any]
_NEW, _MINE = "ticketNew", "ticket"  # the choices in My account


def named_in(text: str, usernames: list[str]) -> list[str]:
    """The accounts that the text names. With "mia" and "mia.k", @mia.k is only the second."""
    return [u for u in usernames if re.search(rf"(?<![\w@]){re.escape('@' + u)}(?!\w|[.\-@]\w)", text, re.IGNORECASE)]


def may_see(data_dir: Path | str, saved: dict[str, Any], username: str, ticket: dict[str, Any]) -> bool:
    """Whether this account is on, and its role and limits include the customer and site of the ticket."""
    from business_mode import account_rights
    from z9_rmm_roles import in_scope, resolve_rmm_group_for_user, rmm_group_customer_scope, role_with_limits
    rights = account_rights(saved, username)
    if not rights:
        return False
    role = role_with_limits(rights, resolve_rmm_group_for_user(Path(data_dir), rights["groups"])[0])
    return in_scope(rmm_group_customer_scope(Path(data_dir), role), ticket.get("customer_id"), ticket.get("site"))


def _accounts(data_dir: Path | str, saved: dict[str, Any]) -> dict[str, str] | None:
    """The names to show of all accounts that are on. None on a server that has only the PIN of before."""
    from business_mode import accounts_on
    from z9_my_account import people
    return {p["username"]: p["displayName"] for p in people(data_dir, saved) if p["active"]} if accounts_on(saved) else None


def _tell(data_dir: Path | str, saved: dict[str, Any], update_settings: UpdateSettings, choice: str, alert: str, to: list[str] | None,
          ticket: dict[str, Any], **params: str) -> None:
    """to: these people, None for everybody."""
    from z9_alert_choices import listener
    from z9_alert_routing import get_alert_routing_config, is_in_quiet_hours
    from z9_mobile_push import send_to_people
    from z9_page_alerts import add_page_alert
    from z9_page_text import fmt_text, resolve_report_lang
    ev = update_settings(lambda cur: add_page_alert(cur, alert, str(ticket.get("title") or ticket["id"]), {**params, "ticket": ticket["id"]}, to))
    if is_in_quiet_hours(get_alert_routing_config(saved)):
        return  # open pages still show it
    wants = listener(Path(data_dir), saved, choice)
    title = fmt_text(resolve_report_lang(saved), ev["titleKey"], ev["title"], **ev["params"])
    # A push service can be slow, and nobody should wait for it after writing a note.
    threading.Thread(target=send_to_people, args=(Path(data_dir), title, params.get("text") or ticket["id"], 4, lambda p: (to is None or p in to) and wants(p)),
                     kwargs={"url": f"/tickets/{ticket['id']}"}, name="ticket-people", daemon=True).start()


def tell_new(data_dir: Path | str, read_settings: ReadSettings, update_settings: UpdateSettings, ticket: dict[str, Any], log: Callable[[str], Any]) -> None:
    """Everybody who may see a new ticket, except who made it. In the background: with many accounts the database is asked a lot."""
    def _run() -> None:
        try:
            saved = read_settings()
            there = _accounts(data_dir, saved)
            to = None if there is None else [p for p in there if p != ticket.get("created_by") and may_see(data_dir, saved, p, ticket)]
            if to != []:
                _tell(data_dir, saved, update_settings, _NEW, "ticket_new", to, ticket, text=str(ticket.get("customer_name") or ""))
        except Exception as exc:
            log(f"Nobody could be told of the new ticket {ticket.get('id')}: {exc}")
    threading.Thread(target=_run, name="ticket-new", daemon=True).start()


def tell_named(req: Any, ticket: dict[str, Any], note: str) -> dict[str, list[str]]:
    """After a note was added: tells everybody it names. Gives who was told, and who wasn't because they may not see the ticket."""
    res: dict[str, list[str]] = {"told": [], "blocked": []}
    saved = req.settings()
    there = (_accounts(req.data_dir, saved) if "@" in note else None) or {}
    for person in named_in(note, list(there)):
        if person == req.actor():
            continue
        sees = may_see(req.data_dir, saved, person, ticket)
        res["told" if sees else "blocked"].append(there[person])
        if sees:
            _tell(req.data_dir, saved, req.update_settings, _MINE, "ticket_mention", [person], ticket, by=there.get(req.actor(), req.actor()), text=note[:200])
    return res


def tell_back(data_dir: Path | str, read_settings: ReadSettings, update_settings: UpdateSettings, ticket: dict[str, Any]) -> None:
    """A ticket that waited is open again: tells whoever has it. A helpdesk may have named somebody who has no account here."""
    saved = read_settings()
    who = str(ticket.get("assignee") or "").casefold()
    person = next((p for p in _accounts(data_dir, saved) or {} if who and p.casefold() == who), "")
    if person and may_see(data_dir, saved, person, ticket):
        _tell(data_dir, saved, update_settings, _MINE, "ticket_back", [person], ticket)
