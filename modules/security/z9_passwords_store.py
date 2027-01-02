"""Password manager: what is kept, who may do what in a folder, and the log.

Names, passwords and notes of entries are encrypted in the browser and never reach this server in clear. In clear are: the names of folders,
the kind of an entry, the CMDB item it belongs to, its rotation date, certificates without their private key, and who did what and when.

A folder has the right of each account or group in "grants", and its key, encrypted for each person who may open it, in "keys". The server
decides who gets an encrypted entry at all; without the key nobody can read it.
"""
from __future__ import annotations

import datetime
import re
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from business_mode import account_rights, list_users_and_groups
from z9_common import KeyedError, now_iso
from z9_register_rights import uses_only
import z9_data_store as ds

FILE = "passwords.json"
RIGHTS = ("use", "read", "write", "share")  # each includes those before it
KINDS = ("login", "note", "api_key", "license")
MAX_LOG = 5000
MAX_SEALED = 200_000  # characters of one encrypted entry or key
_BASE64 = re.compile(r"[A-Za-z0-9+/]+={0,2}")


@dataclass(frozen=True)
class Person:
    """Who asks. The own passwords belong to the person, whatever the account may do. keeps_team: may change what teams share, and not only
    use it. creates: makes team folders, as an administrator or somebody they allow it. limited: to the customers of the account."""
    name: str
    groups: frozenset[int] = frozenset()
    keeps_team: bool = True
    creates: bool = False
    limited: bool = False
    admin: bool = False
    sees_map: bool = False

    @property
    def key(self) -> str:
        return user_key(self.name)


def user_key(username: Any) -> str:
    return str(username or "").strip().lower()


def sealed(raw: Any, names: tuple[str, ...], limit: int = MAX_SEALED) -> dict[str, str]:
    """The named base64 parts of something that the browser has encrypted. Anything else is refused: it could be a secret in clear."""
    out = {n: str(raw.get(n) or "").strip() if isinstance(raw, dict) else "" for n in names}
    if any(not v or len(v) > limit or not _BASE64.fullmatch(v) for v in out.values()):
        raise KeyedError("pwErrInvalidItem", "Invalid encrypted password entry.")
    return out


def whole(raw: Any, default: int) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


def up_to(right: Any) -> list[str]:
    """The rights that one of them, or the highest of a list, includes."""
    have = [RIGHTS.index(r) for r in (right if isinstance(right, list) else [right]) if r in RIGHTS]
    return list(RIGHTS[:max(have) + 1]) if have else []


# ── Accounts ────────────────────────────────────────────────────────────
def person(settings: dict[str, Any], name: str, doc: dict[str, Any]) -> Person | None:
    """An account with what it may do now, None when it is gone or switched off."""
    have = account_rights(settings, name)
    if not have:
        return None
    key = user_key(name)
    mine = next((u["groups"] for u in directory(settings)[0] if u["key"] == key), set())
    perms, limits = set(have["permissions"]), have["limits"]
    read_only, limited, admin = bool(limits.get("readOnly")), bool(limits.get("customers")), "settings:write" in perms
    creates = (admin or key in doc["creators"]) and not read_only and not limited
    return Person(name, frozenset(mine), keeps_team=creates or not (read_only or uses_only(perms)), creates=creates, limited=limited, admin=admin,
                  sees_map="map:read" in perms and not limited)


def asking(req: Any) -> Person:
    """The signed-in account. A session of an emergency code and an API token are nobody's: they have no passwords."""
    account = req.http.signed_account()
    who = person(req.settings(), str(account["username"]), load(req.data_dir)) if account else None
    if not who:
        raise KeyedError("pwErrAccount", "Sign in with a Z9 account to use the password manager.")
    return who


def directory(settings: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The accounts that are switched on, and the security groups with their members (keys of accounts)."""
    raw = list_users_and_groups(settings)
    users = [{"key": user_key(u["username"]), "username": str(u["username"]), "displayName": str(u.get("display_name") or u["username"]),
              "groups": {int(g) for g in u.get("groupIds") or []}} for u in raw["users"] if u.get("is_active")]
    groups = [{"id": str(g["id"]), "name": str(g["name"]), "members": [u["key"] for u in users if int(g["id"]) in u["groups"]]} for g in raw["groups"]]
    return users, groups


def entitled(folder: dict[str, Any], groups: list[dict[str, Any]], users: list[dict[str, Any]]) -> set[str]:
    """Everybody who has some right in a shared folder now: by their own name or through a group."""
    grants = folder["grants"]
    return ({u["key"] for u in users} & set(grants["users"])) | {m for g in groups if g["id"] in grants["groups"] for m in g["members"]}


def rights_in(folder: dict[str, Any] | None, who: Person) -> list[str]:
    if not folder:
        return []
    if folder["kind"] == "personal":
        return list(RIGHTS) if user_key(folder.get("owner")) == who.key else []
    grants = folder["grants"]
    have = [r for g in (grants["users"].get(who.key), *(grants["groups"].get(str(i)) for i in who.groups)) if g for r in g["rights"]]
    return [r for r in up_to(have) if who.keeps_team or r in ("use", "read")]


# ── The document ────────────────────────────────────────────────────────
def _put_right(doc: dict[str, Any]) -> dict[str, Any]:
    """Folders of the first version kept the encrypted keys with the rights."""
    doc.setdefault("creators", {})
    for f in doc["folders"]:
        grants = f.setdefault("grants", {})
        users, groups = grants.setdefault("users", {}), grants.setdefault("groups", {})
        if "keys" not in f:
            f["keys"] = {}
            for g in groups.values():
                f["keys"].update(g.pop("memberKeys", None) or {})
            f["keys"].update({k: u.pop("wrappedKey") for k, u in users.items() if u.get("wrappedKey")})
    return doc


def load(data_dir: Path) -> dict[str, Any]:
    return _put_right(ds.read(data_dir, FILE))


def change(data_dir: Path, run: Any) -> Any:
    return ds.change(data_dir, FILE, lambda doc: run(_put_right(doc)))


def log(doc: dict[str, Any], action: str, actor: str, *, folder: str = "", item: str = "", detail: str = "") -> None:
    """One line of the log. The newest is the last: that is the order in which the database gives them back."""
    doc["audit"].append({"id": "pwa_" + secrets.token_hex(8), "at": now_iso(), "action": action, "actor": actor, "folderId": folder, "itemId": item, "detail": detail[:240]})
    del doc["audit"][:-MAX_LOG]


def find(rows: list[dict[str, Any]], row_id: Any) -> dict[str, Any] | None:
    return next((x for x in rows if x.get("id") == row_id), None) if row_id else None


def need_team_keeper(who: Person) -> None:
    if not who.keeps_team:
        raise KeyedError("pwErrPasswordsOnly", "Your account may use the passwords of teams, but not change or share them.")


def changed_meanwhile() -> KeyedError:
    return KeyedError("pwErrChanged", "Somebody changed this in the meantime. Load the page again and repeat the change.")


def need_folder(doc: dict[str, Any], folder_id: Any, who: Person, right: str) -> dict[str, Any]:
    """The folder, when this person has the right in it. Somebody without any gets the same answer as for a folder that is not there."""
    folder = find(doc["folders"], folder_id)
    have = rights_in(folder, who)
    if not folder or not have:
        raise KeyedError("pwErrFolderNotFound", "Folder not found.")
    if right not in have:
        need_team_keeper(who)
        raise {"share": KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder."),
               "write": KeyedError("pwErrNoWriteRight", "You do not have permission to change entries in this folder.")
               }.get(right, KeyedError("pwErrNoReadRight", "You do not have permission to open this entry."))
    return folder


def readable(doc: dict[str, Any], who: Person) -> dict[str, list[str]]:
    """{id of a folder: the rights in it} for every folder that this person may open."""
    return {f["id"]: r for f in doc["folders"] if (r := rights_in(f, who))}


def same_key(folder: dict[str, Any], version: Any) -> None:
    """Something encrypted with an older key of the folder would be lost: nobody has that key any more."""
    if whole(version, 0) != folder["keyVersion"]:
        raise changed_meanwhile()


def drop_contents(doc: dict[str, Any], folder_ids: set[str]) -> None:
    """Folders with everything in them. Script tokens lose them, and end with their last one."""
    for section in ("items", "certs", "history"):
        doc[section] = [x for x in doc[section] if x.get("folderId") not in folder_ids]
    doc["folders"] = [f for f in doc["folders"] if f["id"] not in folder_ids]
    take_from_tokens(doc, folder_ids)


def take_from_tokens(doc: dict[str, Any], folder_ids: set[str]) -> None:
    for tok in doc["tokens"]:
        if folder_ids & set(tok.get("folderIds") or []):
            tok["folderIds"] = [f for f in tok["folderIds"] if f not in folder_ids]
            tok["wrappedFolderKeys"] = {f: k for f, k in (tok.get("wrappedFolderKeys") or {}).items() if f not in folder_ids}
            tok["revoked"] = tok.get("revoked") or not tok["folderIds"]


def is_past(iso: Any) -> bool:
    try:
        return datetime.datetime.now(datetime.timezone.utc) >= datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return True


def in_future(**delta: int) -> str:
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")