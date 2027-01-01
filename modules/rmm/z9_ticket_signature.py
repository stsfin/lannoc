"""The signature below e-mails to customers: one for the whole company, or else each person's own.

An administrator makes the one of the company (/api/mail/tickets/signature), with a logo, colors and links. {name} and {phone} stand for whoever
writes. A line whose value is missing is left out, so an e-mail that Z9 sends by itself has only the lines of the company. It is saved in
ticket_signature.json with its pictures. Without it, the text that a person wrote under My account goes below what they send.
"""
from __future__ import annotations

import base64
import html
import re
from pathlib import Path
from typing import Any

from z9_common import KeyedError, read_json, write_json
from z9_mail_account import admin
from z9_my_account import own_profile, people, signed_in
from z9_ticket_format import Shaped, from_text, shape
from z9_ticket_mail_html import preview
from z9_ticket_pictures import MIME, kind_of

MAX_LOGO = 300 * 1024
_BREAK = re.compile(r"</?(?:p|div|h3|h4|blockquote|pre|ul|ol|li|table|tbody|thead|tr|td|th)\b[^>]*>|<[bh]r>")
_PLACE = re.compile(r"\{(name|phone)\}")


def _path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "ticket_signature.json"


def company(data_dir: Path | str) -> str:
    return str(read_json(_path(data_dir), {}, dict).get("html") or "")


def _clean(source: Any) -> Shaped:
    size = 0

    def keep(raw: bytes) -> str:
        nonlocal size
        size += len(raw)
        if not kind_of(raw) or size > MAX_LOGO:
            raise KeyedError("tktErrLogo", "The pictures of the signature can have 300 KB in all, as PNG, JPEG, GIF or WebP.")
        return f'src="data:{MIME[kind_of(raw)]};base64,{base64.b64encode(raw).decode()}"'
    return shape(source, keep=keep, colors=True)


def filled(source: str, values: dict[str, str]) -> str:
    """The signature for one person. A line that names a value they don't have loses its text."""
    tokens, line, out = re.split(r"(<[^>]+>)", source), [], []

    def end(tag: str) -> None:
        text = "".join(line)
        missing = any(not values.get(m) for m in _PLACE.findall(re.sub(r"<[^>]*>", "", text)))
        out.extend(x for x in line if x.startswith("<") or not missing)
        if not (missing and tag == "<br>"):
            out.append(tag)
        line.clear()
    for x in tokens:
        if _BREAK.fullmatch(x):
            end(x)
        else:
            line.append(x)
    end("")
    return _PLACE.sub(lambda m: html.escape(values.get(m[1]) or ""), "".join(out))


def _values(data_dir: Path | str, settings: dict[str, Any], person: str) -> dict[str, str]:
    who = next((p for p in people(data_dir, settings) if person and person in p["names"]), None)
    return {"name": str((who or {}).get("displayName") or ""), "phone": str(own_profile(data_dir, person).get("phone") or "") if person else ""}


def below(data_dir: Path | str, settings: dict[str, Any], person: str = "") -> tuple[str, str]:
    """What stands below an e-mail, as HTML and as text. person: whoever writes, "" when Z9 does."""
    ours = company(data_dir)
    if ours:
        source = filled(ours, _values(data_dir, settings, person))
        return source, shape(re.sub(r"<img [^>]*>", "", source)).text
    own = str(own_profile(data_dir, person).get("signature") or "") if person else ""
    return from_text(own), own


def signed(text: str, sign: str) -> str:
    """"-- " is the line by which mail programs know a signature."""
    return f"{text}\n\n-- \n{sign}" if sign else text


# --- routes
def _route_mine(req: Any) -> None:
    """What goes below the e-mails of whoever asks."""
    usr = signed_in(req)
    if usr is not None:
        source, _ = below(req.data_dir, req.settings(), req.actor())
        req.send(200, {"ok": True, "company": bool(company(req.data_dir)), "html": source and preview(req.data_dir, source)})


def _route_company(req: Any) -> None:
    if admin(req):
        req.send(200, {"ok": True, "html": company(req.data_dir)})


def _route_company_save(req: Any) -> None:
    got = _clean(req.body(allow_empty=False).get("html"))
    source = got.html if got.text or got.rich else ""
    write_json(_path(req.data_dir), {"html": source})
    req.send(200, {"ok": True, "html": source})


def _route_preview(req: Any) -> None:
    """An e-mail as the customer sees it. html: a signature that is not saved yet. auto: an e-mail that Z9 writes by itself."""
    body = req.body(allow_empty=False)
    if isinstance(body.get("html"), str):
        sign = filled(_clean(body["html"]).html, _values(req.data_dir, req.settings(), req.actor()))
    else:
        sign = below(req.data_dir, req.settings(), "" if body.get("auto") is True else req.actor())[0]
    req.send(200, {"ok": True, "html": preview(req.data_dir, from_text(str(body.get("text") or "")[:4000]), sign)})


ROUTES = [
    ("GET", "/api/v57/tickets/signature", _route_mine, None),
    ("GET", "/api/mail/tickets/signature", _route_company, None),
    ("POST", "/api/mail/tickets/signature", _route_company_save, None),
    ("POST", "/api/mail/tickets/preview", _route_preview, None),
]
