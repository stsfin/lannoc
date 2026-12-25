"""Z9 Control Center — Phase 29 Automation Blocks, ComStore, Compliance Audit & Scaling (29.1, 29.6, 29.7, 29.8).

Zero-dependency Python 3.12 stdlib module providing:
- 29.1 Visual Drag-and-Drop Endpoint Automation Blocks (No-Code Flow Builder Upgrade)
- 29.6 Built-In ComStore & Policy-Driven Third-Party Software Catalog
- 29.7 Immutable Hash-Chained Compliance Audit Log (NIS2/ISO 27001), Optional RD Recording & On-Call PWA
- 29.8 Lazy-Loaded Frontend Bundles Plan & Optional PostgreSQL Horizontal Scalability + Probe Relays
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json as _save_json

_LOCK = threading.RLock()


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


# ─────────────────────────────────────────────────────────────────────────────
# 29.1 No-Code Endpoint Automation Blocks for Visual Flow Builder
# ─────────────────────────────────────────────────────────────────────────────

ENDPOINT_FLOW_BLOCKS: list[dict[str, Any]] = [
    {
        "type": "rmm_check_disk",
        "category": "endpoint_automation",
        "icon": "hard-drive",
        "label": "Check Disk Free %",
        "description": "Checks endpoint free disk space and routes to OK or FAIL if below threshold.",
        "default_cfg": {"agentId": "", "drive": "C:", "min_free_pct": 15},
        "ps_template": "$d=Get-PSDrive -Name '{drive_letter}' -EA SilentlyContinue; $pct=[math]::Round(($d.Free/($d.Used+$d.Free))*100,1); Write-Output \"FREE_PCT=$pct\"; if($pct -lt {min_free_pct}){{exit 1}}",
        "sh_template": "PCT=$(df -P / | awk 'NR==2{{gsub(/%/,\"\",$5); print 100-$5}}'); echo \"FREE_PCT=$PCT\"; [ \"$PCT\" -ge {min_free_pct} ]",
    },
    {
        "type": "rmm_clear_temp",
        "category": "endpoint_automation",
        "icon": "trash",
        "label": "Clear Temp & Cache",
        "description": "Deletes files older than the given days from the system temp folders.",
        "default_cfg": {"agentId": "", "older_than_days": 7},
        "ps_template": "$lim=(Get-Date).AddDays(-{older_than_days}); Get-ChildItem $env:TEMP,'C:\\Windows\\Temp' -Recurse -Force -EA SilentlyContinue | Where-Object {{!$_.PSIsContainer -and $_.LastWriteTime -lt $lim}} | Remove-Item -Force -EA SilentlyContinue; Write-Output 'TEMP_CLEARED'",
        "sh_template": "find /tmp/ -type f -mtime +{older_than_days} -delete 2>/dev/null; echo 'TEMP_CLEARED'",
    },
    {
        "type": "rmm_restart_service",
        "category": "endpoint_automation",
        "icon": "refresh-cw",
        "label": "Restart OS Service",
        "description": "Restarts a Windows Service or Linux systemd unit and verifies it is active.",
        "default_cfg": {"agentId": "", "service_name": "Spooler", "wait_seconds": 5},
        "ps_template": "Restart-Service -Name '{service_name}' -Force -EA Stop; Start-Sleep -Seconds {wait_seconds}; $s=(Get-Service -Name '{service_name}').Status; Write-Output \"SERVICE_STATUS=$s\"; if($s -ne 'Running'){{exit 1}}",
        "sh_template": "systemctl restart '{service_name}' && sleep {wait_seconds} && systemctl is-active --quiet '{service_name}' && echo 'SERVICE_STATUS=Running'",
    },
    {
        "type": "rmm_branch",
        "category": "endpoint_automation",
        "icon": "git-branch",
        "label": "Endpoint Branch (IF/ELSE)",
        "description": "Branches remediation flow based on previous step exit code, free disk %, or stdout match.",
        "default_cfg": {"field": "exit_code", "op": "==", "value": "0"},
    },
    {
        "type": "rmm_open_ticket",
        "category": "endpoint_automation",
        "icon": "ticket",
        "label": "Open Remediation Ticket",
        "description": "Opens a PSA ticket automatically if automated remediation fails or needs technician follow-up.",
        "default_cfg": {"subject": "Auto-Remediation Escalation", "priority": "high"},
    },
]


def get_endpoint_flow_blocks() -> list[dict[str, Any]]:
    return json.loads(json.dumps(ENDPOINT_FLOW_BLOCKS))


def compile_endpoint_block_script(block_type: str, cfg: dict[str, Any], target_os: str = "windows") -> dict[str, Any]:
    blk = next((b for b in ENDPOINT_FLOW_BLOCKS if b["type"] == block_type), None)
    if not blk:
        raise ValueError(f"Unknown endpoint block: {block_type}")
    merged = dict(blk.get("default_cfg") or {})
    merged.update(cfg or {})
    merged["drive_letter"] = str(merged.get("drive") or "C:").rstrip(":\\/")[:1] or "C"
    merged["min_free_pct"] = max(1, min(95, int(merged.get("min_free_pct") or 15)))
    merged["older_than_days"] = max(0, min(365, int(merged.get("older_than_days") or 7)))
    merged["wait_seconds"] = max(1, min(60, int(merged.get("wait_seconds") or 5)))
    svc = str(merged.get("service_name") or "Spooler").replace("'", "").replace(";", "").replace("&", "")[:80]
    merged["service_name"] = svc

    is_win = str(target_os or "windows").lower().startswith("win")
    tpl = blk.get("ps_template") if is_win else blk.get("sh_template")
    script = tpl.format(**merged) if tpl else ""
    return {
        "type": block_type,
        "os": "windows" if is_win else "linux",
        "shell": "powershell" if is_win else "bash",
        "script": script,
        "cfg": merged,
    }


def simulate_endpoint_chain(blocks: list[dict[str, Any]], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dry-run a chain of no-code endpoint automation blocks against synthetic telemetry."""
    ctx = dict(context or {"disk_free_pct": 10.0, "service_running": True, "exit_code": 0})
    trace: list[dict[str, Any]] = []
    ticket_opened = False
    for step in (blocks or []):
        btype = str(step.get("type") or "")
        cfg = step.get("cfg") or {}
        if btype == "rmm_check_disk":
            thr = float(cfg.get("min_free_pct") or 15)
            free = float(ctx.get("disk_free_pct") or 0)
            ok = free >= thr
            ctx["exit_code"] = 0 if ok else 1
            trace.append({"type": btype, "ok": ok, "detail": f"free={free}% threshold={thr}%"})
        elif btype == "rmm_clear_temp":
            ctx["disk_free_pct"] = min(100.0, float(ctx.get("disk_free_pct") or 0) + 12.0)
            ctx["exit_code"] = 0
            trace.append({"type": btype, "ok": True, "detail": f"freed_space -> free={ctx['disk_free_pct']:.1f}%"})
        elif btype == "rmm_restart_service":
            ctx["service_running"] = True
            ctx["exit_code"] = 0
            trace.append({"type": btype, "ok": True, "detail": f"restarted {cfg.get('service_name', 'Spooler')}"})
        elif btype == "rmm_branch":
            field = str(cfg.get("field") or "exit_code")
            op = str(cfg.get("op") or "==")
            want = str(cfg.get("value") or "0")
            actual = str(ctx.get(field, ""))
            ok = (actual == want) if op == "==" else (actual != want)
            trace.append({"type": btype, "ok": ok, "detail": f"{field}({actual}) {op} {want}"})
        elif btype == "rmm_open_ticket":
            ticket_opened = True
            trace.append({"type": btype, "ok": True, "detail": f"ticket: {cfg.get('subject', 'Escalation')}"})
        else:
            trace.append({"type": btype, "ok": False, "detail": "unknown_block"})
    return {"ok": True, "steps": len(trace), "trace": trace, "ticket_opened": ticket_opened, "final_context": ctx}


# ─────────────────────────────────────────────────────────────────────────────
# 29.6 Built-In ComStore & Policy-Driven Third-Party Software Catalog
# ─────────────────────────────────────────────────────────────────────────────

COMSTORE_CATALOG: list[dict[str, Any]] = [
    {"id": "app-7zip", "kind": "app", "name": "7-Zip", "version": "latest", "os": ["windows", "linux"], "winget": "7zip.7zip", "apt": "p7zip-full", "brew": "sevenzip", "category": "Utilities", "verified": True},
    {"id": "app-chrome", "kind": "app", "name": "Google Chrome Enterprise", "listed_as": ["Google Chrome"], "version": "latest", "os": ["windows", "macos"], "winget": "Google.Chrome", "brew": "google-chrome", "category": "Browsers", "verified": True},
    {"id": "app-firefox-esr", "kind": "app", "name": "Mozilla Firefox ESR", "version": "latest", "os": ["windows", "macos", "linux"], "winget": "Mozilla.Firefox.ESR", "apt": "firefox-esr", "brew": "firefox@esr", "category": "Browsers", "verified": True},
    {"id": "app-notepadpp", "kind": "app", "name": "Notepad++", "version": "latest", "os": ["windows"], "winget": "Notepad++.Notepad++", "category": "Utilities", "verified": True},
    {"id": "app-vlc", "kind": "app", "name": "VLC Media Player", "version": "latest", "os": ["windows", "macos", "linux"], "winget": "VideoLAN.VLC", "apt": "vlc", "brew": "vlc", "category": "Media", "verified": True},
    {"id": "app-adobe-reader", "kind": "app", "name": "Adobe Acrobat Reader DC", "listed_as": ["Adobe Acrobat Reader", "Adobe Acrobat (64-bit)"], "version": "latest", "os": ["windows", "macos"], "winget": "Adobe.Acrobat.Reader.64-bit", "brew": "adobe-acrobat-reader", "category": "Productivity", "verified": True},
    {"id": "app-tailscale", "kind": "app", "name": "Tailscale VPN", "listed_as": ["Tailscale"], "version": "latest", "os": ["windows", "macos"], "winget": "tailscale.tailscale", "brew": "tailscale", "category": "Networking", "verified": True},
    {"id": "app-git", "kind": "app", "name": "Git", "version": "latest", "os": ["windows", "macos", "linux"], "winget": "Git.Git", "apt": "git", "brew": "git", "category": "Developer", "verified": True},
    {"id": "cmp-disk-clean", "kind": "component", "name": "Disk Cleanup & WinSxS Trim", "version": "2.1", "os": ["windows"], "category": "Maintenance", "verified": True, "script": "Dism.exe /online /Cleanup-Image /StartComponentCleanup; Write-Output 'CLEAN_OK'"},
    {"id": "cmp-dns-reset", "kind": "component", "name": "Flush DNS Cache", "version": "1.4", "os": ["windows", "macos", "linux"], "category": "Networking", "verified": True, "script": {
        "windows": "ipconfig /flushdns",
        "macos": "dscacheutil -flushcache; killall -HUP mDNSResponder; echo 'DNS_FLUSHED'",
        "linux": "resolvectl flush-caches 2>/dev/null || systemd-resolve --flush-caches 2>/dev/null || { echo 'No DNS cache service (systemd-resolved) on this system' >&2; exit 1; }; echo 'DNS_FLUSHED'",
    }},
    {"id": "cmp-spooler-heal", "kind": "component", "name": "Print Spooler Auto-Heal", "version": "1.2", "os": ["windows"], "category": "Remediation", "verified": True, "script": "Stop-Service Spooler -Force; Remove-Item C:\\Windows\\System32\\spool\\PRINTERS\\* -Force -EA SilentlyContinue; Start-Service Spooler"},
    {"id": "mon-pending-reboot", "kind": "monitor", "name": "Pending Reboot Detector", "version": "1.5", "os": ["windows", "linux"], "category": "Monitoring", "verified": True, "script": {
        "windows": "if ((Test-Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component Based Servicing\\RebootPending') -or (Test-Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired')) { 'REBOOT_PENDING' } else { 'NO_REBOOT_PENDING' }",
        "linux": "if [ -f /var/run/reboot-required ] || { command -v needs-restarting >/dev/null 2>&1 && ! needs-restarting -r >/dev/null 2>&1; }; then echo REBOOT_PENDING; else echo NO_REBOOT_PENDING; fi",
    }},
]


def get_comstore_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load_json(Path(data_dir) / "comstore_v29.json", {"policies": [], "deployments": []})
        return {
            "catalog": COMSTORE_CATALOG,
            "policies": st.get("policies", []),
            "deployments": st.get("deployments", [])[:100],
        }


def upsert_comstore_policy(data_dir: Path, pol: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        p = Path(data_dir) / "comstore_v29.json"
        st = _load_json(p, {"policies": [], "deployments": []})
        pid = str(pol.get("id") or "").strip() or f"csp-{uuid.uuid4().hex[:8]}"
        folder_id = str(pol.get("policy_folder_id") or "root").strip()
        app_ids = sorted({str(x).strip() for x in (pol.get("app_ids") or []) if str(x).strip()})
        valid_ids = {c["id"] for c in COMSTORE_CATALOG}
        app_ids = [a for a in app_ids if a in valid_ids]
        entry = {
            "id": pid,
            "name": str(pol.get("name") or f"Software Policy ({folder_id})")[:120],
            "policy_folder_id": folder_id,
            "app_ids": app_ids,
            "auto_install": bool(pol.get("auto_install", True)),
            "auto_update": bool(pol.get("auto_update", True)),
            # Policies from before v5.34 were only a list. They start to install when somebody saves them again with this on.
            "scheduled": pol.get("scheduled") is True,
            "updated_at": int(time.time()),
        }
        st["policies"] = [x for x in st.get("policies", []) if x.get("id") != pid] + [entry]
        _save_json(p, st)
        return entry


# -1978335189: no newer version; -1978335135: already installed. Neither is a failure.
_WINGET_EXIT_PS = "if ($LASTEXITCODE -in -1978335189, -1978335135) { exit 0 }\nexit $LASTEXITCODE"


def build_comstore_install_script(item: dict[str, Any], target_os: str = "windows") -> tuple[str, str]:
    """(shell, script) that installs a ComStore app or runs a component/monitor; ValueError if it does not fit the OS."""
    from lannoc_rmm_agent import WINGET_RESOLVE_PS, brew_as_owner_sh, os_kind
    kind = os_kind(target_os) or "windows"
    if kind not in (item.get("os") or []):
        raise ValueError(f"{item.get('name')} is not available for {kind}")
    shell = "powershell" if kind == "windows" else "bash"
    if str(item.get("kind") or "app").lower() in ("component", "monitor"):
        scr = item.get("script") or ""
        scr = str(scr.get(kind) or "") if isinstance(scr, dict) else str(scr)
        if not scr.strip():
            raise ValueError(f"ComStore item {item.get('id')} has no script for {kind}")
        return shell, scr.strip()

    field, manager = {"windows": ("winget", "winget"), "macos": ("brew", "Homebrew"), "linux": ("apt", "apt")}[kind]
    pkg = str(item.get(field) or "").replace("'", "").replace(";", "").replace("&", "").strip()
    if not pkg:
        raise ValueError(f"{item.get('name')} has no {manager} package ID")
    if kind == "windows":
        return shell, (
            f"{WINGET_RESOLVE_PS}\n"
            "if (-not $wg) { [Console]::Error.WriteLine('winget is not available on this endpoint'); exit 1 }\n"
            f"& $wg install --id '{pkg}' --exact --silent --accept-package-agreements --accept-source-agreements\n"
            f"{_WINGET_EXIT_PS}"
        )
    if kind == "macos":
        return shell, brew_as_owner_sh(f"install '{pkg}'")
    return shell, (
        "command -v apt-get >/dev/null 2>&1 || { echo 'apt is not available on this endpoint' >&2; exit 1; }\n"
        f"export DEBIAN_FRONTEND=noninteractive\napt-get update -qq\napt-get install -y '{pkg}'"
    )


def build_comstore_upgrade_script(item: dict[str, Any], target_os: str = "windows") -> tuple[str, str]:
    """(shell, script) that upgrades an already-installed ComStore app on target_os."""
    from lannoc_rmm_agent import WINGET_RESOLVE_PS, brew_as_owner_sh, os_kind
    kind = os_kind(target_os) or "windows"
    if kind not in (item.get("os") or []):
        raise ValueError(f"{item.get('name')} is not available for {kind}")
    if str(item.get("kind") or "app").lower() != "app":
        return build_comstore_install_script(item, kind)
    shell = "powershell" if kind == "windows" else "bash"
    field, manager = {"windows": ("winget", "winget"), "macos": ("brew", "Homebrew"), "linux": ("apt", "apt")}[kind]
    pkg = str(item.get(field) or "").replace("'", "").replace(";", "").replace("&", "").strip()
    if not pkg:
        raise ValueError(f"{item.get('name')} has no {manager} package ID")
    if kind == "windows":
        return shell, (
            f"{WINGET_RESOLVE_PS}\n"
            "if (-not $wg) { [Console]::Error.WriteLine('winget is not available on this endpoint'); exit 1 }\n"
            f"& $wg upgrade --id '{pkg}' --exact --silent --accept-package-agreements --accept-source-agreements\n"
            f"{_WINGET_EXIT_PS}"
        )
    if kind == "macos":
        return shell, brew_as_owner_sh(f"upgrade '{pkg}'")
    return shell, (
        "command -v apt-get >/dev/null 2>&1 || { echo 'apt is not available on this endpoint' >&2; exit 1; }\n"
        f"export DEBIAN_FRONTEND=noninteractive\napt-get update -qq\napt-get install --only-upgrade -y '{pkg}'"
    )


def _agent_has_item(agent: dict[str, Any], item: dict[str, Any]) -> bool | None:
    """Whether the software list of the endpoint has this app; None while the endpoint has sent no list."""
    inv = agent.get("inventory") if isinstance(agent.get("inventory"), dict) else {}
    if not isinstance(inv.get("software"), list):
        return None
    names = [str(n or "").strip().lower() for n in (*(item.get(k) for k in ("name", "winget", "apt", "brew")), *item.get("listed_as", []))]
    # "Git" is "Git" and "Git 2.45 (x64)", not "GitHub Desktop" or "Git LFS".
    fits = re.compile("(?:" + "|".join(re.escape(n) for n in names if n) + r")(?:\s+(?:v?\d|\(|x64|x86).*)?")
    return any(fits.fullmatch(str(app.get("name") if isinstance(app, dict) else app or "").strip().lower()) for app in inv["software"])


_LAST_POLICY_ENFORCE_TS = 0.0
_POLICY_REPEAT_SEC = 7 * 86400


def enforce_comstore_policies(
    data_dir: Path,
    actor: str = "comstore-policy",
    dispatch_fn: Any = None,
    agents_lookup_fn: Any = None,
    policy_id: str = "",
    scheduled: bool = False,
) -> dict[str, Any]:
    """Installs and upgrades what the software policies ask for on the endpoints of their Policy Folder. scheduled: only the
    policies that ask for it, and the same app on the same endpoint at most once a week, whether it worked or not."""
    import lannoc_policies as _pol
    if agents_lookup_fn is None:
        from lannoc_rmm_agent import dispatch_signed_command, list_rmm_agents
        from lannoc_rmm_app_catalog import INSTALL_TIMEOUT_SEC
        agents_list = list_rmm_agents(data_dir).get("agents") or []
    else:
        agents_list = list(agents_lookup_fn() or [])
        dispatch_signed_command = None

    def _do_dispatch(aid: str, shell: str, script: str, label: str) -> dict[str, Any]:
        if dispatch_fn is not None:
            return dispatch_fn(aid, shell, script, label)
        return dispatch_signed_command(data_dir, aid, script, shell=shell, script_name=label, timeout_sec=INSTALL_TIMEOUT_SEC, actor=actor)

    catalog_by_id = {c["id"]: c for c in COMSTORE_CATALOG}
    dispatched: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    p = Path(data_dir) / "comstore_v29.json"
    with _LOCK:
        st = _load_json(p, {"policies": [], "deployments": []})
    policies = [x for x in (st.get("policies") or []) if isinstance(x, dict) and (x.get("id") == policy_id if policy_id else not scheduled or x.get("scheduled") is True)]
    now = int(time.time())
    sent = {k: v for k, v in (st.get("policy_sent") or {}).items() if now - int(v or 0) < _POLICY_REPEAT_SEC}
    counts: dict[str, int] = {}
    for pol in policies:
        pid, pfid = str(pol.get("id") or ""), str(pol.get("policy_folder_id") or "root").strip()
        counts[pid] = 0
        for ag in agents_list:
            if not isinstance(ag, dict) or ag.get("revoked") or not ag.get("online") or not (ag.get("capabilities") or {}).get("remote_exec"):
                continue
            aid = str(ag.get("agent_id") or "")
            if not aid:
                continue
            if pfid != "root":
                eff = _pol.get_effective_policy_for_agent(Path(data_dir), aid, str(ag.get("customer_id") or ""))
                chain_ids = [str(c.get("id") or "") for c in (eff.get("chain") or []) if isinstance(c, dict)]
                if eff.get("folder_id") != pfid and pfid not in chain_ids:
                    continue
            for app_id in (pol.get("app_ids") or []):
                item = catalog_by_id.get(app_id)
                if not item:
                    continue
                row = {"policy_id": pid, "agent_id": aid, "item_id": app_id}
                installed = _agent_has_item(ag, item)
                key = f"{aid}|{app_id}"
                why = ("software_unknown" if installed is None else "already_installed" if installed and not pol.get("auto_update", True)
                       else "auto_install_off" if not installed and not pol.get("auto_install", True)
                       else "sent_lately" if scheduled and key in sent else "")
                if why:
                    skipped.append({**row, "reason": why})
                    continue
                action = "upgrade" if installed else "install"
                build = build_comstore_upgrade_script if installed else build_comstore_install_script
                try:
                    shell, script = build(item, str(ag.get("os") or "windows"))
                except ValueError as exc:
                    skipped.append({**row, "reason": str(exc)})
                    continue
                try:
                    ok = bool((_do_dispatch(aid, shell, script, f"ComStore Policy ({action}): {item.get('name')}") or {}).get("ok"))
                except Exception as exc:  # the others still get theirs, and what was sent is remembered
                    skipped.append({**row, "reason": str(exc)})
                    continue
                dispatched.append({**row, "action": action, "ok": ok})
                if ok:
                    sent[key] = now
                    counts[pid] += 1
    with _LOCK:  # not held while the commands go out; what was saved meanwhile stays
        st = _load_json(p, {"policies": [], "deployments": []})
        for pol in st.get("policies") or []:
            if pol.get("id") in counts:
                pol["last_enforced_at"], pol["last_dispatched_count"] = now, counts[pol["id"]]
        st["policy_sent"] = sent
        _save_json(p, st)
    return {
        "ok": True,
        "evaluated_policies": len(policies),
        "dispatched": dispatched,
        "skipped": skipped,
    }


def maybe_enforce_comstore_policies(data_dir: Path) -> bool:
    """Every 6 hours, the policies with "scheduled" on."""
    global _LAST_POLICY_ENFORCE_TS
    now = time.time()
    if (now - _LAST_POLICY_ENFORCE_TS) < 21600:
        return False
    _LAST_POLICY_ENFORCE_TS = now
    res = enforce_comstore_policies(data_dir, actor="comstore-schedule", scheduled=True)
    return bool(res.get("ok"))


def record_comstore_deployment(
    data_dir: Path,
    item_id: str,
    target_agents: list[str],
    actor: str = "admin",
    dispatch_fn: Any = None,
    agents_lookup_fn: Any = None,
) -> dict[str, Any]:
    """Sends a ComStore item to the chosen endpoints and keeps a record of it."""
    from lannoc_rmm_app_catalog import INSTALL_TIMEOUT_SEC
    item = next((c for c in COMSTORE_CATALOG if c["id"] == item_id), None)
    if not item:
        raise ValueError(f"Unknown ComStore item: {item_id}")
    targets = [str(a).strip() for a in (target_agents or []) if str(a).strip()]
    if agents_lookup_fn is None:
        from lannoc_rmm_agent import list_rmm_agents
        agents_list = list_rmm_agents(data_dir).get("agents") or []
    else:
        agents_list = list(agents_lookup_fn() or [])
    agent_map = {str(a.get("agent_id") or ""): a for a in agents_list if isinstance(a, dict)}
    if dispatch_fn is None:
        from lannoc_rmm_agent import dispatch_signed_command
        dispatch_fn = dispatch_signed_command

    command_ids: dict[str, str] = {}
    errors: dict[str, str] = {}
    for aid in targets:
        ag = agent_map.get(aid)
        if not ag or ag.get("revoked"):
            errors[aid] = "Unknown or removed endpoint"
            continue
        try:
            shell, script = build_comstore_install_script(item, str(ag.get("os") or "windows"))
            res = dispatch_fn(data_dir, aid, script, shell=shell, script_name=f"[ComStore] {item['name']}",
                              timeout_sec=INSTALL_TIMEOUT_SEC, actor=actor)
            if res.get("ok"):
                cmd = res.get("command") if isinstance(res.get("command"), dict) else {}
                cid = str(cmd.get("cmd_id") or res.get("cmd_id") or "")
                if cid:
                    command_ids[aid] = cid
            else:
                errors[aid] = str(res.get("error") or "dispatch_failed")
        except Exception as exc:
            errors[aid] = str(exc)

    rec = {
        "id": f"dep-{uuid.uuid4().hex[:8]}",
        "item_id": item_id,
        "item_name": item["name"],
        "kind": item["kind"],
        "targets": targets,
        "command_ids": command_ids,
        "dispatched_count": len(command_ids),
        "errors": errors,
        "actor": actor,
        "status": "dispatched" if command_ids else "failed",
        "ts": int(time.time()),
    }
    with _LOCK:  # not held while the commands go out
        p = Path(data_dir) / "comstore_v29.json"
        st = _load_json(p, {"policies": [], "deployments": []})
        st["deployments"] = ([rec] + st.get("deployments", []))[:200]
        _save_json(p, st)
    return rec


# ─────────────────────────────────────────────────────────────────────────────
# 29.7 Immutable Hash-Chained Compliance Audit Log, RD Recording & On-Call PWA
# ─────────────────────────────────────────────────────────────────────────────

def _audit_chain_path(data_dir: Path) -> Path:
    return Path(data_dir) / "compliance_audit_chain.jsonl"


def _chain_lines(p: Path) -> list[str]:
    """The lines of the log. Only a line feed ends one: splitlines() also cuts at characters that a name may hold."""
    return [ln for ln in p.read_text(encoding="utf-8", errors="replace").split("\n") if ln.strip()] if p.exists() else []


def append_compliance_audit(
    data_dir: Path,
    actor: str,
    action: str,
    target: str = "",
    framework: str = "NIS2/ISO27001",
    outcome: str = "ok",
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a tamper-evident SHA-256 hash-chained audit record."""
    with _LOCK:
        p = _audit_chain_path(data_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        prev_hash = "0" * 64
        seq = 1
        lines = _chain_lines(p)
        if lines:
            try:
                last = json.loads(lines[-1])
                prev_hash = str(last.get("hash") or ("0" * 64))
                seq = int(last.get("seq") or len(lines)) + 1
            except Exception:
                seq = len(lines) + 1
        rec = {
            "seq": seq,
            "ts": int(time.time()),
            "actor": str(actor or "system")[:100],
            "action": str(action or "event")[:120],
            "target": str(target or "")[:160],
            "framework": str(framework or "NIS2/ISO27001")[:64],
            "outcome": str(outcome or "ok")[:32],
            "details": details or {},
            "prev_hash": prev_hash,
        }
        canonical = json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        rec["hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        cut_off = bool(lines) and p.read_bytes()[-1:] != b"\n"  # the last write was interrupted: keep this record off its line
        with p.open("a", encoding="utf-8") as fh:
            fh.write(("\n" if cut_off else "") + json.dumps(rec, ensure_ascii=False) + "\n")
        return rec


def query_compliance_audit(data_dir: Path, query: str = "", limit: int = 100) -> dict[str, Any]:
    """Search immutable compliance audit records and verify the entire SHA-256 chain."""
    with _LOCK:
        p = _audit_chain_path(data_dir)
        records: list[dict[str, Any]] = []
        valid = True
        broken_at: int | None = None
        expected_prev = "0" * 64
        for idx, ln in enumerate(_chain_lines(p), 1):
            try:
                rec = json.loads(ln)
            except ValueError:
                rec = None
            if not isinstance(rec, dict):
                valid = False
                broken_at = broken_at or idx
                continue
            claimed_hash = rec.get("hash", "")
            check_obj = {k: v for k, v in rec.items() if k != "hash"}
            canonical = json.dumps(check_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            recalc = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if rec.get("prev_hash") != expected_prev or recalc != claimed_hash:
                valid = False
                broken_at = broken_at or idx
            expected_prev = claimed_hash
            records.append(rec)

        q = str(query or "").strip().lower()
        if q:
            filtered = [
                r for r in records
                if q in str(r.get("actor", "")).lower()
                or q in str(r.get("action", "")).lower()
                or q in str(r.get("target", "")).lower()
                or q in str(r.get("framework", "")).lower()
            ]
        else:
            filtered = records
        lim = max(1, min(500, int(limit or 100)))
        return {
            "chain_valid": valid,
            "broken_at_line": broken_at,
            "total_records": len(records),
            "records": list(reversed(filtered[-lim:])),
        }


def get_rd_recording_config(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        return _load_json(
            Path(data_dir) / "rd_recording_v29.json",
            {
                "enabled": False,
                "retention_days": 30,
                "fps": 2,
                "notify_user": True,
                "oncall_pwa_enabled": True,
                "oncall_primary": "",
                "sessions": [],
            },
        )


def update_rd_recording_config(data_dir: Path, patch: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        p = Path(data_dir) / "rd_recording_v29.json"
        cfg = get_rd_recording_config(data_dir)
        for k in ("enabled", "notify_user", "oncall_pwa_enabled"):
            if k in patch:
                cfg[k] = bool(patch[k])
        if "retention_days" in patch:
            cfg["retention_days"] = max(1, min(365, int(patch["retention_days"] or 30)))
        if "fps" in patch:
            cfg["fps"] = max(1, min(15, int(patch["fps"] or 2)))
        if "oncall_primary" in patch:
            cfg["oncall_primary"] = str(patch["oncall_primary"] or "").strip()[:120]
        _save_json(p, cfg)
        return cfg


# ─────────────────────────────────────────────────────────────────────────────
# 29.8 Lazy-Loaded Frontend Bundles & Optional PostgreSQL Horizontal Scaling
# ─────────────────────────────────────────────────────────────────────────────

FRONTEND_BUNDLE_MANIFEST: list[dict[str, Any]] = [
    {"bundle": "modules/map/lannoc-rack.js", "module": "rack_ipam", "size_kb": 68, "lazy_eligible": True},
    {"bundle": "modules/iot/lannoc-ha.js", "module": "iot", "size_kb": 42, "lazy_eligible": True},
    {"bundle": "modules/iot/lannoc-hue.js", "module": "iot", "size_kb": 28, "lazy_eligible": True},
    {"bundle": "modules/iot/lannoc-dirigera.js", "module": "iot", "size_kb": 24, "lazy_eligible": True},
    {"bundle": "modules/automation/lannoc-automation.js", "module": "flows", "size_kb": 185, "lazy_eligible": True},
    {"bundle": "modules/rmm/lannoc-rmm-console.js", "module": "rmm", "size_kb": 340, "lazy_eligible": True},
    {"bundle": "modules/rmm/lannoc-rmm-fleet-ops.js", "module": "ops_radars", "size_kb": 74, "lazy_eligible": True},
    {"bundle": "modules/rmm/lannoc-rmm-msp-hub.js", "module": "psa_billing", "size_kb": 56, "lazy_eligible": True},
    {"bundle": "modules/rmm/lannoc-rmm-noc-pro.js", "module": "rmm", "size_kb": 40, "lazy_eligible": True},
    {"bundle": "modules/rmm/lannoc-rmm-enterprise.js", "module": "rmm", "size_kb": 52, "lazy_eligible": True},
    {"bundle": "modules/integrations/lannoc-azure.js", "module": "integrations", "size_kb": 36, "lazy_eligible": True},
    {"bundle": "modules/integrations/lannoc-gcp.js", "module": "integrations", "size_kb": 32, "lazy_eligible": True},
    {"bundle": "modules/automation/lannoc-ansible.js", "module": "integrations", "size_kb": 44, "lazy_eligible": True},
    {"bundle": "modules/security/lannoc-dns-control.js", "module": "dns_zones", "size_kb": 38, "lazy_eligible": True},
]


def get_lazy_bundle_plan(active_modules: dict[str, bool] | None = None) -> dict[str, Any]:
    mods = active_modules or {}
    loaded = []
    deferred = []
    saved_kb = 0
    for b in FRONTEND_BUNDLE_MANIFEST:
        enabled = mods.get(b["module"], True)
        if enabled:
            loaded.append(b)
        else:
            deferred.append(b)
            saved_kb += int(b["size_kb"])
    return {
        "total_bundles": len(FRONTEND_BUNDLE_MANIFEST),
        "loaded_count": len(loaded),
        "deferred_count": len(deferred),
        "estimated_saved_kb": saved_kb,
        "loaded": loaded,
        "deferred": deferred,
    }


def get_scale_config(data_dir: Path, active_modules: dict[str, bool] | None = None) -> dict[str, Any]:
    with _LOCK:
        cfg = _load_json(
            Path(data_dir) / "scale_v29.json",
            {
                "lazy_bundles_enabled": True,
                "db_backend": "sqlite",
                "pg_pool_size": 20,
                "pg_read_replica_enabled": False,
                "pg_read_replica_host": "",
                "target_fleet_tier": "standard",
                "probe_relays": [],
                "updated_at": 0,
            },
        )
        cfg["bundle_plan"] = get_lazy_bundle_plan(active_modules)
        return cfg


def update_scale_config(data_dir: Path, patch: dict[str, Any], active_modules: dict[str, bool] | None = None) -> dict[str, Any]:
    with _LOCK:
        p = Path(data_dir) / "scale_v29.json"
        cfg = _load_json(p, get_scale_config(data_dir, active_modules))
        cfg.pop("bundle_plan", None)
        if "lazy_bundles_enabled" in patch:
            cfg["lazy_bundles_enabled"] = bool(patch["lazy_bundles_enabled"])
        if "db_backend" in patch and str(patch["db_backend"]).lower() in ("sqlite", "postgresql", "mysql", "mssql"):
            cfg["db_backend"] = str(patch["db_backend"]).lower()
        if "pg_pool_size" in patch:
            cfg["pg_pool_size"] = max(4, min(200, int(patch["pg_pool_size"] or 20)))
        if "pg_read_replica_enabled" in patch:
            cfg["pg_read_replica_enabled"] = bool(patch["pg_read_replica_enabled"])
        if "pg_read_replica_host" in patch:
            cfg["pg_read_replica_host"] = str(patch["pg_read_replica_host"] or "").strip()[:160]
        if "target_fleet_tier" in patch and str(patch["target_fleet_tier"]).lower() in ("lite", "standard", "enterprise_1k"):
            cfg["target_fleet_tier"] = str(patch["target_fleet_tier"]).lower()
        if isinstance(patch.get("add_relay"), dict):
            r = patch["add_relay"]
            rid = str(r.get("id") or "").strip() or f"relay-{uuid.uuid4().hex[:8]}"
            relay = {
                "id": rid,
                "name": str(r.get("name") or rid)[:100],
                "site": str(r.get("site") or "Default")[:80],
                "endpoint_url": str(r.get("endpoint_url") or "")[:200],
                "max_agents": max(10, min(5000, int(r.get("max_agents") or 250))),
                "status": "online",
                "last_seen": int(time.time()),
            }
            cfg["probe_relays"] = [x for x in cfg.get("probe_relays", []) if x.get("id") != rid] + [relay]
        cfg["updated_at"] = int(time.time())
        _save_json(p, cfg)
        out = dict(cfg)
        out["bundle_plan"] = get_lazy_bundle_plan(active_modules)
        return out


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_v82_compliance_audit_get(req: Any) -> None:
    from lannoc_msp_fleet_data import customer_scope
    if customer_scope(req) is not None:  # one chain for everybody: it cannot be shown in part
        req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
        return
    q = req.query("q", "")
    try:
        lim = int(req.query("limit", "100") or 100)
    except ValueError:
        lim = 100
    res = query_compliance_audit(req.data_dir, query=q, limit=lim)
    req.send(200, {"ok": True, **res})


def route_v82_flow_blocks_get(req: Any) -> None:
    req.send(200, {"ok": True, "blocks": get_endpoint_flow_blocks()})


def resolve_comstore_targets(
    data_dir: Path,
    target_agent_ids: list[str] | None = None,
    customer_id: str = "",
    group_id: str = "",
) -> list[str]:
    """Resolve ComStore target endpoints from explicit IDs, a customer_id, or an asset group_id."""
    explicit = [str(a).strip() for a in (target_agent_ids or []) if str(a).strip()]
    if explicit:
        return list(dict.fromkeys(explicit))
    cid = str(customer_id or "").strip()
    gid = str(group_id or "").strip()
    if not cid and not gid:
        return []
    import lannoc_rmm_agent as _ra
    with _ra._STATE_LOCK:
        st = _ra._load_state(data_dir)
    agents = st.get("agents") or {}
    if gid:
        grp = next((g for g in (st.get("asset_groups") or []) if isinstance(g, dict) and str(g.get("id") or "") == gid), None)
        if not grp:
            return []
        from lannoc_rmm_asset_groups import resolve_group_agent_ids  # a group can also go by rules
        return [str(a) for a in resolve_group_agent_ids(st, grp) if a in agents and not (agents[a] or {}).get("revoked")]
    return [
        aid for aid, ag in agents.items()
        if isinstance(ag, dict) and not ag.get("revoked")
        and str(ag.get("customer_id") or ag.get("customer") or "").strip() == cid
    ]


def route_v82_comstore_install(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    body = req.body(allow_empty=False)
    raw_ids = [str(a) for a in body.get("target_agent_ids") or []] if isinstance(body.get("target_agent_ids"), list) else []
    targets = resolve_comstore_targets(
        req.data_dir,
        target_agent_ids=raw_ids,
        customer_id=str(body.get("customer_id") or ""),
        group_id=str(body.get("group_id") or ""),
    )
    if not allowed(req, "rmm_updates", targets) or not (who := confirmed_actor(req, body)):  # installs on the endpoints
        return
    rec = record_comstore_deployment(req.data_dir, str(body.get("item_id") or ""), targets, actor=who)
    append_compliance_audit(req.data_dir, who, "comstore.deploy", rec["item_name"])
    req.send(200, {"ok": True, "deployment": rec})


def _policy_actor(req: Any, body: dict[str, Any]) -> str:
    """Who is acting, or "" after answering 403. A policy installs software on endpoints of every customer."""
    from lannoc_msp_fleet_data import customer_scope
    from lannoc_rmm_endpoint_tools import allowed, confirmed_actor
    if customer_scope(req) is not None:
        req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
        return ""
    return confirmed_actor(req, body) if allowed(req, "rmm_updates") else ""


def route_v82_comstore_policies_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    if who := _policy_actor(req, body):
        entry = upsert_comstore_policy(req.data_dir, body)
        append_compliance_audit(req.data_dir, who, "comstore.policy", entry["name"])
        req.send(200, {"ok": True, "policy": entry})


def route_v82_comstore_policies_enforce(req: Any) -> None:
    body = req.body(allow_empty=True)
    pid = str(body.get("policy_id") or "").strip()
    if who := _policy_actor(req, body):
        append_compliance_audit(req.data_dir, who, "comstore.policy_run", pid or "all")
        req.send(200, enforce_comstore_policies(req.data_dir, actor=who, policy_id=pid))


def route_v82_compliance_audit_append(req: Any) -> None:
    body = req.body(allow_empty=False)
    rec = append_compliance_audit(
        req.data_dir,
        req.actor(),
        str(body.get("action") or "manual.note"),
        str(body.get("target") or ""),
        framework=str(body.get("framework") or "NIS2/ISO27001"),
        details=body.get("details") if isinstance(body.get("details"), dict) else {},
    )
    req.send(200, {"ok": True, "record": rec})


def route_v82_rd_recording_save(req: Any) -> None:
    cfg = update_rd_recording_config(req.data_dir, req.body(allow_empty=False))
    append_compliance_audit(req.data_dir, req.actor(), "rd_recording.update", f"enabled={cfg['enabled']}")
    req.send(200, {"ok": True, "rd_recording": cfg})


def route_v82_scale_save(req: Any) -> None:
    import lannoc_modules as _mods
    active_mods = _mods.get_modules_config(req.data_dir).get("modules") or {}
    cfg = update_scale_config(req.data_dir, req.body(allow_empty=False), active_mods)
    req.send(200, {"ok": True, "scale": cfg})


def route_v82_flow_blocks_test(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, simulate_endpoint_chain(body.get("blocks") or [], body.get("context") or {}))


ROUTES = [
    ("GET", "/api/v82/compliance-audit", route_v82_compliance_audit_get, "audit"),
    ("POST", "/api/v82/compliance-audit/append", route_v82_compliance_audit_append, "audit"),
    ("GET", "/api/v82/flow-blocks", route_v82_flow_blocks_get, "flows"),
    ("POST", "/api/v82/flow-blocks/test", route_v82_flow_blocks_test, "flows"),
    ("POST", "/api/v82/comstore/install", route_v82_comstore_install, "rmm"),
    ("POST", "/api/v82/comstore/policies/save", route_v82_comstore_policies_save, "rmm"),
    ("POST", "/api/v82/comstore/policies/enforce", route_v82_comstore_policies_enforce, "rmm"),
    ("POST", "/api/v82/rd-recording/save", route_v82_rd_recording_save, "remote_desktop"),
    ("POST", "/api/v82/scale/save", route_v82_scale_save, None),
]
