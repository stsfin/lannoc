#!/usr/bin/env python3
"""Z9 Control Center — Canary / Patch-Ring Rollouts (Pilot → Production).

Rolls OS and third-party updates to a Pilot Asset Group first, monitors Pilot
endpoints during a configurable soak window (24–72h) for stopped watched
services, failed patch installs, or crash events, and auto-promotes (or halts)
Production rollout accordingly.
"""
from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
_VALID_PATCH_TYPES = ("os", "third_party", "all")


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_patch_rings.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso(dt: datetime | None = None) -> str:
    return (dt or _now_utc()).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_iso(val: str) -> datetime | None:
    s = str(val or "").strip()
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _load(data_dir: Path) -> list[dict[str, Any]]:
    p = _store_path(data_dir)
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return [x for x in raw if isinstance(x, dict)]
    except Exception:
        pass
    return []


def _save(data_dir: Path, items: list[dict[str, Any]]) -> None:
    p = _store_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def list_rollouts(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        items = _load(data_dir)
    return {"ok": True, "rollouts": items}


def create_rollout(data_dir: Path, body: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    if not name:
        return {"ok": False, "error": "Rollout name is required"}
    pilot_group = str(body.get("pilot_group_id") or "").strip()[:64]
    prod_group = str(body.get("prod_group_id") or "").strip()[:64]
    if not pilot_group or not prod_group:
        return {"ok": False, "error": "Both pilot_group_id and prod_group_id are required"}
    if pilot_group == prod_group:
        return {"ok": False, "error": "Pilot and Production groups must be different"}
    patch_type = str(body.get("patch_type") or "all").strip().lower()
    if patch_type not in _VALID_PATCH_TYPES:
        patch_type = "all"
    try:
        soak_hours = max(1, min(168, int(body.get("soak_hours") or 24)))
    except (TypeError, ValueError):
        soak_hours = 24
    ref = now or _now_utc()
    rid = str(body.get("id") or "").strip()[:48] or f"pr_{secrets.token_hex(6)}"
    rec = {
        "id": rid,
        "name": name,
        "patch_type": patch_type,
        "pilot_group_id": pilot_group,
        "prod_group_id": prod_group,
        "soak_hours": soak_hours,
        "auto_promote": bool(body.get("auto_promote", True)),
        "status": "soaking",
        "started_at": _now_iso(ref),
        "soak_until": _now_iso(ref + timedelta(hours=soak_hours)),
        "promoted_at": "",
        "halted_at": "",
        "halted_reason": "",
        "health_summary": {
            "pilot_total": 0,
            "pilot_online": 0,
            "stopped_watched_services": [],
            "failed_installs": [],
            "crash_events": [],
            "healthy": True,
            "checked_at": "",
        },
    }
    with _LOCK:
        items = _load(data_dir)
        items.insert(0, rec)
        _save(data_dir, items[:100])
    return {"ok": True, "rollout": rec}


def delete_rollout(data_dir: Path, rollout_id: str) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    if not rid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        items = _load(data_dir)
        kept = [x for x in items if x.get("id") != rid]
        if len(kept) == len(items):
            return {"ok": False, "error": "Rollout not found"}
        _save(data_dir, kept)
    return {"ok": True, "deleted": rid}


def _agent_in_group(ag: dict[str, Any], group_id: str) -> bool:
    gid = group_id.strip().lower()
    groups = ag.get("group_ids") or ag.get("groups") or []
    if isinstance(groups, str):
        groups = [groups]
    if any(str(g).strip().lower() == gid for g in groups):
        return True
    if str(ag.get("asset_group") or "").strip().lower() == gid:
        return True
    return str(ag.get("role") or "").strip().lower() == gid


def evaluate_rollout_health(
    data_dir: Path,
    rollout_id: str,
    agents: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        pilot_agents = [a for a in (agents or []) if isinstance(a, dict) and _agent_in_group(a, rec["pilot_group_id"])]
        stopped_svcs: list[dict[str, str]] = []
        failed_installs: list[dict[str, str]] = []
        crash_events: list[dict[str, str]] = []
        online_cnt = 0
        for a in pilot_agents:
            hn = str(a.get("hostname") or a.get("agent_id") or "unknown")
            if a.get("online", True):
                online_cnt += 1
            tel = a.get("last_telemetry") if isinstance(a.get("last_telemetry"), dict) else {}
            for svc in (tel.get("stopped_watched_services") or tel.get("stopped_services") or []):
                sname = svc.get("name") if isinstance(svc, dict) else str(svc)
                if sname:
                    stopped_svcs.append({"host": hn, "service": sname})
            for fail in (a.get("failed_patches") or tel.get("failed_patches") or []):
                fname = fail.get("name") if isinstance(fail, dict) else str(fail)
                if fname:
                    failed_installs.append({"host": hn, "package": fname})
            for ev in (tel.get("critical_events") or []):
                msg = ev.get("message") if isinstance(ev, dict) else str(ev)
                if msg:
                    crash_events.append({"host": hn, "event": msg[:140]})

        healthy = (len(stopped_svcs) == 0 and len(failed_installs) == 0 and len(crash_events) == 0)
        rec["health_summary"] = {
            "pilot_total": len(pilot_agents),
            "pilot_online": online_cnt,
            "stopped_watched_services": stopped_svcs[:25],
            "failed_installs": failed_installs[:25],
            "crash_events": crash_events[:25],
            "healthy": healthy,
            "checked_at": _now_iso(ref),
        }
        if rec["status"] in ("pilot_running", "soaking"):
            if not healthy:
                reasons = []
                if stopped_svcs:
                    reasons.append(f"{len(stopped_svcs)} stopped service(s)")
                if failed_installs:
                    reasons.append(f"{len(failed_installs)} failed install(s)")
                if crash_events:
                    reasons.append(f"{len(crash_events)} crash event(s)")
                rec["status"] = "halted"
                rec["halted_at"] = _now_iso(ref)
                rec["halted_reason"] = "Pilot health check failed: " + ", ".join(reasons)
                # The console shows ui.<key> with these counts in the viewer's language; halted_reason stays English for the API.
                rec["halted_reason_key"] = "v83HaltHealth"
                rec["halted_reason_params"] = {"services": len(stopped_svcs), "installs": len(failed_installs), "crashes": len(crash_events)}
            else:
                soak_end = _parse_iso(rec.get("soak_until") or "")
                if soak_end and ref >= soak_end and rec.get("auto_promote", True):
                    rec["status"] = "promoted"
                    rec["promoted_at"] = _now_iso(ref)
        _save(data_dir, items)
    return {"ok": True, "rollout": rec}


def promote_rollout(data_dir: Path, rollout_id: str, now: datetime | None = None) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        rec["status"] = "promoted"
        rec["promoted_at"] = _now_iso(ref)
        rec["halted_reason"] = ""
        rec["halted_reason_key"] = ""
        _save(data_dir, items)
    return {"ok": True, "rollout": rec}


def halt_rollout(data_dir: Path, rollout_id: str, reason: str = "", now: datetime | None = None) -> dict[str, Any]:
    rid = str(rollout_id or "").strip()
    ref = now or _now_utc()
    with _LOCK:
        items = _load(data_dir)
        rec = next((x for x in items if x.get("id") == rid), None)
        if not rec:
            return {"ok": False, "error": "Rollout not found"}
        rec["status"] = "halted"
        rec["halted_at"] = _now_iso(ref)
        rec["halted_reason"] = str(reason or "Manually halted by operator").strip()[:200]
        rec["halted_reason_key"] = "" if str(reason or "").strip() else "v83HaltManual"
        rec["halted_reason_params"] = {}
        _save(data_dir, items)
    return {"ok": True, "rollout": rec}


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_patch_rings_list(req: Any) -> None:
    req.send(200, list_rollouts(req.data_dir))


def route_patch_rings_save(req: Any) -> None:
    req.send_result(create_rollout(req.data_dir, req.body(allow_empty=False)))


def route_patch_rings_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send_result(delete_rollout(req.data_dir, str(body.get("id") or "")), fail_status=404)


def route_patch_rings_evaluate(req: Any) -> None:
    from lannoc_rmm_agent import list_rmm_agents
    body = req.body(allow_empty=False)
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    req.send_result(evaluate_rollout_health(req.data_dir, str(body.get("id") or ""), ags), fail_status=404)


def route_patch_rings_promote(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send_result(promote_rollout(req.data_dir, str(body.get("id") or "")), fail_status=404)


def route_patch_rings_halt(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send_result(halt_rollout(req.data_dir, str(body.get("id") or ""), str(body.get("reason") or "")), fail_status=404)


ROUTES = [
    ("GET", "/api/v56/rmm-agent/patch-rings", route_patch_rings_list, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/save", route_patch_rings_save, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/delete", route_patch_rings_delete, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/evaluate", route_patch_rings_evaluate, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/promote", route_patch_rings_promote, "patching"),
    ("POST", "/api/v56/rmm-agent/patch-rings/halt", route_patch_rings_halt, "patching"),
]
