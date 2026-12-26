"""ComStore: a catalogue of apps, scripts and checks for endpoints, and policies that keep the apps installed."""
from __future__ import annotations

import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_LOCK = threading.RLock()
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


def all_comstore_catalog(data_dir: Path) -> list[dict[str, Any]]:
    """Built-in ComStore catalog plus custom/Git-imported items stored in comstore_v29.json."""
    with _LOCK:
        st = read_json(Path(data_dir) / "comstore_v29.json", {"policies": [], "deployments": [], "custom_catalog": []})
        custom = [x for x in (st.get("custom_catalog") or []) if isinstance(x, dict) and str(x.get("id") or "").strip()]
        builtin_ids = {c["id"] for c in COMSTORE_CATALOG}
        return list(COMSTORE_CATALOG) + [c for c in custom if c["id"] not in builtin_ids]


def comstore_entry(item: dict[str, Any]) -> dict[str, Any]:
    """A ComStore item from outside in the form that is saved; ValueError when it can't be used."""
    iid = str(item.get("id") or "").strip()[:120]
    name = str(item.get("name") or "").strip()[:120]
    if not iid or not name:
        raise ValueError("ComStore item id and name are required")
    if iid in {c["id"] for c in COMSTORE_CATALOG}:
        raise ValueError(f"Built-in ComStore id '{iid}' cannot be overwritten")
    kind = str(item.get("kind") or "app").strip().lower()
    if kind not in ("app", "component", "monitor"):
        raise ValueError("ComStore kind must be app, component, or monitor")
    os_list = [str(x).strip().lower() for x in (item.get("os") or []) if str(x).strip().lower() in ("windows", "linux", "macos")]
    if not os_list:
        raise ValueError("ComStore item must declare at least one supported OS (windows, linux, macos)")
    has_pkg = any(str(item.get(k) or "").strip() for k in ("winget", "apt", "brew"))
    script = item.get("script")
    has_script = bool(script)
    if has_script and not (isinstance(script, str) or (isinstance(script, dict) and all(isinstance(v, str) for v in script.values()))):
        raise ValueError("ComStore script must be a text, or one text for each OS")
    if not (has_script if kind != "app" else has_pkg):
        raise ValueError("ComStore app needs winget, apt or brew; a component or monitor needs a script")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_@/-]{0,159}", str(item[k]).strip()) for k in ("winget", "apt", "brew") if str(item.get(k) or "").strip()):
        raise ValueError("ComStore package ID has characters that no package has")
    entry: dict[str, Any] = {
        "id": iid,
        "kind": kind,
        "name": name,
        "version": str(item.get("version") or "latest")[:40],
        "os": os_list,
        "category": str(item.get("category") or "Git Library")[:60],
        "verified": False,
        "source": str(item.get("source") or "git_library")[:40],
    }
    for k in ("winget", "apt", "brew"):
        if str(item.get(k) or "").strip():
            entry[k] = str(item[k]).strip()[:160]
    if isinstance(item.get("listed_as"), list):
        entry["listed_as"] = [str(x)[:120] for x in item["listed_as"] if str(x).strip()][:10]
    if has_script:
        entry["script"] = item["script"]
    return entry


def upsert_custom_comstore_item(data_dir: Path, item: dict[str, Any]) -> dict[str, Any]:
    entry = comstore_entry(item)
    iid = entry["id"]
    with _LOCK:
        p = Path(data_dir) / "comstore_v29.json"
        st = read_json(p, {"policies": [], "deployments": [], "custom_catalog": []})
        custom = [x for x in (st.get("custom_catalog") or []) if isinstance(x, dict) and str(x.get("id") or "") != iid]
        custom.append(entry)
        st["custom_catalog"] = custom
        write_json(p, st)
    return entry


def get_comstore_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = read_json(Path(data_dir) / "comstore_v29.json", {"policies": [], "deployments": [], "custom_catalog": []})
        return {
            "catalog": all_comstore_catalog(data_dir),
            "policies": st.get("policies", []),
            "deployments": st.get("deployments", [])[:100],
        }


def upsert_comstore_policy(data_dir: Path, pol: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        p = Path(data_dir) / "comstore_v29.json"
        st = read_json(p, {"policies": [], "deployments": []})
        pid = str(pol.get("id") or "").strip() or f"csp-{uuid.uuid4().hex[:8]}"
        folder_id = str(pol.get("policy_folder_id") or "root").strip()
        app_ids = sorted({str(x).strip() for x in (pol.get("app_ids") or []) if str(x).strip()})
        valid_ids = {c["id"] for c in all_comstore_catalog(data_dir)}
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
        write_json(p, st)
        return entry


def delete_comstore_policy(data_dir: Path, policy_id: str) -> dict[str, Any]:
    pid = str(policy_id or "").strip()
    if not pid:
        return {"ok": False, "error": "policy_id is required"}
    with _LOCK:
        p = Path(data_dir) / "comstore_v29.json"
        st = read_json(p, {"policies": [], "deployments": []})
        before = len(st.get("policies") or [])
        st["policies"] = [x for x in (st.get("policies") or []) if str(x.get("id") or "") != pid]
        if len(st["policies"]) == before:
            return {"ok": False, "error": f"ComStore policy '{pid}' not found"}
        write_json(p, st)
        return {"ok": True, "deleted": pid}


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

    catalog_by_id = {c["id"]: c for c in all_comstore_catalog(data_dir)}
    dispatched: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    p = Path(data_dir) / "comstore_v29.json"
    with _LOCK:
        st = read_json(p, {"policies": [], "deployments": []})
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
        st = read_json(p, {"policies": [], "deployments": []})
        for pol in st.get("policies") or []:
            if pol.get("id") in counts:
                pol["last_enforced_at"], pol["last_dispatched_count"] = now, counts[pol["id"]]
        st["policy_sent"] = sent
        write_json(p, st)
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
    item = next((c for c in all_comstore_catalog(data_dir) if c["id"] == item_id), None)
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
        st = read_json(p, {"policies": [], "deployments": []})
        st["deployments"] = ([rec] + st.get("deployments", []))[:200]
        write_json(p, st)
    return rec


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


def route_v82_comstore_policies_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    pid = str(body.get("id") or body.get("policy_id") or "").strip()
    if who := _policy_actor(req, body):
        res = delete_comstore_policy(req.data_dir, pid)
        if res.get("ok"):
            append_compliance_audit(req.data_dir, who, "comstore.policy_delete", pid)
        req.send_result(res, fail_status=404)


ROUTES = [
    ("POST", "/api/v82/comstore/install", route_v82_comstore_install, "rmm"),
    ("POST", "/api/v82/comstore/policies/save", route_v82_comstore_policies_save, "rmm"),
    ("POST", "/api/v82/comstore/policies/enforce", route_v82_comstore_policies_enforce, "rmm"),
    ("POST", "/api/v82/comstore/policies/delete", route_v82_comstore_policies_delete, "rmm"),
]
