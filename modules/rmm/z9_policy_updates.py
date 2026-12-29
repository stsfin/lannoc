"""Updates planned by a policy folder: the server sends them to the endpoints of the folder when the time has come."""
from __future__ import annotations

import datetime
import sys
import time
from pathlib import Path
from typing import Any

import z9_policies as _pol

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# The server or the endpoint was off at that time: later than this, the run is left out and the next one counts. An endpoint
# that comes back days later must not install and restart in the middle of a working day.
LATE_SEC = 3600


def _slots(plan: dict[str, Any], now: float, days: range) -> list[float]:
    """The times of the plan on these days, counted from today, by the server's clock."""
    if not plan.get("enabled") or not _pol.PLAN_TIME.fullmatch(str(plan.get("time") or "")):
        return []
    hour, minute = map(int, plan["time"].split(":"))
    today = datetime.datetime.fromtimestamp(now).replace(hour=hour, minute=minute, second=0, microsecond=0)
    dates = [today + datetime.timedelta(days=n) for n in days]
    return [d.timestamp() for d in dates if plan.get("day_of_week") in ("daily", DAYS[d.weekday()])]


def next_run(plan: dict[str, Any], now: float) -> float | None:
    return next((s for s in _slots(plan, now, range(0, 9)) if s > now), None)


def _due(folders: list[dict[str, Any]], runs: dict[str, Any], fid: str, now: float) -> tuple[float, dict[str, Any]] | None:
    """(time of the run, plan) when the updates of this folder have to go out now."""
    res = _pol.resolve_folder_policy(folders, fid)
    plan = res["effective"]["patch_schedule"]
    slot = max((s for s in _slots(plan, now, range(-1, 1)) if s <= now), default=0.0)
    by_id = {f.get("id"): f for f in folders}
    # A plan starts with the first time after it was saved, also when a folder above has it.
    since = max((float(by_id[c["id"]].get("plan_since") or 0) for c in res["chain"]), default=0.0)
    done = float((runs.get(fid) or {}).get("slot") or 0)
    return (slot, plan) if slot > max(since, done) and now - slot <= LATE_SEC else None


def send_due_updates(data_dir: Path, now: float | None = None) -> list[dict[str, Any]]:
    """Called by the scheduler of the server every half a minute. Returns the folders whose updates were sent."""
    from z9_rmm_patch_policy import dispatch_patch_policy_to_target
    from z9_rmm_store import _append_audit, _load_state_ro, _STATE_LOCK
    now = time.time() if now is None else now
    with _pol._LOCK:
        st = _pol._load(data_dir)
        due = {str(f["id"]): (f, *hit) for f in st["folders"] if f.get("id") and (hit := _due(st["folders"], st["plan_runs"], str(f["id"]), now))}
        if not due:
            return []
        for fid, (_f, slot, _plan) in due.items():  # noted before sending: an error must not send them again and again
            st["plan_runs"][fid] = {"slot": slot, "at": _pol._now_iso(), "sent": 0, "skipped": 0}
        _pol._save(data_dir, st)
    members: dict[str, list[str]] = {fid: [] for fid in due}
    with _STATE_LOCK:
        for aid, ag in (_load_state_ro(data_dir).get("agents") or {}).items():
            fid = _pol._folder_for_agent(st, aid, str(ag.get("customer_id") or ""))
            if fid in members and not ag.get("revoked"):
                members[fid].append(aid)
    out = []
    for fid, (folder, _slot, plan) in due.items():
        restart, sent = bool(plan.get("auto_reboot")), 0
        for aid in members[fid]:
            try:
                sent += int(dispatch_patch_policy_to_target(
                    data_dir, "agent", aid, {"win_auto_reboot": restart, "linux_auto_reboot": restart},
                    script_name=f"[Policy Folder Updates] {folder.get('name')}", once_key=f"folder:{fid}", wait_sec=LATE_SEC).get("count") or 0)
            except Exception as exc:  # the others still get theirs
                print(f"[policy folder updates] {folder.get('name')}, {aid}: {exc}", file=sys.stderr, flush=True)
        row = {"folder_id": fid, "name": folder.get("name"), "sent": sent, "skipped": len(members[fid]) - sent}
        with _pol._LOCK:
            cur = _pol._load(data_dir)
            if fid in cur["plan_runs"]:
                cur["plan_runs"][fid].update(sent=row["sent"], skipped=row["skipped"])
                _pol._save(data_dir, cur)
        _append_audit(data_dir, {"action": "policy_folder_updates", "actor": "scheduler", **row})
        out.append(row)
    return out


def upcoming(data_dir: Path, agent: dict[str, Any], now: float) -> dict[str, Any] | None:
    """The next updates of an endpoint by its folder, for the list of what is coming up."""
    res = _pol.get_effective_policy_for_agent(data_dir, str(agent.get("agent_id") or ""), str(agent.get("customer_id") or ""))
    plan = res["effective"]["patch_schedule"]
    ts = next_run(plan, now)
    if ts is None or not res["chain"]:
        return None
    return {"kind": "patch", "name": res["chain"][-1]["name"], "id": res["folder_id"], "next_ts": ts, "via": "", "via_folder": True,
            "interval_min": 1440 if plan["day_of_week"] == "daily" else 10080}
