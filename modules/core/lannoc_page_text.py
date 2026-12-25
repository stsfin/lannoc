"""Text of pages that stand by themselves (scorecard, boards, wallboard), in the language of whoever opens them."""
from __future__ import annotations

import html
import json
from typing import Any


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
        f"<script src='/modules/core/lannoc-i18n.js'{nonce_attr}></script><script src='/lang/lannoc-i18n-en.js'{nonce_attr}></script>"
        f"<script{nonce_attr}>(function(){{"
        "function apply(){var I=window.LanMapI18n;if(!I||!I.t)return;"
        "document.querySelectorAll('[data-i18n]').forEach(function(el){"
        "var s=String(I.t('ui.'+el.dataset.i18n,el.dataset.i18nFb)||el.dataset.i18nFb),p={};"
        "try{p=JSON.parse(el.dataset.i18nP||'{}')}catch(e){}"
        "s=s.replace(/\\{(\\w+)\\}/g,function(m,k){return Object.prototype.hasOwnProperty.call(p,k)?String(p[k]):m});"
        "el.textContent=s;});"
        "var tl=document.querySelector('h1');if(tl)document.title=tl.textContent;}"
        "var l='en';try{l=(localStorage.getItem('lanmap_lang_v1')||'en').toLowerCase()}catch(e){}"
        "if(!/^[a-z]{2}$/.test(l)||l==='en')return;"
        f"var s=document.createElement('script');s.src='/lang/lannoc-i18n-'+l+'.js';{('s.nonce=' + json.dumps(nonce) + ';') if nonce else ''}"
        "s.onload=function(){try{window.LanMapI18n.setLang&&window.LanMapI18n.setLang(l,{silent:true});document.documentElement.lang=l;apply()}catch(e){}};"
        "document.head.appendChild(s);})();</script>"
    )
