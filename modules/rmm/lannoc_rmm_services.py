#!/usr/bin/env python3
"""Z9 Control Center: services and scheduled tasks of RMM endpoints, and the watched services that alert when they stop."""

from __future__ import annotations

import re
import secrets
import shlex
from pathlib import Path
from typing import Any

_SVC_NAME_RE = re.compile(r"[\w.@:$\\+#(){}& \-]{1,128}")
_STARTUP_MODES = ("auto", "manual", "disabled")
SERVICES_CALLBACK_PATH = "/api/v56/rmm-agent/services/callback"
# What counts as working. "exited" and "idle" are one-shot services on Linux that did their job; a service on its way up
# is given time until the next check.
_UP = {"running", "active", "started", "ok", "exited", "idle", "reload", "start", "start-pre", "start-post",
       "start pending", "startpending", "continue pending", "continuepending"}
_TELEMETRY_LIST_MAX = 20  # agents list at most this many stopped services


def _name_ok(name: str) -> bool:
    return bool(_SVC_NAME_RE.fullmatch(name)) and ".." not in name and not name.startswith("-")


def validate_service_name(name: str) -> str:
    s = str(name or "").strip()
    if not _name_ok(s):
        raise ValueError("Invalid service name.")
    return s


def service_key(name: Any) -> str:
    """The name to compare by: "nginx" and "nginx.service" are the same service."""
    s = str(name or "").strip().lower()
    return s[:-8] if s.endswith(".service") else s


def _split_names(items: Any) -> tuple[list[str], list[str]]:
    """(names that can be used, names that cannot), without repeats."""
    if isinstance(items, str):
        raw = [x.strip() for x in re.split(r"[\r\n,;]+", items) if x.strip()]
    elif isinstance(items, list):
        raw = [str(x or "").strip() for x in items if str(x or "").strip()]
    else:
        raw = []
    out: list[str] = []
    bad: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not _name_ok(item) or len(out) >= 200:
            bad.append(item[:128])
        elif service_key(item) not in seen:
            seen.add(service_key(item))
            out.append(item)
    return out, bad


def _clean_name_list(items: Any) -> list[str]:
    return _split_names(items)[0]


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
    from lannoc_rmm_agent import resolve_group_agent_ids
    ag = (state.get("agents") or {}).get(agent_id) or {}
    own_w = _clean_name_list(ag.get("watched_services") or [])
    own_i = _clean_name_list(ag.get("ignored_services") or [])
    grp_w: list[str] = []
    grp_i: list[str] = []
    ag_cust = str(ag.get("customer_id") or "")
    for g in state.get("asset_groups") or []:
        gw = _clean_name_list(g.get("watched_services") or [])
        gi = _clean_name_list(g.get("ignored_services") or [])
        if (gw or gi) and agent_id in resolve_group_agent_ids(state, g):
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
    w_list, w_bad = _split_names(watched)
    i_list, i_bad = _split_names(ignored)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        if tt == "group":
            grp = next((g for g in st.get("asset_groups") or [] if g.get("id") == tid), None)
            if grp is None:
                return {"ok": False, "error_key": "v90ErrGroupGone", "error": "Unknown Asset Group"}
            grp["watched_services"] = w_list
            grp["ignored_services"] = i_list
        else:
            ag = (st.get("agents") or {}).get(tid)
            if not isinstance(ag, dict):
                return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown agent"}
            ag["watched_services"] = w_list
            ag["ignored_services"] = i_list
        for aid, rec in (st.get("agents") or {}).items():
            if rec.get("watched_services_down"):
                update_watched_services(data_dir, st, aid, {})  # what is no longer watched is no longer down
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
    return {"ok": True, "target_type": tt, "target_id": tid, **eff, "rejected": w_bad + i_bad}


def names_to_watch(watchlist: dict[str, Any]) -> list[str]:
    ignored = {service_key(x) for x in watchlist["effective_ignored"]}
    return [s for s in watchlist["effective_watched"] if service_key(s) not in ignored]


def update_watched_services(data_dir: Path, state: dict[str, Any], agent_id: str, statuses: dict[str, str], complete: bool = False) -> list[dict[str, Any]]:
    """Compares service states with the watchlist and keeps the endpoint's list of watched services that are down.

    A service that goes down gets one alert (and ticket), which goes away when it runs again. `complete` says that
    `statuses` holds every service of the endpoint, so a watched one that is not in it is not installed. Without it, a
    service that is not in `statuses` stays as it was. Call it with _STATE_LOCK held and save the state after."""
    from lannoc_rmm_agent import _alert_i18n, _now_iso, _psa_alert_ticket, _psa_close_alert_tickets, emit_rmm_event
    ag = (state.get("agents") or {}).get(agent_id)
    if not isinstance(ag, dict):
        return []
    known = {service_key(k): str(v or "").strip().lower() for k, v in statuses.items()}
    before = {service_key(d.get("service")): d for d in ag.get("watched_services_down") or [] if isinstance(d, dict)}
    down: dict[str, dict[str, Any]] = {}
    for svc in names_to_watch(get_effective_service_watchlist(state, agent_id, data_dir)):
        key = service_key(svc)
        if key not in known and not complete:
            if key in before:
                down[key] = before[key]
            continue
        status = known.get(key, "missing") or "unknown"
        if status not in _UP:
            down[key] = {"service": svc, "status": status, "severity": "crit", "since": (before.get(key) or {}).get("since") or _now_iso()}
    ag["watched_services_down"] = list(down.values())
    alerts = ag.setdefault("alerts", [])
    for key in before.keys() - down.keys():
        for al in [a for a in alerts if a.get("service_key") == key]:
            alerts.remove(al)
            _psa_close_alert_tickets(data_dir, agent_id, str(al.get("title") or ""))
    new = [d for k, d in down.items() if k not in before]
    for d in new:
        svc, status = d["service"], d["status"]
        alerts.insert(0, {
            "id": "svc_" + secrets.token_hex(5), "service_key": service_key(svc), "severity": "err", "created_at": _now_iso(),
            "title": f"Watched service is down: {svc}"[:140],
            "message": f"{svc} is not installed on this endpoint." if status == "missing" else f"{svc} is not running (state: {status}).",
            **_alert_i18n("v90AlertSvcTitle", {"service": svc}, "v90AlertSvcMissing" if status == "missing" else "v90AlertSvcMsg",
                          {"service": svc, "status": status}),
        })
        _psa_alert_ticket(data_dir, ag, alerts[0]["title"], "err", alerts[0])
    del alerts[40:]
    if new:
        emit_rmm_event("service_down", {"agent_id": agent_id, "hostname": ag.get("hostname") or agent_id, "services": new})
    return ag["watched_services_down"]


def note_telemetry_services(data_dir: Path, state: dict[str, Any], agent_id: str) -> None:
    """The stopped services a check-in lists. An endpoint without remote execution has only these to go by, so there a
    service that is no longer listed runs again. Call it with _STATE_LOCK held."""
    ag = (state.get("agents") or {}).get(agent_id) or {}
    listed = [s for s in (ag.get("telemetry") or {}).get("services") or [] if isinstance(s, dict) and s.get("name")]
    if not listed and not ag.get("watched_services_down"):
        return
    statuses = {str(s["name"]): str(s.get("status") or "stopped") for s in listed}
    if not (ag.get("capabilities") or {}).get("remote_exec") and len(listed) < _TELEMETRY_LIST_MAX:
        seen = {service_key(n) for n in statuses}
        statuses.update({d["service"]: "running" for d in ag.get("watched_services_down") or [] if service_key(d["service"]) not in seen})
    update_watched_services(data_dir, state, agent_id, statuses)


# --- the scripts ------------------------------------------------------------------------------------------------------

_WIN_LIST = r"""$svcs = @(Get-CimInstance Win32_Service -ErrorAction Stop | Sort-Object Name | Select-Object -First 500 | ForEach-Object {
  @{ name = [string]$_.Name; display = [string]$_.DisplayName; status = ([string]$_.State).ToLower(); startup = ([string]$_.StartMode).ToLower(); pid = [int]($_.ProcessId) }
})
$tasks = @()
try {
  $tasks = @(Get-ScheduledTask -ErrorAction Stop | Where-Object { $_.TaskPath -notlike '\Microsoft\Windows\*' } | Select-Object -First 150 | ForEach-Object {
    $info = Get-ScheduledTaskInfo -TaskName $_.TaskName -TaskPath $_.TaskPath -ErrorAction SilentlyContinue
    @{ name = [string]$_.TaskName; path = [string]$_.TaskPath; status = ([string]$_.State).ToLower(); next_run = if ($info -and $info.NextRunTime) { $info.NextRunTime.ToString('o') } else { '' }; last_run = if ($info -and $info.LastRunTime) { $info.LastRunTime.ToString('o') } else { '' } }
  })
} catch {}
"""

# The state of a one-shot service that is not running but did not fail is "idle": nothing is wrong with it.
_LINUX_LIST = r"""import datetime, json, subprocess, sys
def ctl(*a):
    r = subprocess.run(['systemctl', '--no-pager', *a], capture_output=True, text=True, errors='replace', timeout=40)
    if r.returncode and not r.stdout.strip():
        sys.exit('systemctl: ' + (r.stderr.strip()[:300] or 'failed'))
    return r.stdout
def units(pat, props):
    return [dict(l.split('=', 1) for l in b.splitlines() if '=' in l) for b in ctl('show', pat, '--all', '-p', props).strip().split('\n\n')]
try:
    svcs, seen = [], set()
    for u in units('*.service', 'Id,Description,LoadState,ActiveState,SubState,UnitFileState,Type,Result,MainPID'):
        n = u.get('Id') or ''
        if not n or u.get('LoadState') == 'not-found':
            continue
        idle = u.get('Type') == 'oneshot' and u.get('ActiveState') == 'inactive' and u.get('Result') == 'success'
        seen.add(n)
        svcs.append({'name': n, 'display': u.get('Description') or n, 'status': 'idle' if idle else (u.get('SubState') or 'unknown'),
                     'startup': u.get('UnitFileState') or '', 'pid': int(u.get('MainPID') or 0)})
    for ln in ctl('list-unit-files', '--type=service', '--no-legend').splitlines():
        p = ln.split()
        if len(p) >= 2 and p[0] not in seen and '@.' not in p[0] and p[1] in ('enabled', 'disabled', 'masked'):
            svcs.append({'name': p[0], 'display': p[0], 'status': 'dead', 'startup': p[1], 'pid': 0})
    tasks, times = [], {}
    try:  # exact times, also of timers that count from their last run; older systemd has no JSON here
        iso = lambda us: datetime.datetime.fromtimestamp(us / 1e6, datetime.timezone.utc).isoformat() if us else ''
        times = {t['unit']: [iso(t.get('next')), iso(t.get('last'))] for t in json.loads(ctl('list-timers', '--all', '--output=json'))}
    except (ValueError, KeyError, TypeError, OverflowError, SystemExit):
        pass
    for u in units('*.timer', 'Id,ActiveState,NextElapseUSecRealtime,LastTriggerUSec'):
        if u.get('Id'):
            when = [v if (v := u.get(k) or '') != 'n/a' else '' for k in ('NextElapseUSecRealtime', 'LastTriggerUSec')]
            when = times.get(u['Id']) or when
            tasks.append({'name': u['Id'], 'path': '', 'status': u.get('ActiveState') or '', 'next_run': when[0], 'last_run': when[1]})
except FileNotFoundError:
    sys.exit('This system does not use systemd, so its services cannot be listed.')
svcs.sort(key=lambda s: s['name'].lower())
json.dump({'services': svcs[:500], 'tasks': tasks[:150]}, open(sys.argv[1], 'w'))
print('Collected %d services and %d timers.' % (len(svcs), len(tasks)))
"""

_MAC_LIST = r"""L=$(launchctl list) || exit 1
S=$(printf '%s\n' "$L" | awk -F'\t' 'NR>1 && NF>=3 && c<500 { n=$3; gsub(/[\\"]/,"\\\\&",n); r=($1 ~ /^[0-9]+$/); printf "%s{\"name\":\"%s\",\"status\":\"%s\",\"pid\":%d}", (c++ ? "," : ""), n, (r ? "running" : "stopped"), (r ? $1 : 0) }')
printf '{"services":[%s]}' "$S" """

_SH_STATE = {
    "linux": r"""_z9_state() { systemctl show -p LoadState,ActiveState,SubState,Type,Result -- "$1" 2>/dev/null | awk -F= '{v[$1]=$2} END { if (v["LoadState"]=="not-found" || v["LoadState"]=="") print "missing"; else if (v["ActiveState"]=="inactive" && v["Type"]=="oneshot" && v["Result"]=="success") print "idle"; else print v["SubState"] }'; }
[ -d /run/systemd/system ] || { echo 'This system does not use systemd, so its services cannot be checked.' >&2; exit 1; }
""",
    "macos": r"""_z9_state() { O=$(launchctl print "system/$1" 2>/dev/null) || { echo missing; return; }; case "$O" in *"state = running"*) echo running ;; *) echo stopped ;; esac; }
""",
}


def _list_script(kind: str) -> tuple[str, str]:
    from lannoc_agent_callbacks import _ps_post, _py_post, _sh_post_pipe
    if kind == "windows":
        return "powershell", _WIN_LIST + _ps_post("@{ services = $svcs; tasks = $tasks }", SERVICES_CALLBACK_PATH) + "Write-Output \"Collected $($svcs.Count) services and $($tasks.Count) scheduled tasks\"\n"
    if kind == "macos":
        return "bash", _MAC_LIST + _sh_post_pipe(SERVICES_CALLBACK_PATH)
    return "bash", _py_post(_LINUX_LIST, SERVICES_CALLBACK_PATH)


def _state_script(kind: str, names: list[str]) -> tuple[str, str]:
    """Posts the state of the named services only."""
    from lannoc_common import ps_literal
    from lannoc_agent_callbacks import _ps_post, _sh_post_pipe
    if kind == "windows":
        return "powershell", (
            f"$all = @(Get-Service)\n$o = @(foreach ($n in @({','.join(ps_literal(n) for n in names)})) {{ $s = @($all | Where-Object {{ $_.Name -eq $n -or $_.DisplayName -eq $n }})[0]; "
            "@{ name = $n; status = $(if ($s) { ([string]$s.Status).ToLower() } else { 'missing' }) } })\n"
            + _ps_post("@{ watched = $o }", SERVICES_CALLBACK_PATH))
    return "bash", (
        _SH_STATE["macos" if kind == "macos" else "linux"]
        + f"E=''; for n in {' '.join(shlex.quote(n) for n in names)}; do E=\"${{E:+$E,}}{{\\\"name\\\":\\\"$(printf '%s' \"$n\" | sed 's/[\\\\\"]/\\\\&/g')\\\",\\\"status\\\":\\\"$(_z9_state \"$n\")\\\"}}\"; done\n"
        + "printf '{\"watched\":[%s]}' \"$E\"" + _sh_post_pipe(SERVICES_CALLBACK_PATH))


def wait_script(kind: str, name: str, seconds: int) -> tuple[str, str]:
    """Waits on the endpoint until the service runs. Ends with 0 then, and with 1 when the time is over or there is no such
    service. The last line names the state."""
    from lannoc_common import ps_literal
    if kind == "windows":
        return "powershell", (
            f"$n = {ps_literal(name)}; $end = (Get-Date).AddSeconds({int(seconds)})\n"
            "while ($true) {\n"
            "  $s = @(Get-Service | Where-Object { $_.Name -eq $n -or $_.DisplayName -eq $n })[0]\n"
            "  $st = if ($s) { ([string]$s.Status).ToLower() } else { 'missing' }\n"
            "  if ($st -eq 'running' -or $st -eq 'missing' -or (Get-Date) -ge $end) { break }\n"
            "  Start-Sleep -Seconds 3\n}\n"
            "Write-Output \"SERVICE_STATUS=$st\"\nif ($st -ne 'running') { exit 1 }\nexit 0\n")
    return "bash", (
        _SH_STATE["macos" if kind == "macos" else "linux"]
        + f"END=$(( $(date +%s) + {int(seconds)} ))\n"
        + f"while :; do\n  S=$(_z9_state {shlex.quote(name)})\n"
        + "  case \"$S\" in running|exited|idle|reload) echo \"SERVICE_STATUS=$S\"; exit 0 ;; missing) echo \"SERVICE_STATUS=$S\"; exit 1 ;; esac\n"
        + "  [ \"$(date +%s)\" -lt \"$END\" ] || { echo \"SERVICE_STATUS=$S\"; exit 1; }\n  sleep 3\ndone\n")


def queue_watched_check(data_dir: Path, agent: dict[str, Any], names: list[str]) -> dict[str, Any]:
    from lannoc_rmm_agent import dispatch_signed_command, os_kind
    shell, script = _state_script(os_kind(agent.get("os")), names[:100])
    return dispatch_signed_command(data_dir, str(agent.get("agent_id") or ""), script, shell=shell, script_name="[Services] Check watched services",
                                   timeout_sec=60, actor="schedule", background=True)


def _action_script(kind: str, act: str, svc: str, mode: str) -> tuple[str, str]:
    from lannoc_common import ps_literal
    if kind == "windows":
        name = ps_literal(svc)
        body = {
            "start": f"Start-Service -Name {name}", "stop": f"Stop-Service -Name {name} -Force", "restart": f"Restart-Service -Name {name} -Force",
            "set_startup": f"Set-Service -Name {name} -StartupType {({'auto': 'Automatic', 'manual': 'Manual', 'disabled': 'Disabled'}).get(mode)}",
        }[act]
        shell, tail = _state_script(kind, [svc])
        return shell, f"$ErrorActionPreference='Stop'\n{body}\nWrite-Output 'OK:{act}'\ntry {{\n{tail}}} catch {{}}\n"
    q = shlex.quote(svc)
    if kind == "macos":
        body = {
            "start": f"launchctl kickstart system/{q} || launchctl start {q}", "stop": f"launchctl kill SIGTERM system/{q} || launchctl stop {q}",
            "restart": f"launchctl kickstart -k system/{q}", "set_startup": f"launchctl {'enable' if mode == 'auto' else 'disable'} system/{q}",
        }[act]
    else:
        body = {
            "start": f"systemctl start -- {q}", "stop": f"systemctl stop -- {q}", "restart": f"systemctl restart -- {q}",
            # A masked service must be unmasked before it can be set to start again.
            "set_startup": f"systemctl mask -- {q}" if mode == "disabled" else f"{{ systemctl unmask -- {q} >/dev/null 2>&1; systemctl {'enable' if mode == 'auto' else 'disable'} -- {q}; }}",
        }[act]
    shell, tail = _state_script(kind, [svc])
    return shell, f"{{ {body}; }} || exit 1\necho 'OK:{act}'\nsleep 1\n(\n{tail}) >/dev/null 2>&1 || true\n"


def queue_service_operation(data_dir: Path, agent_id: str, action: str, service_name: str = "", startup: str = "", actor: str = "admin") -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _append_audit, _load_state, dispatch_signed_command, os_kind

    act = str(action or "").strip().lower()
    if act not in ("list", "start", "stop", "restart", "set_startup"):
        return {"ok": False, "error": "action must be list, start, stop, restart, or set_startup"}
    with _STATE_LOCK:
        ag = (_load_state(data_dir).get("agents") or {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
    if act == "list":
        shell, script = _list_script(kind)
        return dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name="[Services] Scan services & scheduled tasks",
                                       timeout_sec=90, actor=actor)
    try:
        svc = validate_service_name(service_name)
    except ValueError as exc:
        return {"ok": False, "error_key": "v90ErrSvcName", "error": str(exc)}
    mode = str(startup or "").strip().lower() if act == "set_startup" else ""
    if act == "set_startup" and mode not in _STARTUP_MODES:
        return {"ok": False, "error": "startup must be auto, manual, or disabled"}
    shell, script = _action_script(kind, act, svc, mode)
    res = dispatch_signed_command(data_dir, agent_id, script, shell=shell, script_name=f"[Services] {act} {svc}", timeout_sec=90, actor=actor)
    if res.get("ok"):
        _append_audit(data_dir, {"action": f"rmm_service_{act}", "agent_id": agent_id, "service": svc, "startup": mode, "actor": actor})
    return res


def _ingest_states(data_dir: Path, agent_id: str, rows: list[Any]) -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _load_state, _now_iso, _save_state
    states = {str(r.get("name") or "")[:128]: str(r.get("status") or "unknown").strip().lower()[:32] for r in rows[:100] if isinstance(r, dict) and r.get("name")}
    keys = {service_key(n): v for n, v in states.items()}
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = (st.get("agents") or {}).get(agent_id)
        if not ag:
            return {"ok": False, "error": "Unknown agent"}
        for row in (ag.get("service_inventory") or {}).get("services") or []:
            if service_key(row.get("name")) in keys:
                row.update(status=keys[service_key(row.get("name"))], checked_at=_now_iso())
        down = update_watched_services(data_dir, st, agent_id, states)
        _save_state(data_dir, st)
    return {"ok": True, "services": len(states), "watched_down": len(down)}


def ingest_service_inventory(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    from lannoc_rmm_agent import _STATE_LOCK, _load_state, _now_iso, _save_state

    if isinstance(body.get("watched"), list):
        return _ingest_states(data_dir, agent_id, body["watched"])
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
    if not clean_svcs:
        return {"ok": False, "error": "The list of services is empty"}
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
        states = {s["display"]: s["status"] for s in clean_svcs} | {s["name"]: s["status"] for s in clean_svcs}
        down = update_watched_services(data_dir, st, agent_id, states, complete=True)
        _save_state(data_dir, st)
    return {"ok": True, "services": len(clean_svcs), "tasks": len(clean_tasks), "watched_down": len(down)}
