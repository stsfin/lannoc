"""Plugins (/api/v53/plugins*): Python files in <data dir>/plugins/ are loaded into the server.

Only somebody with access to that folder can add one. A plugin that fails to load is listed with its error and does not stop the others.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import re
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from z9_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_plugin_lock = threading.Lock()
_loaded_plugins: Dict[str, Dict[str, Any]] = {}
_plugin_modules: Dict[str, Any] = {}


class _OldModuleNames(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """The modules of Z9 were called lannoc_... up to v5.38. A plugin that imports one by that name gets the module of today."""

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        new = "z9_" + fullname.removeprefix("lannoc_")
        if not fullname.startswith("lannoc_") or importlib.util.find_spec(new) is None:
            return None
        return importlib.util.spec_from_loader(fullname, self)

    def create_module(self, spec: Any) -> Any:
        mod = importlib.import_module("z9_" + spec.name.removeprefix("lannoc_"))
        spec.loader_state = mod.__spec__
        return mod

    def exec_module(self, module: Any) -> None:
        module.__spec__ = module.__spec__.loader_state  # it stays the module it was, only known by a second name


_old_names = _OldModuleNames()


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

    files = _discover_plugin_files(pdir)
    if files and _old_names not in sys.meta_path:
        sys.meta_path.insert(0, _old_names)  # first: an update by copying may have left the old files in the folder
    for pid, ppath in files:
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


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v53/plugins", route_v53_plugins_list, None),
    ("POST", "/api/v53/plugins/reload", route_v53_plugins_reload, None),
    ("POST", "/api/v53/plugins/scaffold", route_v53_plugins_scaffold, None),
    ("POST", "/api/v53/plugins/toggle", route_v53_plugins_toggle, None),
    ("POST", "/api/v53/plugins/run", route_v53_plugins_run, None),
]
