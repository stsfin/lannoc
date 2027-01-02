"""Password manager: the entries of a folder, their older versions, and the log that everybody sees a part of."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError, now_iso
from z9_passwords_store import (KINDS, Person, change, changed_meanwhile, find, load, log, need_folder, readable, same_key, sealed, whole)

MAX_OLD = 20  # versions of one entry
MAX_IMPORT = 500  # entries of one request
SECTIONS = {"item": ("items", "pwErrItemNotFound", "Entry not found."), "cert": ("certs", "pwErrCertNotFound", "Certificate not found.")}


def need_row(doc: dict[str, Any], sort: str, row_id: Any, who: Person, right: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(entry or certificate, its folder), when this person has the right there. Without any, it is as if it were not there."""
    section, key, text = SECTIONS[sort]
    row = find(doc[section], row_id)
    if not row or row["folderId"] not in readable(doc, who):
        raise KeyedError(key, text)
    return row, need_folder(doc, row["folderId"], who, right)


def rows_for(doc: dict[str, Any], who: Person, section: str, folder_id: str, item_key: str) -> list[dict[str, Any]]:
    rights = readable(doc, who)
    if folder_id and folder_id not in rights:
        raise KeyedError("pwErrFolderNotFound", "Folder not found.")
    return [{**x, "myRights": rights[x["folderId"]]} for x in doc[section]
            if x["folderId"] in rights and folder_id in ("", x["folderId"]) and item_key in ("", x.get("cmdbItemId"))]


def _fields(body: dict[str, Any]) -> dict[str, Any]:
    """What is kept in clear beside the encrypted part."""
    return {"kind": body["kind"] if body.get("kind") in KINDS else "login", **{k: str(body.get(k) or "").strip()[:n] for k, n in (("cmdbItemId", 80), ("rotateAt", 10)) if k in body}}


def _add(doc: dict[str, Any], folder: dict[str, Any], who: Person, body: dict[str, Any], now: str) -> dict[str, Any]:
    item = {"id": "pwi_" + secrets.token_hex(8), "folderId": folder["id"], "cmdbItemId": "", "rotateAt": "", **_fields(body), **sealed(body, ("ciphertext", "iv")),
            "keyVersion": folder["keyVersion"], "version": 1, "createdBy": who.name, "updatedBy": who.name, "createdAt": now, "updatedAt": now}
    doc["items"].append(item)
    return item


def save_item(data_dir: Path, who: Person, body: dict[str, Any]) -> dict[str, Any]:
    """A new entry, or another version of one. With another folder it moves there, without its older versions: they have the key of the old one."""
    now = now_iso()

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        folder = need_folder(doc, body.get("folderId"), who, "write")
        same_key(folder, body.get("keyVersion"))
        if not body.get("id"):
            item = _add(doc, folder, who, body, now)
            log(doc, "item_create", who.name, folder=folder["id"], item=item["id"])
            return item
        item, old = need_row(doc, "item", body["id"], who, "write")
        if whole(body.get("version"), 0) != item["version"]:
            raise changed_meanwhile()
        new = sealed(body, ("ciphertext", "iv"))
        if old["id"] == folder["id"]:
            doc["history"].append({"id": "pwh_" + secrets.token_hex(6), "itemId": item["id"], "folderId": old["id"], **{k: item[k] for k in ("version", "ciphertext", "iv", "keyVersion")},
                                   "savedBy": item["updatedBy"], "savedAt": item["updatedAt"]})
            before = [h["id"] for h in doc["history"] if h["itemId"] == item["id"]]
        else:
            before = [h["id"] for h in doc["history"] if h["itemId"] == item["id"]] + [""] * MAX_OLD
        drop = set(before[:-MAX_OLD])
        doc["history"] = [h for h in doc["history"] if h["id"] not in drop]
        item.update(_fields(body), **new, folderId=folder["id"], keyVersion=folder["keyVersion"], version=item["version"] + 1, updatedBy=who.name, updatedAt=now)
        if old["id"] != folder["id"]:
            log(doc, "item_delete", who.name, folder=old["id"], item=item["id"], detail=f"→ {folder['name']}")
        log(doc, "item_update", who.name, folder=folder["id"], item=item["id"], detail=f"v{item['version']}")
        return item

    return change(data_dir, run)


def import_items(data_dir: Path, who: Person, body: dict[str, Any]) -> int:
    """Many new entries at once: all of them, or none."""
    rows, now = body.get("items"), now_iso()
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_IMPORT or not all(isinstance(x, dict) for x in rows):
        raise KeyedError("pwErrInvalidItem", "Invalid encrypted password entry.")

    def run(doc: dict[str, Any]) -> int:
        folder = need_folder(doc, body.get("folderId"), who, "write")
        same_key(folder, body.get("keyVersion"))
        for x in rows:
            _add(doc, folder, who, x, now)
        log(doc, "item_create", who.name, folder=folder["id"], detail=f"× {len(rows)}")
        return len(rows)

    return change(data_dir, run)


def delete_item(data_dir: Path, who: Person, item_id: Any) -> None:
    def run(doc: dict[str, Any]) -> None:
        item, folder = need_row(doc, "item", item_id, who, "write")
        doc["items"].remove(item)
        doc["history"] = [h for h in doc["history"] if h["itemId"] != item_id]
        log(doc, "item_delete", who.name, folder=folder["id"], item=item["id"])

    change(data_dir, run)


def old_versions(data_dir: Path, who: Person, item_id: str) -> list[dict[str, Any]]:
    """Newest first."""
    doc = load(data_dir)
    item, _folder = need_row(doc, "item", item_id, who, "read")
    return [h for h in reversed(doc["history"]) if h["itemId"] == item["id"]]


def note_access(data_dir: Path, who: Person, sort: str, row_id: Any, action: Any) -> None:
    """The browser says that somebody looked at a secret, or copied it. "use" is enough to copy one."""
    def run(doc: dict[str, Any]) -> None:
        row, folder = need_row(doc, sort, row_id, who, "use" if action == "copy" else "read")
        log(doc, f"{sort}_{'copy' if action == 'copy' else 'open'}", who.name, folder=folder["id"], item=row["id"], detail=row.get("name") or "")

    change(data_dir, run)


def log_for(data_dir: Path, who: Person, limit: int = 300) -> list[dict[str, Any]]:
    """Newest first: what the person did, and everything in the folders that they manage. An administrator sees all of it, but not what somebody
    did in a personal folder."""
    doc = load(data_dir)
    rights, names = readable(doc, who), {f["id"]: f for f in doc["folders"]}
    personal = {f["id"] for f in doc["folders"] if f["kind"] == "personal"}
    rows = [{**e, "folderName": (names.get(e["folderId"]) or {}).get("name", ""), "folderKind": (names.get(e["folderId"]) or {}).get("kind", "")} for e in reversed(doc["audit"])
            if e["actor"] == who.name or "share" in rights.get(e["folderId"], []) or (who.admin and e["folderId"] not in personal)]
    return rows[:limit]


def dates_for(data_dir: Path, who: Person) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(certificates, entries to change) with a date, for the expiry calendar. What an entry is called, only the browser can read."""
    doc = load(data_dir)
    rights, names = readable(doc, who), {f["id"]: f["name"] if f["kind"] == "shared" else "" for f in doc["folders"]}
    return ([c for c in doc["certs"] if c["folderId"] in rights and c.get("notAfter")],
            [{"folder": names[x["folderId"]], "rotateAt": x["rotateAt"]} for x in doc["items"] if x["folderId"] in rights and x.get("rotateAt")])