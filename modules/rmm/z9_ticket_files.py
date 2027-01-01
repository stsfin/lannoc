"""Files of tickets (/api/v57/tickets/file): what customers attach to their e-mails, and what technicians attach to answers and notes.

They are in the folder ticket_files, each called after its content, so the same file is there once. A message names its files:
"files": [{"id", "name", "size"}]. Nothing opens or checks them: the page can only download them. They go with the last ticket that has them.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import mimetypes
import os
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any, Iterable

from z9_common import KeyedError

MAX_MESSAGE = 15 * 1024 * 1024  # of one answer or note. Most mail servers take 25 MB, and an e-mail makes files a third larger
_MOST = 20  # in one message
_MAX_FOLDER = 5 * 1024 ** 3  # then files of e-mails stay in the mailbox: nobody can fill the disk from outside
_ID = re.compile(r"[0-9a-f]{32}")


def _folder(data_dir: Path | str) -> Path:
    return Path(data_dir) / "ticket_files"


def _name(raw: Any) -> str:
    """The name without folders and without letters that hide what kind of file it is."""
    text = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "", str(raw or "")).replace("\\", "/").rpartition("/")[2]
    text = " ".join(re.sub(r'[<>:"|?*]', "_", text).split()).strip(". ")
    stem, dot, end = text.rpartition(".")
    return (f"{stem[:110]}.{end[:10]}" if dot and stem else text[:120]) or "file"


def _put(data_dir: Path | str, name: Any, raw: bytes) -> dict[str, Any]:
    fid = hashlib.sha256(raw).hexdigest()[:32]
    path = _folder(data_dir) / fid
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.stat().st_size == len(raw):
        os.utime(path)
    else:
        path.write_bytes(raw)
    return {"id": fid, "name": _name(name), "size": len(raw)}


def take_in(data_dir: Path | str, given: Any) -> list[dict[str, Any]]:
    """Files that a technician attached: [{"name", "data": base64}]."""
    rows = given if isinstance(given, list) else []
    some: list[tuple[Any, bytes]] = []
    for x in rows:
        try:
            some.append((x["name"], base64.b64decode(x["data"], validate=True)))
        except (TypeError, KeyError, binascii.Error, ValueError):
            raise ValueError('files must be a list of {"name", "data"}, with the content as base64.') from None
    if len(some) > _MOST or sum(len(raw) for _, raw in some) > MAX_MESSAGE:
        raise KeyedError("tktErrFiles", f"One message can have {_MOST} files with {MAX_MESSAGE // 1024 ** 2} MB in all.", {"n": _MOST, "mb": MAX_MESSAGE // 1024 ** 2})
    return [_put(data_dir, name, raw) for name, raw in some]


def from_mail(data_dir: Path | str, some: Iterable[tuple[str, bytes]]) -> tuple[list[dict[str, Any]], list[str]]:
    """The files of an e-mail that Z9 keeps now, and the names of those that stay in the mailbox only."""
    folder = _folder(data_dir)
    room = _MAX_FOLDER - (sum(p.stat().st_size for p in folder.iterdir() if p.is_file()) if folder.is_dir() else 0)
    kept: list[dict[str, Any]] = []
    left: list[str] = []
    for name, raw in some:
        room -= len(raw)
        if not raw or room < 0 or len(kept) >= _MOST:
            left.append(name)
        else:
            kept.append(_put(data_dir, name, raw))
    return kept, left


def for_mail(data_dir: Path | str, files: list[dict[str, Any]]) -> list[tuple[str, str, bytes]]:
    """The files as an e-mail takes them: name, type, content."""
    out = []
    for f in files:
        path = _folder(data_dir) / f["id"]
        if not path.is_file():
            raise KeyedError("tktErrFileGone", f"The file {f['name']} is no longer there.", {"name": f["name"]})
        out.append((f["name"], mimetypes.guess_type(f["name"])[0] or "application/octet-stream", path.read_bytes()))
    return out


def files_in(ticket: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f["id"]: f for x in (ticket, *(ticket.get("notes") or [])) for f in x.get("files") or []}


def tidy_files(data_dir: Path | str, left: list[dict[str, Any]], gone: list[dict[str, Any]]) -> None:
    """Deletes the files of these tickets that no other one has, and those of a message that was never saved."""
    folder = _folder(data_dir)
    if not folder.is_dir():
        return
    used, old = {i for t in left for i in files_in(t)}, {i for t in gone for i in files_in(t)}
    for path in folder.iterdir():
        try:
            if _ID.fullmatch(path.name) and path.name not in used and (path.name in old or time.time() - path.stat().st_mtime > 3600):
                path.unlink()
        except OSError:
            pass  # somebody is reading it: the next time


def _route_file(req: Any) -> None:
    from z9_tickets import _ticket_scope, list_tickets
    tid, fid = req.query("id").strip(), req.query("file").strip()
    ticket = next((t for t in list_tickets(req.data_dir)["tickets"] if t.get("id") == tid), None)
    if not _ticket_scope(req, *([(str(ticket.get("customer_id") or ""), str(ticket.get("site") or ""))] if ticket else []))[0]:
        return
    found = files_in(ticket).get(fid) if ticket else None
    path = _folder(req.data_dir) / fid
    if not found or not _ID.fullmatch(fid) or not path.is_file():
        name = (found or {}).get("name") or fid[:40]
        req.send(404, KeyedError("tktErrFileGone", f"The file {name} is no longer there.", {"name": name}).refusal())
        return
    # Never with its own type: a page or a picture with a script in it would run with the sign-in of whoever opens it.
    req.send_bytes(200, "application/octet-stream", path.read_bytes(), {
        "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(found['name'], safe='')}", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox", "Cross-Origin-Resource-Policy": "same-origin", "Cache-Control": "private, no-store"})


ROUTES = [
    ("GET", "/api/v57/tickets/file", _route_file, None),
]
