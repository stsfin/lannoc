"""The routes of the password manager (/api/passwords/*). What they do is in z9_passwords_store.py and the files named after it: vaults, folders,
items, certs, links and tokens. The module switch "passwords" turns all of it off; what is saved stays."""
from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from z9_common import KeyedError
import z9_passwords_certs as certs
import z9_passwords_folders as folders
import z9_passwords_items as items
import z9_passwords_links as links
import z9_passwords_store as store
import z9_passwords_tokens as tokens
import z9_passwords_vaults as vaults

_STATUS = {"pwErrBadScriptToken": 401, **dict.fromkeys(("pwErrAccount", "pwErrNoShareRight", "pwErrNoWriteRight", "pwErrNoReadRight", "pwErrPasswordsOnly", "pwErrLimited", "pwErrFolderAdmin"), 403),
           **dict.fromkeys(("pwErrFolderNotFound", "pwErrItemNotFound", "pwErrShareGone", "pwErrCertNotFound", "pwErrTokenNotFound"), 404),
           **dict.fromkeys(("pwErrChanged", "pwErrHaveVault"), 409)}


def _answers(run: Callable[[Any], dict[str, Any] | None]) -> Callable[[Any], None]:
    """Sends what the function gives, or why it refused."""
    @wraps(run)
    def route(req: Any) -> None:
        try:
            req.send(200, {"ok": True, **(run(req) or {})})
        except KeyedError as exc:
            if exc.key not in _STATUS:
                raise
            req.send(_STATUS[exc.key], exc.refusal())
    return route


@_answers
def _route_status(req: Any) -> dict[str, Any]:
    return vaults.status(req.data_dir, store.asking(req))


@_answers
def _route_setup(req: Any) -> dict[str, Any]:
    return vaults.set_up(req.data_dir, store.asking(req), req.body())


@_answers
def _route_new_master(req: Any) -> None:
    vaults.new_master(req.data_dir, store.asking(req), req.body())


@_answers
def _route_reset(req: Any) -> None:
    vaults.start_over(req.data_dir, store.asking(req))


@_answers
def _route_directory(req: Any) -> dict[str, Any]:
    return folders.people_for(req.data_dir, req.settings(), store.asking(req))


@_answers
def _route_creators(req: Any) -> dict[str, Any]:
    if not store.asking(req).admin:
        raise KeyedError("pwErrFolderAdmin", "Only administrators, and people they allow it, can make team folders.")
    return {"users": folders.creators(req.data_dir, req.settings())}


@_answers
def _route_creators_save(req: Any) -> None:
    folders.set_creators(req.data_dir, req.settings(), req.actor(), req.body().get("users"))


@_answers
def _route_folders(req: Any) -> dict[str, Any]:
    return {"folders": folders.folders_for(req.data_dir, req.settings(), store.asking(req))}


@_answers
def _route_folder_save(req: Any) -> dict[str, Any]:
    f = folders.save_folder(req.data_dir, store.asking(req), req.body())
    return {"folder": {k: f[k] for k in ("id", "name", "keyVersion")}}


@_answers
def _route_folder_access(req: Any) -> dict[str, Any]:
    return {"keyVersion": folders.set_access(req.data_dir, req.settings(), store.asking(req), req.body())["keyVersion"]}


@_answers
def _route_folder_keys(req: Any) -> None:
    folders.give_keys(req.data_dir, req.settings(), store.asking(req), req.body())


@_answers
def _route_folder_contents(req: Any) -> dict[str, Any]:
    return folders.contents(req.data_dir, store.asking(req), req.query("folderId"))


@_answers
def _route_folder_delete(req: Any) -> None:
    folders.delete_folder(req.data_dir, store.asking(req), str(req.body().get("folderId") or ""))


@_answers
def _route_items(req: Any) -> dict[str, Any]:
    return {"items": items.rows_for(store.load(req.data_dir), store.asking(req), "items", req.query("folderId"), req.query("cmdbItemId"))}


@_answers
def _route_item_save(req: Any) -> dict[str, Any]:
    return {"item": items.save_item(req.data_dir, store.asking(req), req.body())}


@_answers
def _route_item_import(req: Any) -> dict[str, Any]:
    return {"saved": items.import_items(req.data_dir, store.asking(req), req.body())}


@_answers
def _route_item_delete(req: Any) -> None:
    items.delete_item(req.data_dir, store.asking(req), req.body().get("id"))


@_answers
def _route_item_history(req: Any) -> dict[str, Any]:
    return {"history": items.old_versions(req.data_dir, store.asking(req), req.query("itemId"))}


@_answers
def _route_item_access(req: Any) -> None:
    body = req.body()
    items.note_access(req.data_dir, store.asking(req), "item", body.get("id"), body.get("action"))


@_answers
def _route_audit(req: Any) -> dict[str, Any]:
    return {"entries": items.log_for(req.data_dir, store.asking(req))}


@_answers
def _route_certs(req: Any) -> dict[str, Any]:
    who, item, names = store.asking(req), req.query("cmdbItemId"), {x.strip() for x in req.query("match").split(",") if x.strip()}
    seen = certs.seen_certs(req.topology(), req.settings(), names) if who.sees_map and (names or not item) else []
    return {"certs": items.rows_for(store.load(req.data_dir), who, "certs", req.query("folderId"), item), "seen": seen}


@_answers
def _route_cert_save(req: Any) -> dict[str, Any]:
    return {"cert": certs.save_cert(req.data_dir, store.asking(req), req.body())}


@_answers
def _route_cert_delete(req: Any) -> None:
    certs.delete_cert(req.data_dir, store.asking(req), req.body().get("id"))


@_answers
def _route_cert_access(req: Any) -> None:
    body = req.body()
    items.note_access(req.data_dir, store.asking(req), "cert", body.get("id"), body.get("action"))


@_answers
def _route_links(req: Any) -> dict[str, Any]:
    return {"shares": links.links_for(req.data_dir, store.asking(req))}


@_answers
def _route_link_create(req: Any) -> dict[str, Any]:
    return {"share": links.create_link(req.data_dir, store.asking(req), req.body())}


@_answers
def _route_link_revoke(req: Any) -> None:
    links.revoke_link(req.data_dir, store.asking(req), req.body().get("id"))


@_answers
def _route_link_look(req: Any) -> dict[str, Any]:
    return links.look_at_link(req.data_dir, req.query("id"))


@_answers
def _route_link_open(req: Any) -> dict[str, Any]:
    return links.open_link(req.data_dir, req.body().get("id"), str(req.http._client_key()))


@_answers
def _route_tokens(req: Any) -> dict[str, Any]:
    return {"tokens": tokens.tokens_for(req.data_dir, store.asking(req))}


@_answers
def _route_token_create(req: Any) -> dict[str, Any]:
    return tokens.create_token(req.data_dir, store.asking(req), req.body())


@_answers
def _route_token_revoke(req: Any) -> None:
    tokens.revoke_token(req.data_dir, store.asking(req), req.body().get("id"))


@_answers
def _route_script_items(req: Any) -> dict[str, Any]:
    head = str(req.headers.get("Authorization") or "").strip()
    return tokens.read_with_token(req.data_dir, req.settings(), head[7:].strip() if head.lower().startswith("bearer ") else "", req.query("folderId"), str(req.http._client_key()))


ROUTES = [(method, "/api/passwords/" + path, handler, "passwords") for method, path, handler in (
    ("GET", "status", _route_status), ("POST", "setup", _route_setup), ("POST", "master", _route_new_master), ("POST", "reset", _route_reset),
    ("GET", "directory", _route_directory),
    ("GET", "folders", _route_folders), ("POST", "folders/save", _route_folder_save), ("POST", "folders/access", _route_folder_access),
    ("POST", "folders/keys", _route_folder_keys), ("GET", "folders/contents", _route_folder_contents), ("POST", "folders/delete", _route_folder_delete),
    ("GET", "items", _route_items), ("POST", "items/save", _route_item_save), ("POST", "items/import", _route_item_import), ("POST", "items/delete", _route_item_delete),
    ("GET", "items/history", _route_item_history), ("POST", "items/access", _route_item_access),
    ("GET", "audit", _route_audit),
    ("GET", "certs", _route_certs), ("POST", "certs/save", _route_cert_save), ("POST", "certs/delete", _route_cert_delete), ("POST", "certs/access", _route_cert_access),
    ("GET", "shares", _route_links), ("POST", "shares/create", _route_link_create), ("POST", "shares/revoke", _route_link_revoke),
    ("GET", "share/meta", _route_link_look), ("POST", "share/claim", _route_link_open),
    ("GET", "tokens", _route_tokens), ("POST", "tokens/create", _route_token_create), ("POST", "tokens/revoke", _route_token_revoke),
    ("GET", "script/items", _route_script_items),
)] + [
    ("GET", "/api/passwords/creators", _route_creators, "passwords"),
    ("POST", "/api/passwords/creators", _route_creators_save, "passwords", "settings:write"),
]
