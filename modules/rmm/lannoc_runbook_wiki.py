"""Runbook wiki: articles that can belong to a customer or a device."""
from __future__ import annotations

import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


def _wiki_path(data_dir: Path) -> Path:
    return data_dir / "runbook_wiki.json"


def list_runbook_wiki(data_dir: Path, query: str = "", customer_id: str = "", device_id: str = "") -> dict[str, Any]:
    rows = _read_json(_wiki_path(data_dir), [])
    q = str(query or "").strip().lower()
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        if customer_id and str(r.get("customer_id") or "") != customer_id:
            continue
        if device_id and str(r.get("device_id") or "") != device_id:
            continue
        if q and q not in (str(r.get("title") or "") + " " + str(r.get("body_md") or "") + " " + " ".join(r.get("tags") or [])).lower():
            continue
        safe = dict(r)
        if safe.get("secret_snippet"):
            safe["has_secret_snippet"] = True
            safe["secret_snippet"] = "••••••••"
        out.append(safe)
    return {"ok": True, "articles": list(reversed(out))}


def save_runbook_wiki(data_dir: Path, payload: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "Runbook title is required", "error_key": "v60ErrWikiTitle"}
    aid = str(payload.get("id") or ("kb_" + secrets.token_hex(4))).strip()
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        prev = next((r for r in rows if isinstance(r, dict) and r.get("id") == aid), {})
        # An edit that leaves a field out keeps it.
        val = {k: payload[k] if k in payload else prev.get(k) for k in ("body_md", "customer_id", "device_id", "tags", "secret_snippet")}
        tags_raw = val["tags"] or []
        if isinstance(tags_raw, str):
            tags_raw = tags_raw.split(",")
        sec = str(val["secret_snippet"] or "")
        if sec == "••••••••":
            sec = str(prev.get("secret_snippet") or "")
        rec = {
            "id": aid,
            "title": title,
            "body_md": str(val["body_md"] or ""),
            "customer_id": str(val["customer_id"] or "").strip(),
            "device_id": str(val["device_id"] or "").strip(),
            "tags": [str(x).strip() for x in tags_raw if str(x).strip()][:12],
            "secret_snippet": sec,
            "updated_by": actor,
            "updated_at": _now_iso(),
        }
        rows = [r for r in rows if isinstance(r, dict) and r.get("id") != aid]
        rows.append(rec)
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True, "article": {**rec, "secret_snippet": "••••••••" if sec else "", "has_secret_snippet": bool(sec)}}


def delete_runbook_wiki(data_dir: Path, article_id: str) -> dict[str, Any]:
    with _LOCK:
        rows = _read_json(_wiki_path(data_dir), [])
        rows = [r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") != article_id]
        _write_json(_wiki_path(data_dir), rows)
    return {"ok": True}


def _route_list(req: Any) -> None:
    from lannoc_rmm_agent import rmm_group_customer_scope
    res = list_runbook_wiki(req.data_dir, query=req.query("q"), customer_id=req.query("customer_id"), device_id=req.query("device_id"))
    scope = rmm_group_customer_scope(req.data_dir, req.group())
    if scope is not None:  # a role limited to some customers: theirs, and the runbooks for everyone
        res["articles"] = [a for a in res["articles"] if not a.get("customer_id") or a["customer_id"] in scope]
    req.send(200, res)


def _route_save(req: Any) -> None:
    req.send_result(save_runbook_wiki(req.data_dir, req.body(), actor=req.actor()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_runbook_wiki(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET", "/api/v60/wiki",        _route_list, "rmm"),
    ("POST", "/api/v60/wiki/save",   _route_save, "rmm"),
    ("POST", "/api/v60/wiki/delete", _route_delete, "rmm"),
]
