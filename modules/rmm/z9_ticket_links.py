"""What tickets have to do with each other (/api/v57/tickets/merge, split and link): a duplicate goes into another ticket, one message starts a
ticket of its own, and links between tickets. A link stands in both tickets: links = [{"id": the other one, "kind": what the other one is}]."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from z9_common import KeyedError
from z9_enterprise_store import _load_state, _now_iso_utc, _save_state, _STATE_LOCK
from z9_ticket_cmdb import join_items
from z9_ticket_history import set_status
from z9_ticket_tags import MOST, join_tags
from z9_tickets import _ticket_owner, _ticket_scope, create_ticket, final_ticket, update_tickets

_OPPOSITE = {"related": "related", "parent": "child", "child": "parent"}
_KEPT = ("requester_email", "customer_id", "customer_name", "site", "agent_id", "hostname")  # what the other ticket takes over if it has none


def _find(rows: list[dict[str, Any]], tid: Any) -> dict[str, Any]:
    found = next((t for t in rows if t.get("id") == str(tid or "").strip()), None)
    if not found:
        raise KeyedError("tktErrGone", "This ticket is no longer there.")
    return found


def _link(one: dict[str, Any], other: dict[str, Any], kind: str) -> None:
    """kind: what "other" is for "one". Two tickets have one link at most; "" takes it away."""
    for t, far, what in ((one, other, kind), (other, one, _OPPOSITE.get(kind, ""))):
        t["links"] = [x for x in t.get("links") or [] if x.get("id") != far["id"]] + ([{"id": far["id"], "kind": what}] if what else [])


def merge_tickets(data_dir: Path | str, from_id: Any, into_id: Any, actor: str) -> dict[str, Any]:
    """Copies the messages of a duplicate into the other ticket and closes it. From then on its e-mails go to the other one."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rows = st.get("tickets") or []
        dup, into = _find(rows, from_id), _find(rows, into_id)
        for t in (dup, into):
            if t.get("merged_into"):
                raise KeyedError("tktErrMerged", f"{t['id']} has already been merged into another ticket.", {"id": t["id"]})
        if dup is into:
            raise ValueError("A ticket can't be merged into itself.")
        if dup.get("customer_id") and into.get("customer_id") and dup["customer_id"] != into["customer_id"]:
            raise KeyedError("tktErrMergeCust", "The two tickets belong to different customers.")
        first = {"id": f"note_{dup['id']}", "author": dup.get("created_by") or "", "text": dup.get("description") or dup.get("title") or "", "at": dup.get("created_at") or "",
                 **{k: dup[k] for k in ("html", "files") if dup.get(k)}, **({"mailed_to": dup["mailed_to"]} if dup.get("mailed_to") else {})}
        notes = [*(into.get("notes") or []), *({**n, "from_ticket": n.get("from_ticket") or dup["id"]} for n in [first, *(dup.get("notes") or [])])]
        into["notes"] = sorted(notes, key=lambda n: str(n.get("at") or "").replace("Z", "+00:00"))
        for k in _KEPT:
            if not into.get(k) and dup.get(k) and (k != "site" or into.get("customer_id") == dup.get("customer_id")):
                into[k] = dup[k]
        into["checklist"] = [*(into.get("checklist") or []), *(x for x in dup.get("checklist") or [] if x.get("ticket") != into["id"])]
        into["tags"] = join_tags(into.get("tags") or [], dup.get("tags") or [])[:MOST]
        into["items"] = join_items(into.get("items") or [], dup.get("items") or [])
        set_status(dup, "closed", actor)
        dup.update(close_reason="duplicate", merged_into=into["id"])
        dup["updated_at"] = into["updated_at"] = _now_iso_utc()
        _save_state(data_dir, st)
    update_tickets(data_dir, [dup["id"], into["id"]], {}, actor)  # a helpdesk that is connected hears of both
    return {"ok": True, "ticket": into}


def split_ticket(data_dir: Path | str, ticket_id: Any, note_id: Any, title: Any, actor: str) -> dict[str, Any]:
    """A new ticket from one message. The message stays where it was, too. note_id "first": the text the ticket was opened with."""
    with _STATE_LOCK:
        old = _find(_load_state(data_dir).get("tickets") or [], ticket_id)
    note = {"text": old.get("description"), "html": old.get("html"), "files": old.get("files"), "author": old.get("created_by")} if note_id == "first" else next((n for n in old.get("notes") or [] if n.get("id") == note_id), None)
    if not note:
        raise KeyedError("tktErrGone", "This ticket is no longer there.")
    author = str(note.get("author") or "")
    res = create_ticket(data_dir, {**{k: old.get(k) for k in (*_KEPT, "priority", "source", "assignee")}, "title": title or old.get("title"), "description": note.get("text"), "html": note.get("html"), "kept_files": note.get("files")},
                        actor=author if author.startswith(("mail:", "portal:", "tray:")) else actor)
    if res.get("ok"):
        link_tickets(data_dir, old["id"], res["ticket"]["id"], "related")
    return res


def link_tickets(data_dir: Path | str, one: Any, other: Any, kind: Any) -> dict[str, Any]:
    if kind and kind not in _OPPOSITE or one == other:
        raise ValueError("Name two tickets and what the second is for the first: related, parent, child, or nothing to take the link away.")
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rows = st.get("tickets") or []
        a, b = _find(rows, one), _find(rows, other)
        _link(a, b, str(kind or ""))
        _save_state(data_dir, st)
    return {"ok": True, "links": a["links"]}


def _may(req: Any, *ids: Any) -> bool:
    return _ticket_scope(req, *[_ticket_owner(req.data_dir, tid) for tid in ids])[0]


def _route_merge(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _may(req, body.get("id"), body.get("into")):
        req.send_result(merge_tickets(req.data_dir, body.get("id"), body.get("into"), req.actor()))


def _route_split(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _may(req, body.get("id")):
        req.send_result(split_ticket(req.data_dir, body.get("id"), body.get("note"), str(body.get("title") or "").strip(), req.actor()))


def _route_link(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _may(req, body.get("id"), body.get("other")):
        req.send_result(link_tickets(req.data_dir, body.get("id"), body.get("other"), body.get("kind")))


__all__ = ["final_ticket", "link_tickets", "merge_tickets", "split_ticket"]
ROUTES = [
    ("POST", "/api/v57/tickets/merge", _route_merge, None),
    ("POST", "/api/v57/tickets/split", _route_split, None),
    ("POST", "/api/v57/tickets/link", _route_link, None),
]
