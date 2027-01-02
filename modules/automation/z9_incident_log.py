"""Incident timeline sync and post-mortem incident log."""
from __future__ import annotations

import datetime
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json, number_between, to_float as _to_float

# ---------------------------------------------------------------------------
# 2. Incident Timeline & Post-Mortem Log
# ---------------------------------------------------------------------------

_incidents_lock = threading.Lock()


def _incidents_file(data_dir: Path) -> Path:
    return data_dir / "incidents.json"


def _load_incidents_raw(data_dir: Path) -> list[dict[str, Any]]:
    raw = _read_json(_incidents_file(data_dir), [])
    return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []


def _save_incidents_raw(data_dir: Path, items: list[dict[str, Any]]) -> None:
    _write_json(_incidents_file(data_dir), sorted(items, key=lambda x: str(x.get("startedAt") or ""), reverse=True)[:150])


def _dismissed_file(data_dir: Path) -> Path:
    return data_dir / "incidents_dismissed.json"


def _load_dismissed_keys(data_dir: Path) -> set[str]:
    raw = _read_json(_dismissed_file(data_dir), [])
    return {str(x) for x in raw} if isinstance(raw, list) else set()


def _parse_iso_ts(val: str) -> float:
    if not val:
        return 0.0
    try:
        s = val.replace("Z", "+00:00")
        return datetime.datetime.fromisoformat(s).timestamp()
    except Exception:
        return 0.0


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _outages(history_payload: dict[str, Any] | None, nodes: dict[str, dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """Every outage in the history, oldest first: {start, end, id, label, wan}. end is None while the device is offline."""
    rows = []
    for ev in (history_payload or {}).get("events") or []:
        if not isinstance(ev, dict):
            continue
        kind = str(ev.get("type") or ev.get("kind") or ev.get("event") or "").lower()
        # History events carry "ts" as an ISO string ("2026-12-16T12:41:42+00:00"), older ones as epoch seconds.
        raw = ev.get("ts") or ev.get("timestamp") or ev.get("time")
        ts = _to_float(raw) or _parse_iso_ts(str(raw or ""))
        down = any(w in kind for w in ("offline", "down", "outage"))
        if ts and (down or kind in ("online", "device_online", "up")):
            rows.append((ts, down, ev))
    rows.sort(key=lambda r: r[0])
    found: list[dict[str, Any]] = []
    going: dict[str, dict[str, Any]] = {}
    for ts, down, ev in rows:
        nid = str(ev.get("nodeId") or ev.get("id") or "")
        node = nodes.get(nid) or {}
        label = str(node.get("label") or ev.get("label") or nid or "?")
        key = nid or label
        if not down:
            if key in going:
                going.pop(key)["end"] = ts
        elif key not in going:
            wan = str(node.get("category") or "").lower() in ("wan", "modem") or bool(re.search(r"\bwan\b", label, re.I))
            going[key] = {"start": ts, "end": None, "id": key, "label": label, "wan": wan}
            found.append(going[key])
    for key, out in going.items():
        if (nodes.get(key) or {}).get("online") is not False:  # back or gone from the map, and nobody saw when
            out["end"], out["guess"] = out["start"], True
    return found


def _describe(group: list[dict[str, Any]], now: float) -> dict[str, Any]:
    """What an incident says about a group of outages."""
    affected = {o["id"]: o["label"] for o in group}
    wan, n, start = any(o["wan"] for o in group), len(affected), group[0]["start"]
    if wan:
        title = ("incAutoWan", "Internet connection down ({n} devices offline)", {"n": n})
    elif n > 1:
        title = ("incAutoMany", "{n} devices went offline", {"n": n})
    else:
        title = ("incAutoOne", "{name} went offline", {"name": group[0]["label"]})
    going = any(o["end"] is None for o in group)
    end = now if going else max(o["end"] for o in group)
    over = not going and (now - end > 1800 or not any(o.get("guess") for o in group))
    return {
        "titleKey": title[0], "titleParams": title[2], "title": title[1].format(**title[2])[:120],
        "severity": "critical" if wan or n >= 3 else "warning",
        "status": "resolved" if over else "open", "resolvedAt": _iso(end) if over else "",
        "startedAt": _iso(start), "durationMin": max(1, round((end - start) / 60)),
        "affectedNodes": [{"id": k, "label": v} for k, v in list(affected.items())[:20]],
    }


def sync_incidents_from_history(
    data_dir: Path,
    history_payload: dict[str, Any] | None,
    topology: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Keeps an incident for every outage in the history: outages that begin within 15 minutes of each other are one. It
    stays open while a device in it is offline. What a person has set (status, title) stays as it is."""
    nodes = {str(n["id"]): n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) and n.get("id")}
    now = time.time()
    groups: list[list[dict[str, Any]]] = []
    for out in _outages(history_payload, nodes, now):
        if groups and out["start"] - groups[-1][-1]["start"] <= 900:
            groups[-1].append(out)
        else:
            groups.append([out])
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        # An incident knows its outages by quarter hours, so it is still recognised when the oldest have left the history.
        by_key = {k: inc for inc in incidents for k in (inc.get("autoKey"), *(inc.get("autoKeys") or [])) if k}
        deleted = _load_dismissed_keys(data_dir)
        changed, seen = False, set()
        for grp in groups[-25:]:
            keys = [f"auto-{int(o['start'] // 900)}" for o in grp]
            if deleted.intersection(keys):
                continue
            facts = _describe(grp, now)
            inc = next((by_key[k] for k in keys if k in by_key), None)
            if inc is None:
                inc = {"id": f"inc-{int(grp[0]['start'])}-{len(incidents)}", "autoKey": keys[0], "autoGrouped": True, "rootCause": "", "resolution": ""}
                incidents.append(inc)
            seen.add(id(inc))
            if str(inc.get("startedAt") or "~") < facts["startedAt"]:  # its first outages have left the history
                started = _parse_iso_ts(inc["startedAt"])
                facts["durationMin"] += max(0, round((grp[0]["start"] - started) / 60))
                facts["startedAt"] = inc["startedAt"]
                old = {str(a.get("id")): a for a in inc.get("affectedNodes") or [] if isinstance(a, dict)}
                if set(old) - {a["id"] for a in facts["affectedNodes"]}:
                    for k in ("affectedNodes", "title", "titleKey", "titleParams", "severity"):
                        facts.pop(k)
            if inc.get("statusSetByUser"):
                for k in ("status", "resolvedAt", "durationMin"):
                    facts.pop(k)
            if inc.get("titleSetByUser"):
                for k in ("title", "titleKey", "titleParams"):
                    facts.pop(k, None)
            if inc.get("severitySetByUser"):
                facts.pop("severity", None)
            facts["autoKeys"] = sorted({*(inc.get("autoKeys") or []), *keys})
            if any(inc.get(k) != v for k, v in facts.items() if k != "durationMin" or facts.get("status") != "open"):
                changed = True
            inc.update(facts)
        for inc in incidents:  # an open one that the history no longer mentions ends when its devices answer again
            if inc.get("autoGrouped") and inc.get("status") == "open" and not inc.get("statusSetByUser") and id(inc) not in seen:
                ids = [str(a.get("id")) for a in inc.get("affectedNodes") or [] if isinstance(a, dict)]
                if not any((nodes.get(i) or {}).get("online") is False for i in ids):
                    started = _parse_iso_ts(str(inc.get("startedAt") or "")) or now
                    inc.update(status="resolved", resolvedAt=_iso(min(now, started + 60 * float(inc.get("durationMin") or 0))))
                    changed = True
        if changed:
            _save_incidents_raw(data_dir, incidents)
        return sorted(incidents, key=lambda x: str(x.get("startedAt") or ""), reverse=True)


def save_incident(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Create or update an incident with post-mortem root cause & resolution notes."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid incident payload")
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        inc_id = str(payload.get("id") or "").strip()
        existing = next((x for x in incidents if x.get("id") == inc_id), None) if inc_id else None

        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        sev = str(payload.get("severity") or (existing or {}).get("severity") or "warning").lower()
        if sev not in ("critical", "warning", "info"):
            sev = "warning"
        status = str(payload.get("status") or (existing or {}).get("status") or "open").lower()
        if status not in ("open", "resolved"):
            status = "open"

        if existing is not None:
            if "title" in payload and str(payload["title"]).strip():
                title = str(payload["title"]).strip()[:120]
                if title != existing.get("title"):
                    existing.update(title=title, titleSetByUser=True)
                    existing.pop("titleKey", None)
            if sev != existing.get("severity"):
                existing.update(severity=sev, severitySetByUser=True)
            if "status" in payload and status != existing.get("status"):
                existing["statusSetByUser"] = True
            existing["status"] = status
            if status == "open":
                existing["closed"] = False
            if status == "resolved" and not existing.get("resolvedAt"):
                existing["resolvedAt"] = now_iso
            elif status == "open":
                existing["resolvedAt"] = ""
            if "rootCause" in payload:
                existing["rootCause"] = str(payload.get("rootCause") or "")[:2000]
            if "resolution" in payload:
                existing["resolution"] = str(payload.get("resolution") or "")[:2000]
            if isinstance(payload.get("affectedNodes"), list):
                existing["affectedNodes"] = payload["affectedNodes"][:30]
            record = existing
        else:
            title = str(payload.get("title") or "").strip()[:120]
            if not title:
                raise ValueError("Incident title is required")
            record = {
                "id": f"inc-{int(time.time() * 1000)}",
                "autoKey": "",
                "autoGrouped": False,
                "title": title,
                "severity": sev,
                "status": status,
                "startedAt": str(payload.get("startedAt") or now_iso),
                "resolvedAt": now_iso if status == "resolved" else "",
                "durationMin": int(number_between("durationMin", payload.get("durationMin") or 0, 0, 525600)),
                "affectedNodes": payload.get("affectedNodes") if isinstance(payload.get("affectedNodes"), list) else [],
                "rootCause": str(payload.get("rootCause") or "")[:2000],
                "resolution": str(payload.get("resolution") or "")[:2000],
            }
            incidents.append(record)

        _save_incidents_raw(data_dir, incidents)
        return record


def delete_incident(data_dir: Path, inc_id: str) -> bool:
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        gone = [x for x in incidents if x.get("id") == inc_id]
        if not gone:
            return False
        keys = [str(k) for x in gone for k in (x.get("autoKey"), *(x.get("autoKeys") or [])) if k]
        if keys:
            dismissed = sorted(_load_dismissed_keys(data_dir) | set(keys))[-500:]
            _write_json(_dismissed_file(data_dir), dismissed)
        _save_incidents_raw(data_dir, [x for x in incidents if x.get("id") != inc_id])
        return True


# ---------------------------------------------------------------------------
# The runbook card's incident list (v42) lives in this log too
# ---------------------------------------------------------------------------
# Older versions kept the Audit runbook card's incidents in settings.json under "v42Incidents"
# ({id, ts "YYYY-MM-DD HH:MM" local time, title, severity warn|..., node, notes, resolved}).
# They are moved into incidents.json once at startup; the old /api/v42/incidents/* routes now
# write here too.

_RUNBOOK_SEVERITY = {"warn": "warning", "warning": "warning", "crit": "critical", "critical": "critical",
                     "error": "critical", "err": "critical", "info": "info"}


def _runbook_started_at(ts: str) -> str:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.mktime(time.strptime(str(ts).strip(), "%Y-%m-%d %H:%M"))))
    except (ValueError, OverflowError):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _from_runbook_row(row: dict[str, Any]) -> dict[str, Any] | None:
    title = str(row.get("title") or "").strip()[:120]
    if not title:
        return None
    node = str(row.get("node") or "").strip()
    resolved = bool(row.get("resolved"))
    return {
        "id": str(row.get("id") or "").strip() or f"inc-v42-{secrets.token_hex(5)}",
        "autoKey": "",
        "autoGrouped": False,
        "title": title,
        "severity": _RUNBOOK_SEVERITY.get(str(row.get("severity") or "warn").lower(), "warning"),
        "status": "resolved" if resolved else "open",
        "startedAt": _runbook_started_at(str(row.get("ts") or "")),
        "resolvedAt": "",
        "durationMin": 0,
        "affectedNodes": [{"id": node, "label": node}] if node else [],
        "rootCause": str(row.get("notes") or "").strip()[:2000],
        "resolution": "",
        "source": "runbook",
    }


def migrate_runbook_incidents(data_dir: Path, saved: dict[str, Any]) -> int | None:
    """Move settings["v42Incidents"] into incidents.json. Returns how many were added, or None when
    settings held no such key (nothing to write back)."""
    if not isinstance(saved, dict) or "v42Incidents" not in saved:
        return None
    rows = saved.get("v42Incidents")
    added = 0
    if isinstance(rows, list) and rows:
        with _incidents_lock:
            incidents = _load_incidents_raw(data_dir)
            ids = {str(x.get("id") or "") for x in incidents}
            for row in rows:
                rec = _from_runbook_row(row) if isinstance(row, dict) else None
                if rec is None or rec["id"] in ids:
                    continue
                incidents.append(rec)
                ids.add(rec["id"])
                added += 1
            if added:
                _save_incidents_raw(data_dir, incidents)
    saved.pop("v42Incidents", None)
    return added


def _runbook_view(inc: dict[str, Any]) -> dict[str, Any]:
    started = _parse_iso_ts(str(inc.get("startedAt") or ""))
    nodes = inc.get("affectedNodes") if isinstance(inc.get("affectedNodes"), list) else []
    return {
        "id": str(inc.get("id") or ""),
        "ts": time.strftime("%Y-%m-%d %H:%M", time.localtime(started)) if started else "",
        "title": str(inc.get("title") or ""),
        "severity": str(inc.get("severity") or "warning"),
        "node": str((nodes[0] or {}).get("id") or "") if nodes and isinstance(nodes[0], dict) else "",
        "notes": str(inc.get("rootCause") or ""),
        "resolved": inc.get("status") == "resolved",
    }


def runbook_incidents(data_dir: Path, limit: int = 50) -> list[dict[str, Any]]:
    """The incident log in the runbook card's old shape (newest first, closed ones left out)."""
    items = sorted(_load_incidents_raw(data_dir), key=lambda x: str(x.get("startedAt") or ""), reverse=True)
    return [_runbook_view(x) for x in items if not x.get("closed")][:limit]


def add_runbook_incident(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    """/api/v42/incidents/add: a new incident in the log."""
    body = body if isinstance(body, dict) else {}
    node = str(body.get("node") or "").strip()
    rec = save_incident(data_dir, {
        "title": body.get("title"),
        "severity": _RUNBOOK_SEVERITY.get(str(body.get("severity") or "warn").lower(), "warning"),
        "status": "resolved" if body.get("resolved") else "open",
        "affectedNodes": [{"id": node, "label": node}] if node else [],
        "rootCause": str(body.get("notes") or "").strip(),
    })
    return {"ok": True, "incident": _runbook_view(rec), "incidents": runbook_incidents(data_dir)}


def toggle_runbook_incident(data_dir: Path, inc_id: str) -> list[dict[str, Any]]:
    """/api/v42/incidents/resolve: flips open <-> resolved, as the runbook card's button always did."""
    with _incidents_lock:
        cur = next((x for x in _load_incidents_raw(data_dir) if str(x.get("id")) == str(inc_id)), None)
    if cur is not None:
        save_incident(data_dir, {"id": cur["id"], "status": "open" if cur.get("status") == "resolved" else "resolved"})
    return runbook_incidents(data_dir)


def close_resolved_incidents(data_dir: Path) -> int:
    """Close every resolved incident at once. Closed incidents keep their post-mortem notes and are hidden
    from the card until "Show closed" is ticked; reopening one opens it again."""
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        count = 0
        for inc in incidents:
            if inc.get("status") == "resolved" and not inc.get("closed"):
                inc["closed"] = True
                count += 1
        if count:
            _save_incidents_raw(data_dir, incidents)
        return count


# ── Routes (/api/v28/incidents: list, save, close resolved, delete) ──

def _route_incidents_get(req: Any) -> None:
    from z9_incident_links import tickets_for
    from z9_register_rights import without_items
    items = sync_incidents_from_history(req.data_dir, req.service("history_payload"), req.topology())
    req.send(200, {"ok": True, "incidents": without_items(req, items), "tickets": tickets_for(req, items)})


def _route_incidents_post(req: Any) -> None:
    req.send(200, {"ok": True, "incident": save_incident(req.data_dir, req.body(allow_empty=False))})


def _route_incidents_close_resolved(req: Any) -> None:
    req.send(200, {"ok": True, "closed": close_resolved_incidents(req.data_dir)})


def _route_incidents_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "deleted": delete_incident(req.data_dir, str(body.get("id") or "").strip())})


ROUTES = [
    ("GET",  "/api/v28/incidents",                 _route_incidents_get,             None),
    ("POST", "/api/v28/incidents",                 _route_incidents_post,            None),
    ("POST", "/api/v28/incidents/close-resolved",  _route_incidents_close_resolved,  None),
    ("POST", "/api/v28/incidents/delete",          _route_incidents_delete,          None),
]
