#!/usr/bin/env python3
"""LAN NOC Phase 25.11 / 25.12 / 25.14 — Live Event/Log Tailer + Ollama Explain,
Local Admin / sudo Drift & Account Security Radar, and Unified Docker/Podman Fleet View.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()

_SAFE_CHAN_RE = re.compile(r"^[A-Za-z0-9._:/ -]{1,64}$")
_SAFE_USER_RE = re.compile(r"^[A-Za-z0-9._\\-]{1,64}$")
_SAFE_CID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


LOGS_CALLBACK_PATH = "/api/v56/rmm-agent/logs/callback"
CONTAINERS_CALLBACK_PATH = "/api/v56/rmm-agent/containers/callback"
REGISTRY_CALLBACK_PATH = "/api/v56/rmm-agent/registry/callback"


# These scripts post their results back through the RMM Scripting SDK that dispatch_signed_command injects
# (build_script_preamble): it finds the agent config wherever the agent keeps it, reads its `server` key,
# honours the certificate pin and, on macOS, posts with curl because a stock Mac has no working python3.
def _ps_post(payload_expr: str, path: str) -> str:
    """PowerShell lines that post `payload_expr` (a hashtable literal) to `path`, failing loudly."""
    return (
        "$ErrorActionPreference='Stop'\n"
        "if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
        f"Invoke-RmmCallback {payload_expr} '{path}'\n"
    )


def _sh_post_pipe(path: str) -> str:
    """Shell tail that posts the JSON on stdin to `path` and fails the command if the post fails."""
    return f" | {{ LANNOC_CB_PATH='{path}'; export LANNOC_CB_PATH; _lannoc_cb -; }} || {{ echo 'callback to the server failed' >&2; exit 1; }}\n"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _fleet_path(data_dir: Path) -> Path:
    return Path(data_dir) / "rmm_fleet_ops.json"


def _load_fleet(data_dir: Path) -> dict[str, Any]:
    p = _fleet_path(data_dir)
    base: dict[str, Any] = {
        "logs_by_agent": {},
        "admin_baselines": {},
        "admin_drift_alerts": [],
        "containers_by_agent": {},
    }
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
    return base


def _save_fleet(data_dir: Path, st: dict[str, Any]) -> None:
    p = _fleet_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# ===========================================================================
# 25.11 — Live Event Viewer & journalctl Log Tailer + Ollama AI Explain
# ===========================================================================
def build_log_tail_script(os_kind: str, channel: str = "System", level: str = "all", lines: int = 50, unit: str = "") -> tuple[str, str]:
    """Return (interpreter, script) that emits JSON `{entries: [{ts, level, source, id, message}]}`
    and posts back to `/api/v56/rmm-agent/logs/callback`."""
    n = max(10, min(200, int(lines or 50)))
    lvl = str(level or "all").strip().lower()
    os_l = str(os_kind or "linux").strip().lower()
    if "win" in os_l:
        ch = channel if _SAFE_CHAN_RE.match(channel or "") else "System"
        ch_esc = ch.replace("'", "''")
        lvl_clause = ""
        if lvl == "error":
            lvl_clause = "; Level=@(1,2)"
        elif lvl == "warning":
            lvl_clause = "; Level=@(1,2,3)"
        ps = (
            "$ErrorActionPreference='SilentlyContinue'\n"
            f"$fh = @{{ LogName='{ch_esc}'{lvl_clause} }}\n"
            f"$ev = @(Get-WinEvent -FilterHashtable $fh -MaxEvents {n} | ForEach-Object {{\n"
            "  @{ ts=$_.TimeCreated.ToUniversalTime().ToString('o'); level=$_.LevelDisplayName; source=$_.ProviderName; id=[int]$_.Id; message=([string]$_.Message).Substring(0,[Math]::Min(600,([string]$_.Message).Length)) }\n"
            "})\n"
            + _ps_post("@{ channel='" + ch_esc + "'; entries=$ev }", LOGS_CALLBACK_PATH)
            + "Write-Output ('OK:' + $ev.Count)\n"
        )
        return "powershell", ps

    if "mac" in os_l or "darwin" in os_l:
        # A stock Mac has no working python3: build the JSON in shell (the SDK's _lm_js escapes it) and post with
        # the SDK's curl helper.
        sh = (
            f"RAW=$(log show --last 30m --style compact 2>/dev/null | tail -n {n} || true)\n"
            "E=''\n"
            "while IFS= read -r l; do\n"
            "  [ -n \"$l\" ] || continue\n"
            "  lv=Info; case \"$l\" in *Error*) lv=Error;; *Fault*) lv=Warning;; esac\n"
            "  E=\"${E:+$E,}{\\\"ts\\\":\\\"$(_lm_js \"${l:0:19}\")\\\",\\\"level\\\":\\\"$lv\\\",\\\"source\\\":\\\"macOS\\\",\\\"id\\\":0,\\\"message\\\":\\\"$(_lm_js \"${l:0:600}\")\\\"}\"\n"
            "done <<< \"$RAW\"\n"
            "printf '{\"channel\":\"macOS\",\"entries\":[%s]}' \"$E\"" + _sh_post_pipe(LOGS_CALLBACK_PATH)
            + "echo \"OK:$(printf '%s\\n' \"$RAW\" | grep -c . || true)\"\n"
        )
        return "bash", sh

    # Linux journalctl: python3 runs journalctl itself (passing the output as one argument hits Linux's 128 KiB
    # per-argument limit) and writes the payload to a temp file that the SDK callback posts.
    cmd = ["journalctl", "--no-pager", "-o", "json", "-n", str(n)]
    if unit and _SAFE_CHAN_RE.match(unit):
        cmd += ["-u", unit]
    if lvl == "error":
        cmd += ["-p", "err"]
    elif lvl == "warning":
        cmd += ["-p", "warning"]
    ch_lbl = unit or "journalctl"
    sh = (
        "_LM_T=$(mktemp); trap 'rm -f \"$_LM_T\"' EXIT\n"
        "python3 - \"$_LM_T\" <<'PY' || exit 1\n"
        "import json, subprocess, sys\n"
        "from datetime import datetime, timezone\n"
        f"cmd = {json.dumps(cmd)}\n"
        "try:\n"
        "    out = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout\n"
        "except Exception:\n"
        "    out = ''\n"
        "pmap = {'0':'Emergency','1':'Alert','2':'Critical','3':'Error','4':'Warning','5':'Notice','6':'Info','7':'Debug'}\n"
        "entries = []\n"
        "for ln in out.splitlines():\n"
        "  try:\n"
        "    o = json.loads(ln)\n"
        "    us = int(o.get('__REALTIME_TIMESTAMP') or 0)\n"
        "    ts = datetime.fromtimestamp(us/1e6, timezone.utc).isoformat().replace('+00:00','Z') if us else ''\n"
        "    entries.append({'ts': ts, 'level': pmap.get(str(o.get('PRIORITY','6')), 'Info'), 'source': str(o.get('_SYSTEMD_UNIT') or o.get('SYSLOG_IDENTIFIER') or 'kernel')[:64], 'id': int(o.get('_PID') or 0), 'message': str(o.get('MESSAGE') or '')[:600]})\n"
        "  except Exception:\n"
        "    pass\n"
        f"open(sys.argv[1], 'w').write(json.dumps({{'channel': {json.dumps(ch_lbl)}, 'entries': entries}}))\n"
        "print('OK:' + str(len(entries)))\n"
        "PY\n"
        "cat \"$_LM_T\"" + _sh_post_pipe(LOGS_CALLBACK_PATH)
    )
    return "bash", sh


def store_log_snapshot(data_dir: Path, agent_id: str, channel: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    clean = []
    for e in (entries or [])[:250]:
        if not isinstance(e, dict):
            continue
        clean.append({
            "ts": str(e.get("ts") or "")[:40],
            "level": str(e.get("level") or "Info")[:24],
            "source": str(e.get("source") or "")[:80],
            "id": int(e.get("id") or 0) if str(e.get("id") or "0").lstrip("-").isdigit() else 0,
            "message": str(e.get("message") or "")[:800],
        })
    snap = {"channel": str(channel or "System")[:64], "updated_at": _now_iso(), "entries": clean}
    with _LOCK:
        st = _load_fleet(data_dir)
        st.setdefault("logs_by_agent", {})[agent_id] = snap
        _save_fleet(data_dir, st)
    return {"ok": True, "count": len(clean), "snapshot": snap}


def get_log_snapshot(data_dir: Path, agent_id: str) -> dict[str, Any]:
    with _LOCK:
        st = _load_fleet(data_dir)
        snap = st.get("logs_by_agent", {}).get(agent_id) or {"channel": "System", "updated_at": "", "entries": []}
    return {"ok": True, "snapshot": snap}


def explain_log_entry_ai(
    entry: dict[str, Any],
    ollama_url: str = "",
    ollama_model: str = "llama3.2",
    os_kind: str = "",
) -> dict[str, Any]:
    """Explain a Windows Event / journalctl log entry via local Ollama (with clean heuristic fallback)."""
    lvl = str(entry.get("level") or "Error")[:32]
    src = str(entry.get("source") or "System")[:80]
    eid = str(entry.get("id") or "")[:16]
    msg = str(entry.get("message") or "")[:1000]
    if not msg:
        return {"ok": False, "error": "Log entry message is required"}

    if ollama_url and re.match(r"^https?://", ollama_url, re.I):
        prompt = (
            f"You are an expert sysadmin. Briefly explain this {os_kind or 'OS'} log entry "
            f"(Level: {lvl}, Source: {src}, Event ID: {eid}) in 3 short bullet points: "
            f"1) What happened, 2) Likely root cause, 3) Recommended fix.\n\nLog:\n{msg}"
        )
        try:
            body = json.dumps({"model": ollama_model or "llama3.2", "prompt": prompt, "stream": False}).encode("utf-8")
            req = urllib.request.Request(
                ollama_url.rstrip("/") + "/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = str(data.get("response") or "").strip()
                if txt:
                    return {"ok": True, "source": "ollama", "model": ollama_model or "llama3.2", "explanation": txt}
        except Exception:
            pass

    # Deterministic offline heuristic fallback when Ollama is unreachable/unconfigured
    low = msg.lower()
    exp_key = "v84LogExplainGeneric"
    cause = "Service or system component reported an abnormal condition."
    fix = "Inspect surrounding events in the same channel and verify service health & disk/memory headroom."
    if "disk" in low or "ntfs" in low or "i/o" in low or "bad block" in low:
        exp_key = "v84LogExplainDisk"
        cause = "Storage I/O error or filesystem corruption detected."
        fix = "Check S.M.A.R.T. health immediately, verify backups, and run chkdsk / fsck."
    elif "timeout" in low or "timed out" in low or "unreachable" in low or "connection refused" in low:
        exp_key = "v84LogExplainNetwork"
        cause = "Network or dependent service failed to respond in time."
        fix = "Verify target service is running, check firewall/DNS, and test latency."
    elif "permission" in low or "access denied" in low or "authentication" in low or "failed password" in low:
        exp_key = "v84LogExplainAuth"
        cause = "Authentication failure or insufficient permissions."
        fix = "Check account lockout/credentials, service account rights, and audit for brute-force activity."
    elif "out of memory" in low or "oom" in low:
        exp_key = "v84LogExplainOom"
        cause = "System exhausted available RAM/swap and terminated a process."
        fix = "Identify memory-leaking processes in Processes tab and increase RAM or container memory limits."
    elif "certificate" in low or "tls" in low or "ssl" in low or "expired" in low:
        exp_key = "v84LogExplainTls"
        cause = "TLS/SSL certificate validation or expiration error."
        fix = "Check TLS Certificate Expiry Radar and renew or trust the certificate chain."
    event_id_str = f" (ID {eid})" if eid and eid != "0" else ""
    explanation = (
        f"• What happened: [{lvl}] {src}{event_id_str}\n"
        f"• Likely cause: {cause}\n"
        f"• Recommended action: {fix}"
    )
    return {
        "ok": True,
        "source": "heuristic",
        "model": "builtin",
        "explanation": explanation,
        "explanation_key": exp_key,
        "explanation_params": {"level": lvl, "source": src, "event_id": event_id_str},
    }


# ===========================================================================
# 25.12 — Local Admin / sudo Drift & Account Security Radar
# ===========================================================================
def _extract_admins(agent: dict[str, Any]) -> list[str]:
    tel = agent.get("last_telemetry") if isinstance(agent.get("last_telemetry"), dict) else {}
    users = tel.get("local_users") or tel.get("users") or []
    admins: set[str] = set()
    for u in users:
        if not isinstance(u, dict):
            continue
        name = str(u.get("name") or u.get("username") or "").strip()
        if not name:
            continue
        is_adm = bool(u.get("is_admin") or u.get("admin") or u.get("sudo"))
        groups = u.get("groups") or []
        if isinstance(groups, str):
            groups = [groups]
        if any(str(g).strip().lower() in ("administrators", "admin", "sudo", "wheel", "domain admins") for g in groups):
            is_adm = True
        if is_adm:
            admins.add(name)
    return sorted(admins)


def check_admin_drift(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    aid = str(agent.get("agent_id") or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id required"}
    current = _extract_admins(agent)
    with _LOCK:
        st = _load_fleet(data_dir)
        baselines = st.setdefault("admin_baselines", {})
        if aid not in baselines:
            baselines[aid] = {"admins": current, "accepted_at": _now_iso()}
            _save_fleet(data_dir, st)
            return {"ok": True, "drift": False, "added": [], "removed": [], "baseline": current, "current": current}
        base_set = set(baselines[aid].get("admins") or [])
        cur_set = set(current)
        added = sorted(cur_set - base_set)
        removed = sorted(base_set - cur_set)
        drift = bool(added)
        if added:
            alerts = st.setdefault("admin_drift_alerts", [])
            # Avoid duplicate identical alert spam
            key = f"{aid}:{','.join(added)}"
            if not any(a.get("dedup_key") == key and not a.get("acknowledged") for a in alerts):
                alerts.insert(0, {
                    "id": f"adm_{len(alerts) + 1}_{int(datetime.now(timezone.utc).timestamp())}",
                    "dedup_key": key,
                    "agent_id": aid,
                    "hostname": str(agent.get("hostname") or aid),
                    "added_admins": added,
                    "removed_admins": removed,
                    "detected_at": _now_iso(),
                    "acknowledged": False,
                })
                st["admin_drift_alerts"] = alerts[:200]
                _save_fleet(data_dir, st)
    return {"ok": True, "drift": drift, "added": added, "removed": removed, "baseline": sorted(base_set), "current": current}


def accept_admin_baseline(data_dir: Path, agent: dict[str, Any]) -> dict[str, Any]:
    aid = str(agent.get("agent_id") or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id required"}
    current = _extract_admins(agent)
    with _LOCK:
        st = _load_fleet(data_dir)
        st.setdefault("admin_baselines", {})[aid] = {"admins": current, "accepted_at": _now_iso()}
        for a in st.get("admin_drift_alerts", []):
            if a.get("agent_id") == aid:
                a["acknowledged"] = True
        _save_fleet(data_dir, st)
    return {"ok": True, "baseline": current}


def get_admin_drift_status(data_dir: Path, agent: dict[str, Any] | None = None) -> dict[str, Any]:
    with _LOCK:
        st = _load_fleet(data_dir)
        alerts = [a for a in st.get("admin_drift_alerts", []) if not a.get("acknowledged")]
        if agent:
            aid = str(agent.get("agent_id") or "")
            base = (st.get("admin_baselines", {}).get(aid) or {}).get("admins") or []
            cur = _extract_admins(agent)
            added = sorted(set(cur) - set(base)) if base else []
            return {"ok": True, "baseline": base, "current": cur, "added": added, "drift": bool(added), "alerts": [a for a in alerts if a.get("agent_id") == aid]}
    return {"ok": True, "alerts": alerts}


def build_account_action_script(os_kind: str, action: str, username: str, new_password: str = "") -> tuple[str, str] | tuple[None, str]:
    act = str(action or "").strip().lower()
    if act not in ("unlock", "disable", "enable", "reset_password"):
        return None, f"Unsupported account action '{act}'"
    uname = str(username or "").strip()
    if not _SAFE_USER_RE.match(uname):
        return None, "Invalid username"
    if act == "reset_password" and len(new_password or "") < 8:
        return None, "New password must be at least 8 characters"

    os_l = str(os_kind or "linux").strip().lower()
    if "win" in os_l:
        u_esc = uname.replace("'", "''")
        if act == "disable":
            return "powershell", f"Disable-LocalUser -Name '{u_esc}'; Write-Output 'OK:disabled'"
        if act == "enable":
            return "powershell", f"Enable-LocalUser -Name '{u_esc}'; Write-Output 'OK:enabled'"
        if act == "unlock":
            return "powershell", f"Enable-LocalUser -Name '{u_esc}'; net user '{u_esc}' /active:yes; Write-Output 'OK:unlocked'"
        pw_esc = new_password.replace("'", "''")
        return "powershell", (
            f"$sec = ConvertTo-SecureString '{pw_esc}' -AsPlainText -Force\n"
            f"Set-LocalUser -Name '{u_esc}' -Password $sec\n"
            "Write-Output 'OK:password_reset'\n"
        )
    # Linux / macOS
    if act == "disable":
        return "bash", f"usermod -L '{uname}' 2>/dev/null || passwd -l '{uname}'; echo OK:disabled"
    if act == "enable" or act == "unlock":
        return "bash", f"usermod -U '{uname}' 2>/dev/null || passwd -u '{uname}'; echo OK:unlocked"
    # reset_password via chpasswd (avoiding shell expansion with single-quoted heredoc)
    safe_pw = new_password.replace("\n", "").replace("\r", "")
    return "bash", f"chpasswd <<'LANNOC_EOF'\n{uname}:{safe_pw}\nLANNOC_EOF\necho OK:password_reset"


# ===========================================================================
# 25.14 — Unified Docker / Podman Fleet View
# ===========================================================================
def build_container_op_script(os_kind: str, action: str = "list", container_id: str = "", image: str = "") -> tuple[str, str] | tuple[None, str]:
    act = str(action or "list").strip().lower()
    if act not in ("list", "logs", "restart", "start", "stop", "pull_update"):
        return None, f"Unsupported container action '{act}'"
    cid = str(container_id or "").strip()
    if act != "list" and not _SAFE_CID_RE.match(cid):
        return None, "Invalid container_id"
    os_l = str(os_kind or "linux").strip().lower()
    if "win" in os_l:
        if act == "list":
            ps = (
                "$ErrorActionPreference='SilentlyContinue'\n"
                "$rt = if (Get-Command docker -ErrorAction SilentlyContinue) { 'docker' } elseif (Get-Command podman -ErrorAction SilentlyContinue) { 'podman' } else { '' }\n"
                "$rows = @()\n"
                "if ($rt) {\n"
                "  $raw = & $rt ps -a --format '{{json .}}'\n"
                "  foreach ($ln in $raw) { try { $o = $ln | ConvertFrom-Json; $rows += @{ id=$o.ID; name=$o.Names; image=$o.Image; status=$o.Status; state=$o.State; runtime=$rt } } catch {} }\n"
                "}\n"
                + _ps_post("@{ runtime=$rt; containers=$rows }", CONTAINERS_CALLBACK_PATH)
                + "Write-Output ('OK:' + $rows.Count)\n"
            )
            return "powershell", ps
        if act == "logs":
            return "powershell", f"$rt = if (Get-Command docker -EA SilentlyContinue) {{'docker'}} else {{'podman'}}; & $rt logs --tail 100 '{cid}'"
        if act == "pull_update":
            img_clean = re.sub(r"[^A-Za-z0-9._:/@-]", "", str(image or ""))[:160]
            return "powershell", f"$rt = if (Get-Command docker -EA SilentlyContinue) {{'docker'}} else {{'podman'}}; if ('{img_clean}') {{ & $rt pull '{img_clean}' }}; & $rt restart '{cid}'"
        return "powershell", f"$rt = if (Get-Command docker -EA SilentlyContinue) {{'docker'}} else {{'podman'}}; & $rt {act} '{cid}'"

    # Linux / macOS
    if act == "list":
        # Plain shell (no python3, so it also runs on a stock Mac): send the runtime's own JSON lines and let
        # store_container_snapshot map Docker/Podman field names.
        sh = (
            "RT=$(command -v docker || command -v podman || true)\n"
            "ROWS=''; STATS=''\n"
            "if [ -n \"$RT\" ]; then\n"
            "  ROWS=$(\"$RT\" ps -a --format '{{json .}}' 2>/dev/null | grep '^{' | paste -s -d, - || true)\n"
            "  STATS=$(\"$RT\" stats --no-stream --format '{{json .}}' 2>/dev/null | grep '^{' | paste -s -d, - || true)\n"
            "fi\n"
            "printf '{\"runtime\":\"%s\",\"containers\":[%s],\"stats\":[%s]}' \"$(basename \"${RT:-none}\")\" \"$ROWS\" \"$STATS\""
            + _sh_post_pipe(CONTAINERS_CALLBACK_PATH)
            + "echo \"OK:${RT:-no container runtime}\"\n"
        )
        return "bash", sh
    if act == "logs":
        return "bash", f"RT=$(command -v docker || command -v podman); $RT logs --tail 100 '{cid}' 2>&1"
    if act == "pull_update":
        img_clean = re.sub(r"[^A-Za-z0-9._:/@-]", "", str(image or ""))[:160]
        return "bash", f"RT=$(command -v docker || command -v podman); [ -n '{img_clean}' ] && $RT pull '{img_clean}'; $RT restart '{cid}'"
    return "bash", f"RT=$(command -v docker || command -v podman); $RT {act} '{cid}'"


def _pick(c: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        v = c.get(k)
        if v not in (None, "", []):
            return v
    return ""


def store_container_snapshot(data_dir: Path, agent_id: str, runtime: str, containers: list[dict[str, Any]], stats: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Store a container list. Rows may use our own keys or the raw `docker/podman ps --format '{{json .}}'`
    keys (ID, Names, Image, Status, State); `stats` rows (`docker stats --format '{{json .}}'`) add CPU/memory."""
    smap: dict[str, dict[str, Any]] = {}
    for s in (stats or [])[:400]:
        if isinstance(s, dict):
            sid = str(_pick(s, "ID", "Id", "id", "ContainerID"))[:12]
            if sid:
                smap[sid] = s
    clean = []
    for c in (containers or [])[:200]:
        if not isinstance(c, dict):
            continue
        cid = str(_pick(c, "id", "ID", "Id"))[:64]
        name = _pick(c, "name", "Names", "Name")
        if isinstance(name, list):
            name = ",".join(str(x) for x in name)
        name = str(name).lstrip("/")
        st = smap.get(cid[:12], {})
        status = str(_pick(c, "status", "Status"))[:80]
        state = str(_pick(c, "state", "State")).lower()[:24]
        try:
            restarts = int(_pick(c, "restart_count", "RestartCount", "Restarts") or 0)
        except (TypeError, ValueError):
            restarts = 0
        restart_loop = (state == "restarting") or ("restarting" in status.lower()) or (restarts >= 3)
        clean.append({
            "id": cid,
            "name": name[:80],
            "image": str(_pick(c, "image", "Image"))[:140],
            "status": status,
            "state": state or ("running" if status.lower().startswith("up") else "exited"),
            "cpu": str(_pick(c, "cpu") or _pick(st, "CPUPerc", "CPU"))[:16],
            "mem": str(_pick(c, "mem") or _pick(st, "MemUsage", "MemUsageBytes"))[:32],
            "runtime": str(c.get("runtime") or runtime or "docker")[:16],
            "restart_count": restarts,
            "restart_loop": restart_loop,
        })
    snap = {"runtime": str(runtime or "docker")[:16], "updated_at": _now_iso(), "containers": clean}
    with _LOCK:
        st = _load_fleet(data_dir)
        st.setdefault("containers_by_agent", {})[agent_id] = snap
        _save_fleet(data_dir, st)
    return {"ok": True, "count": len(clean)}


def get_fleet_containers(data_dir: Path, agents_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    with _LOCK:
        st = _load_fleet(data_dir)
        by_ag = dict(st.get("containers_by_agent") or {})
    rows: list[dict[str, Any]] = []
    seen_hosts: set[str] = set()
    for aid, snap in by_ag.items():
        ag = agents_by_id.get(aid) or {}
        hn = str(ag.get("hostname") or aid)
        seen_hosts.add(aid)
        for c in (snap.get("containers") or []):
            row = dict(c)
            row["agent_id"] = aid
            row["hostname"] = hn
            row["updated_at"] = snap.get("updated_at") or ""
            rows.append(row)
    # Also include any containers reported directly inside heartbeat telemetry
    for aid, ag in (agents_by_id or {}).items():
        if aid in seen_hosts:
            continue
        tel = ag.get("last_telemetry") if isinstance(ag.get("last_telemetry"), dict) else {}
        for c in (tel.get("containers") or []):
            if not isinstance(c, dict):
                continue
            status = str(c.get("status") or "")[:80]
            state = str(c.get("state") or "").lower()[:24]
            row = {
                "agent_id": aid,
                "hostname": str(ag.get("hostname") or aid),
                "id": str(c.get("id") or "")[:64],
                "name": str(c.get("name") or "")[:80],
                "image": str(c.get("image") or "")[:140],
                "status": status,
                "state": state or ("running" if status.lower().startswith("up") else "exited"),
                "cpu": str(c.get("cpu") or "")[:16],
                "mem": str(c.get("mem") or "")[:32],
                "runtime": str(c.get("runtime") or "docker")[:16],
                "restart_count": int(c.get("restart_count") or 0),
                "restart_loop": (state == "restarting") or ("restarting" in status.lower()),
                "updated_at": str(ag.get("last_seen_at") or ""),
            }
            rows.append(row)
    loops = sum(1 for r in rows if r.get("restart_loop"))
    running = sum(1 for r in rows if r.get("state") == "running")
    return {"ok": True, "containers": rows, "total": len(rows), "running": running, "restart_loops": loops}
