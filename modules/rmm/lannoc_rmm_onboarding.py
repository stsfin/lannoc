"""Rules for new endpoints: a script, updates or apps that run once after an endpoint is enrolled."""
from __future__ import annotations

import re
import secrets
import time
from pathlib import Path
from typing import Any

from lannoc_rmm_asset_groups import shell_fits_os
from lannoc_rmm_app_catalog import INSTALL_TIMEOUT_SEC
from lannoc_rmm_command_queue import dispatch_signed_command, UPDATE_INSTALL_TIMEOUT_SEC
from lannoc_rmm_patch_policy import _build_scheduled_patch_script, _normalize_patch_policy
from lannoc_rmm_script_library import _script_too_long
from lannoc_rmm_schedules import SCHEDULED_SCRIPT_TIMEOUT_SEC
from lannoc_rmm_store import _append_audit, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _STATE_LOCK, os_kind


def list_onboarding_rules(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "rules": _private_copy(st.get("onboarding_rules") or [])}


def _normalize_pkg_list(raw: Any) -> list[str]:
    from lannoc_rmm_package_tools import _SAFE_INSTALL_PKG_RE
    if isinstance(raw, str):
        items = [x.strip() for x in re.split(r"[\r\n,;]+", raw) if x.strip()]
    elif isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        items = []
    out: list[str] = []
    seen: set[str] = set()
    for it in items:
        if _SAFE_INSTALL_PKG_RE.fullmatch(it) and ".." not in it and it not in seen:
            seen.add(it)
            out.append(it)
        if len(out) >= 50:
            break
    return out


def _build_onboarding_apps_script(data_dir: Path, ag_os: str, rule: dict[str, Any]) -> tuple[str, str]:
    """Build an OS-appropriate silent package installation script for an 'apps' onboarding rule."""
    from lannoc_rmm_package_tools import brew_as_owner_sh, WINGET_RESOLVE_PS
    os_l = str(ag_os or "linux").strip().lower()
    is_win, is_mac = os_kind(os_l) == "windows", os_kind(os_l) == "macos"
    pkg_mgr = str(rule.get("pkg_manager") or "winget").strip().lower()
    raw_pkgs = _normalize_pkg_list(rule.get("packages") or [])
    cat_ids = [str(x).strip() for x in (rule.get("catalog_app_ids") or []) if str(x).strip()][:50]

    winget_pkgs: list[str] = []
    choco_pkgs: list[str] = []
    apt_pkgs: list[str] = []
    brew_pkgs: list[str] = []

    if cat_ids:
        try:
            import lannoc_rmm_app_catalog as _v59
            cat = _v59.list_software_catalog(data_dir).get("catalog") or []
            by_id = {str(a.get("id") or ""): a for a in cat if isinstance(a, dict)}
            for cid in cat_ids:
                app = by_id.get(cid)
                if not app:
                    continue
                if is_win:
                    if pkg_mgr == "choco" and app.get("choco"):
                        choco_pkgs.append(str(app["choco"]))
                    elif app.get("winget"):
                        winget_pkgs.append(str(app["winget"]))
                    elif app.get("choco"):
                        choco_pkgs.append(str(app["choco"]))
                elif is_mac:
                    if app.get("brew"):
                        brew_pkgs.append(str(app["brew"]))
                else:
                    if app.get("apt"):
                        apt_pkgs.append(str(app["apt"]))
        except Exception:
            pass

    for p in raw_pkgs:
        if pkg_mgr == "winget":
            if is_win:
                winget_pkgs.append(p)
        elif pkg_mgr == "choco":
            if is_win:
                choco_pkgs.append(p)
        elif pkg_mgr == "apt":
            if not is_win and not is_mac:
                apt_pkgs.append(p)
        elif pkg_mgr == "brew":
            if is_mac:
                brew_pkgs.append(p)

    # Deduplicate preserving order
    winget_pkgs = list(dict.fromkeys(winget_pkgs))
    choco_pkgs = list(dict.fromkeys(choco_pkgs))
    apt_pkgs = list(dict.fromkeys(apt_pkgs))
    brew_pkgs = list(dict.fromkeys(brew_pkgs))

    if is_win:
        lines: list[str] = ["$ErrorActionPreference = 'Continue'", "$rc = 0"]
        if choco_pkgs:
            lines.append(
                "if (-not (Get-Command choco -ErrorAction SilentlyContinue)) { "
                "Write-Output 'Installing Chocolatey...'; "
                "Set-ExecutionPolicy Bypass -Scope Process -Force; "
                "[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor 3072; "
                "iex ((New-Object System.Net.WebClient).DownloadString('https://community.chocolatey.org/install.ps1')); "
                "$env:Path = [System.Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [System.Environment]::GetEnvironmentVariable('Path','User') "
                "}"
            )
            for p in choco_pkgs:
                sq = p.replace("'", "''")
                lines.append(f"Write-Output 'choco install {sq}'; choco install '{sq}' -y --no-progress; if ($LASTEXITCODE -notin 0,1641,3010) {{ $rc = 1 }}")
        if winget_pkgs:
            lines.append(WINGET_RESOLVE_PS)
            for p in winget_pkgs:
                sq = p.replace("'", "''")
                lines.append(
                    f"if ($wg) {{ Write-Output 'winget install {sq}'; & $wg install --id '{sq}' -e --silent --accept-package-agreements --accept-source-agreements; if ($LASTEXITCODE -notin 0,-1978335189,-1978335135) {{ $rc = 1 }} }} "
                    f"else {{ Write-Output 'winget not available for {sq}'; $rc = 1 }}"
                )
        if len(lines) == 2:
            return ("", "")
        lines.append("exit $rc")  # winget: "already installed" and "no newer version" are fine
        return ("powershell", "\n".join(lines))

    if is_mac:
        if not brew_pkgs:
            return ("", "")
        quoted = " ".join("'" + p.replace("'", "'\\''") + "'" for p in brew_pkgs)
        return ("bash", brew_as_owner_sh(f"install {quoted}"))

    if not apt_pkgs:
        return ("", "")
    quoted = " ".join("'" + p.replace("'", "'\\''") + "'" for p in apt_pkgs)
    return ("bash", f"export DEBIAN_FRONTEND=noninteractive\napt-get update -qq\napt-get install -y {quoted}")


def save_onboarding_rule(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:100]
    run_type = str(body.get("run_type") or "script").strip().lower()
    if not name:
        return {"ok": False, "error_key": "v63ErrName", "error": "Onboarding rule name is required"}
    if run_type not in ("script", "patch", "apps"):
        return {"ok": False, "error": "run_type must be 'script', 'patch', or 'apps'"}
    script = str(body.get("script") or "").strip()
    if run_type == "script" and not script:
        return {"ok": False, "error_key": "v84ErrScriptReq", "error": "Script content is required"}
    too_long = _script_too_long(script, str(body.get("shell") or "").strip().lower())
    if too_long:
        return too_long
    pkg_manager = str(body.get("pkg_manager") or "winget").strip().lower()
    if pkg_manager not in ("winget", "choco", "apt", "brew"):
        pkg_manager = "winget"
    raw_packages = body.get("packages") or []
    packages = _normalize_pkg_list(raw_packages)
    if run_type == "apps":
        for p in re.split(r"[\r\n,;]+", raw_packages) if isinstance(raw_packages, str) else raw_packages:
            if str(p).strip() and not _normalize_pkg_list([p]):
                return {"ok": False, "error_key": "v90ErrPackage", "error_params": {"id": str(p).strip()[:80]}, "error": f"This is not a package ID: {str(p).strip()[:80]}"}
    catalog_app_ids = [str(x).strip()[:64] for x in (body.get("catalog_app_ids") or []) if str(x).strip()][:50]
    if run_type == "apps" and not packages and not catalog_app_ids:
        return {"ok": False, "error_key": "v90ErrNoApps", "error": "Pick an app or enter a package ID."}
    role_f = str(body.get("role_filter") or "").strip().lower()
    if role_f not in ("", "server", "workstation"):
        role_f = ""
    os_f = str(body.get("os_filter") or "").strip().lower()
    if os_f not in ("", "linux", "windows", "macos"):
        os_f = ""
    with _STATE_LOCK:
        st = _load_state(data_dir)
        rules = st.setdefault("onboarding_rules", [])
        rid = str(body.get("id") or ("onb_" + secrets.token_hex(6))).strip()
        rec = {
            "id": rid,
            "name": name,
            "enabled": bool(body.get("enabled", True)),
            "customer_id": str(body.get("customer_id") or "").strip()[:64],
            "site_filter": str(body.get("site_filter") or "").strip()[:64],
            "role_filter": role_f,
            "os_filter": os_f,
            "run_type": run_type,
            "shell": str(body.get("shell") or "").strip().lower(),
            "script": script,
            "pkg_manager": pkg_manager if run_type == "apps" else "",
            "packages": packages if run_type == "apps" else [],
            "catalog_app_ids": catalog_app_ids if run_type == "apps" else [],
            "patch_policy": _normalize_patch_policy(body.get("patch_policy")) if run_type == "patch" else None,
            "created_at": str(next((r.get("created_at") or r.get("updated_at") for r in rules if r.get("id") == rid), "") or _now_iso()),
            "updated_at": _now_iso(),
        }
        prev = next((r for r in rules if r.get("id") == rid), None)
        same = prev and all(prev.get(k) == rec[k] for k in ("customer_id", "site_filter", "role_filter", "os_filter"))
        # Resumed, or for other endpoints than before: from now on it is for the ones that are enrolled after this.
        rec["applies_from"] = str(prev.get("applies_from") or rec["created_at"]) if same and (prev.get("enabled") or not rec["enabled"]) else rec["updated_at"]
        rules[:] = [r for r in rules if r.get("id") != rid]
        rules.append(rec)
        _save_state(data_dir, st)
        _append_audit(data_dir, {"actor": actor, "action": "onboarding_rule_saved", "rule_id": rid, "name": name, "customer_id": rec["customer_id"], "role_filter": role_f, "run_type": run_type})
        return {"ok": True, "rule": rec}


def delete_onboarding_rule(data_dir: Path, rule_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        before = len(st.get("onboarding_rules") or [])
        st["onboarding_rules"] = [r for r in (st.get("onboarding_rules") or []) if r.get("id") != rule_id]
        gone = len(st["onboarding_rules"]) < before
        if gone:
            _save_state(data_dir, st)
            _append_audit(data_dir, {"action": "onboarding_rule_deleted", "rule_id": rule_id, "actor": actor})
        return {"ok": True, "deleted": gone}


_ONBOARD_RETRY_AT: dict[str, float] = {}


def retry_pending_onboarding(data_dir: Path, agent_id: str, every_sec: int = 600) -> None:
    """Called on agent check-ins (at most every 10 min per agent): rules that could not run at enrolment,
    e.g. Remote Exec was off or the customer/site was set afterwards, run once they can. Only rules that
    already applied when the agent enrolled: a new, resumed or widened rule is not pushed to the whole existing fleet."""
    now = time.time()
    if now - _ONBOARD_RETRY_AT.get(agent_id, 0) < every_sec:
        return
    _ONBOARD_RETRY_AT[agent_id] = now
    try:
        run_onboarding_automations_for_agent(data_dir, agent_id, retry=True)
    except Exception:
        pass


def run_onboarding_automations_for_agent(data_dir: Path, agent_id: str, retry: bool = False) -> dict[str, Any]:
    """Evaluate and dispatch all matching Agent Onboarding Automations once per agent (idempotent)."""
    to_run: list[dict[str, Any]] = []
    ag_os = "linux"
    ag_blocked: list[str] = []
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent", "dispatched_count": 0}
        if not ag.get("capabilities", {}).get("remote_exec"):
            return {"ok": True, "dispatched_count": 0, "skipped_reason": "read_only_telemetry"}
        already = set(ag.get("onboarded_rules") or [])
        ag_cust = str(ag.get("customer_id") or "")
        ag_site = str(ag.get("site") or "").lower()
        ag_role = str(ag.get("device_role") or "workstation").lower()
        ag_os = str(ag.get("os") or "linux").lower()
        ag_blocked = list(ag.get("blocked_updates") or [])
        ag_enrolled = str(ag.get("registered_at") or "")
        for r in st.get("onboarding_rules") or []:
            if not r.get("enabled"):
                continue
            rid = str(r.get("id") or "")
            if not rid or rid in already:
                continue
            if retry and str(r.get("applies_from") or r.get("created_at") or r.get("updated_at") or "9") > ag_enrolled:
                continue
            if r.get("customer_id") and str(r["customer_id"]) != ag_cust:
                continue
            if r.get("site_filter") and str(r["site_filter"]).lower() != ag_site:
                continue
            if r.get("role_filter") and str(r["role_filter"]).lower() != ag_role:
                continue
            if r.get("os_filter") and os_kind(r["os_filter"]) != os_kind(ag_os):
                continue
            to_run.append(dict(r))

    dispatched: list[str] = []
    for r in to_run:
        rid = str(r["id"])
        rt = r.get("run_type")
        timeout_s = SCHEDULED_SCRIPT_TIMEOUT_SEC
        if rt == "patch":
            sh, scr = _build_scheduled_patch_script(ag_os, r.get("patch_policy") or {}, ag_blocked)
            timeout_s = UPDATE_INSTALL_TIMEOUT_SEC
        elif rt == "apps":
            sh, scr = _build_onboarding_apps_script(data_dir, ag_os, r)
            timeout_s = INSTALL_TIMEOUT_SEC
            if not scr:
                continue
        else:
            sh = r.get("shell") or ("powershell" if os_kind(ag_os) == "windows" else "bash")
            scr = r.get("script") or ""
            if not shell_fits_os(sh, ag_os):
                continue  # a PowerShell rule on a Linux/Mac agent (or bash on Windows) cannot run
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            scr,
            shell=sh,
            script_name=f"[Onboarding] {r['name']}",
            timeout_sec=timeout_s,
            actor="onboarding",
            inject_sdk=True,
        )
        if res.get("ok"):
            dispatched.append(rid)

    if dispatched:
        with _STATE_LOCK:
            st = _load_state(data_dir)
            ag = st.get("agents", {}).get(agent_id)
            if ag:
                done = list(dict.fromkeys(list(ag.get("onboarded_rules") or []) + dispatched))
                ag["onboarded_rules"] = done
                _save_state(data_dir, st)
        _append_audit(data_dir, {"action": "agent_onboarded", "agent_id": agent_id, "rules": dispatched})
    return {"ok": True, "dispatched_count": len(dispatched), "rules": dispatched}
