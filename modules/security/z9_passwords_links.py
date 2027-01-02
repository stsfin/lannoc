"""Password manager: links that show a secret once. The key is in the part of the link after "#", which a browser never sends."""
from __future__ import annotations

import datetime
import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError, append_audit, now_iso
from z9_passwords_store import Person, change, find, in_future, is_past, load, log, need_team_keeper, sealed, user_key, whole

KEEP_DAYS = 30  # a line in the list, after the link has ended


def _open(link: dict[str, Any] | None) -> bool:
    return bool(link and link["ciphertext"] and not link["revoked"] and link["views"] < link["maxViews"] and not is_past(link["expiresAt"]))


def _tidy(doc: dict[str, Any]) -> None:
    oldest = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc["shares"] = [s for s in doc["shares"] if s["expiresAt"] > oldest]
    for s in doc["shares"]:
        if not _open(s):
            s.update(ciphertext="", iv="")


def create_link(data_dir: Path, who: Person, body: dict[str, Any]) -> dict[str, Any]:
    need_team_keeper(who)
    try:
        secret = sealed(body, ("ciphertext", "iv"))
    except KeyedError:
        raise KeyedError("pwErrSharePayload", "Invalid encrypted share payload.") from None
    link = {"id": secrets.token_urlsafe(18), **secret, "createdBy": who.name, "createdAt": now_iso(), "expiresAt": in_future(seconds=max(300, min(30 * 86400, whole(body.get("expiresInSec"), 86400)))),
            "maxViews": max(1, min(20, whole(body.get("maxViews"), 1))), "views": 0, "note": str(body.get("note") or "").strip()[:140], "revoked": False, "accessLog": []}

    def run(doc: dict[str, Any]) -> None:
        _tidy(doc)
        doc["shares"].append(link)
        log(doc, "share_create", who.name, detail=link["note"])

    change(data_dir, run)
    append_audit(data_dir, "passwords_share_created", actor=who.name, detail=f"maxViews={link['maxViews']}")
    return {"id": link["id"], "expiresAt": link["expiresAt"], "maxViews": link["maxViews"]}


def links_for(data_dir: Path, who: Person) -> list[dict[str, Any]]:
    """Newest first: the own ones, and for an administrator all."""
    return [{**{k: s[k] for k in ("id", "createdBy", "createdAt", "expiresAt", "maxViews", "views", "note", "revoked")}, "active": _open(s), "accessLog": s["accessLog"][-10:]}
            for s in reversed(load(data_dir)["shares"]) if who.admin or user_key(s["createdBy"]) == who.key]


def look_at_link(data_dir: Path, link_id: str) -> dict[str, Any]:
    """For the page of the link: whether there is still something to see. This counts as no view."""
    s = find(load(data_dir)["shares"], link_id)
    if not s or not _open(s):
        return {"ok": True, "available": False}
    return {"ok": True, "available": True, "remainingViews": s["maxViews"] - s["views"], "expiresAt": s["expiresAt"], "note": s["note"]}


def open_link(data_dir: Path, link_id: Any, address: str) -> dict[str, Any]:
    def run(doc: dict[str, Any]) -> dict[str, Any] | None:
        s = find(doc["shares"], link_id)
        if not s or not _open(s):
            return None
        out = {"ok": True, "ciphertext": s["ciphertext"], "iv": s["iv"]}
        s["views"] += 1
        s["accessLog"].append({"at": now_iso(), "ip": address[:64]})
        if not _open(s):
            s.update(ciphertext="", iv="")
        log(doc, "share_open", address[:64], detail=s["note"])
        return {**out, "remainingViews": s["maxViews"] - s["views"]}

    got = change(data_dir, run)
    if not got:
        raise KeyedError("pwErrShareGone", "This share link does not exist or has already expired.")
    return got


def revoke_link(data_dir: Path, who: Person, link_id: Any) -> None:
    def run(doc: dict[str, Any]) -> None:
        s = find(doc["shares"], link_id)
        if not s or not (who.admin or user_key(s["createdBy"]) == who.key):
            raise KeyedError("pwErrShareGone", "This share link does not exist or has already expired.")
        s.update(revoked=True, ciphertext="", iv="")
        log(doc, "share_revoke", who.name, detail=s["note"])

    change(data_dir, run)