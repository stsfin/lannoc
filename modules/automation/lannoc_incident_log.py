"""Incident timeline sync and post-mortem incident log.
Extracted from modules/core/lannoc_core_features.py.
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

# ---------------------------------------------------------------------------
# 2. Incident Timeline & Post-Mortem Log
# ---------------------------------------------------------------------------

_incidents_lock = threading.Lock()


def _incidents_file(data_dir: Path) -> Path:
    return data_dir / "incidents.json"


def _load_incidents_raw(data_dir: Path) -> list[dict[str, Any]]:
    fp = _incidents_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list):
                return [x for x in raw if isinstance(x, dict)]
        except Exception:
            pass
    return []


def _save_incidents_raw(data_dir: Path, items: list[dict[str, Any]]) -> None:
    items_sorted = sorted(items, key=lambda x: str(x.get("startedAt") or ""), reverse=True)[:150]
    _incidents_file(data_dir).write_text(json.dumps(items_sorted, indent=2), encoding="utf-8")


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


def sync_incidents_from_history(
    data_dir: Path,
    history_payload: dict[str, Any] | None,
    topology: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Auto-group recent outage events from history into incidents without duplicating existing ones."""
    with _incidents_lock:
        incidents = _load_incidents_raw(data_dir)
        # Deleted auto-grouped incidents stay deleted: their outage window would otherwise be grouped again.
        existing_windows = {str(x.get("autoKey") or "") for x in incidents if x.get("autoKey")} | _load_dismissed_keys(data_dir)
        node_labels = {
            str(n.get("id") or ""): str(n.get("label") or n.get("id") or "")
            for n in ((topology or {}).get("nodes") or [])
            if isinstance(n, dict)
        }

        events = list((history_payload or {}).get("events") or [])
        outage_events: list[tuple[float, dict[str, Any]]] = []
        for ev in events:
            if not isinstance(ev, dict):
                continue
            kind = str(ev.get("type") or ev.get("kind") or ev.get("event") or "").lower()
            msg = str(ev.get("message") or ev.get("summary") or "").lower()
            if any(w in kind for w in ("offline", "down", "outage")) or "went offline" in msg or "wan down" in msg:
                # History events carry "ts" as an ISO string ("2026-12-16T12:41:42+00:00"), older ones as epoch seconds.
                raw_ts = ev.get("ts")
                try:
                    ts = float(raw_ts or 0.0)
                except (TypeError, ValueError):
                    ts = _parse_iso_ts(str(raw_ts))
                ts = ts or _parse_iso_ts(str(ev.get("timestamp") or ev.get("time") or ""))
                if ts > 0:
                    outage_events.append((ts, ev))

        outage_events.sort(key=lambda x: x[0])

        # Group outage events within 15 minutes (900s) of each other
        groups: list[list[tuple[float, dict[str, Any]]]] = []
        for item in outage_events:
            if not groups or (item[0] - groups[-1][-1][0]) > 900.0:
                groups.append([item])
            else:
                groups[-1].append(item)

        changed = False
        # An auto-grouped outage logged while it was still going on stays "open" until the outage has been
        # over for 30 minutes; then it resolves itself, unless someone set its status by hand.
        now_ts = time.time()
        for inc in incidents:
            if inc.get("autoGrouped") and inc.get("status") == "open" and not inc.get("statusSetByUser"):
                end_ts = _parse_iso_ts(str(inc.get("startedAt") or "")) + 60.0 * float(inc.get("durationMin") or 0)
                if end_ts > 0 and now_ts - end_ts > 1800:
                    inc["status"] = "resolved"
                    inc["resolvedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end_ts))
                    changed = True

        for grp in groups[-25:]:
            start_ts = grp[0][0]
            end_ts = grp[-1][0]
            auto_key = f"auto-{int(start_ts // 900)}"
            if auto_key in existing_windows:
                continue
            affected_map: dict[str, str] = {}
            is_wan = False
            for _, ev in grp:
                nid = str(ev.get("nodeId") or ev.get("id") or "")
                lbl = str(ev.get("label") or node_labels.get(nid) or nid or "Network")
                if "wan" in str(ev.get("type") or "").lower() or "wan" in lbl.lower():
                    is_wan = True
                if nid or lbl:
                    affected_map[nid or lbl] = lbl
            affected = [{"id": k, "label": v} for k, v in list(affected_map.items())[:20]]
            sev = "critical" if (is_wan or len(affected) >= 3) else "warning"
            title = (
                f"WAN / Multi-Device Outage ({len(affected)} affected)"
                if is_wan or len(affected) >= 2
                else f"{affected[0]['label']} went offline"
                if affected
                else "Network Outage"
            )
            started_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_ts))
            dur_min = max(1, int(round((end_ts - start_ts) / 60.0)))
            incidents.append({
                "id": f"inc-{int(start_ts)}-{len(incidents)}",
                "autoKey": auto_key,
                "autoGrouped": True,
                "title": title[:120],
                "severity": sev,
                "status": "resolved" if (time.time() - end_ts) > 1800 else "open",
                "startedAt": started_iso,
                "resolvedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end_ts)) if (time.time() - end_ts) > 1800 else "",
                "durationMin": dur_min,
                "affectedNodes": affected,
                "rootCause": "",
                "resolution": "",
            })
            existing_windows.add(auto_key)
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
                existing["title"] = str(payload["title"]).strip()[:120]
            existing["severity"] = sev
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
                "durationMin": int(payload.get("durationMin") or 0),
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
        keys = [str(x.get("autoKey")) for x in gone if x.get("autoKey")]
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
    items = sync_incidents_from_history(req.data_dir, req.service("history_payload"), req.topology())
    req.send(200, {"ok": True, "incidents": items})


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
