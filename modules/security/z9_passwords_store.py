"""Z9 Control Center — Zero-knowledge Password Manager data store and fine-grained ACL engine.

All secret payloads (entry titles, usernames, passwords, URLs, notes, TOTP seeds, custom fields) are encrypted
in the browser with AES-256-GCM before reaching this server. Shared folder keys are wrapped per-recipient with
each user's RSA-OAEP-256 public key. The server enforces per-user and per-user-group folder rights (use, read,
write, share), keeps encrypted version history, manages one-time encrypted share links, and records an audit log.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import secrets
from pathlib import Path
from typing import Any

from business_mode import account_rights, list_users_and_groups
from z9_common import KeyedError, append_audit, now_iso
import z9_data_store as ds

FILE = "passwords.json"
VALID_RIGHTS = ("use", "read", "write", "share")
VALID_KINDS = ("login", "note", "api_key", "card", "license")
MAX_HISTORY_PER_ITEM = 20
MAX_AUDIT_ENTRIES = 2000
MAX_CIPHERTEXT_BYTES = 131072  # 128 KB base64 per entry
MAX_SHARE_BYTES = 65536        # 64 KB base64 per one-time share


def normalize_rights(raw: Any) -> list[str]:
    """Normalize a list of rights, enforcing logical implications (share -> write -> read -> use)."""
    if not isinstance(raw, (list, tuple, set)):
        return []
    rset = {str(x).strip().lower() for x in raw if str(x).strip().lower() in VALID_RIGHTS}
    if "share" in rset:
        rset.update(("write", "read", "use"))
    elif "write" in rset:
        rset.update(("read", "use"))
    elif "read" in rset:
        rset.add("use")
    return [r for r in VALID_RIGHTS if r in rset]


def _user_key(username: str) -> str:
    return str(username or "").strip().lower()


def directory_snapshot(saved: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return active Z9 users and security groups from the accounts database."""
    try:
        raw = list_users_and_groups(saved)
    except Exception:
        return [], []
    users = []
    for u in raw.get("users") or []:
        if not u.get("is_active", True):
            continue
        users.append({
            "id": int(u["id"]),
            "username": str(u["username"]),
            "key": _user_key(u["username"]),
            "displayName": str(u.get("display_name") or u["username"]),
            "groupIds": [int(g) for g in (u.get("groupIds") or [])],
        })
    groups = []
    for g in raw.get("groups") or []:
        gid = int(g["id"])
        members = [u["username"] for u in users if gid in u["groupIds"]]
        groups.append({
            "id": gid,
            "name": str(g["name"]),
            "description": str(g.get("description") or ""),
            "memberUsernames": members,
        })
    return users, groups


def user_group_ids(saved: dict[str, Any], username: str) -> set[int]:
    uk = _user_key(username)
    users, _ = directory_snapshot(saved)
    for u in users:
        if u["key"] == uk:
            return set(u["groupIds"])
    return set()


def is_passwords_only(saved: dict[str, Any], username: str) -> bool:
    """True when this account's security-group permissions are strictly {'passwords:use'}."""
    try:
        info = account_rights(saved, username)
    except Exception:
        return False
    if not info:
        return False
    perms = set(info.get("permissions") or [])
    return perms == {"passwords:use"}


def effective_rights(folder: dict[str, Any], username: str, group_ids: set[int], *, passwords_only: bool = False) -> list[str]:
    """Compute a user's effective rights on a folder from owner status + direct user grant + group grants."""
    uk = _user_key(username)
    if not uk:
        return []
    if folder.get("kind") == "personal":
        if _user_key(folder.get("owner", "")) != uk:
            return []
        return ["use", "read"] if passwords_only else list(VALID_RIGHTS)
    acc: set[str] = set()
    if _user_key(folder.get("owner", "")) == uk:
        acc.update(VALID_RIGHTS)
    grants = folder.get("grants") or {}
    u_grant = (grants.get("users") or {}).get(uk)
    if isinstance(u_grant, dict):
        acc.update(normalize_rights(u_grant.get("rights")))
    g_grants = grants.get("groups") or {}
    for gid in group_ids:
        gg = g_grants.get(str(gid))
        if isinstance(gg, dict):
            acc.update(normalize_rights(gg.get("rights")))
    rights = normalize_rights(acc)
    return [r for r in rights if r in ("use", "read")] if passwords_only else rights


def wrapped_key_for(folder: dict[str, Any], username: str, group_ids: set[int]) -> str:
    """Return the RSA-OAEP-wrapped folder key for this user (direct grant or via a granted group)."""
    uk = _user_key(username)
    if folder.get("kind") == "personal":
        return ""
    grants = folder.get("grants") or {}
    u_grant = (grants.get("users") or {}).get(uk)
    if isinstance(u_grant, dict) and u_grant.get("wrappedKey"):
        return str(u_grant["wrappedKey"])
    g_grants = grants.get("groups") or {}
    for gid in group_ids:
        gg = g_grants.get(str(gid))
        if isinstance(gg, dict):
            mk = (gg.get("memberKeys") or {}).get(uk)
            if mk:
                return str(mk)
    return ""


def _add_audit(doc: dict[str, Any], action: str, actor: str, *, folder_id: str = "", item_id: str = "", detail: str = "") -> None:
    entry = {
        "id": "pwa_" + secrets.token_hex(6),
        "at": now_iso(),
        "action": action,
        "actor": str(actor or ""),
        "folderId": folder_id,
        "itemId": item_id,
        "detail": detail[:240],
    }
    doc["audit"].insert(0, entry)
    if len(doc["audit"]) > MAX_AUDIT_ENTRIES:
        del doc["audit"][MAX_AUDIT_ENTRIES:]


def load_doc(data_dir: Path) -> dict[str, Any]:
    return ds.read(data_dir, FILE)


def setup_user_keys(data_dir: Path, username: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Initialize or update a user's encrypted vault key bundle and ensure their personal folder exists."""
    uk = _user_key(username)
    if not uk:
        raise KeyedError("pwErrAccount", "Sign in with a Z9 account to use the password manager.")
    pub = payload.get("publicKeyJwk")
    enc_priv = payload.get("encPrivateKey")
    enc_pers = payload.get("encPersonalKey")
    if not isinstance(pub, dict) or not pub.get("kty") or not isinstance(enc_priv, dict) or not isinstance(enc_pers, dict):
        raise KeyedError("pwErrInvalidKey", "Invalid vault key bundle.")
    for part in (enc_priv, enc_pers):
        if not str(part.get("ct") or "") or not str(part.get("iv") or "") or not str(part.get("salt") or ""):
            raise KeyedError("pwErrInvalidKey", "Invalid vault key bundle.")
    rec_priv = payload.get("recoveryEncPrivateKey")
    rec_pers = payload.get("recoveryEncPersonalKey")
    iters = max(100_000, min(2_000_000, int(payload.get("kdfIterations") or 600_000)))
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        existing = doc["keys"].get(uk)
        rec = {
            "username": username,
            "publicKeyJwk": pub,
            "encPrivateKey": {
                "ct": str(enc_priv["ct"]),
                "iv": str(enc_priv["iv"]),
                "salt": str(enc_priv["salt"]),
            },
            "encPersonalKey": {
                "ct": str(enc_pers["ct"]),
                "iv": str(enc_pers["iv"]),
                "salt": str(enc_pers["salt"]),
            },
            "kdfIterations": iters,
            "createdAt": (existing or {}).get("createdAt") or now,
            "updatedAt": now,
        }
        if isinstance(rec_priv, dict) and isinstance(rec_pers, dict) and rec_priv.get("ct") and rec_pers.get("ct"):
            rec["recoveryEncPrivateKey"] = {"ct": str(rec_priv["ct"]), "iv": str(rec_priv["iv"]), "salt": str(rec_priv.get("salt") or "")}
            rec["recoveryEncPersonalKey"] = {"ct": str(rec_pers["ct"]), "iv": str(rec_pers["iv"]), "salt": str(rec_pers.get("salt") or "")}
        elif existing and existing.get("recoveryEncPrivateKey"):
            rec["recoveryEncPrivateKey"] = existing["recoveryEncPrivateKey"]
            rec["recoveryEncPersonalKey"] = existing["recoveryEncPersonalKey"]
        doc["keys"][uk] = rec

        # Ensure personal folder exists for this user
        personal = next((f for f in doc["folders"] if f.get("kind") == "personal" and _user_key(f.get("owner", "")) == uk), None)
        if not personal:
            personal = {
                "id": "pwf_p_" + secrets.token_hex(6),
                "name": "Personal",
                "kind": "personal",
                "owner": username,
                "customerId": "",
                "keyVersion": 1,
                "grants": {"users": {}, "groups": {}},
                "createdAt": now,
                "updatedAt": now,
            }
            doc["folders"].append(personal)
        _add_audit(doc, "vault_init" if not existing else "vault_key_update", username, folder_id=personal["id"])
        return {"key": rec, "personalFolderId": personal["id"]}

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_vault_setup", actor=username)
    return res


def recover_user_keys(data_dir: Path, username: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Replace a user's master-password-wrapped keys after recovery in the browser, keeping publicKeyJwk intact."""
    uk = _user_key(username)
    enc_priv = payload.get("encPrivateKey")
    enc_pers = payload.get("encPersonalKey")
    if not isinstance(enc_priv, dict) or not isinstance(enc_pers, dict) or not enc_priv.get("ct") or not enc_pers.get("ct"):
        raise KeyedError("pwErrInvalidKey", "Invalid vault key bundle.")
    iters = max(100_000, min(2_000_000, int(payload.get("kdfIterations") or 600_000)))
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        cur = doc["keys"].get(uk)
        if not cur:
            raise KeyedError("pwErrNotSetup", "Your password vault has not been set up yet.")
        cur["encPrivateKey"] = {"ct": str(enc_priv["ct"]), "iv": str(enc_priv["iv"]), "salt": str(enc_priv.get("salt") or "")}
        cur["encPersonalKey"] = {"ct": str(enc_pers["ct"]), "iv": str(enc_pers["iv"]), "salt": str(enc_pers.get("salt") or "")}
        cur["kdfIterations"] = iters
        cur["updatedAt"] = now
        rec_priv = payload.get("recoveryEncPrivateKey")
        rec_pers = payload.get("recoveryEncPersonalKey")
        if isinstance(rec_priv, dict) and isinstance(rec_pers, dict) and rec_priv.get("ct") and rec_pers.get("ct"):
            cur["recoveryEncPrivateKey"] = {"ct": str(rec_priv["ct"]), "iv": str(rec_priv["iv"]), "salt": str(rec_priv.get("salt") or "")}
            cur["recoveryEncPersonalKey"] = {"ct": str(rec_pers["ct"]), "iv": str(rec_pers["iv"]), "salt": str(rec_pers.get("salt") or "")}
        _add_audit(doc, "vault_recover", username)
        return {"ok": True}

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_vault_recovered", actor=username)
    return res


def save_folder(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create a shared folder or rename / update metadata of an existing folder."""
    uk = _user_key(username)
    gids = user_group_ids(saved_settings, username)
    fid = str(payload.get("id") or "").strip()
    name = str(payload.get("name") or "").strip()[:120]
    customer_id = str(payload.get("customerId") or "").strip()[:80]
    if not name:
        raise KeyedError("pwErrFolderName", "Enter a folder name.")
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        if not fid:
            wrapped = str(payload.get("ownerWrappedKey") or "").strip()
            if not wrapped:
                raise KeyedError("pwErrFolderKey", "Missing encrypted folder key.")
            folder = {
                "id": "pwf_" + secrets.token_hex(6),
                "name": name,
                "kind": "shared",
                "owner": username,
                "customerId": customer_id,
                "keyVersion": 1,
                "grants": {
                    "users": {uk: {"username": username, "rights": list(VALID_RIGHTS), "wrappedKey": wrapped}},
                    "groups": {},
                },
                "createdAt": now,
                "updatedAt": now,
            }
            doc["folders"].append(folder)
            _add_audit(doc, "folder_create", username, folder_id=folder["id"], detail=name)
            return folder

        folder = next((f for f in doc["folders"] if f.get("id") == fid), None)
        if not folder:
            raise KeyedError("pwErrFolderNotFound", "Folder not found.")
        rights = effective_rights(folder, username, gids)
        if "share" not in rights:
            raise KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder.")
        folder["name"] = name
        if folder.get("kind") != "personal":
            folder["customerId"] = customer_id
        folder["updatedAt"] = now
        _add_audit(doc, "folder_rename", username, folder_id=fid, detail=name)
        return folder

    return ds.change(data_dir, FILE, _mutate)


def update_folder_grants(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Update fine-grained per-user and per-user-group rights and wrapped keys on a shared folder."""
    uk = _user_key(username)
    gids = user_group_ids(saved_settings, username)
    fid = str(payload.get("folderId") or "").strip()
    users_in = payload.get("users")
    groups_in = payload.get("groups")
    rotate = bool(payload.get("rotateKey"))
    reencrypted_items = payload.get("reencryptedItems") or []
    if not fid:
        raise KeyedError("pwErrFolderNotFound", "Folder not found.")
    if not isinstance(users_in, dict) or not isinstance(groups_in, dict):
        raise KeyedError("pwErrInvalidGrants", "Invalid folder sharing permissions.")

    dir_users, dir_groups = directory_snapshot(saved_settings)
    valid_user_map = {u["key"]: u["username"] for u in dir_users}
    valid_group_map = {str(g["id"]): g for g in dir_groups}
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        folder = next((f for f in doc["folders"] if f.get("id") == fid), None)
        if not folder:
            raise KeyedError("pwErrFolderNotFound", "Folder not found.")
        if folder.get("kind") == "personal":
            raise KeyedError("pwErrPersonalNoShare", "Personal folders cannot be shared. Create a shared folder instead.")
        if "share" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder.")

        old_grants = folder.get("grants") or {"users": {}, "groups": {}}
        new_users: dict[str, Any] = {}
        for raw_u, gdata in users_in.items():
            target_k = _user_key(raw_u)
            if not target_k or not isinstance(gdata, dict):
                continue
            r = normalize_rights(gdata.get("rights"))
            if not r:
                continue
            wkey = str(gdata.get("wrappedKey") or "").strip()
            if not wkey and not rotate:
                wkey = str(((old_grants.get("users") or {}).get(target_k) or {}).get("wrappedKey") or "")
            if not wkey:
                raise KeyedError("pwErrMissingWrappedKey", f"Missing encrypted folder key for user {raw_u}.", {"user": str(raw_u)})
            new_users[target_k] = {
                "username": valid_user_map.get(target_k, str(gdata.get("username") or raw_u)),
                "rights": r,
                "wrappedKey": wkey,
            }

        new_groups: dict[str, Any] = {}
        for raw_gid, gdata in groups_in.items():
            gid_str = str(raw_gid).strip()
            if gid_str not in valid_group_map or not isinstance(gdata, dict):
                continue
            r = normalize_rights(gdata.get("rights"))
            if not r:
                continue
            old_mk = ((old_grants.get("groups") or {}).get(gid_str) or {}).get("memberKeys") or {}
            in_mk = gdata.get("memberKeys") if isinstance(gdata.get("memberKeys"), dict) else {}
            member_keys: dict[str, str] = {}
            for m_u in valid_group_map[gid_str]["memberUsernames"]:
                mk_k = _user_key(m_u)
                val = str(in_mk.get(mk_k) or in_mk.get(m_u) or ("" if rotate else old_mk.get(mk_k, ""))).strip()
                if val:
                    member_keys[mk_k] = val
            new_groups[gid_str] = {
                "groupName": valid_group_map[gid_str]["name"],
                "rights": r,
                "memberKeys": member_keys,
            }

        # Ensure at least one user or group with share rights remains (or the owner still has a wrapped key)
        has_admin = any("share" in v["rights"] for v in new_users.values()) or any(
            "share" in v["rights"] and bool(v["memberKeys"]) for v in new_groups.values()
        )
        if not has_admin:
            raise KeyedError("pwErrLastShareAdmin", "At least one user or group must keep share rights on the folder.")

        folder["grants"] = {"users": new_users, "groups": new_groups}
        if rotate:
            folder["keyVersion"] = int(folder.get("keyVersion") or 1) + 1
            re_map = {str(x["id"]): x for x in reencrypted_items if isinstance(x, dict) and x.get("id")}
            for item in doc["items"]:
                if item.get("folderId") == fid and item["id"] in re_map:
                    upd = re_map[item["id"]]
                    if upd.get("ciphertext") and upd.get("iv"):
                        item["ciphertext"] = str(upd["ciphertext"])
                        item["iv"] = str(upd["iv"])
                        item["keyVersion"] = folder["keyVersion"]
                        item["updatedAt"] = now
                        item["updatedBy"] = username
        folder["updatedAt"] = now
        summary = f"users={len(new_users)}, groups={len(new_groups)}" + (", key rotated" if rotate else "")
        _add_audit(doc, "folder_rotate" if rotate else "folder_grant", username, folder_id=fid, detail=summary)
        return folder

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_folder_grants", actor=username, detail=f"{fid} (rotate={rotate})")
    return res


def delete_folder(data_dir: Path, saved_settings: dict[str, Any], username: str, folder_id: str) -> dict[str, Any]:
    gids = user_group_ids(saved_settings, username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        folder = next((f for f in doc["folders"] if f.get("id") == folder_id), None)
        if not folder:
            raise KeyedError("pwErrFolderNotFound", "Folder not found.")
        if folder.get("kind") == "personal":
            raise KeyedError("pwErrPersonalDelete", "Your personal folder cannot be deleted.")
        if "share" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder.")
        doc["folders"] = [f for f in doc["folders"] if f.get("id") != folder_id]
        doc["items"] = [it for it in doc["items"] if it.get("folderId") != folder_id]
        doc["history"] = [h for h in doc["history"] if h.get("folderId") != folder_id]
        _add_audit(doc, "folder_delete", username, folder_id=folder_id, detail=str(folder.get("name") or ""))
        return {"ok": True}

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_folder_deleted", actor=username, detail=folder_id)
    return res


def save_item(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or update an encrypted vault entry; previous versions are archived in history."""
    gids = user_group_ids(saved_settings, username)
    fid = str(payload.get("folderId") or "").strip()
    iid = str(payload.get("id") or "").strip()
    kind = str(payload.get("kind") or "login").strip().lower()
    if kind not in VALID_KINDS:
        kind = "login"
    ct = str(payload.get("ciphertext") or "").strip()
    iv = str(payload.get("iv") or "").strip()
    if not ct or not iv or len(ct) > MAX_CIPHERTEXT_BYTES:
        raise KeyedError("pwErrInvalidItem", "Invalid encrypted password entry.")
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        folder = next((f for f in doc["folders"] if f.get("id") == fid), None)
        if not folder:
            raise KeyedError("pwErrFolderNotFound", "Folder not found.")
        if "write" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoWriteRight", "You do not have permission to change entries in this folder.")
        kv = int(payload.get("keyVersion") or folder.get("keyVersion") or 1)
        if not iid:
            item = {
                "id": "pwi_" + secrets.token_hex(8),
                "folderId": fid,
                "kind": kind,
                "ciphertext": ct,
                "iv": iv,
                "keyVersion": kv,
                "version": 1,
                "cmdbItemId": str(payload.get("cmdbItemId") or "").strip()[:80],
                "customerId": str(payload.get("customerId") or folder.get("customerId") or "").strip()[:80],
                "rotateAt": str(payload.get("rotateAt") or "").strip()[:10],
                "createdBy": username,
                "updatedBy": username,
                "createdAt": now,
                "updatedAt": now,
            }
            doc["items"].append(item)
            _add_audit(doc, "item_create", username, folder_id=fid, item_id=item["id"], detail=kind)
            return item

        item = next((x for x in doc["items"] if x.get("id") == iid), None)
        if not item:
            raise KeyedError("pwErrItemNotFound", "Entry not found.")
        if item.get("folderId") != fid:
            old_folder = next((f for f in doc["folders"] if f.get("id") == item.get("folderId")), None)
            if not old_folder or "write" not in effective_rights(old_folder, username, gids):
                raise KeyedError("pwErrNoWriteRight", "You do not have permission to move this entry.")
        # Save previous encrypted version into history
        doc["history"].insert(0, {
            "id": "pwh_" + secrets.token_hex(6),
            "itemId": item["id"],
            "folderId": item["folderId"],
            "version": int(item.get("version") or 1),
            "ciphertext": item["ciphertext"],
            "iv": item["iv"],
            "keyVersion": int(item.get("keyVersion") or 1),
            "savedBy": item.get("updatedBy") or item.get("createdBy") or "",
            "savedAt": item.get("updatedAt") or item.get("createdAt") or now,
        })
        item_hist = [h for h in doc["history"] if h.get("itemId") == item["id"]]
        if len(item_hist) > MAX_HISTORY_PER_ITEM:
            drop_ids = {h["id"] for h in item_hist[MAX_HISTORY_PER_ITEM:]}
            doc["history"] = [h for h in doc["history"] if h["id"] not in drop_ids]

        item["folderId"] = fid
        item["kind"] = kind
        item["ciphertext"] = ct
        item["iv"] = iv
        item["keyVersion"] = kv
        item["version"] = int(item.get("version") or 1) + 1
        if "cmdbItemId" in payload:
            item["cmdbItemId"] = str(payload.get("cmdbItemId") or "").strip()[:80]
        if "customerId" in payload:
            item["customerId"] = str(payload.get("customerId") or "").strip()[:80]
        if "rotateAt" in payload:
            item["rotateAt"] = str(payload.get("rotateAt") or "").strip()[:10]
        item["updatedBy"] = username
        item["updatedAt"] = now
        _add_audit(doc, "item_update", username, folder_id=fid, item_id=item["id"], detail=f"v{item['version']}")
        return item

    return ds.change(data_dir, FILE, _mutate)


def delete_item(data_dir: Path, saved_settings: dict[str, Any], username: str, item_id: str) -> dict[str, Any]:
    gids = user_group_ids(saved_settings, username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        item = next((x for x in doc["items"] if x.get("id") == item_id), None)
        if not item:
            raise KeyedError("pwErrItemNotFound", "Entry not found.")
        folder = next((f for f in doc["folders"] if f.get("id") == item.get("folderId")), None)
        if not folder or "write" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoWriteRight", "You do not have permission to delete entries in this folder.")
        doc["items"] = [x for x in doc["items"] if x.get("id") != item_id]
        doc["history"] = [h for h in doc["history"] if h.get("itemId") != item_id]
        _add_audit(doc, "item_delete", username, folder_id=folder["id"], item_id=item_id)
        return {"ok": True}

    return ds.change(data_dir, FILE, _mutate)


def log_item_access(data_dir: Path, saved_settings: dict[str, Any], username: str, item_id: str, action: str) -> dict[str, Any]:
    act = "item_copy" if action == "copy" else "item_open"
    gids = user_group_ids(saved_settings, username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        item = next((x for x in doc["items"] if x.get("id") == item_id), None)
        if not item:
            raise KeyedError("pwErrItemNotFound", "Entry not found.")
        folder = next((f for f in doc["folders"] if f.get("id") == item.get("folderId")), None)
        rights = effective_rights(folder, username, gids) if folder else []
        needed = "use" if act == "item_copy" else "read"
        if needed not in rights:
            raise KeyedError("pwErrNoReadRight", "You do not have permission to open this entry.")
        _add_audit(doc, act, username, folder_id=folder["id"], item_id=item_id)
        return {"ok": True}

    return ds.change(data_dir, FILE, _mutate)


# ── One-time encrypted share links (Yopass / Password Pusher model) ─────────
def _is_expired(iso: str) -> bool:
    try:
        dt = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return datetime.datetime.now(datetime.timezone.utc) >= dt
    except Exception:
        return True


def create_share(
    data_dir: Path,
    username: str,
    ciphertext: str,
    iv: str,
    expires_in_sec: int,
    max_views: int,
    note: str = "",
) -> dict[str, Any]:
    ct = str(ciphertext or "").strip()
    iv_s = str(iv or "").strip()
    if not ct or not iv_s or len(ct) > MAX_SHARE_BYTES:
        raise KeyedError("pwErrSharePayload", "Invalid encrypted share payload.")
    ttl = max(300, min(30 * 86400, int(expires_in_sec or 86400)))
    mv = max(1, min(20, int(max_views or 1)))
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    exp_iso = (now_dt + datetime.timedelta(seconds=ttl)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rec = {
        "id": secrets.token_urlsafe(18),
        "ciphertext": ct,
        "iv": iv_s,
        "createdBy": username,
        "createdAt": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expiresAt": exp_iso,
        "maxViews": mv,
        "views": 0,
        "note": str(note or "").strip()[:140],
        "revoked": False,
        "accessLog": [],
    }

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        # Opportunistically scrub ciphertext of expired shares
        for s in doc["shares"]:
            if s.get("ciphertext") and _is_expired(str(s.get("expiresAt") or "")):
                s["ciphertext"] = ""
                s["iv"] = ""
        doc["shares"].insert(0, rec)
        _add_audit(doc, "share_create", username, detail=f"id={rec['id'][:8]} maxViews={mv}")
        return {k: v for k, v in rec.items() if k not in ("ciphertext", "iv")}

    out = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_share_created", actor=username, detail=f"maxViews={mv}")
    return out


def share_meta(data_dir: Path, share_id: str) -> dict[str, Any]:
    doc = load_doc(data_dir)
    s = next((x for x in doc["shares"] if x.get("id") == share_id), None)
    if not s:
        return {"ok": True, "exists": False}
    expired = _is_expired(str(s.get("expiresAt") or ""))
    exhausted = int(s.get("views") or 0) >= int(s.get("maxViews") or 1)
    revoked = bool(s.get("revoked"))
    available = not expired and not exhausted and not revoked and bool(s.get("ciphertext"))
    return {
        "ok": True,
        "exists": True,
        "available": available,
        "expired": expired,
        "exhausted": exhausted,
        "revoked": revoked,
        "remainingViews": max(0, int(s.get("maxViews") or 1) - int(s.get("views") or 0)) if available else 0,
        "expiresAt": s.get("expiresAt", ""),
        "note": s.get("note", ""),
    }


def claim_share(data_dir: Path, share_id: str, client_ip: str = "") -> dict[str, Any]:
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        s = next((x for x in doc["shares"] if x.get("id") == share_id), None)
        if not s:
            raise KeyedError("pwErrShareGone", "This share link does not exist or has already expired.")
        if s.get("revoked") or _is_expired(str(s.get("expiresAt") or "")) or int(s.get("views") or 0) >= int(s.get("maxViews") or 1) or not s.get("ciphertext"):
            s["ciphertext"] = ""
            s["iv"] = ""
            raise KeyedError("pwErrShareGone", "This share link does not exist or has already expired.")
        ct, iv = s["ciphertext"], s["iv"]
        s["views"] = int(s.get("views") or 0) + 1
        s.setdefault("accessLog", []).append({"at": now, "ip": str(client_ip or "")[:64]})
        remaining = max(0, int(s.get("maxViews") or 1) - s["views"])
        if remaining == 0:
            s["ciphertext"] = ""
            s["iv"] = ""
        _add_audit(doc, "share_claim", client_ip or "anonymous", detail=f"id={share_id[:8]} remaining={remaining}")
        return {"ok": True, "ciphertext": ct, "iv": iv, "remainingViews": remaining, "note": s.get("note", "")}

    return ds.change(data_dir, FILE, _mutate)


def revoke_share(data_dir: Path, share_id: str, username: str, is_admin: bool) -> dict[str, Any]:
    uk = _user_key(username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        s = next((x for x in doc["shares"] if x.get("id") == share_id), None)
        if not s:
            raise KeyedError("pwErrShareGone", "This share link does not exist or has already expired.")
        if not is_admin and _user_key(s.get("createdBy", "")) != uk:
            raise KeyedError("pwErrNoShareRight", "You do not have permission to revoke this share link.")
        s["revoked"] = True
        s["ciphertext"] = ""
        s["iv"] = ""
        _add_audit(doc, "share_revoke", username, detail=f"id={share_id[:8]}")
        return {"ok": True}

    return ds.change(data_dir, FILE, _mutate)


# ── SSL/TLS certificates linked to CMDB items, devices & services ───────────
MAX_PEM_BYTES = 65536


def save_cert(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create or update an SSL/TLS certificate record; private keys stay AES-256-GCM encrypted in the browser."""
    gids = user_group_ids(saved_settings, username)
    fid = str(payload.get("folderId") or "").strip()
    cid = str(payload.get("id") or "").strip()
    name = str(payload.get("name") or payload.get("commonName") or "").strip()[:140]
    if not name:
        raise KeyedError("pwErrCertName", "Enter a certificate name or common name.")
    cert_pem = str(payload.get("certPem") or "").strip()
    chain_pem = str(payload.get("chainPem") or "").strip()
    if len(cert_pem) > MAX_PEM_BYTES or len(chain_pem) > MAX_PEM_BYTES:
        raise KeyedError("pwErrCertTooLarge", "Certificate PEM is too large.")
    enc_key = payload.get("encPrivateKey")
    if enc_key is not None and not isinstance(enc_key, dict):
        raise KeyedError("pwErrInvalidItem", "Invalid encrypted password entry.")
    sans_in = payload.get("sans") if isinstance(payload.get("sans"), list) else []
    sans = [str(x).strip()[:160] for x in sans_in if str(x).strip()][:50]
    devs_in = payload.get("deviceIds") if isinstance(payload.get("deviceIds"), list) else []
    dev_ids = [str(x).strip()[:80] for x in devs_in if str(x).strip()][:50]
    svcs_in = payload.get("services") if isinstance(payload.get("services"), list) else []
    svcs = [str(x).strip()[:120] for x in svcs_in if str(x).strip()][:50]
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        folder = next((f for f in doc["folders"] if f.get("id") == fid), None)
        if not folder:
            raise KeyedError("pwErrFolderNotFound", "Folder not found.")
        if "write" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoWriteRight", "You do not have permission to change entries in this folder.")
        kv = int(folder.get("keyVersion") or 1)
        clean_enc = (
            {"ciphertext": str(enc_key["ciphertext"]), "iv": str(enc_key["iv"]), "keyVersion": int(enc_key.get("keyVersion") or kv)}
            if isinstance(enc_key, dict) and enc_key.get("ciphertext") and enc_key.get("iv")
            else None
        )
        if not cid:
            rec = {
                "id": "pwc_" + secrets.token_hex(8),
                "folderId": fid,
                "cmdbItemId": str(payload.get("cmdbItemId") or "").strip()[:80],
                "name": name,
                "commonName": str(payload.get("commonName") or name).strip()[:160],
                "sans": sans,
                "issuer": str(payload.get("issuer") or "").strip()[:160],
                "notBefore": str(payload.get("notBefore") or "").strip()[:10],
                "notAfter": str(payload.get("notAfter") or "").strip()[:10],
                "fingerprint": str(payload.get("fingerprint") or "").strip()[:128],
                "certPem": cert_pem,
                "chainPem": chain_pem,
                "deviceIds": dev_ids,
                "services": svcs,
                "hasPrivateKey": bool(clean_enc),
                "encPrivateKey": clean_enc,
                "version": 1,
                "createdBy": username,
                "updatedBy": username,
                "createdAt": now,
                "updatedAt": now,
            }
            doc["certs"].append(rec)
            _add_audit(doc, "cert_create", username, folder_id=fid, item_id=rec["id"], detail=name)
            return rec

        rec = next((c for c in doc["certs"] if c.get("id") == cid), None)
        if not rec:
            raise KeyedError("pwErrCertNotFound", "Certificate not found.")
        old_folder = next((f for f in doc["folders"] if f.get("id") == rec.get("folderId")), None)
        if not old_folder or "write" not in effective_rights(old_folder, username, gids):
            raise KeyedError("pwErrNoWriteRight", "You do not have permission to change entries in this folder.")
        if rec.get("encPrivateKey"):
            doc["history"].insert(0, {
                "id": "pwh_" + secrets.token_hex(6),
                "itemId": rec["id"],
                "folderId": rec["folderId"],
                "kind": "cert",
                "version": int(rec.get("version") or 1),
                "ciphertext": rec["encPrivateKey"]["ciphertext"],
                "iv": rec["encPrivateKey"]["iv"],
                "keyVersion": int(rec["encPrivateKey"].get("keyVersion") or 1),
                "savedBy": rec.get("updatedBy") or rec.get("createdBy") or "",
                "savedAt": rec.get("updatedAt") or now,
            })
        rec.update(
            folderId=fid,
            cmdbItemId=str(payload.get("cmdbItemId") if "cmdbItemId" in payload else rec.get("cmdbItemId") or "").strip()[:80],
            name=name,
            commonName=str(payload.get("commonName") or name).strip()[:160],
            sans=sans if "sans" in payload else rec.get("sans", []),
            issuer=str(payload.get("issuer") if "issuer" in payload else rec.get("issuer") or "").strip()[:160],
            notBefore=str(payload.get("notBefore") if "notBefore" in payload else rec.get("notBefore") or "").strip()[:10],
            notAfter=str(payload.get("notAfter") if "notAfter" in payload else rec.get("notAfter") or "").strip()[:10],
            fingerprint=str(payload.get("fingerprint") if "fingerprint" in payload else rec.get("fingerprint") or "").strip()[:128],
            certPem=cert_pem if "certPem" in payload else rec.get("certPem", ""),
            chainPem=chain_pem if "chainPem" in payload else rec.get("chainPem", ""),
            deviceIds=dev_ids if "deviceIds" in payload else rec.get("deviceIds", []),
            services=svcs if "services" in payload else rec.get("services", []),
            version=int(rec.get("version") or 1) + 1,
            updatedBy=username,
            updatedAt=now,
        )
        if "encPrivateKey" in payload:
            rec["encPrivateKey"] = clean_enc
            rec["hasPrivateKey"] = bool(clean_enc)
        _add_audit(doc, "cert_update", username, folder_id=fid, item_id=rec["id"], detail=f"{name} v{rec['version']}")
        return rec

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_cert_saved", actor=username, detail=name)
    return res


def delete_cert(data_dir: Path, saved_settings: dict[str, Any], username: str, cert_id: str) -> dict[str, Any]:
    gids = user_group_ids(saved_settings, username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        rec = next((c for c in doc["certs"] if c.get("id") == cert_id), None)
        if not rec:
            raise KeyedError("pwErrCertNotFound", "Certificate not found.")
        folder = next((f for f in doc["folders"] if f.get("id") == rec.get("folderId")), None)
        if not folder or "write" not in effective_rights(folder, username, gids):
            raise KeyedError("pwErrNoWriteRight", "You do not have permission to delete entries in this folder.")
        doc["certs"] = [c for c in doc["certs"] if c.get("id") != cert_id]
        doc["history"] = [h for h in doc["history"] if h.get("itemId") != cert_id]
        _add_audit(doc, "cert_delete", username, folder_id=folder["id"], item_id=cert_id, detail=str(rec.get("name") or ""))
        return {"ok": True}

    return ds.change(data_dir, FILE, _mutate)


def log_cert_access(data_dir: Path, saved_settings: dict[str, Any], username: str, cert_id: str, action: str) -> dict[str, Any]:
    act = "cert_key_copy" if action == "copy" else "cert_key_open"
    gids = user_group_ids(saved_settings, username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        rec = next((c for c in doc["certs"] if c.get("id") == cert_id), None)
        if not rec:
            raise KeyedError("pwErrCertNotFound", "Certificate not found.")
        folder = next((f for f in doc["folders"] if f.get("id") == rec.get("folderId")), None)
        rights = effective_rights(folder, username, gids) if folder else []
        needed = "use" if act == "cert_key_copy" else "read"
        if needed not in rights:
            raise KeyedError("pwErrNoReadRight", "You do not have permission to open this certificate's private key.")
        _add_audit(doc, act, username, folder_id=folder["id"], item_id=cert_id, detail=str(rec.get("name") or ""))
        return {"ok": True}

    return ds.change(data_dir, FILE, _mutate)


def discovered_certs_for(
    topo: dict[str, Any],
    saved_settings: dict[str, Any],
    match_tokens: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Collect network-scanned TLS certificates and tracked/Let's Encrypt certificates that Z9 already watches."""
    out: list[dict[str, Any]] = []
    today = datetime.date.today()
    tokens = {t.lower() for t in (match_tokens or set()) if t}

    def _matches(*vals: str) -> bool:
        if not tokens:
            return True
        hay = " ".join(str(v or "").lower() for v in vals)
        return any(tok in hay for tok in tokens)

    # 1. Tracked SSL certificates & Let's Encrypt domains from settings
    for item in (saved_settings.get("trackedDomainsCerts") or []):
        if not isinstance(item, dict) or item.get("type") != "ssl" or not item.get("target"):
            continue
        target = str(item["target"])
        port = int(item.get("port") or 443)
        if not _matches(target):
            continue
        out.append({
            "source": "letsencrypt" if "let's encrypt" in str(item.get("issuer") or "").lower() else "watched",
            "name": target if port == 443 else f"{target}:{port}",
            "commonName": target,
            "issuer": str(item.get("issuer") or ""),
            "notAfter": str(item.get("expiresAt") or "")[:10],
            "service": f"TCP/{port}",
        })

    # 2. Certificates discovered on topology nodes' services
    for node in (topo.get("nodes") or []):
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        label = str(node.get("label") or nid)
        ip = str(node.get("ip") or "")
        if not _matches(nid, label, ip):
            continue
        for svc in (node.get("services") or []):
            if not isinstance(svc, dict) or not isinstance(svc.get("certDaysLeft"), int):
                continue
            port = int(svc.get("port") or 443)
            exp = (today + datetime.timedelta(days=int(svc["certDaysLeft"]))).isoformat()
            out.append({
                "source": "discovered",
                "name": f"{label}:{port}",
                "commonName": ip or label,
                "issuer": str(svc.get("certIssuer") or ""),
                "notAfter": exp,
                "deviceId": nid,
                "service": str(svc.get("name") or f"TCP/{port}"),
            })
    return out


def calendar_entries_for(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (vault_certs, vault_rotations) accessible to this user for Z9's expiry calendar."""
    try:
        doc = load_doc(data_dir)
    except Exception:
        return [], []
    if not doc.get("certs") and not doc.get("items"):
        return [], []
    gids = user_group_ids(saved_settings, username)
    allowed = {f["id"]: f for f in doc["folders"] if effective_rights(f, username, gids)}
    certs = [
        {"name": c.get("name") or c.get("commonName") or "", "commonName": c.get("commonName") or "", "notAfter": c.get("notAfter") or "", "issuer": c.get("issuer") or "Vault TLS"}
        for c in (doc.get("certs") or [])
        if c.get("folderId") in allowed and c.get("notAfter")
    ]
    rotations = [
        {"target": f"Secret ({allowed[it['folderId']]['name']})", "rotateAt": it.get("rotateAt") or "", "detail": it.get("cmdbItemId") or it.get("kind") or "login"}
        for it in (doc.get("items") or [])
        if it.get("folderId") in allowed and it.get("rotateAt")
    ]
    return certs, rotations


# ── Scoped vault script tokens (read-only access to chosen folders for scripts / CLI) ──
def _hash_script_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_script_token(
    data_dir: Path,
    saved_settings: dict[str, Any],
    username: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Create a read-only script token scoped to chosen folders (requires share rights on every chosen folder)."""
    if is_passwords_only(saved_settings, username):
        raise KeyedError("pwErrPasswordsOnly", "Password-only accounts cannot change entries or create tokens.")
    name = str(payload.get("name") or "").strip()[:120]
    if not name:
        raise KeyedError("pwErrTokenName", "Enter a name for the script token.")
    fids_in = payload.get("folderIds")
    wrapped_in = payload.get("wrappedFolderKeys")
    if not isinstance(fids_in, list) or not fids_in or not isinstance(wrapped_in, dict):
        raise KeyedError("pwErrTokenFolders", "Choose at least one folder for this script token.")
    fids = [str(x).strip() for x in fids_in if str(x).strip()]
    exp_days = int(payload.get("expiresInDays") or 0)
    exp_iso = ""
    if exp_days > 0:
        exp_days = min(3650, exp_days)
        exp_iso = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=exp_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    gids = user_group_ids(saved_settings, username)
    raw_token = "z9p_" + secrets.token_urlsafe(28)
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        folder_map = {f["id"]: f for f in doc["folders"]}
        clean_wrapped: dict[str, dict[str, str]] = {}
        for fid in fids:
            f = folder_map.get(fid)
            if not f:
                raise KeyedError("pwErrFolderNotFound", "Folder not found.")
            if "share" not in effective_rights(f, username, gids):
                raise KeyedError("pwErrNoShareRight", "You do not have permission to manage this folder.")
            wk = wrapped_in.get(fid)
            if not isinstance(wk, dict) or not str(wk.get("ct") or "") or not str(wk.get("iv") or ""):
                raise KeyedError("pwErrFolderKey", "Missing encrypted folder key.")
            clean_wrapped[fid] = {"ct": str(wk["ct"]), "iv": str(wk["iv"])}

        rec = {
            "id": "pwt_" + secrets.token_hex(6),
            "name": name,
            "prefix": raw_token[:12],
            "tokenHash": _hash_script_token(raw_token),
            "folderIds": fids,
            "wrappedFolderKeys": clean_wrapped,
            "expiresAt": exp_iso,
            "createdBy": username,
            "createdAt": now,
            "lastUsedAt": "",
            "revoked": False,
        }
        doc["tokens"].insert(0, rec)
        _add_audit(doc, "token_create", username, detail=f"{name} ({len(fids)} folders)")
        pub = {k: v for k, v in rec.items() if k not in ("tokenHash", "wrappedFolderKeys")}
        return {"token": raw_token, "record": pub}

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_script_token_created", actor=username, detail=f"{name} ({len(fids)} folders)")
    return res


def list_script_tokens(data_dir: Path, username: str, is_admin: bool) -> list[dict[str, Any]]:
    uk = _user_key(username)
    doc = load_doc(data_dir)
    fnames = {f["id"]: f["name"] for f in doc["folders"]}
    out = []
    for tok in (doc.get("tokens") or []):
        if not is_admin and _user_key(tok.get("createdBy", "")) != uk:
            continue
        expired = bool(tok.get("expiresAt")) and _is_expired(str(tok.get("expiresAt")))
        out.append({
            "id": tok["id"],
            "name": tok["name"],
            "prefix": tok.get("prefix", ""),
            "folderIds": tok.get("folderIds") or [],
            "folderNames": [fnames.get(fid, fid) for fid in (tok.get("folderIds") or [])],
            "expiresAt": tok.get("expiresAt", ""),
            "createdBy": tok.get("createdBy", ""),
            "createdAt": tok.get("createdAt", ""),
            "lastUsedAt": tok.get("lastUsedAt", ""),
            "revoked": bool(tok.get("revoked")),
            "expired": expired,
            "active": not tok.get("revoked") and not expired,
        })
    return out


def revoke_script_token(data_dir: Path, token_id: str, username: str, is_admin: bool) -> dict[str, Any]:
    uk = _user_key(username)

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        tok = next((x for x in (doc.get("tokens") or []) if x.get("id") == token_id), None)
        if not tok:
            raise KeyedError("pwErrTokenNotFound", "Script token not found.")
        if not is_admin and _user_key(tok.get("createdBy", "")) != uk:
            raise KeyedError("pwErrNoShareRight", "You do not have permission to revoke this script token.")
        tok["revoked"] = True
        tok["wrappedFolderKeys"] = {}
        _add_audit(doc, "token_revoke", username, detail=tok.get("name", token_id))
        return {"ok": True}

    res = ds.change(data_dir, FILE, _mutate)
    append_audit(data_dir, "passwords_script_token_revoked", actor=username, detail=token_id)
    return res


def script_read_items(data_dir: Path, raw_token: str, folder_id_filter: str = "", client_ip: str = "") -> dict[str, Any]:
    """Authenticate a scoped z9p_... script token and return encrypted items + wrapped folder keys ONLY for its folders."""
    raw = str(raw_token or "").strip()
    if not raw.startswith("z9p_"):
        raise KeyedError("pwErrBadScriptToken", "Invalid or expired vault script token.")
    cand_hash = _hash_script_token(raw)
    now = now_iso()

    def _mutate(doc: dict[str, Any]) -> dict[str, Any]:
        matched = None
        for tok in (doc.get("tokens") or []):
            if hmac.compare_digest(str(tok.get("tokenHash") or ""), cand_hash):
                matched = tok
                break
        if not matched or matched.get("revoked") or (matched.get("expiresAt") and _is_expired(str(matched["expiresAt"]))):
            raise KeyedError("pwErrBadScriptToken", "Invalid or expired vault script token.")
        allowed_fids = list(matched.get("folderIds") or [])
        if folder_id_filter and folder_id_filter not in allowed_fids:
            raise KeyedError("pwErrNoReadRight", "This script token is not allowed to open that folder.")
        target_fids = [folder_id_filter] if folder_id_filter else allowed_fids
        fmap = {f["id"]: f for f in doc["folders"]}
        wrapped_map = matched.get("wrappedFolderKeys") or {}
        folders_out = [
            {"id": fid, "name": fmap[fid]["name"], "wrappedKey": wrapped_map.get(fid)}
            for fid in target_fids
            if fid in fmap and fid in wrapped_map
        ]
        items_out = [
            {
                "id": it["id"],
                "folderId": it["folderId"],
                "kind": it.get("kind", "login"),
                "ciphertext": it["ciphertext"],
                "iv": it["iv"],
                "version": it.get("version", 1),
                "cmdbItemId": it.get("cmdbItemId", ""),
                "rotateAt": it.get("rotateAt", ""),
                "updatedAt": it.get("updatedAt", ""),
            }
            for it in doc["items"]
            if it.get("folderId") in target_fids
        ]
        matched["lastUsedAt"] = now
        _add_audit(doc, "script_read", f"token:{matched['name']}", folder_id=folder_id_filter, detail=f"ip={client_ip} items={len(items_out)}")
        return {"ok": True, "tokenName": matched["name"], "folders": folders_out, "items": items_out}

    return ds.change(data_dir, FILE, _mutate)

