"""One action on many endpoints: updates, a script, a restart, a new agent, or another customer and site."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_rmm_agent_updates import request_force_agent_update
from lannoc_rmm_asset_groups import shell_fits_os
from lannoc_rmm_command_queue import dispatch_signed_command
from lannoc_rmm_power import queue_agent_reboot
from lannoc_rmm_rolling_runs import start_rolling_run
from lannoc_rmm_store import _append_audit, _load_state, _load_state_ro, _save_state, _STATE_LOCK
from lannoc_rmm_updates import install_agent_updates


BULK_MAX_AGENTS = 500
_WRONG_SHELL = {"error_key": "v91ErrShellOs", "reason": "Wrong shell for its system",
                "error": "PowerShell scripts run only on Windows, Bash scripts only on Linux and macOS."}


def _bulk_answer(action: str, dispatched: list[str], skipped: list[dict[str, Any]]) -> dict[str, Any]:
    """What was sent where. When nothing was, the answer is an error with the reason of the first endpoint."""
    out = {"ok": bool(dispatched), "action": action, "count": len(dispatched), "dispatched": dispatched, "skipped": skipped}
    if not dispatched and skipped:
        out.update({"error": skipped[0]["reason"], **{k: skipped[0][k] for k in ("error_key", "error_params") if k in skipped[0]}})
    return out


def run_bulk_rmm_action(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    """Execute a bulk action across multiple RMM endpoints (with optional rolling mode)."""
    action = str(body.get("action") or "").strip().lower()
    ids = body.get("agent_ids")
    agent_ids = list(dict.fromkeys(str(x).strip() for x in (ids if isinstance(ids, list) else []) if str(x).strip()))
    rolling = bool(body.get("rolling", False))
    if not agent_ids:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "Select at least one endpoint"}
    if len(agent_ids) > BULK_MAX_AGENTS:
        return {"ok": False, "error_key": "v91ErrBulkMax", "error_params": {"n": BULK_MAX_AGENTS}, "error": f"Select at most {BULK_MAX_AGENTS} endpoints at a time."}
    if action not in ("updates", "script", "force_update", "assign_location", "reboot"):
        return {"ok": False, "error": f"Unknown bulk action: {action}"}

    skipped: list[dict[str, Any]] = []
    if action == "script":
        with _STATE_LOCK:
            os_by_id = {aid: ag.get("os") for aid, ag in (_load_state_ro(data_dir).get("agents") or {}).items()}
        shell = str(body.get("shell") or "bash")
        wrong = [a for a in agent_ids if a in os_by_id and not shell_fits_os(shell, os_by_id[a])]
        skipped = [{"agent_id": a, **_WRONG_SHELL} for a in wrong]
        agent_ids = [a for a in agent_ids if a not in set(wrong)]
        if not agent_ids:
            return {"ok": False, **_WRONG_SHELL, "action": action, "count": 0, "dispatched": [], "skipped": skipped}

    if rolling and action in ("updates", "reboot", "script") and len(agent_ids) > 1:
        rr = start_rolling_run(
            data_dir,
            action,
            agent_ids,
            script=str(body.get("script") or ""),
            shell=str(body.get("shell") or "bash"),
            script_name=str(body.get("script_name") or f"[Bulk Rolling {action}]"),
            label=f"Rolling {action} ({len(agent_ids)} endpoints)",
            wait_timeout_sec=int(body.get("rolling_wait_sec") or 300),
            actor=actor,
        )
        steps = [s["agent_id"] for s in (rr.get("run") or {}).get("steps") or []]
        skipped += rr.get("skipped") or []
        return {**rr, "action": action, "rolling": True, "count": len(steps), "skipped": skipped}

    dispatched: list[str] = []
    if action == "assign_location":
        cust_id = str(body.get("customer_id") or "").strip()[:64]
        site = str(body.get("site") or "").strip()[:64]
        with _STATE_LOCK:
            st = _load_state(data_dir)
            cust = next((c for c in st.get("customers") or [] if c.get("id") == cust_id), None)
            if cust_id and not cust:
                return {"ok": False, "error_key": "v63ErrGone", "error": "Unknown customer"}
            cust_name = str((cust or {}).get("name") or "")[:100]
            agents = st.get("agents") or {}
            for aid in agent_ids:
                ag = agents.get(aid)
                if not ag or ag.get("revoked"):
                    skipped.append({"agent_id": aid, "error_key": "v84ErrAgentNotFound", "reason": "Unknown or revoked"})
                    continue
                if "customer_id" in body:
                    ag["customer_id"] = cust_id
                    ag["customer_name"] = cust_name
                if "site" in body:
                    ag["site"] = site
                    loc = ag.get("location") if isinstance(ag.get("location"), dict) else {}
                    loc["site"] = site
                    ag["location"] = loc
                dispatched.append(aid)
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "bulk_assign_location", "count": len(dispatched), "actor": actor,
                                     **({"customer": cust_name} if "customer_id" in body else {}), **({"site": site} if "site" in body else {})})
        return _bulk_answer(action, dispatched, skipped)

    for aid in agent_ids:
        if action == "updates":
            r = install_agent_updates(data_dir, aid, install_all_unblocked=True, actor=actor)
        elif action == "reboot":
            r = queue_agent_reboot(data_dir, aid, actor=actor)
        elif action == "force_update":
            r = request_force_agent_update(data_dir, aid, actor=actor)
        elif action == "script":
            r = dispatch_signed_command(
                data_dir, aid, str(body.get("script") or ""),
                shell=str(body.get("shell") or "bash"),
                script_name=str(body.get("script_name") or "[Bulk Script]"),
                timeout_sec=int(body.get("timeout_sec") or 180),
                actor=actor, inject_sdk=True,
            )
        else:
            r = {"ok": False, "error": "Unsupported"}
        if r.get("ok"):
            dispatched.append(aid)
        else:
            skipped.append({"agent_id": aid, "reason": str(r.get("error") or "skipped"), **{k: r[k] for k in ("error_key", "error_params") if k in r}})
    return _bulk_answer(action, dispatched, skipped)
