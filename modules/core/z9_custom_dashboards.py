"""Saved widget boards with live widget rendering, start-page selection, and read-only share links."""
from __future__ import annotations

import hmac
import html as _html
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import now_iso, read_json, write_json
from z9_page_text import language_script, tx

_LOCK = threading.Lock()
_MAX_BOARDS = 50


def _dashboards_path(data_dir: Path) -> Path:
    return data_dir / "custom_dashboards.json"


# The titles here are for the API; _TITLE_KEYS has the text of the language packs, as in z9-custom-dashboards.js.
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
_TITLE_KEYS = {
    "kpi_uptime": ("commonOnlineLbl", "Online"), "rmm_patch_ring": ("mspDashKpiPatch", "Patch Compliance"), "open_tickets": ("commonMobOpenTkts", "Open tickets"),
    "top_talkers": ("netIntelNfTitle", "NetFlow / sFlow / IPFIX Top Talkers"), "warranty_expiry": ("searchAllGrpWar", "Warranties"),
    "finops_savings": ("dashFinopsTitle", "Idle Virtual Machines & Servers"), "sparkline_latency": ("ispProofLat", "Avg Latency"),
    "alert_feed": ("dashCorrTitle", "Outage Cause & Flapping Devices"),
}
_IDLE: dict[tuple[str, str], tuple[float, int]] = {}  # the search asks Proxmox: once an hour, not at every refresh of a screen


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
    return {"ok": False, "error_key": "commonErrGone", "error": "Dashboard not found"}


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
        return {"ok": False, "error_key": "commonErrName", "error": "Enter a name."}
    with _LOCK:
        doc = _load_doc(data_dir)
        rows = doc["dashboards"]
        start_id = doc["start_board_id"]
        old = next((d for d in rows if d.get("id") == did), None)
        if did and old is None:
            return _gone()
        if old is None and len(rows) >= _MAX_BOARDS:
            return {"ok": False, "error_key": "honeypotErrFull", "error": f"At most {_MAX_BOARDS} can be saved. Delete one first.", "error_params": {"n": _MAX_BOARDS}}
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


def _idle_count(data_dir: Path, topo: dict[str, Any], saved: dict[str, Any], scope: list[str] | None) -> int:
    from z9_idle_resources import scan_finops_idle_resources
    key = (str(data_dir), "*" if scope is None else ",".join(sorted(scope)))
    if key not in _IDLE or time.monotonic() - _IDLE[key][0] > 3600:
        res = scan_finops_idle_resources(data_dir, scope=scope, topology=topo, settings=saved)
        _IDLE[key] = (time.monotonic(), int(res.get("finding_count") or 0))
    return _IDLE[key][1]


def _read(wtype: str, data_dir: Path, topo: dict[str, Any], saved: dict[str, Any], wan: dict[str, Any] | None,
          scope: list[str] | None) -> tuple[str, str, str]:
    """Value, detail and status (ok, warn, or muted when there is nothing to show). The detail has numbers and names only."""
    from z9_msp_fleet_data import fleet_agents, fleet_tickets, fleet_warranties, is_open
    if wtype == "kpi_uptime":
        known = [n for n in (topo.get("nodes") or []) if isinstance(n, dict) and isinstance(n.get("online"), bool) and (n["online"] or not n.get("mobileDevice"))]
        up = sum(1 for n in known if n["online"])
        return f"{up}/{len(known)}", "", "muted" if not known else "ok" if up == len(known) else "warn"
    if wtype == "rmm_patch_ring":
        known = [a for a in fleet_agents(data_dir, scope) if a["updates_known"]]
        good = sum(1 for a in known if not a["pending_updates"])
        return (f"{round(good * 100 / len(known))}%", f"{good}/{len(known)}", "ok" if good == len(known) else "warn") if known else ("—", "", "muted")
    if wtype == "open_tickets":
        n = sum(1 for x in fleet_tickets(data_dir, scope) if is_open(x))
        return str(n), "", "warn" if n else "ok"
    if wtype == "top_talkers":
        import z9_netflow
        rows = z9_netflow.per_ip_view(topo)["talkers"] if scope is None else []
        return (str(rows[0]["label"]), f"{rows[0]['totalBytes'] / 1048576:.1f} MB", "ok") if rows else ("—", "", "muted")
    if wtype == "warranty_expiry":
        rows = fleet_warranties(data_dir, scope)
        soon = sum(1 for w in rows if w["status"] in ("expired", "expiring_soon"))
        return str(soon), f"{soon}/{len(rows)}", "muted" if not rows else "warn" if soon else "ok"
    if wtype == "finops_savings":
        n = _idle_count(data_dir, topo, saved, scope)
        return str(n), "", "warn" if n else "ok"
    if wtype == "sparkline_latency":
        ms = (wan or {}).get("internetMs")
        return (f"{ms} ms", "", "ok") if ms is not None else ("—", "", "muted")
    from z9_alert_correlation import evaluate_alert_correlation
    corr = evaluate_alert_correlation(data_dir, topo)
    return str(corr["root_alert_count"]), ", ".join(r["label"] for r in corr["root_alerts"][:5]), "warn" if corr["root_alerts"] else "ok"


def _widget_value(wtype: str, *sources: Any) -> dict[str, Any]:
    try:
        value, detail, status = _read(wtype, *sources)
    except Exception as exc:  # one source that fails must not empty the whole screen, but it must not look like a zero either
        print(f"[boards] {wtype}: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        value, detail, status = "?", "", "error"
    return {"type": wtype, "title": _TITLES[wtype], "value": value, "detail": detail, "status": status}


def build_live_board(data_dir: Path, topo: dict[str, Any], saved: dict[str, Any], board: dict[str, Any], wan: dict[str, Any] | None = None,
                     scope: list[str] | None = None) -> dict[str, Any]:
    """scope: the customers whoever looks is limited to (None: all). The map itself has no customers."""
    widgets = [_widget_value(w["type"], data_dir, topo or {}, saved or {}, wan, scope) for w in _widgets(board.get("widgets"))]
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
        col = {"ok": "#34d399", "warn": "#fbbf24", "error": "#f87171"}.get(st, "#94a3b8")
        cards.append(
            f"<div class='card'><div class='t'>{tx(*_TITLE_KEYS[w['type']])}</div>"
            f"<div class='v' style='color:{col}'>{_html.escape(str(w.get('value') or '—'))}</div>"
            f"<div class='d'>{_html.escape(str(w.get('detail') or ''))}</div></div>"
        )
    ro_badge = f"<span class='badge'>{tx('dashReadOnly', 'Read-only')}</span>" if readonly else ""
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
        f"<div class='hdr'><div style='display:flex;align-items:center;gap:8px'><h1 style='margin:0;font-size:20px'>{name}</h1>{ro_badge}</div><span style='font-size:12px;color:#94a3b8'>{gen}</span></div>"
        f"<div class='grid'>{''.join(cards)}</div>{language_script()}</body></html>"
    )


def _route_list(req: Any) -> None:
    from z9_msp_fleet_data import customer_scope
    res = list_custom_dashboards(req.data_dir)
    if customer_scope(req) is not None:  # a share link shows the numbers of all customers
        res["dashboards"] = [{**d, "share_url": ""} for d in res["dashboards"]]
    req.send(200, res)


def _route_live(req: Any) -> None:
    did = str((req.qs.get("id") or [""])[0]).strip()
    tok = str((req.qs.get("share") or [""])[0]).strip()
    board = find_board(req.data_dir, dash_id=did, share_token=tok)
    if not board:
        req.send(404, _gone())
        return
    from z9_msp_fleet_data import customer_scope
    req.send(200, build_live_board(req.data_dir, req.topology(), req.settings(), board, req.service("wan_latency").snapshot(),
                                   None if tok else customer_scope(req)))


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
