"""LAN NOC v4.7 / Phase 14.1 Backend Features:
1. Dual / Multi-ISP Redundant WAN Manager (config, independent TCP/ICMP probes, failover state, per-carrier SLA)
2. Automatic Animated SVG Replay Clip Generator (zero-ffmpeg lightweight incident synopsis attachment)
3. Enterprise Multi-Site / Multi-Floor / Dual-WAN Demo Topology Builder
"""
from __future__ import annotations

import datetime
import html
import socket
import time
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_MULTI_WAN: Dict[str, Any] = {
    "enabled": False,
    "failoverAlert": True,
    "attachReplayClip": False,
    "replayClipHours": 6,
    "isps": [],
    "history": [],
    "lastProbeTs": "",
    "activePrimaryId": "",
    "failoverActive": False,
}


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def get_multi_wan_config(settings: Dict[str, Any]) -> Dict[str, Any]:
    raw = settings.get("multiWan") if isinstance(settings.get("multiWan"), dict) else {}
    out = dict(DEFAULT_MULTI_WAN)
    out.update(raw)
    isps = out.get("isps")
    out["isps"] = [x for x in isps if isinstance(x, dict)] if isinstance(isps, list) else []
    hist = out.get("history")
    out["history"] = [x for x in hist if isinstance(x, dict)][-200:] if isinstance(hist, list) else []
    return out


def save_multi_wan_config(settings: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_multi_wan_config(settings)
    if "enabled" in payload:
        cur["enabled"] = bool(payload.get("enabled"))
    if "failoverAlert" in payload:
        cur["failoverAlert"] = bool(payload.get("failoverAlert"))
    if "attachReplayClip" in payload:
        cur["attachReplayClip"] = bool(payload.get("attachReplayClip"))
    if "replayClipHours" in payload:
        try:
            cur["replayClipHours"] = max(1, min(24, int(payload.get("replayClipHours") or 6)))
        except Exception:
            cur["replayClipHours"] = 6
    if isinstance(payload.get("isps"), list):
        cleaned: List[Dict[str, Any]] = []
        for idx, item in enumerate(payload["isps"][:12]):
            if not isinstance(item, dict):
                continue
            isp_id = str(item.get("id") or f"isp-{idx + 1}").strip()[:40]
            name = str(item.get("name") or f"ISP {idx + 1}").strip()[:80]
            carrier = str(item.get("carrier") or "").strip()[:80]
            role = str(item.get("role") or ("primary" if idx == 0 else "backup")).strip().lower()
            if role not in ("primary", "backup", "active-active", "lte-5g"):
                role = "primary" if idx == 0 else "backup"
            probe_host = str(item.get("probeHost") or "1.1.1.1").strip()[:120]
            try:
                probe_port = max(1, min(65535, int(item.get("probePort") or 443)))
            except Exception:
                probe_port = 443
            site = str(item.get("site") or "").strip()[:80]
            bandwidth = str(item.get("bandwidth") or "").strip()[:40]
            prev = next((x for x in cur["isps"] if x.get("id") == isp_id), {})
            cleaned.append({
                "id": isp_id,
                "name": name,
                "carrier": carrier,
                "role": role,
                "probeHost": probe_host,
                "probePort": probe_port,
                "site": site,
                "bandwidth": bandwidth,
                "online": prev.get("online"),
                "latencyMs": prev.get("latencyMs"),
                "jitterMs": prev.get("jitterMs"),
                "lossPct": prev.get("lossPct", 0.0),
                "slaPct": prev.get("slaPct", 100.0),
                "checks": int(prev.get("checks") or 0),
                "okChecks": int(prev.get("okChecks") or 0),
                "lastCheck": prev.get("lastCheck", ""),
            })
        cur["isps"] = cleaned
    settings["multiWan"] = cur
    return cur


def _tcp_probe_once(host: str, port: int, timeout: float = 1.8) -> Optional[float]:
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None


def probe_multi_wan(cfg: Dict[str, Any], probe_fn=None) -> Dict[str, Any]:
    """Probe every configured ISP uplink independently (3 samples for jitter/loss) and evaluate failover."""
    fn = probe_fn or _tcp_probe_once
    isps = cfg.get("isps") if isinstance(cfg.get("isps"), list) else []
    now = _now_iso()
    results: List[Dict[str, Any]] = []
    primary_down = False
    backup_up = False
    active_id = ""

    for isp in isps:
        if not isinstance(isp, dict):
            continue
        host = str(isp.get("probeHost") or "").strip()
        port = int(isp.get("probePort") or 443)
        samples: List[float] = []
        attempts = 3
        if host:
            for _ in range(attempts):
                ms = fn(host, port, 1.5)
                if ms is not None:
                    samples.append(float(ms))
        ok = len(samples) > 0
        avg_ms = round(sum(samples) / len(samples), 1) if samples else None
        jitter_ms = round(max(samples) - min(samples), 1) if len(samples) >= 2 else (0.0 if samples else None)
        loss_pct = round(((attempts - len(samples)) / attempts) * 100.0, 1)

        checks = int(isp.get("checks") or 0) + 1
        ok_checks = int(isp.get("okChecks") or 0) + (1 if ok else 0)
        sla_pct = round((ok_checks / max(1, checks)) * 100.0, 2)

        updated = dict(isp)
        updated.update({
            "online": ok,
            "latencyMs": avg_ms,
            "jitterMs": jitter_ms,
            "lossPct": loss_pct,
            "checks": checks,
            "okChecks": ok_checks,
            "slaPct": sla_pct,
            "lastCheck": now,
        })
        results.append(updated)

        role = str(updated.get("role") or "primary").lower()
        if role == "primary":
            if ok and not active_id:
                active_id = updated["id"]
            elif not ok:
                primary_down = True
        else:
            if ok:
                backup_up = True
                if not active_id:
                    active_id = updated["id"]

    failover_active = bool(primary_down and backup_up)
    cfg["isps"] = results
    cfg["lastProbeTs"] = now
    cfg["activePrimaryId"] = active_id
    cfg["failoverActive"] = failover_active

    hist = list(cfg.get("history") or [])
    hist.append({
        "ts": now,
        "failover": failover_active,
        "upCount": sum(1 for x in results if x.get("online")),
        "total": len(results),
        "latencies": {x["id"]: x.get("latencyMs") for x in results},
    })
    cfg["history"] = hist[-200:]
    return {
        "ok": True,
        "lastProbeTs": now,
        "failoverActive": failover_active,
        "activePrimaryId": active_id,
        "isps": results,
    }


def generate_replay_clip_svg(topology: Dict[str, Any], events: List[Dict[str, Any]], hours: int = 6) -> Dict[str, Any]:
    """Generate a lightweight, zero-dependency animated SVG incident timeline clip for email/webhook reports."""
    hours = max(1, min(24, int(hours or 6)))
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict)]
    links = [l for l in (topology.get("links") or []) if isinstance(l, dict)]
    now_ts = time.time()
    cutoff = now_ts - hours * 3600

    recent_events: List[Dict[str, Any]] = []
    for ev in (events or []):
        if not isinstance(ev, dict):
            continue
        ts_raw = str(ev.get("ts") or "")
        try:
            ts_val = datetime.datetime.fromisoformat(ts_raw.replace("Z", "+00:00")).timestamp()
        except Exception:
            ts_val = now_ts
        if ts_val >= cutoff:
            recent_events.append({
                "ts": ts_raw,
                "nodeId": str(ev.get("nodeId") or ""),
                "label": str(ev.get("label") or ev.get("nodeId") or "Network"),
                "kind": str(ev.get("kind") or "event"),
                "detail": str(ev.get("detail") or ""),
            })
    recent_events = recent_events[-12:]

    W, H = 840, 420
    # Normalize node positions to fit [40..800] x [64..320]
    xs = [float(n.get("x") or 0) for n in nodes] or [0.0]
    ys = [float(n.get("y") or 0) for n in nodes] or [0.0]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1.0, max_x - min_x)
    span_y = max(1.0, max_y - min_y)

    pos: Dict[str, Tuple[float, float]] = {}
    for idx, n in enumerate(nodes[:60]):
        nid = str(n.get("id") or f"n{idx}")
        nx = 56.0 + ((float(n.get("x") or 0) - min_x) / span_x) * (W - 112.0)
        ny = 72.0 + ((float(n.get("y") or 0) - min_y) / span_y) * 220.0
        pos[nid] = (round(nx, 1), round(ny, 1))

    offline_ids = {ev["nodeId"] for ev in recent_events if ev["kind"] in ("offline", "critical_offline", "wan_down")}

    svg_lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<rect width="100%" height="100%" fill="#0b101b" rx="12"/>',
        '<rect x="0" y="0" width="100%" height="44" fill="#111827"/>',
        f'<text x="16" y="27" fill="#38bdf8" font-family="system-ui,sans-serif" font-size="14" font-weight="700">LAN NOC — Incident Replay Clip ({hours}h)</text>',
        f'<text x="{W - 16}" y="27" text-anchor="end" fill="#94a3b8" font-family="monospace" font-size="12">{html.escape(_now_iso())}</text>',
    ]

    for lk in links[:120]:
        a = pos.get(str(lk.get("source") or lk.get("from") or ""))
        b = pos.get(str(lk.get("target") or lk.get("to") or ""))
        if a and b:
            svg_lines.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#334155" stroke-width="1.5" opacity="0.8"/>')

    for n in nodes[:60]:
        nid = str(n.get("id") or "")
        p = pos.get(nid)
        if not p:
            continue
        is_down = (n.get("online") is False) or (nid in offline_ids)
        col = "#ef4444" if is_down else "#22c55e"
        lbl = html.escape(str(n.get("label") or nid)[:18])
        pulse = '<animate attributeName="r" values="7;11;7" dur="1.6s" repeatCount="indefinite"/>' if is_down else ""
        svg_lines.append(f'<circle cx="{p[0]}" cy="{p[1]}" r="7" fill="{col}" stroke="#0f172a" stroke-width="2">{pulse}</circle>')
        svg_lines.append(f'<text x="{p[0]}" y="{p[1] + 19}" text-anchor="middle" fill="#e2e8f0" font-family="system-ui,sans-serif" font-size="10">{lbl}</text>')

    # Bottom event ticker panel
    svg_lines.append(f'<rect x="14" y="{H - 96}" width="{W - 28}" height="82" rx="8" fill="#111827" stroke="#243049"/>')
    if recent_events:
        for i, ev in enumerate(recent_events[-3:]):
            ey = H - 74 + i * 22
            bad = ev["kind"] in ("offline", "critical_offline", "wan_down", "service_down")
            ec = "#f87171" if bad else "#34d399"
            txt = html.escape(f"[{ev['kind'].upper()}] {ev['label']} — {ev['detail'] or ev['ts']}"[:92])
            svg_lines.append(f'<text x="26" y="{ey}" fill="{ec}" font-family="monospace" font-size="11">{txt}</text>')
    else:
        svg_lines.append(f'<text x="26" y="{H - 52}" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="12">No outage or recovery events recorded in the last {hours}h window.</text>')

    # Animated progress bar along bottom edge
    svg_lines.append(f'<rect x="0" y="{H - 5}" width="0" height="5" fill="#38bdf8"><animate attributeName="width" from="0" to="{W}" dur="6s" repeatCount="indefinite"/></rect>')
    svg_lines.append("</svg>")

    svg_str = "\n".join(svg_lines)
    return {
        "ok": True,
        "format": "image/svg+xml",
        "filename": f"lannoc-incident-replay-{hours}h.svg",
        "eventCount": len(recent_events),
        "nodeCount": len(nodes),
        "svg": svg_str,
    }


def _make_demo_floorplan_svg(title: str, rooms: list[tuple[str, int, int, int, int]]) -> str:
    import urllib.parse
    rects = []
    for rname, rx, ry, rw, rh in rooms:
        rects.append(
            f"<rect x='{rx}' y='{ry}' width='{rw}' height='{rh}' fill='none' stroke='#38bdf8' stroke-width='2' stroke-opacity='0.55'/>"
            f"<text x='{rx + 14}' y='{ry + 24}' fill='#94a3b8' font-family='sans-serif' font-size='14' font-weight='600'>{rname}</text>"
        )
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='1100' height='680' viewBox='0 0 1100 680'>"
        "<rect width='1100' height='680' fill='#0b1220'/>"
        "<rect x='24' y='24' width='1052' height='632' rx='10' fill='none' stroke='#38bdf8' stroke-width='3' stroke-opacity='0.7'/>"
        f"<text x='44' y='56' fill='#38bdf8' font-family='sans-serif' font-size='18' font-weight='700'>{title}</text>"
        + "".join(rects)
        + "</svg>"
    )
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


def build_enterprise_demo_topology() -> Dict[str, Any]:
    """Build a rich Enterprise Multi-Site, Multi-Floor, Dual-WAN demo topology with per-floor blueprints."""
    now = _now_iso()
    nodes = [
        # Floor B1 — Basement Power, UPS & Backup Vault (HQ Tower)
        {"id": "ent-b1-sw", "label": "HQ-B1-VAULT-SW01", "category": "switch", "icon": "switch", "ip": "10.10.5.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.5, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 260, "y": 240},
        {"id": "ent-b1-ups", "label": "APC-Symmetra-UPS-01", "category": "ups", "icon": "ups", "ip": "10.10.5.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "APC Symmetra LX", "x": 140, "y": 380},
        {"id": "ent-b1-ap", "label": "AP-B1-Vault", "category": "ap", "icon": "wifi", "ip": "10.10.5.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.2, "vendor": "Zyxel WBE660S", "x": 420, "y": 360},
        # Dual-WAN ISPs at HQ Campus (1F)
        {"id": "ent-wan-1", "label": "ISP-1 Primary Fiber (10G)", "category": "router", "icon": "globe", "ip": "203.0.113.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 3.2, "vendor": "Telia Carrier Fiber", "x": 220, "y": 80},
        {"id": "ent-wan-2", "label": "ISP-2 Backup 5G/Fiber (1G)", "category": "router", "icon": "globe", "ip": "198.51.100.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 14.8, "vendor": "Elisa Business 5G", "x": 540, "y": 80},
        # HQ Core Firewall, Core Switch, Servers & Lobby AP (Floor 1F MDF)
        {"id": "ent-fw-hq", "label": "HQ-FW-01 (HA Firewall)", "category": "router", "icon": "firewall", "ip": "10.10.0.1", "mac": "00:1B:21:AA:01:01", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.6, "vendor": "OPNsense / Fortinet HA", "x": 380, "y": 180},
        {"id": "ent-core-1", "label": "HQ-CORE-SW01 (40G L3)", "category": "switch", "icon": "switch", "ip": "10.10.0.2", "mac": "00:1B:21:AA:01:02", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.4, "vendor": "Aruba CX 8325", "portCount": 24, "x": 380, "y": 300},
        {"id": "ent-srv-pve1", "label": "PVE-Cluster-01", "category": "server", "icon": "proxmox", "ip": "10.10.10.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.7, "vendor": "HPE ProLiant DL380", "x": 140, "y": 290},
        {"id": "ent-srv-nas", "label": "TrueNAS-Enterprise-SAN", "category": "server", "icon": "nas", "ip": "10.10.10.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "TrueNAS SCALE", "x": 140, "y": 410},
        {"id": "ent-ap-1f", "label": "AP-1F-Lobby (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.10.30", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "1F Reception Lobby", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Zyxel WBE660S", "x": 680, "y": 360},
        # Floor 2F Access Switch + 2 APs + Workstations
        {"id": "ent-sw-2f", "label": "HQ-IDF-2F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.20.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.9, "vendor": "Aruba 6200F 48G", "portCount": 48, "x": 380, "y": 240},
        {"id": "ent-ap-2f", "label": "AP-2F-East (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.3, "vendor": "Zyxel WBE660S", "x": 220, "y": 420},
        {"id": "ent-ap-2f-w", "label": "AP-2F-West (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.4, "vendor": "Zyxel WBE660S", "x": 760, "y": 420},
        {"id": "ent-ws-2f-1", "label": "ENG-WS-01 (Workstation)", "category": "pc", "icon": "pc", "ip": "10.10.20.101", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Dell Precision", "x": 380, "y": 480},
        {"id": "ent-ws-2f-2", "label": "ENG-LAPTOP-02", "category": "pc", "icon": "laptop", "ip": "10.10.20.102", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 2.4, "vendor": "Lenovo ThinkPad", "x": 580, "y": 480},
        # Floor 3F Executive Switch + AP + Conference TV (1 offline device for alert dot demo)
        {"id": "ent-sw-3f", "label": "HQ-IDF-3F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.30.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Executive", "vlan": "30", "critical": True, "confirmed": True, "online": True, "latencyMs": 1.0, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 420, "y": 220},
        {"id": "ent-ap-3f", "label": "AP-3F-Boardroom", "category": "ap", "icon": "wifi", "ip": "10.10.30.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": True, "latencyMs": 1.5, "vendor": "Zyxel WBE660S", "x": 320, "y": 410},
        {"id": "ent-tv-3f", "label": "Boardroom-Display-4K", "category": "media", "icon": "tv", "ip": "10.10.30.55", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": False, "vendor": "Samsung Signage", "x": 700, "y": 410},
        # Branch Office Site — Tampere Branch (1F & 2F)
        {"id": "ent-br-fw", "label": "BRANCH-GW-01 (SD-WAN)", "category": "router", "icon": "router", "ip": "10.20.0.1", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 8.4, "vendor": "MikroTik CCR2004", "x": 280, "y": 180},
        {"id": "ent-br-sw", "label": "BRANCH-SW-1F (24P)", "category": "switch", "icon": "switch", "ip": "10.20.0.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "confirmed": True, "online": True, "latencyMs": 8.9, "vendor": "MikroTik CRS326", "portCount": 24, "x": 460, "y": 290},
        {"id": "ent-br-ap1", "label": "AP-BRANCH-1F-Reception", "category": "ap", "icon": "wifi", "ip": "10.20.0.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.1, "vendor": "Ubiquiti U7 Pro", "x": 700, "y": 320},
        {"id": "ent-br-pc", "label": "BRANCH-POS-01", "category": "pc", "icon": "pc", "ip": "10.20.0.50", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.3, "vendor": "HP EliteDesk", "x": 520, "y": 460},
        {"id": "ent-br-sw2", "label": "BRANCH-SW-2F (PoE+)", "category": "switch", "icon": "switch", "ip": "10.20.2.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.5, "vendor": "MikroTik CRS328", "portCount": 24, "x": 380, "y": 240},
        {"id": "ent-br-ap2", "label": "AP-BRANCH-2F-Office", "category": "ap", "icon": "wifi", "ip": "10.20.2.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.8, "vendor": "Ubiquiti U7 Pro", "x": 660, "y": 380},
    ]
    links = [
        {"source": "ent-wan-1", "target": "ent-fw-hq", "type": "wan", "speed": "10G", "confirmed": True},
        {"source": "ent-wan-2", "target": "ent-fw-hq", "type": "wan", "speed": "1G", "confirmed": True},
        {"source": "ent-fw-hq", "target": "ent-core-1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-b1-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"source": "ent-b1-sw", "target": "ent-b1-ups", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"source": "ent-b1-sw", "target": "ent-b1-ap", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-srv-pve1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-srv-nas", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-ap-1f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-sw-2f", "type": "optical", "speed": "10G", "confirmed": True},
        {"source": "ent-sw-2f", "target": "ent-ap-2f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-sw-2f", "target": "ent-ap-2f-w", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-sw-2f", "target": "ent-ws-2f-1", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"source": "ent-sw-2f", "target": "ent-ws-2f-2", "type": "wifi", "speed": "1G", "confirmed": True},
        {"source": "ent-core-1", "target": "ent-sw-3f", "type": "optical", "speed": "10G", "confirmed": True},
        {"source": "ent-sw-3f", "target": "ent-ap-3f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-sw-3f", "target": "ent-tv-3f", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"source": "ent-fw-hq", "target": "ent-br-fw", "type": "vpn", "speed": "1G", "confirmed": True},
        {"source": "ent-br-fw", "target": "ent-br-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"source": "ent-br-sw", "target": "ent-br-ap1", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"source": "ent-br-sw", "target": "ent-br-pc", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"source": "ent-br-sw", "target": "ent-br-sw2", "type": "optical", "speed": "10G", "confirmed": True},
        {"source": "ent-br-sw2", "target": "ent-br-ap2", "type": "poe", "speed": "2.5G", "confirmed": True},
    ]
    floorplans = {
        "HQ Tower · B1": {
            "url": _make_demo_floorplan_svg("HQ Tower — B1 Basement & Power Vault", [("Power / UPS Room", 60, 100, 380, 500), ("Cold Backup Vault", 460, 100, 580, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
        "HQ Tower · 1F": {
            "url": _make_demo_floorplan_svg("HQ Tower — 1F MDF Server Room & Lobby", [("MDF Server Room", 60, 100, 460, 500), ("Main Reception Lobby", 540, 100, 500, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
        "HQ Tower · 2F": {
            "url": _make_demo_floorplan_svg("HQ Tower — 2F Engineering & QA Lab", [("Engineering East", 60, 100, 480, 500), ("QA Hardware Lab West", 560, 100, 480, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
        "HQ Tower · 3F": {
            "url": _make_demo_floorplan_svg("HQ Tower — 3F Executive & Boardroom", [("Executive Suites", 60, 100, 460, 500), ("Main Boardroom", 540, 100, 500, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
        "Tampere Branch · 1F": {
            "url": _make_demo_floorplan_svg("Tampere Branch — 1F Reception & Network Closet", [("Branch Closet", 60, 100, 360, 500), ("Customer Reception & POS", 440, 100, 600, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
        "Tampere Branch · 2F": {
            "url": _make_demo_floorplan_svg("Tampere Branch — 2F Open Office", [("Open Office Wing A", 60, 100, 480, 500), ("Meeting & Collaboration Wing B", 560, 100, 480, 500)]),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.4, "visible": True,
        },
    }
    multi_wan_demo = {
        "enabled": True,
        "failoverAlert": True,
        "attachReplayClip": True,
        "replayClipHours": 6,
        "isps": [
            {"id": "isp-1", "name": "HQ Primary Fiber", "carrier": "Telia Carrier", "role": "primary", "probeHost": "1.1.1.1", "probePort": 443, "site": "HQ Campus", "bandwidth": "10 Gbps", "online": True, "latencyMs": 3.2, "jitterMs": 0.4, "lossPct": 0.0, "slaPct": 99.99, "checks": 120, "okChecks": 120, "lastCheck": now},
            {"id": "isp-2", "name": "HQ Backup 5G/Fiber", "carrier": "Elisa Business", "role": "backup", "probeHost": "8.8.8.8", "probePort": 443, "site": "HQ Campus", "bandwidth": "1 Gbps", "online": True, "latencyMs": 14.8, "jitterMs": 1.9, "lossPct": 0.0, "slaPct": 99.92, "checks": 120, "okChecks": 120, "lastCheck": now},
        ],
        "lastProbeTs": now,
        "activePrimaryId": "isp-1",
        "failoverActive": False,
    }
    return {
        "meta": {
            "title": "Enterprise Multi-Site Demo",
            "updatedAt": now,
            "demoProfile": "enterprise",
            "floorplan": floorplans["HQ Tower · 1F"],
            "floorplans": floorplans,
        },
        "nodes": nodes,
        "links": links,
        "multiWan": multi_wan_demo,
    }
