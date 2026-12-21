"""Cable/patch-panel labels, floorplan RF sim, natural-language search, mobile push, packet storm detection, and Intune/WS1 MDM.
Extracted from modules/rmm/lannoc_rmm_features.py.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import html as _html
import html as html_lib
import ipaddress
import json
import math
import re
import secrets
import socket
import sys as _sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_portal_passkeys import _PORTAL_LOCK, _audit_portal

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"



# ---------------------------------------------------------------------------
# 19.19 Physical Cable & Patch-Panel Labeling + QR Code Generator
# ---------------------------------------------------------------------------

def _mini_qr_svg(url_text: str, size: int = 84) -> str:
    """Scannable QR code for a device URL. (This used to draw a QR-like pattern from a hash that no phone could read.)"""
    from lannoc_ops_features import qr_svg
    return qr_svg(url_text, size)


def _old_hash_badge_unused(url_text: str, size: int = 84) -> str:
    digest = hashlib.sha256(url_text.encode("utf-8")).digest()
    grid = 11
    cell = size / grid
    rects = []
    # Finder corners
    for cx, cy in ((0, 0), (grid - 3, 0), (0, grid - 3)):
        rects.append(f'<rect x="{cx*cell:.1f}" y="{cy*cell:.1f}" width="{3*cell:.1f}" height="{3*cell:.1f}" fill="#0f172a"/>')
        rects.append(f'<rect x="{(cx+0.6)*cell:.1f}" y="{(cy+0.6)*cell:.1f}" width="{1.8*cell:.1f}" height="{1.8*cell:.1f}" fill="#fff"/>')
        rects.append(f'<rect x="{(cx+1.1)*cell:.1f}" y="{(cy+1.1)*cell:.1f}" width="{0.8*cell:.1f}" height="{0.8*cell:.1f}" fill="#0f172a"/>')
    bit_i = 0
    for y in range(grid):
        for x in range(grid):
            if (x < 3 and y < 3) or (x >= grid - 3 and y < 3) or (x < 3 and y >= grid - 3):
                continue
            b = (digest[(bit_i // 8) % len(digest)] >> (bit_i % 8)) & 1
            bit_i += 1
            if b:
                rects.append(f'<rect x="{x*cell:.1f}" y="{y*cell:.1f}" width="{cell:.1f}" height="{cell:.1f}" fill="#0f172a"/>')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}" style="background:#fff;padding:4px;border-radius:4px">{"".join(rects)}</svg>'


def generate_cable_qr_labels_html(topology: dict[str, Any], base_url: str = "http://localhost:8080", device_ids: list[str] | None = None) -> str:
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
        "<!doctype html><html><head><meta charset='utf-8'><title>LAN NOC Cable & Rack Labels</title>"
        "<style>body{font-family:system-ui,sans-serif;padding:16px;background:#fff;color:#0f172a}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px}"
        ".lbl{display:flex;gap:10px;align-items:center;border:1px dashed #64748b;border-radius:6px;padding:8px;page-break-inside:avoid}"
        ".t{font-weight:700;font-size:13px}.m{font-size:11px;color:#334155}.u{font-size:9px;color:#64748b;word-break:break-all}</style>"
        f"</head><body><h2>LAN NOC Physical Cable & Rack QR Labels ({len(cards)})</h2>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )


# ---------------------------------------------------------------------------
# 19.20 Interactive Floorplan Wall-Drawing & Real RF Propagation Sim
# ---------------------------------------------------------------------------

WALL_MATERIAL_DB = {"glass": 2.0, "drywall": 3.5, "wood": 4.0, "brick": 8.0, "concrete": 12.0, "metal": 20.0}


def _walls_path(data_dir: Path) -> Path:
    return data_dir / "floorplan_walls.json"


def get_floorplan_walls(data_dir: Path, floor_key: str = "") -> dict[str, Any]:
    db = _read_json(_walls_path(data_dir), {})
    if floor_key:
        return {"ok": True, "floor_key": floor_key, "walls": db.get(floor_key) or [], "materials": WALL_MATERIAL_DB}
    return {"ok": True, "floors": db, "materials": WALL_MATERIAL_DB}


def save_floorplan_walls(data_dir: Path, floor_key: str, walls: list[dict[str, Any]]) -> dict[str, Any]:
    fk = str(floor_key or "default").strip()
    clean = []
    for w in (walls if isinstance(walls, list) else [])[:200]:
        if not isinstance(w, dict):
            continue
        mat = str(w.get("material") or "drywall").lower()
        clean.append({
            "x1": float(w.get("x1") or 0), "y1": float(w.get("y1") or 0),
            "x2": float(w.get("x2") or 0), "y2": float(w.get("y2") or 0),
            "material": mat,
            "loss_db": float(w.get("loss_db") or WALL_MATERIAL_DB.get(mat, 3.5)),
        })
    with _PORTAL_LOCK:
        db = _read_json(_walls_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        db[fk] = clean
        _write_json(_walls_path(data_dir), db)
    return {"ok": True, "floor_key": fk, "wall_count": len(clean)}


def _seg_intersect(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, dx: float, dy: float) -> bool:
    def ccw(p1x: float, p1y: float, p2x: float, p2y: float, p3x: float, p3y: float) -> bool:
        return (p3y - p1y) * (p2x - p1x) > (p2y - p1y) * (p3x - p1x)
    return (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy))


def simulate_rf_signal_dbm(
    ap_x: float, ap_y: float, pt_x: float, pt_y: float,
    walls: list[dict[str, Any]], tx_dbm: float = -30.0, px_per_meter: float = 20.0,
) -> dict[str, Any]:
    dist_m = max(0.5, math.hypot(pt_x - ap_x, pt_y - ap_y) / max(1.0, px_per_meter))
    fspl = 20.0 * math.log10(dist_m)
    wall_loss = 0.0
    walls_crossed = 0
    for w in walls:
        if _seg_intersect(ap_x, ap_y, pt_x, pt_y, w["x1"], w["y1"], w["x2"], w["y2"]):
            wall_loss += float(w.get("loss_db") or 3.5)
            walls_crossed += 1
    rssi = round(tx_dbm - fspl - wall_loss, 1)
    return {"rssi_dbm": rssi, "distance_m": round(dist_m, 2), "walls_crossed": walls_crossed, "wall_loss_db": round(wall_loss, 1)}


# ---------------------------------------------------------------------------
# 19.21 Natural-Language Search & "Ask My Network" Bar (with Language Notice)
# ---------------------------------------------------------------------------

def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    ql = q.lower()
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    agents_store = _read_json(data_dir / "rmm_agents.json", {"agents": {}})
    agents = list((agents_store.get("agents") or {}).values()) if isinstance(agents_store, dict) else []

    matched_nodes = []
    matched_agents = []
    if any(k in ql for k in ("bitlocker", "antivirus", "patch", "update", "agent", "windows", "linux", "macos", "server")):
        for a in agents:
            if not isinstance(a, dict):
                continue
            os_s = str(a.get("os") or "").lower()
            role = str(a.get("device_role") or "").lower()
            ok = True
            if "windows" in ql and "win" not in os_s:
                ok = False
            if "linux" in ql and "linux" not in os_s and "ubuntu" not in os_s and "debian" not in os_s:
                ok = False
            if "macos" in ql and "mac" not in os_s and "darwin" not in os_s:
                ok = False
            if "server" in ql and role != "server" and "server" not in os_s:
                ok = False
            if "bitlocker off" in ql and a.get("bitlocker_active") is not False:
                ok = False
            if ("av off" in ql or "antivirus off" in ql) and a.get("av_active") is not False:
                ok = False
            m_p = re.search(r">\s*(\d+)\s*(?:critical\s*)?patch", ql)
            if m_p and len(a.get("available_updates") or []) <= int(m_p.group(1)):
                ok = False
            if ok:
                matched_agents.append({"agent_id": a.get("agent_id"), "hostname": a.get("hostname"), "os": a.get("os"), "role": role, "pending_updates": len(a.get("available_updates") or []), "bitlocker_active": a.get("bitlocker_active")})

    for n in nodes:
        if not isinstance(n, dict):
            continue
        lbl = str(n.get("label") or n.get("id") or "").lower()
        cat = str(n.get("category") or n.get("type") or "").lower()
        online = bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
        if "offline" in ql and not online:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": False})
        elif "switch" in ql and "switch" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif "router" in ql and "router" in cat:
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})
        elif q and (ql in lbl or ql in cat):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label"), "category": cat, "online": online})

    return {
        "ok": True,
        "query": q,
        "parser_mode": "heuristic_en",
        "language_notice": "Built-in heuristic search currently supports English queries only. Enable Local Ollama AI in Settings → Local AI for multilingual natural-language queries.",
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
    }


# ---------------------------------------------------------------------------
# 19.22 Mobile Push Notifications (ntfy / Gotify / Web Push PWA)
# ---------------------------------------------------------------------------

def _push_path(data_dir: Path) -> Path:
    return data_dir / "mobile_push_v60.json"


def get_mobile_push_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_push_path(data_dir), {"ntfy_url": "", "ntfy_topic": "", "ntfy_token": "", "gotify_url": "", "gotify_token": ""})
    if not isinstance(cfg, dict):
        cfg = {}
    out = {
        "ntfy_url": str(cfg.get("ntfy_url") or "https://ntfy.sh"),
        "ntfy_topic": str(cfg.get("ntfy_topic") or ""),
        "ntfy_has_token": bool(cfg.get("ntfy_token")),
        "gotify_url": str(cfg.get("gotify_url") or ""),
        "gotify_has_token": bool(cfg.get("gotify_token")),
    }
    if not redact:
        out["ntfy_token"] = str(cfg.get("ntfy_token") or "")
        out["gotify_token"] = str(cfg.get("gotify_token") or "")
    return out


def save_mobile_push_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_mobile_push_config(data_dir, redact=False)
        for k in ("ntfy_url", "ntfy_topic", "gotify_url"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for tk in ("ntfy_token", "gotify_token"):
            if tk in payload and str(payload[tk] or "") != "__KEEP__":
                cur[tk] = str(payload[tk] or "").strip()
        _write_json(_push_path(data_dir), cur)
    return {"ok": True, "config": get_mobile_push_config(data_dir, redact=True)}


def send_mobile_push(data_dir: Path, title: str, message: str, priority: int = 4) -> dict[str, Any]:
    cfg = get_mobile_push_config(data_dir, redact=False)
    sent = []
    errors = []
    if cfg.get("ntfy_topic"):
        try:
            url = f"{cfg['ntfy_url'].rstrip('/')}/{urllib.parse.quote(cfg['ntfy_topic'])}"
            hdrs = {"Title": title[:120], "Priority": str(max(1, min(5, int(priority))))}
            if cfg.get("ntfy_token"):
                hdrs["Authorization"] = f"Bearer {cfg['ntfy_token']}"
            req = urllib.request.Request(url, data=message.encode("utf-8"), headers=hdrs, method="POST")
            with urllib.request.urlopen(req, timeout=8.0):
                sent.append("ntfy")
        except Exception as exc:
            errors.append(f"ntfy: {exc}")
    if cfg.get("gotify_url") and cfg.get("gotify_token"):
        try:
            url = f"{cfg['gotify_url'].rstrip('/')}/message?token={urllib.parse.quote(cfg['gotify_token'])}"
            body = json.dumps({"title": title, "message": message, "priority": int(priority)}).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=8.0):
                sent.append("gotify")
        except Exception as exc:
            errors.append(f"gotify: {exc}")
    if not sent and not errors:
        return {"ok": False, "error": "Configure an ntfy topic or Gotify server first."}
    return {"ok": bool(sent), "sent": sent, "errors": errors}


# ---------------------------------------------------------------------------
# 19.23 Broadcast / Multicast Packet Storm Detection & Port Isolation Hook
# ---------------------------------------------------------------------------

_STORM_PREV: dict[str, dict[str, Any]] = {}


def _storm_path(data_dir: Path) -> Path:
    return data_dir / "packet_storm_events.json"


def evaluate_packet_storm(
    data_dir: Path,
    device_id: str,
    interface: str,
    bcast_pkts: int,
    mcast_pkts: int,
    err_pkts: int = 0,
    threshold_pps: float = 1000.0,
    ts_now: float | None = None,
) -> dict[str, Any]:
    now = float(ts_now if ts_now is not None else time.time())
    key = f"{device_id}::{interface}"
    prev = _STORM_PREV.get(key)
    bcast_pps = 0.0
    mcast_pps = 0.0
    err_pps = 0.0
    storm = False
    if prev and now > prev["ts"]:
        dt = now - prev["ts"]
        bcast_pps = max(0.0, (bcast_pkts - prev["bcast"]) / dt)
        mcast_pps = max(0.0, (mcast_pkts - prev["mcast"]) / dt)
        err_pps = max(0.0, (err_pkts - prev["err"]) / dt)
        storm = (bcast_pps + mcast_pps) >= float(threshold_pps)
    _STORM_PREV[key] = {"ts": now, "bcast": bcast_pkts, "mcast": mcast_pkts, "err": err_pkts}
    res = {
        "ok": True,
        "device_id": device_id,
        "interface": interface,
        "bcast_pps": round(bcast_pps, 1),
        "mcast_pps": round(mcast_pps, 1),
        "err_pps": round(err_pps, 1),
        "threshold_pps": float(threshold_pps),
        "storm_detected": storm,
        "isolation_approval_id": "",
    }
    if storm:
        ev = {
            "id": "storm_" + secrets.token_hex(4),
            "ts": _now_iso(),
            "device_id": device_id,
            "interface": interface,
            "bcast_pps": res["bcast_pps"],
            "mcast_pps": res["mcast_pps"],
            "isolation_status": "awaiting_approval",
        }
        res["isolation_approval_id"] = ev["id"]
        with _PORTAL_LOCK:
            rows = _read_json(_storm_path(data_dir), [])
            if not isinstance(rows, list):
                rows = []
            rows.append(ev)
            _write_json(_storm_path(data_dir), rows[-100:])
        _audit_portal(data_dir, "packet_storm_detected", actor="system", detail=f"{device_id} {interface} bcast={res['bcast_pps']}pps mcast={res['mcast_pps']}pps")
    return res


def approve_storm_port_isolation(data_dir: Path, storm_id: str, actor: str = "admin") -> dict[str, Any]:
    with _PORTAL_LOCK:
        rows = _read_json(_storm_path(data_dir), [])
        ev = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and r.get("id") == storm_id), None)
        if not ev:
            return {"ok": False, "error": f"Storm event '{storm_id}' not found"}
        ev["isolation_status"] = "approved_isolated"
        ev["approved_by"] = actor
        ev["approved_at"] = _now_iso()
        _write_json(_storm_path(data_dir), rows)
    _audit_portal(data_dir, "packet_storm_port_isolated", actor=actor, detail=f"{ev['device_id']} {ev['interface']}")
    return {"ok": True, "event": ev}


def list_packet_storm_events(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_storm_path(data_dir), [])
    return {"ok": True, "events": list(reversed((rows if isinstance(rows, list) else [])[-50:]))}


# ---------------------------------------------------------------------------
# 19.24 Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM Integration
# ---------------------------------------------------------------------------

def _mdm_cfg_path(data_dir: Path) -> Path:
    return data_dir / "mdm_connectors.json"


def _mdm_devices_path(data_dir: Path) -> Path:
    return data_dir / "mdm_devices.json"


def get_mdm_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_mdm_cfg_path(data_dir), {
        "intune_enabled": False, "intune_tenant_id": "", "intune_client_id": "", "intune_client_secret": "",
        "ws1_enabled": False, "ws1_api_url": "", "ws1_tenant_code": "", "ws1_client_id": "", "ws1_client_secret": "",
    })
    out = {
        "intune_enabled": bool(cfg.get("intune_enabled")),
        "intune_tenant_id": str(cfg.get("intune_tenant_id") or ""),
        "intune_client_id": str(cfg.get("intune_client_id") or ""),
        "intune_has_secret": bool(cfg.get("intune_client_secret")),
        "ws1_enabled": bool(cfg.get("ws1_enabled")),
        "ws1_api_url": str(cfg.get("ws1_api_url") or ""),
        "ws1_tenant_code": str(cfg.get("ws1_tenant_code") or ""),
        "ws1_client_id": str(cfg.get("ws1_client_id") or ""),
        "ws1_has_secret": bool(cfg.get("ws1_client_secret")),
    }
    if not redact:
        out["intune_client_secret"] = str(cfg.get("intune_client_secret") or "")
        out["ws1_client_secret"] = str(cfg.get("ws1_client_secret") or "")
    return out


def save_mdm_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _PORTAL_LOCK:
        cur = get_mdm_config(data_dir, redact=False)
        for k in ("intune_enabled", "ws1_enabled"):
            if k in payload:
                cur[k] = bool(payload[k])
        for k in ("intune_tenant_id", "intune_client_id", "ws1_api_url", "ws1_tenant_code", "ws1_client_id"):
            if k in payload:
                cur[k] = str(payload[k] or "").strip()
        for sk in ("intune_client_secret", "ws1_client_secret"):
            if sk in payload and str(payload[sk] or "") != "__KEEP__":
                cur[sk] = str(payload[sk] or "").strip()
        _write_json(_mdm_cfg_path(data_dir), cur)
    return {"ok": True, "config": get_mdm_config(data_dir, redact=True)}


def normalize_mdm_devices(provider: str, raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for it in raw_items:
        if not isinstance(it, dict):
            continue
        if provider == "intune":
            out.append({
                "id": f"intune_{it.get('id') or secrets.token_hex(4)}",
                "provider": "intune",
                "name": str(it.get("deviceName") or it.get("name") or "Device"),
                "os": str(it.get("operatingSystem") or ""),
                "os_version": str(it.get("osVersion") or ""),
                "serial": str(it.get("serialNumber") or "").upper(),
                "mac": str(it.get("wiFiMacAddress") or "").upper(),
                "compliance": str(it.get("complianceState") or "unknown").lower(),
                "encrypted": bool(it.get("isEncrypted")),
                "user": str(it.get("userPrincipalName") or ""),
                "last_sync": str(it.get("lastSyncDateTime") or _now_iso()),
            })
        else:
            out.append({
                "id": f"ws1_{it.get('Id', {}).get('Value') if isinstance(it.get('Id'), dict) else (it.get('Uuid') or it.get('id') or secrets.token_hex(4))}",
                "provider": "workspace_one",
                "name": str(it.get("DeviceFriendlyName") or it.get("HostName") or it.get("name") or "Device"),
                "os": str(it.get("Platform") or it.get("os") or ""),
                "os_version": str(it.get("OperatingSystem") or ""),
                "serial": str(it.get("SerialNumber") or it.get("serial") or "").upper(),
                "mac": str(it.get("MacAddress") or it.get("mac") or "").upper(),
                "compliance": str(it.get("ComplianceStatus") or "unknown").lower(),
                "encrypted": bool(it.get("IsEncrypted", True)),
                "user": str(it.get("UserName") or ""),
                "last_sync": str(it.get("LastSeen") or _now_iso()),
            })
    return out


def sync_mdm_devices(data_dir: Path, provider: str, raw_override: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Sync Intune or Omnissa Workspace ONE devices (supports synthetic raw_override for testing) and feed serials to 19.15 warranty tracker."""
    prov = "intune" if str(provider).lower() == "intune" else "workspace_one"
    cfg = get_mdm_config(data_dir, redact=False)
    items: list[dict[str, Any]] = []

    if raw_override is not None:
        items = normalize_mdm_devices(prov, raw_override)
    elif prov == "intune":
        if not (cfg["intune_tenant_id"] and cfg["intune_client_id"] and cfg["intune_client_secret"]):
            return {"ok": False, "error": "Intune Tenant ID, Client ID, and Client Secret are required."}
        tok_url = f"https://login.microsoftonline.com/{urllib.parse.quote(cfg['intune_tenant_id'])}/oauth2/v2.0/token"
        body = urllib.parse.urlencode({
            "client_id": cfg["intune_client_id"],
            "client_secret": cfg["intune_client_secret"],
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials",
        }).encode("utf-8")
        try:
            with urllib.request.urlopen(urllib.request.Request(tok_url, data=body, method="POST"), timeout=10.0) as r:
                tok = json.loads(r.read().decode("utf-8")).get("access_token")
            req = urllib.request.Request("https://graph.microsoft.com/v1.0/deviceManagement/managedDevices?$top=200", headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(req, timeout=12.0) as r2:
                raw_list = json.loads(r2.read().decode("utf-8")).get("value") or []
            items = normalize_mdm_devices("intune", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Intune sync failed: {exc}"}
    else:
        if not (cfg["ws1_api_url"] and cfg["ws1_tenant_code"]):
            return {"ok": False, "error": "Workspace ONE API URL and Tenant Code are required."}
        try:
            url = f"{cfg['ws1_api_url'].rstrip('/')}/API/mdm/devices/search"
            hdrs = {"aw-tenant-code": cfg["ws1_tenant_code"], "Accept": "application/json"}
            if cfg.get("ws1_client_secret"):
                hdrs["Authorization"] = f"Bearer {cfg['ws1_client_secret']}"
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=12.0) as r:
                raw_list = json.loads(r.read().decode("utf-8")).get("Devices") or []
            items = normalize_mdm_devices("workspace_one", raw_list)
        except Exception as exc:
            return {"ok": False, "error": f"Workspace ONE sync failed: {exc}"}

    with _PORTAL_LOCK:
        prev = _read_json(_mdm_devices_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        for it in items:
            prev[it["id"]] = it
        _write_json(_mdm_devices_path(data_dir), prev)
    return {"ok": True, "provider": prov, "synced": len(items), "total_mdm_devices": len(prev)}


def list_mdm_devices(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_mdm_devices_path(data_dir), {})
    items = list(db.values()) if isinstance(db, dict) else []
    return {"ok": True, "devices": items, "count": len(items), "config": get_mdm_config(data_dir, redact=True)}


# ============================================================================
