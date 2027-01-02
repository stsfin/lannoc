"""Password manager: shared folders, who may make them, who has which right in one, and their keys."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from z9_common import KeyedError, append_audit, now_iso
from z9_passwords_store import (RIGHTS, Person, change, changed_meanwhile, directory, drop_contents, entitled, load, log, need_folder, need_team_keeper, person, rights_in,
                                same_key, sealed, take_from_tokens, up_to, user_key)


def _wrapped(raw: Any, may: set[str]) -> dict[str, str]:
    """{account: the key of the folder, encrypted for it}, only of those who may have it."""
    return {k: sealed({"key": v}, ("key",))["key"] for name, v in (raw.items() if isinstance(raw, dict) else ()) if (k := user_key(name)) in may}


def folders_for(data_dir: Path, settings: dict[str, Any], who: Person) -> list[dict[str, Any]]:
    doc = load(data_dir)
    (users, groups), out = directory(settings), []
    for f in doc["folders"]:
        rights = rights_in(f, who)
        if not rights:
            continue
        row = {**{k: f.get(k, "") for k in ("id", "name", "kind", "customerId", "keyVersion", "createdAt", "updatedAt")}, "myRights": rights, "wrappedKey": f["keys"].get(who.key, "")}
        if "share" in rights and f["kind"] == "shared":
            may = entitled(f, groups, users)
            row["grants"] = {"users": {k: g["rights"][-1] for k, g in f["grants"]["users"].items()}, "groups": {k: g["rights"][-1] for k, g in f["grants"]["groups"].items()}}
            row["holders"] = sorted(f["keys"])  # has had the key; whoever is here without a right has lost it since
            row["missing"] = {k: doc["keys"][k]["publicKeyJwk"] for k in sorted(may - set(f["keys"])) if k in doc["keys"]}  # may open it, but has no key yet
        out.append(row)
    return out


def _sharer(who: Person) -> None:
    need_team_keeper(who)
    if who.limited:
        raise KeyedError("pwErrLimited", "An account that is limited to certain customers cannot make or share folders.")


def people_for(data_dir: Path, settings: dict[str, Any], who: Person) -> dict[str, Any]:
    """Whom a folder can be shared with. The names of everybody: only for those who share folders."""
    _sharer(who)
    doc, (users, groups) = load(data_dir), directory(settings)
    if not who.creates and not any("share" in rights_in(f, who) for f in doc["folders"] if f["kind"] == "shared"):
        raise KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder.")
    keys = doc["keys"]
    return {"users": [{"key": u["key"], "username": u["username"], "displayName": u["displayName"], "publicKeyJwk": (keys.get(u["key"]) or {}).get("publicKeyJwk")} for u in users],
            "groups": groups}


def creators(data_dir: Path, settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Every account, and whether it may make team folders. always: an administrator. never: read-only, or limited to some customers."""
    doc, out = load(data_dir), []
    for u in directory(settings)[0]:
        who = person(settings, u["username"], doc)
        if who:
            out.append({"key": u["key"], "username": u["username"], "displayName": u["displayName"], "may": who.creates, "always": who.admin,
                        "never": not person(settings, u["username"], {"creators": {u["key"]: {}}}).creates})
    return out


def set_creators(data_dir: Path, settings: dict[str, Any], actor: str, chosen: Any) -> None:
    """Exactly these accounts may make team folders beside the administrators. What somebody has made stays theirs to manage."""
    names = {u["key"]: u["username"] for u in directory(settings)[0]}
    picked = {k for x in (chosen if isinstance(chosen, list) else []) if (k := user_key(x)) in names}

    def run(doc: dict[str, Any]) -> None:
        if picked != set(doc["creators"]):
            doc["creators"] = {k: {"username": names[k]} for k in sorted(picked)}
            log(doc, "folder_creators", actor, detail=", ".join(names[k] for k in sorted(picked)) or "—")

    change(data_dir, run)
    append_audit(data_dir, "passwords_folder_creators", actor=actor, detail=", ".join(sorted(picked)))


def save_folder(data_dir: Path, who: Person, body: dict[str, Any]) -> dict[str, Any]:
    """A new shared folder, or another name for one."""
    name, now = str(body.get("name") or "").strip()[:120], now_iso()
    if not name:
        raise KeyedError("pwErrFolderName", "Enter a folder name.")

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        if body.get("id"):
            folder = need_folder(doc, body["id"], who, "share")
            if folder["kind"] == "personal":
                raise KeyedError("pwErrPersonalNoShare", "Personal folders cannot be shared. Create a shared folder instead.")
            folder.update(name=name, updatedAt=now)
            log(doc, "folder_rename", who.name, folder=folder["id"], detail=name)
            return folder
        _sharer(who)
        if not who.creates:
            raise KeyedError("pwErrFolderAdmin", "Only administrators, and people they allow it, can make team folders.")
        if who.key not in doc["keys"]:
            raise KeyedError("pwErrNotSetup", "Your password vault has not been set up yet.")
        folder = {"id": "pwf_" + secrets.token_hex(6), "name": name, "kind": "shared", "owner": who.name, "customerId": "", "keyVersion": 1,
                  "grants": {"users": {who.key: {"username": who.name, "rights": list(RIGHTS)}}, "groups": {}},
                  "keys": {who.key: sealed({"key": body.get("wrappedKey")}, ("key",))["key"]}, "createdAt": now, "updatedAt": now}
        doc["folders"].append(folder)
        log(doc, "folder_create", who.name, folder=folder["id"], detail=name)
        return folder

    return change(data_dir, run)


def contents(data_dir: Path, who: Person, folder_id: str) -> dict[str, Any]:
    """Everything in a folder that is encrypted with its key, for the browser that replaces the key."""
    doc = load(data_dir)
    folder = need_folder(doc, folder_id, who, "share")
    rows = {s: [x for x in doc[s] if x["folderId"] == folder["id"]] for s in ("items", "history", "certs")}
    return {"keyVersion": folder["keyVersion"],
            "items": [{k: x[k] for k in ("id", "ciphertext", "iv", "version")} for x in rows["items"]],
            "history": [{k: x[k] for k in ("id", "ciphertext", "iv")} for x in rows["history"] if x.get("kind") != "cert"],
            "certs": [{"id": x["id"], "version": x["version"], **{k: x["encPrivateKey"][k] for k in ("ciphertext", "iv")}} for x in rows["certs"] if x.get("encPrivateKey")]}


def _new_key(doc: dict[str, Any], folder: dict[str, Any], sent: dict[str, Any]) -> None:
    """Every entry, old version and private key of the folder comes back encrypted with the new key. One that is missing, or has been changed
    since the browser loaded it, would be lost: then nothing is changed at all."""
    fid = folder["id"]
    doc["history"] = [h for h in doc["history"] if h["folderId"] != fid or h.get("kind") != "cert"]  # the first version kept old private keys that nothing showed
    here = {"items": [x for x in doc["items"] if x["folderId"] == fid], "history": [x for x in doc["history"] if x["folderId"] == fid],
            "certs": [x for x in doc["certs"] if x["folderId"] == fid and x.get("encPrivateKey")]}
    folder["keyVersion"] += 1
    for section, rows in here.items():
        new = {x["id"]: x for x in sent.get(section) or [] if isinstance(x, dict) and x.get("id")} if isinstance(sent.get(section), list) else {}
        if set(new) != {x["id"] for x in rows}:
            raise changed_meanwhile()
        for x in rows:
            if section != "history" and new[x["id"]].get("version") != x["version"]:
                raise changed_meanwhile()
            (x["encPrivateKey"] if section == "certs" else x).update(sealed(new[x["id"]], ("ciphertext", "iv")), keyVersion=folder["keyVersion"])
    take_from_tokens(doc, {fid})  # they hold the old key


def set_access(data_dir: Path, settings: dict[str, Any], who: Person, body: dict[str, Any]) -> dict[str, Any]:
    """Who may do what in a folder: body["users"] and ["groups"] give the highest right of each, ["keys"] the key of the folder for
    each, and ["newKey"] the whole contents when it gets another key."""
    _sharer(who)
    users, groups = directory(settings)
    names, labels = {u["key"]: u["username"] for u in users}, {g["id"]: g["name"] for g in groups}
    given = [body.get(k) for k in ("users", "groups")]
    if not all(isinstance(x, dict) for x in given):
        raise KeyedError("pwErrInvalidGrants", "Invalid folder sharing permissions.")
    grants = {"users": {k: {"username": names[k], "rights": r} for name, x in given[0].items() if (k := user_key(name)) in names and (r := up_to(x))},
              "groups": {str(g): {"groupName": labels[str(g)], "rights": r} for g, x in given[1].items() if str(g) in labels and (r := up_to(x))}}

    def run(doc: dict[str, Any]) -> dict[str, Any]:
        folder = need_folder(doc, body.get("folderId"), who, "share")
        if folder["kind"] == "personal":
            raise KeyedError("pwErrPersonalNoShare", "Personal folders cannot be shared. Create a shared folder instead.")
        same_key(folder, body.get("keyVersion"))
        folder["grants"] = grants
        may = entitled(folder, groups, users)
        sent, new = _wrapped(body.get("keys"), may), body.get("newKey")
        if isinstance(new, dict):
            _new_key(doc, folder, new)
        folder["keys"] = sent if isinstance(new, dict) else {**{k: v for k, v in folder["keys"].items() if k in may}, **sent}
        managers = {k for k, g in grants["users"].items() if "share" in g["rights"]} | {m for g in groups if "share" in (grants["groups"].get(g["id"]) or {}).get("rights", []) for m in g["members"]}
        if not managers & set(folder["keys"]):
            raise KeyedError("pwErrLastShareAdmin", "At least one user or group must keep share rights on the folder.")
        folder["updatedAt"] = now_iso()
        if isinstance(new, dict):
            log(doc, "folder_rotate", who.name, folder=folder["id"])
        log(doc, "folder_grant", who.name, folder=folder["id"], detail=", ".join(f"{n}: {g['rights'][-1]}" for n, g in [
            *((g["username"], g) for g in grants["users"].values()), *((g["groupName"], g) for g in grants["groups"].values())]))
        return folder

    folder = change(data_dir, run)
    append_audit(data_dir, "passwords_folder_grants", actor=who.name, detail=folder["id"])
    return folder


def give_keys(data_dir: Path, settings: dict[str, Any], who: Person, body: dict[str, Any]) -> None:
    """The key for people who have a right in the folder but no key yet: they came into a group, or made their vault, after it was shared."""
    users, groups = directory(settings)

    def run(doc: dict[str, Any]) -> None:
        folder = need_folder(doc, body.get("folderId"), who, "share")
        same_key(folder, body.get("keyVersion"))
        new = _wrapped(body.get("keys"), (entitled(folder, groups, users) & set(doc["keys"])) - set(folder["keys"]))
        folder["keys"].update(new)
        if new:
            log(doc, "folder_keys", who.name, folder=folder["id"], detail=", ".join(doc["keys"][k]["username"] for k in new))

    change(data_dir, run)


def delete_folder(data_dir: Path, who: Person, folder_id: str) -> None:
    def run(doc: dict[str, Any]) -> None:
        folder = need_folder(doc, folder_id, who, "share")
        if folder["kind"] == "personal":
            raise KeyedError("pwErrPersonalDelete", "Your personal folder cannot be deleted.")
        drop_contents(doc, {folder["id"]})
        log(doc, "folder_delete", who.name, folder=folder["id"], detail=folder["name"])

    change(data_dir, run)
    append_audit(data_dir, "passwords_folder_deleted", actor=who.name, detail=folder_id)