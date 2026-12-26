"""Runs a flow block by block."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_automation_locks import block_lock
from lannoc_common import now_iso, number_between, NumberError
from lannoc_flow_blocks import Block, run_block
from lannoc_flows import _record_flow_history, list_flows


def result_within(seconds: float, fn: Callable[[], Any]) -> Any:
    """What fn returns or raises, or None when it takes longer: it then goes on by itself, and the caller is not kept waiting."""
    out: dict[str, Any] = {}

    def _run() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # raised again where the answer is waited for
            out["error"] = exc

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(seconds)
    if "error" in out:
        raise out["error"]
    return out.get("value")


# Settings of a block that must be numbers, and what they can be.
_BLOCK_NUMBERS = {"port": (1, 65535), "delaySec": (0, 600), "expectStatus": (100, 599), "maxPerHour": (1, 1000), "cooldownSec": (0, 604800),
                  "offSec": (2, 600), "durationMin": (0, 525600), "timeoutSec": (0, 86400)}


def _with_numbers(cfg: dict[str, Any], fill: Callable[[Any], str]) -> dict[str, Any]:
    """The block's settings with its numbers as numbers. NumberError when one is not."""
    nums = {k: int(number_between(k, fill(cfg[k]), *lim)) for k, lim in _BLOCK_NUMBERS.items() if str(cfg.get(k) or "").strip()}
    return {**cfg, **nums}


def _flow_detail_i18n(b: Block) -> tuple[str, dict[str, str]]:
    """Map a flow block's outcome into a localized serverText (key, params) pair for all 31 UI languages."""
    if b.detail_key:
        return b.detail_key, {k: str(v) for k, v in (b.detail_params or {}).items()}
    d = str(b.detail or "").strip()
    if b.extra.get("skipped"):
        return "flowResSkippedLock", {"reason": d.removeprefix("Skipped:").strip() or d}
    if b.dry_run and d.lower().startswith("dry-run"):
        clean = d[7:].lstrip(": -") or d
        return "flowResDryRun", {"detail": clean}
    if b.paused or b.branch == "paused":
        return "flowResApprovalWait", {"prompt": str(b.cfg.get("prompt") or d)[:140]}
    if b.ntype.startswith("trigger_"):
        if d.startswith("Fired:"):
            return "flowResTriggered", {"reason": d[6:].strip() or d}
        if d.startswith("Started manually"):
            inner = d[len("Started manually"):].strip(" ()") or b.ntype
            return "flowResManualStart", {"target": inner}
        return "flowResTriggered", {"reason": d}
    if b.ntype == "logic_delay":
        return "flowResDelay", {"sec": str(b.cfg.get("delaySec") or 0)}
    if b.ntype in ("logic_ping", "logic_http_check"):
        return ("flowResPingOk" if b.branch == "ok" else "flowResPingFail"), {"detail": d}
    if b.ntype in ("logic_if", "logic_and_or", "logic_maint", "logic_time_window", "logic_circuit_breaker", "rmm_branch"):
        return ("flowResCondTrue" if b.branch == "ok" else "flowResCondFalse"), {"detail": d}
    if b.ntype == "act_wol" and b.branch == "ok":
        return "flowResWolSent", {"target": str(b.cfg.get("mac") or d)[:80]}
    if b.ntype in ("notify_alert", "act_email", "notify_audio") and b.branch == "ok":
        return "flowResNotifySent", {"detail": d}
    if b.ntype == "act_quarantine" and not d.startswith("Quarantine error"):
        return ("flowResQuarBlocked" if b.branch == "ok" else "flowResQuarListed"), {"detail": d}
    return ("flowResActionOk" if b.branch == "ok" else "flowResActionFail"), {"detail": d}


def execute_flow(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    flow_id: str,
    dry_run: bool = True,
    initial_ctx: dict[str, Any] | None = None,
    start_after: str = "",
    start_branch: str = "ok",
    start_at: tuple[str, ...] = (),
    record: bool = True,
    _call_stack: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run a flow. initial_ctx carries what fired it (trigger device, webhook payload, ...); start_at names the triggers that
    fired, and without it every trigger starts. start_after resumes after a node on start_branch (an Approval Gate that an
    admin decided). record=False keeps the run out of the history."""
    call_stack = tuple(_call_stack) + (str(flow_id),)
    flows = list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == str(flow_id)), None)
    if not flow:
        raise ValueError("Flow not found")

    node_map = {str(n.get("id")): n for n in (flow.get("nodes") or []) if n.get("id")}
    edges = flow.get("edges") or []
    incoming = {str(e.get("to")) for e in edges}
    roots = [nid for nid, n in node_map.items() if str(n.get("type", "")).startswith("trigger_")]
    if not roots:
        roots = [nid for nid in node_map if nid not in incoming]

    trace: list[dict[str, Any]] = []
    visited: set[str] = set()
    queue = [str(n) for n in start_at if str(n) in node_map] or list(roots)
    if start_after:
        if start_after not in node_map:
            raise ValueError("Resume point is no longer in this flow")
        visited.add(start_after)
        queue = [str(e.get("to")) for e in edges if str(e.get("from")) == start_after and str(e.get("branch") or "ok") in (start_branch, "any", "next")]
    t_start = time.monotonic()
    ctx: dict[str, str] = {
        "node.ip": "",
        "node.label": "",
        "prev.output": "",
        "item.name": "Device",
        "item.ip": "",
        "item.subject": "Z9 Control Center Integration Alert",
        "item.body": "",
        "spot.cents": "",
    }
    for k, v in (initial_ctx or {}).items():
        ctx[str(k)] = "" if v is None else str(v)

    def _rv(val: Any, quoted: Callable[[str], str] = str) -> str:
        s = str(val or "")
        for k, v in ctx.items():
            s = s.replace("{{" + k + "}}", quoted(str(v)))
        return s

    paused = False
    while queue:  # every block runs once, so this ends
        nid = queue.pop(0)
        if nid in visited or nid not in node_map:
            continue
        visited.add(nid)
        node = node_map[nid]
        ntype = str(node.get("type") or "")
        cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
        ts = time.strftime("%H:%M:%S")
        bad_number = ""
        try:
            cfg = _with_numbers(cfg, _rv)
        except NumberError as exc:
            bad_number = str(exc)
        is_action = ntype.startswith(("act_", "rmm_")) and ntype != "rmm_branch"
        if is_action:
            ctx.pop("prev.exit_code", None)

        locked = block_lock(data_dir, topology, str(flow.get("name") or flow_id), ntype, cfg, ctx, _rv) if is_action and not dry_run else None
        b = Block(saved=saved, topology=topology, data_dir=data_dir, flow=flow, flow_id=flow_id, nid=nid, node=node, ntype=ntype, cfg=cfg, ctx=ctx,
                  fill=_rv, dry_run=dry_run, call_stack=call_stack, run_flow=execute_flow)
        if bad_number:
            b.branch = "fail"
            b.detail = bad_number
            b.extra = {"badSetting": True}
        elif locked:
            b.branch = "fail"
            b.detail = f"Skipped: {locked['error']}"
            b.extra = {"skipped": True}
        else:
            run_block(b)
        paused = paused or b.paused

        ctx["prev.output"] = b.detail if b.output is None else b.output
        if is_action:  # what "exit_code" in a condition reads: the step's own code, else 0 for success and 1 for failure
            ctx.setdefault("prev.exit_code", "0" if b.branch == "ok" else "1")
        d_key, d_params = _flow_detail_i18n(b)
        step_rec = {
            "ts": ts,
            "nodeId": nid,
            "label": str(node.get("label") or ntype),
            "type": ntype,
            "branch": b.branch,
            "detail": b.detail,
            "detailKey": d_key,
            "detailParams": d_params,
        }
        if b.extra:
            step_rec.update(b.extra)
        trace.append(step_rec)

        for e in edges:
            if str(e.get("from")) == nid:
                eb = str(e.get("branch") or "ok")
                if b.branch != "paused" and eb in (b.branch, "any", "next"):
                    queue.append(str(e.get("to")))

    dur_ms = int((time.monotonic() - t_start) * 1000)
    # A condition or a check that says no is an answer, not a failure
    fails = [x for x in trace if x["branch"] == "fail" and (x.get("badSetting") or not (x["type"].startswith("logic_") or x["type"] == "rmm_branch" or x.get("answer")))]
    # For whoever started the flow: a failure with a red connection was planned for, and the flow went on along it.
    planned = {str(e.get("from")) for e in edges if str(e.get("branch") or "ok") in ("fail", "any", "next")}
    said = [f"{x['label']}: {x['detail']}"[:240] for x in fails if x["nodeId"] not in planned]
    if record:
        _record_flow_history(data_dir, {
            "ts": now_iso(),
            "flowId": flow_id,
            "flowName": str(flow.get("name") or flow_id),
            "dryRun": dry_run,
            "steps": len(trace),
            "status": "paused" if paused else ("warn" if fails else "ok"),
            "failed": f"{fails[0]['label']}: {fails[0]['detail']}"[:240] if fails else "",
            "durationMs": dur_ms,
        })

    return {"ok": True, "flowId": flow_id, "dryRun": dry_run, "durationMs": dur_ms, "paused": paused, "failed": said[0] if said else "", "trace": trace}


def _route_flows_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    req.send(200, execute_flow(cur, req.topology(), req.data_dir, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True))))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/v41/flows/run",          _route_flows_run,             "flows"),
]
