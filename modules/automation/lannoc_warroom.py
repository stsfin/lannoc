"""The war room (/api/v53/warroom*): who leads an outage, notes on devices, and device locks.

While a device is locked, restarting it or cycling its power from here is refused for everybody else (lock_refusal),
unless they confirm that they want to go on anyway. Flows and self-healing leave it alone (automation_lock).
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from lannoc_common import append_audit, node_ips, now_iso as _now_iso, read_json as _read_json, write_json as _write_json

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
    vals = [
        node.get("id"), node.get("label"), node.get("name"), node.get("hostname"),
        node.get("smartPlugTarget"), node.get("plugTarget"), node.get("haPlugEntity"),
        node.get("poweredByPlug"), node.get("powersDeviceId"),
        *node_ips(node),
    ]
    return {str(v).strip().lower() for v in vals if v}


def get_smart_plug_links(data_dir: Path) -> Dict[str, str]:
    """Mapping of smart plug target (entity_id or IP/host, lowercase) -> topology nodeId."""
    st = _read_json(_warroom_file(data_dir), _default_warroom())
    raw = st.get("plugLinks") if isinstance(st, dict) else None
    if not isinstance(raw, dict):
        return {}
    return {str(k).strip().lower(): str(v).strip() for k, v in raw.items() if str(k).strip() and str(v).strip()}


def set_smart_plug_link(data_dir: Path, target: str, node_id: str) -> Dict[str, Any]:
    tgt = str(target or "").strip().lower()[:120]
    nid = str(node_id or "").strip()[:80]
    if not tgt:
        return {"ok": False, "error": "target is required"}
    with _wr_lock:
        st = _read_json(_warroom_file(data_dir), _default_warroom())
        if not isinstance(st, dict):
            st = _default_warroom()
        links = st.setdefault("plugLinks", {})
        if not isinstance(links, dict):
            links = {}
            st["plugLinks"] = links
        if nid:
            links[tgt] = nid
        else:
            links.pop(tgt, None)
        _write_json(_warroom_file(data_dir), st)
    return {"ok": True, "plugLinks": get_smart_plug_links(data_dir)}


def find_device_lock(data_dir: Path, topology: Dict[str, Any], devices: List[Any], owner: Optional[str]) -> Optional[Dict[str, Any]]:
    """Somebody else's lock on one of the devices, each given by map id, name, address, or linked smart plug target."""
    locks = [lk for lk in get_warroom_state(data_dir)["locks"] if lk.get("owner") != owner]
    asked = {str(d).strip().lower() for d in devices if d}
    if not locks or not asked:
        return None
    plug_links = get_smart_plug_links(data_dir)
    for tgt, nid in plug_links.items():
        if tgt in asked:
            asked.add(nid.lower())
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


def route_v53_warroom_plug_links_get(req: Any) -> None:
    req.send(200, {"ok": True, "plugLinks": get_smart_plug_links(req.data_dir)})


def route_v53_warroom_plug_links_post(req: Any) -> None:
    body = req.body()
    res = set_smart_plug_link(req.data_dir, str(body.get("target") or ""), str(body.get("nodeId") or ""))
    req.send(200 if res.get("ok") else 400, res)


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v53/warroom", route_v53_warroom_get, "psa_billing"),
    ("POST", "/api/v53/warroom/incident", route_v53_warroom_incident, "psa_billing"),
    ("POST", "/api/v53/warroom/note", route_v53_warroom_note, "psa_billing"),
    ("POST", "/api/v53/warroom/note/delete", route_v53_warroom_note_delete, "psa_billing"),
    ("POST", "/api/v53/warroom/lock", route_v53_warroom_lock, "psa_billing"),
    ("POST", "/api/v53/warroom/unlock", route_v53_warroom_unlock, "psa_billing"),
    ("GET", "/api/v53/warroom/plug-links", route_v53_warroom_plug_links_get, "psa_billing"),
    ("POST", "/api/v53/warroom/plug-links", route_v53_warroom_plug_links_post, "psa_billing"),
]
