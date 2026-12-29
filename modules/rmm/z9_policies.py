#!/usr/bin/env python3
"""Z9 Control Center — Hierarchical Policy Folders & Inheritance Engine.

Provides reusable Policy Folders (e.g. Base Policy -> Customer Policy -> Workstations / Servers)
that recursively inherit and override patching schedules, watched/ignored services, FIM paths,
alert thresholds, tray branding, and scheduled scripts with full per-field provenance tracking.
"""
from __future__ import annotations

import copy
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import KeyedError, load_json, write_json

_LOCK = threading.RLock()
PLAN_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")

_DEFAULT_EFFECTIVE: dict[str, Any] = {
    "patch_schedule": {
        "enabled": False,
        "day_of_week": "sun",
        "time": "",  # by the server's clock; without one nothing is planned
        "auto_reboot": False,
    },
    "watched_services": [],
    "ignored_services": [],
    "fim_paths": [],
    "alert_thresholds": {
        "cpu_pct": 95,
        "mem_pct": 95,
        "disk_pct": 90,
        "offline_min": 10,
    },
    "tray_brand_name": "",
    "scheduled_script_ids": [],
}


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_policies.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


_POL_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    key = str(p)  # not resolve(): it costs more than the cache saves, and this runs once per agent
    try:
        st_stat = p.stat()
        sig = (st_stat.st_mtime_ns, st_stat.st_size)
    except FileNotFoundError:
        _POL_CACHE.pop(key, None)
        return {"folders": [], "agent_assignments": {}, "plan_runs": {}}
    cached = _POL_CACHE.get(key)
    if cached is not None and cached[0] == sig[0] and cached[1] == sig[1]:
        return copy.deepcopy(cached[2])
    base: dict[str, Any] = {"folders": [], "agent_assignments": {}, "plan_runs": {}}
    try:
        raw = load_json(p, {}, dict)
    except KeyedError:
        return base  # not remembered: the next call tries again
    base["folders"] = [x for x in (raw.get("folders") or []) if isinstance(x, dict)]
    if isinstance(raw.get("agent_assignments"), dict):
        base["agent_assignments"] = dict(raw["agent_assignments"])
    if isinstance(raw.get("plan_runs"), dict):
        base["plan_runs"] = {k: v for k, v in raw["plan_runs"].items() if isinstance(v, dict)}
    _POL_CACHE[key] = (sig[0], sig[1], copy.deepcopy(base))
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, st)
    try:
        st_stat = p.stat()
        _POL_CACHE[str(p)] = (st_stat.st_mtime_ns, st_stat.st_size, copy.deepcopy(st))
    except OSError:
        _POL_CACHE.pop(str(p), None)


def _sanitize_overrides(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    if isinstance(raw.get("patch_schedule"), dict):
        ps = raw["patch_schedule"]
        clean_ps: dict[str, Any] = {}
        if "enabled" in ps and ps["enabled"] is not None:
            clean_ps["enabled"] = bool(ps["enabled"])
        if ps.get("day_of_week") in ("mon", "tue", "wed", "thu", "fri", "sat", "sun", "daily"):
            clean_ps["day_of_week"] = ps["day_of_week"]
        if PLAN_TIME.fullmatch(str(ps.get("time") or "")):
            clean_ps["time"] = ps["time"]
        if "auto_reboot" in ps and ps["auto_reboot"] is not None:
            clean_ps["auto_reboot"] = bool(ps["auto_reboot"])
        if clean_ps:
            out["patch_schedule"] = clean_ps
    for list_key in ("watched_services", "ignored_services", "fim_paths", "scheduled_script_ids"):
        if isinstance(raw.get(list_key), list):
            out[list_key] = [str(x).strip()[:160] for x in raw[list_key] if str(x).strip()][:64]
    if isinstance(raw.get("alert_thresholds"), dict):
        at = raw["alert_thresholds"]
        clean_at: dict[str, int] = {}
        for k, lo, hi in (("cpu_pct", 50, 100), ("mem_pct", 50, 100), ("disk_pct", 50, 99), ("offline_min", 1, 1440)):
            if k in at and at[k] is not None:
                try:
                    clean_at[k] = max(lo, min(hi, int(at[k])))
                except (TypeError, ValueError):
                    pass
        if clean_at:
            out["alert_thresholds"] = clean_at
    if "tray_brand_name" in raw and str(raw.get("tray_brand_name") or "").strip():
        out["tray_brand_name"] = str(raw["tray_brand_name"]).strip()[:64]
    return out


def _would_cycle(folders_by_id: dict[str, dict[str, Any]], fid: str, new_parent_id: str) -> bool:
    cur = new_parent_id
    steps = 0
    while cur and steps < 32:
        if cur == fid:
            return True
        parent = folders_by_id.get(cur)
        cur = str(parent.get("parent_id") or "") if parent else ""
        steps += 1
    return False


def resolve_folder_policy(folders: list[dict[str, Any]], folder_id: str) -> dict[str, Any]:
    by_id = {str(f.get("id") or ""): f for f in folders}
    chain: list[dict[str, Any]] = []
    seen: set[str] = set()
    cur = str(folder_id or "").strip()
    while cur and cur not in seen and len(chain) < 16:
        f = by_id.get(cur)
        if not f:
            break
        seen.add(cur)
        chain.append(f)
        cur = str(f.get("parent_id") or "").strip()
    chain.reverse()  # root -> ... -> target leaf

    effective = copy.deepcopy(_DEFAULT_EFFECTIVE)
    provenance: dict[str, dict[str, str]] = {
        k: {"source_id": "default", "source_name": "System Default"} for k in effective
    }

    for f in chain:
        fid = str(f.get("id") or "")
        fname = str(f.get("name") or fid)
        ov = f.get("overrides") if isinstance(f.get("overrides"), dict) else {}
        for k, v in ov.items():
            if k in ("patch_schedule", "alert_thresholds") and isinstance(v, dict):
                effective[k].update(v)
                provenance[k] = {"source_id": fid, "source_name": fname}
            elif k in ("watched_services", "ignored_services", "fim_paths", "scheduled_script_ids") and isinstance(v, list):
                # Merge additive lists while preserving uniqueness
                merged = list(dict.fromkeys(list(effective.get(k) or []) + list(v)))
                effective[k] = merged
                provenance[k] = {"source_id": fid, "source_name": fname}
            elif k == "tray_brand_name" and str(v or "").strip():
                effective[k] = str(v).strip()
                provenance[k] = {"source_id": fid, "source_name": fname}

    return {
        "ok": True,
        "folder_id": folder_id,
        "chain": [{"id": str(f.get("id")), "name": str(f.get("name"))} for f in chain],
        "effective": effective,
        "provenance": provenance,
    }


def _folder_for_agent(st: dict[str, Any], agent_id: str, customer_id: str) -> str:
    """The folder that applies to an endpoint: its own, else the first one given to its customer."""
    fid = str(st["agent_assignments"].get(agent_id) or "").strip()
    if not fid and customer_id:
        fid = next((str(f.get("id") or "") for f in st["folders"] if str(f.get("customer_id") or "").strip() == customer_id), "")
    return fid


def list_policies(data_dir: Path, agents: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Folders with their inherited settings. member_count covers the given endpoints (without them: assignments only)."""
    with _LOCK:
        st = _load(data_dir)
    folders = st["folders"]
    assigns = st["agent_assignments"]
    members = list(assigns.values()) if agents is None else [
        _folder_for_agent(st, str(a.get("agent_id") or ""), str(a.get("customer_id") or "")) for a in agents if not a.get("revoked")]
    out = []
    for f in folders:
        fid = str(f.get("id") or "")
        res = resolve_folder_policy(folders, fid)
        rec = dict(f)
        rec["member_count"] = members.count(fid)
        rec["chain"] = res["chain"]
        rec["effective"] = res["effective"]
        rec["provenance"] = res["provenance"]
        rec["last_updates"] = st["plan_runs"].get(fid) or {}
        out.append(rec)
    return {"ok": True, "folders": out, "agent_assignments": assigns}


def save_policy_folder(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:80]
    if not name:
        return {"ok": False, "error": "Policy folder name is required", "error_key": "policyErrNameReq"}
    fid = str(body.get("id") or "").strip()[:48] or f"pol_{secrets.token_hex(5)}"
    parent_id = str(body.get("parent_id") or "").strip()[:48]
    with _LOCK:
        st = _load(data_dir)
        by_id = {str(f.get("id") or ""): f for f in st["folders"]}
        if parent_id:
            if parent_id not in by_id:
                return {"ok": False, "error": "Parent policy folder not found"}
            if _would_cycle(by_id, fid, parent_id):
                return {"ok": False, "error": "Circular policy inheritance is not allowed", "error_key": "policyErrCycle"}
        rec = {
            "id": fid,
            "name": name,
            "parent_id": parent_id,
            "description": str(body.get("description") or "").strip()[:200],
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "overrides": _sanitize_overrides(body.get("overrides")),
            "updated_at": _now_iso(),
        }
        plan = rec["overrides"].get("patch_schedule") or {}
        if plan.get("enabled") and not (plan.get("time") and plan.get("day_of_week")):
            return {"ok": False, "error": "Enter the time for the updates.", "error_key": "polUpdErrTime"}
        old_plan = resolve_folder_policy(st["folders"], fid)["effective"]["patch_schedule"]
        idx = next((i for i, x in enumerate(st["folders"]) if x.get("id") == fid), -1)
        if idx >= 0:
            st["folders"][idx] = rec
        else:
            st["folders"].append(rec)
        eff = resolve_folder_policy(st["folders"], fid)
        rec["plan_since"] = time.time() if eff["effective"]["patch_schedule"] != old_plan else float((by_id.get(fid) or {}).get("plan_since") or 0)
        _save(data_dir, st)
    return {"ok": True, "folder": {**rec, "chain": eff["chain"], "effective": eff["effective"], "provenance": eff["provenance"]}}


def delete_policy_folder(data_dir: Path, folder_id: str) -> dict[str, Any]:
    fid = str(folder_id or "").strip()
    if not fid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        st = _load(data_dir)
        target = next((x for x in st["folders"] if x.get("id") == fid), None)
        if not target:
            return {"ok": False, "error": "Policy folder not found", "error_key": "policyErrNotFound"}
        parent_id = str(target.get("parent_id") or "")
        st["folders"] = [x for x in st["folders"] if x.get("id") != fid]
        st["plan_runs"].pop(fid, None)
        # Re-parent children so no folder is orphaned
        for f in st["folders"]:
            if f.get("parent_id") == fid:
                f["parent_id"] = parent_id
        # Reassign agents in deleted folder to parent_id (or unassign)
        for aid in list(st["agent_assignments"].keys()):
            if st["agent_assignments"][aid] == fid:
                if parent_id:
                    st["agent_assignments"][aid] = parent_id
                else:
                    del st["agent_assignments"][aid]
        _save(data_dir, st)
    return {"ok": True, "deleted": fid}


def assign_agent_policy(data_dir: Path, agent_id: str, folder_id: str) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    fid = str(folder_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    with _LOCK:
        st = _load(data_dir)
        if fid:
            if not any(f.get("id") == fid for f in st["folders"]):
                return {"ok": False, "error": "Policy folder not found", "error_key": "policyErrNotFound"}
            st["agent_assignments"][aid] = fid
        else:
            st["agent_assignments"].pop(aid, None)
        _save(data_dir, st)
        eff = resolve_folder_policy(st["folders"], fid) if fid else {"chain": [], "effective": copy.deepcopy(_DEFAULT_EFFECTIVE), "provenance": {}}
    return {"ok": True, "agent_id": aid, "folder_id": fid, "effective": eff["effective"], "chain": eff["chain"]}


def get_effective_policy_for_agent(data_dir: Path, agent_id: str, customer_id: str = "") -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    fid = _folder_for_agent(st, agent_id, customer_id)
    if not fid:
        return {"ok": True, "folder_id": "", "chain": [], "effective": copy.deepcopy(_DEFAULT_EFFECTIVE), "provenance": {}}
    res = resolve_folder_policy(st["folders"], fid)
    res["folder_id"] = fid
    return res


def _usage(tel: dict[str, Any]) -> list[tuple[str, str, float]]:
    """(limit it belongs to, disk, percent) of everything a check-in measured."""
    out = [(k, "", float(tel[k])) for k in ("cpu_pct", "mem_pct") if isinstance(tel.get(k), (int, float))]
    for dk in tel.get("disks") or []:
        if not isinstance(dk, dict):
            continue
        used = dk.get("used_pct")
        if used is None and dk.get("total_gb") and dk.get("used_gb") is not None:
            try:
                used = float(dk["used_gb"]) * 100.0 / float(dk["total_gb"])
            except (TypeError, ValueError, ZeroDivisionError):
                used = None
        if isinstance(used, (int, float)):
            out.append(("disk_pct", str(dk.get("mount") or ""), round(float(used), 1)))
    return out


def evaluate_policy_thresholds(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    """Check agent telemetry against the inherited alert_thresholds of its Policy Folder."""
    pol = get_effective_policy_for_agent(data_dir, str((agent or {}).get("agent_id") or ""), str((agent or {}).get("customer_id") or ""))
    eff = pol.get("effective") or copy.deepcopy(_DEFAULT_EFFECTIVE)
    limits = {**_DEFAULT_EFFECTIVE["alert_thresholds"], **(eff.get("alert_thresholds") or {})}
    return {
        "folder_id": pol.get("folder_id") or "",
        "chain": pol.get("chain") or [],
        "effective": eff,
        "breaches": [{"metric": k, **({"mount": m} if k == "disk_pct" else {}), "value": v, "threshold": float(limits[k])}
                     for k, m, v in _usage((agent or {}).get("telemetry") or {}) if v >= float(limits[k])],
    }


BUSY_SEC = 300      # a processor or memory over its limit for a moment is normal work
CLEAR_MARGIN = 2.0  # percent under the limit until the alert goes, so that a value right at the limit does not repeat it


def note_policy_limits(data_dir: Path, ag: dict[str, Any], now: float) -> dict[str, Any]:
    """Alerts of an endpoint in a policy folder that is over the folder's limits: one per limit, gone when the value is
    back under it. Called at check-in with the RMM lock held; the caller saves."""
    from z9_rmm_alerts import _psa_alert_ticket, drop_alerts, put_alert
    from z9_rmm_live_events import emit_rmm_event
    from z9_rmm_store import _alert_i18n
    res = evaluate_policy_thresholds(data_dir, ag)
    ag["policy_folder_id"] = res["folder_id"]
    before = ag.get("policy_over") if isinstance(ag.get("policy_over"), dict) else {}
    over: dict[str, Any] = {}
    fresh = []
    if res["folder_id"]:  # without a folder nobody has set a limit
        limits = {**_DEFAULT_EFFECTIVE["alert_thresholds"], **(res["effective"].get("alert_thresholds") or {})}
        for metric, mount, value in _usage(ag.get("telemetry") or {}):
            what = {"cpu_pct": "CPU", "mem_pct": "RAM"}.get(metric) or mount
            limit, was = float(limits[metric]), before.get(what)
            if value < limit - (CLEAR_MARGIN if was and was.get("told") else 0):
                continue
            row = over[what] = dict(was or {"since": now, "told": False})
            if not row["told"] and (metric == "disk_pct" or now - float(row["since"]) >= BUSY_SEC):
                row["told"] = True
                fresh.append((what, metric, value, limit))
    title = lambda what: f"Over the folder's limit: {what}"[:140]
    drop_alerts(data_dir, ag, "polLimitTitle", keep={title(w) for w, r in over.items() if r["told"]})
    for what, metric, value, limit in fresh:
        alert = {"id": "lim_" + secrets.token_hex(4), "title": title(what), "message": f"{what} {value:g} % \u2265 {limit:g} %",
                 **_alert_i18n("polLimitTitle", {"what": what[:100]}), "severity": "warn", "ts": _now_iso()}
        put_alert(ag, alert)
        _psa_alert_ticket(data_dir, ag, alert["title"], "warn", alert)
    if fresh:
        emit_rmm_event("policy_threshold", {
            "agent_id": ag.get("agent_id"), "hostname": ag.get("hostname", ""),
            "breaches": [{"what": w, "metric": m, "value": v, "threshold": t} for w, m, v, t in fresh]})
    ag["policy_over"] = over
    return res


# ── HTTP Router table (modules/core/z9_router.py) ────────────────────────
def route_policies_list(req: Any) -> None:
    from z9_rmm_agent import list_rmm_agents
    from z9_rmm_endpoint_tools import scoped_agent_ids, visible
    res, ids = list_policies(req.data_dir, visible(req, list_rmm_agents(req.data_dir).get("agents") or [])), scoped_agent_ids(req)
    if ids is not None:
        from z9_msp_fleet_data import customer_scope
        scope = customer_scope(req) or []
        res["agent_assignments"] = {a: f for a, f in res["agent_assignments"].items() if a in ids}
        theirs = {*scope, *getattr(scope, "sites", {})}
        res["folders"] = [f for f in res["folders"] if not f.get("customer_id") or f["customer_id"] in theirs]
    req.send(200, res)


def _may_edit_folders(req: Any) -> bool:
    """Folders apply to every customer's endpoints: a role limited to some of them cannot change these."""
    from z9_rmm_endpoint_tools import allowed
    from z9_rmm_scope_gate import own_customers_only
    return allowed(req, "rmm_agent_admin") and own_customers_only(req, "")


def route_policies_save(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed
    if not _may_edit_folders(req):
        return
    body = req.body(allow_empty=False)
    old = next((f for f in _load(req.data_dir)["folders"] if f.get("id") == body.get("id")), {})
    plan = lambda f: _sanitize_overrides(f.get("overrides")).get("patch_schedule") or {}
    if plan(body) != plan(old) and not allowed(req, "rmm_scripting"):  # the same as for scheduled runs
        return
    req.send_result(save_policy_folder(req.data_dir, body))


def route_policies_delete(req: Any) -> None:
    if not _may_edit_folders(req):
        return
    body = req.body(allow_empty=False)
    req.send_result(delete_policy_folder(req.data_dir, str(body.get("id") or "")), fail_status=404)


def route_policies_assign(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed
    body = req.body(allow_empty=False)
    if not allowed(req, "rmm_agent_admin", [body.get("agent_id")]):
        return
    req.send_result(assign_agent_policy(req.data_dir, str(body.get("agent_id") or ""), str(body.get("folder_id") or "")))


ROUTES = [
    ("GET", "/api/v56/policies", route_policies_list, "rmm"),
    ("POST", "/api/v56/policies/save", route_policies_save, "rmm"),
    ("POST", "/api/v56/policies/delete", route_policies_delete, "rmm"),
    ("POST", "/api/v56/policies/assign", route_policies_assign, "rmm"),
]
