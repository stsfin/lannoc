"""The list of endpoints for the console, without their keys, and the same list as a CSV file."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from z9_rmm_agent_removal import _drop_uninstalled
from z9_rmm_agent_updates import _maybe_auto_refresh_release, public_update_policy
from z9_rmm_command_queue import _quiet, end_overdue_commands
from z9_rmm_endpoint_settings import endpoint_backup_state
from z9_rmm_intel import evaluate_os_eol
from z9_rmm_store import _default_update_policy, _load_state, _save_state, _STATE_LOCK, is_agent_online, os_kind
from z9_rmm_file_integrity import _DEFAULT_FIM_PATHS_POSIX, _DEFAULT_FIM_PATHS_WIN, _resolve_fim_paths_for_agent


def list_rmm_agents(data_dir: Path) -> dict[str, Any]:
    end_overdue_commands(data_dir)
    with _STATE_LOCK:
        # Its own copy, not the cache: the answer holds most of the state, and copying that out costs more than parsing it.
        st = _load_state(data_dir)
        now = time.time()
        if _drop_uninstalled(data_dir, st, now):
            _save_state(data_dir, st)
        out: list[dict[str, Any]] = []
        for ag in st.get("agents", {}).values():
            online = is_agent_online(ag, now)
            # Strip sensitive token_hash, signing_key & escrow_recovery_key from API output
            safe = {k: v for k, v in ag.items() if k not in ("token_hash", "signing_key", "escrow_recovery_key")}
            pend = (ag.get("inventory") or {}).get("uninstalling")
            if isinstance(pend, dict) and pend:
                # Only uninstalls whose command is still on its way count (older cancelled ones were left behind).
                live = {cid: v for cid, v in pend.items()
                        if str(((st.get("commands") or {}).get(cid) or {}).get("status") or "") in ("queued", "dispatched", "running")}
                if len(live) != len(pend):
                    safe["inventory"] = {**(ag.get("inventory") or {}), "uninstalling": live}
            safe["has_escrow_key"] = bool(ag.get("escrow_recovery_key"))
            safe["online"] = online
            if isinstance(safe.get("warranty"), dict) and safe["warranty"]:
                from z9_hardware_warranty import with_status
                safe["warranty"] = with_status(safe["warranty"])
            safe["os_eol"] = evaluate_os_eol(str(ag.get("os") or ""), str((ag.get("inventory") or {}).get("os_build") or ""))
            if isinstance(safe.get("fim_baseline"), dict):
                safe["fim_baseline"] = {
                    fp: {"sha256": str(meta.get("sha256") or ""), "updated_at": str(meta.get("accepted_at") or meta.get("ts") or ""), "missing": bool(meta.get("missing"))}
                    for fp, meta in safe["fim_baseline"].items()
                    if isinstance(meta, dict)
                }
            if safe.get("fim_events"):  # the file's whole text is only kept for accepting the change
                safe["fim_events"] = [{k: v for k, v in e.items() if k != "new_content"} for e in safe["fim_events"] if isinstance(e, dict)]
            safe["fim_default_paths"] = list(_DEFAULT_FIM_PATHS_WIN if os_kind(str(ag.get("os") or "")) == "windows" else _DEFAULT_FIM_PATHS_POSIX)
            eff_fim, eff_src = _resolve_fim_paths_for_agent(st, str(ag.get("agent_id") or ""), ag)
            safe["fim_effective_paths"] = eff_fim
            safe["fim_paths_source"] = eff_src
            try:
                import z9_rmm_services as _rmm_svc
                wl = _rmm_svc.get_effective_service_watchlist(st, str(ag.get("agent_id") or ""), data_dir)
                safe["service_watchlist"] = wl
            except Exception:
                safe["service_watchlist"] = {"watched": [], "ignored": [], "effective_watched": [], "effective_ignored": []}
            safe["service_inventory"] = ag.get("service_inventory") if isinstance(ag.get("service_inventory"), dict) else {}
            safe["watched_services_down"] = ag.get("watched_services_down") if isinstance(ag.get("watched_services_down"), list) else []
            safe["backup_state"] = endpoint_backup_state(ag)
            out.append(safe)
        out.sort(key=lambda x: (not x["online"], str(x.get("hostname") or "").lower()))
        recent_cmds = [
            {**{k: v for k, v in c.items() if k != "script_shown"}, "script": c["script_shown"]} if c.get("script_shown") else c
            for c in [c for c in st.get("commands", {}).values() if not _quiet(c)][-40:]
        ]
        recent_cmds.reverse()
        pol_out = st.get("auto_update") or _default_update_policy()
    if pol_out.get("enabled", True):
        _maybe_auto_refresh_release(data_dir)
    return {"ok": True, "agents": out, "commands": recent_cmds, "auto_update": public_update_policy(pol_out)}


def export_fleet_compliance_csv(data_dir: Path, only_agents: set[str] | None = None) -> str:
    """only_agents: the endpoints the caller's role may see, None for all."""
    import csv, io
    from z9_common import csv_cell
    res = list_rmm_agents(data_dir)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "Hostname", "Customer", "Site", "Role", "Manufacturer", "Model", "Device Type",
        "Serial", "OS", "Online", "Package Managers", "Pending Updates", "Security Updates",
        "Encryption", "Warranty End", "Warranty Status", "Software Count", "Last Seen",
    ])
    for a in res.get("agents") or []:
        if only_agents is not None and str(a.get("agent_id") or "") not in only_agents:
            continue
        tel = a.get("telemetry") or {}
        inv = a.get("inventory") or {}
        war = a.get("warranty") if isinstance(a.get("warranty"), dict) else {}
        pms = ", ".join(a.get("package_managers") or []) if isinstance(a.get("package_managers"), list) else ""
        w.writerow(csv_cell(v) for v in [
            a.get("hostname", ""),
            a.get("customer_name", ""),
            a.get("site", ""),
            a.get("device_role", "workstation"),
            a.get("manufacturer", ""),
            a.get("model", ""),
            a.get("form_factor", ""),
            a.get("serial_number") or a.get("serial") or "",
            a.get("os", ""),
            "Online" if a.get("online") else "Offline",
            pms,
            int(tel.get("pending_updates") or 0),
            int(tel.get("security_updates") or 0),
            (inv.get("encryption") or {}).get("status", "unknown"),
            war.get("warranty_end", ""),
            war.get("status", ""),
            len(inv.get("software") or []),
            a.get("last_seen", ""),
        ])
    return buf.getvalue()
