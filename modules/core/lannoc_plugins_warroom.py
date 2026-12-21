"""Hot-loadable Plugin SDK, Live Incident War Room, device locks, and remote edge peers.
Extracted from modules/rmm/lannoc_msp.py.
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import hmac
import html as _html
import importlib.util
import io
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime as _dt, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

def _resolve_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    from lannoc_automation import resolve_secret
    return resolve_secret(s)


def _mask(val: str) -> str:
    s = str(val or "")
    if not s:
        return ""
    if s.startswith("${"):
        return s
    return "••••••••" + s[-4:] if len(s) > 6 else "••••••"



# ============================================================================
# LAN NOC v5.3 — Phase 12: Hot-Loadable Plugin SDK (/data/plugins/) & Live Incident War Room
#   100% Pure Python stdlib (zero external dependencies):
#   1. LAN NOC Plugin SDK (/data/plugins/):
#      - Hot-loads drop-in Python plugins from <DATA_DIR>/plugins/*.py or <DATA_DIR>/plugins/<id>/plugin.py
#      - Isolated module loading with safe error capture (broken plugins never crash LAN NOC)
#      - Supports custom vendor pollers, Visual Flow Builder blocks, and Stats cards
#      - 1-click sample plugin scaffolding, enable/disable persistence, and live hot-reload
#   2. Live Incident War Room (Multi-User Business Mode):
#      - Incident ownership (open / claim / transfer / resolve) & active engineer presence
#      - Live War Room notes pinned directly onto affected map nodes
#      - Exclusive TTL-backed Device Action Locks to prevent two admins from rebooting the same switch simultaneously
# ============================================================================


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# ══════════════════════════════════════════════════════════════════════════════
# 1. LAN NOC Plugin SDK (/data/plugins/)
# ══════════════════════════════════════════════════════════════════════════════

_plugin_lock = threading.Lock()
_loaded_plugins: Dict[str, Dict[str, Any]] = {}
_plugin_modules: Dict[str, Any] = {}


def _plugins_dir(data_dir: Path) -> Path:
    d = data_dir / "plugins"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _plugins_state_file(data_dir: Path) -> Path:
    return data_dir / "v53_plugins_state.json"


def _discover_plugin_files(pdir: Path) -> List[Tuple[str, Path]]:
    found: List[Tuple[str, Path]] = []
    if not pdir.exists():
        return found
    for item in sorted(pdir.iterdir()):
        if item.name.startswith(("_", ".")):
            continue
        if item.is_file() and item.suffix == ".py":
            found.append((item.stem, item))
        elif item.is_dir() and (item / "plugin.py").is_file():
            found.append((item.name, item / "plugin.py"))
    return found


def reload_plugins(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Hot-reload all drop-in plugins from <DATA_DIR>/plugins/."""
    pdir = _plugins_dir(data_dir)
    state = _read_json(_plugins_state_file(data_dir), {"disabled": []})
    disabled = set(state.get("disabled") or [])
    new_meta: Dict[str, Dict[str, Any]] = {}
    new_mods: Dict[str, Any] = {}

    for pid, ppath in _discover_plugin_files(pdir):
        entry: Dict[str, Any] = {
            "id": pid,
            "file": str(ppath.name if ppath.parent == pdir else f"{pid}/{ppath.name}"),
            "name": pid,
            "version": "1.0.0",
            "author": "Community",
            "description": "",
            "capabilities": [],
            "enabled": pid not in disabled,
            "loaded": False,
            "error": "",
            "flowBlocks": [],
            "loadedAt": _now_iso(),
        }
        if not entry["enabled"]:
            new_meta[pid] = entry
            continue
        try:
            mod_name = f"lannoc_plugin_{re.sub(r'[^a-zA-Z0-9_]', '_', pid)}_{int(time.time() * 1000)}"
            spec = importlib.util.spec_from_file_location(mod_name, str(ppath))
            if spec is None or spec.loader is None:
                raise RuntimeError("Could not create module spec")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = mod
            spec.loader.exec_module(mod)
            meta = getattr(mod, "PLUGIN_META", {}) or {}
            if isinstance(meta, dict):
                entry["name"] = str(meta.get("name") or pid)[:80]
                entry["version"] = str(meta.get("version") or "1.0.0")[:24]
                entry["author"] = str(meta.get("author") or "Community")[:60]
                entry["description"] = str(meta.get("description") or "")[:240]
            caps = []
            if callable(getattr(mod, "poll", None)):
                caps.append("poller")
            if callable(getattr(mod, "get_stats_card", None)):
                caps.append("stats_card")
            if callable(getattr(mod, "get_flow_blocks", None)):
                caps.append("flow_block")
                try:
                    blocks = mod.get_flow_blocks() or []
                    if isinstance(blocks, list):
                        entry["flowBlocks"] = blocks[:20]
                except Exception:
                    pass
            entry["capabilities"] = caps
            entry["loaded"] = True
            new_mods[pid] = mod
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            entry["traceback"] = traceback.format_exc()[-600:]
        new_meta[pid] = entry

    with _plugin_lock:
        _loaded_plugins.clear()
        _loaded_plugins.update(new_meta)
        _plugin_modules.clear()
        _plugin_modules.update(new_mods)

    return list_plugins(data_dir, topology=topology)


def list_plugins(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pdir = _plugins_dir(data_dir)
    with _plugin_lock:
        if not _loaded_plugins and _discover_plugin_files(pdir):
            need_load = True
        else:
            need_load = False
    if need_load:
        return reload_plugins(data_dir, topology=topology)

    ctx = {"data_dir": str(data_dir), "topology": topology or {}, "ts": _now_iso()}
    stats_cards: List[Dict[str, Any]] = []
    flow_blocks: List[Dict[str, Any]] = []
    with _plugin_lock:
        plugins = list(_loaded_plugins.values())
        mods = dict(_plugin_modules)

    for p in plugins:
        if not p.get("enabled") or not p.get("loaded"):
            continue
        mod = mods.get(p["id"])
        for blk in (p.get("flowBlocks") or []):
            flow_blocks.append({**blk, "pluginId": p["id"], "pluginName": p["name"]})
        if mod and callable(getattr(mod, "get_stats_card", None)):
            try:
                card = mod.get_stats_card(ctx)
                if isinstance(card, dict):
                    stats_cards.append({
                        "pluginId": p["id"],
                        "title": str(card.get("title") or p["name"]),
                        "value": str(card.get("value") or ""),
                        "subtitle": str(card.get("subtitle") or ""),
                        "status": str(card.get("status") or "ok"),
                        "rows": card.get("rows") if isinstance(card.get("rows"), list) else [],
                    })
            except Exception as exc:
                stats_cards.append({
                    "pluginId": p["id"],
                    "title": p["name"],
                    "value": "ERR",
                    "subtitle": str(exc)[:140],
                    "status": "error",
                    "rows": [],
                })

    return {
        "ok": True,
        "pluginsDir": str(pdir),
        "plugins": plugins,
        "statsCards": stats_cards,
        "flowBlocks": flow_blocks,
    }


def toggle_plugin(data_dir: Path, plugin_id: str, enabled: bool, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pid = str(plugin_id or "").strip()
    state = _read_json(_plugins_state_file(data_dir), {"disabled": []})
    disabled = set(state.get("disabled") or [])
    if enabled:
        disabled.discard(pid)
    else:
        disabled.add(pid)
    state["disabled"] = sorted(disabled)
    _write_json(_plugins_state_file(data_dir), state)
    return reload_plugins(data_dir, topology=topology)


def run_plugin_action(
    data_dir: Path,
    plugin_id: str,
    action: str = "poll",
    params: Optional[Dict[str, Any]] = None,
    topology: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    pid = str(plugin_id or "").strip()
    with _plugin_lock:
        mod = _plugin_modules.get(pid)
    if not mod:
        reload_plugins(data_dir, topology=topology)
        with _plugin_lock:
            mod = _plugin_modules.get(pid)
    if not mod:
        return {"ok": False, "error": f"Plugin '{pid}' is not loaded or is disabled."}
    ctx = {"data_dir": str(data_dir), "topology": topology or {}, "ts": _now_iso()}
    try:
        if action == "poll" and callable(getattr(mod, "poll", None)):
            res = mod.poll(ctx)
            return {"ok": True, "pluginId": pid, "action": "poll", "result": res}
        if action == "flow_block" and callable(getattr(mod, "run_flow_block", None)):
            res = mod.run_flow_block(str((params or {}).get("blockId") or ""), params or {}, ctx)
            return {"ok": True, "pluginId": pid, "action": "flow_block", "result": res}
        return {"ok": False, "error": f"Plugin '{pid}' does not implement '{action}'."}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


_SAMPLE_PLUGIN_SRC = '''"""Sample LAN NOC Drop-In Plugin — Custom Poller, Flow Block & Stats Card"""

PLUGIN_META = {
    "id": "sample_ping_health",
    "name": "Sample Latency & Inventory Plugin",
    "version": "1.0.0",
    "author": "LAN NOC SDK",
    "description": "Demonstrates a custom poller, Visual Flow Builder block, and Stats card in /data/plugins/.",
}


def poll(ctx):
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {"checkedAt": ctx.get("ts"), "totalNodes": len(nodes), "onlineNodes": online}


def get_stats_card(ctx):
    nodes = (ctx.get("topology") or {}).get("nodes") or []
    online = sum(1 for n in nodes if n.get("online") is not False)
    return {
        "title": "Sample SDK Plugin",
        "value": f"{online}/{len(nodes)} Online",
        "subtitle": "Hot-loaded from /data/plugins/sample_ping_health.py",
        "status": "ok" if online == len(nodes) else "warn",
        "rows": [
            {"label": "SDK Version", "value": "5.3"},
            {"label": "Tracked Nodes", "value": str(len(nodes))},
        ],
    }


def get_flow_blocks():
    return [
        {
            "id": "sample_log_summary",
            "label": "Plugin: Log Topology Summary",
            "category": "action",
            "description": "Returns online/total device counts for downstream Flow nodes.",
        }
    ]


def run_flow_block(block_id, params, ctx):
    return poll(ctx)
'''


def scaffold_sample_plugin(data_dir: Path, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    pdir = _plugins_dir(data_dir)
    target = pdir / "sample_ping_health.py"
    target.write_text(_SAMPLE_PLUGIN_SRC, encoding="utf-8")
    res = reload_plugins(data_dir, topology=topology)
    res["created"] = str(target)
    return res


# ══════════════════════════════════════════════════════════════════════════════
# 2. Live Incident War Room (Multi-User Business Mode)
# ══════════════════════════════════════════════════════════════════════════════

_wr_lock = threading.Lock()


def _warroom_file(data_dir: Path) -> Path:
    return data_dir / "v53_war_room.json"


def _default_warroom() -> Dict[str, Any]:
    return {
        "active": False,
        "incident": None,
        "notes": [],       # [{id, nodeId, nodeLabel, author, text, ts}]
        "locks": {},       # nodeId -> {nodeId, nodeLabel, owner, action, acquiredAt, expiresAt}
        "engineers": {},   # name -> {name, role, lastSeen}
        "history": [],     # resolved incidents
    }


def _prune_expired_locks(state: Dict[str, Any]) -> None:
    now_ts = time.time()
    locks = state.get("locks") or {}
    expired = [nid for nid, lk in locks.items() if float(lk.get("expiresEpoch") or 0) <= now_ts]
    for nid in expired:
        locks.pop(nid, None)
    state["locks"] = locks


def get_warroom_state(data_dir: Path) -> Dict[str, Any]:
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        if not isinstance(state, dict):
            state = _default_warroom()
        for k, v in _default_warroom().items():
            state.setdefault(k, v)
        _prune_expired_locks(state)
        now_ts = time.time()
        locks_list = []
        for nid, lk in (state.get("locks") or {}).items():
            rem = max(0, int(float(lk.get("expiresEpoch") or 0) - now_ts))
            locks_list.append({**lk, "remainingSec": rem})
        return {
            "ok": True,
            "active": bool(state.get("active")),
            "incident": state.get("incident"),
            "notes": list(state.get("notes") or [])[:50],
            "locks": locks_list,
            "engineers": list((state.get("engineers") or {}).values())[:20],
            "history": list(state.get("history") or [])[:15],
        }


def open_or_update_warroom(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    action = str(body.get("action") or "open").strip().lower()
    who = str(body.get("owner") or body.get("actor") or actor or "Admin").strip()[:60]
    now = _now_iso()
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        if action == "resolve":
            inc = state.get("incident")
            if inc:
                inc["resolvedAt"] = now
                inc["resolvedBy"] = who
                hist = list(state.get("history") or [])
                hist.insert(0, inc)
                state["history"] = hist[:20]
            state["active"] = False
            state["incident"] = None
            state["locks"] = {}
        elif action == "claim":
            if state.get("incident"):
                state["incident"]["owner"] = who
                state["incident"]["updatedAt"] = now
        elif action == "presence":
            eng = dict(state.get("engineers") or {})
            eng[who] = {"name": who, "role": str(body.get("role") or "Engineer")[:40], "lastSeen": now}
            state["engineers"] = eng
        else:
            # Open new War Room incident
            state["active"] = True
            state["incident"] = {
                "id": f"WR-{int(time.time())}",
                "title": str(body.get("title") or "Active Network Outage").strip()[:120],
                "severity": str(body.get("severity") or "critical").strip().lower(),
                "owner": who,
                "startedAt": now,
                "updatedAt": now,
                "affectedNodeIds": list(body.get("affectedNodeIds") or [])[:30],
            }
            eng = dict(state.get("engineers") or {})
            eng[who] = {"name": who, "role": "Incident Commander", "lastSeen": now}
            state["engineers"] = eng
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def pin_warroom_note(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    node_id = str(body.get("nodeId") or "").strip()
    node_label = str(body.get("nodeLabel") or node_id or "General").strip()[:80]
    text = str(body.get("text") or "").strip()[:300]
    author = str(body.get("author") or actor or "Admin").strip()[:60]
    if not text:
        return {"ok": False, "error": "Note text is required."}
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        notes = list(state.get("notes") or [])
        notes.insert(0, {
            "id": f"wrn-{int(time.time() * 1000)}",
            "nodeId": node_id,
            "nodeLabel": node_label,
            "author": author,
            "text": text,
            "ts": _now_iso(),
        })
        state["notes"] = notes[:60]
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def delete_warroom_note(data_dir: Path, note_id: str) -> Dict[str, Any]:
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        state["notes"] = [n for n in (state.get("notes") or []) if n.get("id") != note_id]
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def acquire_device_lock(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    """Acquire an exclusive TTL lock on a switch/router to prevent simultaneous reboots."""
    node_id = str(body.get("nodeId") or "").strip()
    node_label = str(body.get("nodeLabel") or node_id).strip()[:80]
    owner = str(body.get("owner") or actor or "Admin").strip()[:60]
    action = str(body.get("action") or "Maintenance / Reboot").strip()[:80]
    ttl = max(30, min(1800, int(body.get("ttlSec") or 300)))
    if not node_id:
        return {"ok": False, "error": "nodeId is required."}

    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        locks = dict(state.get("locks") or {})
        existing = locks.get(node_id)
        if existing and existing.get("owner") != owner:
            rem = max(1, int(float(existing.get("expiresEpoch") or 0) - time.time()))
            return {
                "ok": False,
                "conflict": True,
                "error": f"Device '{node_label}' is locked by {existing.get('owner')} ({existing.get('action')}, {rem}s remaining). Wait or coordinate before rebooting.",
                "lock": existing,
            }
        locks[node_id] = {
            "nodeId": node_id,
            "nodeLabel": node_label,
            "owner": owner,
            "action": action,
            "acquiredAt": _now_iso(),
            "expiresEpoch": time.time() + ttl,
        }
        state["locks"] = locks
        _write_json(_warroom_file(data_dir), state)
    res = get_warroom_state(data_dir)
    res["locked"] = True
    return res


def release_device_lock(data_dir: Path, node_id: str, actor: str = "Admin", force: bool = False) -> Dict[str, Any]:
    nid = str(node_id or "").strip()
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        locks = dict(state.get("locks") or {})
        existing = locks.get(nid)
        if existing and not force and existing.get("owner") != actor and actor != "Admin":
            return {"ok": False, "error": f"Lock held by {existing.get('owner')}; pass force=true to override."}
        locks.pop(nid, None)
        state["locks"] = locks
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


def check_device_lock_conflict(data_dir: Path, node_id: str, actor: str = "Admin") -> Optional[str]:
    """Return an error string if another engineer currently holds an active lock on `node_id`."""
    if not node_id:
        return None
    with _wr_lock:
        state = _read_json(_warroom_file(data_dir), _default_warroom())
        _prune_expired_locks(state)
        lk = (state.get("locks") or {}).get(str(node_id))
        if lk and lk.get("owner") and lk.get("owner") != actor:
            rem = max(1, int(float(lk.get("expiresEpoch") or 0) - time.time()))
            return f"War Room lock conflict: '{lk.get('nodeLabel') or node_id}' is currently locked by {lk.get('owner')} ({lk.get('action')}, {rem}s left)."
    return None


# ══════════════════════════════════════════════════════════════════════════════
# 3. Zero-Trust Remote Edge Ring on the Map (WireGuard / Tailscale / WARP / ZeroTier)
# ══════════════════════════════════════════════════════════════════════════════

def _remote_edge_file(data_dir: Path) -> Path:
    return data_dir / "v53_remote_edge.json"


def get_remote_edge_peers(data_dir: Path, saved: Optional[Dict[str, Any]] = None, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"enabled": False, "peers": []})
    if not isinstance(raw, dict):
        raw = {"enabled": False, "peers": []}
    re_enabled = bool(raw.get("enabled", False))
    peers: List[Dict[str, Any]] = list(raw.get("peers") or [])
    seen = {str(p.get("tunnelIp") or p.get("name") or "").lower() for p in peers}

    # Check if Tailscale/Headscale/NetBird or Cloudflare integration is enabled in Settings
    s = saved if isinstance(saved, dict) else {}
    vpn_cfg = s.get("vpnMesh") if isinstance(s.get("vpnMesh"), dict) else {}
    cf_cfg = s.get("cloudflare") if isinstance(s.get("cloudflare"), dict) else {}
    vpn_enabled = bool(vpn_cfg.get("enabled") and (vpn_cfg.get("apiToken") or vpn_cfg.get("baseUrl")))
    cf_enabled = bool(cf_cfg.get("enabled") and cf_cfg.get("apiToken"))

    # Auto-discover WireGuard / Tailscale / WARP / ZeroTier peers from topology nodes if present
    for n in ((topology or {}).get("nodes") or []):
        if not isinstance(n, dict):
            continue
        txt = f"{n.get('label', '')} {n.get('vendor', '')} {n.get('notes', '')} {n.get('category', '')}".lower()
        prov = ""
        if "wireguard" in txt or "wg0" in txt:
            prov = "wireguard"
        elif "tailscale" in txt:
            prov = "tailscale"
        elif "cloudflare" in txt and ("warp" in txt or "tunnel" in txt):
            prov = "warp"
        elif "zerotier" in txt:
            prov = "zerotier"
        if not prov:
            continue
        tip = str((n.get("ips") or [n.get("ip") or ""])[0] or "")
        key = (tip or str(n.get("label") or "")).lower()
        if key and key not in seen:
            seen.add(key)
            peers.append({
                "id": f"auto-{n.get('id')}",
                "name": str(n.get("label") or n.get("id") or "Remote Peer")[:64],
                "provider": prov,
                "tunnelIp": tip,
                "endpoint": str((n.get("metrics") or {}).get("endpoint") or ""),
                "handshakeSec": int((n.get("metrics") or {}).get("handshakeSec") or 45),
                "latencyMs": float((n.get("metrics") or {}).get("latencyMs") or n.get("latencyMs") or 18.0),
                "online": n.get("online") is not False,
                "auto": True,
            })

    online_cnt = sum(1 for p in peers if p.get("online", True))
    active = bool(re_enabled or vpn_enabled or cf_enabled or len(peers) > 0)
    return {
        "ok": True,
        "enabled": re_enabled,
        "active": active,
        "integrations": {"vpnMesh": vpn_enabled, "cloudflare": cf_enabled},
        "peers": peers[:50],
        "onlineCount": online_cnt,
        "totalCount": len(peers),
    }


def save_remote_edge_peer(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"enabled": False, "peers": []})
    if not isinstance(raw, dict):
        raw = {"enabled": False, "peers": []}
    if "enabled" in body and not body.get("name"):
        raw["enabled"] = bool(body.get("enabled"))
        _write_json(_remote_edge_file(data_dir), raw)
        return get_remote_edge_peers(data_dir)
    peers = list(raw.get("peers") or [])
    pid = str(body.get("id") or f"re-{int(time.time() * 1000)}").strip()
    prov = str(body.get("provider") or "wireguard").strip().lower()
    if prov not in ("wireguard", "tailscale", "warp", "zerotier"):
        prov = "wireguard"
    item = {
        "id": pid,
        "name": str(body.get("name") or "Remote Client").strip()[:64],
        "provider": prov,
        "tunnelIp": str(body.get("tunnelIp") or "").strip()[:64],
        "endpoint": str(body.get("endpoint") or "").strip()[:120],
        "handshakeSec": max(0, int(body.get("handshakeSec") or 30)),
        "latencyMs": max(0.0, float(body.get("latencyMs") or 22.0)),
        "online": bool(body.get("online", True)),
        "auto": False,
        "updatedAt": _now_iso(),
    }
    peers = [p for p in peers if p.get("id") != pid]
    peers.append(item)
    raw["peers"] = peers[:50]
    raw["enabled"] = True
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


def delete_remote_edge_peer(data_dir: Path, peer_id: str) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {"peers": []})
    raw["peers"] = [p for p in (raw.get("peers") or []) if p.get("id") != peer_id]
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v53_plugins_list(req: Any) -> None:
    req.send(200, list_plugins(req.data_dir, topology=req.topology()))


def route_v53_plugins_reload(req: Any) -> None:
    req.send(200, reload_plugins(req.data_dir, topology=req.topology()))


def route_v53_plugins_scaffold(req: Any) -> None:
    req.send(200, scaffold_sample_plugin(req.data_dir, topology=req.topology()))


def route_v53_plugins_toggle(req: Any) -> None:
    body = req.body()
    req.send(200, toggle_plugin(req.data_dir, str(body.get("id") or ""), bool(body.get("enabled", True)), topology=req.topology()))


def route_v53_plugins_run(req: Any) -> None:
    body = req.body()
    req.send_result(run_plugin_action(
        req.data_dir,
        str(body.get("id") or ""),
        action=str(body.get("action") or "poll"),
        params=body.get("params") if isinstance(body.get("params"), dict) else {},
        topology=req.topology(),
    ))


def route_v53_warroom_get(req: Any) -> None:
    req.send(200, get_warroom_state(req.data_dir))


def route_v53_warroom_incident(req: Any) -> None:
    req.send(200, open_or_update_warroom(req.data_dir, req.body()))


def route_v53_warroom_note(req: Any) -> None:
    req.send_result(pin_warroom_note(req.data_dir, req.body()))


def route_v53_warroom_note_delete(req: Any) -> None:
    req.send(200, delete_warroom_note(req.data_dir, str(req.body().get("id") or "")))


def route_v53_warroom_lock(req: Any) -> None:
    res = acquire_device_lock(req.data_dir, req.body())
    code = 200 if res.get("ok") else (409 if res.get("conflict") else 400)
    req.send(code, res)


def route_v53_warroom_unlock(req: Any) -> None:
    body = req.body()
    req.send_result(release_device_lock(
        req.data_dir,
        str(body.get("nodeId") or ""),
        actor=str(body.get("owner") or "Admin"),
        force=bool(body.get("force", True)),
    ))


def route_v53_remote_edge_get(req: Any) -> None:
    req.send(200, get_remote_edge_peers(req.data_dir, saved=req.settings(), topology=req.topology()))


def route_v53_remote_edge_save(req: Any) -> None:
    req.send(200, save_remote_edge_peer(req.data_dir, req.body()))


def route_v53_remote_edge_delete(req: Any) -> None:
    req.send(200, delete_remote_edge_peer(req.data_dir, str(req.body().get("id") or "")))


ROUTES = [
    ("GET", "/api/v53/plugins", route_v53_plugins_list, None),
    ("POST", "/api/v53/plugins/reload", route_v53_plugins_reload, None),
    ("POST", "/api/v53/plugins/scaffold", route_v53_plugins_scaffold, None),
    ("POST", "/api/v53/plugins/toggle", route_v53_plugins_toggle, None),
    ("POST", "/api/v53/plugins/run", route_v53_plugins_run, None),
    ("GET", "/api/v53/warroom", route_v53_warroom_get, "psa_billing"),
    ("POST", "/api/v53/warroom/incident", route_v53_warroom_incident, "psa_billing"),
    ("POST", "/api/v53/warroom/note", route_v53_warroom_note, "psa_billing"),
    ("POST", "/api/v53/warroom/note/delete", route_v53_warroom_note_delete, "psa_billing"),
    ("POST", "/api/v53/warroom/lock", route_v53_warroom_lock, "psa_billing"),
    ("POST", "/api/v53/warroom/unlock", route_v53_warroom_unlock, "psa_billing"),
    ("GET", "/api/v53/remote-edge", route_v53_remote_edge_get, None),
    ("POST", "/api/v53/remote-edge", route_v53_remote_edge_save, None),
    ("POST", "/api/v53/remote-edge/delete", route_v53_remote_edge_delete, None),
]


