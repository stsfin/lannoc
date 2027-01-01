"""Tags of tickets (/api/v57/tickets/tags): words of your own to find tickets that belong together."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK

MOST = 20  # tags of one ticket


def _clean(value: Any) -> list[str]:
    rows = value if isinstance(value, list) else [value]
    return [x for x in (" ".join(part.split())[:40] for r in rows for part in str(r or "").split(",")) if x]


def join_tags(mine: list[str], more: list[str]) -> list[str]:
    """Each tag once, whatever its capital letters. The first spelling stays."""
    res: dict[str, str] = {}
    for x in [*mine, *more]:
        res.setdefault(x.casefold(), x)
    return list(res.values())


def change_tags(data_dir: Path | str, ids: list[str], add: Any, remove: Any) -> dict[str, Any]:
    """A tag that another ticket has already is written as it is there."""
    off = {x.casefold() for x in _clean(remove)}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        known = {x.casefold(): x for t in st.get("tickets") or [] for x in t.get("tags") or []}
        new = [known.get(x.casefold(), x) for x in _clean(add)]
        mine = [t for t in st.get("tickets") or [] if t.get("id") in ids]
        if not mine:
            raise KeyedError("tktErrGone", "This ticket is no longer there.")
        for t in mine:
            t["tags"] = join_tags([x for x in t.get("tags") or [] if x.casefold() not in off], new)
            if len(t["tags"]) > MOST:
                raise KeyedError("tktTagErrFull", f"A ticket can have {MOST} tags at most.", {"n": MOST})
            t["updated_at"] = _now_iso_utc()
        _save_state(data_dir, st)
    return {"ok": True, "changed": [t["id"] for t in mine]}


def _route_tags(req: Any) -> None:
    from z9_tickets import _ticket_owner, _ticket_scope
    body = req.body(allow_empty=False)
    ids = [str(x) for x in body["ids"]][:500] if isinstance(body.get("ids"), list) else []
    if not ids or not (_clean(body.get("add")) or _clean(body.get("remove"))):
        raise ValueError("Name the tickets and the tags to add or remove.")
    if _ticket_scope(req, *[_ticket_owner(req.data_dir, tid) for tid in ids])[0]:
        req.send_result(change_tags(req.data_dir, ids, body.get("add"), body.get("remove")))


ROUTES = [("POST", "/api/v57/tickets/tags", _route_tags, None)]
