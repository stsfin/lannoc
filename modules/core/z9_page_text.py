"""Text of pages that stand by themselves (scorecard, boards, wallboard, status pages, portal), in the language of whoever opens them."""
from __future__ import annotations

import functools
import html
import json
import re
from pathlib import Path
from typing import Any

from z9_old_text_keys import new_key

_LANG_DIR = Path(__file__).resolve().parent.parent.parent / "lang"
_KV_RE = re.compile(r'^\s*("?)([A-Za-z0-9_.-]+)\1\s*:\s*("(?:[^"\\]|\\.)*")\s*,?\s*$', re.MULTILINE)


@functools.lru_cache(maxsize=1)
def supported_langs() -> frozenset[str]:
    if not _LANG_DIR.is_dir():
        return frozenset({"en"})
    return frozenset(
        p.stem.removeprefix("z9-i18n-").lower()
        for p in _LANG_DIR.glob("z9-i18n-*.js")
    ) or frozenset({"en"})


def lang_from_tag(tag: Any) -> str:
    """The language a browser or a phone names, as one of ours: "pt-BR" -> "pt-br", "zh-Hant-HK" -> "zh-tw", "de-AT" -> "de". "" when we do not have it."""
    parts = re.split(r"[-_]", str(tag or "").strip().lower())
    code = {"no": "nb", "nn": "nb", "tl": "fil", "in": "id"}.get(parts[0], parts[0])
    if code == "zh":
        code = "zh-tw" if {"hant", "tw", "hk", "mo"} & set(parts) and "hans" not in parts else "zh-cn"
    elif code == "pt" and "br" in parts:
        code = "pt-br"
    return code if code in supported_langs() else ""


def pick_lang(accept_language: str) -> str:
    """The first language of an HTTP Accept-Language header that we have, else English."""
    return next((code for part in str(accept_language or "").split(",") if (code := lang_from_tag(part.split(";")[0]))), "en")


def html_lang(lang: str) -> str:
    """The attributes of <html>: lang="ur" dir="rtl"."""
    return f'lang="{html.escape(lang, quote=True)}"' + (' dir="rtl"' if lang in ("ar", "ur") else "")


@functools.lru_cache(maxsize=60)
def load_ui_pack(lang: str) -> dict[str, str]:
    """Read key -> translated string pairs from lang/z9-i18n-<lang>.js (cached)."""
    code = str(lang or "en").strip().lower()
    if not re.fullmatch(r"[a-z]{2,3}(-[a-z]{2})?", code):
        code = "en"
    path = _LANG_DIR / f"z9-i18n-{code}.js"
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for _, k, raw_val in _KV_RE.findall(text):
        try:
            out[k] = json.loads(raw_val)
        except Exception:
            continue
    return out


def ui_text(lang: str, key: str, fallback: str) -> str:
    """Return the translated string for ``key`` in ``lang``, falling back to English then ``fallback``."""
    key = new_key(key)
    pack = load_ui_pack(lang)
    if key in pack and pack[key]:
        return pack[key]
    if lang != "en":
        en = load_ui_pack("en")
        if key in en and en[key]:
            return en[key]
    return fallback


def fmt_text(lang: str, key: str, fallback: str, **params: Any) -> str:
    """Return translated string for ``key`` in ``lang`` with ``{param}`` substitutions."""
    text = ui_text(lang, key, fallback)
    for k, v in params.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def resolve_report_lang(
    saved: dict[str, Any] | None = None,
    *,
    lang: str = "",
    accept_language: str = "",
    customer: dict[str, Any] | None = None,
    data_dir: Path | None = None,
    customer_id: str = "",
) -> str:
    """Resolve the output language for reports, alerts, post-mortems, and ticket notes.

    Precedence: explicit ``lang`` -> customer ``lang`` -> ``reports.lang`` -> ``uiPreferences.lang`` -> ``Accept-Language`` -> ``en``.
    """
    if hit := lang_from_tag(lang):
        return hit
    if isinstance(customer, dict):
        if hit := lang_from_tag(customer.get("lang") or customer.get("language")):
            return hit
    if data_dir is not None and customer_id:
        try:
            from z9_enterprise_store import _load_state
            st = _load_state(data_dir)
            cust = next((c for c in (st.get("customers") or []) if isinstance(c, dict) and str(c.get("id") or "") == str(customer_id)), None)
            if isinstance(cust, dict):
                if hit := lang_from_tag(cust.get("lang") or cust.get("language")):
                    return hit
        except Exception:
            pass
    if isinstance(saved, dict):
        rep = saved.get("reports")
        if isinstance(rep, dict) and (hit := lang_from_tag(rep.get("lang"))):
            return hit
        ui = saved.get("uiPreferences")
        if isinstance(ui, dict) and (hit := lang_from_tag(ui.get("lang"))):
            return hit
    if accept_language:
        return pick_lang(accept_language)
    return "en"


def tx(key: str, english: str, params: dict[str, Any] | None = None) -> str:
    """English text that names its key (ui.<key>, {name} params in data-i18n-p); language_script() swaps in the viewer's language."""
    text = english
    for k, v in (params or {}).items():
        text = text.replace("{" + k + "}", str(v))
    attrs = f" data-i18n='{html.escape(key, quote=True)}' data-i18n-fb='{html.escape(english, quote=True)}'"
    if params:
        attrs += f" data-i18n-p='{html.escape(json.dumps(params, ensure_ascii=False), quote=True)}'"
    return f"<span{attrs}>{html.escape(text)}</span>"


def language_script(nonce: str = "") -> str:
    """Goes before </body>. It uses the language packs of the console, so a new text needs no second translation."""
    nonce_attr = f" nonce='{html.escape(nonce, quote=True)}'" if nonce else ""
    return (
        f"<script src='/modules/core/z9-i18n.js'{nonce_attr}></script><script src='/lang/z9-i18n-en.js'{nonce_attr}></script>"
        f"<script{nonce_attr}>(function(){{"
        "function apply(){var I=window.Z9I18n;if(!I||!I.t)return;"
        "document.querySelectorAll('[data-i18n]').forEach(function(el){"
        "var s=String(I.t('ui.'+el.dataset.i18n,el.dataset.i18nFb)||el.dataset.i18nFb),p={};"
        "try{p=JSON.parse(el.dataset.i18nP||'{}')}catch(e){}"
        "s=s.replace(/\\{(\\w+)\\}/g,function(m,k){return Object.prototype.hasOwnProperty.call(p,k)?String(p[k]):m});"
        "el.textContent=s;});"
        "var tl=document.querySelector('h1');if(tl)document.title=tl.textContent;}"
        "var l='en';try{l=(localStorage.getItem('z9_lang_v1')||localStorage.getItem('lanmap_lang_v1')||'en').toLowerCase()}catch(e){}"
        "if(!/^[a-z]{2,3}(-[a-z]{2})?$/.test(l)||l==='en')return;"
        f"var s=document.createElement('script');s.src='/lang/z9-i18n-'+l+'.js';{('s.nonce=' + json.dumps(nonce) + ';') if nonce else ''}"
        "s.onload=function(){try{window.Z9I18n.setLang&&window.Z9I18n.setLang(l,{silent:true});document.documentElement.lang=l;apply()}catch(e){}};"
        "document.head.appendChild(s);})();</script>"
    )
