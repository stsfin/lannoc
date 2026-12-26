"""Rules that approve, hold back or decline the updates of endpoints, and the job that installs the approved ones."""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_LOCK = threading.RLock()
_DEFAULT_PATCH_POLICIES = [
    {
        "id": "pol-security-auto",
        "name": "Auto-Approve Security & Critical Updates",
        "enabled": True,
        "categories": ["security", "critical"],
        "os_filter": "all",
        "action": "approve",
        "delay_days": 1,
        "kb_exclude": [],
        "kb_force": [],
        "auto_reboot": False,
        "created_at": 0,
    },
    {
        "id": "pol-feature-hold",
        "name": "Hold Feature Upgrades for Manual Review",
        "enabled": True,
        "categories": ["feature", "preview"],
        "os_filter": "windows",
        "action": "manual",
        "delay_days": 30,
        "kb_exclude": [],
        "kb_force": [],
        "auto_reboot": False,
        "created_at": 0,
    },
]


def _default_patch_state() -> dict[str, Any]:
    return {
        "policies": json.loads(json.dumps(_DEFAULT_PATCH_POLICIES)),
        "updated_at": 0,
    }


def get_patch_enterprise_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = read_json(Path(data_dir) / "patch_enterprise_v29.json", _default_patch_state())
        if not isinstance(st.get("policies"), list):
            st["policies"] = json.loads(json.dumps(_DEFAULT_PATCH_POLICIES))
        st["policies"] = _ordered_patch_policies(st)
        return st


def upsert_patch_policy(data_dir: Path, pol: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        pid = str(pol.get("id") or "").strip() or f"pol-{uuid.uuid4().hex[:8]}"
        name = str(pol.get("name") or "").strip()
        if not name:
            raise ValueError("Policy name is required")
        action = str(pol.get("action") or "approve").lower()
        if action not in ("approve", "decline", "manual"):
            action = "manual"
        entry = {
            "id": pid,
            "name": name[:120],
            "enabled": bool(pol.get("enabled", True)),
            "categories": [str(c).lower().strip() for c in (pol.get("categories") or ["security"]) if str(c).strip()],
            "os_filter": str(pol.get("os_filter") or "all").lower(),
            "action": action,
            "delay_days": max(0, min(365, int(pol.get("delay_days") or 0))),
            "kb_exclude": [str(k).upper().strip() for k in (pol.get("kb_exclude") or []) if str(k).strip()],
            "kb_force": [str(k).upper().strip() for k in (pol.get("kb_force") or []) if str(k).strip()],
            "auto_reboot": bool(pol.get("auto_reboot", False)),
            "updated_at": int(time.time()),
        }
        pols = list(st["policies"])
        idx = next((i for i, p in enumerate(pols) if p.get("id") == pid), None)
        if idx is not None:
            # Editing a rule keeps its place in the priority order.
            pols[idx] = entry
        else:
            # A new user rule goes above the built-in fallbacks, also after a manual reorder.
            first_builtin = next((i for i, p in enumerate(pols) if str(p.get("id") or "") in _BUILTIN_PATCH_POLICY_IDS), len(pols))
            pols.insert(len(pols) if pid in _BUILTIN_PATCH_POLICY_IDS else first_builtin, entry)
        st["policies"] = pols
        st["updated_at"] = int(time.time())
        write_json(Path(data_dir) / "patch_enterprise_v29.json", st)
        return entry


def delete_patch_policy(data_dir: Path, policy_id: str) -> bool:
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        before = len(st["policies"])
        st["policies"] = [p for p in st["policies"] if p.get("id") != policy_id]
        if len(st["policies"]) == before:
            return False
        st["updated_at"] = int(time.time())
        write_json(Path(data_dir) / "patch_enterprise_v29.json", st)
        return True


_BUILTIN_PATCH_POLICY_IDS = frozenset({"pol-security-auto", "pol-feature-hold"})


def _ordered_patch_policies(st: dict[str, Any]) -> list[dict[str, Any]]:
    """Return patch policies in evaluation order: user rules first, built-in defaults last as fallback
    (unless an admin explicitly reordered them)."""
    pols = list(st.get("policies") or [])
    if st.get("custom_order"):
        return pols
    user_pols = [p for p in pols if str(p.get("id") or "") not in _BUILTIN_PATCH_POLICY_IDS]
    builtin_pols = [p for p in pols if str(p.get("id") or "") in _BUILTIN_PATCH_POLICY_IDS]
    return user_pols + builtin_pols


def reorder_patch_policies(data_dir: Path, ordered_ids: list[str]) -> dict[str, Any]:
    """Persist explicit first-match-wins evaluation priority for Enterprise Patch Policies."""
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        by_id = {str(p.get("id") or ""): p for p in st.get("policies", [])}
        new_list = [by_id[pid] for pid in (ordered_ids or []) if pid in by_id]
        seen = {str(p.get("id") or "") for p in new_list}
        for p in st.get("policies", []):
            if str(p.get("id") or "") not in seen:
                new_list.append(p)
        st["policies"] = new_list
        st["custom_order"] = True
        st["updated_at"] = int(time.time())
        write_json(Path(data_dir) / "patch_enterprise_v29.json", st)
        return {"ok": True, "policies": new_list}


def evaluate_patch_item(data_dir: Path, patch_item: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a pending update against enabled enterprise patch approval policies (first match wins)."""
    from lannoc_rmm_agent import os_kind
    st = get_patch_enterprise_state(data_dir)
    kb = str(patch_item.get("kb") or patch_item.get("id") or "").upper().strip()
    cat = str(patch_item.get("category") or "other").lower().strip()
    os_name = str(patch_item.get("os") or "windows").lower().strip()
    age_days = int(patch_item.get("age_days") or 0)

    for pol in _ordered_patch_policies(st):
        if not pol.get("enabled"):
            continue
        os_f = str(pol.get("os_filter") or "all").lower()
        if os_f != "all" and os_kind(os_f) != os_kind(os_name):
            continue
        if kb and kb in (pol.get("kb_exclude") or []):
            return {"decision": "decline", "policy_id": pol["id"], "policy_name": pol["name"], "reason": f"kb_excluded:{kb}"}
        if kb and kb in (pol.get("kb_force") or []):
            return {"decision": "approve", "policy_id": pol["id"], "policy_name": pol["name"], "reason": f"kb_forced:{kb}"}
        cats = set(pol.get("categories") or [])
        if "all" in cats or cat in cats:
            delay = int(pol.get("delay_days") or 0)
            if pol.get("action") == "approve" and age_days < delay:
                return {
                    "decision": "defer",
                    "policy_id": pol["id"],
                    "policy_name": pol["name"],
                    "reason": f"delay_window:{age_days}/{delay}d",
                }
            return {
                "decision": pol.get("action", "manual"),
                "policy_id": pol["id"],
                "policy_name": pol["name"],
                "reason": f"category_match:{cat}",
            }
    return {"decision": "manual", "policy_id": None, "policy_name": None, "reason": "no_matching_policy"}


_SEVERITY_CATEGORY = {"security": "security", "critical": "critical", "important": "security", "moderate": "security"}


def set_patch_auto_install(data_dir: Path, enabled: bool) -> dict[str, Any]:
    """Opt in to (or out of) the scheduler installing policy-approved updates on its own."""
    with _LOCK:
        st = get_patch_enterprise_state(data_dir)
        st["auto_install"] = bool(enabled)
        write_json(Path(data_dir) / "patch_enterprise_v29.json", st)
    return {"ok": True, "auto_install": bool(enabled)}


def run_auto_patch_approval(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
    install_fn: Any = None,
    actor: str = "z9-patch-policy",
    scheduled: bool = False,
) -> dict[str, Any]:
    """Phase 30.1: Evaluate each endpoint's scanned updates against Enterprise Patch Policies and install the approved ones.

    Only the approved updates are installed, through the same installer as the console's Install button
    (install_agent_updates), which also skips updates blocked on the endpoint. The background scheduler
    (scheduled=True) only installs once an admin switched on auto_install; Evaluate Now always runs.
    """
    if scheduled and not get_patch_enterprise_state(data_dir).get("auto_install"):
        return {"ok": True, "evaluated": 0, "dispatched_endpoints": 0, "dispatches": [], "auto_install": False}
    if agents is None:
        try:
            from lannoc_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []
    if install_fn is None:
        try:
            from lannoc_rmm_agent import install_agent_updates
            install_fn = install_agent_updates
        except Exception:
            install_fn = None

    p_log = Path(data_dir) / "patch_auto_dispatch_v30.json"
    with _LOCK:
        dispatched_map: dict[str, int] = read_json(p_log, {})

    now_ts = int(time.time())
    approved_dispatches: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    evaluated_count = 0
    seen_changed = False

    for ag in (agents or []):
        if not isinstance(ag, dict) or not ag.get("online") or ag.get("revoked"):
            continue
        aid = str(ag.get("agent_id") or "").strip()
        if not aid:
            continue
        os_name = str(ag.get("os") or "windows").lower()
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        # Agents report their update scan as telemetry.available_updates ({id, kb, severity, ...}).
        pending = tel.get("available_updates") or (ag.get("updates") or {}).get("pending") or []
        if not isinstance(pending, list) or not pending:
            continue
        blocked = set(ag.get("blocked_updates") or [])

        to_install: list[str] = []
        for upd in pending:
            if not isinstance(upd, dict):
                continue
            uid = str(upd.get("id") or upd.get("kb") or "").strip()
            if not uid or uid in blocked:
                continue
            evaluated_count += 1
            sev = str(upd.get("severity") or "").lower()
            # Update scans carry no release date: a policy's delay window counts from when Z9 first saw the update.
            seen_key = f"seen:{aid}:{uid}"
            if not dispatched_map.get(seen_key):
                dispatched_map[seen_key] = now_ts
                seen_changed = True
            age = upd.get("age_days")
            if age is None:
                age = (now_ts - int(dispatched_map[seen_key])) // 86400
            item = {**upd, "os": os_name, "age_days": age,
                    "category": upd.get("category") or _SEVERITY_CATEGORY.get(sev, sev or "other")}
            dec = evaluate_patch_item(data_dir, item)
            if dec.get("decision") != "approve":
                continue
            if now_ts - int(dispatched_map.get(f"{aid}:{uid}") or 0) < 86400:
                continue
            to_install.append(uid)

        if to_install and install_fn is not None:
            try:
                res = install_fn(data_dir, aid, update_ids=to_install, actor=actor)
            except Exception as exc:  # the other endpoints still get theirs, and what was sent is remembered
                res = {"ok": False, "error": str(exc)}
            if not res.get("ok"):
                failed.append({"agent_id": aid, "hostname": str(ag.get("hostname") or aid), **{k: res[k] for k in ("error", "error_key", "error_params") if k in res}})
            else:
                for uid in to_install:
                    dispatched_map[f"{aid}:{uid}"] = now_ts
                approved_dispatches.append({"agent_id": aid, "patches": to_install, "command": res.get("command")})

    if approved_dispatches or seen_changed:
        with _LOCK:
            write_json(p_log, dispatched_map)
    if approved_dispatches:
        try:
            append_compliance_audit(
                data_dir,
                actor,
                "patch_policy.auto_dispatch",
                f"{len(approved_dispatches)} endpoint(s)",
            )
        except Exception:
            pass

    return {
        "ok": True,
        "evaluated": evaluated_count,
        "dispatched_endpoints": len(approved_dispatches),
        "dispatches": approved_dispatches,
        "failed": failed,
    }


def route_v82_patch_policies_save(req: Any) -> None:
    entry = upsert_patch_policy(req.data_dir, req.body(allow_empty=False))
    append_compliance_audit(req.data_dir, req.actor(), "patch.upsert_policy", entry["name"])
    req.send(200, {"ok": True, "policy": entry})


def route_v82_patch_policies_reorder(req: Any) -> None:
    body = req.body(allow_empty=False)
    res = reorder_patch_policies(req.data_dir, list(body.get("ordered_ids") or []))
    append_compliance_audit(req.data_dir, req.actor(), "patch.reorder_policies", ", ".join(str(p.get("name") or "") for p in res["policies"]))
    req.send(200, res)


def route_v82_patch_policies_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    ok = delete_patch_policy(req.data_dir, str(body.get("id") or ""))
    if ok:
        append_compliance_audit(req.data_dir, req.actor(), "patch.delete_policy", str(body.get("id")))
    req.send(200 if ok else 404, {"ok": ok})


def route_v82_patch_policies_evaluate(req: Any) -> None:
    res = evaluate_patch_item(req.data_dir, req.body(allow_empty=False))
    req.send(200, {"ok": True, **res})


def route_v82_patch_evaluate_now(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    if allowed(req, "rmm_updates") and (who := confirmed_actor(req, req.body(allow_empty=True))):  # installs on the endpoints
        req.send(200, run_auto_patch_approval(req.data_dir, actor=who))


def route_v82_patch_auto_install(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    body = req.body(allow_empty=False)
    on = body.get("enabled") is True
    if not allowed(req, "rmm_updates") or not (who := confirmed_actor(req, body) if on else req.actor()):  # from then on it installs by itself
        return
    res = set_patch_auto_install(req.data_dir, on)
    append_compliance_audit(req.data_dir, who, "patch.auto_install", "on" if res["auto_install"] else "off")
    req.send(200, res)


ROUTES = [
    ("POST", "/api/v82/patch-policies/save", route_v82_patch_policies_save, "patching"),
    ("POST", "/api/v82/patch-policies/reorder", route_v82_patch_policies_reorder, "patching"),
    ("POST", "/api/v82/patch-policies/delete", route_v82_patch_policies_delete, "patching"),
    ("POST", "/api/v82/patch-policies/evaluate", route_v82_patch_policies_evaluate, "patching", "settings:write"),
    ("POST", "/api/v82/patch-enterprise/evaluate-now", route_v82_patch_evaluate_now, "patching"),
    ("POST", "/api/v82/patch-enterprise/auto-install", route_v82_patch_auto_install, "patching"),
]
