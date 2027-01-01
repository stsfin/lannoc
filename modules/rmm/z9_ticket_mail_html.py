"""An e-mail about a ticket as HTML, beside its plain text. Every picture goes inside the e-mail, so that it shows without loading anything."""
from __future__ import annotations

import base64
import hashlib
import html
import re
from pathlib import Path
from typing import Any, NamedTuple

from z9_ticket_pictures import MIME, kind_of, read

_FONT = "font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.5;color:#222222"


class Letter(NamedTuple):
    html: str
    pictures: list[tuple[str, str, bytes]]  # Content-ID, type, content


def _inside(source: str, load: Any, put: Any) -> str:
    """The pictures of our own clean HTML put in by put(). One that only stands on the internet is left out."""
    def one(m: re.Match[str]) -> str:
        pic, data = re.search(r'data-pic="([^"]+)"', m[0]), re.search(r'src="data:[a-z/]+;base64,([A-Za-z0-9+/=]+)"', m[0])
        raw = load(pic[1]) if pic else base64.b64decode(data[1]) if data else b""
        kind = kind_of(raw)
        if not kind:
            return ""
        alt, width = re.search(r'alt="[^"]*"', m[0]), re.search(r'width="\d+"', m[0])
        return f'<img src="{put(raw, kind)}" {alt[0] if alt else ""} {width[0] if width else ""} style="max-width:100%;height:auto">'
    return re.sub(r"<img [^>]*>", one, source)


def _page(body: str, sign: str, mark: str) -> str:
    top = f'<p style="color:#888888;font-size:12px">{html.escape(mark)}</p>' if mark else ""
    below = f'<div style="margin-top:20px">{sign}</div>' if sign else ""
    return f'<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="{_FONT}">{top}<div>{body}</div>{below}</body></html>'


def letter(data_dir: Path | str, body: str, sign: str = "", mark: str = "") -> Letter:
    """body and sign: HTML from z9_ticket_format.py."""
    pictures: dict[str, tuple[str, str, bytes]] = {}

    def put(raw: bytes, kind: str) -> str:
        cid = f"{hashlib.sha256(raw).hexdigest()[:24]}@z9"
        pictures[cid] = (cid, MIME[kind], raw)
        return f"cid:{cid}"
    page = _inside(_page(body, sign, mark), lambda name: read(data_dir, name), put)
    return Letter(page, list(pictures.values()))


def preview(data_dir: Path | str, body: str, sign: str = "") -> str:
    """The same page to look at in a browser, with its pictures in it."""
    return _inside(_page(body, sign, ""), lambda name: read(data_dir, name), lambda raw, kind: f"data:{MIME[kind]};base64,{base64.b64encode(raw).decode()}")
