"""Z9 Control Center — Zero-knowledge Password Manager HTTP routes (/api/passwords/*)."""
from __future__ import annotations

from typing import Any

from z9_common import KeyedError
import z9_passwords_store as store


def _require_user(req: Any) -> str:
    """Resolve the authenticated Z9 account username (never an empty string for vault operations)."""
    user = req.actor()
    if not user or user in ("anonymous", "guest"):
        raise KeyedError("pwErrAccount", "Sign in with a Z9 account to use the password manager.")
    return str(user)


def _send_err(req: Any, exc: Exception) -> None:
    if isinstance(exc, KeyedError):
        status = 403 if exc.key in ("pwErrNoShareRight", "pwErrNoWriteRight", "pwErrNoReadRight", "pwErrPasswordsOnly") else 400
        if exc.key in ("pwErrFolderNotFound", "pwErrItemNotFound", "pwErrShareGone", "pwErrCertNotFound", "pwErrTokenNotFound"):
            status = 404
        if exc.key == "pwErrBadScriptToken":
            status = 401
        req.send(status, exc.refusal())
    elif isinstance(exc, ValueError):
        req.send(400, {"ok": False, "error": str(exc)})
    else:
        req.service("log")(f"Password manager error: {exc}")
        req.send(500, {"ok": False, "error": "Internal error"})


def _route_status(req: Any) -> None:
    try:
        user = _require_user(req)
        uk = user.strip().lower()
        doc = store.load_doc(req.data_dir)
        k = doc["keys"].get(uk)
        personal = next((f for f in doc["folders"] if f.get("kind") == "personal" and str(f.get("owner") or "").strip().lower() == uk), None)
        pw_only = store.is_passwords_only(req.settings(), user)
        if not k:
            req.send(200, {"ok": True, "initialized": False, "username": user, "passwordsOnly": pw_only})
            return
        req.send(200, {
            "ok": True,
            "initialized": True,
            "username": user,
            "passwordsOnly": pw_only,
            "publicKeyJwk": k.get("publicKeyJwk"),
            "encPrivateKey": k.get("encPrivateKey"),
            "encPersonalKey": k.get("encPersonalKey"),
            "kdfIterations": int(k.get("kdfIterations") or 600_000),
            "hasRecoveryKey": bool(k.get("recoveryEncPrivateKey")),
            "recoveryEncPrivateKey": k.get("recoveryEncPrivateKey"),
            "recoveryEncPersonalKey": k.get("recoveryEncPersonalKey"),
            "personalFolderId": personal["id"] if personal else "",
        })
    except Exception as exc:
        _send_err(req, exc)


def _route_setup(req: Any) -> None:
    try:
        user = _require_user(req)
        res = store.setup_user_keys(req.data_dir, user, req.body())
        req.send(200, {"ok": True, "personalFolderId": res["personalFolderId"]})
    except Exception as exc:
        _send_err(req, exc)


def _route_recover(req: Any) -> None:
    try:
        user = _require_user(req)
        store.recover_user_keys(req.data_dir, user, req.body())
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_directory(req: Any) -> None:
    try:
        _require_user(req)
        doc = store.load_doc(req.data_dir)
        users, groups = store.directory_snapshot(req.settings())
        out_users = []
        for u in users:
            k = doc["keys"].get(u["key"])
            out_users.append({
                "id": u["id"],
                "username": u["username"],
                "displayName": u["displayName"],
                "groupIds": u["groupIds"],
                "hasVault": bool(k),
                "publicKeyJwk": k.get("publicKeyJwk") if k else None,
            })
        req.send(200, {"ok": True, "users": out_users, "groups": groups})
    except Exception as exc:
        _send_err(req, exc)


def _route_folders(req: Any) -> None:
    try:
        user = _require_user(req)
        saved = req.settings()
        gids = store.user_group_ids(saved, user)
        pw_only = store.is_passwords_only(saved, user)
        doc = store.load_doc(req.data_dir)
        dir_users, dir_groups = store.directory_snapshot(saved)
        group_map = {str(g["id"]): g for g in dir_groups}
        counts: dict[str, int] = {}
        for it in doc["items"]:
            counts[it.get("folderId", "")] = counts.get(it.get("folderId", ""), 0) + 1

        out = []
        for f in doc["folders"]:
            rights = store.effective_rights(f, user, gids, passwords_only=pw_only)
            if not rights:
                continue
            is_share_admin = "share" in rights
            row: dict[str, Any] = {
                "id": f["id"],
                "name": f["name"],
                "kind": f["kind"],
                "owner": f.get("owner", ""),
                "customerId": f.get("customerId", ""),
                "keyVersion": int(f.get("keyVersion") or 1),
                "myRights": rights,
                "wrappedKey": store.wrapped_key_for(f, user, gids),
                "itemCount": counts.get(f["id"], 0),
                "createdAt": f.get("createdAt", ""),
                "updatedAt": f.get("updatedAt", ""),
            }
            if is_share_admin and f.get("kind") == "shared":
                grants = f.get("grants") or {"users": {}, "groups": {}}
                missing: list[str] = []
                for gid_str, gg in (grants.get("groups") or {}).items():
                    grp = group_map.get(gid_str)
                    if not grp:
                        continue
                    mk = gg.get("memberKeys") or {}
                    for mu in grp["memberUsernames"]:
                        muk = mu.strip().lower()
                        if muk in doc["keys"] and muk not in mk and muk not in (grants.get("users") or {}):
                            if mu not in missing:
                                missing.append(mu)
                row["grants"] = {
                    "users": {k: {"username": v.get("username", k), "rights": v.get("rights", [])} for k, v in (grants.get("users") or {}).items()},
                    "groups": {k: {"groupName": v.get("groupName", ""), "rights": v.get("rights", []), "keyCount": len(v.get("memberKeys") or {})} for k, v in (grants.get("groups") or {}).items()},
                }
                row["missingGroupMembers"] = missing
            out.append(row)
        req.send(200, {"ok": True, "folders": out, "username": user, "isPersonalOnly": not dir_users})
    except Exception as exc:
        _send_err(req, exc)


def _route_folder_save(req: Any) -> None:
    try:
        user = _require_user(req)
        if store.is_passwords_only(req.settings(), user):
            raise KeyedError("pwErrPasswordsOnly", "Password-only accounts cannot change entries or create tokens.")
        folder = store.save_folder(req.data_dir, req.settings(), user, req.body())
        req.send(200, {"ok": True, "folder": {"id": folder["id"], "name": folder["name"], "kind": folder["kind"], "keyVersion": folder["keyVersion"]}})
    except Exception as exc:
        _send_err(req, exc)


def _route_folder_grants(req: Any) -> None:
    try:
        user = _require_user(req)
        folder = store.update_folder_grants(req.data_dir, req.settings(), user, req.body())
        req.send(200, {"ok": True, "folderId": folder["id"], "keyVersion": folder["keyVersion"]})
    except Exception as exc:
        _send_err(req, exc)


def _route_folder_delete(req: Any) -> None:
    try:
        user = _require_user(req)
        fid = str(req.body().get("folderId") or "").strip()
        store.delete_folder(req.data_dir, req.settings(), user, fid)
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_items(req: Any) -> None:
    try:
        user = _require_user(req)
        gids = store.user_group_ids(req.settings(), user)
        fid = req.query("folderId", "").strip()
        cmdb_id = req.query("cmdbItemId", "").strip()
        doc = store.load_doc(req.data_dir)
        allowed: dict[str, list[str]] = {}
        for f in doc["folders"]:
            r = store.effective_rights(f, user, gids)
            if r:
                allowed[f["id"]] = r
        if fid and fid not in allowed:
            raise KeyedError("pwErrNoReadRight", "You do not have permission to open this folder.")
        out = []
        for it in doc["items"]:
            if fid and it.get("folderId") != fid:
                continue
            if cmdb_id and it.get("cmdbItemId") != cmdb_id:
                continue
            if it.get("folderId") not in allowed:
                continue
            out.append({**it, "myRights": allowed[it["folderId"]]})
        req.send(200, {"ok": True, "items": out})
    except Exception as exc:
        _send_err(req, exc)


def _route_item_save(req: Any) -> None:
    try:
        user = _require_user(req)
        if store.is_passwords_only(req.settings(), user):
            raise KeyedError("pwErrPasswordsOnly", "Password-only accounts cannot change entries or create tokens.")
        item = store.save_item(req.data_dir, req.settings(), user, req.body())
        req.send(200, {"ok": True, "item": item})
    except Exception as exc:
        _send_err(req, exc)


def _route_item_delete(req: Any) -> None:
    try:
        user = _require_user(req)
        if store.is_passwords_only(req.settings(), user):
            raise KeyedError("pwErrPasswordsOnly", "Password-only accounts cannot change entries or create tokens.")
        iid = str(req.body().get("id") or "").strip()
        store.delete_item(req.data_dir, req.settings(), user, iid)
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_item_history(req: Any) -> None:
    try:
        user = _require_user(req)
        gids = store.user_group_ids(req.settings(), user)
        iid = req.query("itemId", "").strip()
        doc = store.load_doc(req.data_dir)
        item = next((x for x in doc["items"] if x.get("id") == iid), None)
        if not item:
            raise KeyedError("pwErrItemNotFound", "Entry not found.")
        folder = next((f for f in doc["folders"] if f.get("id") == item.get("folderId")), None)
        if not folder or "read" not in store.effective_rights(folder, user, gids):
            raise KeyedError("pwErrNoReadRight", "You do not have permission to view history for this entry.")
        hist = [h for h in doc["history"] if h.get("itemId") == iid]
        req.send(200, {"ok": True, "history": hist})
    except Exception as exc:
        _send_err(req, exc)


def _route_item_access(req: Any) -> None:
    try:
        user = _require_user(req)
        body = req.body()
        store.log_item_access(req.data_dir, req.settings(), user, str(body.get("id") or "").strip(), str(body.get("action") or "open"))
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_audit(req: Any) -> None:
    try:
        user = _require_user(req)
        uk = user.strip().lower()
        gids = store.user_group_ids(req.settings(), user)
        doc = store.load_doc(req.data_dir)
        is_adm = req.is_admin()
        managed = {f["id"] for f in doc["folders"] if "share" in store.effective_rights(f, user, gids)}
        rows = [
            e for e in doc["audit"]
            if is_adm or e.get("folderId") in managed or str(e.get("actor") or "").strip().lower() == uk
        ][:200]
        req.send(200, {"ok": True, "entries": rows})
    except Exception as exc:
        _send_err(req, exc)


def _route_shares_list(req: Any) -> None:
    try:
        user = _require_user(req)
        uk = user.strip().lower()
        doc = store.load_doc(req.data_dir)
        is_adm = req.is_admin()
        out = []
        for s in doc["shares"]:
            if not is_adm and str(s.get("createdBy") or "").strip().lower() != uk:
                continue
            expired = store._is_expired(str(s.get("expiresAt") or ""))
            exhausted = int(s.get("views") or 0) >= int(s.get("maxViews") or 1)
            out.append({
                "id": s["id"],
                "createdBy": s.get("createdBy", ""),
                "createdAt": s.get("createdAt", ""),
                "expiresAt": s.get("expiresAt", ""),
                "maxViews": int(s.get("maxViews") or 1),
                "views": int(s.get("views") or 0),
                "note": s.get("note", ""),
                "revoked": bool(s.get("revoked")),
                "expired": expired,
                "active": not s.get("revoked") and not expired and not exhausted and bool(s.get("ciphertext")),
                "accessLog": (s.get("accessLog") or [])[-10:],
            })
        req.send(200, {"ok": True, "shares": out})
    except Exception as exc:
        _send_err(req, exc)


def _route_share_create(req: Any) -> None:
    try:
        user = _require_user(req)
        b = req.body()
        rec = store.create_share(
            req.data_dir,
            user,
            str(b.get("ciphertext") or ""),
            str(b.get("iv") or ""),
            int(b.get("expiresInSec") or 86400),
            int(b.get("maxViews") or 1),
            str(b.get("note") or ""),
        )
        req.send(200, {"ok": True, "share": rec})
    except Exception as exc:
        _send_err(req, exc)


def _route_share_revoke(req: Any) -> None:
    try:
        user = _require_user(req)
        sid = str(req.body().get("id") or "").strip()
        store.revoke_share(req.data_dir, sid, user, req.is_admin())
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_share_meta(req: Any) -> None:
    try:
        sid = req.query("id", "").strip()
        req.send(200, store.share_meta(req.data_dir, sid))
    except Exception as exc:
        _send_err(req, exc)


def _route_share_claim(req: Any) -> None:
    try:
        sid = str(req.body().get("id") or "").strip()
        ip = req.http._client_key() if hasattr(req.http, "_client_key") else ""
        req.send(200, store.claim_share(req.data_dir, sid, ip))
    except Exception as exc:
        _send_err(req, exc)


def _route_certs(req: Any) -> None:
    try:
        user = _require_user(req)
        saved = req.settings()
        gids = store.user_group_ids(saved, user)
        fid = req.query("folderId", "").strip()
        cmdb_id = req.query("cmdbItemId", "").strip()
        match_q = req.query("match", "").strip()
        doc = store.load_doc(req.data_dir)
        allowed: dict[str, list[str]] = {}
        for f in doc["folders"]:
            r = store.effective_rights(f, user, gids)
            if r:
                allowed[f["id"]] = r
        if fid and fid not in allowed:
            raise KeyedError("pwErrNoReadRight", "You do not have permission to open this folder.")
        out = []
        for c in (doc.get("certs") or []):
            if fid and c.get("folderId") != fid:
                continue
            if cmdb_id and c.get("cmdbItemId") != cmdb_id:
                continue
            if c.get("folderId") not in allowed:
                continue
            out.append({**c, "myRights": allowed[c["folderId"]]})
        tokens = {x.strip() for x in match_q.split(",") if x.strip()} if match_q else None
        discovered = store.discovered_certs_for(req.topology(), saved, tokens) if (not cmdb_id or tokens) else []
        req.send(200, {"ok": True, "certs": out, "discovered": discovered})
    except Exception as exc:
        _send_err(req, exc)


def _route_cert_save(req: Any) -> None:
    try:
        user = _require_user(req)
        rec = store.save_cert(req.data_dir, req.settings(), user, req.body())
        req.send(200, {"ok": True, "cert": rec})
    except Exception as exc:
        _send_err(req, exc)


def _route_cert_delete(req: Any) -> None:
    try:
        user = _require_user(req)
        cid = str(req.body().get("id") or "").strip()
        store.delete_cert(req.data_dir, req.settings(), user, cid)
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_cert_access(req: Any) -> None:
    try:
        user = _require_user(req)
        b = req.body()
        store.log_cert_access(req.data_dir, req.settings(), user, str(b.get("id") or "").strip(), str(b.get("action") or "open"))
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_tokens_list(req: Any) -> None:
    try:
        user = _require_user(req)
        if store.is_passwords_only(req.settings(), user):
            req.send(200, {"ok": True, "tokens": []})
            return
        req.send(200, {"ok": True, "tokens": store.list_script_tokens(req.data_dir, user, req.is_admin())})
    except Exception as exc:
        _send_err(req, exc)


def _route_token_create(req: Any) -> None:
    try:
        user = _require_user(req)
        res = store.create_script_token(req.data_dir, req.settings(), user, req.body())
        req.send(200, {"ok": True, **res})
    except Exception as exc:
        _send_err(req, exc)


def _route_token_revoke(req: Any) -> None:
    try:
        user = _require_user(req)
        tid = str(req.body().get("id") or "").strip()
        store.revoke_script_token(req.data_dir, tid, user, req.is_admin())
        req.send(200, {"ok": True})
    except Exception as exc:
        _send_err(req, exc)


def _route_script_items(req: Any) -> None:
    try:
        auth = str(req.headers.get("Authorization") or "").strip()
        raw_tok = auth[7:].strip() if auth.lower().startswith("bearer ") else str(req.headers.get("X-Z9-Vault-Token") or "").strip()
        fid = req.query("folderId", "").strip()
        ip = req.http._client_key() if hasattr(req.http, "_client_key") else ""
        req.send(200, store.script_read_items(req.data_dir, raw_tok, fid, ip))
    except Exception as exc:
        _send_err(req, exc)


ROUTES = [
    ("GET",  "/api/passwords/status",         _route_status,        None),
    ("POST", "/api/passwords/setup",          _route_setup,         None),
    ("POST", "/api/passwords/recover",        _route_recover,       None),
    ("GET",  "/api/passwords/directory",      _route_directory,     None),
    ("GET",  "/api/passwords/folders",        _route_folders,       None),
    ("POST", "/api/passwords/folders/save",   _route_folder_save,   None),
    ("POST", "/api/passwords/folders/grants", _route_folder_grants, None),
    ("POST", "/api/passwords/folders/delete", _route_folder_delete, None),
    ("GET",  "/api/passwords/items",          _route_items,         None),
    ("POST", "/api/passwords/items/save",     _route_item_save,     None),
    ("POST", "/api/passwords/items/delete",   _route_item_delete,   None),
    ("GET",  "/api/passwords/items/history",  _route_item_history,  None),
    ("POST", "/api/passwords/items/access",   _route_item_access,   None),
    ("GET",  "/api/passwords/audit",          _route_audit,         None),
    ("GET",  "/api/passwords/shares",         _route_shares_list,   None),
    ("POST", "/api/passwords/shares/create",  _route_share_create,  None),
    ("POST", "/api/passwords/shares/revoke",  _route_share_revoke,  None),
    ("GET",  "/api/passwords/share/meta",     _route_share_meta,    None),
    ("POST", "/api/passwords/share/claim",    _route_share_claim,   None),
    ("GET",  "/api/passwords/certs",          _route_certs,         None),
    ("POST", "/api/passwords/certs/save",     _route_cert_save,     None),
    ("POST", "/api/passwords/certs/delete",   _route_cert_delete,   None),
    ("POST", "/api/passwords/certs/access",   _route_cert_access,   None),
    ("GET",  "/api/passwords/tokens",         _route_tokens_list,   None),
    ("POST", "/api/passwords/tokens/create",  _route_token_create,  None),
    ("POST", "/api/passwords/tokens/revoke",  _route_token_revoke,  None),
    ("GET",  "/api/passwords/script/items",   _route_script_items,  None),
]
