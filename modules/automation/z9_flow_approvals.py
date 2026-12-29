"""Approval gates: a flow waits until an admin says yes or no."""
from __future__ import annotations

import datetime as _dt
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from z9_common import KeyedError, list_full, read_json, write_json
from z9_flow_engine import execute_flow, result_within
from z9_flows import _FLOW_FILE_LOCK, list_flows
from z9_webpush import notify_approval_gate


def _approvals_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_approvals.json"


_APPROVAL_DAYS = 7


def list_approvals(data_dir: Path) -> list[dict[str, Any]]:
    """Newest first. A question nobody answered in a week is out of date: what it was about has long changed."""
    arr = read_json(_approvals_path(data_dir), [])
    arr = [a for a in arr if isinstance(a, dict)] if isinstance(arr, list) else []
    oldest = (_dt.datetime.now() - _dt.timedelta(days=_APPROVAL_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return [{**a, "status": "expired"} if a.get("status") == "pending" and str(a.get("createdAt") or "") < oldest else a for a in arr]


def _save_approvals(data_dir: Path, arr: list[dict[str, Any]]) -> None:
    done = [a for a in arr if a.get("status") != "pending"][:50]
    write_json(_approvals_path(data_dir), [a for a in arr if a.get("status") == "pending" or a in done])


def create_approval_request(data_dir: Path, flow_id: str, flow_name: str, node_id: str, prompt: str, ctx: dict[str, Any] | None = None,
                            saved: dict[str, Any] | None = None) -> dict[str, Any]:
    rec = {
        "id": "apr_" + secrets.token_hex(4),
        "flowId": flow_id,
        "flowName": flow_name,
        "nodeId": node_id,
        "prompt": str(prompt or "Approve automated recovery action?")[:240],
        "status": "pending",
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        # what fired the flow and what the last block found, so an approved flow continues with the same values
        "ctx": {str(k): str(v)[:2000] for k, v in (ctx or {}).items()},
    }
    with _FLOW_FILE_LOCK:
        arr = list_approvals(data_dir)
        if sum(1 for a in arr if a.get("status") == "pending") >= 100:
            raise list_full(100)
        _save_approvals(data_dir, [rec, *arr])
    # On its own: a push service that answers slowly must not hold up the flow.
    threading.Thread(target=notify_approval_gate, args=(data_dir, rec, saved or {}), daemon=True).start()
    return rec


def _is_turned_off(saved: dict[str, Any], apr: dict[str, Any]) -> bool:
    """The flow of this question was turned off since. One that somebody ran by hand may be off all the time."""
    fl = next((f for f in list_flows(saved) if str(f.get("id")) == str(apr.get("flowId"))), None)
    return bool(fl) and not fl.get("enabled", True) and bool((apr.get("ctx") or {}).get("trigger.reason"))


def check_approval_flow(saved: dict[str, Any], data_dir: Path, approval_id: str, decision: str) -> None:
    """Refuses a yes for a flow that is gone or was turned off. The question stays open."""
    apr = next((x for x in list_approvals(data_dir) if x.get("id") == approval_id and x.get("status") == "pending"), None)
    if not apr or str(decision).lower() not in ("approve", "approved", "ok", "yes"):
        return
    if not any(str(f.get("id")) == str(apr.get("flowId")) for f in list_flows(saved)):
        raise KeyedError("errFlowGone", "This flow is no longer there. Decline the request to remove it.")
    if _is_turned_off(saved, apr):
        raise KeyedError("errFlowOff", "This flow has been turned off. Turn it on again first, or decline the request.")


def decide_approval(data_dir: Path, approval_id: str, decision: str) -> dict[str, Any]:
    dec = {"approve": "approved", "approved": "approved", "ok": "approved", "yes": "approved"}.get(str(decision).lower(), "denied")
    with _FLOW_FILE_LOCK:
        arr = list_approvals(data_dir)
        target = next((x for x in arr if x.get("id") == approval_id), None)
        if not target:
            raise ValueError("Approval request not found")
        if target.get("status") != "pending":
            raise KeyedError("errApprDone", "This request is no longer waiting for an answer.")
        target["status"] = dec
        target["decidedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _save_approvals(data_dir, arr)
    return {"ok": True, "approval": target}


def _route_approvals_get(req: Any) -> None:
    req.send(200, {"ok": True, "approvals": [{k: v for k, v in a.items() if k != "ctx"} for a in list_approvals(req.data_dir)]})


def answer_approval(req: Any, aid: str, decision: str) -> dict[str, Any]:
    """Saves a yes or no, from the page or a phone notification, and lets the flow go on."""
    saved = req.settings()
    check_approval_flow(saved, req.data_dir, aid, decision)
    res = decide_approval(req.data_dir, aid, decision)
    apr = res["approval"]
    res["approval"] = {k: v for k, v in apr.items() if k != "ctx"}
    yes = apr.get("status") == "approved"
    if not yes and (_is_turned_off(saved, apr) or not any(str(f.get("id")) == str(apr.get("flowId")) for f in list_flows(saved))):
        return res  # the red connections of a flow that is off or gone lead nowhere
    topology = req.topology()

    def _go_on() -> dict[str, Any]:  # yes goes on along the green connections of the gate, no along the red ones
        return execute_flow(saved, topology, req.data_dir, str(apr.get("flowId")), dry_run=False,
                            initial_ctx={**(apr.get("ctx") or {}), "trigger.reason": f"{'Approved' if yes else 'Denied'} ({apr.get('id')})"},
                            start_after=str(apr.get("nodeId")), start_branch="ok" if yes else "fail")
    try:
        run = result_within(20, _go_on)
        res["resumed"] = {"ok": True, "steps": len(run["trace"]), "trace": run["trace"]} if run else {"ok": True, "running": True}
    except Exception as exc:
        res["resumed"] = {"ok": False, "error": str(exc)}
    return res


def _route_approvals_decide(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, answer_approval(req, str(body.get("id") or ""), str(body.get("decision") or "deny")))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v50/approvals",          _route_approvals_get,         None),
    ("POST", "/api/v50/approvals/decide",   _route_approvals_decide,      None),
]
