"""Plugins (/api/v53/plugins*), the war room (/api/v53/warroom*) and the remote edge ring (/api/v53/remote-edge*).

Plugins: Python files in <data dir>/plugins/ are loaded into the server, so only somebody with access to that folder can
add one. A plugin that fails to load is listed with its error and does not stop the others.

War room: who leads an outage, notes on devices, and device locks. While a device is locked, restarting it or cycling
its power from here is refused for everybody else (lock_refusal), unless they confirm that they want to go on anyway.
Flows and self-healing leave it alone (automation_lock).

Remote edge: peers typed by hand, VPN devices found on the map, and the peers of the VPN mesh set up in Settings.
"""
from __future__ import annotations

import importlib.util
import re
import sys
import threading
import time
import uuid
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import append_audit, node_ips, now_iso as _now_iso, read_json as _read_json, to_float, write_json as _write_json


# ══════════════════════════════════════════════════════════════════════════════
# 1. Plugins (/data/plugins/)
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


_SAMPLE_PLUGIN_SRC = '''"""Sample Z9 Control Center Drop-In Plugin — Custom Poller, Flow Block & Stats Card"""

PLUGIN_META = {
    "id": "sample_ping_health",
    "name": "Sample Latency & Inventory Plugin",
    "version": "1.0.0",
    "author": "Z9 Control Center",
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
    kept = target.exists()  # it may have been edited since: never write over it
    if not kept:
        target.write_text(_SAMPLE_PLUGIN_SRC, encoding="utf-8")
    res = reload_plugins(data_dir, topology=topology)
    res.update(created=target.name, kept=kept)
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


def _who(req: Any, typed: Any) -> str:
    """The signed-in user. Everybody with the shared Admin PIN is the same user, so there the typed name counts."""
    actor = req.actor()
    return actor if actor != "Admin PIN" else str(typed or "").strip()[:60] or "Admin"


def open_or_update_warroom(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    action = str(body.get("action") or "open").strip().lower()
    who = actor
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
    author = actor
    if not text:
        return {"ok": False, "error": "Note text is required.", "error_key": "wrErrText"}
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


def _locked_answer(lock: Dict[str, Any]) -> Dict[str, Any]:
    device, owner = str(lock.get("nodeLabel") or lock.get("nodeId")), str(lock.get("owner"))
    left = max(1, round((float(lock.get("expiresEpoch") or 0) - time.time()) / 60))
    return {"ok": False, "conflict": True, "lock": lock, "error": f"{device} is locked by {owner} ({left} min left).",
            "error_key": "wrLocked", "error_params": {"device": device, "owner": owner, "min": left}}


def _names(node: Dict[str, Any]) -> set[str]:
    return {str(v).strip().lower() for v in (node.get("id"), node.get("label"), node.get("name"), node.get("hostname"), *node_ips(node)) if v}


def find_device_lock(data_dir: Path, topology: Dict[str, Any], devices: List[Any], owner: Optional[str]) -> Optional[Dict[str, Any]]:
    """Somebody else's lock on one of the devices, each given by map id, name or address."""
    locks = [lk for lk in get_warroom_state(data_dir)["locks"] if lk.get("owner") != owner]
    asked = {str(d).strip().lower() for d in devices if d}
    if not locks or not asked:
        return None
    for node in (topology or {}).get("nodes") or []:
        if isinstance(node, dict) and _names(node) & asked:
            asked |= _names(node)
    return next((lk for lk in locks if {str(lk.get("nodeId")).lower(), str(lk.get("nodeLabel")).lower()} & asked), None)


def lock_refusal(req: Any, body: Dict[str, Any], *devices: Any) -> bool:
    """For routes that restart a device or cut its power: True after answering 409 because somebody else locked it.
    "override_lock": true goes on anyway, which the audit log keeps."""
    who = _who(req, body.get("engineer"))
    lock = find_device_lock(req.data_dir, req.topology(), list(devices), who)
    if not lock:
        return False
    if body.get("override_lock") is True:
        append_audit(req.data_dir, "device_lock_overridden", who, "", f"{lock.get('nodeLabel')}, locked by {lock.get('owner')}")
        return False
    req.send(409, _locked_answer(lock))
    return True


_skips_noted: Dict[Any, Any] = {}  # (who, device) -> the lock already in the audit log


def automation_lock(data_dir: Path, topology: Dict[str, Any], who: str, devices: List[Any]) -> Optional[Dict[str, Any]]:
    """For flows and self-healing, which cannot ask: the answer that tells who holds the lock, or None to go ahead.
    A lock counts whoever owns it. The audit log gets one line per lock, not one per try ("first" is True then)."""
    lock = find_device_lock(data_dir, topology, devices, None)
    if not lock:
        return None
    key, since = (str(data_dir), who, lock.get("nodeId")), lock.get("acquiredAt")
    first = _skips_noted.get(key) != since
    if first:
        if len(_skips_noted) > 500:
            _skips_noted.clear()
        _skips_noted[key] = since
        append_audit(data_dir, "device_lock_respected", who, "", f"{lock.get('nodeLabel')}, locked by {lock.get('owner')}: nothing was done")
    return {**_locked_answer(lock), "first": first}


def acquire_device_lock(data_dir: Path, body: Dict[str, Any], actor: str = "Admin") -> Dict[str, Any]:
    """Acquire an exclusive TTL lock on a switch/router to prevent simultaneous reboots."""
    node_id = str(body.get("nodeId") or "").strip()
    node_label = str(body.get("nodeLabel") or node_id).strip()[:80]
    owner = actor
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
            return _locked_answer(existing)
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
        if existing and not force and existing.get("owner") != actor:
            return _locked_answer(existing)
        locks.pop(nid, None)
        state["locks"] = locks
        _write_json(_warroom_file(data_dir), state)
    return get_warroom_state(data_dir)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Zero-Trust Remote Edge Ring on the Map (WireGuard / Tailscale / WARP / ZeroTier)
# ══════════════════════════════════════════════════════════════════════════════

def _remote_edge_file(data_dir: Path) -> Path:
    return data_dir / "v53_remote_edge.json"


_MESH_KEEP_SEC = 120
_mesh_cache: Dict[str, Any] = {"at": 0.0, "for": None, "peers": []}


def _mesh_peers(saved: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The devices of the VPN mesh set up in Settings, asked at most every two minutes."""
    cfg = saved.get("vpnMesh")
    if _mesh_cache["for"] != cfg or time.monotonic() - _mesh_cache["at"] > _MESH_KEEP_SEC:
        from lannoc_vpn_peers import fetch_vpn_mesh_peers
        try:
            peers = fetch_vpn_mesh_peers(saved).get("peers") or []
        except Exception:
            peers = []  # the VPN Mesh card shows why
        _mesh_cache.update({"at": time.monotonic(), "for": cfg, "peers": peers})
    return _mesh_cache["peers"]


def get_remote_edge_peers(data_dir: Path, saved: Optional[Dict[str, Any]] = None, topology: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """online, latencyMs and handshakeSec are None when nothing has measured them."""
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    s = saved if isinstance(saved, dict) else {}
    vpn_cfg = s.get("vpnMesh") if isinstance(s.get("vpnMesh"), dict) else {}
    cf_cfg = s.get("cloudflare") if isinstance(s.get("cloudflare"), dict) else {}
    vpn_enabled = bool(vpn_cfg.get("enabled") and vpn_cfg.get("apiToken"))
    cf_enabled = bool(cf_cfg.get("enabled") and cf_cfg.get("apiToken"))
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    by_ip = {ip: n for n in nodes for ip in node_ips(n)}

    def on_map(node: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        m = (node or {}).get("metrics") or {}
        online = (node or {}).get("online")
        return {"online": online if isinstance(online, bool) else None, "handshakeSec": to_float(m.get("handshakeSec")),
                "latencyMs": to_float(m.get("latencyMs")) or to_float((node or {}).get("latencyMs"))}

    found: List[Dict[str, Any]] = [
        {"id": f"mesh-{p.get('id')}", "name": str(p.get("name") or p.get("ip"))[:64], "provider": str(p.get("kind") or vpn_cfg.get("provider") or ""),
         "tunnelIp": str(p.get("ip") or ""), "online": bool(p.get("online")), "latencyMs": None, "handshakeSec": None, "auto": True}
        for p in (_mesh_peers(s) if vpn_enabled else [])]
    for p in raw.get("peers") or []:
        seen = on_map(by_ip.get(str(p.get("tunnelIp") or "")))
        found.append({**p, "online": seen["online"], "handshakeSec": seen["handshakeSec"], "latencyMs": seen["latencyMs"]})
    for n in nodes:
        txt = f"{n.get('label', '')} {n.get('vendor', '')} {n.get('notes', '')} {n.get('category', '')}".lower()
        prov = "wireguard" if "wireguard" in txt or "wg0" in txt else "tailscale" if "tailscale" in txt else \
            "warp" if "cloudflare" in txt and ("warp" in txt or "tunnel" in txt) else "zerotier" if "zerotier" in txt else ""
        if prov:
            found.append({"id": f"auto-{n.get('id')}", "name": str(n.get("label") or n.get("id") or "")[:64], "provider": prov,
                          "tunnelIp": next(iter(node_ips(n)), ""), **on_map(n), "auto": True})
    peers: Dict[str, Dict[str, Any]] = {}
    for p in found:  # the first source that knows an address wins: the mesh, then typed by hand, then the map
        key = str(p.get("tunnelIp") or p.get("name") or "").lower()
        if key:
            peers.setdefault(key, p)
    chosen = raw.get("enabled")  # None: never switched here, so it shows as soon as there is something to show
    return {
        "ok": True,
        "enabled": bool(chosen),
        "active": bool(chosen) if chosen is not None else bool(vpn_enabled or cf_enabled or peers),
        "integrations": {"vpnMesh": vpn_enabled, "cloudflare": cf_enabled},
        "peers": list(peers.values())[:50],
        "onlineCount": sum(p.get("online") is True for p in peers.values()),
        "totalCount": len(peers),
    }


def save_remote_edge_peer(data_dir: Path, body: Dict[str, Any]) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    name, address = str(body.get("name") or "").strip()[:64], str(body.get("tunnelIp") or "").strip()[:64]
    if "enabled" in body and not name:
        raw["enabled"] = bool(body.get("enabled"))
    elif not name or not address:
        return {"ok": False, "error": "Enter the peer's name and its VPN address.", "error_key": "reErrFields"}
    else:
        prov = str(body.get("provider") or "").strip().lower()
        item = {"id": str(body.get("id") or f"re-{uuid.uuid4().hex[:12]}").strip(), "name": name, "tunnelIp": address,
                "provider": prov if prov in ("wireguard", "tailscale", "warp", "zerotier") else "wireguard",
                "auto": False, "updatedAt": _now_iso()}
        raw["peers"] = [*(p for p in raw.get("peers") or [] if p.get("id") != item["id"]), item][-50:]
        raw["enabled"] = True
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


def delete_remote_edge_peer(data_dir: Path, peer_id: str) -> Dict[str, Any]:
    raw = _read_json(_remote_edge_file(data_dir), {})
    raw["peers"] = [p for p in (raw.get("peers") or []) if p.get("id") != peer_id]
    _write_json(_remote_edge_file(data_dir), raw)
    return get_remote_edge_peers(data_dir)


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v53_plugins_list(req: Any) -> None:
    res = list_plugins(req.data_dir, topology=req.topology())
    if not req.http._report_admin_ok():  # paths and tracebacks tell about the server
        res["plugins"] = [{k: v for k, v in p.items() if k not in ("error", "traceback")} for p in res["plugins"]]
        res["pluginsDir"] = ""
    req.send(200, res)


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
    body = req.body()
    req.send(200, open_or_update_warroom(req.data_dir, body, actor=_who(req, body.get("owner") or body.get("actor"))))


def route_v53_warroom_note(req: Any) -> None:
    body = req.body()
    req.send_result(pin_warroom_note(req.data_dir, body, actor=_who(req, body.get("author"))))


def route_v53_warroom_note_delete(req: Any) -> None:
    req.send(200, delete_warroom_note(req.data_dir, str(req.body().get("id") or "")))


def _send_lock_result(req: Any, res: Dict[str, Any]) -> None:
    req.send(200 if res.get("ok") else (409 if res.get("conflict") else 400), res)


def route_v53_warroom_lock(req: Any) -> None:
    body = req.body()
    _send_lock_result(req, acquire_device_lock(req.data_dir, body, actor=_who(req, body.get("owner"))))


def route_v53_warroom_unlock(req: Any) -> None:
    body = req.body()
    _send_lock_result(req, release_device_lock(req.data_dir, str(body.get("nodeId") or ""),
                                               actor=_who(req, body.get("owner")), force=body.get("force") is True))


def route_v53_remote_edge_get(req: Any) -> None:
    req.send(200, get_remote_edge_peers(req.data_dir, saved=req.settings(), topology=req.topology()))


def route_v53_remote_edge_save(req: Any) -> None:
    req.send_result(save_remote_edge_peer(req.data_dir, req.body()))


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


