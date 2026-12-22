"""Z9 Control Center: what the Test and Sync routes of the network clients share.

The Sagemcom, SNMP, HP iLO, MikroTik SwOS and RouterOS, Zyxel Nebula, HP Aruba and Aruba Central clients each list their own
routes in their client file. A sync reads the device, merges the answer into the map, bumps the map version and saves, all
under the scan lock; sync_one() does that for one device or cloud account, sync_list() for a list of saved devices.

The client objects, the saved device lists and the last-known status stay in serve_map, because Settings and the scan loop
use them too. The "network_clients" service hands them over: {name: {"client", "status", "devices"}}.
"""
from __future__ import annotations

import datetime
import time
from typing import Any, Callable


class NoneAnswered(RuntimeError):
    """None of the devices of a sync answered; the text is their errors."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors[:3]) + (f" (+{len(errors) - 3})" if len(errors) > 3 else ""))


def client_state(req: Any, name: str) -> dict[str, Any]:
    return req.service("network_clients")[name]


def form(req: Any, key: str) -> dict[str, Any] | None:
    """What the operator typed (the body, or its part under key), or None after answering 400 to a body that is no object."""
    body = req.http._read_json_body(allow_empty=True)
    if not isinstance(body, dict):
        req.send(400, {"ok": False, "error": "Invalid JSON body"})
        return None
    return body[key] if isinstance(body.get(key), dict) else body


def typed(inc: dict[str, Any], key: str, saved: Any) -> Any:
    """The typed value, or the saved one when the field is missing or empty."""
    return inc[key] if inc.get(key) not in (None, "") else saved


def saved_device(state: dict[str, Any], device_id: str) -> dict[str, Any] | None:
    return next((d for d in state["devices"] if d.get("id") == device_id), None) if device_id else None


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _bump_and_save(req: Any, topo: dict[str, Any]) -> int:
    meta = topo.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def _counts(res: dict[str, Any]) -> dict[str, Any]:
    return {"matched": res.get("matched", 0), "imported": res.get("imported", 0), "unmatched": res.get("unmatched", 0),
            "unmatchedSample": res.get("unmatchedSample") or []}


def sync_one(req: Any, name: str, apply: Callable[..., dict[str, Any]], *, not_configured: dict[str, Any], status: Callable[[dict[str, Any]], dict[str, Any]],
             extra: Callable[[dict[str, Any]], dict[str, Any]] = lambda res: {}, with_host: bool = True) -> dict[str, Any] | None:
    """Syncs one device or cloud account and answers. status(snapshot) gives the status fields of this client, extra(result)
    more answer fields. Returns the answer, or None when it was refused or failed."""
    state = client_state(req, name)
    client, last = state["client"], state["status"]
    if not client.is_configured:
        req.send(400, {"ok": False, **not_configured})
        return None
    try:
        import_unmatched = bool(req.body(allow_empty=True).get("importUnmatched"))
        now_iso, t0 = _now_iso(), time.monotonic()
        with req.service("scan_lock"):
            snap = client.fetch_snapshot()
            topo = req.topology()
            res = apply(topo, snap, now_iso, import_unmatched=import_unmatched, **({"host": client.cfg.host} if with_host else {}))
            version = _bump_and_save(req, topo)
            last.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, **status(snap)})
    except Exception as exc:
        last.update({"connected": False, "lastError": str(exc)})
        req.send(400, {"ok": False, "error": str(exc)})
        return None
    out = {"ok": True, "durationMs": int((time.monotonic() - t0) * 1000), "version": version, "snapshot": snap,
           **_counts(res), **extra(res), "topology": topo}
    req.send(200, out)
    return out


def sync_list(req: Any, name: str, id_field: str, fetch: Callable[[Any, dict[str, Any]], dict[str, Any]], apply: Callable[..., dict[str, Any]], *,
              disabled: str, none_configured: str, on_synced: Callable[[dict[str, Any], dict[str, Any]], None] | None = None,
              fallback: Callable[[Any], list[dict[str, Any]]] = lambda client: []) -> None:
    """Syncs the saved devices that have a host and a password (or the one named by id_field in the body) and answers.
    on_synced(status, last snapshot) sets the status fields of this client; fallback(client) gives the devices to use
    when none is saved."""
    state = client_state(req, name)
    client, last = state["client"], state["status"]
    try:
        body = req.body(allow_empty=True)
        only = str(body.get(id_field) or "").strip()
        import_unmatched = bool(body.get("importUnmatched"))
        if not client.cfg.enabled:
            req.send(400, {"ok": False, "error": disabled})
            return
        targets = [d for d in state["devices"] if (not only or d.get("id") == only) and d.get("host") and d.get("password")] or fallback(client)
        if not targets:
            req.send(400, {"ok": False, "error": none_configured})
            return
        now_iso, t0 = _now_iso(), time.monotonic()
        total = {"matched": 0, "imported": 0, "unmatched": 0}
        sample: list[dict[str, Any]] = []
        synced, errors, last_snap = 0, [], None
        with req.service("scan_lock"):
            topo = req.topology()
            for d in targets:
                try:
                    snap = fetch(client, d)
                    res = apply(topo, snap, now_iso, host=d["host"], import_unmatched=import_unmatched)
                    for k in total:
                        total[k] += int(res.get(k) or 0)
                    sample.extend(res.get("unmatchedSample") or [])
                    synced += 1
                    last_snap = snap
                except Exception as exc:
                    errors.append(f"{d.get('name') or d['host']}: {exc}")
            if not synced:  # nothing answered: say so and leave the map as it is
                raise NoneAnswered(errors)
            version = _bump_and_save(req, topo)
            last.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None})
            if on_synced:
                on_synced(last, last_snap)
            else:
                last["syncedCount"] = synced
        req.send(200, {"ok": True, "synced": synced, **total, "unmatchedSample": sample[:6], "errors": errors,
                       "durationMs": int((time.monotonic() - t0) * 1000), "version": version, "snapshot": last_snap, "topology": topo})
    except Exception as exc:
        last.update({"connected": False, "lastError": str(exc)})
        req.send(400, {"ok": False, "error": str(exc)})
