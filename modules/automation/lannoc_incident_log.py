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


