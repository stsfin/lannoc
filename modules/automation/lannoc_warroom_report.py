"""The post-mortem of a war room incident as a Markdown file, or as a page to print.

It is about the open incident, else the one that was resolved last, with the notes pinned while it was open. The war room
itself is in lannoc_plugins_warroom.py.
"""
from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from typing import Any

from lannoc_common import now_iso
from lannoc_plugins_warroom import get_warroom_state

_STYLE = ("body{font-family:system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 18px;color:#0f172a;line-height:1.55}"
          "h1{border-bottom:2px solid #2563eb;padding-bottom:8px}.meta{background:#f1f5f9;padding:12px 16px;border-radius:8px;margin:14px 0}"
          "footer{font-size:12px;color:#64748b}@media print{button{display:none}}")


def _time(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def _during(notes: list[dict[str, Any]], incident: dict[str, Any]) -> list[dict[str, Any]]:
    """The notes pinned while the incident was open, oldest first."""
    start, end = _time(incident.get("startedAt")), _time(incident.get("resolvedAt"))
    rows = [(_time(n.get("ts")), n) for n in notes if isinstance(n, dict)]
    return [n for ts, n in sorted(((ts, n) for ts, n in rows if ts), key=lambda x: x[0]) if (not start or ts >= start) and (not end or ts <= end)]


def build_warroom_postmortem(data_dir: Path, fmt: str = "md") -> tuple[str, str] | None:
    """(text, content type), or None when there has been no incident."""
    room = get_warroom_state(data_dir)
    history = [h for h in room["history"] if isinstance(h, dict)]  # newest first
    inc = room["incident"] if room["active"] and isinstance(room["incident"], dict) else history[0] if history else None
    if inc is None:
        return None
    is_open = not inc.get("resolvedAt")
    title = str(inc.get("title") or "Incident")
    facts = [("Owner", inc.get("owner")), ("Severity", inc.get("severity")), ("Opened", inc.get("startedAt")),
             ("Resolved", "still open" if is_open else inc.get("resolvedAt")), ("Resolved by", inc.get("resolvedBy"))]
    facts = [(k, str(v)) for k, v in facts if v]
    # Resolving an incident releases its locks, so only an open one has any.
    locks = [f"{lk.get('nodeLabel') or lk.get('nodeId')}: {lk.get('action')} ({lk.get('owner')})" for lk in room["locks"]] if is_open else []
    notes = [f"{n.get('ts')} · {n.get('nodeLabel') or n.get('nodeId') or 'General'} · {n.get('author')}: {n.get('text')}" for n in _during(room["notes"], inc)]
    parts = ([("Device locks", locks or ["None"])] if is_open else []) + [("Notes", notes or ["None"])]
    if fmt.lower() == "html":
        e = html.escape
        body = "".join(f"<h2>{e(head)}</h2><ul>{''.join(f'<li>{e(x)}</li>' for x in rows)}</ul>" for head, rows in parts)
        page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{e(title)}</title><style>{_STYLE}</style></head><body>'
                f'<button type="button" onclick="window.print()" style="float:right;padding:6px 12px">Print / Save PDF</button>'
                f'<h1>Incident post-mortem: {e(title)}</h1><div class="meta">{"<br>".join(f"<strong>{e(k)}:</strong> {e(v)}" for k, v in facts)}</div>'
                f"{body}<footer>Z9 Control Center · {e(now_iso())}</footer></body></html>")
        return page, "text/html; charset=utf-8"
    lines = [f"# Incident post-mortem: {title}", "", *(f"- **{k}:** {v}" for k, v in facts)]
    for head, rows in parts:
        lines += ["", f"## {head}", "", *(f"- {x}" for x in rows)]
    return "\n".join([*lines, "", f"Z9 Control Center · {now_iso()}"]) + "\n", "text/markdown; charset=utf-8"


def _route_postmortem(req: Any) -> None:
    fmt = req.query("format", "md")
    report = build_warroom_postmortem(req.data_dir, fmt=fmt)
    if report is None:
        req.send(404, {"ok": False, "error_key": "v63ErrNoIncident", "error": "There has been no war room incident yet."})
        return
    text, ctype = report
    req.send_bytes(200, ctype, text.encode("utf-8"), {} if fmt.lower() == "html" else {"Content-Disposition": 'attachment; filename="z9-incident-postmortem.md"'})


ROUTES = [
    ("GET", "/api/v63/warroom/postmortem", _route_postmortem, None),
]
