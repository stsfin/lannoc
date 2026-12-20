#!/usr/bin/env python3
"""Phase 25.3 — RMM Services, Daemons & Scheduled Tasks Manager + Custom Watched Services & Flow Triggers."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any

_SVC_NAME_RE = re.compile(r"^[A-Za-z0-9_.@:\- ]{1,128}$")
_STARTUP_MODES = ("auto", "manual", "disabled")


def validate_service_name(name: str) -> str:
    s = str(name or "").strip()
    if not s or not _SVC_NAME_RE.match(s) or ".." in s:
        raise ValueError("Invalid service name (only letters, digits, spaces, and ._@:- allowed).")
    return s


def _clean_name_list(items: Any) -> list[str]:
    if isinstance(items, str):
        raw = [x.strip() for x in re.split(r"[\r\n,;]+", items) if x.strip()]
    elif isinstance(items, list):
        raw = [str(x or "").strip() for x in items if str(x or "").strip()]
    else:
        raw = []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw[:200]:
        if not _SVC_NAME_RE.match(item):
            continue
        k = item.lower()
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


def _policy_folder_services(data_dir: Path | None, agent_id: str, customer_id: str) -> tuple[list[str], list[str], str]:
    """Watched / ignored services of the endpoint's policy folder (27.1), with the folder chain for display."""
    if data_dir is None:
        return [], [], ""
    try:
        import lannoc_policies as _pol
        res = _pol.get_effective_policy_for_agent(Path(data_dir), agent_id, customer_id)
    except Exception:
        return [], [], ""
    eff = res.get("effective") or {}
    chain = " → ".join(str(c.get("name") or "") for c in (res.get("chain") or []))
    return _clean_name_list(eff.get("watched_services") or []), _clean_name_list(eff.get("ignored_services") or []), chain


def get_effective_service_watchlist(state: dict[str, Any], agent_id: str, data_dir: Path | None = None) -> dict[str, Any]:
    """Return merged watched/ignored service lists for an endpoint (own + matching Asset Groups + policy folder)."""
    ag = (state.get("agents") or {}).get(agent_id) or {}
    own_w = _clean_name_list(ag.get("watched_services") or [])
    own_i = _clean_name_list(ag.get("ignored_services") or [])
    grp_w: list[str] = []
    grp_i: list[str] = []
    ag_os = str(ag.get("os") or "").lower()
    ag_role = str(ag.get("device_role") or "").lower()
    ag_cust = str(ag.get("customer_id") or "")
    ag_site = str(ag.get("site") or "").lower()
    ag_tags = {str(t).lower() for t in (ag.get("tags") or [])}
    for g in (state.get("groups") or {}).values():
        if not isinstance(g, dict):
            continue
        gw = _clean_name_list(g.get("watched_services") or [])
        gi = _clean_name_list(g.get("ignored_services") or [])
        if not gw and not gi:
            continue
        # Check membership (explicit agent_ids or filter match)
        mids = g.get("agent_ids") or []
        matched = agent_id in mids
        if not matched and not mids:
            f = g.get("filter") if isinstance(g.get("filter"), dict) else {}
            if f:
                ok = True
                if f.get("os") and str(f["os"]).lower() != ag_os:
                    ok = False
                if f.get("role") and str(f["role"]).lower() != ag_role:
                    ok = False
                if f.get("customer_id") and str(f["customer_id"]) != ag_cust:
                    ok = False
                if f.get("site") and str(f["site"]).lower() != ag_site:
                    ok = False
                if f.get("tag") and str(f["tag"]).lower() not in ag_tags:
                    ok = False
                matched = ok
        if matched:
            grp_w.extend(gw)
            grp_i.extend(gi)
    pol_w, pol_i, pol_chain = _policy_folder_services(data_dir, agent_id, ag_cust)
    grp_w.extend(pol_w)
    grp_i.extend(pol_i)
    eff_w = _clean_name_list(own_w + grp_w)
    eff_i = _clean_name_list(own_i + grp_i)
    return {
        "watched": own_w,
        "ignored": own_i,
        "inherited_watched": _clean_name_list(grp_w),
        "inherited_ignored": _clean_name_list(grp_i),
        "policy_watched": pol_w,
        "policy_folder": pol_chain,
        "effective_watched": eff_w,
        "effective_ignored": eff_i,
    }


def save_service_watchlist(
    data_dir: Path,
    target_type: str,
    target_id: str,
    watched: Any,
    ignored: Any,
    actor: str = "admin",
) -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _append_audit, _load_state, _save_state

    tt = str(target_type or "agent").strip().lower()
    tid = str(target_id or "").strip()
    if not tid:
        return {"ok": False, "error": "target_id is required"}
    w_list = _clean_name_list(watched)
    i_list = _clean_name_list(ignored)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if tt == "group":
            grp = (st.get("groups") or {}).get(tid)
            if not isinstance(grp, dict):
                return {"ok": False, "error": "Unknown Asset Group"}
            grp["watched_services"] = w_list
            grp["ignored_services"] = i_list
        else:
            ag = (st.get("agents") or {}).get(tid)
            if not isinstance(ag, dict):
                return {"ok": False, "error": "Unknown agent"}
            ag["watched_services"] = w_list
            ag["ignored_services"] = i_list
        _save_state(data_dir, st)
        eff = get_effective_service_watchlist(st, tid, data_dir) if tt != "group" else {"watched": w_list, "ignored": i_list}
    _append_audit(data_dir, {
        "action": "rmm_service_watchlist_saved",
        "target_type": tt,
        "target_id": tid,
        "watched_count": len(w_list),
        "ignored_count": len(i_list),
        "actor": actor,
    })
    return {"ok": True, "target_type": tt, "target_id": tid, **eff}


def evaluate_watched_services(
    data_dir: Path,
    state: dict[str, Any],
    agent_id: str,
    stopped_services: list[str] | None = None,
    service_inventory: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Compare stopped/inventory services against effective watched/ignored lists.

    Returns a list of down watched-service alert dicts and fires matching Flow triggers.
    """
    wl = get_effective_service_watchlist(state, agent_id, data_dir)
    watched = wl["effective_watched"]
    ignored_l = {x.lower() for x in wl["effective_ignored"]}
    if not watched:
        return []
    stopped_l = {str(s or "").strip().lower() for s in (stopped_services or []) if str(s or "").strip()}
    inv_map: dict[str, str] = {}
    if isinstance(service_inventory, dict):
        for sv in (service_inventory.get("services") or []):
            if isinstance(sv, dict):
                nm = str(sv.get("name") or "").strip().lower()
                if nm:
                    inv_map[nm] = str(sv.get("status") or "").strip().lower()
    down: list[dict[str, Any]] = []
    for svc in watched:
        sl = svc.lower()
        if sl in ignored_l:
            continue
        st_val = inv_map.get(sl, "")
        is_down = False
        if sl in stopped_l:
            is_down = True
            st_val = st_val or "stopped"
        elif st_val and st_val not in ("running", "active", "started", "ok"):
            is_down = True
        if is_down:
            down.append({"service": svc, "status": st_val or "stopped", "severity": "crit"})
    if down:
        _trigger_service_down_flows(data_dir, state, agent_id, down)
    return down


def _trigger_service_down_flows(
    data_dir: Path,
    state: dict[str, Any],
    agent_id: str,
    down_items: list[dict[str, Any]],
) -> int:
    """Emit an SSE event and trigger any saved automation flow configured for `service_down`."""
    try:
        from lannoc_rmm_agent import emit_rmm_event
        ag = (state.get("agents") or {}).get(agent_id) or {}
        emit_rmm_event("service_down", {
            "agent_id": agent_id,
            "hostname": ag.get("hostname") or agent_id,
            "services": down_items,
        })
    except Exception:
        pass
    triggered = 0
    try:
        flows_file = data_dir / "flows.json"
        if not flows_file.exists():
            return 0
        raw = json.loads(flows_file.read_text(encoding="utf-8"))
        flows = raw.get("flows") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        down_names = {d["service"].lower() for d in down_items}
        ag = (state.get("agents") or {}).get(agent_id) or {}
        host_l = str(ag.get("hostname") or "").lower()
        for fl in flows:
            if not isinstance(fl, dict) or not fl.get("enabled", True):
                continue
            trig = str(fl.get("trigger") or fl.get("trigger_type") or "").strip().lower()
            if trig != "service_down":
                continue
            f_svc = str(fl.get("service_name") or fl.get("trigger_service") or "").strip().lower()
            if f_svc and f_svc not in down_names:
                continue
            f_host = str(fl.get("agent_id") or fl.get("target_host") or "").strip().lower()
            if f_host and f_host not in (agent_id.lower(), host_l):
                continue
            triggered += 1
            # Record trigger event on agent alerts for visibility
            alerts = ag.setdefault("alerts", [])
            if isinstance(alerts, list):
                alerts.insert(0, {
                    "kind": "service_down_flow",
                    "severity": "warn",
                    "message": f"Flow '{fl.get('name') or fl.get('id')}' triggered for stopped service(s): {', '.join(d['service'] for d in down_items)}",
                })
                del alerts[50:]
    except Exception:
        pass
    return triggered


def _win_list_services_ps() -> str:
    return (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "$cfg = $script:_lmCfg\n"
        "if (-not $cfg) {\n"
        "  foreach ($p in @('C:\\ProgramData\\LAN-NOC\\agent.json','C:\\ProgramData\\LAN-NOC-Agent\\config.json')) {\n"
        "    if (Test-Path $p) { $cfg = Get-Content $p -Raw | ConvertFrom-Json; break }\n"
        "  }\n"
        "}\n"
        "if (-not $cfg) { Write-Error 'Agent config not found'; exit 1 }\n"
        "$svcs = @(Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | Select-Object -First 400 | ForEach-Object {\n"
        "  @{ name = [string]$_.Name; display = [string]$_.DisplayName; status = ([string]$_.State).ToLower(); startup = ([string]$_.StartMode).ToLower(); pid = [int]($_.ProcessId) }\n"
        "})\n"
        "$tasks = @()\n"
        "try {\n"
        "  $tasks = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskPath -notlike '\\Microsoft\\Windows\\*' } | Select-Object -First 150 | ForEach-Object {\n"
        "    $info = Get-ScheduledTaskInfo -TaskName $_.TaskName -TaskPath $_.TaskPath -ErrorAction SilentlyContinue\n"
        "    @{ name = [string]$_.TaskName; path = [string]$_.TaskPath; status = ([string]$_.State).ToLower(); next_run = if ($info -and $info.NextRunTime) { $info.NextRunTime.ToString('o') } else { '' }; last_run = if ($info -and $info.LastRunTime) { $info.LastRunTime.ToString('o') } else { '' } }\n"
        "  })\n"
        "} catch {}\n"
        "$payload = @{ services = $svcs; tasks = $tasks } | ConvertTo-Json -Depth 5 -Compress\n"
        "$url = ($cfg.server.TrimEnd('/')) + '/api/v56/rmm-agent/services/callback'\n"
        "$hdr = @{ Authorization = ('Bearer ' + $cfg.agent_token) }\n"
        "Invoke-RestMethod -Uri $url -Method Post -Headers $hdr -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($payload)) -TimeoutSec 25 | Out-Null\n"
        "Write-Output \"Collected $($svcs.Count) services and $($tasks.Count) scheduled tasks\"\n"
    )


def _unix_list_services_sh(is_mac: bool) -> str:
    if is_mac:
        return (
            "PY=$(command -v python3 || echo /usr/bin/python3)\n"
            "$PY - <<'PYEOF'\n"
            "import json, subprocess, urllib.request\n"
            "cfg = json.load(open('/Library/Application Support/LAN-NOC/agent.json'))\n"
            "out = subprocess.check_output(['launchctl', 'list'], text=True, stderr=subprocess.DEVNULL)\n"
            "svcs = []\n"
            "for ln in out.splitlines()[1:401]:\n"
            "    parts = ln.split('\\t')\n"
            "    if len(parts) >= 3:\n"
            "        pid_s, exit_s, lbl = parts[0].strip(), parts[1].strip(), parts[2].strip()\n"
            "        svcs.append({'name': lbl, 'display': lbl, 'status': 'running' if pid_s.isdigit() else 'stopped', 'startup': 'auto', 'pid': int(pid_s) if pid_s.isdigit() else 0})\n"
            "req = urllib.request.Request(cfg['server'].rstrip('/') + '/api/v56/rmm-agent/services/callback', data=json.dumps({'services': svcs, 'tasks': []}).encode('utf-8'), headers={'Authorization': 'Bearer ' + cfg['agent_token'], 'Content-Type': 'application/json'}, method='POST')\n"
            "urllib.request.urlopen(req, timeout=20).read()\n"
            "print(f'Collected {len(svcs)} launchd services')\n"
            "PYEOF\n"
        )
    return (
        "PY=$(command -v python3 || echo /usr/bin/python3)\n"
        "$PY - <<'PYEOF'\n"
        "import json, os, ssl, subprocess, urllib.request\n"
        "cfg = None\n"
        "for cp in ('/etc/lannoc-rmm/agent.json', '/etc/lannoc-rmm/config.json', '/var/lib/lannoc-rmm/agent.json'):\n"
        "    if os.path.isfile(cp):\n"
        "        cfg = json.load(open(cp)); break\n"
        "assert cfg, 'Agent config not found'\n"
        "svcs, tasks = [], []\n"
        "try:\n"
        "    raw = subprocess.check_output(['systemctl', 'list-units', '--type=service', '--all', '--no-pager', '--no-legend', '--plain'], text=True, stderr=subprocess.DEVNULL)\n"
        "    for ln in raw.splitlines()[:400]:\n"
        "        p = ln.split(None, 4)\n"
        "        if len(p) >= 4:\n"
        "            svcs.append({'name': p[0], 'display': p[4] if len(p) > 4 else p[0], 'status': p[3].lower(), 'startup': p[2].lower()})\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    raw_t = subprocess.check_output(['systemctl', 'list-timers', '--all', '--no-pager', '--no-legend', '--plain'], text=True, stderr=subprocess.DEVNULL)\n"
        "    for ln in raw_t.splitlines()[:150]:\n"
        "        p = ln.split()\n"
        "        if len(p) >= 2:\n"
        "            tasks.append({'name': p[-2] if p[-1].endswith('.service') else p[-1], 'path': '', 'status': 'active', 'next_run': ' '.join(p[:2]), 'last_run': ''})\n"
        "except Exception:\n"
        "    pass\n"
        "req = urllib.request.Request(cfg['server'].rstrip('/') + '/api/v56/rmm-agent/services/callback', data=json.dumps({'services': svcs, 'tasks': tasks}).encode('utf-8'), headers={'Authorization': 'Bearer ' + cfg['agent_token'], 'Content-Type': 'application/json'}, method='POST')\n"
        "urllib.request.urlopen(req, timeout=20).read()\n"
        "print(f'Collected {len(svcs)} systemd services and {len(tasks)} timers')\n"
        "PYEOF\n"
    )


def queue_service_operation(
    data_dir: Path,
    agent_id: str,
    action: str,
    service_name: str = "",
    startup: str = "",
    actor: str = "admin",
) -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _append_audit, _load_state, dispatch_signed_command, os_kind

    act = str(action or "").strip().lower()
    if act not in ("list", "start", "stop", "restart", "set_startup"):
        return {"ok": False, "error": "action must be list, start, stop, restart, or set_startup"}

    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error": "Unknown or revoked agent"}
        os_k = os_kind(str(ag.get("os") or ""))

    if act == "list":
        if os_k == "windows":
            scr, sh = _win_list_services_ps(), "powershell"
        else:
            scr, sh = _unix_list_services_sh(is_mac=(os_k == "macos")), "bash"
        return dispatch_signed_command(
            data_dir, agent_id, scr, shell=sh,
            script_name="[Services] Scan services & scheduled tasks",
            timeout_sec=90, actor=actor, inject_sdk=(os_k == "windows"),
        )

    try:
        svc = validate_service_name(service_name)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}

    if act == "set_startup":
        st_mode = str(startup or "").strip().lower()
        if st_mode not in _STARTUP_MODES:
            return {"ok": False, "error": "startup must be auto, manual, or disabled"}
    else:
        st_mode = ""

    if os_k == "windows":
        svc_ps = svc.replace("'", "''")
        if act == "start":
            scr = f"Start-Service -Name '{svc_ps}' -ErrorAction Stop; Write-Output 'Started {svc_ps}'"
        elif act == "stop":
            scr = f"Stop-Service -Name '{svc_ps}' -Force -ErrorAction Stop; Write-Output 'Stopped {svc_ps}'"
        elif act == "restart":
            scr = f"Restart-Service -Name '{svc_ps}' -Force -ErrorAction Stop; Write-Output 'Restarted {svc_ps}'"
        else:
            ps_map = {"auto": "Automatic", "manual": "Manual", "disabled": "Disabled"}
            scr = f"Set-Service -Name '{svc_ps}' -StartupType {ps_map[st_mode]} -ErrorAction Stop; Write-Output 'Set {svc_ps} startup to {ps_map[st_mode]}'"
        sh = "powershell"
    elif os_k == "macos":
        q = shlex.quote(svc)
        if act == "start":
            scr = f"launchctl start {q} || launchctl kickstart -k system/{q}"
        elif act == "stop":
            scr = f"launchctl stop {q}"
        elif act == "restart":
            scr = f"launchctl kickstart -k system/{q} || (launchctl stop {q}; launchctl start {q})"
        else:
            scr = f"launchctl {'enable' if st_mode == 'auto' else 'disable'} system/{q}"
        sh = "bash"
    else:
        q = shlex.quote(svc)
        if act in ("start", "stop", "restart"):
            scr = f"systemctl {act} {q} && echo '{act} OK: {svc}'"
        else:
            sub = "enable" if st_mode == "auto" else ("mask" if st_mode == "disabled" else "disable")
            scr = f"systemctl {sub} {q} && echo 'startup {sub} OK: {svc}'"
        sh = "bash"

    res = dispatch_signed_command(
        data_dir, agent_id, scr, shell=sh,
        script_name=f"[Services] {act} {svc}",
        timeout_sec=60, actor=actor, inject_sdk=False,
    )
    if res.get("ok"):
        _append_audit(data_dir, {
            "action": f"rmm_service_{act}",
            "agent_id": agent_id,
            "service": svc,
            "startup": st_mode,
            "actor": actor,
        })
    return res


def ingest_service_inventory(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _load_state, _now_iso, _save_state

    raw_svcs = body.get("services") if isinstance(body.get("services"), list) else []
    raw_tasks = body.get("tasks") if isinstance(body.get("tasks"), list) else []
    clean_svcs: list[dict[str, Any]] = []
    for s in raw_svcs[:500]:
        if not isinstance(s, dict):
            continue
        nm = str(s.get("name") or "").strip()[:128]
        if not nm:
            continue
        clean_svcs.append({
            "name": nm,
            "display": str(s.get("display") or nm).strip()[:200],
            "status": str(s.get("status") or "unknown").strip().lower()[:32],
            "startup": str(s.get("startup") or "").strip().lower()[:32],
            "pid": int(s.get("pid") or 0) if str(s.get("pid") or "").isdigit() else 0,
        })
    clean_tasks: list[dict[str, Any]] = []
    for tk in raw_tasks[:200]:
        if not isinstance(tk, dict):
            continue
        nm = str(tk.get("name") or "").strip()[:160]
        if not nm:
            continue
        clean_tasks.append({
            "name": nm,
            "path": str(tk.get("path") or "").strip()[:200],
            "status": str(tk.get("status") or "").strip().lower()[:32],
            "next_run": str(tk.get("next_run") or "").strip()[:64],
            "last_run": str(tk.get("last_run") or "").strip()[:64],
        })
    inv = {"services": clean_svcs, "tasks": clean_tasks, "scanned_at": _now_iso()}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        ag["service_inventory"] = inv
        down = evaluate_watched_services(data_dir, st, agent_id, service_inventory=inv)
        ag["watched_services_down"] = down
        _save_state(data_dir, st)
    return {"ok": True, "services": len(clean_svcs), "tasks": len(clean_tasks), "watched_down": len(down)}
