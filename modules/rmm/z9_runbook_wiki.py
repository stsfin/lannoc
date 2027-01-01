"""Knowledge base (formerly runbook wiki): articles with categories, pictures and an optional encrypted secret, in two repositories.
"internal" is for technicians, "public" for customers in their portal. A draft stays with the technicians in both."""
from __future__ import annotations

import base64
import html
import re
import secrets
import threading
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, append_audit, list_full, now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from z9_article_format import from_file, to_html
from z9_secret_box import decrypt_text, encrypt_text
from z9_ticket_format import shape

_LOCK = threading.Lock()
MAX_ARTICLES = 1000
MAX_TEXT = 100_000
MAX_IMAGES_PER_ARTICLE = 8
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MiB
_SECRET_PURPOSE = "runbook-secret-v1"
_IMG_ID_RE = re.compile(r"^kbi_[0-9a-f]{8,16}$")
_IMG_TAG = re.compile(r'<img (?:data-pic="([^"]*)")?[^>]*>')
_EXT_BY_MIME = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


def _wiki_path(data_dir: Path) -> Path:
    return data_dir / "runbook_wiki.json"


def _images_dir(data_dir: Path) -> Path:
    return data_dir / "wiki_images"


def _gone() -> KeyedError:
    return KeyedError("epErrGone", "This is no longer in the list.")


def _place(r: dict[str, Any]) -> tuple[str, bool]:
    """(repository, whether it is a draft). Only what says "public" is public. Articles saved before the repositories have a "visibility"."""
    if "repo" not in r:
        return "public" if r.get("visibility") == "customer" else "internal", r.get("visibility") == "draft"
    return "public" if r["repo"] == "public" else "internal", bool(r.get("draft"))


def _for_customer(r: dict[str, Any], customer_id: str) -> bool:
    return _place(r) == ("public", False) and str(r.get("customer_id") or "").strip() in ("", customer_id)


def _detect_image_mime(raw: bytes) -> str:
    if len(raw) >= 8 and raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(raw) >= 3 and raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(raw) >= 6 and raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _safe_images(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        iid = str(item.get("id") or "").strip()
        mime = str(item.get("mime") or "").strip().lower()
        if not _IMG_ID_RE.match(iid) or mime not in _EXT_BY_MIME:
            continue
        out.append({
            "id": iid,
            "name": str(item.get("name") or f"{iid}.{_EXT_BY_MIME[mime]}")[:120],
            "mime": mime,
            "size": int(item.get("size") or 0),
        })
    return out[:MAX_IMAGES_PER_ARTICLE]


def _images_in(source: Any) -> set[str]:
    return {m[1] for m in _IMG_TAG.finditer(str(source or "")) if m[1]}


def shown(a: dict[str, Any], address: Callable[[str], str]) -> dict[str, Any]:
    """The article with its text as HTML, ready to be shown. address: where the page finds a picture. Pictures that stand in the text are marked:
    the others belong below it."""
    own, seen = {im["id"] for im in a["images"]}, set()

    def put(m: re.Match[str]) -> str:
        if m[1] not in own:
            return ""
        seen.add(m[1])
        return m[0].replace("<img ", f'<img src="{html.escape(address(m[1]))}" ', 1)
    text = _IMG_TAG.sub(put, a["body_html"]) if a.get("body_html") else to_html(a.get("body_md"))
    return {**a, "body_html": text, "images": [{**im, "in_text": im["id"] in seen} for im in a["images"]]}


def shown_here(a: dict[str, Any]) -> dict[str, Any]:
    """For the technicians, in the pages of Z9."""
    return shown(a, lambda im: f"/api/v60/wiki/image/{a['id']}/{im}")


def _text_with_pictures(source: Any, images: list[dict[str, Any]], before: set[str]) -> tuple[str, str, list[dict[str, Any]], dict[str, bytes]]:
    """What the editor sent: as safe HTML, as plain text, the pictures the article has then, and the new ones of them by file name."""
    added: list[dict[str, Any]] = []
    files: dict[str, bytes] = {}

    def keep(raw: bytes) -> str:
        mime = _detect_image_mime(raw)
        if not mime:
            raise KeyedError("kbErrImageType", "Only PNG, JPEG, WebP, and GIF images are supported.")
        if len(raw) > MAX_IMAGE_BYTES:
            raise KeyedError("kbErrImageTooLarge", "Image must be 2 MB or smaller.")
        iid = "kbi_" + secrets.token_hex(6)
        name = f"{iid}.{_EXT_BY_MIME[mime]}"
        added.append({"id": iid, "name": name, "mime": mime, "size": len(raw)})
        files[name] = raw
        return f'data-pic="{iid}"'
    text = shape(source, keep=keep, most=MAX_TEXT)
    known = {im["id"] for im in images + added}
    body = _IMG_TAG.sub(lambda m: m[0] if m[1] in known else "", text.html)
    gone = before - _images_in(body)  # somebody took them out of the text
    images = [im for im in images if im["id"] not in gone] + added
    if len(images) > MAX_IMAGES_PER_ARTICLE:
        raise KeyedError("kbErrImageLimit", f"At most {MAX_IMAGES_PER_ARTICLE} pictures per article.")
    return body, text.text, images, files


def _delete_image_files(data_dir: Path, images: list[dict[str, Any]]) -> None:
    root = _images_dir(data_dir)
    for img in images:
        ext = _EXT_BY_MIME.get(str(img.get("mime") or ""), "")
        iid = str(img.get("id") or "")
        if ext and _IMG_ID_RE.match(iid):
            (root / f"{iid}.{ext}").unlink(missing_ok=True)


def _article_public_for_tech(r: dict[str, Any]) -> dict[str, Any]:
    safe = dict(r)
    safe["category"] = str(r.get("category") or "").strip()
    safe.pop("visibility", None)
    safe["repo"], safe["draft"] = _place(r)
    safe["images"] = _safe_images(r.get("images"))
    if safe.get("secret_snippet"):
        safe["has_secret_snippet"] = True
        safe["secret_snippet"] = "••••••••"
    else:
        safe["has_secret_snippet"] = False
        safe["secret_snippet"] = ""
    return safe


def list_runbook_wiki(
    data_dir: Path,
    query: str = "",
    customer_id: str = "",
    device_id: str = "",
    category: str = "",
    repo: str = "",
) -> dict[str, Any]:
    rows = _read_json(_wiki_path(data_dir), [])
    q = str(query or "").strip().lower()
    cat_f = str(category or "").strip().lower()
    repo_f = str(repo or "").strip().lower()
    out = []
    cats: set[str] = set()
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        cat = str(r.get("category") or "").strip()
        if cat:
            cats.add(cat)
        if customer_id and str(r.get("customer_id") or "") != customer_id:
            continue
        if device_id and str(r.get("device_id") or "") != device_id:
            continue
        if cat_f and cat.lower() != cat_f:
            continue
        if repo_f and _place(r)[0] != repo_f:
            continue
        if q and q not in (
            str(r.get("title") or "") + " " + cat + " " + str(r.get("body_md") or "") + " " + " ".join(r.get("tags") or [])
        ).lower():
            continue
        out.append(_article_public_for_tech(r))
    return {"ok": True, "articles": list(reversed(out)), "categories": sorted(cats, key=str.lower)}


def list_customer_kb(data_dir: Path, customer_id: str) -> list[dict[str, Any]]:
    """The public articles for one customer and those for all. Never includes secrets or drafts."""
    cid = str(customer_id or "").strip()
    if not cid:
        return []
    rows = _read_json(_wiki_path(data_dir), [])
    out: list[dict[str, Any]] = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        if not _for_customer(r, cid):
            continue
        # Explicit allowlist: secret_snippet / has_secret_snippet / updated_by / device_id NEVER leave this boundary.
        out.append({
            "id": str(r.get("id") or ""),
            "title": str(r.get("title") or ""),
            "category": str(r.get("category") or "").strip(),
            "body_md": str(r.get("body_md") or ""),
            "body_html": str(r.get("body_html") or ""),
            "tags": [str(x).strip() for x in (r.get("tags") or []) if str(x).strip()][:12],
            "images": _safe_images(r.get("images")),
            "customer_id": str(r.get("customer_id") or "").strip(),
            "updated_at": str(r.get("updated_at") or ""),
        })
    return list(reversed(out))


def save_runbook_wiki(data_dir: Path, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    """The text comes from the editor as "body_html" or from a program as Markdown in "body_md". With the first, body_md is the same text
    without formatting: the search and the AI read it."""
    title = str(payload.get("title") or "").strip()[:200]
    if not title:
        return {"ok": False, "error": "Runbook title is required", "error_key": "runbookWikiErrTitle"}
    given = str(payload.get("id") or "").strip()
    aid = given or "kb_" + secrets.token_hex(4)
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows = [r for r in rows if isinstance(r, dict)]
        at = next((i for i, r in enumerate(rows) if r.get("id") == aid), None)
        if given and at is None:
            raise _gone()
        if at is None and len(rows) >= MAX_ARTICLES:
            raise list_full(MAX_ARTICLES)
        prev = rows[at] if at is not None else {}
        # An edit that leaves a field out keeps it.
        val = {
            k: payload[k] if k in payload else prev.get(k)
            for k in ("body_md", "body_html", "customer_id", "device_id", "tags", "secret_snippet", "category")
        }
        repo, draft = _place({**dict(zip(("repo", "draft"), _place(prev))), **{k: payload[k] for k in ("repo", "draft") if k in payload}})
        tags_raw = val["tags"] or []
        if isinstance(tags_raw, str):
            tags_raw = tags_raw.split(",")
        sec = str(val["secret_snippet"] or "")
        if sec == "••••••••":
            sec = str(prev.get("secret_snippet") or "")
        elif sec:
            sec = encrypt_text(data_dir, sec, purpose=_SECRET_PURPOSE)
        images, files = _safe_images(prev.get("images")), {}
        before = images
        if "body_html" in payload:
            val["body_html"], val["body_md"], images, files = _text_with_pictures(payload["body_html"], images, _images_in(prev.get("body_html")))
        elif "body_md" in payload:
            val["body_html"] = ""
        rec = {
            "id": aid,
            "title": title,
            "category": str(val["category"] or "").strip()[:60],
            "repo": repo,
            "draft": draft,
            "body_md": str(val["body_md"] or "")[:MAX_TEXT],
            "body_html": str(val["body_html"] or ""),
            "customer_id": str(val["customer_id"] or "").strip(),
            "device_id": str(val["device_id"] or "").strip(),
            "tags": [str(x).strip() for x in tags_raw if str(x).strip()][:12],
            "images": images,
            "secret_snippet": sec,
            "updated_by": actor,
            "updated_at": _now_iso(),
        }
        if at is None:
            rows.append(rec)
        else:
            rows[at] = rec
        for name, raw in files.items():
            _images_dir(data_dir).mkdir(parents=True, exist_ok=True)
            (_images_dir(data_dir) / name).write_bytes(raw)
        _write_json(_wiki_path(data_dir), rows)
        _delete_image_files(data_dir, [im for im in before if im not in images])
    return {"ok": True, "article": _article_public_for_tech(rec)}


def upload_kb_image(data_dir: Path, article_id: str, filename: str, data_b64: str, actor: str = "admin") -> dict[str, Any]:
    aid = str(article_id or "").strip()
    b64 = str(data_b64 or "").strip()
    if "," in b64 and b64.lower().startswith("data:"):
        b64 = b64.split(",", 1)[1]
    if not b64:
        return {"ok": False, "error": "Image data is required.", "error_key": "kbErrImageEmpty"}
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return {"ok": False, "error": "Invalid image data.", "error_key": "kbErrImageInvalid"}
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        return {"ok": False, "error": "Image must be 2 MB or smaller.", "error_key": "kbErrImageTooLarge"}
    mime = _detect_image_mime(raw)
    if not mime:
        return {"ok": False, "error": "Only PNG, JPEG, WebP, and GIF images are supported.", "error_key": "kbErrImageType"}
    ext = _EXT_BY_MIME[mime]
    iid = "kbi_" + secrets.token_hex(6)
    safe_name = re.sub(r"[^A-Za-z0-9._ -]+", "_", str(filename or f"{iid}.{ext}").strip())[:120] or f"{iid}.{ext}"
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
        at = next((i for i, r in enumerate(rows) if r.get("id") == aid), None)
        if at is None:
            raise _gone()
        imgs = _safe_images(rows[at].get("images"))
        if len(imgs) >= MAX_IMAGES_PER_ARTICLE:
            return {"ok": False, "error": f"At most {MAX_IMAGES_PER_ARTICLE} pictures per article.", "error_key": "kbErrImageLimit"}
        root = _images_dir(data_dir)
        root.mkdir(parents=True, exist_ok=True)
        (root / f"{iid}.{ext}").write_bytes(raw)
        meta = {"id": iid, "name": safe_name, "mime": mime, "size": len(raw)}
        imgs.append(meta)
        rows[at]["images"] = imgs
        rows[at]["updated_by"] = actor
        rows[at]["updated_at"] = _now_iso()
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True, "image": meta, "article": _article_public_for_tech(rows[at])}


def delete_kb_image(data_dir: Path, article_id: str, image_id: str, actor: str = "admin") -> dict[str, Any]:
    aid = str(article_id or "").strip()
    iid = str(image_id or "").strip()
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
        at = next((i for i, r in enumerate(rows) if r.get("id") == aid), None)
        if at is None:
            raise _gone()
        imgs = _safe_images(rows[at].get("images"))
        drop = [img for img in imgs if img.get("id") == iid]
        if not drop:
            raise _gone()
        _delete_image_files(data_dir, drop)
        rows[at]["images"] = [img for img in imgs if img.get("id") != iid]
        rows[at]["updated_by"] = actor
        rows[at]["updated_at"] = _now_iso()
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True, "article": _article_public_for_tech(rows[at])}


def get_kb_image_file(
    data_dir: Path,
    article_id: str,
    image_id: str,
    *,
    customer_id: str | None = None,
) -> tuple[str, bytes] | None:
    """Return (mime, bytes) for an attached KB image. With a customer_id only what that customer may read."""
    aid = str(article_id or "").strip()
    iid = str(image_id or "").strip()
    if not _IMG_ID_RE.match(iid):
        return None
    rows = _read_json(_wiki_path(data_dir), [])
    rec = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") == aid), None)
    if rec is None:
        return None
    if customer_id is not None and not _for_customer(rec, customer_id):
        return None
    meta = next((img for img in _safe_images(rec.get("images")) if img.get("id") == iid), None)
    if meta is None:
        return None
    ext = _EXT_BY_MIME.get(meta["mime"], "")
    root = _images_dir(data_dir).resolve()
    target = (root / f"{iid}.{ext}").resolve()
    if not target.is_relative_to(root) or not target.is_file():
        return None
    return meta["mime"], target.read_bytes()


def reveal_runbook_secret(data_dir: Path, article_id: str) -> dict[str, Any]:
    """Decrypt and return the stored secret snippet for a runbook article."""
    aid = str(article_id or "").strip()
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
        rec = next((r for r in rows if r.get("id") == aid), None)
    if rec is None:
        raise _gone()
    raw = str(rec.get("secret_snippet") or "")
    plain = decrypt_text(data_dir, raw, purpose=_SECRET_PURPOSE) if raw else ""
    return {"ok": True, "id": aid, "secret_snippet": plain}


def delete_runbook_wiki(data_dir: Path, article_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict)]
        victim = next((r for r in rows if r.get("id") == article_id), None)
        if victim is None:
            raise _gone()
        _delete_image_files(data_dir, _safe_images(victim.get("images")))
        kept = [r for r in rows if r.get("id") != article_id]
        _write_json(_wiki_path(data_dir), kept)
    return {"ok": True}


def _route_list(req: Any) -> None:
    from z9_rmm_agent import rmm_group_customer_scope
    res = list_runbook_wiki(
        req.data_dir,
        query=req.query("q"),
        customer_id=req.query("customer_id"),
        device_id=req.query("device_id"),
        category=req.query("category"),
        repo=req.query("repo"),
    )
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    if scope is not None:  # a role limited to some customers: theirs, and the articles for everyone
        res["articles"] = [a for a in res["articles"] if not a.get("customer_id") or a["customer_id"] in scope]
        res["categories"] = sorted({a["category"] for a in res["articles"] if a["category"]}, key=str.lower)
    res["articles"] = [shown_here(a) for a in res["articles"]]
    req.send(200, res)


def _may_change(req: Any, body: dict[str, Any], saving: bool = False) -> bool:
    """A role limited to some customers changes only their runbooks. Those for everyone it can read, not change. Answers 403."""
    from z9_rmm_agent import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    if scope is None:
        return True
    aid = str(body.get("id") or body.get("article_id") or "").strip()
    owners = [str(a.get("customer_id") or "") for a in list_runbook_wiki(req.data_dir)["articles"] if aid and a.get("id") == aid]
    if saving and ("customer_id" in body or not owners):
        owners.append(str(body.get("customer_id") or "").strip())
    if all(o in scope for o in owners):
        return True
    req.send(403, KeyedError("epErrScope", "Your role may not manage this customer's endpoints.").refusal())
    return False


def _route_save(req: Any) -> None:
    body = req.body()
    if _may_change(req, body, saving=True):
        req.send_result(save_runbook_wiki(req.data_dir, body, actor=req.actor()))


def _may_read(req: Any, article_id: str) -> bool:
    from z9_rmm_agent import rmm_group_customer_scope
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    if scope is None:
        return True
    rows = _read_json(_wiki_path(req.data_dir), [])
    rec = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") == article_id), None)
    if rec is None:
        return True  # let caller return 404 _gone()
    owner = str(rec.get("customer_id") or "").strip()
    if not owner or owner in scope:
        return True
    req.send(403, KeyedError("epErrScope", "Your role may not manage this customer's endpoints.").refusal())
    return False


def _route_reveal(req: Any) -> None:
    body = req.body()
    aid = str(body.get("id") or "").strip()
    if not _may_read(req, aid):
        return
    ok, step_up = req.require_step_up(body, "Confirm with your PIN or password, a passkey or single sign-on, and try again.", "commonStepUpNeeded")
    if not ok:
        return
    res = reveal_runbook_secret(req.data_dir, aid)
    append_audit(req.data_dir, "runbook_secret_shown", actor=req.actor(step_up), detail=aid)
    req.send_result(res)


def _route_delete(req: Any) -> None:
    body = req.body()
    if _may_change(req, body):
        req.send_result(delete_runbook_wiki(req.data_dir, str(body.get("id") or "")))


def _route_markdown(req: Any) -> None:
    """Markdown that somebody pastes into the editor of an article, as HTML."""
    text = str(req.body().get("text") or "")
    if len(text) > MAX_TEXT:
        raise KeyedError("psaErrValueLong", "This value is too long: the limit is {max} characters.", {"max": MAX_TEXT})
    req.send(200, {"ok": True, "html": from_file(text)})


def _route_image_upload(req: Any) -> None:
    body = req.body()
    if _may_change(req, body):
        req.send_result(upload_kb_image(
            req.data_dir,
            str(body.get("article_id") or body.get("id") or ""),
            str(body.get("name") or ""),
            str(body.get("data_b64") or ""),
            actor=req.actor(),
        ))


def _route_image_delete(req: Any) -> None:
    body = req.body()
    if _may_change(req, body):
        req.send_result(delete_kb_image(
            req.data_dir,
            str(body.get("article_id") or body.get("id") or ""),
            str(body.get("image_id") or ""),
            actor=req.actor(),
        ))


def _route_image_get(req: Any) -> None:
    parts = [p for p in req.path[len("/api/v60/wiki/image/"):].split("/") if p]
    if len(parts) != 2:
        req.send(404, {"ok": False, "error": "Image not found"})
        return
    aid, iid = parts
    if not _may_read(req, aid):
        return
    found = get_kb_image_file(req.data_dir, aid, iid)
    if not found:
        req.send(404, {"ok": False, "error": "Image not found"})
        return
    mime, raw = found
    req.http._send_bytes(200, mime, raw)


ROUTES = [
    ("GET",  "/api/v60/wiki",              _route_list,         "rmm"),
    ("POST", "/api/v60/wiki/save",         _route_save,         "rmm"),
    ("POST", "/api/v60/wiki/reveal",       _route_reveal,       "rmm"),
    ("POST", "/api/v60/wiki/delete",       _route_delete,       "rmm"),
    ("POST", "/api/v60/wiki/markdown",     _route_markdown,     "rmm"),
    ("POST", "/api/v60/wiki/image/upload", _route_image_upload, "rmm"),
    ("POST", "/api/v60/wiki/image/delete", _route_image_delete, "rmm"),
    ("GET",  "/api/v60/wiki/image/*",      _route_image_get,    "rmm"),
]
