"""Topology time travel: compare the map at two points in time.

One diff for every source a point in time can come from:
  - "live"          the map as it is now
  - "git:<sha>"     a commit of the Git topology backup (<data>/git-backup, topology.json)
  - "<snapshot id>" a snapshot captured by hand ("Capture snapshot", timemachine_snapshots.json, last 120)

Both cards use it: Tools → Topology Time-Travel & Visual Diff (/api/v42/timetravel) and the MSP hub's
Time-Machine tab (/api/v60/timemachine/*). Before, each had its own diff: the Git one showed added,
removed and IP/room changes against the live map, the snapshot one added, removed, online/offline and
link changes between two snapshots.
"""
from __future__ import annotations

import json
import re
import secrets
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

from lannoc_common import now_iso, read_json, write_json

_lock = threading.Lock()
MAX_SNAPSHOTS = 120
GIT_LOG_LIMIT = 25


# ── sources ──────────────────────────────────────────────────────────────────

def _snapshots_path(data_dir: Path) -> Path:
    return Path(data_dir) / "timemachine_snapshots.json"


def _git_repo(data_dir: Path) -> Path:
    return Path(data_dir) / "git-backup"


def _git_ready(data_dir: Path) -> bool:
    return (_git_repo(data_dir) / ".git").is_dir() and bool(shutil.which("git"))


def _safe_sha(sha: str) -> str:
    return re.sub(r"[^0-9a-fA-F]", "", str(sha or ""))[:40]


def _first_ip(n: dict[str, Any]) -> str:
    ips = n.get("ips")
    return str(n.get("ip") or (ips[0] if isinstance(ips, list) and ips else "") or "")


def _online(n: dict[str, Any]) -> bool | None:
    """True/False when the source says, None when it carries no status (topology.json in Git)."""
    if "online" in n:
        return bool(n.get("online")) or str(n.get("status") or "").lower() == "online"
    if n.get("status"):
        return str(n.get("status")).lower() == "online"
    return None


def _node(n: dict[str, Any]) -> dict[str, Any]:
    nid = str(n.get("id") or "")
    out = {"id": nid, "label": str(n.get("label") or nid), "ip": _first_ip(n), "online": _online(n)}
    if "room" in n:
        out["room"] = n.get("room")
    return out


def _link_key(lk: Any) -> str | None:
    if isinstance(lk, str):
        return lk
    if isinstance(lk, dict):
        return f"{lk.get('source') or lk.get('from')}->{lk.get('target') or lk.get('to')}"
    return None


def _from_topology(topo: Any) -> tuple[dict[str, dict[str, Any]], set[str]]:
    topo = topo if isinstance(topo, dict) else {}
    nodes = {str(n.get("id")): _node(n) for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    links = {k for k in (_link_key(lk) for lk in (topo.get("links") or [])) if k}
    return nodes, links


def _read_snapshots(data_dir: Path) -> list[dict[str, Any]]:
    rows = read_json(_snapshots_path(data_dir), [])
    return [r for r in rows if isinstance(r, dict) and r.get("id")] if isinstance(rows, list) else []


def _git_show(data_dir: Path, sha: str) -> dict[str, Any]:
    cp = subprocess.run(["git", "-C", str(_git_repo(data_dir)), "show", f"{sha}:topology.json"],
                        capture_output=True, text=True, timeout=5)
    if cp.returncode != 0:
        raise RuntimeError("Snapshot topology.json not found in commit")
    return json.loads(cp.stdout)


def _git_date(data_dir: Path, sha: str) -> str:
    try:
        cp = subprocess.run(["git", "-C", str(_git_repo(data_dir)), "show", "-s", "--format=%ci", sha],
                            capture_output=True, text=True, timeout=5)
        return (cp.stdout or "").strip()[:19]
    except Exception:
        return ""


def _load(data_dir: Path, ref: str, live_topology: dict[str, Any] | None) -> tuple[dict, set, dict[str, Any]]:
    """(nodes by id, link keys, {ref, kind, ts, label}) for one point in time. Raises LookupError/ValueError."""
    ref = str(ref or "").strip()
    if ref == "live":
        nodes, links = _from_topology(live_topology or {})
        return nodes, links, {"ref": "live", "kind": "live", "ts": now_iso(), "label": "live"}
    if ref.startswith("git:"):
        sha = _safe_sha(ref[4:])
        if len(sha) < 4 or not (_git_repo(data_dir) / ".git").is_dir():
            raise ValueError("Valid snapshot SHA and Git backup repo required")
        nodes, links = _from_topology(_git_show(data_dir, sha))
        return nodes, links, {"ref": f"git:{sha}", "kind": "git", "ts": _git_date(data_dir, sha), "label": sha[:10]}
    snap = next((r for r in _read_snapshots(data_dir) if r.get("id") == ref), None)
    if snap is None:
        raise LookupError("Snapshot ID not found")
    nodes = {str(n.get("id")): _node(n) for n in (snap.get("nodes") or []) if isinstance(n, dict) and n.get("id")}
    links = {str(k) for k in (snap.get("links") or []) if k}
    return nodes, links, {"ref": snap["id"], "kind": "snapshot", "ts": snap.get("ts") or "", "label": snap.get("label") or snap.get("ts") or ""}


# ── the one diff ─────────────────────────────────────────────────────────────

def compare(data_dir: Path, from_ref: str, to_ref: str, live_topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Everything that changed from one point in time to another.

    added / removed: devices; changed: IP or room (room only where both sides record it);
    went_offline / came_online: only where both sides record a status (Git commits do not);
    links_added / links_removed."""
    try:
        na, la, meta_a = _load(data_dir, from_ref, live_topology)
        nb, lb, meta_b = _load(data_dir, to_ref, live_topology)
    except (LookupError, ValueError, RuntimeError, json.JSONDecodeError, OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}
    changed = []
    for k in [k for k in nb if k in na]:
        a, b = na[k], nb[k]
        room_differs = "room" in a and "room" in b and a["room"] != b["room"]
        if a["ip"] != b["ip"] or room_differs:
            row = {"id": k, "label": b["label"], "oldIp": a["ip"], "newIp": b["ip"]}
            if room_differs:
                row.update({"oldRoom": a["room"], "newRoom": b["room"]})
            changed.append(row)
    both_status = [k for k in nb if k in na and na[k]["online"] is not None and nb[k]["online"] is not None]
    return {
        "ok": True,
        "from": meta_a,
        "to": meta_b,
        "added": [nb[k] for k in nb if k not in na],
        "removed": [na[k] for k in na if k not in nb],
        "changed": changed,
        "went_offline": [nb[k] for k in both_status if na[k]["online"] and not nb[k]["online"]],
        "came_online": [nb[k] for k in both_status if not na[k]["online"] and nb[k]["online"]],
        "status_compared": bool(both_status),
        "links_added": sorted(lb - la),
        "links_removed": sorted(la - lb),
    }


# ── snapshots captured by hand ───────────────────────────────────────────────

def save_topology_snapshot(data_dir: Path, topology: dict[str, Any], label: str = "") -> dict[str, Any]:
    nodes, links = _from_topology(topology)
    ts = now_iso()
    snap = {
        "id": "snap_" + secrets.token_hex(4),
        "ts": ts,
        "label": str(label or ts)[:120],
        "nodes": [{**n, "online": bool(n["online"])} for n in nodes.values()],
        "links": sorted(links),
    }
    with _lock:
        rows = _read_snapshots(data_dir)
        rows.append(snap)
        write_json(_snapshots_path(data_dir), rows[-MAX_SNAPSHOTS:])
    return {"ok": True, "snapshot": {"id": snap["id"], "ts": snap["ts"], "label": snap["label"], "node_count": len(snap["nodes"])}}


def list_topology_snapshots(data_dir: Path) -> dict[str, Any]:
    rows = _read_snapshots(data_dir)
    summary = [{"id": r["id"], "ts": r.get("ts") or "", "label": r.get("label") or r.get("ts") or "", "node_count": len(r.get("nodes") or [])} for r in rows]
    return {"ok": True, "snapshots": list(reversed(summary))}


def diff_topology_snapshots(data_dir: Path, from_id: str, to_id: str, live_topology: dict[str, Any] | None = None) -> dict[str, Any]:
    """Old name for compare(); kept for imports."""
    return compare(data_dir, from_id, to_id, live_topology)


# ── Git topology backup commits ──────────────────────────────────────────────

def list_git_snapshots(data_dir: Path) -> dict[str, Any]:
    if not _git_ready(data_dir):
        return {"ok": True, "available": False, "snapshots": []}
    try:
        cp = subprocess.run(["git", "-C", str(_git_repo(data_dir)), "log", "-n", str(GIT_LOG_LIMIT), "--pretty=format:%H|%ci|%s"],
                            capture_output=True, text=True, timeout=5)
        snaps = []
        for ln in (cp.stdout or "").splitlines():
            parts = ln.split("|", 2)
            if len(parts) == 3:
                snaps.append({"sha": parts[0][:10], "fullSha": parts[0], "date": parts[1][:19], "msg": parts[2], "ref": f"git:{parts[0]}"})
        return {"ok": True, "available": True, "snapshots": snaps}
    except Exception as exc:
        return {"ok": False, "available": False, "error": str(exc), "snapshots": []}


def diff_git_against_live(data_dir: Path, current_topo: dict[str, Any], sha: str) -> dict[str, Any]:
    """/api/v42/timetravel?sha=: a Git commit against the live map. Raises on a bad SHA, as before."""
    safe = _safe_sha(sha)
    if not safe or not (_git_repo(data_dir) / ".git").is_dir():
        raise ValueError("Valid snapshot SHA and Git backup repo required")
    res = compare(data_dir, f"git:{safe}", "live", current_topo)
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "Compare failed")
    res["sha"] = safe[:10]
    return res


def list_sources(data_dir: Path) -> dict[str, Any]:
    """Every point in time the map can be compared at: snapshots (newest first) and Git commits."""
    return {"ok": True, "snapshots": list_topology_snapshots(data_dir)["snapshots"], "git": list_git_snapshots(data_dir)}


# ── routes ───────────────────────────────────────────────────────────────────

def route_v42_timetravel(req: Any) -> None:
    sha = req.query("sha").strip()
    if not sha:
        req.send(200, list_git_snapshots(req.data_dir))
        return
    try:
        req.send(200, diff_git_against_live(req.data_dir, req.topology(), sha))
    except Exception as exc:
        req.send(400, {"ok": False, "error": str(exc)})


def route_snapshots(req: Any) -> None:
    req.send(200, list_sources(req.data_dir))


def route_diff(req: Any) -> None:
    req.send_result(compare(req.data_dir, req.query("from"), req.query("to"), req.topology()))


def route_snapshot(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, save_topology_snapshot(req.data_dir, req.topology(), label=str(body.get("label") or "")))


ROUTES = [
    ("GET", "/api/v42/timetravel", route_v42_timetravel, "ops_radars"),
    ("GET", "/api/v60/timemachine/snapshots", route_snapshots, "ops_radars"),
    ("GET", "/api/v60/timemachine/diff", route_diff, "ops_radars"),
    ("POST", "/api/v60/timemachine/snapshot", route_snapshot, "ops_radars"),
]
