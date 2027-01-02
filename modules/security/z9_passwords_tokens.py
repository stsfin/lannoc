"""Password manager: tokens with which a script reads the entries of chosen folders (scripts/z9_pass_cli.py). This server keeps only the hash of a
token, and the keys of its folders encrypted with a key that only the script has."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError, append_audit, now_iso
from z9_passwords_store import (Person, change, find, in_future, is_past, load, log, need_folder, need_team_keeper, person, rights_in, sealed, user_key, whole)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _is_valid(tok: dict[str, Any]) -> bool:
    return not tok["revoked"] and not (tok["expiresAt"] and is_past(tok["expiresAt"]))


def create_token(data_dir: Path, who: Person, body: dict[str, Any]) -> dict[str, Any]:
    need_team_keeper(who)
    name, days = str(body.get("name") or "").strip()[:120], whole(body.get("expiresInDays"), 0)
    folders = body.get("folders")  # {id: {"keyVersion", "ct", "iv"}}
    if not name:
        raise KeyedError("pwErrTokenName", "Enter a name for the script token.")
    if not isinstance(folders, dict) or not folders:
        raise KeyedError("pwErrTokenFolders", "Choose at least one folder for this script token.")
    raw = "z9p_" + secrets.token_urlsafe(28)

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        for fid, key in folders.items():
            if need_folder(doc, fid, who, "share")["keyVersion"] != whole(key.get("keyVersion") if isinstance(key, dict) else 0, 0):
                raise KeyedError("pwErrFolderKey", "Missing encrypted folder key.")
        rec = {"id": "pwt_" + secrets.token_hex(6), "name": name, "prefix": raw[:12], "tokenHash": _hash(raw), "folderIds": list(folders),
               "wrappedFolderKeys": {fid: sealed(k, ("ct", "iv")) for fid, k in folders.items()}, "expiresAt": in_future(days=min(3650, days)) if days > 0 else "",
               "createdBy": who.name, "createdAt": now_iso(), "lastUsedAt": "", "revoked": False}
        doc["tokens"].append(rec)
        log(doc, "token_create", who.name, detail=name)
        return rec

    rec = change(data_dir, run)
    append_audit(data_dir, "passwords_script_token_created", actor=who.name, detail=name)
    return {"token": raw, "id": rec["id"]}


def tokens_for(data_dir: Path, who: Person) -> list[dict[str, Any]]:
    """Newest first: the own ones, and for an administrator all."""
    doc = load(data_dir)
    names = {f["id"]: f["name"] for f in doc["folders"]}
    return [{**{k: x[k] for k in ("id", "name", "prefix", "expiresAt", "createdBy", "createdAt", "lastUsedAt", "revoked")}, "folderNames": [names[f] for f in x["folderIds"] if f in names], "active": _is_valid(x)}
            for x in reversed(doc["tokens"]) if who.admin or user_key(x["createdBy"]) == who.key]


def revoke_token(data_dir: Path, who: Person, token_id: Any) -> None:
    def run(doc: dict[str, Any]) -> None:
        tok = find(doc["tokens"], token_id)
        if not tok or not (who.admin or user_key(tok["createdBy"]) == who.key):
            raise KeyedError("pwErrTokenNotFound", "Script token not found.")
        tok.update(revoked=True, wrappedFolderKeys={})
        log(doc, "token_revoke", who.name, detail=tok["name"])

    change(data_dir, run)
    append_audit(data_dir, "passwords_script_token_revoked", actor=who.name, detail=str(token_id))


def read_with_token(data_dir: Path, settings: dict[str, Any], raw: str, folder_id: str, address: str) -> dict[str, Any]:
    """The encrypted entries of the folders of a token. It may do no more than the account that made it: a folder that this one no longer manages is
    closed to the token too."""
    bad, hashed = KeyedError("pwErrBadScriptToken", "Invalid or expired vault script token."), _hash(raw)
    now_kept = load(data_dir)
    tok = next((x for x in now_kept["tokens"] if hmac.compare_digest(x["tokenHash"], hashed)), None)
    maker = person(settings, tok["createdBy"], now_kept) if tok and _is_valid(tok) else None
    if not tok or not maker:
        raise bad

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        cur, now = find(doc["tokens"], tok["id"]), now_iso()
        if not cur or not _is_valid(cur):
            raise bad
        open_to = {f["id"]: f for f in doc["folders"] if f["id"] in cur["folderIds"] and f["id"] in cur["wrappedFolderKeys"] and "share" in rights_in(f, maker)}
        if not open_to:
            raise bad
        if folder_id:
            if folder_id not in open_to:
                raise KeyedError("pwErrNoReadRight", "You do not have permission to open this entry.")
            open_to = {folder_id: open_to[folder_id]}
        if cur["lastUsedAt"][:13] != now[:13]:  # once an hour: a script that runs all the time would push everything else out of the log
            log(doc, "token_read", cur["name"], folder=folder_id, detail=address)
        cur["lastUsedAt"] = now
        return {"ok": True, "tokenName": cur["name"], "folders": [{"id": fid, "name": f["name"], "wrappedKey": cur["wrappedFolderKeys"][fid]} for fid, f in open_to.items()],
                "items": [{k: x[k] for k in ("id", "folderId", "kind", "ciphertext", "iv", "version", "cmdbItemId", "rotateAt", "updatedAt")} for x in doc["items"] if x["folderId"] in open_to]}

    return change(data_dir, run)