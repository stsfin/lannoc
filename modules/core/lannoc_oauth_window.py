"""The small window that a provider's sign-in page (Google, Microsoft) sends the browser back to."""
from __future__ import annotations

import json
from html import escape
from typing import Any


def send_sign_in_page(req: Any, kind: str, title: str, refusal: dict[str, Any] | None = None, status: int = 200) -> None:
    """Hands the result to the Settings page as "lanmap-<kind>-oauth-ok" or "-fail", which says it in the user's language,
    and closes. Its own English text only stays when that page is gone."""
    msg = {"type": f"lanmap-{kind}-oauth-ok"} if refusal is None else {**refusal, "type": f"lanmap-{kind}-oauth-fail"}
    text = "You can close this window." if refusal is None else str(refusal["error"])[:500]
    page = (
        "<!doctype html><html><body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:24px'>"
        f"<h3>{escape(title)}</h3><p>{escape(text)}</p><button onclick='window.close()'>Close</button>"
        "<script>try{if(window.opener){window.opener.postMessage(" + json.dumps(msg).replace("<", "\\u003c")
        + ",location.origin);setTimeout(()=>window.close(),800);}}catch(e){}</script></body></html>"
    )
    req.send_bytes(status, "text/html; charset=utf-8", page.encode("utf-8"))
