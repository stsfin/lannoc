"""Reads new e-mails of a mailbox over IMAP, the Gmail API or Microsoft Graph, and takes a message apart.

It only reads: nothing is marked, moved or deleted, so people can use the same mailbox. What is new is worked out from a small
state that the caller keeps in a file. The first look only notes where the mailbox stands; mail from before it is never returned.
"""
from __future__ import annotations

import base64
import datetime
import email
import email.policy
import email.utils
import html
import imaplib
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Any, Iterator

from z9_common import KeyedError, ask_json, service_refused
from z9_mail_sender import SERVICE, access_token, mailbox_can_read, mailbox_token_fits

PER_LOOK = 25  # messages of one look; the rest comes with the next one
_MAX_BYTES = 40_000_000  # of one message. Mail servers take less, so it is whole: what is cut off would be missing without a word
_SEEN = 3000
_OVERLAP = datetime.timedelta(hours=2)  # mail that a service shows late is still found


def read_new(mail: dict[str, Any], box: dict[str, Any], state: dict[str, Any]) -> Iterator[bytes]:
    """The new messages, oldest first. state is changed in place: before the next message comes, the last one counts as done."""
    provider = str(mail.get("provider") or "smtp")
    if provider in SERVICE:
        if not mailbox_token_fits(mail):
            raise KeyedError("emlErrConnect", "The mailbox is not connected. Sign in with Google or Microsoft first.")
        if not mailbox_can_read(mail):
            raise KeyedError("emlErrMayNotRead", "Z9 may only send with this mailbox. Connect it again so that it may also read e-mails.")
        which = f"{provider}|{mail.get('clientId')}|{mail.get('connectedAt')}"
    else:
        which = f"imap|{box.get('imapHost')}|{box.get('imapUser')}"
    if state.get("box") != which:  # another mailbox: start again
        for k in ("uidValidity", "lastUid", "start", "since", "seen"):
            state.pop(k, None)
        state["box"] = which
    yield from (_imap(box, state) if provider not in SERVICE else _service(mail, provider, state))


# --- IMAP -----------------------------------------------------------------------------------------------------------------
def _said(exc: Any) -> str:
    raw = exc.args[0] if getattr(exc, "args", None) else exc
    return " ".join((raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)).split())[:220]


def _ok(answer: tuple[str, list[Any]], host: str) -> list[Any]:
    if answer[0] != "OK":
        raise KeyedError("errServiceAnswer", f"{host} answered: {_said(answer[1][0] if answer[1] else answer[0])}",
                         {"service": host, "status": answer[0], "detail": _said(answer[1][0] if answer[1] else "")})
    return answer[1]


def _uids(con: imaplib.IMAP4, host: str, *what: str) -> list[int]:
    found = _ok(con.uid("SEARCH", *what), host)
    return sorted(int(x) for x in (found[0] or b"").split()) if found else []


def _imap(box: dict[str, Any], state: dict[str, Any]) -> Iterator[bytes]:
    host, port = str(box.get("imapHost") or "").strip(), int(box.get("imapPort") or 993)
    if not host:
        raise KeyedError("tktMailErrImap", "Enter the IMAP server, the user name and the password of the mailbox.")
    con: imaplib.IMAP4 | None = None
    try:
        ctx = ssl.create_default_context()
        if port == 143:  # the one port without TLS from the start; the password never goes out without it
            con = imaplib.IMAP4(host, port, timeout=20)
            con.starttls(ctx)
        else:
            con = imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=20)
        try:
            con.login(str(box.get("imapUser") or ""), _quoted(box.get("imapPassword")))
        except imaplib.IMAP4.abort:
            raise
        except imaplib.IMAP4.error as exc:
            raise KeyedError("emlErrLogin", f"The mail server refused the user name or password: {_said(exc)}", {"detail": _said(exc)}) from exc
        _ok(con.select("INBOX", readonly=True), host)
        validity = str((con.response("UIDVALIDITY")[1] or [b""])[0] or b"")
        if "lastUid" not in state:
            state.update(uidValidity=validity, lastUid=max(_uids(con, host, "ALL"), default=0))
            return
        if state.get("uidValidity") != validity:  # the server has numbered its mail anew
            day = _when(state.get("lastCheck")).strftime("%d-%b-%Y")
            todo = _uids(con, host, "SINCE", day)
            state.update(uidValidity=validity, lastUid=min(todo) - 1 if todo else max(_uids(con, host, "ALL"), default=0))
        else:
            todo = [u for u in _uids(con, host, "UID", f"{int(state['lastUid']) + 1}:*") if u > int(state["lastUid"])]  # "9:*" finds the last one even when it is 8
        for uid in todo[:PER_LOOK]:
            got = _ok(con.uid("FETCH", str(uid), f"(BODY.PEEK[]<0.{_MAX_BYTES}>)"), host)
            raw = next((part[1] for part in got if isinstance(part, tuple) and len(part) > 1), b"")
            if raw:  # else somebody deleted it meanwhile
                yield raw
            state["lastUid"] = uid
    except KeyedError:
        raise
    except (OSError, imaplib.IMAP4.error) as exc:
        why = _said(exc) or type(exc).__name__
        raise KeyedError("commonWrFailed", f"{host}:{port} did not answer: {why}", {"vendor": f"{host}:{port}", "detail": why}) from exc
    finally:
        if con is not None:
            try:
                con.logout()
            except (OSError, imaplib.IMAP4.error):
                pass


def _quoted(password: Any) -> Any:
    """imaplib sends a password as ASCII; other letters have to go as bytes."""
    text = str(password or "")
    if text.isascii():
        return text
    return b'"' + text.replace("\\", "\\\\").replace('"', '\\"').encode("utf-8") + b'"'


# --- Gmail and Microsoft 365 --------------------------------------------------------------------------------------------------
def _when(text: Any) -> datetime.datetime:
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)


def _request(url: str, tok: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})


def _service(mail: dict[str, Any], provider: str, state: dict[str, Any]) -> Iterator[bytes]:
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    if not state.get("start"):
        access_token(mail)  # a sign-in that no longer works is told now, not with the first mail
        state.update(start=now.isoformat(), since=now.isoformat(), seen=[])
        return
    tok = access_token(mail)
    since = _when(state.get("since"))
    seen = list(state.get("seen") or [])
    known = set(seen)
    todo = [i for i in (_gmail_ids if provider == "gmail" else _graph_ids)(tok, since) if i not in known]
    for mid in todo[:PER_LOOK]:
        raw = (_gmail_raw if provider == "gmail" else _graph_raw)(tok, mid)
        if raw:
            yield raw
        seen.append(mid)
        state["seen"] = seen[-_SEEN:]
    if len(todo) <= PER_LOOK:
        state["since"] = max(_when(state["start"]), now - _OVERLAP).isoformat()


def _gmail_ids(tok: str, since: datetime.datetime) -> list[str]:
    out: list[str] = []
    page = ""
    for _ in range(20):
        qs = {"q": f"in:inbox after:{int(since.timestamp())}", "maxResults": "100", **({"pageToken": page} if page else {})}
        res = ask_json("Google", _request("https://gmail.googleapis.com/gmail/v1/users/me/messages?" + urllib.parse.urlencode(qs), tok), 20.0)
        out += [str(m["id"]) for m in res.get("messages") or [] if isinstance(m, dict) and m.get("id")]
        page = str(res.get("nextPageToken") or "")
        if not page:
            break
    return out[::-1]  # Gmail lists the newest first


def _gmail_raw(tok: str, mid: str) -> bytes:
    url = f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{urllib.parse.quote(mid, safe='')}?format=raw"
    raw = str(ask_json("Google", _request(url, tok), 60.0).get("raw") or "")[: _MAX_BYTES // 3 * 4]
    return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))


_GRAPH = "https://graph.microsoft.com/v1.0/"


def _graph_ids(tok: str, since: datetime.datetime) -> list[str]:
    qs = urllib.parse.urlencode({"$filter": f"receivedDateTime ge {since.strftime('%Y-%m-%dT%H:%M:%SZ')}", "$orderby": "receivedDateTime",
                                 "$select": "id", "$top": "100"}, safe="$")
    url, out = f"{_GRAPH}me/mailFolders/inbox/messages?{qs}", []
    for _ in range(20):
        res = ask_json("Microsoft", _request(url, tok), 20.0)
        out += [str(m["id"]) for m in res.get("value") or [] if isinstance(m, dict) and m.get("id")]
        url = str(res.get("@odata.nextLink") or "")
        if not url.startswith(_GRAPH):
            break
    return out


def _graph_raw(tok: str, mid: str) -> bytes:
    try:
        with urllib.request.urlopen(_request(f"{_GRAPH}me/messages/{urllib.parse.quote(mid, safe='')}/$value", tok), timeout=60) as r:
            return r.read(_MAX_BYTES)
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code == 404:  # moved or deleted meanwhile
                return b""
            try:
                why = json.loads(exc.read())["error"]["message"]
            except (ValueError, KeyError, TypeError):
                why = exc.reason
        raise service_refused("Microsoft", exc.code, why) from exc
    except OSError as exc:
        why = str(getattr(exc, "reason", None) or exc)
        raise KeyedError("commonWrFailed", f"Microsoft did not answer: {why}", {"vendor": "Microsoft", "detail": why}) from exc


# --- one message -----------------------------------------------------------------------------------------------------------
class _Text(HTMLParser):
    """The text of an HTML mail, with its line breaks."""

    _BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote", "hr"}
    _HIDDEN = {"style", "script", "head", "title"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        self.hidden += tag in self._HIDDEN
        if tag in self._BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        self.hidden = max(0, self.hidden - (tag in self._HIDDEN))
        if tag in ("p", "div", "tr", "table", "body"):
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.out.append(re.sub(r"\s+", " ", data))


def html_to_text(source: str) -> str:
    p = _Text()
    p.feed(source)
    p.close()
    lines = [re.sub(r"[ \xa0]+", " ", x).strip() for x in "".join(p.out).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u200b\u202a-\u202e\u2066-\u2069]", "", text).strip()


def _header(msg: Any, name: str) -> str:
    try:
        return " ".join(_clean(str(msg.get(name) or "")).split())
    except Exception:  # a header that is broken beyond what the parser forgives
        return ""


def _part_text(part: Any) -> str:
    try:
        return str(part.get_content())
    except Exception:  # an unknown or wrong character set
        raw = part.get_payload(decode=True)
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else ""


def _parts(msg: Any) -> Iterator[Any]:
    """Each part of the message. An e-mail that is attached to it is one part: what is in that one belongs there."""
    yield msg
    if msg.is_multipart() and msg.get_content_type() != "message/rfc822":
        for part in msg.get_payload():
            yield from _parts(part)


def parse(raw: bytes) -> dict[str, Any]:
    """from, name, subject, text, html, pictures, files, id, refs and automatic of a message. html is as it came: nobody may trust it.
    pictures has those that the HTML can show, by their Content-ID. files: (name, content, Content-ID or ""). automatic is "bounce" (could not be
    delivered), "reply" (somebody is away), "list" (a newsletter), "machine" (a device or program wrote it) or ""."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    name, address = next(iter(email.utils.getaddresses([_header(msg, "From")])), ("", ""))
    try:
        body = msg.get_body(preferencelist=("plain", "html"))
    except Exception:
        body = None
    text = _part_text(body) if body is not None else ""
    if body is not None and body.get_content_type() == "text/html":
        text = html_to_text(text)
    try:
        shown = msg.get_body(preferencelist=("html",))
    except Exception:
        shown = None
    files, pictures = [], {}
    for part in _parts(msg):
        try:
            fn = part.get_filename()
        except Exception:
            fn = ""
        fn = " ".join(_clean(html.unescape(str(fn or ""))).split())[:120]
        if part is body or part is shown:
            continue
        cid = _header(part, "Content-ID").strip("<> ")
        attached = part.get_content_type() == "message/rfc822"  # an e-mail as a file
        raw_part = (part.get_payload(0).as_bytes() if attached else part.get_payload(decode=True)) or b""
        if cid and part.get_content_maintype() == "image":
            pictures[cid] = raw_part
        if fn or attached:
            files.append((fn or "message.eml", raw_part, cid))
    address = address.strip().lower()
    return {
        "from": address if re.fullmatch(r"[^@\s<>\"]+@[^@\s<>\"]+", address) else "", "name": " ".join(name.split())[:120],
        "subject": _header(msg, "Subject")[:300], "text": _clean(text), "html": _part_text(shown) if shown is not None else "", "pictures": pictures, "files": files,
        "id": _header(msg, "Message-ID")[:300], "refs": re.findall(r"<[^<>\s]+>", _header(msg, "References") + " " + _header(msg, "In-Reply-To"))[-30:],
        "automatic": _automatic(msg, address),
    }


def _automatic(msg: Any, address: str) -> str:
    auto = _header(msg, "Auto-Submitted").lower()
    local = address.partition("@")[0]
    if msg.get_content_type() == "multipart/report" or local in ("mailer-daemon", "postmaster") or _header(msg, "Return-Path") == "<>":
        return "bounce"
    if auto.startswith("auto-replied") or _header(msg, "X-Autoreply") or _header(msg, "X-Autorespond") or _header(msg, "X-Z9-Auto"):
        return "reply"
    if _header(msg, "Precedence").lower() in ("bulk", "list", "junk") or _header(msg, "List-Id") or _header(msg, "List-Unsubscribe"):
        return "list"
    return "machine" if auto not in ("", "no") or re.match(r"(no|do[-_.]?not)[-_.]?reply", local) else ""


REPLY_MARK = "##-"  # the line over which a reply is written: "##- Write your reply above this line -##"


def only_the_reply(text: str) -> str:
    """What somebody wrote, without the older mail quoted below it."""
    lines = text.split("\n")
    cut = next((i for i, x in enumerate(lines) if REPLY_MARK in x or re.match(r"\s*-{3,} ?(Original Message|Ursprüngliche Nachricht|Alkuperäinen viesti) ?-{3,}", x)), len(lines))
    was_cut, lines = cut < len(lines), lines[:cut]
    while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith(">")):
        was_cut = bool(lines.pop().strip()) or was_cut
    if was_cut:
        # What the mail program writes over the quoted mail: "On Monday ... wrote:" or a block "From: / Sent: / To: / Subject:"
        block = len(lines)
        while block and (not lines[block - 1].strip() or re.match(r"[*\s]*[^\s:][^:]{0,24}:[*\s]", lines[block - 1] + " ")):
            block -= 1
        if sum(bool(x.strip()) for x in lines[block:]) >= 3:
            lines = lines[:block]
        elif lines and lines[-1].rstrip().endswith(":"):
            start, date = len(lines) - 1, r"\d{4}|\d:\d\d"
            if start and re.search(date, lines[start - 1]) and not re.search(date, lines[start]):  # a long one goes over two lines
                start -= 1
            lines = lines[:start]
        while lines and re.fullmatch(r"[\s_>-]*", lines[-1]):
            lines.pop()
    return "\n".join(lines).strip() or text.strip()
