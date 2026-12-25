"""The map itself: loading it, saving it from the editor (in Business Mode also to the database, which refuses a save over
someone else's newer map), and the quick online/offline check."""
from __future__ import annotations

import datetime
import json
from typing import Any

import business_mode
import lannoc_live_presence
from lannoc_common import KeyedError, main_ip_follows
from lannoc_router import error_answer


def _route_map(req: Any) -> None:
    req.send(200, req.topology())


def _route_map_script(req: Any) -> None:
    try:
        js = "window.TOPOLOGY_DATA = " + json.dumps(req.topology(), indent=2, ensure_ascii=False) + ";\n"
        req.send_bytes(200, "application/javascript; charset=utf-8", js.encode("utf-8"))
    except Exception as exc:
        req.send_bytes(500, "text/plain; charset=utf-8", str(exc).encode("utf-8"))


def _is_map(topo: Any) -> bool:
    return (isinstance(topo, dict) and isinstance(topo.setdefault("meta", {}), dict)
            and all(isinstance(topo.get(k), list) and all(isinstance(x, dict) for x in topo[k]) for k in ("nodes", "links"))
            and all(n.get("id") for n in topo["nodes"]))


def _save_to_database(req: Any, topo: dict[str, Any]) -> None:
    """Business Mode: raises RuntimeError "CONFLICT: ..." when someone else saved the map in the meantime."""
    saved = req.settings()
    if not (saved.get("businessMode") or {}).get("enabled"):
        return
    user = business_mode.get_session_user(saved, req.headers.get("X-LanMap-Token")) or {}
    name = user.get("username", "admin")
    version = business_mode.pg_save_topology(saved, topo, expected_version=topo["meta"].get("pgVersion"), username=name, user_id=user.get("id"))
    if version is not None:
        topo["meta"]["pgVersion"] = version
        lannoc_live_presence.map_saved(version, name)


def _save(req: Any, topo: dict[str, Any]) -> None:
    log, meta = req.service("log"), topo["meta"]
    with req.service("scan_lock"):
        try:
            on_server = int((req.topology().get("meta") or {}).get("version") or 0)
        except Exception:
            on_server = 0
        # Other browsers load the map when its version goes up, so it never goes back.
        meta["version"] = max(int(meta.get("version") or 1), on_server) + 1
        main_ip_follows(topo)
        _save_to_database(req, topo)
        req.service("save_topology")(topo, in_database=True)
        try:
            backups = req.service("backups")
            backups.create_backup(topo, label="save")
        except Exception as exc:  # the map itself is saved
            log(f"Backup after saving the map failed: {exc}")
        try:
            images = req.service("images")
            backups = req.service("backups")
            if images is not None and hasattr(images, "prune_unused"):
                pruned = images.prune_unused(topo, backups.backups_dir, settings=req.settings())
                if pruned:
                    log(f"Pruned {len(pruned)} unused image(s): {', '.join(pruned[:5])}")
        except Exception:
            pass
        req.service("forget_new_macs_on_map")(topo)
    log(f"Saved topology v{meta['version']} ({len(topo['nodes'])} nodes, {len(topo['links'])} links)")


def _route_save(req: Any) -> None:
    try:
        # Read here and not with req.body(), which refuses more than 16 MB.
        topo = json.loads(req.http.rfile.read(int(req.headers.get("Content-Length", "0"))).decode("utf-8"))
        if not _is_map(topo):
            req.send(400, KeyedError("mapErrInvalid", "The map is damaged or a device on it has no ID, so it was not saved.").refusal())
            return
        _save(req, topo)
        meta = topo["meta"]
        req.send(200, {
            "ok": True,
            "version": meta["version"],
            **({"pgVersion": meta["pgVersion"]} if meta.get("pgVersion") else {}),  # expected with the next save
            "savedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        })
    except Exception as exc:
        if isinstance(exc, RuntimeError) and str(exc).startswith("CONFLICT:"):
            req.send(409, exc.refusal() if hasattr(exc, "refusal") else {"ok": False, "conflict": True, "error": str(exc)})
        else:
            req.send(500, error_answer(exc, "save-topology"))


def _route_quick_scan(req: Any) -> None:
    try:
        req.send(200, req.service("setup_tools")["quick_scan"]())
    except Exception as exc:
        req.service("log")(f"Quick scan error: {exc}")
        req.send(400 if isinstance(exc, KeyedError) else 500, error_answer(exc, "quick-scan"))


ROUTES = [
    ("GET", "/api/topology", _route_map, None),
    ("GET", "/topology.json", _route_map, None),
    ("GET", "/topology-data.js", _route_map_script, None),  # serve_map answers with an empty map before sign-in
    ("POST", "/api/save-topology", _route_save, None),
    ("POST", "/api/quick-scan", _route_quick_scan, None),
]
