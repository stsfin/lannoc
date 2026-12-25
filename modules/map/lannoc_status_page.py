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


_STATUS_SETTINGS_JS = '\n(function(){\n  var KEY = "lanmap_status_tok_v1";\n  var tok = ""; try { tok = sessionStorage.getItem(KEY) || ""; } catch (e) {}\n  var paused = false;\n  // Refresh every 30 s, but not while the settings are open or the tab is hidden.\n  setInterval(function(){ if (!paused && !document.hidden) location.reload(); }, 30000);\n  var tr = function(k, fb){ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; };\n  var esc = function(x){ return String(x == null ? "" : x).replace(/[&<>"\']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",\'"\':"&quot;","\'":"&#39;"}[c]; }); };\n  var ov = document.getElementById("st-ov"), body = ov.querySelector(".st-ov-body");\n  var hdr = function(){ return {"Content-Type": "application/json", "X-LanMap-Token": tok}; };\n  var open = function(){ paused = true; ov.style.display = "flex"; document.getElementById("st-ov-title").textContent = tr("v69StSetTitle", "Status page settings"); if (tok) load(); else pinForm(""); };\n  var close = function(){ paused = false; ov.style.display = "none"; };\n  document.getElementById("st-gear").addEventListener("click", open);\n  document.getElementById("st-ov-close").addEventListener("click", close);\n  ov.addEventListener("click", function(e){ if (e.target === ov) close(); });\n  document.addEventListener("keydown", function(e){ if (e.key === "Escape" && ov.style.display === "flex") close(); });\n\n  function pinForm(err){\n    body.innerHTML = \'<p class="muted" style="margin:0 0 8px">\' + esc(tr("v69StPinHint", "Enter the Z9 Control Center Admin PIN to change which devices this page shows.")) + \'</p>\'\n      + \'<form id="st-pin-f" style="display:flex;gap:6px"><input type="password" id="st-pin" autocomplete="current-password" style="flex:1" placeholder="\' + esc(tr("v69StPinPh", "Admin PIN")) + \'"><button class="pri" type="submit">\' + esc(tr("v69StUnlock", "Unlock")) + \'</button></form>\'\n      + (err ? \'<p style="color:#f87171;font-size:12.5px;margin:8px 0 0">\' + esc(err) + \'</p>\' : \'\');\n    var f = document.getElementById("st-pin-f");\n    document.getElementById("st-pin").focus();\n    f.addEventListener("submit", function(e){\n      e.preventDefault();\n      fetch("/api/auth/unlock", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pin: document.getElementById("st-pin").value})})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (!x[0].ok || !x[1].token) { pinForm(x[1].error || tr("v69StPinWrong", "Wrong PIN.")); return; }\n          tok = x[1].token; try { sessionStorage.setItem(KEY, tok); } catch (e2) {}\n          load();\n        }).catch(function(){ pinForm(tr("v69StNetErr", "Could not reach Z9 Control Center.")); });\n    });\n  }\n\n  function load(){\n    body.innerHTML = \'<p class="muted">…</p>\';\n    Promise.all([\n      fetch("/api/v39/status-page/config", {headers: hdr()}),\n      fetch("/api/topology", {headers: hdr()})\n    ]).then(function(rs){\n      if (rs[0].status === 401 || rs[1].status === 401) { tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} pinForm(""); return null; }\n      return Promise.all([rs[0].json(), rs[1].json()]);\n    }).then(function(x){ if (x) render(x[0].config || {}, (x[1].nodes || []).filter(function(n){ return n && n.id; })); })\n      .catch(function(){ body.innerHTML = \'<p style="color:#f87171">\' + esc(tr("v69StNetErr", "Could not reach Z9 Control Center.")) + \'</p>\'; });\n  }\n\n  function render(cfg, nodes){\n    var custom = cfg.filterMode === "custom";\n    var inc = new Set(cfg.includeIds || []), exc = new Set(cfg.excludeIds || []);\n    nodes.sort(function(a, b){ return String(a.label || a.id).localeCompare(String(b.label || b.id)); });\n    var modes = [["all", tr("v69StModeAll", "All devices")], ["critical_only", tr("v69StModeCrit", "Only critical and infrastructure devices")], ["online_only", tr("v69StModeOn", "Only devices that are online")], ["offline_only", tr("v69StModeOff", "Only devices that are offline")], ["custom", tr("v69StModeCustom", "Only the devices ticked below")]];\n    body.innerHTML =\n      \'<label class="muted" for="st-c-title">\' + esc(tr("v69StTitleLbl", "Page title")) + \'</label><input id="st-c-title" style="width:100%;margin:2px 0 8px" value="\' + esc(cfg.title || "") + \'">\'\n      + \'<label class="muted" for="st-c-mode">\' + esc(tr("v69StShowLbl", "Show")) + \'</label><select id="st-c-mode" style="width:100%;margin:2px 0 8px">\' + modes.map(function(m){ return \'<option value="\' + m[0] + \'"\' + (cfg.filterMode === m[0] ? " selected" : "") + \'>\' + esc(m[1]) + \'</option>\'; }).join("") + \'</select>\'\n      + \'<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;margin-bottom:8px">\'\n      + \'<label><input type="checkbox" id="st-c-on"\' + (cfg.showOnline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOn", "List online devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-off"\' + (cfg.showOffline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOff", "List offline devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-ips"\' + (cfg.showIps ? " checked" : "") + \'> \' + esc(tr("v69StShowIps", "Show IP addresses")) + \'</label>\'\n      + \'<label>\' + esc(tr("v69StMax", "At most")) + \' <input type="number" id="st-c-max" min="1" max="500" value="\' + esc(cfg.maxDevices || 100) + \'" style="width:70px"></label></div>\'\n      + \'<div class="muted" id="st-c-listhint"></div>\'\n      + \'<input id="st-c-q" type="search" style="width:100%;margin-top:6px" placeholder="\' + esc(tr("v69StSearch", "Search devices…")) + \'">\'\n      + \'<div style="display:flex;gap:6px;margin-top:6px"><button type="button" id="st-c-all">\' + esc(tr("v69StTickAll", "Tick all")) + \'</button><button type="button" id="st-c-none">\' + esc(tr("v69StTickNone", "Untick all")) + \'</button></div>\'\n      + \'<div class="st-devs">\' + nodes.map(function(n){\n          var on = custom ? inc.has(n.id) : !exc.has(n.id);\n          var st = n.online === true ? "●" : (n.online === false ? "○" : "·");\n          return \'<label data-q="\' + esc(((n.label || "") + " " + (n.ips || []).join(" ") + " " + (n.room || "")).toLowerCase()) + \'"><input type="checkbox" value="\' + esc(n.id) + \'"\' + (on ? " checked" : "") + \'> <span title="\' + (n.online === true ? "online" : n.online === false ? "offline" : "unknown") + \'">\' + st + \'</span> \' + esc(n.label || n.id) + \' <span class="muted">\' + esc((n.ips || [])[0] || "") + \' \' + esc(n.room || "") + \'</span></label>\';\n        }).join("") + \'</div>\'\n      + \'<div style="display:flex;gap:6px;justify-content:space-between;margin-top:10px;flex-wrap:wrap"><button type="button" id="st-c-lock">\' + esc(tr("v69StLock", "Lock")) + \'</button><span><span class="muted" id="st-c-msg"></span> <button type="button" class="pri" id="st-c-save">\' + esc(tr("v69StSave", "Save")) + \'</button></span></div>\';\n    var modeSel = document.getElementById("st-c-mode");\n    var hint = function(){ document.getElementById("st-c-listhint").textContent = modeSel.value === "custom" ? tr("v69StHintCustom", "Ticked devices are shown; nothing else is.") : tr("v69StHintExclude", "Unticked devices are never shown (excluded)."); };\n    modeSel.addEventListener("change", hint); hint();\n    document.getElementById("st-c-q").addEventListener("input", function(e){ var q = e.target.value.toLowerCase(); body.querySelectorAll(".st-devs label").forEach(function(l){ l.style.display = l.dataset.q.indexOf(q) >= 0 ? "" : "none"; }); });\n    var tick = function(v){ body.querySelectorAll(".st-devs label").forEach(function(l){ if (l.style.display !== "none") l.querySelector("input").checked = v; }); };\n    document.getElementById("st-c-all").addEventListener("click", function(){ tick(true); });\n    document.getElementById("st-c-none").addEventListener("click", function(){ tick(false); });\n    document.getElementById("st-c-lock").addEventListener("click", function(){ tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} close(); });\n    document.getElementById("st-c-save").addEventListener("click", function(){\n      var boxes = Array.prototype.slice.call(body.querySelectorAll(".st-devs input"));\n      var isCustom = modeSel.value === "custom";\n      var payload = {\n        title: document.getElementById("st-c-title").value.trim(),\n        filterMode: modeSel.value,\n        showOnline: document.getElementById("st-c-on").checked,\n        showOffline: document.getElementById("st-c-off").checked,\n        showIps: document.getElementById("st-c-ips").checked,\n        maxDevices: parseInt(document.getElementById("st-c-max").value || "100", 10),\n        includeIds: isCustom ? boxes.filter(function(b){ return b.checked; }).map(function(b){ return b.value; }) : (cfg.includeIds || []),\n        excludeIds: isCustom ? (cfg.excludeIds || []) : boxes.filter(function(b){ return !b.checked; }).map(function(b){ return b.value; })\n      };\n      fetch("/api/v39/status-page/config", {method: "POST", headers: hdr(), body: JSON.stringify(payload)})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (x[0].status === 401) { tok = ""; pinForm(""); return; }\n          if (!x[1].ok) { document.getElementById("st-c-msg").textContent = "❌ " + (x[1].error || x[0].status); return; }\n          paused = false; location.reload();\n        });\n    });\n  }\n})();\n'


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
<script>
(function(){{
  // "Updated" in the viewer's own time zone and date style (Settings > My preferences), not server UTC.
  try {{
    var u = document.getElementById("st-upd-ts");
    if (u && window.LanMapI18n && window.LanMapI18n.formatDateTime) u.textContent = window.LanMapI18n.formatDateTime(Number(u.dataset.ts));
  }} catch(e) {{}}
}})();
(function(){{
  try {{
    var l = (localStorage.getItem("lanmap_lang_v1") || "en").toLowerCase();
    if (l && l !== "en" && /^[a-z]{{2}}$/.test(l)) {{
      var s = document.createElement("script");
      s.src = "/lang/lannoc-i18n-" + l + ".js";
      s.onload = function() {{
        try {{
          window.LanMapI18n && window.LanMapI18n.setLang && window.LanMapI18n.setLang(l, {{ silent: true }});
          var tr = function(k, fb){{ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; }};
          var onTxt = tr("v56OnlineLbl", "Online");
          var offTxt = tr("v56OfflineLbl", "Offline");
          var opTxt = tr("v50StOperational", "Operational");
          var sub = document.getElementById("st-sub");
          if (sub && sub.textContent.trim() === "Live Network & Service Status") sub.textContent = tr("v50StSub", "Live Network & Service Status");
          var upd = document.getElementById("st-upd-lbl");
          if (upd) upd.textContent = tr("v50StUpdated", "Updated");
          var cnt = document.getElementById("st-online-cnt");
          if (cnt) cnt.textContent = cnt.textContent.replace("Online", onTxt);
          var b = document.getElementById("st-banner");
          if (b) {{
            if (b.dataset.state === "ok") b.textContent = "✓ " + tr("v50StAllOk", "All Systems Operational");
            else if (b.dataset.state === "unknown") b.textContent = "… " + tr("stNotChecked", "Nothing has been checked yet");
            else b.textContent = "⚠ " + (b.dataset.offCnt || "0") + " " + tr("v50StDevOff", "Device(s) Currently Offline");
          }}
          var hi = document.getElementById("st-hdr-infra");
          if (hi) hi.textContent = tr("v50StInfraHdr", "Monitored Infrastructure (30-Day History)");
          var hm = document.getElementById("st-hdr-maint");
          if (hm) hm.textContent = tr("v50StMaintHdr", "Planned Maintenance Windows");
          var nd = document.getElementById("st-no-dev");
          if (nd) nd.textContent = tr("v50StNoDev", "No devices discovered yet.");
          document.querySelectorAll(".card .muted").forEach(function(el){{
            if (el.textContent.trim() === "No active maintenance windows.") el.textContent = tr("v50StNoMaint", "No active maintenance windows.");
          }});
          document.querySelectorAll(".pill.ok").forEach(function(el){{
            var tx = el.textContent.trim();
            if (tx === "Operational") el.textContent = opTxt;
            else if (tx === "Online") el.textContent = onTxt;
          }});
          document.querySelectorAll(".pill.bad").forEach(function(el){{ if (el.textContent.trim() === "Offline") el.textContent = offTxt; }});
          document.querySelectorAll(".pill.warn").forEach(function(el){{ if (el.textContent.trim() === "Maintenance window") el.textContent = tr("v74UpcMaint", "Maintenance window"); }});
          document.querySelectorAll(".st-now").forEach(function(el){{ el.textContent = tr("stNow", "Now"); }});
          document.querySelectorAll(".st-all").forEach(function(el){{ el.textContent = tr("stAllDevices", "All devices"); }});
          document.querySelectorAll(".pill.unk").forEach(function(el){{ el.textContent = tr("v69StUnknown", "Unknown"); }});
        }} catch(e) {{}}
      }};
      document.head.appendChild(s);
    }}
  }} catch(e) {{}}
}})();
</script>
<script>""" + _STATUS_SETTINGS_JS + """</script></body></html>"""


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v39/status-page/config",  _route_status_config_get,   None),
    ("POST", "/api/v39/status-page/config",  _route_status_config_post,  None),

]
