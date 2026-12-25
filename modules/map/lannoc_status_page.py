"""The settings of the public status page (/api/v39/status-page/config)."""
from __future__ import annotations

import html as _html
import re
import time
from typing import Any
from pathlib import Path
from lannoc_common import node_ips

DEFAULT_TITLE = "Z9 Control Center System Status"


def get_status_page_config(saved: dict[str, Any]) -> dict[str, Any]:
    sp = (saved or {}).get("statusPage") or {}
    fm = str(sp.get("filterMode") or "all").strip().lower()
    if fm not in ("all", "online_only", "offline_only", "critical_only", "custom"):
        fm = "all"
    try:
        max_dev = max(1, min(500, int(sp.get("maxDevices", 100))))
    except Exception:
        max_dev = 100
    inc = [str(x).strip() for x in (sp.get("includeIds") or []) if str(x).strip()]
    exc = [str(x).strip() for x in (sp.get("excludeIds") or []) if str(x).strip()]
    return {
        "enabled": bool(sp.get("enabled", True)),
        "publicAccess": bool(sp.get("publicAccess", True)),
        "title": str(sp.get("title") or DEFAULT_TITLE),
        "kumaEnabled": bool(sp.get("kumaEnabled", False)),
        "kumaUrl": str(sp.get("kumaUrl") or ""),
        "kumaSlug": str(sp.get("kumaSlug") or ""),
        "filterMode": fm,
        "showOnline": bool(sp.get("showOnline", True)),
        "showOffline": bool(sp.get("showOffline", True)),
        "showIps": bool(sp.get("showIps", False)),
        "maxDevices": max_dev,
        "includeIds": inc,
        "excludeIds": exc,
    }


def save_status_page_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    sp = dict((saved or {}).get("statusPage") or {})
    for bk in ("enabled", "publicAccess", "kumaEnabled", "showOnline", "showOffline", "showIps"):
        if bk in body:
            sp[bk] = bool(body[bk])
    for sk in ("title", "kumaUrl", "kumaSlug"):
        if sk in body and isinstance(body[sk], str):
            sp[sk] = body[sk].strip()
    if "filterMode" in body:
        fm = str(body.get("filterMode") or "all").strip().lower()
        if fm in ("all", "online_only", "offline_only", "critical_only", "custom"):
            sp["filterMode"] = fm
    if "maxDevices" in body:
        try:
            sp["maxDevices"] = max(1, min(500, int(body.get("maxDevices", 100))))
        except Exception:
            pass
    for lk in ("includeIds", "excludeIds"):
        if lk in body and isinstance(body[lk], list):
            sp[lk] = [str(x).strip() for x in body[lk] if str(x).strip()][:500]
    saved["statusPage"] = sp
    return get_status_page_config(saved)


def _route_status_config_get(req: Any) -> None:
    cfg = get_status_page_config(req.settings())
    if not req.is_admin():  # guests may read this: not where the Kuma server is, nor which devices are hidden
        cfg = {k: v for k, v in cfg.items() if k not in ("kumaUrl", "kumaSlug", "includeIds", "excludeIds")}
    req.send(200, {"ok": True, "config": cfg})


def _route_status_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_status_page_config(cur, body))})


def build_status_page_html(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> str:
    brand_name = "Z9 Control Center"
    brand_sub = "Live Network & Service Status"
    logo_html = ""
    try:
        from lannoc_branding import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled"):
            brand_name = br.get("brandName") or "Z9 Control Center"
            brand_sub = br.get("brandSubtitle") or brand_sub
            url = br.get("reportLogoUrl") or br.get("topbarLogoUrl") or ""
            if url:
                logo_html = f'<img src="{_html.escape(url)}" alt="{_html.escape(brand_name)}" style="max-height:38px;max-width:180px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    try:
        from lannoc_status_page import DEFAULT_TITLE, get_status_page_config
        from lannoc_uptime_kuma import kuma_for_status_page
        sp_cfg = get_status_page_config(saved)
        if sp_cfg["title"] != DEFAULT_TITLE:
            brand_name = sp_cfg["title"]
        kuma = kuma_for_status_page(saved)
    except Exception:
        kuma = {}
        sp_cfg = {"filterMode": "all", "showOnline": True, "showOffline": True, "maxDevices": 100, "includeIds": [], "excludeIds": []}

    raw_nodes = (topology or {}).get("nodes") or []
    fmode = str(sp_cfg.get("filterMode") or "all")
    show_on = bool(sp_cfg.get("showOnline", True))
    show_off = bool(sp_cfg.get("showOffline", True))
    if fmode == "online_only":
        show_on, show_off = True, False
    elif fmode == "offline_only":
        show_on, show_off = False, True
    inc_set = set(sp_cfg.get("includeIds") or [])
    exc_set = set(sp_cfg.get("excludeIds") or [])
    max_dev = max(1, min(500, int(sp_cfg.get("maxDevices", 100) or 100)))

    def _state(n: dict[str, Any]) -> str:
        # Never-scanned devices are "unknown", not "Operational".
        if n.get("online") is False or str(n.get("status") or "").lower() == "offline":
            return "down"
        return "up" if n.get("online") is True else "unknown"

    def _is_up(n: dict[str, Any]) -> bool:
        return _state(n) == "up"

    def _is_crit(n: dict[str, Any]) -> bool:
        if n.get("critical") or n.get("isCritical"):
            return True
        return str(n.get("category") or n.get("type") or "").lower() in ("router", "gateway", "firewall", "switch", "server", "nas", "ap", "modem")

    nodes = []
    checked = False
    for n in raw_nodes:
        nid = str(n.get("id") or "")
        if fmode == "custom":
            if nid not in inc_set:
                continue
        else:
            if nid in exc_set:
                continue
            if fmode == "critical_only" and not _is_crit(n):
                continue
        st = _state(n)
        checked = checked or st != "unknown"
        if st == "up" and not show_on:
            continue
        if st == "down" and not show_off:
            continue
        nodes.append(n)

    online = [n for n in nodes if _state(n) == "up"]
    offline = [n for n in nodes if _state(n) == "down"]
    all_ok = len(offline) == 0
    banner_col = "#16a34a" if all_ok else ("#d97706" if len(offline) <= 2 else "#dc2626")
    banner_txt = "All Systems Operational" if all_ok else f"{len(offline)} Device(s) Currently Offline"

    # Maintenance: one-off windows for map devices that are running or still to come, from the one store.
    import lannoc_maintenance as _mw
    now_local = time.strftime("%Y-%m-%dT%H:%M")
    show_ips = bool(sp_cfg.get("showIps", False))

    def _whose(m: dict[str, Any]) -> str | None:
        """What a window is shown for. None: it is for a device that this page does not show."""
        target = str(m.get("target") or "").strip()
        if target.lower() in ("", "*", "all"):
            return "All devices"
        hit = [n for n in nodes if any(_mw._window_matches_device({"scope_type": k, "scope_id": target}, ip, str(n.get("id") or ""), str(n.get("label") or ""), str(n.get("room") or ""))
                                       for k in ("device", "name") for ip in (node_ips(n) or [""]))]
        if not hit:
            return None
        if any(target.lower() in (str(n.get("label") or "").lower(), str(n.get("room") or "").lower()) for n in hit) or (show_ips and re.search(r"\d+\.\d+|:", target)):
            return target
        return ", ".join(str(n.get("label") or "Device") for n in hit[:3]) + (" …" if len(hit) > 3 else "")

    maint = [(who, m) for m in _mw.ops_advisor_view(Path(data_dir)) if not m.get("end") or str(m["end"])[:16] >= now_local for who in (_whose(m),) if who]
    def _when(m: dict[str, Any]) -> str:
        st_, en_ = str(m.get("start") or "")[:16].replace("T", " "), str(m.get("end") or "")[:16].replace("T", " ")
        running = (not st_ or st_ <= now_local.replace("T", " "))
        return ('<span class="st-now">Now</span>' if running else _html.escape(st_)) + (f" – {_html.escape(en_)}" if en_ else "")
    maint_html = "".join(
        f'<div class="row"><span>{'<span class="st-all">All devices</span>' if who == "All devices" else _html.escape(who)} <span class="muted">{_html.escape(str(m.get("reason") or ""))}</span></span><span class="pill warn">{_when(m)}</span></div>'
        for who, m in maint[:6]
    ) or '<div class="muted">No active maintenance windows.</div>'

    try:
        from lannoc_status_history import device_history
        hist = device_history(data_dir)
    except Exception:
        hist = {}
    pill_txt = {"up": "Operational", "down": "Offline", "unknown": "Unknown"}
    pill_cls = {"up": "ok", "down": "bad", "unknown": "unk"}
    order = {"down": 0, "unknown": 1, "up": 2}
    svc_rows = []
    for n in sorted(nodes, key=lambda x: (order[_state(x)], str(x.get("label") or "").lower()))[:max_dev]:
        st = _state(n)
        lbl = str(n.get("label") or n.get("id") or "Device")
        ip = str((n.get("ips") or [n.get("ip") or ""])[0] or "") if show_ips else ""
        h = hist.get(str(n.get("id") or "")) or {}
        bars = "".join(f'<span class="bar {c}"></span>' for c in (h.get("bars") or ["none"] * 30))
        up_pct = h.get("uptime_pct")
        svc_rows.append(
            f'<div class="row"><div><b>{_html.escape(lbl)}</b> <span class="muted">{_html.escape(ip)}</span></div>'
            f'<div style="display:flex;align-items:center;gap:10px"><span class="muted" title="30-day uptime">{"" if up_pct is None else f"{up_pct:g}%"}</span><div class="bars" title="Last 30 days, oldest first">{bars}</div>'
            f'<span class="pill {pill_cls[st]}">{pill_txt[st]}</span></div></div>'
        )

    kuma_txt = {"up": ("ok", "Operational"), "down": ("bad", "Offline"), "pending": ("unk", "Unknown"), "maintenance": ("warn", "Maintenance window")}
    kuma_rows = "".join(
        f'<div class="row"><div><b>{_html.escape(str(m.get("name") or ""))}</b> <span class="muted">{_html.escape(str(m.get("group") or ""))}</span></div>'
        f'<div style="display:flex;align-items:center;gap:10px"><span class="muted" title="24 h">{"" if m.get("uptime24Pct") is None else str(m.get("uptime24Pct")) + "%"}</span>'
        f'<span class="pill {kuma_txt.get(m.get("state"), ("unk", "Unknown"))[0]}">{kuma_txt.get(m.get("state"), ("unk", "Unknown"))[1]}</span></div></div>'
        for m in (kuma.get("monitors") or [])[:100])
    if kuma and not kuma.get("ok"):
        kuma_rows = '<div class="row"><span>Uptime Kuma</span><span class="pill unk">Unknown</span></div>'
    kuma_html = f'<div class="card"><h3 style="margin:0 0 8px;font-size:14px">Uptime Kuma</h3>{kuma_rows}</div>' if kuma_rows else ""
    kuma_down = sum(1 for m in kuma.get("monitors") or [] if m.get("state") == "down")
    if kuma_down:
        all_ok = False
        banner_col = "#d97706" if len(offline) + kuma_down <= 2 else "#dc2626"
        banner_txt = f"{len(offline) + kuma_down} Device(s) Currently Offline"

    state = "ok" if all_ok else "off"
    if all_ok and not checked and not any(m.get("state") == "up" for m in kuma.get("monitors") or []):
        state, banner_col, banner_txt = "unknown", "#475569", "Nothing has been checked yet"

    now_str = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_html.escape(brand_name)} — Status</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;line-height:1.5}}
.wrap{{max-width:860px;margin:28px auto;padding:0 18px}}
.hdr{{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;gap:10px}}
.banner{{background:{banner_col};color:#fff;padding:14px 18px;border-radius:12px;font-weight:700;font-size:16px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:center}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:14px 16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid #1f2937;font-size:13px;flex-wrap:wrap}}
.row:last-child{{border-bottom:none}}
.bars{{display:flex;gap:2px}}.bar{{width:4px;height:16px;border-radius:2px;background:#334155}}.bar.ok{{background:#22c55e}}.bar.partial{{background:#f59e0b}}.bar.down{{background:#ef4444}}
.pill{{padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700}}
.pill.ok{{background:rgba(34,197,94,.16);color:#4ade80}}.pill.bad{{background:rgba(239,68,68,.16);color:#f87171}}.pill.warn{{background:rgba(245,158,11,.16);color:#fbbf24}}.pill.unk{{background:rgba(148,163,184,.16);color:#cbd5e1}}
.muted{{color:#94a3b8;font-size:12px}}
#st-gear{{position:fixed;right:14px;bottom:14px;width:38px;height:38px;border-radius:50%;border:1px solid #334155;background:#111827;color:#cbd5e1;font-size:18px;cursor:pointer}}
#st-ov{{position:fixed;inset:0;background:rgba(2,6,23,.72);display:none;align-items:flex-start;justify-content:center;padding:30px 12px;overflow:auto;z-index:9}}
.st-ov-box{{background:#111827;border:1px solid #334155;border-radius:12px;padding:16px;width:100%;max-width:560px;box-sizing:border-box}}
.st-ov-box input,.st-ov-box select{{background:#0b1120;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 8px;font-size:13px;box-sizing:border-box}}
.st-ov-box button{{background:#1e293b;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 12px;cursor:pointer;font-size:13px}}
.st-ov-box button.pri{{background:#2563eb;border-color:#2563eb}}
.st-devs{{max-height:300px;overflow:auto;border:1px solid #1f2937;border-radius:8px;padding:4px 8px;margin-top:6px}}
.st-devs label{{display:flex;gap:8px;align-items:center;padding:3px 0;font-size:12.5px}}
</style></head><body><div class="wrap">
<div class="hdr"><div style="display:flex;align-items:center">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(brand_name)}</h1><div class="muted" id="st-sub">{_html.escape(brand_sub)}</div></div></div><div class="muted"><span id="st-upd-lbl">Updated</span> <span id="st-upd-ts" data-ts="{int(time.time())}">{_html.escape(now_str)}</span></div></div>
<div class="banner"><span id="st-banner" data-state="{state}" data-off-cnt="{len(offline) + kuma_down}">{"✓" if state == "ok" else ("⚠" if state == "off" else "…")} {_html.escape(banner_txt)}</span><span id="st-online-cnt" style="font-size:13px;opacity:.92">{len(online)} / {len(nodes)} Online</span></div>
<div class="card"><h3 id="st-hdr-infra" style="margin:0 0 8px;font-size:14px">Monitored Infrastructure (30-Day History)</h3>{"".join(svc_rows) or '<div class="muted" id="st-no-dev">No devices discovered yet.</div>'}</div>
{kuma_html}
<div class="card"><h3 id="st-hdr-maint" style="margin:0 0 8px;font-size:14px">Planned Maintenance Windows</h3>{maint_html}</div>
</div>
<button type="button" id="st-gear" title="Status page settings (Admin PIN)" aria-label="Status page settings">⚙</button>
<div id="st-ov" role="dialog" aria-modal="true"><div class="st-ov-box"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><b id="st-ov-title">Status page settings</b><button type="button" id="st-ov-close" aria-label="Close">✕</button></div><div class="st-ov-body"></div></div></div>
<script src="/modules/core/lannoc-i18n.js"></script>
<script src="/lang/lannoc-i18n-en.js"></script>
<script src="/modules/map/lannoc-status-page.js"></script></body></html>"""


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/status-page/config",  _route_status_config_get,   None),
    ("POST", "/api/v39/status-page/config",  _route_status_config_post,  None),

]
