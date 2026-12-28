"""CIS Level 1 Benchmark & NIS2 Hardening Score (/api/security/cis-benchmark*).

Seven of the controls of CIS Level 1. "Scan" sends a script to the endpoint; it reports what it found through the script
callback (report_cis in z9_rmm_alerts.py), and take_report() keeps it with the endpoint. "Fix all safe items" leaves out
what can lock people out: disk encryption, SSH sign-in, and the firewall of a Linux server.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from z9_common import append_audit, now_iso
from z9_msp_fleet_data import customer_scope, fleet_agents
from z9_rmm_endpoint_tools import allowed, confirmed_actor

CIS_CHECKS: list[dict[str, Any]] = [
    {"id": "firewall", "cis": "9.1", "title": "Host Firewall Enabled", "os": ("windows", "linux", "macos"), "safe": True},
    {"id": "smbv1_disabled", "cis": "18.4", "title": "SMBv1 Protocol Disabled", "os": ("windows",), "safe": True},
    {"id": "rdp_nla", "cis": "18.10", "title": "RDP Network Level Auth (NLA)", "os": ("windows",), "safe": True},
    {"id": "disk_encryption", "cis": "18.10.9", "title": "Disk Encryption (BitLocker / FileVault)", "os": ("windows", "macos"), "safe": True, "unsafe_on": ("macos",)},
    {"id": "uac_enabled", "cis": "2.3.17", "title": "User Account Control (UAC)", "os": ("windows",), "safe": True},
    {"id": "ssh_root_login", "cis": "5.2.8", "title": "SSH Root Login Disabled", "os": ("linux",), "safe": True},
    {"id": "unattended_upgrades", "cis": "1.9", "title": "Unattended Security Upgrades", "os": ("linux",), "safe": True},
]

_LINUX_FIREWALL_FIX = (
    "set -e\n"
    "SSH_PORTS=$(PATH=$PATH:/usr/sbin sshd -T 2>/dev/null | awk '/^port /{print $2}' | grep -E '^[0-9]+$' || true)\n"
    "[ -n \"$SSH_PORTS\" ] || SSH_PORTS=22\n"
    # A Z9 server on this computer must stay reachable: its page, its agents and its phones all come in from outside.
    "for pid in $(pgrep -f 'serve_map\\.py' || true); do\n"
    "  SSH_PORTS=\"$SSH_PORTS $(ss -Hltnp 2>/dev/null | grep \"pid=$pid,\" | awk '{print $4}' | sed 's/.*://' | sort -u | tr '\\n' ' ')\"\n"
    "done\n"
    "if command -v ufw >/dev/null 2>&1; then\n"
    "  ufw default allow outgoing >/dev/null 2>&1 || true\n"
    "  ufw default deny incoming >/dev/null 2>&1 || true\n"
    "  for p in $SSH_PORTS; do ufw allow \"${p}/tcp\" >/dev/null 2>&1 || exit 1; done\n"
    "  ufw --force enable || exit 1\n"
    "elif command -v firewall-cmd >/dev/null 2>&1; then\n"
    "  systemctl enable --now firewalld >/dev/null 2>&1 || true\n"
    "  firewall-cmd --permanent --add-service=ssh >/dev/null 2>&1 || true\n"
    "  for p in $SSH_PORTS; do [ \"$p\" = 22 ] || firewall-cmd --permanent --add-port=\"${p}/tcp\" >/dev/null 2>&1 || true; done\n"
    "  firewall-cmd --reload || exit 1\n"
    "else\n"
    "  echo 'No ufw or firewalld installed; skipping Linux firewall enable' >&2; exit 1\n"
    "fi"
)

_LINUX_SSH_ROOT_FIX = (
    "set -e\n"
    "ADMIN_FOUND=''\n"
    "for grp in sudo wheel; do\n"
    "  for u in $(getent group \"$grp\" 2>/dev/null | awk -F: '{gsub(/,/,\" \",$4); print $4}'); do\n"
    "    [ -n \"$u\" ] && [ \"$u\" != root ] && id -u \"$u\" >/dev/null 2>&1 && { ADMIN_FOUND=\"$u\"; break 2; }\n"
    "  done\n"
    "done\n"
    "if [ -z \"$ADMIN_FOUND\" ]; then\n"
    "  echo 'Refusing to disable root SSH login: no non-root sudo/wheel admin user found' >&2; exit 1\n"
    "fi\n"
    "if [ -d /etc/ssh/sshd_config.d ] && grep -qiE '^\\s*Include\\s+/etc/ssh/sshd_config\\.d/' /etc/ssh/sshd_config 2>/dev/null; then\n"
    # sshd keeps the first value it reads, and 50-cloud-init.conf often allows root: this file has to come before it.
    "  rm -f /etc/ssh/sshd_config.d/99-z9-cis-root.conf\n"
    "  printf 'PermitRootLogin no\\n' > /etc/ssh/sshd_config.d/00-z9-cis-root.conf\n"
    "  if ! PATH=$PATH:/usr/sbin sshd -t; then rm -f /etc/ssh/sshd_config.d/00-z9-cis-root.conf; exit 1; fi\n"
    "else\n"
    "  cp -a /etc/ssh/sshd_config /etc/ssh/sshd_config.z9bak\n"
    "  if grep -qiE '^\\s*#?\\s*PermitRootLogin\\b' /etc/ssh/sshd_config; then\n"
    "    sed -i -E 's/^\\s*#?\\s*PermitRootLogin\\b.*/PermitRootLogin no/I' /etc/ssh/sshd_config\n"
    "  else\n"
    "    printf '\\nPermitRootLogin no\\n' >> /etc/ssh/sshd_config\n"
    "  fi\n"
    "  if ! PATH=$PATH:/usr/sbin sshd -t; then mv -f /etc/ssh/sshd_config.z9bak /etc/ssh/sshd_config; exit 1; fi\n"
    "  rm -f /etc/ssh/sshd_config.z9bak\n"
    "fi\n"
    "systemctl reload sshd 2>/dev/null || systemctl reload ssh 2>/dev/null || service ssh reload 2>/dev/null || service sshd reload 2>/dev/null || true"
)

_WIN_BITLOCKER_FIX = (
    "$ErrorActionPreference = 'Stop'\n"
    "$vol = Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop\n"
    "if ($vol.ProtectionStatus -ne 'On') {\n"
    "  $tpm = Get-Tpm -ErrorAction Stop\n"
    "  if (-not $tpm.TpmPresent -or -not $tpm.TpmReady) { throw 'TPM is not present or not ready; skipping BitLocker to prevent lockout' }\n"
    "  $kp = ($vol.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1)\n"
    "  if (-not $kp) {\n"
    "    Add-BitLockerKeyProtector -MountPoint $env:SystemDrive -RecoveryPasswordProtector -ErrorAction Stop | Out-Null\n"
    "    $vol = Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop\n"
    "    $kp = ($vol.KeyProtector | Where-Object { $_.KeyProtectorType -eq 'RecoveryPassword' } | Select-Object -First 1)\n"
    "  }\n"
    "  if (-not $kp -or -not $kp.RecoveryPassword) { throw 'Failed to generate BitLocker recovery password; aborting before encryption' }\n"
    "  if (-not $script:_lmCfg) { throw 'The agent settings cannot be read, so the recovery key cannot be saved in Z9; aborting before encryption' }\n"
    "  Invoke-RmmCallback @{ action='report_inventory'; encryption=@{ status='escrow_pending'; method='BitLocker'; recovery_key=[string]$kp.RecoveryPassword } }\n"
    "  Enable-BitLocker -MountPoint $env:SystemDrive -EncryptionMethod XtsAes256 -UsedSpaceOnly -TpmProtector -SkipHardwareTest -ErrorAction Stop | Out-Null\n"
    "}"
)

_SAFE_FIX_SCRIPTS: dict[tuple[str, str], str] = {
    ("windows", "firewall"): "Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True -ErrorAction Stop",
    ("windows", "smbv1_disabled"): "Set-SmbServerConfiguration -EnableSMB1Protocol $false -Force -ErrorAction Stop",
    ("windows", "rdp_nla"): "Set-ItemProperty -Path 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -Name UserAuthentication -Value 1 -ErrorAction Stop",
    ("windows", "uac_enabled"): "Set-ItemProperty -Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System' -Name EnableLUA -Value 1 -ErrorAction Stop",
    ("windows", "disk_encryption"): _WIN_BITLOCKER_FIX,
    ("linux", "firewall"): _LINUX_FIREWALL_FIX,
    ("linux", "ssh_root_login"): _LINUX_SSH_ROOT_FIX,
    ("linux", "unattended_upgrades"): "DEBIAN_FRONTEND=noninteractive apt-get install -y unattended-upgrades && dpkg-reconfigure -fnoninteractive unattended-upgrades || exit 1",
    ("macos", "firewall"): "/usr/libexec/ApplicationFirewall/socketfilterfw --setglobalstate on || exit 1",
}


def _safe(check: dict[str, Any], kind: str) -> bool:
    """Whether the fix can be sent without a person at the computer. Turning on ufw closes SSH unless a rule allows it."""
    return bool(check["safe"]) and kind not in check.get("unsafe_on", ())


def take_report(agent: dict[str, Any], body: dict[str, Any]) -> None:
    """Keeps what the check on the endpoint found: true, false, or nothing for what it could not tell."""
    found = body.get("checks") if isinstance(body.get("checks"), dict) else {}
    agent["cis_audit"] = {c["id"]: found[c["id"]] for c in CIS_CHECKS if isinstance(found.get(c["id"]), bool)}
    agent["cis_scanned_at"] = now_iso()


def _os_kind(raw: Any) -> str:
    from z9_rmm_agent import os_kind
    return os_kind(raw) or "linux"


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
            if _safe(c, kind):
                safe_fixable.append(c["id"])
        else:
            unknown += 1
        checks.append({
            "id": c["id"],
            "cis": c["cis"],
            "title": c["title"],
            "status": st,
            "safe": _safe(c, kind),
        })
    known = passed + failed
    score = round(passed * 100.0 / known, 1) if known else None
    grade = "" if score is None else ("A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 55 else "D")))
    return {
        "agent_id": str(agent.get("agent_id") or ""),
        "hostname": str(agent.get("hostname") or agent.get("agent_id") or ""),
        "os": kind,
        "online": bool(agent.get("online")),
        "scanned_at": str(agent.get("cis_scanned_at") or ""),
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
            "$c = @{}\n"
            "try { $c.firewall = @(Get-NetFirewallProfile -ErrorAction Stop | Where-Object { -not $_.Enabled }).Count -eq 0 } catch {}\n"
            "try { $c.smbv1_disabled = -not (Get-SmbServerConfiguration -ErrorAction Stop).EnableSMB1Protocol } catch {}\n"
            "try { $c.rdp_nla = (Get-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server\\WinStations\\RDP-Tcp' -ErrorAction Stop).UserAuthentication -eq 1 } catch {}\n"
            "try { $c.uac_enabled = (Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System' -ErrorAction Stop).EnableLUA -eq 1 } catch {}\n"
            "try { $c.disk_encryption = [string](Get-BitLockerVolume -MountPoint $env:SystemDrive -ErrorAction Stop).ProtectionStatus -eq 'On' } catch {}\n"
            "Invoke-RmmCallback @{ action='report_cis'; checks=$c }\n"
            "$c | ConvertTo-Json -Compress\n"
        )
    if kind == "macos":
        checks = (
            "has firewall sh -c '/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate | grep -qi enabled'\n"
            "has disk_encryption sh -c 'fdesetup status | grep -qi \"FileVault is On\"'\n"
        )
    else:
        checks = (
            "if command -v ufw >/dev/null; then has firewall sh -c 'ufw status | grep -qi \"Status: active\"'\n"
            "elif command -v firewall-cmd >/dev/null; then has firewall firewall-cmd --state; fi\n"
            "if command -v sshd >/dev/null || [ -x /usr/sbin/sshd ]; then has ssh_root_login sh -c 'PATH=$PATH:/usr/sbin sshd -T | grep -qi \"^permitrootlogin no\"'; fi\n"
            "if command -v dpkg-query >/dev/null; then has unattended_upgrades sh -c 'dpkg-query -W -f=\"\\${Status}\" unattended-upgrades | grep -q \"ok installed\"'; fi\n"
        )
    return "bash", (
        "OUT=''\n"
        "has() { local id=$1; shift; if \"$@\" >/dev/null 2>&1; then OUT=\"$OUT,\\\"$id\\\":true\"; else OUT=\"$OUT,\\\"$id\\\":false\"; fi; }\n"
        + checks +
        "echo \"{${OUT#,}}\"\n"
        "_lannoc_cb \"{\\\"action\\\":\\\"report_cis\\\",\\\"checks\\\":{${OUT#,}}}\"\n"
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
        return {"ok": False, "error_key": "commonErrGone", "error": "Endpoint not found"}
    shell, script = build_cis_audit_script(ag.get("os"))
    if dispatch_fn is not None:
        res = dispatch_fn(agent_id, shell, script, "CIS Level 1 Benchmark Audit")
    else:
        from z9_rmm_agent import dispatch_signed_command
        res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name="CIS Level 1 Benchmark Audit", timeout_sec=60, actor=actor)
    append_audit(data_dir, "cis_benchmark_scan", actor=actor, agent_id=agent_id)
    return {**(res or {}), "ok": bool((res or {}).get("ok")), "agent_id": agent_id}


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
        return {"ok": False, "error_key": "commonErrGone", "error": "Endpoint not found"}
    ev = evaluate_endpoint_cis(ag)
    kind = ev["os"]
    safe_ids = {c["id"] for c in CIS_CHECKS if _safe(c, ev["os"])}
    wanted = list(check_ids) if check_ids else list(ev["safe_fixable"])
    skipped_unsafe = [cid for cid in wanted if cid not in safe_ids]
    to_fix = [cid for cid in wanted if cid in safe_ids and (kind, cid) in _SAFE_FIX_SCRIPTS]
    if not to_fix:
        return {"ok": True, "agent_id": agent_id, "dispatched_checks": [], "skipped_unsafe": skipped_unsafe, "message": "No safe CIS items need remediation."}
    shell = "powershell" if kind == "windows" else "bash"
    # The check runs again right after, so that the card shows what the fix has done.
    script = "\n".join(_SAFE_FIX_SCRIPTS[(kind, cid)] for cid in to_fix) + "\n" + build_cis_audit_script(kind)[1]
    if dispatch_fn is not None:
        res = dispatch_fn(agent_id, shell, script, f"CIS Safe Fix ({', '.join(to_fix)})")
    else:
        from z9_rmm_agent import dispatch_signed_command
        res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name=f"CIS Safe Fix ({', '.join(to_fix)})", timeout_sec=180, actor=actor)
    append_audit(data_dir, "cis_safe_fix_dispatched", actor=actor, agent_id=agent_id, detail=", ".join(to_fix))
    return {**(res or {}), "ok": bool((res or {}).get("ok")), "agent_id": agent_id, "dispatched_checks": to_fix, "skipped_unsafe": skipped_unsafe}


def _route_cis_get(req: Any) -> None:
    if allowed(req, "rmm_view"):
        req.send(200, evaluate_fleet_cis(req.data_dir, customer_scope(req)))


def _route_cis_scan(req: Any) -> None:
    body = req.body(allow_empty=False)
    aid = str(body.get("agent_id") or "").strip()
    if not allowed(req, "rmm_agent_admin", [aid]):
        return
    if actor := confirmed_actor(req, body):  # it runs a script there
        req.send_result(run_cis_audit_on_agent(req.data_dir, aid, actor=actor, scope=customer_scope(req)))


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
