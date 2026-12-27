"""Replay clip (/api/v55/replay-clip): an animated picture of the outages and recoveries of the last hours."""
from __future__ import annotations

import datetime
import html
import time
from typing import Any, Dict, List, Tuple

from lannoc_common import to_float

_DOWN = ("offline", "critical_offline", "wan_down", "service_down")
_UP = ("online", "wan_up")
_CLIP_SEC = 8  # how long the hours take in the clip
_RED, _GREEN, _GREY = "#ef4444", "#22c55e", "#64748b"


def _clip_events(events: Any, start: float, end: float) -> List[Dict[str, Any]]:
    """The outages and recoveries between two times, oldest first. An event whose time cannot be read is left out."""
    out = []
    for ev in events if isinstance(events, list) else []:
        if not isinstance(ev, dict) or ev.get("kind") not in _DOWN + _UP:
            continue
        try:
            at = datetime.datetime.fromisoformat(str(ev.get("ts") or "").replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError, OSError):
            continue
        if start <= at <= end:
            out.append({"at": at, "part": (at - start) / (end - start), "nodeId": str(ev.get("nodeId") or ""), "kind": str(ev["kind"]),
                        "label": str(ev.get("label") or ev.get("nodeId") or "Network"), "detail": str(ev.get("detail") or "")})
    return sorted(reversed(out), key=lambda ev: ev["at"])  # events come newest first; equal times keep the order they happened in


def _steps(attribute: str, values: List[Tuple[float, str]]) -> str:
    """An animation that jumps to each value at its part (0 to 1) of the clip."""
    return (f'<animate attributeName="{attribute}" calcMode="discrete" dur="{_CLIP_SEC}s" repeatCount="indefinite" '
            f'values="{";".join(v for _, v in values)}" keyTimes="{";".join(f"{at:.4f}".rstrip("0").rstrip(".") for at, _ in values)}"/>')


def generate_replay_clip_svg(topology: Dict[str, Any], events: List[Dict[str, Any]], hours: int = 6, lang: str = "en") -> Dict[str, Any]:
    """An animated SVG that plays the outages and recoveries of the last hours on the map: a device turns red when it went
    offline and green when it came back, in step with the bar at the bottom."""
    from lannoc_page_text import fmt_text
    hours = max(1, min(24, int(hours or 6)))
    title_txt = html.escape(fmt_text(lang, "replayClipTitle", "Z9 Control Center — Incident Replay Clip ({hours}h)", hours=hours))
    empty_txt = html.escape(fmt_text(lang, "replayClipEmpty", "No outage or recovery events recorded in the last {hours}h window.", hours=hours))
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict) and n.get("id")]
    links = [l for l in (topology.get("links") or []) if isinstance(l, dict)]
    now_ts = time.time()
    shown = _clip_events(events, now_ts - hours * 3600, now_ts + 1)
    internet = next((str(n["id"]) for n in nodes if str(n.get("category") or "").lower() == "wan"), "wan")
    turns: Dict[str, List[Dict[str, Any]]] = {}
    for ev in shown:
        if ev["kind"] != "service_down":  # the device itself stayed on
            turns.setdefault(internet if ev["nodeId"] == "wan" else ev["nodeId"], []).append(ev)

    W, H = 840, 420
    # Normalize node positions to fit [56..784] x [72..292]. A map with more devices shows the ones something happened to first.
    drawn = sorted(nodes, key=lambda n: str(n["id"]) not in turns)[:60]
    at = {str(n["id"]): (to_float(n.get("x")) or 0.0, to_float(n.get("y")) or 0.0) for n in drawn}
    xs, ys = [p[0] for p in at.values()] or [0.0], [p[1] for p in at.values()] or [0.0]
    span_x, span_y = max(1.0, max(xs) - min(xs)), max(1.0, max(ys) - min(ys))
    pos = {nid: (round(56.0 + (x - min(xs)) / span_x * (W - 112.0), 1), round(72.0 + (y - min(ys)) / span_y * 220.0, 1)) for nid, (x, y) in at.items()}

    svg_lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<rect width="100%" height="100%" fill="#0b101b" rx="12"/>',
        '<rect x="0" y="0" width="100%" height="44" fill="#111827"/>',
        f'<text x="16" y="27" fill="#38bdf8" font-family="system-ui,sans-serif" font-size="14" font-weight="700">{title_txt}</text>',
        f'<text x="{W - 16}" y="27" text-anchor="end" fill="#94a3b8" font-family="monospace" font-size="12">{html.escape(time.strftime("%Y-%m-%d %H:%M", time.localtime(now_ts)))}</text>',
    ]

    for lk in links:
        a = pos.get(str(lk.get("source") or lk.get("from") or ""))
        b = pos.get(str(lk.get("target") or lk.get("to") or ""))
        if a and b:
            svg_lines.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#334155" stroke-width="1.5" opacity="0.8"/>')

    for n in drawn:
        nid = str(n["id"])
        x, y = pos[nid]
        now_col = _GREEN if n.get("online") is True else _RED if n.get("online") is False else _GREY
        play = ""
        if nid in turns:
            first = _GREEN if turns[nid][0]["kind"] in _DOWN else _RED  # it was the other way round before
            play = _steps("fill", [(0.0, first)] + [(min(ev["part"], 0.999), _RED if ev["kind"] in _DOWN else _GREEN) for ev in turns[nid]])
        svg_lines.append(f'<circle cx="{x}" cy="{y}" r="7" fill="{now_col}" stroke="#0f172a" stroke-width="2">{play}</circle>')
        svg_lines.append(f'<text x="{x}" y="{y + 19}" text-anchor="middle" fill="#e2e8f0" font-family="system-ui,sans-serif" font-size="10">{html.escape(str(n.get("label") or nid)[:18])}</text>')

    # Bottom panel: the latest three
    svg_lines.append(f'<rect x="14" y="{H - 96}" width="{W - 28}" height="82" rx="8" fill="#111827" stroke="#243049"/>')
    for i, ev in enumerate(shown[-3:]):
        txt = html.escape(f"{time.strftime('%H:%M', time.localtime(ev['at']))} [{ev['kind'].upper()}] {ev['label']}{' — ' + ev['detail'] if ev['detail'] else ''}"[:92])
        svg_lines.append(f'<text x="26" y="{H - 74 + i * 22}" fill="{"#f87171" if ev["kind"] in _DOWN else "#34d399"}" font-family="monospace" font-size="11">{txt}</text>')
    if not shown:
        svg_lines.append(f'<text x="26" y="{H - 52}" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="12">{empty_txt}</text>')

    # The bar runs through the hours, with a mark for each event
    for ev in shown[-200:]:
        svg_lines.append(f'<rect x="{round(ev["part"] * W, 1)}" y="{H - 10}" width="2" height="5" fill="{_RED if ev["kind"] in _DOWN else _GREEN}"/>')
    svg_lines.append(f'<rect x="0" y="{H - 5}" width="0" height="5" fill="#38bdf8"><animate attributeName="width" from="0" to="{W}" dur="{_CLIP_SEC}s" repeatCount="indefinite"/></rect>')
    svg_lines.append("</svg>")

    return {
        "ok": True,
        "format": "image/svg+xml",
        "filename": f"z9-incident-replay-{hours}h.svg",
        "eventCount": len(shown),
        "nodeCount": len(nodes),
        "svg": "\n".join(svg_lines),
    }


def _route_replay_clip(req: Any) -> None:
    from lannoc_page_text import resolve_report_lang
    try:
        hours = int(req.query("hours", "6") or 6)
    except ValueError:
        hours = 6
    lang = resolve_report_lang(req.settings(), lang=req.query("lang", ""))
    req.send(200, generate_replay_clip_svg(req.topology(), req.service("history").get_payload().get("events") or [], hours=hours, lang=lang))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v55/replay-clip", _route_replay_clip, None),
]
