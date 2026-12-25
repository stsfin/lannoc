"""Notes on the map (/api/v29/annotations)."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import list_full, write_json as _write_json

_ann_lock = threading.RLock()
MAX_NOTES = 100


def _ann_file(data_dir: Path) -> Path:
    return data_dir / "annotations.json"


def load_annotations(data_dir: Path) -> list[dict[str, Any]]:
    with _ann_lock:
        fp = _ann_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list):
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return []


def save_annotations(data_dir: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, it in enumerate(items if isinstance(items, list) else []):
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:240]
        if not text:
            continue
        try:
            x, y = (100 if it.get(k) in (None, "") else int(round(float(it[k]))) for k in ("x", "y"))
        except (TypeError, ValueError, OverflowError):
            x, y = 100, 100
        kind = str(it.get("kind") or "note").lower()
        if kind not in ("note", "jack", "warning"):
            kind = "note"
        clean.append({
            "id": str(it.get("id") or f"ann-{int(time.time() * 1000)}-{idx}")[:48],
            "x": x,
            "y": y,
            "text": text,
            "kind": kind,
            "color": str(it.get("color") or "#f59e0b")[:24],
        })
    if len(clean) > MAX_NOTES:
        raise list_full(MAX_NOTES)
    with _ann_lock:
        _write_json(_ann_file(data_dir), clean)
    return clean


def change_annotation(data_dir: Path, put: Any = None, remove: Any = None) -> list[dict[str, Any]]:
    """Adds, changes or removes one note. The others stay as they are, also those somebody else just added."""
    gone = str((put or {}).get("id") if isinstance(put, dict) else remove or "")
    with _ann_lock:
        rows = load_annotations(data_dir)
        at = next((i for i, a in enumerate(rows) if gone and a.get("id") == gone), len(rows))
        rows[at:at + 1] = [put] if isinstance(put, dict) else []
        return save_annotations(data_dir, rows)


def _route_annotations_get(req: Any) -> None:
    req.send(200, {"ok": True, "annotations": load_annotations(req.data_dir)})


def _route_annotations_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    if "put" in body or "remove" in body:
        rows = change_annotation(req.data_dir, body.get("put"), body.get("remove"))
    else:
        rows = save_annotations(req.data_dir, body.get("annotations") or [])
    req.send(200, {"ok": True, "annotations": rows})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v29/annotations",  _route_annotations_get,   None),
    ("POST", "/api/v29/annotations",  _route_annotations_post,  None),
]
