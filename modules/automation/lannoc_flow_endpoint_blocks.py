"""Flow blocks that work on an RMM endpoint: check the disk, clear temp files, restart a service, wait for one, branch on the result.

The scripts come from the block catalogue in lannoc_endpoint_blocks; the flow engine calls run().
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from lannoc_flow_conditions import eval_flow_condition

SCRIPT_BLOCKS = ("rmm_check_disk", "rmm_clear_temp", "rmm_restart_service")
_DONE = ("completed", "failed", "error", "timed_out", "cancelled")


def _wait_for_result(data_dir: Path, cmd_id: str, wait_sec: float) -> dict[str, Any]:
    """The finished command, or its last known state once wait_sec is over."""
    import lannoc_rmm_agent as rmm
    deadline = time.monotonic() + wait_sec
    while True:
        with rmm._STATE_LOCK:
            cmd = dict((rmm._load_state(data_dir).get("commands") or {}).get(cmd_id) or {})
        if str(cmd.get("status") or "") in _DONE or time.monotonic() >= deadline:
            return cmd
        time.sleep(0.5)


def run(data_dir: Path, ntype: str, cfg: dict[str, Any], ctx: dict[str, str], dry_run: bool, wait_sec: float = 90.0) -> tuple[str, str]:
    """Run one block; returns (branch, detail) and leaves prev.exit_code and disk_free_pct in ctx for the blocks after it."""
    if ntype == "rmm_branch":
        ok, text = eval_flow_condition(ctx, str(cfg.get("field") or "exit_code"), str(cfg.get("op") or "=="), cfg.get("value", "0"))
        return ("ok" if ok else "fail"), text

    from lannoc_endpoint_blocks import compile_endpoint_block_script
    from lannoc_rmm_agent import dispatch_signed_command, list_rmm_agents, os_kind
    ref = str(cfg.get("agentId") or ctx.get("agent.id") or "").strip()
    if dry_run:
        return "ok", f"Dry-run {ntype} on {ref or 'the endpoint that started the flow'}"
    if not ref:
        return "fail", "No endpoint: fill in agentId, or start the flow from an endpoint trigger"
    ag = next((a for a in list_rmm_agents(data_dir).get("agents") or []
               if not a.get("revoked") and ref in (a.get("agent_id"), a.get("hostname"))), None)
    if not ag:
        return "fail", f"RMM endpoint '{ref}' not found"
    host = ag.get("hostname") or ref
    if not ag.get("online"):
        return "fail", f"{host} is offline: nothing was sent"
    kind = os_kind(ag.get("os"))
    if ntype == "rmm_restart_service" and kind == "macos":
        return "fail", "Restarting a service works on Windows and on Linux with systemd"
    try:
        built = compile_endpoint_block_script(ntype, {k: v for k, v in cfg.items() if v not in ("", None)}, kind)
    except (TypeError, ValueError) as exc:
        return "fail", f"Check the settings of the block: {exc}"
    r = dispatch_signed_command(data_dir, str(ag["agent_id"]), built["script"], shell=built["shell"], script_name=f"Flow: {ntype}",
                                timeout_sec=int(wait_sec), actor="flow")
    if not r.get("ok"):
        return "fail", str(r.get("error") or "Could not send the command")
    cmd = _wait_for_result(data_dir, str((r.get("command") or {}).get("cmd_id") or ""), wait_sec)
    if str(cmd.get("status") or "") not in _DONE:
        return "fail", f"No answer from {host} within {int(wait_sec)} s"
    code = cmd.get("exit_code")
    out = str(cmd.get("stdout") or "").strip()
    ctx["prev.exit_code"] = str(code if code is not None else 1)
    free = re.search(r"FREE_PCT=([\d.,]+)", out)
    if free:
        ctx["disk_free_pct"] = free.group(1).replace(",", ".")
    return ("ok" if code == 0 else "fail"), f"{host}: {(out or str(cmd.get('stderr') or '').strip() or cmd.get('status') or '')[:200]} (exit {code})"


def wait_for_service(data_dir: Path, cfg: dict[str, Any], ctx: dict[str, str], dry_run: bool, answer_sec: float = 30.0) -> tuple[str, str]:
    """Waits until a service of an endpoint runs, for timeoutSec at most. The endpoint itself looks every few seconds.
    Without Remote Exec only its check-ins tell, and they name just the services that failed."""
    import lannoc_rmm_agent as rmm
    from lannoc_rmm_services import _TELEMETRY_LIST_MAX, service_key, validate_service_name, wait_script
    ref, svc = str(cfg.get("agentId") or ctx.get("agent.id") or "").strip(), str(cfg.get("serviceName") or "").strip()
    total = max(5, min(int(cfg.get("timeoutSec") or 60), rmm.MAX_COMMAND_TIMEOUT_SEC - 60))
    if dry_run:
        return "ok", f"Dry-run wait up to {total}s for '{svc or 'service'}' on {ref or 'the endpoint that started the flow'} to recover"
    if not ref:
        return "fail", "No endpoint: fill in agentId, or start the flow from an endpoint trigger"
    if not svc:
        return "fail", "No service: fill in serviceName"
    try:
        validate_service_name(svc)
    except ValueError as exc:
        return "fail", str(exc)
    began, deadline = time.time(), time.monotonic() + total
    last = "is offline"
    while True:
        with rmm._STATE_LOCK:
            ag = next((dict(a) for a in (rmm._load_state(data_dir).get("agents") or {}).values()
                       if not a.get("revoked") and ref in (a.get("agent_id"), a.get("hostname"))), None)
        if not ag:
            return "fail", f"RMM endpoint '{ref}' not found"
        host, seen = ag.get("hostname") or ref, float(ag.get("last_seen_ts") or 0)
        left = max(0, int(deadline - time.monotonic()))
        if (ag.get("capabilities") or {}).get("remote_exec"):
            if time.time() - seen <= rmm.ONLINE_GRACE_SEC:
                shell, script = wait_script(rmm.os_kind(ag.get("os")), svc, left)
                r = rmm.dispatch_signed_command(data_dir, str(ag["agent_id"]), script, shell=shell, script_name=f"Flow: wait for {svc}",
                                                timeout_sec=left + 30, actor="flow", inject_sdk=False, wait_sec=left + 30)
                if not r.get("ok"):
                    return "fail", str(r.get("error") or "Could not send the command")
                cmd = _wait_for_result(data_dir, str((r.get("command") or {}).get("cmd_id") or ""), left + answer_sec)
                if str(cmd.get("status") or "") not in _DONE:
                    return "fail", f"No answer from {host} within {int(left + answer_sec)} s"
                code = cmd.get("exit_code")
                ctx["prev.exit_code"] = str(code if code is not None else 1)
                state = re.search(r"SERVICE_STATUS=(.*)", str(cmd.get("stdout") or ""))
                if code == 0:
                    return "ok", f"Service '{svc}' runs on {host} after {int(time.time() - began)} s"
                if state and state.group(1).strip() == "missing":
                    return "fail", f"There is no service '{svc}' on {host}"
                if state:
                    return "fail", f"Service '{svc}' on {host} is still '{state.group(1).strip()}' after {total} s"
                return "fail", f"{host}: {(str(cmd.get('stderr') or '').strip() or cmd.get('status') or '')[:200]}"
        elif seen > began:  # a check-in from after the start
            listed = [x for x in (ag.get("telemetry") or {}).get("services") or [] if isinstance(x, dict)]
            state = next((str(x.get("status") or "stopped") for x in listed if service_key(x.get("name")) == service_key(svc)), "")
            if not state and len(listed) < _TELEMETRY_LIST_MAX:
                return "ok", f"{host} does not report '{svc}' as failed (Remote Exec is off, so Z9 cannot ask for the service itself)"
            last = f"still reports '{svc}' as '{state}'" if state else "reports too many failed services to tell"
        else:
            last = "has not checked in since"
        if time.monotonic() >= deadline:
            return "fail", f"{host} {last} after {total} s"
        time.sleep(min(2.0, max(0.05, deadline - time.monotonic())))
