"""Groups of endpoints: who is in one, by hand or by a filter, and sending a script to an endpoint or a group."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_rmm_command_queue import dispatch_signed_command
from lannoc_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK, os_kind


def asset_group_ids_of(state: dict[str, Any], agent_id: str) -> list[str]:
    """The asset groups an endpoint is in. Groups hold their members; the endpoint itself does not know them."""
    return [str(g.get("id")) for g in state.get("asset_groups") or [] if agent_id in resolve_group_agent_ids(state, g)]


def shell_fits_os(shell: str, os_name: Any) -> bool:
    """A PowerShell script only on Windows, a bash/sh script only off Windows (the agent has no other mapping)."""
    sh = str(shell or "").strip().lower()
    if not sh:
        return True
    is_win = os_kind(os_name) == "windows"
    return is_win if sh in ("powershell", "pwsh", "cmd") else not is_win


def resolve_group_agent_ids(state: dict[str, Any], group: dict[str, Any]) -> list[str]:
    agents = state.get("agents") or {}
    ids: set[str] = set()
    for aid in group.get("agent_ids") or []:
        ag = agents.get(aid)
        if ag and not ag.get("revoked"):
            ids.add(aid)
    os_f = str(group.get("os_filter") or "").strip().lower()
    site_f = str(group.get("site_filter") or "").strip().lower()
    cust_f = str(group.get("customer_id") or "").strip()
    role_f = str(group.get("role_filter") or "").strip().lower()
    if os_f or site_f or cust_f or role_f:
        for aid, ag in agents.items():
            if ag.get("revoked"):
                continue
            if os_f and os_kind(ag.get("os")) != os_kind(os_f):
                continue
            if site_f and str(ag.get("site") or "").lower() != site_f:
                continue
            if cust_f and str(ag.get("customer_id") or "") != cust_f:
                continue
            if role_f and str(ag.get("device_role") or "workstation").lower() != role_f:
                continue
            ids.add(aid)
    return sorted(ids)


def list_asset_groups(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        groups = []
        for g in st.get("asset_groups") or []:
            g_copy = dict(g)
            g_copy["resolved_agent_ids"] = resolve_group_agent_ids(st, g)
            g_copy["member_count"] = len(g_copy["resolved_agent_ids"])
            groups.append(g_copy)
        return {"ok": True, "groups": _private_copy(groups)}


def save_asset_group(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Group name is required"}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        groups = st.setdefault("asset_groups", [])
        gid = str(body.get("id") or ("grp_" + secrets.token_hex(6))).strip()
        existing_grp = next((g for g in groups if g.get("id") == gid), None)
        rec = {
            "id": gid,
            "name": name,
            "description": str(body.get("description") or "").strip()[:240],
            "os_filter": str(body.get("os_filter") or "").strip().lower()[:24],
            "site_filter": str(body.get("site_filter") or "").strip()[:64],
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "role_filter": str(body.get("role_filter") or "").strip().lower()[:24],
            "agent_ids": [str(x).strip() for x in (body.get("agent_ids") or []) if str(x).strip()],
            "fim_paths": [str(p).strip()[:260] for p in ((body if "fim_paths" in body else existing_grp or {}).get("fim_paths") or []) if str(p).strip() and "\n" not in str(p) and "\r" not in str(p)][:20],
            # Set in the Services window, not in the group form: keep them.
            **{k: existing_grp[k] for k in ("watched_services", "ignored_services") if existing_grp and k in existing_grp},
            "updated_at": _now_iso(),
        }
        groups[:] = [g for g in groups if g.get("id") != gid]
        groups.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "asset_group_saved", "group_id": gid, "name": name})
        rec_out = dict(rec)
        rec_out["resolved_agent_ids"] = resolve_group_agent_ids(st, rec)
        rec_out["member_count"] = len(rec_out["resolved_agent_ids"])
        return {"ok": True, "group": rec_out}


def delete_asset_group(data_dir: Path, group_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("asset_groups") or [])
        st["asset_groups"] = [g for g in (st.get("asset_groups") or []) if g.get("id") != group_id]
        gone = len(st["asset_groups"]) < before
        if gone:
            # A schedule without its group has nothing to run on.
            for s in st.get("schedules") or []:
                if s.get("target_type") == "group" and s.get("target_id") == group_id:
                    s["enabled"] = False
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "asset_group_deleted", "group_id": group_id, "actor": actor})
        return {"ok": True, "deleted": gone}


def _target_gone() -> dict[str, Any]:
    return {"ok": False, "error_key": "v90SchedGone", "error": "The group or endpoint no longer exists."}


def dispatch_to_target(
    data_dir: Path,
    target_type: str,
    target_id: str,
    script: str,
    shell: str = "",
    script_name: str = "",
    actor: str = "admin",
    once_key: str = "",
    timeout_sec: int = 180,
) -> dict[str, Any]:
    """Dispatch a signed script to either a single agent or every opted-in member of an Asset Group."""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if target_type == "group":
            grp = next((g for g in (st.get("asset_groups") or []) if g.get("id") == target_id), None)
            if not grp:
                return _target_gone()
            aids = resolve_group_agent_ids(st, grp)
        else:
            aids = [target_id]
        if target_type != "group" and target_id not in (st.get("agents") or {}):
            return _target_gone()
        os_by_id = {aid: (st.get("agents", {}).get(aid) or {}).get("os") for aid in aids}

    dispatched: list[str] = []
    skipped: list[dict[str, str]] = []
    for aid in aids:
        # A mixed-OS group gets the script only on members that can run its shell.
        if not shell_fits_os(shell, os_by_id.get(aid)):
            skipped.append({"agent_id": aid, "reason": f"{shell} script skipped on {os_kind(os_by_id.get(aid)) or 'unknown OS'}"})
            continue
        r = dispatch_signed_command(data_dir, aid, script, shell=shell, script_name=script_name, actor=actor, log_as_script=True, once_key=once_key, timeout_sec=timeout_sec)
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped")})
    return {"ok": len(dispatched) > 0 or len(aids) == 0, "dispatched": dispatched, "skipped": skipped, "count": len(dispatched)}
