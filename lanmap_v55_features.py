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


def _make_demo_floorplan_svg(
    title: str,
    rooms: list[tuple[str, int, int, int, int, str]],
    doors: list[tuple[int, int, int, str]] | None = None,
    extras: str = "",
) -> str:
    """Generate a rich architectural CAD blueprint SVG encoded as base64 data URL (passes isSafeFloorplanUrl)."""
    import base64
    from xml.sax.saxutils import escape as _x

    # Subtle 40px CAD grid lines
    grid_lines = []
    for gx in range(40, 1100, 40):
        grid_lines.append(f"<line x1='{gx}' y1='80' x2='{gx}' y2='640' stroke='#38bdf8' stroke-width='0.5' stroke-opacity='0.10'/>")
    for gy in range(80, 660, 40):
        grid_lines.append(f"<line x1='30' y1='{gy}' x2='1070' y2='{gy}' stroke='#38bdf8' stroke-width='0.5' stroke-opacity='0.10'/>")

    room_els = []
    for rname, rx, ry, rw, rh, kind in rooms:
        fill = "#0f1e36" if kind in ("mdf", "idf", "vault") else ("#0d182b" if kind == "core" else "#0c1526")
        stroke = "#22d3ee" if kind in ("mdf", "idf", "vault") else "#38bdf8"
        room_els.append(
            f"<rect x='{rx}' y='{ry}' width='{rw}' height='{rh}' fill='{fill}' fill-opacity='0.75' stroke='{stroke}' stroke-width='2.2' stroke-opacity='0.68'/>"
            f"<text x='{rx + 14}' y='{ry + 24}' fill='#e2e8f0' font-family='sans-serif' font-size='13' font-weight='700' opacity='0.88'>{_x(rname)}</text>"
            f"<text x='{rx + 14}' y='{ry + 40}' fill='#64748b' font-family='monospace' font-size='10'>{rw // 20}m × {rh // 20}m</text>"
        )
        # Architectural interior details per room type
        if kind in ("mdf", "vault"):
            # Server rack footprints
            rack_y = ry + 64
            for i in range(max(2, min(5, (rw - 60) // 64))):
                rkx = rx + 26 + i * 64
                room_els.append(
                    f"<rect x='{rkx}' y='{rack_y}' width='46' height='74' rx='3' fill='#1e293b' stroke='#38bdf8' stroke-width='1.2' stroke-opacity='0.7'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 18}' x2='{rkx + 40}' y2='{rack_y + 18}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 36}' x2='{rkx + 40}' y2='{rack_y + 36}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<line x1='{rkx + 6}' y1='{rack_y + 54}' x2='{rkx + 40}' y2='{rack_y + 54}' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.4'/>"
                    f"<text x='{rkx + 23}' y='{rack_y + 69}' text-anchor='middle' fill='#7dd3fc' font-family='monospace' font-size='8'>R{i+1}</text>"
                )
        elif kind == "idf":
            # Compact IDF wall rack + fiber riser symbol
            room_els.append(
                f"<rect x='{rx + 16}' y='{ry + 54}' width='52' height='44' rx='3' fill='#1e293b' stroke='#22d3ee' stroke-width='1.3'/>"
                f"<text x='{rx + 42}' y='{ry + 80}' text-anchor='middle' fill='#67e8f9' font-family='monospace' font-size='9'>IDF</text>"
                f"<circle cx='{rx + rw - 28}' cy='{ry + 76}' r='12' fill='none' stroke='#f59e0b' stroke-width='1.5' stroke-dasharray='3,2'/>"
                f"<text x='{rx + rw - 28}' y='{ry + 80}' text-anchor='middle' fill='#fbbf24' font-family='monospace' font-size='8'>FR</text>"
            )
        elif kind == "core":
            # Elevator & Stairwell hatch
            room_els.append(
                f"<rect x='{rx + 16}' y='{ry + 54}' width='{max(40, rw - 32)}' height='60' fill='none' stroke='#64748b' stroke-width='1.2'/>"
                f"<line x1='{rx + 16}' y1='{ry + 54}' x2='{rx + rw - 16}' y2='{ry + 114}' stroke='#64748b' stroke-width='1' stroke-opacity='0.5'/>"
                f"<line x1='{rx + rw - 16}' y1='{ry + 54}' x2='{rx + 16}' y2='{ry + 114}' stroke='#64748b' stroke-width='1' stroke-opacity='0.5'/>"
            )
            for sy in range(ry + 132, ry + rh - 24, 14):
                room_els.append(f"<line x1='{rx + 18}' y1='{sy}' x2='{rx + rw - 18}' y2='{sy}' stroke='#64748b' stroke-width='1' stroke-opacity='0.45'/>")
        elif kind == "boardroom":
            # Conference table + chairs
            tx, ty = rx + rw // 2 - 110, ry + rh // 2 - 42
            room_els.append(
                f"<rect x='{tx}' y='{ty}' width='220' height='84' rx='26' fill='#162238' stroke='#38bdf8' stroke-width='1.5' stroke-opacity='0.6'/>"
                f"<text x='{tx + 110}' y='{ty + 46}' text-anchor='middle' fill='#94a3b8' font-family='sans-serif' font-size='11'>Conference Table</text>"
            )
        elif kind in ("office", "lab"):
            # Desk / bench bays
            cols = max(1, min(3, (rw - 60) // 120))
            rows = max(1, min(3, (rh - 110) // 95))
            for r_i in range(rows):
                for c_i in range(cols):
                    dx = rx + 34 + c_i * 124
                    dy = ry + 72 + r_i * 96
                    room_els.append(
                        f"<rect x='{dx}' y='{dy}' width='94' height='44' rx='4' fill='#132038' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.38'/>"
                        f"<line x1='{dx}' y1='{dy + 22}' x2='{dx + 94}' y2='{dy + 22}' stroke='#38bdf8' stroke-width='0.7' stroke-opacity='0.28'/>"
                    )
        elif kind == "lobby":
            # Reception desk arc
            room_els.append(
                f"<path d='M {rx + 80} {ry + rh - 110} Q {rx + rw // 2} {ry + rh - 155} {rx + rw - 80} {ry + rh - 110}' fill='none' stroke='#38bdf8' stroke-width='3' stroke-opacity='0.55'/>"
                f"<text x='{rx + rw // 2}' y='{ry + rh - 92}' text-anchor='middle' fill='#94a3b8' font-family='sans-serif' font-size='11'>Reception Counter</text>"
            )

    door_els = []
    for dx, dy, dr, orient in (doors or []):
        if orient == "right":
            door_els.append(f"<path d='M {dx} {dy} L {dx + dr} {dy} A {dr} {dr} 0 0 1 {dx} {dy + dr}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")
        elif orient == "down":
            door_els.append(f"<path d='M {dx} {dy} L {dx} {dy + dr} A {dr} {dr} 0 0 0 {dx + dr} {dy}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")
        else:
            door_els.append(f"<path d='M {dx} {dy} L {dx - dr} {dy} A {dr} {dr} 0 0 0 {dx} {dy + dr}' fill='none' stroke='#38bdf8' stroke-width='1.3' stroke-dasharray='3,2' stroke-opacity='0.7'/>")

    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='1100' height='680' viewBox='0 0 1100 680'>"
        "<rect width='1100' height='680' fill='#09111f'/>"
        + "".join(grid_lines)
        # Double-line exterior architectural shell
        + "<rect x='22' y='22' width='1056' height='636' rx='8' fill='none' stroke='#38bdf8' stroke-width='3.5' stroke-opacity='0.78'/>"
        + "<rect x='28' y='28' width='1044' height='624' rx='6' fill='none' stroke='#38bdf8' stroke-width='1' stroke-opacity='0.35'/>"
        # Header title block & scale bar
        + "<rect x='28' y='28' width='1044' height='46' fill='#0f1c33' fill-opacity='0.85'/>"
        + "<line x1='28' y1='74' x2='1072' y2='74' stroke='#38bdf8' stroke-width='1.2' stroke-opacity='0.5'/>"
        + f"<text x='46' y='57' fill='#38bdf8' font-family='sans-serif' font-size='17' font-weight='700'>{_x(title)}</text>"
        + "<text x='910' y='54' fill='#94a3b8' font-family='monospace' font-size='11'>SCALE 1:200 · N ↑</text>"
        + "<line x1='760' y1='55' x2='860' y2='55' stroke='#38bdf8' stroke-width='2' stroke-opacity='0.7'/>"
        + "<line x1='760' y1='49' x2='760' y2='61' stroke='#38bdf8' stroke-width='1.5'/>"
        + "<line x1='810' y1='51' x2='810' y2='59' stroke='#38bdf8' stroke-width='1.2'/>"
        + "<line x1='860' y1='49' x2='860' y2='61' stroke='#38bdf8' stroke-width='1.5'/>"
        + "<text x='810' y='46' text-anchor='middle' fill='#7dd3fc' font-family='monospace' font-size='9'>5m</text>"
        + "".join(room_els)
        + "".join(door_els)
        + extras
        + "</svg>"
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def build_enterprise_demo_topology() -> Dict[str, Any]:
    """Build a rich Enterprise Multi-Site, Multi-Floor, Dual-WAN demo topology with per-floor blueprints."""
    now = _now_iso()
    nodes = [
        # Floor B1 — Basement Power, UPS & Backup Vault (HQ Tower)
        {"id": "ent-b1-sw", "label": "HQ-B1-VAULT-SW01", "category": "switch", "icon": "switch", "ip": "10.10.5.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.5, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 230, "y": 250},
        {"id": "ent-b1-ups", "label": "APC-Symmetra-UPS-01", "category": "ups", "icon": "ups", "ip": "10.10.5.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "APC Symmetra LX", "x": 230, "y": 460},
        {"id": "ent-b1-ap", "label": "AP-B1-Vault", "category": "ap", "icon": "wifi", "ip": "10.10.5.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "B1", "room": "B1 Power & Vault", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.2, "vendor": "Zyxel WBE660S", "x": 820, "y": 250},
        # Dual-WAN ISPs at HQ Campus (1F)
        {"id": "ent-wan-1", "label": "ISP-1 Primary Fiber (10G)", "category": "router", "icon": "globe", "ip": "203.0.113.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 3.2, "vendor": "Telia Carrier Fiber", "x": 150, "y": 173},
        {"id": "ent-wan-2", "label": "ISP-2 Backup 5G/Fiber (1G)", "category": "router", "icon": "globe", "ip": "198.51.100.1", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "WAN Demarc", "vlan": "99", "critical": True, "confirmed": True, "online": True, "latencyMs": 14.8, "vendor": "Elisa Business 5G", "x": 340, "y": 173},
        # HQ Core Firewall, Core Switch, Servers & Lobby AP (Floor 1F MDF)
        {"id": "ent-fw-hq", "label": "HQ-FW-01 (HA Firewall)", "category": "router", "icon": "firewall", "ip": "10.10.0.1", "mac": "00:1B:21:AA:01:01", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.6, "vendor": "OPNsense / Fortinet HA", "x": 340, "y": 340},
        {"id": "ent-core-1", "label": "HQ-CORE-SW01 (40G L3)", "category": "switch", "icon": "switch", "ip": "10.10.0.2", "mac": "00:1B:21:AA:01:02", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.4, "vendor": "Aruba CX 8325", "portCount": 24, "x": 340, "y": 480},
        {"id": "ent-srv-pve1", "label": "PVE-Cluster-01", "category": "server", "icon": "proxmox", "ip": "10.10.10.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.7, "vendor": "HPE ProLiant DL380", "x": 150, "y": 340},
        {"id": "ent-srv-nas", "label": "TrueNAS-Enterprise-SAN", "category": "server", "icon": "nas", "ip": "10.10.10.20", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "MDF Server Room", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.8, "vendor": "TrueNAS SCALE", "x": 150, "y": 480},
        {"id": "ent-ap-1f", "label": "AP-1F-Lobby (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.10.30", "site": "HQ Campus", "building": "HQ Tower", "floor": "1F", "room": "1F Reception Lobby", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Zyxel WBE660S", "x": 830, "y": 350},
        # Floor 2F Access Switch + 2 APs + Workstations
        {"id": "ent-sw-2f", "label": "HQ-IDF-2F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.20.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "critical": True, "confirmed": True, "online": True, "latencyMs": 0.9, "vendor": "Aruba 6200F 48G", "portCount": 48, "x": 547, "y": 480},
        {"id": "ent-ap-2f", "label": "AP-2F-East (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.3, "vendor": "Zyxel WBE660S", "x": 160, "y": 250},
        {"id": "ent-ap-2f-w", "label": "AP-2F-West (Wi-Fi 7)", "category": "ap", "icon": "wifi", "ip": "10.10.20.11", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.4, "vendor": "Zyxel WBE660S", "x": 840, "y": 250},
        {"id": "ent-ws-2f-1", "label": "ENG-WS-01 (Workstation)", "category": "pc", "icon": "pc", "ip": "10.10.20.101", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Engineering", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 1.1, "vendor": "Dell Precision", "x": 300, "y": 460},
        {"id": "ent-ws-2f-2", "label": "ENG-LAPTOP-02", "category": "pc", "icon": "laptop", "ip": "10.10.20.102", "site": "HQ Campus", "building": "HQ Tower", "floor": "2F", "room": "2F Lab & QA", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 2.4, "vendor": "Lenovo ThinkPad", "x": 840, "y": 460},
        # Floor 3F Executive Switch + AP + Conference TV (1 offline device for alert dot demo)
        {"id": "ent-sw-3f", "label": "HQ-IDF-3F-SW01 (PoE+)", "category": "switch", "icon": "switch", "ip": "10.10.30.2", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Executive", "vlan": "30", "critical": True, "confirmed": True, "online": True, "latencyMs": 1.0, "vendor": "Aruba 6200F 24G", "portCount": 24, "x": 532, "y": 480},
        {"id": "ent-ap-3f", "label": "AP-3F-Boardroom", "category": "ap", "icon": "wifi", "ip": "10.10.30.10", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": True, "latencyMs": 1.5, "vendor": "Zyxel WBE660S", "x": 835, "y": 250},
        {"id": "ent-tv-3f", "label": "Boardroom-Display-4K", "category": "media", "icon": "tv", "ip": "10.10.30.55", "site": "HQ Campus", "building": "HQ Tower", "floor": "3F", "room": "3F Boardroom", "vlan": "30", "confirmed": True, "online": False, "vendor": "Samsung Signage", "x": 835, "y": 460},
        # Branch Office Site — Tampere Branch (1F & 2F)
        {"id": "ent-br-fw", "label": "BRANCH-GW-01 (SD-WAN)", "category": "router", "icon": "router", "ip": "10.20.0.1", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "critical": True, "confirmed": True, "online": True, "latencyMs": 8.4, "vendor": "MikroTik CCR2004", "x": 215, "y": 170},
        {"id": "ent-br-sw", "label": "BRANCH-SW-1F (24P)", "category": "switch", "icon": "switch", "ip": "10.20.0.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "Branch Closet", "vlan": "10", "confirmed": True, "online": True, "latencyMs": 8.9, "vendor": "MikroTik CRS326", "portCount": 24, "x": 215, "y": 290},
        {"id": "ent-br-ap1", "label": "AP-BRANCH-1F-Reception", "category": "ap", "icon": "wifi", "ip": "10.20.0.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.1, "vendor": "Ubiquiti U7 Pro", "x": 795, "y": 250},
        {"id": "ent-br-pc", "label": "BRANCH-POS-01", "category": "pc", "icon": "pc", "ip": "10.20.0.50", "site": "Branch Office", "building": "Tampere Branch", "floor": "1F", "room": "1F Reception", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.3, "vendor": "HP EliteDesk", "x": 795, "y": 460},
        {"id": "ent-br-sw2", "label": "BRANCH-SW-2F (PoE+)", "category": "switch", "icon": "switch", "ip": "10.20.2.2", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.5, "vendor": "MikroTik CRS328", "portCount": 24, "x": 550, "y": 480},
        {"id": "ent-br-ap2", "label": "AP-BRANCH-2F-Office", "category": "ap", "icon": "wifi", "ip": "10.20.2.10", "site": "Branch Office", "building": "Tampere Branch", "floor": "2F", "room": "2F Open Office", "vlan": "20", "confirmed": True, "online": True, "latencyMs": 9.8, "vendor": "Ubiquiti U7 Pro", "x": 260, "y": 300},
    ]
    # the map reads ips / pingMs / portCapacity (ip / latencyMs / portCount left the demo without IPs,
    # quick links, diagnostics or port counts)
    for n in nodes:
        if n.get("ip") and not n.get("ips"):
            n["ips"] = [n.pop("ip")]
        if "latencyMs" in n and "pingMs" not in n:
            n["pingMs"] = n.pop("latencyMs")
        if n.get("portCount") and not n.get("portCapacity"):
            n["portCapacity"] = n.pop("portCount")
    links = [
        {"id": "ent-l-1", "from": "ent-wan-1", "to": "ent-fw-hq", "type": "wan", "speed": "10G", "confirmed": True},
        {"id": "ent-l-2", "from": "ent-wan-2", "to": "ent-fw-hq", "type": "wan", "speed": "1G", "confirmed": True},
        {"id": "ent-l-3", "from": "ent-fw-hq", "to": "ent-core-1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-4", "from": "ent-core-1", "to": "ent-b1-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-5", "from": "ent-b1-sw", "to": "ent-b1-ups", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-6", "from": "ent-b1-sw", "to": "ent-b1-ap", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-7", "from": "ent-core-1", "to": "ent-srv-pve1", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-8", "from": "ent-core-1", "to": "ent-srv-nas", "type": "10gbe", "speed": "10G", "confirmed": True},
        {"id": "ent-l-9", "from": "ent-core-1", "to": "ent-ap-1f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-10", "from": "ent-core-1", "to": "ent-sw-2f", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-11", "from": "ent-sw-2f", "to": "ent-ap-2f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-12", "from": "ent-sw-2f", "to": "ent-ap-2f-w", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-13", "from": "ent-sw-2f", "to": "ent-ws-2f-1", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-14", "from": "ent-sw-2f", "to": "ent-ws-2f-2", "type": "wifi", "speed": "1G", "confirmed": True},
        {"id": "ent-l-15", "from": "ent-core-1", "to": "ent-sw-3f", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-16", "from": "ent-sw-3f", "to": "ent-ap-3f", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-17", "from": "ent-sw-3f", "to": "ent-tv-3f", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-18", "from": "ent-fw-hq", "to": "ent-br-fw", "type": "vpn", "speed": "1G", "confirmed": True},
        {"id": "ent-l-19", "from": "ent-br-fw", "to": "ent-br-sw", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-20", "from": "ent-br-sw", "to": "ent-br-ap1", "type": "poe", "speed": "2.5G", "confirmed": True},
        {"id": "ent-l-21", "from": "ent-br-sw", "to": "ent-br-pc", "type": "ethernet", "speed": "1G", "confirmed": True},
        {"id": "ent-l-22", "from": "ent-br-sw", "to": "ent-br-sw2", "type": "optical", "speed": "10G", "confirmed": True},
        {"id": "ent-l-23", "from": "ent-br-sw2", "to": "ent-br-ap2", "type": "poe", "speed": "2.5G", "confirmed": True},
    ]
    floorplans = {
        "HQ Tower · B1": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — B1 Basement, UPS & Cold Backup Vault",
                [
                    ("Power & UPS Room", 50, 96, 360, 520, "vault"),
                    ("Service Core & Riser", 425, 96, 150, 260, "core"),
                    ("Fiber Riser Shaft", 425, 370, 150, 246, "idf"),
                    ("Cold Backup Vault", 590, 96, 460, 520, "mdf"),
                ],
                doors=[(410, 200, 32, "right"), (590, 200, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 1F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 1F WAN Demarc, MDF Server Room & Main Lobby",
                [
                    ("WAN Demarc & Carrier Cage", 50, 96, 390, 155, "idf"),
                    ("MDF Server Room", 50, 266, 390, 350, "mdf"),
                    ("Elevator & Stair Core", 455, 96, 145, 250, "core"),
                    ("Security & Badge Desk", 455, 362, 145, 254, "office"),
                    ("Main Reception Lobby", 615, 96, 435, 520, "lobby"),
                ],
                doors=[(440, 310, 34, "right"), (615, 310, 34, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 2F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 2F Engineering East & QA Hardware Lab West",
                [
                    ("Engineering Wing East", 50, 96, 410, 520, "office"),
                    ("Elevator & Stair Core", 475, 96, 145, 250, "core"),
                    ("2F IDF Closet", 475, 362, 145, 254, "idf"),
                    ("QA Hardware Lab West", 635, 96, 415, 520, "lab"),
                ],
                doors=[(460, 210, 32, "right"), (635, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "HQ Tower · 3F": {
            "url": _make_demo_floorplan_svg(
                "HQ Tower — 3F Executive Suites & Main Boardroom",
                [
                    ("Executive Suites", 50, 96, 395, 520, "office"),
                    ("Elevator Lobby", 460, 96, 145, 250, "core"),
                    ("3F IDF & AV Rack", 460, 362, 145, 254, "idf"),
                    ("Main Boardroom", 620, 96, 430, 520, "boardroom"),
                ],
                doors=[(445, 210, 32, "right"), (620, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "Tampere Branch · 1F": {
            "url": _make_demo_floorplan_svg(
                "Tampere Branch — 1F Network Closet, Reception & POS",
                [
                    ("Branch MDF / Firewall Closet", 50, 96, 330, 260, "mdf"),
                    ("Back-Office Storage", 50, 372, 330, 244, "office"),
                    ("Stairwell Core", 395, 96, 130, 260, "core"),
                    ("Customer Reception & POS", 540, 96, 510, 520, "lobby"),
                ],
                doors=[(380, 180, 30, "right"), (540, 240, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
        },
        "Tampere Branch · 2F": {
            "url": _make_demo_floorplan_svg(
                "Tampere Branch — 2F Open Office & Collaboration Wing",
                [
                    ("Open Office Wing A", 50, 96, 420, 520, "office"),
                    ("Stairwell Core", 485, 96, 130, 250, "core"),
                    ("2F IDF Closet", 485, 362, 130, 254, "idf"),
                    ("Meeting & Collaboration Wing B", 630, 96, 420, 520, "boardroom"),
                ],
                doors=[(470, 210, 32, "right"), (630, 210, 32, "left")],
            ),
            "width": 1100, "height": 680, "x": 0, "y": 0, "scale": 1.0, "opacity": 0.45, "visible": True,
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
    # Enrich enterprise demo nodes with Phase 16-20 showcase metadata (FinOps, Rack Thermal/Power, WireGuard/Tailscale, Warranty)
    for idx, nd in enumerate(nodes):
        if isinstance(nd, dict):
            m = nd.setdefault("meta", {})
            ntype = str(nd.get("type") or nd.get("category") or nd.get("icon") or "").lower()
            if "server" in ntype or "nas" in ntype:
                m.setdefault("power_watts", 260 if "server" in ntype else 120)
                m.setdefault("inlet_temp_c", 23.5 + (idx % 4))
                m.setdefault("exhaust_temp_c", 33.0 + (idx % 5))
                m.setdefault("serial_number", f"DL9X{100 + idx}A")
                m.setdefault("tailscale_ip", f"100.64.10.{10 + idx}")
            elif "switch" in ntype or "router" in ntype or "firewall" in ntype:
                m.setdefault("power_watts", 75)
                m.setdefault("inlet_temp_c", 25.0)
                m.setdefault("exhaust_temp_c", 34.5)
    nodes.append({
        "id": "demo-idle-vm-1",
        "label": "Legacy-BI-VM (Idle)",
        "type": "vm",
        "category": "server",
        "icon": "server",
        "ip": "10.20.40.88",
        "status": "online",
        "online": True,
        "confirmed": True,
        "x": 820,
        "y": 460,
        "site": "HQ Campus",
        "building": "HQ Tower",
        "floor": "B1",
        "room": "B1 Cold Backup Vault",
        "meta": {"proxmox_vmid": 412, "cpu_avg_14d": 0.6, "vcpus": 4, "ram_gb": 16, "disk_gb": 200, "cloud_provider": "Proxmox"},
    })

    return {
        "meta": {
            "title": "Enterprise Multi-Site Demo",
            "updatedAt": now,
            "version": 1,
            "demoProfile": "enterprise",
            # Every floor uses the same blueprint coordinate space, so open on one floor
            # instead of stacking all six floors on top of each other.
            "defaultFloor": "HQ Tower · 1F",
            "floorplan": floorplans["HQ Tower · 1F"],
            "floorplans": floorplans,
            "walls": [
                {"x1": 380, "y1": 96, "x2": 380, "y2": 356, "kind": "concrete"},
                {"x1": 540, "y1": 96, "x2": 540, "y2": 616, "kind": "drywall"},
            ],
        },
        "nodes": nodes,
        "links": links,
        "multiWan": multi_wan_demo,
    }
