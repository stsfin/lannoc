"""Printable cable and rack labels: a QR code per device that opens it in the mobile view."""
from __future__ import annotations

import html as _html
import ssl
import urllib.parse
from typing import Any


def _mini_qr_svg(url_text: str, size: int = 84) -> str:
    """Scannable QR code for a device URL. (This used to draw a QR-like pattern from a hash that no phone could read.)"""
    from lannoc_ops_features import qr_svg
    return qr_svg(url_text, size)


def generate_cable_qr_labels_html(topology: dict[str, Any], base_url: str = "http://localhost:8080", device_ids: list[str] | None = None, title: str = "") -> str:
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    want = set(device_ids or [])
    cards = []
    for n in nodes:
        if not isinstance(n, dict) or not n.get("id"):
            continue
        if want and n["id"] not in want:
            continue
        ip = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "")
        url = f"{base_url.rstrip('/')}/mobile?device={urllib.parse.quote(str(n['id']))}"
        cards.append(
            f'<div class="lbl">{_mini_qr_svg(url, 72)}'
            f'<div><div class="t">{_html.escape(str(n.get("label") or n["id"]))}</div>'
            f'<div class="m">{_html.escape(ip)} · {_html.escape(str(n.get("room") or n.get("rack") or "LAN"))}</div>'
            f'<div class="u">{_html.escape(url)}</div></div></div>'
        )
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>Z9 Control Center</title>"
        "<style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}"
        ".lbl{display:flex;gap:10px;align-items:center;border:1px dashed #64748b;border-radius:6px;padding:8px;page-break-inside:avoid}"
        ".t{font-weight:700;font-size:13px}.m{font-size:11px;color:#334155}.u{font-size:9px;color:#64748b;word-break:break-all}</style>"
        f"</head><body><h2>{_html.escape(title or 'Z9 Control Center')} ({len(cards)})</h2>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )


def _route_labels(req: Any) -> None:
    https = str(req.headers.get("X-Forwarded-Proto") or "").lower() == "https" or isinstance(req.http.connection, ssl.SSLSocket)
    # The heading comes from the link that opens this page, in the viewer's language.
    html = generate_cable_qr_labels_html(req.topology(), base_url=f"{'https' if https else 'http'}://{req.headers.get('Host') or 'localhost:8080'}",
                                         title=req.query("title")[:120])
    req.send_bytes(200, "text/html; charset=utf-8", html.encode("utf-8"))


ROUTES = [
    ("GET", "/api/v60/cable-qr-labels", _route_labels, "map"),
]
