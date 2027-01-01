"""Tickets by e-mail (/api/mail/tickets*, /api/v57/tickets/reply): a new e-mail opens a ticket, an answer becomes a note on it, and
the technician's reply goes back to the sender.

The mailbox is read by z9_mail_reader.py and the mail sent with the account of z9_mail_account.py. What is on is saved under
"ticketMail" in the settings, where the mailbox stands in ticket_mail.json. Every mail of a ticket has its number in the subject.

Two programs that answer each other would never stop. So mail that a program sent by itself gets no answer, answers of absent
people and newsletters are left out, and no sender can open more than a few tickets in an hour.
"""
from __future__ import annotations

import email.utils
import html
import re
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, now_iso, read_json, secret_for, write_json
from z9_mail_account import account, admin, can_read, refusal
from z9_mail_reader import REPLY_MARK, html_to_text, only_the_reply, parse, read_new
from z9_mail_sender import SERVICE, mail_ready, send_report_email
from z9_page_text import fmt_text, resolve_report_lang
from z9_report_files import number_or
from z9_rmm_customers import list_customers
from z9_ticket_files import for_mail, from_mail, take_in
from z9_ticket_format import from_text
from z9_ticket_mail_html import letter
from z9_ticket_mail_texts import text_for
from z9_ticket_pictures import with_pictures
from z9_ticket_signature import below, signed
from z9_tickets import _ticket_owner, _ticket_scope, create_ticket, final_ticket, list_tickets, update_ticket, way_in

_ADDRESS = re.compile(r"[^@\s<>\",;:()]+@[^@\s<>\",;:()]+\.[^@\s<>\",;:()]+")
# Everybody can have an address there: the same domain does not mean the same company.
_PUBLIC = frozenset("""gmail.com googlemail.com outlook.com hotmail.com live.com msn.com yahoo.com icloud.com me.com mac.com aol.com gmx.com gmx.de
gmx.net web.de t-online.de proton.me protonmail.com mail.com zoho.com yandex.com qq.com 163.com 126.com naver.com orange.fr free.fr wanadoo.fr
laposte.net libero.it virgilio.it seznam.cz wp.pl o2.pl onet.pl interia.pl ziggo.nl kpnmail.nl telenet.be bluewin.ch telia.com""".split())
_PER_HOUR = 10  # new tickets of one sender
_LOCK = threading.Lock()  # one look into the mailbox at a time
_recent: dict[str, deque[float]] = {}


def _config(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("ticketMail")
    return dict(cfg) if isinstance(cfg, dict) else {}


def _state_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "ticket_mail.json"


def _domain(address: str) -> str:
    return address.rpartition("@")[2].lower()


def _own(mail: dict[str, Any], cfg: dict[str, Any]) -> set[str]:
    return {m.lower() for x in (mail.get("from"), mail.get("username"), cfg.get("imapUser")) for m in _ADDRESS.findall(str(x or ""))}


def _customer_of(data_dir: Path | str, address: str) -> dict[str, Any] | None:
    """The customer whose contact has this address, else the only one with its domain."""
    domain, same_domain = _domain(address), []
    for c in list_customers(Path(data_dir))["customers"]:
        contact = str(c.get("contact") or "").lower()
        if address in _ADDRESS.findall(contact):
            return c
        if domain not in _PUBLIC and domain in re.findall(r"@([^\s<>\",;:()]+)", contact):
            same_domain.append(c)
    return same_domain[0] if len(same_domain) == 1 else None


def _may_write(data_dir: Path | str, ticket: dict[str, Any], address: str, cfg: dict[str, Any]) -> bool:
    """The number of a ticket can be guessed: only people who have to do with it add to it."""
    asked = str(ticket.get("requester_email") or "")
    if address == asked or address in _ADDRESS.findall(str(cfg.get("notify") or "").lower()):
        return True
    if asked and _domain(address) == _domain(asked) and _domain(address) not in _PUBLIC:
        return True
    customer = _customer_of(data_dir, address) if ticket.get("customer_id") else None
    return bool(customer and customer["id"] == ticket["customer_id"])


def _ticket_of(data_dir: Path | str, got: dict[str, Any]) -> dict[str, Any] | None:
    rows = list_tickets(data_dir)["tickets"]
    named = set(re.findall(r"\bTKT-[0-9A-F]{6}\b", got["subject"].upper()))
    refs = set(got["refs"])
    return next((t for t in rows if t.get("id") in named), None) or next((t for t in rows if refs & set(t.get("mail_ids") or [])), None)


def _too_many(address: str) -> bool:
    now, times = time.monotonic(), _recent.setdefault(address, deque())
    while times and now - times[0] > 3600:
        times.popleft()
    if len(times) >= _PER_HOUR:
        return True
    times.append(now)
    return False


def _cut(text: str, size: int) -> str:
    return text if len(text) <= size else text[: size - 1] + "…"


def _letters(text: str) -> int:
    return len(re.sub(r"\s", "", text))


def _written(data_dir: Path | str, got: dict[str, Any], lang: str, field: str, size: int) -> dict[str, Any]:
    """What the e-mail says: its text, its files and, when it has formatting, its HTML with the pictures in it. The names of files that Z9
    could not keep stand below. field: "note" for an answer, without the older mail below it."""
    answer = field == "note"
    text, rich, used = (only_the_reply(got["text"]) or "…") if answer else got["text"], "", frozenset()
    if got["html"]:
        plain = html_to_text(got["html"])
        shaped = with_pictures(data_dir, got["html"], lenient=True, cids=got["pictures"], reply=answer,
                               chars=_letters(only_the_reply(plain)) if answer else None)
        # Where the mail program hides the older mail differs. When much is missing, the text alone is the safe choice.
        if shaped.rich and _letters(shaped.text) >= min(_letters(text), 15_000) * 0.6:
            rich, used = shaped.html, shaped.used
    kept, files = from_mail(data_dir, [(name, raw) for name, raw, cid in got["files"] if not cid or cid not in used])
    if files:
        line = _cut(fmt_text(lang, "tktMailFiles", "Attachments (in the mailbox): {files}", files=", ".join(files)), 600)
        text = _cut(text, size - len(line) - 2) + "\n\n" + line
        rich = rich and f"{rich}<p>{html.escape(line, quote=False)}</p>"
    return {field: _cut(text, size), "kept_files": kept, **({"html": rich} if rich else {})}


def take(data_dir: Path | str, settings: dict[str, Any], raw: bytes) -> str:
    """One e-mail. "ticket", "note", or why nothing was made of it."""
    cfg, mail, got = _config(settings), account(settings), parse(raw)
    sender = got["from"]
    if not sender or sender in _own(mail, cfg):
        return "own"
    if got["automatic"] in ("bounce", "reply", "list"):
        return got["automatic"]
    ticket = _ticket_of(data_dir, got)
    if ticket and got["id"] and got["id"] in (ticket.get("mail_ids") or []):
        return "again"
    customer = _customer_of(data_dir, sender)
    lang = resolve_report_lang(settings, customer=customer)
    named, ticket = ticket, final_ticket(list_tickets(data_dir)["tickets"], ticket)  # a duplicate passes its e-mails on
    if ticket and named and (_may_write(data_dir, ticket, sender, cfg) or _may_write(data_dir, named, sender, cfg)):
        if got["id"] and got["id"] in (ticket.get("mail_ids") or []):
            return "again"
        reopen = {"status": "open"} if ticket.get("status") in ("resolved", "closed", "pending") and sender in (ticket.get("requester_email"), named.get("requester_email")) else {}
        update_ticket(data_dir, {"id": ticket["id"], **_written(data_dir, got, lang, "note", 2000), "mail_id": got["id"], **reopen},
                      actor=f"mail:{sender}")
        return "note"
    if got["id"] and any(got["id"] in (t.get("mail_ids") or []) for t in list_tickets(data_dir)["tickets"]):
        return "again"
    if cfg.get("who") == "known" and not customer:
        return "unknown"
    if _too_many(sender):
        return "many"
    made = create_ticket(data_dir, {
        "title": got["subject"] or fmt_text(lang, "tktMailNoSubject", "(no subject)"), **_written(data_dir, got, lang, "description", 4000), "source": "email",
        "requester_email": sender, "mail_ids": [got["id"]] if got["id"] else [], "customer_id": (customer or {}).get("id"),
        "customer_name": (customer or {}).get("name") or got["name"] or sender,
    }, actor=f"mail:{sender}")
    if made.get("ok") and cfg.get("confirm") and not got["automatic"] and mail_ready(mail):
        _mail_ticket(data_dir, settings, made["ticket"], sender, text_for(data_dir, settings, "received", made["ticket"]), auto=True, answers=got["id"], sign=below(data_dir, settings))
    return "ticket"


def _mail_ticket(data_dir: Path | str, settings: dict[str, Any], ticket: dict[str, Any], to: str, text: str, auto: bool, answers: str = "",
                 sign: tuple[str, str] = ("", ""), rich: str = "", files: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Sends a mail about a ticket, as text and as HTML. Its ID is kept, so that an answer without the number finds the ticket too.
    sign: the signature as HTML and as text. rich: the text with its formatting, when it has any."""
    mail, cfg = account(settings), _config(settings)
    box = next(iter(_ADDRESS.findall(str(cfg.get("imapUser") or ""))), "") if mail.get("provider") not in SERVICE else ""
    sender = next(iter(_ADDRESS.findall(str(mail.get("from") or mail.get("username") or ""))), "")
    mid = email.utils.make_msgid(domain=_domain(sender) or "z9.invalid")
    headers = {"Message-ID": mid}
    if box and box.lower() != sender.lower():
        headers["Reply-To"] = box  # the answer has to arrive where Z9 looks
    if answers:
        headers.update({"In-Reply-To": answers, "References": answers})
    if auto:
        headers.update({"Auto-Submitted": "auto-generated", "X-Auto-Response-Suppress": "All", "X-Z9-Auto": "1"})
    lang = resolve_report_lang(settings)
    listens = bool(cfg.get("enabled"))
    mark = f"{REPLY_MARK} {fmt_text(lang, 'tktMailAbove', 'Write your reply above this line')} -##" if listens else ""
    page = letter(data_dir, rich or from_text(text), sign[0], mark)
    res = send_report_email({**mail, "to": to}, f"[{ticket['id']}] {ticket['title']}", (mark and mark + "\n\n") + signed(text, sign[1]), for_mail(data_dir, files or []), headers,
                            html=page.html, pictures=page.pictures)
    if res.get("ok"):
        update_ticket(data_dir, {"id": ticket["id"], "mail_id": mid}, actor="mail:")
    return res


# --- the mailbox -------------------------------------------------------------------------------------------------------------
def check(data_dir: Path | str, settings: dict[str, Any]) -> dict[str, Any]:
    """Reads the new e-mails. The state is saved after each one: after a crash none is taken twice."""
    path = _state_path(data_dir)
    done = {"tickets": 0, "notes": 0, "skipped": 0}
    with _LOCK:
        state = read_json(path, {}, dict)
        try:
            for raw in read_new(account(settings), _config(settings), state):
                try:
                    what = take(data_dir, settings, raw)
                except KeyedError:  # the tickets cannot be saved: this mail waits
                    raise
                except Exception as exc:  # one odd mail must not stop all that come after it
                    what = f"error: {type(exc).__name__}"
                done[{"ticket": "tickets", "note": "notes"}.get(what, "skipped")] += 1
                if what not in ("ticket", "note", "own", "again"):
                    got = parse(raw)
                    state["left"] = [{"at": now_iso(), "from": got["from"], "subject": got["subject"][:120], "why": what}, *(state.get("left") or [])][:5]
                state["made"] = int(state.get("made") or 0) + (what == "ticket")
                write_json(path, state)
            state.update(lastError="", lastErrorKey="", lastErrorParams={})
            res: dict[str, Any] = {"ok": True, **done}
        except Exception as exc:
            res = {**refusal(exc), **done}
            state.update(lastError=res["error"], lastErrorKey=res.get("error_key") or "", lastErrorParams=res.get("error_params") or {})
        state["lastCheck"] = now_iso()
        write_json(path, state)
    return res


def maybe_check(data_dir: Path | str, settings: dict[str, Any], log: Callable[[str], Any]) -> None:
    """Once a minute, in a thread of its own: a slow mail server must not hold up the other jobs."""
    if not _config(settings).get("enabled") or _LOCK.locked():
        return

    def _run() -> None:
        try:
            before = str(read_json(_state_path(data_dir), {}, dict).get("lastError") or "")
            res = check(data_dir, settings)
            if not res.get("ok") and res.get("error") != before:  # not every minute the same line
                log(f"E-mails for tickets could not be read: {res.get('error')}")
        except Exception as exc:
            log(f"E-mails for tickets could not be read: {exc}")

    threading.Thread(target=_run, name="ticket-mail", daemon=True).start()


# --- out ------------------------------------------------------------------------------------------------------------------------
def _for_technicians(ticket: dict[str, Any]) -> str:
    facts = [str(ticket.get(k) or "") for k in ("customer_name", "site", "hostname", "requester_email", "priority")]
    return "\n".join([" · ".join(dict.fromkeys(x for x in facts if x)), "", str(ticket.get("description") or "")])


def _customer_hears(cfg: dict[str, Any], event: str, ticket: dict[str, Any]) -> str:
    """Which text goes to the customer now, or ""."""
    if not ticket.get("requester_email") or ticket.get("no_mail"):
        return ""
    if event == "created":  # by a technician. A customer who wrote gets theirs in take()
        return "logged" if cfg.get("tellLogged") and way_in(ticket.get("source")) in ("phone", "call", "person") else ""
    return "done" if cfg.get("tellDone") and ticket.get("close_reason") not in ("spam", "duplicate") else ""


def tell(data_dir: Path | str, read_settings: Callable[[], dict[str, Any]], event: str, ticket: dict[str, Any], log: Callable[[str], Any]) -> None:
    """Called by the ticket desk: a new ticket goes to the technicians, and the customer hears of a new or a finished one. In the background."""
    def _run() -> None:
        try:
            settings = read_settings()
            cfg = _config(settings)
            if not mail_ready(account(settings)):
                return
            mails = [(str(cfg["notify"]), _for_technicians(ticket), ("", ""))] if event == "created" and cfg.get("notify") else []
            kind = _customer_hears(cfg, event, ticket)
            if kind:
                mails.append((str(ticket["requester_email"]), text_for(data_dir, settings, kind, ticket), below(data_dir, settings)))
            for to, text, sign in mails:
                res = _mail_ticket(data_dir, settings, ticket, to, text, auto=True, sign=sign)
                if not res.get("ok"):
                    log(f"E-mail about {ticket['id']} could not be sent: {res.get('error')}")
        except Exception as exc:
            log(f"E-mail about a ticket could not be sent: {exc}")

    threading.Thread(target=_run, name="ticket-mail-out", daemon=True).start()


def reply(data_dir: Path | str, settings: dict[str, Any], ticket_id: str, text: str, actor: str, first: bool = False, rich: Any = "", files: Any = None) -> dict[str, Any]:
    """Sends the text to whoever asked, and keeps it as a note. rich: the same with formatting. first: sends the text the ticket was opened with."""
    ticket = next((t for t in list_tickets(data_dir)["tickets"] if t.get("id") == ticket_id), None)
    if not ticket:
        return {"ok": False, "error": "Ticket not found"}
    to, text, rich = str(ticket.get("requester_email") or ""), str((ticket.get("description") if first else text) or "").strip(), ticket.get("html") if first else rich
    if not to:
        return KeyedError("tktMailErrNobody", "This ticket did not come by e-mail, so there is no address to reply to.").refusal()
    if not (text or first or files) or len(text) > (4000 if first else 2000):
        return KeyedError("errFillFields", "Write a reply of up to 2000 characters.").refusal()
    if not mail_ready(account(settings)):
        return KeyedError("tktMailErrSetUp", "E-mail is not set up yet (Settings, Email).").refusal()
    kept = ticket.get("files") or [] if first else take_in(data_dir, files)
    shaped = with_pictures(data_dir, rich) if isinstance(rich, str) and rich else None
    rich = shaped.html if shaped and shaped.rich else ""
    res = _mail_ticket(data_dir, settings, ticket, to, shaped.text if shaped and rich else text, auto=False, answers=next(iter(reversed(ticket.get("mail_ids") or [])), ""),
                       sign=below(data_dir, settings, actor), rich=rich, files=kept)
    if not res.get("ok"):
        return res
    return update_ticket(data_dir, {"id": ticket_id, **({"first_mailed_to": to} if first else {"note": text, "html": rich, "kept_files": kept, "mailed_to": to})}, actor=actor)


# --- routes ---------------------------------------------------------------------------------------------------------------------
def _route_reply(req: Any) -> None:
    body = req.body(allow_empty=False)
    tid = str(body.get("id") or "")
    if _ticket_scope(req, _ticket_owner(req.data_dir, tid))[0]:
        req.send_result(reply(req.data_dir, req.settings(), tid, body.get("text"), req.actor(), body.get("first") is True, body.get("html"), body.get("files")))


def _route_settings(req: Any) -> None:
    if not admin(req):
        return
    settings = req.settings()
    cfg, mail, state = _config(settings), account(settings), read_json(_state_path(req.data_dir), {}, dict)
    provider = str(mail.get("provider") or "smtp")
    req.send(200, {
        "ok": True,
        "tickets": {
            "enabled": bool(cfg.get("enabled")), "who": "known" if cfg.get("who") == "known" else "all", "confirm": bool(cfg.get("confirm", True)),
            "tellLogged": bool(cfg.get("tellLogged")), "tellDone": bool(cfg.get("tellDone")), "notify": str(cfg.get("notify") or ""), "imapHost": str(cfg.get("imapHost") or ""),
            "imapPort": number_or(cfg.get("imapPort"), 993), "imapUser": str(cfg.get("imapUser") or ""), "hasPassword": bool(cfg.get("imapPassword")),
        },
        "service": SERVICE.get(provider, ""), "mayRead": can_read(mail), "ready": mail_ready(mail),
        "state": {"lastCheck": "", "lastError": "", "lastErrorKey": "", "lastErrorParams": {}, "made": 0, "left": [],
                  **{k: state[k] for k in ("lastCheck", "lastError", "lastErrorKey", "lastErrorParams", "made", "left") if k in state}},
    })


def _route_settings_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    notify = re.split(r"[,;\s]+", str(body.get("notify") or "").strip())
    for x in filter(None, notify):
        if not _ADDRESS.fullmatch(x):
            raise KeyedError("emlErrAddress", f"{x[:100]} is not an e-mail address.", {"address": x[:100]})
    port = number_or(body.get("imapPort") or 993, 0)
    if not 1 <= port <= 65535:
        raise ValueError("The IMAP port must be a number from 1 to 65535.")

    def _mut(cur: dict[str, Any]) -> None:
        old = _config(cur)
        host, user = str(body.get("imapHost") or "").strip()[:200], str(body.get("imapUser") or "").strip()[:254]
        imap = account(cur).get("provider") not in SERVICE
        try:
            password = secret_for(body.get("imapPassword"), old.get("imapPassword") if user else "", host, old.get("imapHost"))
        except KeyedError:
            if imap:
                raise
            password = ""
        if body.get("enabled") is True and imap and not (host and user and password):
            raise KeyedError("tktMailErrImap", "Enter the IMAP server, the user name and the password of the mailbox.")
        cur["ticketMail"] = {
            "enabled": body.get("enabled") is True, "who": "known" if body.get("who") == "known" else "all", "confirm": body.get("confirm") is True,
            "tellLogged": body.get("tellLogged") is True, "tellDone": body.get("tellDone") is True, "notify": ", ".join(x for x in notify if x), "imapHost": host, "imapPort": port, "imapUser": user, "imapPassword": password,
        }

    req.update_settings(_mut)
    req.send(200, {"ok": True})


def _route_check(req: Any) -> None:
    req.send_result(check(req.data_dir, req.settings()))


ROUTES = [
    ("POST", "/api/v57/tickets/reply", _route_reply, None),
    ("GET", "/api/mail/tickets", _route_settings, None),
    ("POST", "/api/mail/tickets", _route_settings_save, None),
    ("POST", "/api/mail/tickets/check", _route_check, None),
]
