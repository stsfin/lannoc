"""What people write into the CMDB (the document cmdb_items.json of z9_data_store.py): types and items of their own, and for every item, also a device or a cable, who is
responsible for it, its lifecycle stage, specifications, configuration, notes, and what it needs to work.

{"types": [{"id", "name", "icon", "fields"}], "items": [{"id", "type", "name", "tag", "customerId", "site"}],
 "details": {key of the item: {"stage", "stages": [{"stage", "at": the day}], "owner", "technical", "team", "notes", "specs", "config", "needs"}}}
"""
from __future__ import annotations

import datetime
import secrets
from pathlib import Path
from typing import Any, Callable, Iterable

import z9_data_store
from z9_common import KeyedError

# The types that are there from the start, next to what Z9 finds by itself. The pages have their names and icons.
HARDWARE = ("computer", "monitor", "dock", "phone", "peripheral", "part")
BUILT_IN = (*HARDWARE, "os", "application", "database", "service", "cloud", "saas")
FOUND = ("device", "endpoint", "rack", "cable")
STAGES = ("planned", "ordered", "stock", "in_use", "repair", "retired", "disposed")
RELATIONS = ("runs_on", "uses")
_WORDS = {"owner": 120, "technical": 120, "team": 120, "notes": 4000}
_MOST_ITEMS, _MOST_ROWS = 5000, 60

_DOC = "cmdb_items.json"


def read_store(data_dir: Path | str) -> dict[str, Any]:
    return z9_data_store.read(data_dir, _DOC)


def _change(data_dir: Path | str, run: Callable[[dict[str, Any]], Any]) -> Any:
    return z9_data_store.change(data_dir, _DOC, run)


def _line(value: Any, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


# ── Types ──

def save_type(data_dir: Path | str, body: dict[str, Any]) -> dict[str, Any]:
    """A type of one's own. fields: the names of the specifications that a new item of it starts with."""
    name = _line(body.get("name"), 60)
    if not name:
        raise KeyedError("commonErrName", "Enter a name.")
    fields = body.get("fields") if isinstance(body.get("fields"), list) else []
    new = {"name": name, "icon": "".join(c for c in str(body.get("icon") or "") if c.isalnum())[:30] or "box",
           "fields": list(dict.fromkeys(x for x in (_line(f, 60) for f in fields) if x))[:30]}

    def run(store: dict[str, Any]) -> dict[str, Any]:
        tid = str(body.get("id") or "")
        if any(x["name"].lower() == name.lower() and x["id"] != tid for x in store["types"]):
            raise KeyedError("cmdbErrTypeTwice", f"There is already a type {name}.", {"name": name})
        old = next((x for x in store["types"] if x["id"] == tid), None)
        if old is None:
            old = {"id": f"type-{secrets.token_hex(4)}"}
            store["types"].append(old)
        old.update(new)
        return dict(old)
    return _change(data_dir, run)


def delete_type(data_dir: Path | str, type_id: str) -> None:
    def run(store: dict[str, Any]) -> None:
        used = sum(1 for x in store["items"] if x.get("type") == type_id)
        if used:
            raise KeyedError("cmdbErrTypeUsed", f"{used} items still have this type. Give them another one first.", {"n": used})
        store["types"] = [x for x in store["types"] if x["id"] != type_id]
    _change(data_dir, run)


# ── Items ──

def save_item(data_dir: Path | str, body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """An item of one's own, as it is now and as it was before (None: it is new)."""
    name = _line(body.get("name"), 120)
    if not name:
        raise KeyedError("commonErrName", "Enter a name.")

    def run(store: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
        kind = str(body.get("type") or "")
        if kind not in BUILT_IN and all(x["id"] != kind for x in store["types"]):
            raise KeyedError("cmdbErrType", "Choose a type.")
        iid = str(body.get("id") or "")
        item = next((x for x in store["items"] if x["id"] == iid), None)
        if iid and item is None:
            raise KeyedError("cmdbErrGone", f"There is no item {iid}, or your account may not see it.", {"id": iid[:80]})
        before = dict(item) if item else None
        if item is None:
            if len(store["items"]) >= _MOST_ITEMS:
                raise KeyedError("cmdbErrFull", f"No more than {_MOST_ITEMS} are possible.", {"n": _MOST_ITEMS})
            item = {"id": secrets.token_hex(6), "tag": ""}
            store["items"].append(item)
        item.update(type=kind, name=name, customerId=_line(body.get("customerId"), 64), site=_line(body.get("site"), 120))
        return dict(item), before
    return _change(data_dir, run)


def set_item_tag(data_dir: Path | str, item_id: str, tag: str) -> None:
    def run(store: dict[str, Any]) -> None:
        for x in store["items"]:
            if x["id"] == item_id:
                x["tag"] = tag
    _change(data_dir, run)


def delete_item(data_dir: Path | str, key: str) -> None:
    """An item of one's own, or what was written about a device that is gone. Also takes it out of what other items need."""
    def run(store: dict[str, Any]) -> None:
        store["items"] = [x for x in store["items"] if f"item:{x['id']}" != key]
        store["details"].pop(key, None)
        for d in store["details"].values():
            if d.get("needs"):
                d["needs"] = [n for n in d["needs"] if n.get("key") != key]
    _change(data_dir, run)


# ── Details of every item ──

def _facts(value: Any) -> dict[str, Any]:
    """Specifications or configuration: lines with a name and a value, and links to articles or web addresses."""
    value = value if isinstance(value, dict) else {}
    rows, links = [], []
    for r in value.get("rows") if isinstance(value.get("rows"), list) else []:
        name, text = (_line(r.get("name"), 80), str(r.get("value") or "").strip()[:1000]) if isinstance(r, dict) else ("", "")
        if name or text:
            rows.append({"name": name, "value": text})
    for x in value.get("links") if isinstance(value.get("links"), list) else []:
        if not isinstance(x, dict):
            continue
        if x.get("article"):
            links.append({"article": _line(x["article"], 48)})
        elif str(x.get("url") or "").strip():
            url = str(x["url"]).strip()[:800]
            if not url.lower().startswith(("http://", "https://")) or any(c.isspace() for c in url):
                raise KeyedError("cmdbErrUrl", f"{url[:80]} is not a web address. It begins with https:// or http://.", {"url": url[:80]})
            links.append({"url": url, "title": _line(x.get("title"), 120)})
    return {"rows": rows[:_MOST_ROWS], "links": links[:_MOST_ROWS]}


def all_keys(item: dict[str, Any]) -> list[str]:
    """The key of an item, and those it had before: an endpoint that came on the map, an entry of the cable book that found its cable."""
    keys = [item["key"]]
    if item.get("agentId"):
        keys.append(f"endpoint:{item['agentId']}")
    if item.get("cable"):
        keys.append(f"cable:{item['cable']['bookId']}")
    keys += item.get("formerKeys") or []  # of a device that left the map while its endpoint stayed
    return [k for k in dict.fromkeys(keys) if not k.endswith(":")]


def details_of(store: dict[str, Any], keys: Iterable[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in keys:  # what was written under the newest key counts
        for k, v in (store["details"].get(key) or {}).items():
            if not out.get(k):
                out[k] = v
    return out


def _own(store: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    """The details under the newest key, to change them. The older keys are given up."""
    now = details_of(store, keys)
    for key in keys:
        store["details"].pop(key, None)
    store["details"][keys[0]] = now
    return now


def save_details(data_dir: Path | str, item: dict[str, Any], body: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Changes what the body names and leaves the rest. Gives what changed: (field, before, after)."""
    new: dict[str, Any] = {k: (str(body[k] or "").strip()[:most] if k == "notes" else _line(body[k], most)) for k, most in _WORDS.items() if k in body}
    if "stage" in body:
        new["stage"] = str(body["stage"] or "")
        if new["stage"] not in ("", *STAGES):
            raise ValueError("Unknown lifecycle stage.")
    new.update({k: _facts(body[k]) for k in ("specs", "config") if k in body})
    since = str(body.get("stageAt") or "")[:10]
    if since:
        try:
            datetime.date.fromisoformat(since)
        except ValueError:
            raise KeyedError("itamErrDate", f"{since} is not a date.", {"date": since}) from None

    def run(store: dict[str, Any]) -> list[tuple[str, str, str]]:
        now = _own(store, all_keys(item))
        changed = [(k, now.get(k), v) for k, v in new.items() if (now.get(k) or _empty(k)) != (v or _empty(k))]
        log = now.get("stages") or []
        if new.get("stage") and new["stage"] != now.get("stage"):
            now["stages"] = [*log, {"stage": new["stage"], "at": since or datetime.date.today().isoformat()}][-_MOST_ROWS:]
        elif since and log and now.get("stage"):  # only the day was corrected
            now["stages"] = [*log[:-1], {**log[-1], "at": since}]
        now.update(new)
        words = ("stage", "owner", "technical", "team")
        return [(k, str(a or "") if k in words else "", str(b or "") if k in words else "") for k, a, b in changed]
    return _change(data_dir, run)


def _empty(field: str) -> Any:
    return {"rows": [], "links": []} if field in ("specs", "config") else ""


def set_need(data_dir: Path | str, item: dict[str, Any], other: dict[str, Any], rel: str) -> bool:
    """That an item needs another one. rel "": it no longer does. Gives whether that is a change."""
    if rel and rel not in RELATIONS:
        raise ValueError("Unknown kind of dependency.")
    if item["key"] == other["key"]:
        raise KeyedError("cmdbErrSelf", "An item can't depend on itself.")

    def run(store: dict[str, Any]) -> bool:
        mine, theirs = _own(store, all_keys(item)), all_keys(other)
        was = mine.get("needs") or []
        rest = [n for n in was if n.get("key") not in theirs]
        if rel and len(rest) >= _MOST_ROWS:
            raise KeyedError("cmdbErrFull", f"No more than {_MOST_ROWS} are possible.", {"n": _MOST_ROWS})
        mine["needs"] = [*rest, *([{"key": other["key"], "name": other["name"], "rel": rel}] if rel else [])]
        return mine["needs"] != was
    return _change(data_dir, run)
