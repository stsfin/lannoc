"""The map itself: loading it, saving it from the editor (in Business Mode also to the database, which refuses a save over
someone else's newer map), and the quick online/offline check."""
from __future__ import annotations

import datetime
import json
from typing import Any

import business_mode
import z9_live_presence
from z9_cables import keep_cable_ids
from z9_common import KeyedError, main_ip_follows
from z9_router import error_answer


def _route_map(req: Any) -> None:
    req.send(200, req.topology())


def _route_map_version(req: Any) -> None:
    """Lightweight version check so open pages can follow server-side map updates without Business Mode DB."""
    topo = req.topology()
    meta = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
    req.send(200, {
        "ok": True,
        "version": int(meta.get("version") or 0),
        "workspaceId": str(meta.get("workspaceId") or ""),
        "nodeCount": len(topo.get("nodes") or []),
        "linkCount": len(topo.get("links") or []),
    })


def _route_map_script(req: Any) -> None:
    try:
        js = "window.TOPOLOGY_DATA = " + json.dumps(req.topology(), indent=2, ensure_ascii=False) + ";\n"
        # A script tag of any other site could load it and read the map.
        req.send_bytes(200, "application/javascript; charset=utf-8", js.encode("utf-8"), {"Cross-Origin-Resource-Policy": "same-origin"})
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
    user = business_mode.get_session_user(saved, req.headers.get("X-Z9-Token")) or {}
    name = user.get("username", "admin")
    version = business_mode.pg_save_topology(saved, topo, expected_version=topo["meta"].get("pgVersion"), username=name, user_id=user.get("id"))
    if version is not None:
        topo["meta"]["pgVersion"] = version
        z9_live_presence.map_saved(version, name)


class _NewerMap(KeyedError):
    """The map was changed on the server since the page loaded it."""

    def __init__(self, on_server: int, expected: int) -> None:
        super().__init__("bmErrConflict", "Someone else saved the map at the same time. Load the page again and repeat the change.")
        self.versions = {"conflict": True, "serverVersion": on_server, "expectedVersion": expected}


def _save(req: Any, topo: dict[str, Any], expected_version: int | None = None) -> None:
    log, meta = req.service("log"), topo["meta"]
    with req.service("scan_lock"):
        try:
            before = req.topology()
            now = before.get("meta") or {}
            on_server = int(now.get("version") or 0)
        except Exception:
            before, now, on_server = None, {}, 0
        if str(meta.get("workspaceId") or "") != str(now.get("workspaceId") or ""):
            raise KeyedError("mapSyncWsErrOther", "The server now shows another client network, so this map was not saved. Load the page again.")
        if expected_version is not None and on_server and expected_version != on_server:
            raise _NewerMap(on_server, expected_version)
        # Other browsers load the map when its version goes up, so it never goes back.
        meta["version"] = max(int(meta.get("version") or 1), on_server) + 1
        main_ip_follows(topo)
        keep_cable_ids(before, topo)
        _save_to_database(req, topo)
        req.service("save_topology")(topo, in_database=True)
        if now.get("demoProfile") == "enterprise":  # a map from a file can take the place of the demo
            from z9_backup_routes import leave_demo
            leave_demo(req, topo)
        try:
            req.service("backups").create_backup(topo, label="save")
        except Exception as exc:  # the map itself is saved
            log(f"Backup after saving the map failed: {exc}")
        try:
            pruned = req.service("images").prune_unused(topo, req.service("backups").backups_dir, req.settings())
            if pruned:
                log(f"Deleted {len(pruned)} unused picture(s): {', '.join(pruned[:5])}")
        except Exception as exc:
            log(f"Clean-up of unused pictures failed: {exc}")
        req.service("forget_new_macs_on_map")(topo)
    log(f"Saved topology v{meta['version']} ({len(topo['nodes'])} nodes, {len(topo['links'])} links)")


def _route_save(req: Any) -> None:
    try:
        # Read here and not with req.body(), which refuses more than 16 MB.
        topo = json.loads(req.http.rfile.read(int(req.headers.get("Content-Length", "0"))).decode("utf-8"))
        if not _is_map(topo):
            req.send(400, KeyedError("mapErrInvalid", "The map is damaged or a device on it has no ID, so it was not saved.").refusal())
            return
        expected = topo.pop("expectedVersion", None)
        _save(req, topo, expected if isinstance(expected, int) else None)
        meta = topo["meta"]
        req.send(200, {
            "ok": True,
            "version": meta["version"],
            **({"pgVersion": meta["pgVersion"]} if meta.get("pgVersion") else {}),  # expected with the next save
            "savedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        })
    except _NewerMap as exc:
        req.send(409, {**exc.refusal(), **exc.versions})
    except KeyedError as exc:
        req.send(409 if exc.key == "mapSyncWsErrOther" else 500, exc.refusal())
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
    ("GET", "/api/topology/version", _route_map_version, None),
    ("GET", "/topology.json", _route_map, None),
    ("GET", "/topology-data.js", _route_map_script, None),  # serve_map answers with an empty map before sign-in
    ("POST", "/api/save-topology", _route_save, None),
    ("POST", "/api/quick-scan", _route_quick_scan, None),
]
