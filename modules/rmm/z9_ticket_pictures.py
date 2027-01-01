"""The pictures in the texts of tickets (/api/v57/tickets/picture), as files in the folder ticket_pictures.

A file is called after its content, so the logo that comes with every e-mail of a customer is there once. Only who may see a ticket gets its
pictures. They go with the last ticket that has them.
"""
from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_ticket_format import Shaped, shape

MAX_PICTURE = 5 * 1024 * 1024
_MOST = 20  # in one text
_NAME = re.compile(r"[0-9a-f]{32}\.(?:png|jpg|gif|webp)")
MIME = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


def kind_of(raw: bytes) -> str:
    """png, jpg, gif or webp by its first bytes, or ""."""
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return next((k for k, start in (("png", b"\x89PNG\r\n\x1a\n"), ("jpg", b"\xff\xd8\xff"), ("gif", b"GIF8")) if raw.startswith(start)), "")


def _folder(data_dir: Path | str) -> Path:
    return Path(data_dir) / "ticket_pictures"


def refused() -> KeyedError:
    return KeyedError("tktErrPicture", "This is no PNG, JPEG, GIF or WebP picture, or it is too large.")


def with_pictures(data_dir: Path | str, source: Any, lenient: bool = False, **how: Any) -> Shaped:
    """shape() that keeps the pictures of the text. lenient: a picture that cannot be kept is left out (an e-mail), else it is refused."""
    count = 0

    def keep(raw: bytes) -> str:
        nonlocal count
        count += 1
        kind = kind_of(raw)
        if not kind or len(raw) > MAX_PICTURE or count > _MOST:
            if lenient:
                return ""
            raise refused()
        name = f"{hashlib.sha256(raw).hexdigest()[:32]}.{kind}"
        path = _folder(data_dir) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and path.stat().st_size == len(raw):
            os.utime(path)
        else:
            path.write_bytes(raw)
        return f'data-pic="{name}"'
    return shape(source, keep=keep, **how)


def body_of(data_dir: Path | str, body: dict[str, Any], field: str, size: int) -> dict[str, str]:
    """The text of a request and, when it has formatting, its HTML: {"text", "html"}."""
    text = str(body.get(field) or "").strip()[:size]
    if not isinstance(body.get("html"), str) or not body["html"].strip():
        return {"text": text}
    got = with_pictures(data_dir, body["html"])
    return {"text": text or got.text[:size], **({"html": got.html} if got.rich else {})}


def names_in(ticket: dict[str, Any]) -> set[str]:
    return {m for x in (ticket, *(ticket.get("notes") or [])) if x.get("html") for m in re.findall(r'data-pic="([0-9a-f.a-z]+)"', x["html"])}


def read(data_dir: Path | str, name: str) -> bytes:
    """The picture, or nothing when it is gone."""
    path = _folder(data_dir) / name
    return path.read_bytes() if _NAME.fullmatch(name) and path.is_file() else b""


def tidy(data_dir: Path | str, left: list[dict[str, Any]], gone: list[dict[str, Any]]) -> None:
    """Deletes the pictures of these tickets that no other one has, and those of a text that was never saved."""
    folder = _folder(data_dir)
    if not folder.is_dir():
        return
    used, old = set().union(*map(names_in, left)), set().union(*map(names_in, gone))
    for path in folder.iterdir():
        if path.name in used or not _NAME.fullmatch(path.name):
            continue
        try:
            if path.name in old or time.time() - path.stat().st_mtime > 3600:
                path.unlink()
        except OSError:
            pass  # somebody is reading it: the next time


def _route_picture(req: Any) -> None:
    from z9_tickets import _ticket_scope, list_tickets
    tid, name = req.query("id").strip(), req.query("name").strip()
    ticket = next((t for t in list_tickets(req.data_dir)["tickets"] if t.get("id") == tid), None)
    if not _ticket_scope(req, *([(str(ticket.get("customer_id") or ""), str(ticket.get("site") or ""))] if ticket else []))[0]:
        return
    raw = read(req.data_dir, name) if ticket and name in names_in(ticket) else b""
    if not raw:
        req.send(404, KeyedError("imgErrGone", "This picture no longer exists.").refusal())
        return
    req.send_bytes(200, MIME[name.rpartition(".")[2]], raw, {
        "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cross-Origin-Resource-Policy": "same-origin"})


ROUTES = [
    ("GET", "/api/v57/tickets/picture", _route_picture, None),
]
