"""War room locks for flows and self-healing: nobody is there to answer a question, so a locked device is left alone.

Which devices a flow block or a self-healing rule touches is worked out here; lannoc_plugins_warroom keeps the locks.
Blocks that only read, wake a device or send a message are never held back.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Optional

from lannoc_plugins_warroom import automation_lock


def _endpoint(data_dir: Path, ref: str) -> list[str]:
    """Id, name and address of an RMM endpoint given by its id or host name."""
    from lannoc_rmm_agent import list_rmm_agents
    ag = next((a for a in list_rmm_agents(data_dir).get("agents") or [] if ref and ref in (a.get("agent_id"), a.get("hostname"))), {})
    return [ref, *(str(ag.get(k) or "") for k in ("agent_id", "hostname", "ip"))]


def block_devices(data_dir: Path, ntype: str, cfg: dict[str, Any], ctx: dict[str, str], fill: Callable[[Any], str]) -> list[str]:
    """What a flow block restarts or changes. A plug, a playbook without a limit and a template do not say which device
    they are for, so the device that started the flow counts as theirs."""
    started_by = [ctx.get("node.ip") or "", ctx.get("node.label") or ""]
    if ntype == "act_plug":
        return [fill(cfg.get("target") or cfg.get("plug")).strip(), *started_by]
    if ntype == "act_ansible":
        limit = [x.strip() for x in str(cfg.get("limit") or "").replace(":", ",").split(",") if x.strip()]
        return limit or started_by
    if ntype == "act_semaphore":
        return started_by
    if ntype in ("act_bash_ssh", "act_powershell"):
        return [str(cfg.get("host") or "").strip()]
    if ntype == "act_docker":
        return [fill(cfg.get("host")).strip()]
    if ntype == "act_proxmox":
        return [str(cfg.get("node") or "").strip()]
    if ntype == "act_rmm_script":
        return _endpoint(data_dir, str(cfg.get("agentId") or "").strip())
    if ntype in ("rmm_restart_service", "rmm_clear_temp"):
        return _endpoint(data_dir, str(cfg.get("agentId") or ctx.get("agent.id") or "").strip())
    return []


def block_lock(data_dir: Path, topology: dict[str, Any], flow_name: str, ntype: str, cfg: dict[str, Any], ctx: dict[str, str],
               fill: Callable[[Any], str]) -> Optional[dict[str, Any]]:
    """The lock that holds this block back, or None."""
    return automation_lock(data_dir, topology, f"flow: {flow_name}", block_devices(data_dir, ntype, cfg, ctx, fill))


def rule_devices(rule: dict[str, Any]) -> list[str]:
    """The watched device, and the plug, Docker host or Proxmox node the rule works through. An alert touches nothing."""
    action, through = str(rule.get("action") or "alert").strip().lower(), str(rule.get("actionTarget") or "").strip()
    if action == "power_cycle":
        extra = through
    elif action == "docker_restart":
        extra = through.partition("@")[2].partition(":")[0]
    elif action == "proxmox_reboot":
        extra = through.partition("/")[0]
    elif action in ("ansible_playbook", "ansible_semaphore"):
        extra = ""
    else:
        return []
    return [str(rule.get("target") or "").strip(), extra.strip()]


def rule_lock(data_dir: Path, topology: dict[str, Any], rule: dict[str, Any]) -> Optional[dict[str, Any]]:
    """The lock that holds this self-healing rule back, or None."""
    return automation_lock(data_dir, topology, f"self-healing: {rule.get('target')}", rule_devices(rule))
