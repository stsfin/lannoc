"""Saved widget boards with live widget rendering, start-page selection, and read-only share links."""
from __future__ import annotations

import hmac
import html as _html
import secrets
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json

_LOCK = threading.Lock()
_MAX_BOARDS = 50


def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


# The screens name a widget by its type (language packs: v63W_<type>); the titles here are for the API.
DEFAULT_WIDGET_CATALOG = [
    {"type": "kpi_uptime", "title": "Devices online"},
    {"type": "rmm_patch_ring", "title": "Patch level of the endpoints"},
    {"type": "open_tickets", "title": "Open tickets"},
    {"type": "top_talkers", "title": "Top talkers (NetFlow)"},
    {"type": "warranty_expiry", "title": "Warranties that end soon"},
    {"type": "finops_savings", "title": "Idle machines"},
    {"type": "sparkline_latency", "title": "Internet latency"},
    {"type": "alert_feed", "title": "Grouped alerts"},
]
_TYPES = [w["type"] for w in DEFAULT_WIDGET_CATALOG]
_TITLES = {w["type"]: w["title"] for w in DEFAULT_WIDGET_CATALOG}


def _load_doc(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_dashboards_path(data_dir), {})
    if not isinstance(raw, dict):
        return {"dashboards": [], "start_board_id": ""}
    rows = raw.get("dashboards")
    boards = [d for d in rows if isinstance(d, dict)] if isinstance(rows, list) else []
    return {"dashboards": boards, "start_board_id": str(raw.get("start_board_id") or "")}


def _load(data_dir: Path) -> list[dict[str, Any]]:
    return _load_doc(data_dir)["dashboards"]


def _widgets(value: Any) -> list[dict[str, str]]:
    """Known widgets only, each once, in the order given."""
    types = [w.get("type") for w in value if isinstance(w, dict)] if isinstance(value, list) else []
    return [{"type": x} for x in dict.fromkeys(types) if x in _TYPES]


def _gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "v63ErrGone", "error": "Dashboard not found"}


def _public_board(d: dict[str, Any], start_id: str) -> dict[str, Any]:
    did = str(d.get("id") or "")
    tok = str(d.get("share_token") or "")
    return {
        "id": did,
        "name": str(d.get("name") or ""),
        "widgets": _widgets(d.get("widgets")),
        "updated_at": d.get("updated_at"),
        "is_start_page": bool(did and did == start_id),
        "shared": bool(tok),
        "share_url": f"/board/share/{tok}" if tok else "",
    }


def list_custom_dashboards(data_dir: Path) -> dict[str, Any]:
    doc = _load_doc(data_dir)
    start_id = doc["start_board_id"]
    boards = [_public_board(d, start_id) for d in doc["dashboards"]]
    return {"ok": True, "catalog": DEFAULT_WIDGET_CATALOG, "start_board_id": start_id, "dashboards": boards}


def save_custom_dashboard(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    name, did = str(payload.get("name") or "").strip()[:80], str(payload.get("id") or "").strip()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Enter a name."}
    with _LOCK:
        doc = _load_doc(data_dir)
        rows = doc["dashboards"]
        start_id = doc["start_board_id"]
        old = next((d for d in rows if d.get("id") == did), None)
        if did and old is None:
            return _gone()
        if old is None and len(rows) >= _MAX_BOARDS:
            return {"ok": False, "error_key": "v63ErrFull", "error": f"At most {_MAX_BOARDS} can be saved. Delete one first.", "error_params": {"n": _MAX_BOARDS}}
        widgets = payload["widgets"] if "widgets" in payload else (old or {}).get("widgets", DEFAULT_WIDGET_CATALOG[:4])
        new_id = did or f"dash_{secrets.token_hex(4)}"
        dash: dict[str, Any] = {
            "id": new_id,
            "name": name,
            "widgets": _widgets(widgets),
            "updated_at": now_iso(),
        }
        if old and old.get("share_token"):
            dash["share_token"] = old["share_token"]
        if "is_start_page" in payload:
            if payload.get("is_start_page"):
                start_id = new_id
            elif start_id == new_id:
                start_id = ""
        write_json(_dashboards_path(data_dir), {
            "dashboards": [d for d in rows if d.get("id") != did] + [dash],
            "start_board_id": start_id,
        })
    return {"ok": True, "dashboard": _public_board(dash, start_id), "start_board_id": start_id}


def set_board_share(data_dir: Path, dash_id: str, enable: bool = True) -> dict[str, Any]:
    """Generate or revoke a read-only share token for a saved board."""
    with _LOCK:
        doc = _load_doc(data_dir)
        rows = doc["dashboards"]
        target = next((d for d in rows if d.get("id") == dash_id), None)
        if target is None:
            return _gone()
        if enable:
            if not target.get("share_token"):
                target["share_token"] = secrets.token_urlsafe(24)
        else:
            target.pop("share_token", None)
        target["updated_at"] = now_iso()
        write_json(_dashboards_path(data_dir), {"dashboards": rows, "start_board_id": doc["start_board_id"]})
        pub = _public_board(target, doc["start_board_id"])
    return {"ok": True, "dashboard": pub, "share_url": pub["share_url"], "shared": pub["shared"]}


def delete_custom_dashboard(data_dir: Path, dash_id: str) -> dict[str, Any]:
    with _LOCK:
        doc = _load_doc(data_dir)
        rows = doc["dashboards"]
        left = [d for d in rows if d.get("id") != dash_id]
        if len(left) == len(rows):
            return _gone()
        start_id = "" if doc["start_board_id"] == dash_id else doc["start_board_id"]
        write_json(_dashboards_path(data_dir), {"dashboards": left, "start_board_id": start_id})
    return {"ok": True, "deleted": dash_id}


def find_board(data_dir: Path, dash_id: str = "", share_token: str = "") -> dict[str, Any] | None:
    doc = _load_doc(data_dir)
    if share_token:
        for d in doc["dashboards"]:
            tok = str(d.get("share_token") or "")
            if tok and hmac.compare_digest(tok, share_token):
                return d
        return None
    if dash_id:
        return next((d for d in doc["dashboards"] if d.get("id") == dash_id), None)
    if doc["start_board_id"]:
        return next((d for d in doc["dashboards"] if d.get("id") == doc["start_board_id"]), None)
    return doc["dashboards"][0] if doc["dashboards"] else None


def _widget_value(wtype: str, data_dir: Path, topo: dict[str, Any], saved: dict[str, Any]) -> dict[str, Any]:
    title = _TITLES.get(wtype, wtype)
    nodes = [n for n in ((topo or {}).get("nodes") or []) if isinstance(n, dict)]
    if wtype == "kpi_uptime":
        known = [n for n in nodes if isinstance(n.get("online"), bool)]
        up = sum(1 for n in known if n["online"])
        away = sum(1 for n in known if not n["online"] and n.get("mobileDevice"))
        down = len(known) - up - away
        return {"type": wtype, "title": title, "value": f"{up}/{len(known)}", "detail": f"Offline: {down}" + (f" · Away: {away}" if away else ""), "status": "ok" if down == 0 else "warn"}
    if wtype == "rmm_patch_ring":
        try:
            from lannoc_rmm_endpoints import list_endpoints
            eps = list_endpoints(data_dir)
            total = len(eps)
            up_to_date = sum(1 for e in eps if int((e.get("updates") or {}).get("pending") or 0) == 0)
            pct = f"{round(up_to_date * 100 / total)}%" if total else "—"
            return {"type": wtype, "title": title, "value": pct, "detail": f"{up_to_date}/{total} endpoints up to date", "status": "ok" if total == up_to_date else "warn"}
        except Exception:
            return {"type": wtype, "title": title, "value": "—", "detail": "No endpoints", "status": "muted"}
    if wtype == "open_tickets":
        try:
            from lannoc_tickets import list_tickets
            tks = list_tickets(data_dir).get("tickets") or []
            open_t = [x for x in tks if str(x.get("status") or "").lower() not in ("closed", "resolved")]
            return {"type": wtype, "title": title, "value": str(len(open_t)), "detail": f"{len(tks)} total tickets", "status": "warn" if open_t else "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "0", "detail": "", "status": "ok"}
    if wtype == "top_talkers":
        try:
            from lannoc_netflow import get_netflow_summary
            nf = get_netflow_summary(data_dir)
            talkers = nf.get("topTalkers") or []
            top = f"{talkers[0].get('ip', '')} ({talkers[0].get('mb', 0)} MB)" if talkers else "No flows"
            return {"type": wtype, "title": title, "value": str(len(talkers)), "detail": top, "status": "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "0", "detail": "No NetFlow samples", "status": "muted"}
    if wtype == "warranty_expiry":
        try:
            from lannoc_hardware_warranty import list_warranties
            ws = list_warranties(data_dir).get("warranties") or []
            soon = [w for w in ws if w.get("days_remaining") is not None and int(w["days_remaining"]) <= 60]
            return {"type": wtype, "title": title, "value": str(len(soon)), "detail": f"{len(ws)} tracked assets", "status": "warn" if soon else "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "0", "detail": "", "status": "ok"}
    if wtype == "finops_savings":
        try:
            from lannoc_idle_resources import scan_idle_resources
            res = scan_idle_resources(data_dir, topo, saved)
            cnt = int(res.get("idle_count") or 0)
            return {"type": wtype, "title": title, "value": str(cnt), "detail": f"Idle machines detected", "status": "warn" if cnt else "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "0", "detail": "", "status": "ok"}
    if wtype == "sparkline_latency":
        try:
            from lannoc_wan_latency import get_wan_latency
            lat = get_wan_latency(data_dir)
            samples = lat.get("samples") or []
            cur = f"{round(float(samples[-1].get('ms', 0)), 1)} ms" if samples else "—"
            return {"type": wtype, "title": title, "value": cur, "detail": f"{len(samples)} samples", "status": "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "—", "detail": "No samples", "status": "muted"}
    if wtype == "alert_feed":
        try:
            from lannoc_alert_correlation import evaluate_alert_correlation
            corr = evaluate_alert_correlation(data_dir, topo)
            roots = int(corr.get("root_alert_count") or 0)
            grouped = int(corr.get("grouped_count") or 0)
            return {"type": wtype, "title": title, "value": str(roots), "detail": f"Grouped downstream: {grouped}", "status": "warn" if roots else "ok"}
        except Exception:
            return {"type": wtype, "title": title, "value": "0", "detail": "", "status": "ok"}
    return {"type": wtype, "title": title, "value": "—", "detail": "", "status": "muted"}


def build_live_board(data_dir: Path, topo: dict[str, Any], saved: dict[str, Any], board: dict[str, Any]) -> dict[str, Any]:
    widgets = [_widget_value(w["type"], data_dir, topo, saved) for w in _widgets(board.get("widgets"))]
    return {
        "ok": True,
        "board": {"id": board.get("id"), "name": str(board.get("name") or ""), "updated_at": board.get("updated_at")},
        "generated_at": now_iso(),
        "widgets": widgets,
    }


def render_board_html(live: dict[str, Any], readonly: bool = True) -> str:
    b = live.get("board") or {}
    name = _html.escape(str(b.get("name") or "Z9 Board"))
    gen = _html.escape(str(live.get("generated_at") or ""))
    cards = []
    for w in (live.get("widgets") or []):
        st = str(w.get("status") or "ok")
        col = "#34d399" if st == "ok" else ("#fbbf24" if st == "warn" else "#94a3b8")
        cards.append(
            f"<div class='card'><div class='t'>{_html.escape(str(w.get('title') or w.get('type')))}</div>"
            f"<div class='v' style='color:{col}'>{_html.escape(str(w.get('value') or '—'))}</div>"
            f"<div class='d'>{_html.escape(str(w.get('detail') or ''))}</div></div>"
        )
    ro_badge = "<span class='badge'>Read-Only</span>" if readonly else ""
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'/>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
        "<meta http-equiv='refresh' content='60'/>"
        f"<title>{name} — Z9 Control Center</title>"
        "<style>body{margin:0;background:#0b1120;color:#e2e8f0;font-family:system-ui,-apple-system,sans-serif;padding:24px}"
        ".hdr{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px;border-bottom:1px solid #1e293b;padding-bottom:12px}"
        ".badge{font-size:11px;padding:3px 8px;border-radius:999px;background:#1e293b;color:#38bdf8;border:1px solid #334155}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px}"
        ".card{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:16px}"
        ".t{font-size:12px;color:#94a3b8;text-transform:uppercase;letter-spacing:.4px;margin-bottom:8px}"
        ".v{font-size:28px;font-weight:700;margin-bottom:6px}"
        ".d{font-size:12px;color:#cbd5e1}</style></head><body>"
        f"<div class='hdr'><h1 style='margin:0;font-size:20px'>{name} {ro_badge}</h1><span style='font-size:12px;color:#94a3b8'>{gen}</span></div>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )


def _route_list(req: Any) -> None:
    req.send(200, list_custom_dashboards(req.data_dir))


def _route_live(req: Any) -> None:
    did = str((req.qs.get("id") or [""])[0]).strip()
    tok = str((req.qs.get("share") or [""])[0]).strip()
    board = find_board(req.data_dir, dash_id=did, share_token=tok)
    if not board:
        req.send(404, _gone())
        return
    req.send(200, build_live_board(req.data_dir, req.topology(), req.settings(), board))


def _route_save(req: Any) -> None:
    req.send_result(save_custom_dashboard(req.data_dir, req.body()))


def _route_share(req: Any) -> None:
    b = req.body()
    req.send_result(set_board_share(req.data_dir, str(b.get("id") or ""), bool(b.get("enable", True))))


def _route_delete(req: Any) -> None:
    req.send_result(delete_custom_dashboard(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET",  "/api/v63/dashboards",        _route_list,   None),
    ("GET",  "/api/v63/dashboards/live",   _route_live,   None),
    ("POST", "/api/v63/dashboards/save",   _route_save,   None),
    ("POST", "/api/v63/dashboards/share",  _route_share,  None),
    ("POST", "/api/v63/dashboards/delete", _route_delete, None),
]
