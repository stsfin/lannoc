"""Proxmox VE nodes in the endpoint list (/api/proxmox-hosts*): several hosts and clusters, one row for each node, and the page of a node
with its load, storage, disks, updates, failed tasks, virtual machines and containers.

A connection is an address with an API token; the role PVEAuditor is enough, nothing here changes anything on Proxmox. The first one is the
host of the Docker & Proxmox card (settings, z9_proxmox.py); the others are in proxmox_hosts.json. One connection shows every node of its
cluster. A node is known as "<connection>:<node>"."""
from __future__ import annotations

import os
import re
import secrets
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, now_iso, read_json, write_json
from z9_proxmox import checked_connection, proxmox_get

PRIMARY = "pve_primary"
_LOCK = threading.RLock()
_TTL = 60.0
_LIST_TTL = 600.0  # reading the health of many disks takes Proxmox a while: the list asks for it less often than the page
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}  # a connection or a node -> (when, what it said)
_TASK_DAYS = 1
_NOTHING: dict[str, Any] = {"storages": None, "disks": None, "updates": None, "tasks": None}  # what a node says about itself, when it says nothing
_STORAGE_FULL, _WORN = 85, 10  # percent used, percent of life left


# --- what is saved -------------------------------------------------------------------------------------------------

def _store_path(data_dir: Path) -> Path:
    return data_dir / "proxmox_hosts.json"


def _load(data_dir: Path) -> dict[str, Any]:
    """{"hosts": the connections, "nodes": node id -> customer, site and notes, "seen": connection -> the nodes it had}"""
    raw = read_json(_store_path(data_dir), {})
    raw = raw if isinstance(raw, dict) else {}
    return {"hosts": [h for h in raw.get("hosts") or [] if isinstance(h, dict) and h.get("id")],
            **{k: raw[k] if isinstance(raw.get(k), dict) else {} for k in ("nodes", "seen")}}


def _save(data_dir: Path, store: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, store)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _connections(store: dict[str, Any], settings: dict[str, Any]) -> list[dict[str, Any]]:
    pve = settings.get("proxmox") if isinstance(settings.get("proxmox"), dict) else {}
    first = [{**pve, "id": PRIMARY, "name": "", "primary": True}] if pve.get("host") and pve.get("tokenSecret") else []
    return first + [{**h, "primary": False} for h in store["hosts"]]


def _own(conn: dict[str, Any], store: dict[str, Any], node_id: str) -> dict[str, str]:
    """Customer, site and notes of a node: its own, else those of its connection."""
    mine = store["nodes"].get(node_id) if isinstance(store["nodes"].get(node_id), dict) else {}
    return {"customerId": str(mine.get("customerId", conn.get("customerId")) or ""), "siteName": str(mine.get("siteName", conn.get("siteName")) or ""),
            "notes": str(mine.get("notes") or "")}


# --- what Proxmox says ---------------------------------------------------------------------------------------------

def _get(conn: dict[str, Any], path: str) -> Any:
    return proxmox_get(conn["host"], conn.get("tokenId") or "", conn.get("tokenSecret") or "", int(conn.get("port") or 8006), conn.get("verifyTls") is not False, path)


def _said(exc: Exception) -> dict[str, Any]:
    """An error in the words of the page."""
    if isinstance(exc, KeyedError):
        no = exc.refusal()
        return {k: no[k] for k in ("error", "error_key", "error_params") if k in no}
    return {"error": str(exc)[:240]}


def _together(jobs: dict[str, Callable[[], Any]]) -> dict[str, Any]:
    """Asks for several things at once. What fails is an exception in the answer."""
    def run(job: Callable[[], Any]) -> Any:
        try:
            return job()
        except Exception as exc:
            return exc
    if not jobs:
        return {}
    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        return dict(zip(jobs, pool.map(run, jobs.values())))


def _num(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _pct(part: Any, whole: Any) -> float | None:
    return round(_num(part) / _num(whole) * 100, 1) if _num(whole) > 0 else None


def _rows(value: Any) -> list[dict[str, Any]]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _ok(value: Any) -> Any:
    return None if isinstance(value, Exception) else value


def _system(status: dict[str, Any]) -> dict[str, Any]:
    """The answer of /nodes/<node>/status."""
    cpu, mem, root = _dict(status.get("cpuinfo")), _dict(status.get("memory")), _dict(status.get("rootfs"))
    flags = str(cpu.get("flags") or "").split()
    version = re.match(r"pve-manager/([^/]+)", str(status.get("pveversion") or ""))
    load = status.get("loadavg") if isinstance(status.get("loadavg"), list) else []
    return {
        "version": version.group(1) if version else "",
        "kernel": str(_dict(status.get("current-kernel")).get("release") or status.get("kversion") or ""),
        "cpuModel": str(cpu.get("model") or ""), "cores": int(_num(cpu.get("cpus"))), "sockets": int(_num(cpu.get("sockets"))),
        "cpuPct": round(_num(status.get("cpu")) * 100, 1), "loadavg": [round(_num(x), 2) for x in load[:3]],
        "memPct": _pct(mem.get("used"), mem.get("total")), "memUsedBytes": int(_num(mem.get("used"))), "memBytes": int(_num(mem.get("total"))),
        "rootPct": _pct(root.get("used"), root.get("total")), "rootUsedBytes": int(_num(root.get("used"))), "rootBytes": int(_num(root.get("total"))),
        "uptimeSec": int(_num(status.get("uptime"))),
        # The processor itself says whether it is a virtual one. Without its flags nobody knows.
        "formFactor": ("VM" if "hypervisor" in flags else "HW") if flags else "",
    }


def _guest(g: dict[str, Any]) -> dict[str, Any]:
    running = g.get("status") == "running"
    return {
        "vmid": g.get("vmid"), "name": str(g.get("name") or f"{g.get('type')}-{g.get('vmid')}"), "kind": "vm" if g.get("type") == "qemu" else "container",
        "status": str(g.get("status") or ""), "template": bool(g.get("template")), "lock": str(g.get("lock") or ""), "tags": str(g.get("tags") or ""),
        "cores": int(_num(g.get("maxcpu"))), "memBytes": int(_num(g.get("maxmem"))), "diskBytes": int(_num(g.get("maxdisk"))),
        "cpuPct": round(_num(g.get("cpu")) * 100, 1) if running else None, "memPct": _pct(g.get("mem"), g.get("maxmem")) if running else None,
        "uptimeSec": int(_num(g.get("uptime"))) if running else 0,
    }


def _ask_connection(conn: dict[str, Any]) -> dict[str, Any]:
    """{"nodes": [...], "cluster", "quorate"}, or {"error"…} when it can't be read."""
    got = _together({"res": lambda: _get(conn, "/cluster/resources"), "status": lambda: _get(conn, "/cluster/status")})
    if isinstance(got["res"], Exception):
        return {"nodes": [], "cluster": "", "quorate": True, **_said(got["res"])}
    items, status = _rows(got["res"]), _rows(_ok(got["status"]))  # the status needs the right Sys.Audit; the list of nodes does not
    cluster = next((c for c in status if c.get("type") == "cluster"), {})
    by_name = {str(n.get("name")): n for n in status if n.get("type") == "node"}
    names = [str(n["node"]) for n in items if n.get("type") == "node" and n.get("node")]
    online = {str(n.get("node")) for n in items if n.get("type") == "node" and n.get("status") == "online"}
    details = _together({n: (lambda n=n: _get(conn, f"/nodes/{urllib.parse.quote(n, safe='')}/status")) for n in names if n in online})
    nodes = []
    for n in sorted(names):
        short = next(x for x in items if x.get("type") == "node" and x.get("node") == n)
        sysinfo = _system(_dict(_ok(details.get(n))))
        guests = [_guest(g) for g in items if g.get("type") in ("qemu", "lxc") and g.get("node") == n]
        real = [g for g in guests if not g["template"]]
        nodes.append({
            "node": n, "online": n in online, "ip": str(_dict(by_name.get(n)).get("ip") or "") or (conn["host"] if len(names) == 1 else ""),
            "cpuPct": round(_num(short.get("cpu")) * 100, 1) if n in online else None, "memPct": _pct(short.get("mem"), short.get("maxmem")) if n in online else None,
            "cores": int(_num(short.get("maxcpu"))), "memBytes": int(_num(short.get("maxmem"))), "uptimeSec": int(_num(short.get("uptime"))),
            "version": sysinfo["version"], "formFactor": sysinfo["formFactor"], "system": sysinfo if _ok(details.get(n)) else None,
            "guests": sorted(guests, key=lambda g: (g["status"] != "running", g["template"], _num(g["vmid"]))),
            "guestRunning": sum(1 for g in real if g["status"] == "running"), "guestTotal": len(real),
        })
    return {"nodes": nodes, "cluster": str(cluster.get("name") or ""), "quorate": bool(cluster.get("quorate", True)),
            **({} if nodes else {"error_key": "pveNoRight", "error": "The token may not read this. Give it the role PVEAuditor on the path /."})}


def _cached(key: str, refresh: bool, ask: Callable[[], dict[str, Any]], ttl: float = _TTL) -> dict[str, Any]:
    with _LOCK:
        have = _CACHE.get(key)
    if have and not refresh and time.monotonic() - have[0] < ttl:
        return have[1]
    got = {**ask(), "lastChecked": now_iso()}
    with _LOCK:
        _CACHE[key] = (time.monotonic(), got)
    return got


def _forget(conn_id: str) -> None:
    for key in [k for k in _CACHE if k == conn_id or k.startswith(conn_id + ":")]:
        del _CACHE[key]


# --- the list ------------------------------------------------------------------------------------------------------

def _rows_of(conn: dict[str, Any], said: dict[str, Any], store: dict[str, Any], more: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = said["nodes"] or [{"node": n, "online": False} for n in store["seen"].get(conn["id"]) or [""]]  # not reached: as it was before
    out = []
    for n in nodes:
        nid = f"{conn['id']}:{n['node']}"
        detail = _ok(more.get(nid)) or _NOTHING
        out.append({
            "id": nid, "connectionId": conn["id"], "primary": conn["primary"], "node": n["node"], "cluster": said["cluster"],
            "name": n["node"] or conn.get("name") or conn["host"], "host": n.get("ip") or conn["host"], "connectionName": conn.get("name") or "",
            "connectionHost": conn["host"], "port": int(conn.get("port") or 8006), "tokenId": conn.get("tokenId") or "", "verifyTls": conn.get("verifyTls") is not False,
            "online": n["online"], "lastChecked": said["lastChecked"],
            **{k: said[k] for k in ("error", "error_key", "error_params") if said.get(k)},
            **{k: n.get(k) for k in ("version", "formFactor", "cpuPct", "memPct", "cores", "memBytes", "uptimeSec", "guestRunning", "guestTotal")},
            "alertCount": len(_alerts(n, said, detail)) if said["nodes"] else 1,
            "updateCount": None if detail["updates"] is None else len(detail["updates"]),
            **_own(conn, store, nid),
        })
    return out


def list_hosts(data_dir: Path, settings: dict[str, Any], refresh: bool = False, scope: set[str] | None = None) -> list[dict[str, Any]]:
    """Every node of every connection, a cluster that is reached in two ways only once."""
    with _LOCK:
        store = _load(data_dir)
    conns = _connections(store, settings)
    said = _together({c["id"]: (lambda c=c: _cached(c["id"], refresh, lambda: _ask_connection(c))) for c in conns})
    seen = {cid: [n["node"] for n in s["nodes"]] for cid, s in said.items() if not isinstance(s, Exception) and s["nodes"]}
    if any(store["seen"].get(cid) != names for cid, names in seen.items()):
        with _LOCK:
            now = _load(data_dir)
            now["seen"].update(seen)
            _save(data_dir, now)
    more = _together({f"{c['id']}:{n['node']}": (lambda c=c, n=n: _details(c, n["node"], refresh, _LIST_TTL))
                      for c in conns if not isinstance(said[c["id"]], Exception) for n in said[c["id"]]["nodes"] if n["online"]})
    out, have = [], set()
    for c in conns:
        if isinstance(said[c["id"]], Exception):
            raise said[c["id"]]
        for row in _rows_of(c, said[c["id"]], store, more):
            twin = (row["cluster"], row["node"], row["host"])
            if (row["cluster"] and twin in have) or (scope is not None and row["customerId"] not in scope):
                continue
            have.add(twin)
            out.append(row)
    return out


def _agent_of(row: dict[str, Any], rows: list[dict[str, Any]], agents: list[dict[str, Any]]) -> str:
    """The endpoint that is this same node: it has the address, or is the only one with the name."""
    name = lambda a: str(a.get("hostname") or "").split(".")[0].lower()  # noqa: E731
    at = [a for a in agents if row["host"] in (a.get("ip"), a.get("source_ip"))]
    if len(at) == 1:
        return str(at[0].get("agent_id") or "")
    called = [a for a in agents if row["node"] and name(a) == row["node"].lower() and str(a.get("os") or "").lower().startswith("linux")]
    alone = sum(1 for r in rows if r["node"].lower() == row["node"].lower()) == 1
    return str(called[0].get("agent_id") or "") if len(called) == 1 and alone else ""


# --- the page of a node --------------------------------------------------------------------------------------------

def _alerts(node: dict[str, Any], said: dict[str, Any], detail: dict[str, Any]) -> list[dict[str, Any]]:
    out = []

    def add(level: str, key: str, text: str, **params: Any) -> None:
        out.append({"level": level, "key": key, "params": params, "text": text.format(**params)})
    if not node["online"]:
        add("err", "pveAlNodeOffline", "{node} is offline.", node=node["node"])
    if not said["quorate"]:
        add("err", "pveAlQuorum", "Too few nodes of the cluster {name} are online to make changes (no quorum).", name=said["cluster"])
    for s in detail["storages"] or []:
        if s["enabled"] and not s["active"]:
            add("err", "pveAlStorageOff", "The storage {name} can't be reached.", name=s["name"])
        elif (s["usedPct"] or 0) >= _STORAGE_FULL:
            add("warn", "pveAlStorageFull", "The storage {name} is {pct} % full.", name=s["name"], pct=round(s["usedPct"]))
    for d in detail["disks"] or []:
        if d["health"] and d["health"].upper() not in ("PASSED", "OK", "UNKNOWN"):
            add("err", "pveAlDisk", "The disk {name} reports its health as {health}.", name=d["name"], health=d["health"])
        elif d["lifePct"] is not None and d["lifePct"] <= _WORN:
            add("warn", "pveAlWorn", "The disk {name} has {pct} % of its life left.", name=d["name"], pct=d["lifePct"])
    return out


def _disk(d: dict[str, Any]) -> dict[str, Any]:
    wear = d.get("wearout")  # Proxmox counts down from 100; "N/A" for a hard disk
    return {"name": str(d.get("devpath") or ""), "model": " ".join(x for x in (str(d.get("vendor") or "").strip(), str(d.get("model") or "").strip()) if x and x.lower() != "unknown"),
            "serial": "" if str(d.get("serial") or "").lower() == "unknown" else str(d.get("serial") or ""), "sizeBytes": int(_num(d.get("size"))),
            "type": str(d.get("type") or "").upper(), "use": str(d.get("used") or ""), "health": str(d.get("health") or ""),
            "lifePct": round(wear) if isinstance(wear, (int, float)) and not isinstance(wear, bool) and 0 <= wear <= 100 else None}


def _ask_node(conn: dict[str, Any], node: str) -> dict[str, Any]:
    """Storage, disks, updates and failed tasks. None where the token may not read it."""
    at = f"/nodes/{urllib.parse.quote(node, safe='')}"
    got = _together({
        "storage": lambda: _get(conn, at + "/storage"), "disks": lambda: _get(conn, at + "/disks/list"), "updates": lambda: _get(conn, at + "/apt/update"),
        "tasks": lambda: _get(conn, f"{at}/tasks?errors=1&limit=20&since={int(time.time()) - _TASK_DAYS * 86400}"),
    })
    part = lambda key, make: None if isinstance(got[key], Exception) else [make(x) for x in _rows(got[key])]  # noqa: E731
    return {
        "storages": part("storage", lambda s: {
            "name": str(s.get("storage") or ""), "type": str(s.get("type") or ""), "content": str(s.get("content") or ""), "shared": bool(s.get("shared")),
            "active": bool(s.get("active")), "enabled": s.get("enabled") not in (0, False), "usedBytes": int(_num(s.get("used"))), "sizeBytes": int(_num(s.get("total"))),
            "freeBytes": int(_num(s.get("avail"))), "usedPct": _pct(s.get("used"), s.get("total"))}),
        "disks": part("disks", _disk),
        "updates": part("updates", lambda u: {
            "name": str(u.get("Package") or ""), "title": str(u.get("Title") or ""), "from": str(u.get("OldVersion") or ""), "to": str(u.get("Version") or ""), "origin": str(u.get("Origin") or "")}),
        "tasks": part("tasks", lambda k: {
            "type": str(k.get("type") or ""), "about": str(k.get("id") or ""), "status": str(k.get("status") or "")[:240], "user": str(k.get("user") or ""), "ts": int(_num(k.get("starttime")))}),
    }


def _details(conn: dict[str, Any], node: str, refresh: bool, ttl: float) -> dict[str, Any]:
    return _cached(f"{conn['id']}:{node}", refresh, lambda: _ask_node(conn, node), ttl)


def host_detail(data_dir: Path, settings: dict[str, Any], node_id: str, refresh: bool = False) -> dict[str, Any] | None:
    if refresh:
        with _LOCK:
            _forget(node_id.split(":")[0])
    row = next((r for r in list_hosts(data_dir, settings) if r["id"] == node_id), None)
    if row is None:
        return None
    conn = next(c for c in _connections(_load(data_dir), settings) if c["id"] == row["connectionId"])
    said = _cached(conn["id"], False, lambda: _ask_connection(conn))
    node = next((n for n in said["nodes"] if n["node"] == row["node"]), None)
    more = _details(conn, node["node"], False, _TTL) if node and node["online"] else _NOTHING
    detail = {k: more[k] for k in _NOTHING}
    return {"ok": True, **row, "system": node["system"] if node else None, "guests": node["guests"] if node else [], **detail,
            "alerts": _alerts(node, said, detail) if node else []}


# --- changes -------------------------------------------------------------------------------------------------------

def _place(payload: dict[str, Any], old: dict[str, Any]) -> dict[str, str]:
    return {k: str(payload.get(k, old.get(k)) or "").strip()[:n] for k, n in (("customerId", 64), ("siteName", 80))}


def save_connection(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Adds a host, or changes one that was added here."""
    cid = str(payload.get("id") or "").strip()
    with _LOCK:
        store = _load(data_dir)
        old = next((h for h in store["hosts"] if h["id"] == cid), None)
        if cid and old is None:
            raise KeyedError("epErrGone", "This is no longer in the list.")
        rec = {"id": cid or f"pve_{secrets.token_hex(5)}", "name": str(payload.get("name") or "").strip()[:80],
               **checked_connection(payload, old or {}), **_place(payload, old or {}), "updatedAt": now_iso()}
        store["hosts"] = [h for h in store["hosts"] if h["id"] != rec["id"]] + [rec]
        if old and old.get("host") != rec["host"]:
            store["seen"].pop(rec["id"], None)
        _save(data_dir, store)
        _forget(rec["id"])
    return {"ok": True, "id": rec["id"]}


def save_node(data_dir: Path, row: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Customer, site and notes of one node."""
    with _LOCK:
        store = _load(data_dir)
        store["nodes"][row["id"]] = {**_place(payload, row), "notes": str(payload.get("notes", row["notes"]) or "")[:4000]}
        _save(data_dir, store)
    return {"ok": True, "id": row["id"]}


def delete_connection(data_dir: Path, conn_id: str) -> dict[str, Any]:
    """Forgets a host that was added here. The one of the settings card is removed there."""
    with _LOCK:
        store = _load(data_dir)
        left = [h for h in store["hosts"] if h["id"] != conn_id]
        if len(left) == len(store["hosts"]):
            raise KeyedError("epErrGone", "This is no longer in the list.")
        store["hosts"] = left
        store["nodes"] = {k: v for k, v in store["nodes"].items() if not k.startswith(conn_id + ":")}
        store["seen"].pop(conn_id, None)
        _save(data_dir, store)
        _forget(conn_id)
    return {"ok": True}


# --- HTTP routes ---------------------------------------------------------------------------------------------------

def _scope(req: Any) -> set[str] | None:
    from z9_rmm_roles import rmm_group_customer_scope
    sc = rmm_group_customer_scope(req.data_dir, req.group())
    return None if sc is None else set(sc)


def _may(req: Any, permission: str) -> bool:
    from z9_rmm_agent import check_rmm_permission, rmm_permission_error
    ok, err = check_rmm_permission(req.data_dir, req.group(), permission)
    if not ok:
        req.send(403, rmm_permission_error(err))
    return ok


def _in_scope(req: Any, *customers: Any) -> bool:
    """Whether a role that is limited to some customers may do this. Answers 403 otherwise."""
    sc = _scope(req)
    if sc is None or all(str(c or "") in sc for c in customers):
        return True
    req.send(403, {"ok": False, "error_key": "commonErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
    return False


def _gone(req: Any) -> None:
    req.send(404, {"ok": False, "error_key": "epErrGone", "error": "This is no longer in the list."})


def _fresh(req: Any) -> bool:
    return req.query("refresh") in ("1", "true", "yes")


def _route_list(req: Any) -> None:
    if not _may(req, "rmm_view"):
        return
    rows = list_hosts(req.data_dir, req.settings(), refresh=_fresh(req))
    from z9_rmm_store import _load_state
    agents = [a for a in _dict(_load_state(req.data_dir).get("agents")).values() if not a.get("revoked")]
    sc = _scope(req)
    out = [{**r, "agentId": _agent_of(r, rows, agents)} for r in rows if sc is None or r["customerId"] in sc]
    req.send(200, {"ok": True, "hosts": out, "count": len(out)})


def _route_detail(req: Any) -> None:
    if not _may(req, "rmm_view"):
        return
    got = host_detail(req.data_dir, req.settings(), req.query("id"), refresh=_fresh(req))
    sc = _scope(req)
    if got is None or (sc is not None and got["customerId"] not in sc):
        _gone(req)
    else:
        req.send(200, got)


def _route_save(req: Any) -> None:
    if not _may(req, "rmm_agent_admin"):
        return
    body = req.body(allow_empty=False)
    cid = str(body.get("id") or "")
    old = next((h for h in _load(req.data_dir)["hosts"] if h["id"] == cid), None)
    if _in_scope(req, body.get("customerId"), *([old.get("customerId")] if old else [])):
        req.send(200, save_connection(req.data_dir, body))


def _route_save_node(req: Any) -> None:
    if not _may(req, "rmm_agent_admin"):
        return
    body = req.body(allow_empty=False)
    row = next((r for r in list_hosts(req.data_dir, req.settings()) if r["id"] == str(body.get("id") or "")), None)
    if row is None:
        _gone(req)
    elif _in_scope(req, row["customerId"], body.get("customerId", row["customerId"])):
        req.send(200, save_node(req.data_dir, row, body))


def _route_delete(req: Any) -> None:
    if not _may(req, "rmm_agent_admin"):
        return
    cid = str(req.body(allow_empty=False).get("id") or "")
    old = next((h for h in _load(req.data_dir)["hosts"] if h["id"] == cid), None)
    if not old or _in_scope(req, old.get("customerId")):
        req.send(200, delete_connection(req.data_dir, cid))


ROUTES = [
    ("GET",  "/api/proxmox-hosts",           _route_list,      "rmm"),
    ("GET",  "/api/proxmox-hosts/detail",    _route_detail,    "rmm"),
    ("POST", "/api/proxmox-hosts/save",      _route_save,      "rmm", "settings:write"),
    ("POST", "/api/proxmox-hosts/save-node", _route_save_node, "rmm", "settings:write"),
    ("POST", "/api/proxmox-hosts/delete",    _route_delete,    "rmm", "settings:write"),
]
