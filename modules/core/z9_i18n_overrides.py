"""Z9 Control Center: UI text overrides.

Admins can replace any UI string per language (a card in the Settings customization section). The overrides are kept in
settings.json under ``i18nOverrides`` as ``{lang: {key: text}}`` and applied by ``modules/core/z9-i18n.js``.
"""
from __future__ import annotations

from typing import Any

from z9_old_text_keys import with_new_keys

KEY_MAX = 120
TEXT_MAX = 1000
LANG_MAX = 12


def get_overrides(settings: dict[str, Any]) -> dict[str, dict[str, str]]:
    ov = settings.get("i18nOverrides")
    return {lang: with_new_keys(texts) for lang, texts in ov.items() if isinstance(texts, dict)} if isinstance(ov, dict) else {}


def apply_overrides(cur: dict[str, Any], body: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Changes cur["i18nOverrides"] as the body asks and returns the new overrides.

    ``all_overrides`` replaces every language; otherwise ``lang`` + ``overrides`` sets (or with an empty text removes)
    keys of one language, replacing it unless ``merge`` is set. Raises ValueError when lang is missing."""
    all_ov = get_overrides(cur)
    if isinstance(body.get("all_overrides"), dict):
        cleaned_all: dict[str, dict[str, str]] = {}
        for lcode, lmap in body["all_overrides"].items():
            lc = str(lcode or "").strip().lower()[:LANG_MAX]
            if lc and isinstance(lmap, dict):
                cleaned = {str(k)[:KEY_MAX]: str(v)[:TEXT_MAX] for k, v in with_new_keys(lmap).items() if str(k).strip() and str(v).strip()}
                if cleaned:
                    cleaned_all[lc] = cleaned
        all_ov = cleaned_all
    else:
        lc = str(body.get("lang") or "").strip().lower()[:LANG_MAX]
        if not lc:
            raise ValueError("Missing lang")
        lmap = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
        base_map = dict(all_ov.get(lc) or {}) if body.get("merge") else {}
        for k, v in with_new_keys(lmap).items():
            ks = str(k or "").strip()[:KEY_MAX]
            vs = str(v or "").strip()[:TEXT_MAX]
            if not ks:
                continue
            if vs:
                base_map[ks] = vs
            else:
                base_map.pop(ks, None)
        if base_map:
            all_ov[lc] = base_map
        else:
            all_ov.pop(lc, None)
    cur["i18nOverrides"] = all_ov
    return all_ov


def _route_get(req: Any) -> None:
    req.send(200, {"ok": True, "overrides": get_overrides(req.settings())})


def _route_save(req: Any) -> None:
    body = req.body()
    all_ov = req.update_settings(lambda cur: apply_overrides(cur, body))
    req.send(200, {"ok": True, "overrides": all_ov})


ROUTES = [
    ("GET",  "/api/v56/i18n-overrides", _route_get,  None),
    ("POST", "/api/v56/i18n-overrides", _route_save, None),
]
