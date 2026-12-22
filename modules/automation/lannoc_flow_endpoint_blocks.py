"""Flow blocks that work on an RMM endpoint: check the disk, clear temp files, restart a service, branch on the result.

The scripts come from the block catalogue in lannoc_comstore_scale; the flow runner in lannoc_automation calls run().
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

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
        from lannoc_automation import _eval_flow_condition
        ok, text = _eval_flow_condition(ctx, str(cfg.get("field") or "exit_code"), str(cfg.get("op") or "=="), cfg.get("value", "0"))
        return ("ok" if ok else "fail"), text

    from lannoc_comstore_scale import compile_endpoint_block_script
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
