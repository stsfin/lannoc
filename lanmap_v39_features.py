#!/usr/bin/env python3
"""
LAN NOC v3.9.0 — LLDP/CDP Auto-Wiring, Standalone /status Page + Uptime Kuma Sync,
Oxidized-Lite Config Diff Viewer, BGP/OSPF & Multi-Cloud Tunnel Overlay,
and Interactive Patch-Panel & QR Cable Label Matrix.
Zero external runtime dependencies (Python 3.12 stdlib only).
"""
from __future__ import annotations

import datetime
import difflib
import html
import json
import pathlib
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


# ── 1. LLDP / CDP Neighbor Auto-Wiring ───────────────────────────────────────

def discover_lldp_cdp_links(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """Probe SNMP LLDP-MIB / CISCO-CDP-MIB on switches/routers and infer missing physical links."""
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    existing_pairs = set()
    for lk in links:
        a, b = str(lk.get("from") or lk.get("source") or ""), str(lk.get("to") or lk.get("target") or "")
        if a and b:
            existing_pairs.add(tuple(sorted((a, b))))

    by_name: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, dict[str, Any]] = {}
    by_mac: dict[str, dict[str, Any]] = {}
    for n in nodes:
        for nm in (n.get("label"), n.get("name"), n.get("hostname"), n.get("id")):
            if nm:
                by_name[str(nm).strip().lower()] = n
        for ip_s in ([n.get("ip")] + list(n.get("ips") or [])):
            if ip_s:
                by_ip[str(ip_s).strip()] = n
        if n.get("mac"):
            by_mac[str(n["mac"]).strip().upper()] = n

    community = str(((saved or {}).get("snmp") or {}).get("community") or "public")
    discovered: list[dict[str, Any]] = []
    probed = 0

    try:
        from snmp_client import snmp_walk  # optional zero-dep stdlib module in repo
    except Exception:
        snmp_walk = None

    # 1a. Active SNMP LLDP-MIB walk on switches/routers
    if snmp_walk:
        infra = [n for n in nodes if n.get("category") in ("switch", "router", "ap", "unmanaged_switch") and (n.get("ip") or (n.get("ips") or []))]
        for sw in infra[:12]:
            ip_s = str(sw.get("ip") or (sw.get("ips") or [""])[0]).strip()
            if not ip_s:
                continue
            probed += 1
            try:
                # lldpRemSysName = 1.0.8802.1.1.2.1.4.1.1.9
                rem_names = snmp_walk(ip_s, community, "1.0.8802.1.1.2.1.4.1.1.9", timeout=1.2) or []
                for oid, val in rem_names:
                    v = str(val or "").strip()
                    target = by_name.get(v.lower()) or by_name.get(v.split(".")[0].lower()) or by_ip.get(v)
                    if target and target.get("id") != sw.get("id"):
                        pair = tuple(sorted((str(sw["id"]), str(target["id"]))))
                        parts = str(oid).split(".")
                        local_port = f"Port {parts[-2]}" if len(parts) >= 2 and parts[-2].isdigit() else ""
                        discovered.append({
                            "srcId": str(sw["id"]),
                            "srcLabel": str(sw.get("label") or sw.get("name") or sw["id"]),
                            "dstId": str(target["id"]),
                            "dstLabel": str(target.get("label") or target.get("name") or target["id"]),
                            "srcPort": local_port,
                            "protocol": "LLDP",
                            "alreadyExists": pair in existing_pairs,
                        })
            except Exception:
                pass

    # 1b. Topology uplink/parent metadata heuristic (unwired nodes sharing uplinkId or switchPort)
    for n in nodes:
        nid = str(n.get("id") or "")
        up = str(n.get("uplinkId") or n.get("parentId") or "").strip()
        if nid and up and up != nid:
            dst = next((x for x in nodes if str(x.get("id")) == up), None)
            if dst:
                pair = tuple(sorted((nid, up)))
                if pair not in existing_pairs:
                    discovered.append({
                        "srcId": up,
                        "srcLabel": str(dst.get("label") or dst.get("name") or up),
                        "dstId": nid,
                        "dstLabel": str(n.get("label") or n.get("name") or nid),
                        "srcPort": str(n.get("switchPort") or ""),
                        "protocol": "Metadata",
                        "alreadyExists": False,
                    })

    # Deduplicate
    seen_p = set()
    unique = []
    for d in discovered:
        k = (d["srcId"], d["dstId"])
        if k not in seen_p:
            seen_p.add(k)
            unique.append(d)

    return {"ok": True, "probedSwitches": probed, "links": unique}


def apply_discovered_links(topology: dict[str, Any], to_add: list[dict[str, Any]]) -> dict[str, Any]:
    links = topology.setdefault("links", [])
    existing = {tuple(sorted((str(lk.get("from") or ""), str(lk.get("to") or "")))) for lk in links}
    added = 0
    for item in to_add or []:
        src = str(item.get("srcId") or "").strip()
        dst = str(item.get("dstId") or "").strip()
        if not src or not dst or src == dst:
            continue
        pair = tuple(sorted((src, dst)))
        if pair in existing:
            continue
        lk: dict[str, Any] = {
            "from": src,
            "to": dst,
            "type": "ethernet",
            "label": f"{item.get('protocol', 'LLDP')} {item.get('srcPort', '')}".strip(),
        }
        if item.get("srcPort"):
            lk["srcPort"] = str(item["srcPort"])
        links.append(lk)
        existing.add(pair)
        added += 1
    return {"ok": True, "added": added, "totalLinks": len(links)}


# ── 2. Built-in /status Page & Uptime Kuma Sync ──────────────────────────────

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
        "title": str(sp.get("title") or "LAN NOC System Status"),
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


def fetch_uptime_kuma(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    if not cfg.get("kumaEnabled"):
        return {"ok": True, "enabled": False, "monitors": []}
    base = str(cfg.get("kumaUrl") or "").rstrip("/")
    slug = str(cfg.get("kumaSlug") or "").strip("/")
    if not base or not slug:
        return {"ok": True, "enabled": True, "configured": False, "monitors": []}
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req1 = urllib.request.Request(f"{base}/api/status-page/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    req2 = urllib.request.Request(f"{base}/api/status-page/heartbeat/{urllib.parse.quote(slug)}", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req1, timeout=10, context=ctx if base.startswith("https://") else None) as r1:
        meta = json.loads(r1.read().decode("utf-8", errors="replace"))
    with urllib.request.urlopen(req2, timeout=10, context=ctx if base.startswith("https://") else None) as r2:
        hb = json.loads(r2.read().decode("utf-8", errors="replace"))
    hb_list = hb.get("heartbeatList") or {}
    uptime_list = hb.get("uptimeList") or {}
    monitors = []
    for grp in meta.get("publicGroupList") or []:
        for m in grp.get("monitorList") or []:
            mid = str(m.get("id"))
            beats = hb_list.get(mid) or []
            last = beats[-1] if beats else {}
            up24 = uptime_list.get(f"{mid}_24")
            monitors.append({
                "id": mid,
                "name": m.get("name") or f"Monitor #{mid}",
                "group": grp.get("name") or "",
                "up": int(last.get("status", 0)) == 1 if last else None,
                "pingMs": last.get("ping"),
                "uptime24Pct": round(float(up24) * 100.0, 2) if up24 is not None else None,
            })
    return {"ok": True, "enabled": True, "configured": True, "monitors": monitors}


def build_status_page_data(saved: dict[str, Any], topology: dict[str, Any], data_dir: pathlib.Path) -> dict[str, Any]:
    cfg = get_status_page_config(saved)
    nodes = (topology or {}).get("nodes") or []
    critical = [n for n in nodes if n.get("critical") or n.get("category") in ("router", "modem", "switch", "server")]
    if not critical:
        critical = nodes[:20]
    items = []
    down_cnt = 0
    for n in critical[:30]:
        up = bool(n.get("online"))
        if not up:
            down_cnt += 1
        items.append({
            "name": str(n.get("label") or n.get("name") or n.get("id") or "?"),
            "category": str(n.get("category") or "device"),
            "room": str(n.get("room") or ""),
            "online": up,
            "pingMs": n.get("pingMs"),
        })
    kuma_monitors = []
    if cfg.get("kumaEnabled"):
        try:
            kuma_monitors = fetch_uptime_kuma(saved).get("monitors") or []
        except Exception:
            pass
    incidents = []
    inc_path = data_dir / "incidents.json"
    if inc_path.is_file():
        try:
            raw_inc = json.loads(inc_path.read_text(encoding="utf-8"))
            if isinstance(raw_inc, list):
                incidents = raw_inc[:5]
        except Exception:
            pass
    return {
        "ok": True,
        "title": cfg["title"],
        "overall": "degraded" if down_cnt > 0 else "operational",
        "onlineCount": len(items) - down_cnt,
        "totalCount": len(items),
        "services": items,
        "kumaMonitors": kuma_monitors,
        "incidents": incidents,
        "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def render_status_page_html(data: dict[str, Any]) -> str:
    title = html.escape(str(data.get("title") or "LAN NOC System Status"))
    ok = data.get("overall") == "operational"
    banner_bg = "rgba(34,197,94,0.14)" if ok else "rgba(239,68,68,0.14)"
    banner_col = "#4ade80" if ok else "#f87171"
    banner_txt = "All Systems Operational" if ok else f"Partial Outage ({data.get('totalCount', 0) - data.get('onlineCount', 0)} down)"
    rows = []
    for s in data.get("services") or []:
        st_col = "#22c55e" if s["online"] else "#ef4444"
        st_txt = "Operational" if s["online"] else "Offline"
        ms_txt = f"{s['pingMs']} ms" if s.get("pingMs") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(s["name"])}</b> <span class="muted">{html.escape(s["room"])}</span></div>'
            f'<div class="right"><span class="muted">{html.escape(ms_txt)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {st_txt}</span></div></div>'
        )
    for km in data.get("kumaMonitors") or []:
        st_col = "#22c55e" if km.get("up") else "#ef4444"
        up_s = f"{km['uptime24Pct']}%" if km.get("uptime24Pct") is not None else ""
        rows.append(
            f'<div class="row"><div><b>{html.escape(str(km.get("name")))}</b> <span class="muted">Uptime Kuma</span></div>'
            f'<div class="right"><span class="muted">{html.escape(up_s)}</span><span class="pill" style="color:{st_col};border-color:{st_col}">● {"Up" if km.get("up") else "Down"}</span></div></div>'
        )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="30">
<title>{title}</title>
<style>
  body{{margin:0;background:#0f1115;color:#e5e7eb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
  .wrap{{max-width:780px;margin:32px auto;padding:0 16px}}
  .banner{{padding:16px 20px;border-radius:12px;background:{banner_bg};border:1px solid {banner_col};color:{banner_col};font-weight:700;font-size:17px;display:flex;justify-content:space-between;align-items:center}}
  .card{{margin-top:16px;background:#161922;border:1px solid #262b38;border-radius:12px;overflow:hidden}}
  .row{{display:flex;justify-content:space-between;align-items:center;padding:11px 16px;border-bottom:1px solid #262b38;font-size:13.5px}}
  .row:last-child{{border-bottom:none}}
  .right{{display:flex;align-items:center;gap:10px}}
  .muted{{color:#94a3b8;font-size:12px}}
  .pill{{font-size:11.5px;padding:2px 9px;border-radius:999px;border:1px solid;font-weight:600}}
  .foot{{margin-top:14px;text-align:center;color:#64748b;font-size:12px}}
</style></head><body><div class="wrap">
  <h1 style="margin:0 0 14px;font-size:22px">🗺️ {title}</h1>
  <div class="banner"><span>{banner_txt}</span><span style="font-size:13px">{data.get('onlineCount',0)} / {data.get('totalCount',0)} online</span></div>
  <div class="card">{''.join(rows) or '<div class="row"><span class="muted">No monitored services yet.</span></div>'}</div>
  <div class="foot">Powered by LAN NOC · Updated {html.escape(str(data.get('updatedAt') or ''))} · Auto-refreshes every 30s</div>
</div></body></html>"""


# ── 3. Oxidized-Lite Config Diff Viewer ──────────────────────────────────────

def _load_config_backups(data_dir: pathlib.Path) -> dict[str, list[dict[str, Any]]]:
    p = data_dir / "config_backups.json"
    if not p.is_file():
        return {}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def list_and_diff_configs(data_dir: pathlib.Path, device_id: str = "", idx_a: int = 1, idx_b: int = 0) -> dict[str, Any]:
    store = _load_config_backups(data_dir)
    devices = [{"id": k, "count": len(v)} for k, v in sorted(store.items()) if isinstance(v, list) and v]
    if not device_id and devices:
        device_id = devices[0]["id"]
    snaps = store.get(device_id) or []
    diff_lines: list[str] = []
    if len(snaps) >= 2:
        a = snaps[min(max(0, idx_a), len(snaps) - 1)]
        b = snaps[min(max(0, idx_b), len(snaps) - 1)]
        txt_a = str(a.get("config") or a.get("content") or "").splitlines()
        txt_b = str(b.get("config") or b.get("content") or "").splitlines()
        diff_lines = list(difflib.unified_diff(
            txt_a, txt_b,
            fromfile=str(a.get("ts") or f"snap-{idx_a}"),
            tofile=str(b.get("ts") or f"snap-{idx_b}"),
            lineterm="",
        ))[:400]
    elif len(snaps) == 1:
        diff_lines = [f"  {ln}" for ln in str(snaps[0].get("config") or snaps[0].get("content") or "").splitlines()[:120]]
    return {
        "ok": True,
        "devices": devices,
        "deviceId": device_id,
        "snapshots": [{"idx": i, "ts": s.get("ts") or f"#{i}", "size": len(str(s.get("config") or s.get("content") or ""))} for i, s in enumerate(snaps[:20])],
        "diff": diff_lines,
    }


def save_manual_config_snapshot(data_dir: pathlib.Path, device_id: str, content: str) -> dict[str, Any]:
    did = str(device_id or "").strip()
    if not did or not content.strip():
        raise ValueError("Device name/ID and config text are required")
    store = _load_config_backups(data_dir)
    arr = list(store.get(did) or [])
    arr.insert(0, {
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "config": content,
    })
    store[did] = arr[:20]
    (data_dir / "config_backups.json").write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "deviceId": did, "count": len(store[did])}


# ── 4. BGP / OSPF & Multi-Cloud VPN Tunnel Summary ───────────────────────────

def build_routing_tunnels_overview(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    tunnels: list[dict[str, Any]] = []
    # Check configured cloud & VPN integrations
    az = (saved or {}).get("azure") or {}
    if az.get("enabled"):
        tunnels.append({"provider": "Azure", "name": "Azure S2S VPN / ExpressRoute", "state": "configured", "detail": az.get("subscriptionId") or "Subscription"})
    gcp = (saved or {}).get("gcp") or {}
    if gcp.get("enabled"):
        tunnels.append({"provider": "GCP", "name": "Google Cloud VPN", "state": "configured", "detail": gcp.get("projectId") or "Project"})
    v33 = (saved or {}).get("v33Cloud") or {}
    if (v33.get("aws") or {}).get("enabled"):
        tunnels.append({"provider": "AWS", "name": "AWS Site-to-Site VPN", "state": "configured", "detail": (v33.get("aws") or {}).get("region") or "eu-north-1"})
    if (v33.get("cloudflare") or {}).get("enabled"):
        tunnels.append({"provider": "Cloudflare", "name": "Cloudflare Zero Trust Tunnels", "state": "configured", "detail": "cloudflared"})
    vpn = (saved or {}).get("vpnMesh") or {}
    if vpn.get("enabled"):
        tunnels.append({"provider": str(vpn.get("provider") or "Tailscale").title(), "name": "Live VPN Mesh", "state": "configured", "detail": vpn.get("tailnet") or "Mesh"})
    fw = (saved or {}).get("routerFirewall") or {}
    if fw.get("enabled"):
        tunnels.append({"provider": str(fw.get("platform") or "Router").upper(), "name": f"BGP/OSPF Gateway ({fw.get('host') or ''})", "state": "configured", "detail": "Active API"})

    # Also include any topology links marked as vpn / wan / bgp
    for lk in (topology or {}).get("links") or []:
        ltype = str(lk.get("type") or "").lower()
        if any(k in ltype for k in ("vpn", "wan", "bgp", "ospf", "tunnel")):
            tunnels.append({
                "provider": ltype.upper(),
                "name": f"{lk.get('from', '?')} ↔ {lk.get('to', '?')}",
                "state": "up",
                "detail": str(lk.get("label") or ""),
            })
    return {"ok": True, "tunnels": tunnels[:30]}


# ── 5. Interactive Patch-Panel & QR Cable Label Matrix ───────────────────────

def build_port_matrix(topology: dict[str, Any]) -> dict[str, Any]:
    nodes = (topology or {}).get("nodes") or []
    links = (topology or {}).get("links") or []
    by_id = {str(n.get("id")): n for n in nodes if n.get("id")}
    rows: list[dict[str, Any]] = []
    # Cables only: Wi-Fi, mesh backhaul, virtual and Zigbee/Matter links are not something you label.
    wireless = ("wifi", "wireless", "wlan", "backhaul", "mesh", "virtual", "vpn", "zigbee", "matter", "thread", "bluetooth", "ble", "zwave", "z-wave")
    import hashlib as _hl
    for lk in links:
        if str(lk.get("type") or "ethernet").strip().lower() in wireless:
            continue
        src_id = str(lk.get("from") or lk.get("source") or "")
        dst_id = str(lk.get("to") or lk.get("target") or "")
        sn = by_id.get(src_id) or {}
        dn = by_id.get(dst_id) or {}
        # Stable id: it was the link's position in the list, so adding or removing a link renumbered printed labels.
        ends = sorted([f"{src_id}:{lk.get('srcPort') or ''}", f"{dst_id}:{lk.get('dstPort') or ''}"])
        cable_id = str(lk.get("cableId") or "").strip() or "CBL-" + _hl.sha1("|".join(ends).encode("utf-8")).hexdigest()[:6].upper()
        rows.append({
            "cableId": cable_id,
            "srcId": src_id,
            "srcName": str(sn.get("label") or sn.get("name") or src_id),
            "srcPort": str(lk.get("srcPort") or "—"),
            "dstId": dst_id,
            "dstName": str(dn.get("label") or dn.get("name") or dst_id),
            "dstPort": str(lk.get("dstPort") or "—"),
            "dstIp": str(dn.get("ip") or ((dn.get("ips") or [""])[0])),
            "type": str(lk.get("type") or "ethernet"),
            "vlan": str(lk.get("vlan") or dn.get("vlan") or ""),
            "online": dn.get("online") if isinstance(dn.get("online"), bool) else None,
        })
    rows.sort(key=lambda r: (r["srcName"].lower(), r["srcPort"], r["dstName"].lower()))
    return {"ok": True, "rows": rows}


def qr_svg(text: str, px: int = 84) -> str:
    """A real, scannable QR code (byte mode, ECC L) as SVG with the standard 4-module quiet zone."""
    from lanmap_v52_guest_delivery import encode_qr_matrix
    m = encode_qr_matrix(str(text or ""))
    n = len(m) + 8
    cells = "".join(f'<rect x="{c + 4}" y="{r + 4}" width="1" height="1"/>' for r, row in enumerate(m) for c, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><g fill="#000">{cells}</g></svg>')
