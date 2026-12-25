"""CIS Level 1 Benchmark & NIS2 Hardening Score (/api/security/cis-benchmark*).

Evaluates per-endpoint CIS Level 1 controls (firewall, SMBv1, RDP NLA, BitLocker/FileVault,
UAC, SSH root login, unattended upgrades), dispatches live audit scripts, and provides a
'Fix all safe items' remediation action that strictly skips high-risk items (disk encryption
and SSH root login) to prevent lockouts.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from lannoc_common import append_audit, now_iso
from lannoc_msp_fleet_data import customer_scope, fleet_agents
from lannoc_rmm_endpoint_tools import allowed, confirmed_actor

CIS_CHECKS: list[dict[str, Any]] = [
    {"id": "firewall", "cis": "9.1", "title": "Host Firewall Enabled", "os": ("windows", "linux", "macos"), "safe": True},
    {"id": "smbv1_disabled", "cis": "18.4", "title": "SMBv1 Protocol Disabled", "os": ("windows",), "safe": True},
    {"id": "rdp_nla", "cis": "18.10", "title": "RDP Network Level Auth (NLA)", "os": ("windows",), "safe": True},
    {"id": "disk_encryption", "cis": "18.10.9", "title": "Disk Encryption (BitLocker / FileVault)", "os": ("windows", "macos"), "safe": False},
    {"id": "uac_enabled", "cis": "2.3.17", "title": "User Account Control (UAC)", "os": ("windows",), "safe": True},
    {"id": "ssh_root_login", "cis": "5.2.8", "title": "SSH Root Login Disabled", "os": ("linux",), "safe": False},
    {"id": "unattended_upgrades", "cis": "1.9", "title": "Unattended Security Upgrades", "os": ("linux",), "safe": True},
]

_SAFE_FIX_SCRIPTS: dict[tuple[str, str], str] = {
    ("windows", "firewall"): "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True -ErrorAction SilentlyContinue",
    ("windows", "smbv1_disabled"): "Set-SmbServerConfiguration -EnableSMB1Protocol $false -Force -ErrorAction SilentlyContinue",
    ("windows", "rdp_nla"): "Set-ItemProperty -Path 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -Name UserAuthentication -Value 1 -ErrorAction SilentlyContinue",
    ("windows", "uac_enabled"): "Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System' -Name EnableLUA -Value 1 -ErrorAction SilentlyContinue",
    ("linux", "firewall"): "(command -v ufw >/dev/null 2>&1 && ufw --force enable) || (command -v firewall-cmd >/dev/null 2>&1 && systemctl enable --now firewalld) || true",
    ("linux", "unattended_upgrades"): "if command -v apt-get >/dev/null 2>&1; then DEBIAN_FRONTEND=noninteractive apt-get install -y unattended-upgrades && dpkg-reconfigure -fnoninteractive unattended-upgrades; fi",
    ("macos", "firewall"): "/usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on",
}


def _os_kind(raw: Any) -> str:
    s = str(raw or "").lower()
    if "win" in s:
        return "windows"
    if "mac" in s or "darwin" in s:
        return "macos"
    return "linux"


def _check_status(agent: dict[str, Any], check_id: str) -> str:
    """Return 'pass', 'fail', or 'unknown' from agent cis_audit / inventory / telemetry."""
    audit = agent.get("cis_audit") if isinstance(agent.get("cis_audit"), dict) else {}
    if check_id in audit and isinstance(audit[check_id], bool):
        return "pass" if audit[check_id] else "fail"
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    sec = inv.get("security") if isinstance(inv.get("security"), dict) else {}
    if check_id == "disk_encryption":
        bl = agent.get("bitlocker_active")
        if bl is None:
            bl = sec.get("disk_encryption")
        return "unknown" if bl is None else ("pass" if bool(bl) else "fail")
    if check_id == "firewall":
        fw = sec.get("firewall_enabled")
        return "unknown" if fw is None else ("pass" if bool(fw) else "fail")
    if check_id in sec and isinstance(sec[check_id], bool):
        return "pass" if sec[check_id] else "fail"
    return "unknown"


def evaluate_endpoint_cis(agent: dict[str, Any]) -> dict[str, Any]:
    kind = _os_kind(agent.get("os"))
    checks = []
    passed = failed = unknown = 0
    safe_fixable: list[str] = []
    for c in CIS_CHECKS:
        if kind not in c["os"]:
            continue
        st = _check_status(agent, c["id"])
        if st == "pass":
            passed += 1
        elif st == "fail":
            failed += 1
            if c["safe"]:
                safe_fixable.append(c["id"])
        else:
            unknown += 1
        checks.append({
            "id": c["id"],
            "cis": c["cis"],
            "title": c["title"],
            "status": st,
            "safe": c["safe"],
        })
    known = passed + failed
    score = round(passed * 100.0 / known, 1) if known else None
    grade = "" if score is None else ("A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 55 else "D")))
    return {
        "agent_id": str(agent.get("agent_id") or ""),
        "hostname": str(agent.get("hostname") or agent.get("agent_id") or ""),
        "os": kind,
        "online": bool(agent.get("online")),
        "score_pct": score,
        "nis2_grade": grade,
        "passed": passed,
        "failed": failed,
        "unknown": unknown,
        "safe_fixable": safe_fixable,
        "checks": checks,
    }


def evaluate_fleet_cis(data_dir: Path, scope: list[str] | None = None) -> dict[str, Any]:
    rows = [evaluate_endpoint_cis(a) for a in fleet_agents(data_dir, scope)]
    scored = [r["score_pct"] for r in rows if r["score_pct"] is not None]
    avg = round(sum(scored) / len(scored), 1) if scored else None
    grade = "" if avg is None else ("A" if avg >= 90 else ("B" if avg >= 75 else ("C" if avg >= 55 else "D")))
    return {
        "ok": True,
        "evaluated_at": now_iso(),
        "endpoint_count": len(rows),
        "fleet_score_pct": avg,
        "nis2_grade": grade,
        "total_safe_fixable": sum(len(r["safe_fixable"]) for r in rows),
        "endpoints": rows,
    }


def build_cis_audit_script(os_name: str) -> tuple[str, str]:
    kind = _os_kind(os_name)
    if kind == "windows":
        return "powershell", (
            "$fw=(Get-NetFirewallProfile | Where-Object {$_.Enabled -eq $false}).Count -eq 0;"
            "$smb=(Get-SmbServerConfiguration).EnableSMB1Protocol -eq $false;"
            "$nla=(Get-ItemProperty -Path 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -EA SilentlyContinue).UserAuthentication -eq 1;"
            "$uac=(Get-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System' -EA SilentlyContinue).EnableLUA -eq 1;"
            "$bl=(Get-BitLockerVolume -MountPoint $env:SystemDrive -EA SilentlyContinue).ProtectionStatus -eq 'On';"
            "@{firewall=$fw;smbv1_disabled=$smb;rdp_nla=$nla;uac_enabled=$uac;disk_encryption=$bl} | ConvertTo-Json -Compress"
        )
    if kind == "macos":
        return "bash", (
            "fw=$(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null | grep -qi enabled && echo true || echo false);"
            "fv=$(fdesetup status 2>/dev/null | grep -qi 'FileVault is On' && echo true || echo false);"
            "printf '{\"firewall\":%s,\"disk_encryption\":%s}\\n' \"$fw\" \"$fv\""
        )
    return "bash", (
        "fw=$( (ufw status 2>/dev/null | grep -qi 'Status: active' || firewall-cmd --state 2>/dev/null | grep -qi running) && echo true || echo false);"
        "ssh=$(grep -Eiq '^\\s*PermitRootLogin\\s+no' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null && echo true || echo false);"
        "ua=$(dpkg -s unattended-upgrades >/dev/null 2>&1 && echo true || echo false);"
        "printf '{\"firewall\":%s,\"ssh_root_login\":%s,\"unattended_upgrades\":%s}\\n' \"$fw\" \"$ssh\" \"$ua\""
    )


def run_cis_audit_on_agent(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    scope: list[str] | None = None,
    dispatch_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    ag = next((a for a in fleet_agents(data_dir, scope) if str(a.get("agent_id") or "") == agent_id), None)
    if not ag:
        return {"ok": False, "error": "Endpoint not found"}
    shell, script = build_cis_audit_script(ag.get("os"))
    if dispatch_fn is not None:
        res = dispatch_fn(agent_id, shell, script, "CIS Level 1 Benchmark Audit")
    else:
        from lannoc_rmm_agent import dispatch_signed_command
        res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name="CIS Level 1 Benchmark Audit", timeout_sec=60, actor=actor)
    append_audit(data_dir, "cis_benchmark_scan", actor=actor, agent_id=agent_id)
    return {"ok": bool((res or {}).get("ok", True)), "agent_id": agent_id, "command": res}


def fix_safe_cis_items(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    check_ids: list[str] | None = None,
    scope: list[str] | None = None,
    dispatch_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Dispatch ONLY safe CIS Level 1 remediations for failed checks on one endpoint."""
    ag = next((a for a in fleet_agents(data_dir, scope) if str(a.get("agent_id") or "") == agent_id), None)
    if not ag:
        return {"ok": False, "error": "Endpoint not found"}
    ev = evaluate_endpoint_cis(ag)
    kind = ev["os"]
    safe_ids = {c["id"] for c in CIS_CHECKS if c["safe"]}
    wanted = list(check_ids) if check_ids else list(ev["safe_fixable"])
    skipped_unsafe = [cid for cid in wanted if cid not in safe_ids]
    to_fix = [cid for cid in wanted if cid in safe_ids and (kind, cid) in _SAFE_FIX_SCRIPTS]
    if not to_fix:
        return {"ok": True, "agent_id": agent_id, "dispatched_checks": [], "skipped_unsafe": skipped_unsafe, "message": "No safe CIS items need remediation."}
    shell = "powershell" if kind == "windows" else "bash"
    script = "\n".join(_SAFE_FIX_SCRIPTS[(kind, cid)] for cid in to_fix)
    if dispatch_fn is not None:
        res = dispatch_fn(agent_id, shell, script, f"CIS Safe Fix ({', '.join(to_fix)})")
    else:
        from lannoc_rmm_agent import dispatch_signed_command
        res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name=f"CIS Safe Fix ({', '.join(to_fix)})", timeout_sec=180, actor=actor)
    append_audit(data_dir, "cis_safe_fix_dispatched", actor=actor, agent_id=agent_id, detail=", ".join(to_fix))
    return {
        "ok": bool((res or {}).get("ok", True)),
        "agent_id": agent_id,
        "dispatched_checks": to_fix,
        "skipped_unsafe": skipped_unsafe,
        "command": res,
    }


def _route_cis_get(req: Any) -> None:
    if allowed(req, "rmm_view"):
        req.send(200, evaluate_fleet_cis(req.data_dir, customer_scope(req)))


def _route_cis_scan(req: Any) -> None:
    body = req.body(allow_empty=False)
    aid = str(body.get("agent_id") or "").strip()
    if not allowed(req, "rmm_agent_admin", [aid]):
        return
    req.send_result(run_cis_audit_on_agent(req.data_dir, aid, actor=req.actor(), scope=customer_scope(req)))


def _route_cis_fix_safe(req: Any) -> None:
    body = req.body(allow_empty=False)
    aid = str(body.get("agent_id") or "").strip()
    if not allowed(req, "rmm_agent_admin", [aid]):
        return
    actor = confirmed_actor(req, body)
    if not actor:
        return
    cids = body.get("check_ids") if isinstance(body.get("check_ids"), list) else None
    req.send_result(fix_safe_cis_items(req.data_dir, aid, actor=actor, check_ids=cids, scope=customer_scope(req)))


ROUTES = [
    ("GET",  "/api/security/cis-benchmark",          _route_cis_get,      "audit"),
    ("POST", "/api/security/cis-benchmark/scan",     _route_cis_scan,     "audit"),
    ("POST", "/api/security/cis-benchmark/fix-safe", _route_cis_fix_safe, "audit"),
]
