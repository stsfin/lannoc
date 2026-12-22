"""Machines that run idle or are switched off but still take up space."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import now_iso as utc_now_iso, read_json as load_json_file, write_json as atomic_write_json
from lannoc_golden_templates import _read_rmm_agents


def _read_data_json(data_dir: Path) -> dict[str, Any]:
    raw = load_json_file(data_dir / "data.json", {})
    return raw if isinstance(raw, dict) else {}


def scan_finops_idle_resources(data_dir: Path, cpu_threshold_pct: float = 2.0, idle_days: int = 14) -> dict[str, Any]:
    data = _read_data_json(data_dir)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    agents = _read_rmm_agents(data_dir)
    findings = []
    seen_ids: set[str] = set()

    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or n.get("category") or "").lower()
        name = str(n.get("label") or n.get("name") or n.get("ip") or n.get("id") or "VM")
        meta = n.get("meta") if isinstance(n.get("meta"), dict) else {}
        is_vm = any(k in ntype for k in ("vm", "container", "lxc", "docker", "proxmox", "cloud", "aws", "azure", "gcp"))
        if not is_vm and not meta.get("proxmox_vmid") and not meta.get("cloud_provider"):
            continue
        cpu = meta.get("cpu_avg_14d", meta.get("cpu_pct"))
        status = str(n.get("status") or meta.get("vm_status") or "").lower()
        orphaned_gb = float(meta.get("orphaned_disk_gb") or 0)
        reason = ""
        est_monthly_eur = 0.0
        if status in ("stopped", "exited", "halted", "offline"):
            reason = f"Stopped VM/container still reserving storage ({meta.get('disk_gb', 40)} GB)"
            est_monthly_eur = round(max(4.0, float(meta.get("disk_gb") or 40) * 0.12), 2)
        elif cpu is not None and float(cpu) < float(cpu_threshold_pct):
            reason = f"Idle compute ({float(cpu):.1f}% avg CPU < {cpu_threshold_pct}% over {idle_days}d)"
            est_monthly_eur = round(max(8.0, float(meta.get("vcpus") or 2) * 7.5 + float(meta.get("ram_gb") or 4) * 2.0), 2)
        elif orphaned_gb > 0:
            reason = f"Orphaned unattached disk ({orphaned_gb:.0f} GB)"
            est_monthly_eur = round(orphaned_gb * 0.10, 2)
        if reason:
            nid = str(n.get("id") or name)
            seen_ids.add(nid)
            findings.append({
                "id": nid,
                "name": name,
                "provider": str(meta.get("cloud_provider") or ("Proxmox" if meta.get("proxmox_vmid") or "proxmox" in ntype else "Docker/VM")),
                "reason": reason,
                "est_monthly_eur": est_monthly_eur,
                "recommendation": "Rightsize or archive snapshot and reclaim resources",
            })

    for a in agents:
        aid = str(a.get("agent_id") or "")
        if not aid or aid in seen_ids:
            continue
        tel = a.get("telemetry") if isinstance(a.get("telemetry"), dict) else {}
        cpu = tel.get("cpu_pct")
        if cpu is not None and float(cpu) < float(cpu_threshold_pct) and str(a.get("device_role") or "").lower() == "server":
            findings.append({
                "id": aid,
                "name": str(a.get("hostname") or aid),
                "provider": "RMM Server",
                "reason": f"Low CPU utilization ({float(cpu):.1f}% < {cpu_threshold_pct}%)",
                "est_monthly_eur": 12.0,
                "recommendation": "Consolidate workload or schedule off-hours Green Energy sleep",
            })

    total_savings = round(sum(f["est_monthly_eur"] for f in findings), 2)
    return {
        "ok": True,
        "cpu_threshold_pct": float(cpu_threshold_pct),
        "idle_days": int(idle_days),
        "finding_count": len(findings),
        "est_monthly_savings_eur": total_savings,
        "est_annual_savings_eur": round(total_savings * 12, 2),
        "findings": findings,
    }


def _route_radar(req: Any) -> None:
    req.send(200, scan_finops_idle_resources(req.data_dir, cpu_threshold_pct=float(req.query("cpu_pct", "2.0") or 2.0), idle_days=int(req.query("days", "14") or 14)))


ROUTES = [
    ("GET", "/api/v63/finops/radar", _route_radar, None),
]
