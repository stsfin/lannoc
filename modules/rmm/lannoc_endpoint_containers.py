"""Docker and Podman containers of all endpoints: the scripts that list, change and update them, and the list the page shows."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_agent_callbacks import CONTAINERS_CALLBACK_PATH, _os, _ps_post, _sh_post_pipe
from lannoc_common import to_float
from lannoc_endpoint_snapshots import _LOCK, _load_fleet, _now_iso, _save_fleet


_SAFE_CID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_WIN_CONTAINERS = r"""$ErrorActionPreference='Stop'
$rt = if (Get-Command docker -ErrorAction SilentlyContinue) { 'docker' } elseif (Get-Command podman -ErrorAction SilentlyContinue) { 'podman' } else { '' }
"""
_WIN_LIST = r"""$rows = @()
if ($rt) {
  $ErrorActionPreference='Continue'
  $raw = & $rt ps -a --format '{{json .}}'
  if ($LASTEXITCODE -ne 0) { throw "$rt could not list its containers" }
  foreach ($ln in $raw) { try { $o = $ln | ConvertFrom-Json; $rows += @{ id=$o.ID; name=$o.Names; image=$o.Image; status=$o.Status; state=$o.State; runtime=$rt } } catch {} }
}
"""
_WIN_UPDATE = r"""$ErrorActionPreference='Continue'
$i = @(& $rt inspect $c | ConvertFrom-Json)[0]; if (-not $i) { exit 1 }
$img = [string]$i.Config.Image; $l = $i.Config.Labels
& $rt pull $img; if ($LASTEXITCODE -ne 0) { exit 1 }
$new = @(& $rt image inspect $img | ConvertFrom-Json)[0].Id
$svc = [string]$l.'com.docker.compose.service'; $files = @(([string]$l.'com.docker.compose.project.config_files') -split ',' | Where-Object { $_ })
if (([string]$new -replace '^sha256:','') -eq ([string]$i.Image -replace '^sha256:','')) { Write-Output "OK:latest The container already runs the newest $img." }
elseif ($svc -and $files.Count -and -not @($files | Where-Object { -not (Test-Path -LiteralPath $_) }).Count) {
  $a = @('compose', '-p', [string]$l.'com.docker.compose.project', '--project-directory', [string]$l.'com.docker.compose.project.working_dir'); foreach ($f in $files) { $a += '-f'; $a += $f }
  foreach ($f in @(([string]$l.'com.docker.compose.project.environment_file') -split ',' | Where-Object { $_ })) { $a += '--env-file'; $a += $f }
  & $rt @a up -d --no-deps $svc; if ($LASTEXITCODE -ne 0) { exit 1 }
  Write-Output "OK:updated $svc runs the new $img now."
} else { [Console]::Error.WriteLine("The new $img was downloaded, but the container still runs the old one: it was not made with Docker Compose, so create it again with its own options."); $script:z9rc = 1 }
"""
_SH_CONTAINERS = "RT=$(command -v docker || command -v podman || true)\n"
_SH_LIST = r"""ROWS=''; STATS=''
if [ -n "$RT" ]; then
  RAW=$("$RT" ps -a --format '{{json .}}') || { echo "$RT could not list its containers" >&2; exit 1; }
  ROWS=$(printf '%s\n' "$RAW" | grep '^{' | paste -s -d, - || true)
  STATS=$("$RT" stats --no-stream --format '{{json .}}' 2>/dev/null | grep '^{' | paste -s -d, - || true)
fi
"""
# A container keeps the image it was made from, so a restart runs the old one again: it has to be made anew, which
# Docker Compose can do from the files its labels name.
_SH_UPDATE = r"""lbl() { "$RT" inspect -f "{{index .Config.Labels \"$1\"}}" "$C" 2>/dev/null | grep -v '^<no value>$'; }
IMG=$("$RT" inspect -f '{{.Config.Image}}' "$C") || exit 1
OLD=$("$RT" inspect -f '{{.Image}}' "$C")
"$RT" pull "$IMG" || exit 1
NEW=$("$RT" image inspect -f '{{.Id}}' "$IMG")
SVC=$(lbl com.docker.compose.service); FILES=$(lbl com.docker.compose.project.config_files); ENVF=$(lbl com.docker.compose.project.environment_file)
have() { [ -n "$FILES" ] || return 1; ( IFS=,; for f in $FILES; do [ -f "$f" ] || exit 1; done ); }
if [ "${NEW#sha256:}" = "${OLD#sha256:}" ]; then echo "OK:latest The container already runs the newest $IMG."
elif [ -n "$SVC" ] && have; then
  set -- -p "$(lbl com.docker.compose.project)" --project-directory "$(lbl com.docker.compose.project.working_dir)"
  O=$IFS; IFS=,; for f in $FILES; do set -- "$@" -f "$f"; done; for f in $ENVF; do set -- "$@" --env-file "$f"; done; IFS=$O
  if "$RT" compose version >/dev/null 2>&1; then "$RT" compose "$@" up -d --no-deps "$SVC"; else "$(command -v docker-compose || command -v podman-compose || echo docker-compose)" "$@" up -d --no-deps "$SVC"; fi || exit 1
  echo "OK:updated $SVC runs the new $IMG now."
else echo "The new $IMG was downloaded, but the container still runs the old one: it was not made with Docker Compose, so create it again with its own options." >&2; RC=1; fi
"""


def build_container_op_script(os_kind: str, action: str = "list", container_id: str = "") -> tuple[str, str] | tuple[None, dict[str, str]]:
    """(shell, script), or (None, why not as error_key and error). An action also sends the new list of containers."""
    act = str(action or "list").strip().lower()
    if act not in ("list", "logs", "restart", "start", "stop", "pull_update"):
        return None, {"error": f"Unsupported container action '{act}'"}
    cid = str(container_id or "").strip()
    if act != "list" and not _SAFE_CID_RE.fullmatch(cid):
        return None, {"error_key": "v90ErrContainer", "error": "This is not a container ID or name."}
    if _os(os_kind) == "windows":
        post = _WIN_LIST + _ps_post("@{ runtime=$rt; containers=$rows }", CONTAINERS_CALLBACK_PATH)
        if act == "list":
            return "powershell", _WIN_CONTAINERS + post + "Write-Output ('OK:' + $rows.Count)\n"
        head = _WIN_CONTAINERS + f"if (-not $rt) {{ throw 'Neither Docker nor Podman was found' }}\n$c = '{cid}'; $script:z9rc = 0\n"
        if act == "logs":
            return "powershell", head + "$ErrorActionPreference='Continue'\n& $rt logs --tail 100 $c 2>&1 | ForEach-Object { [string]$_ }\nexit $LASTEXITCODE\n"
        do = _WIN_UPDATE if act == "pull_update" else f"$ErrorActionPreference='Continue'\n& $rt {act} $c; if ($LASTEXITCODE -ne 0) {{ exit 1 }}\n"
        return "powershell", head + do + "try {\n" + post + "} catch {}\nexit $script:z9rc\n"
    post = _SH_LIST + "printf '{\"runtime\":\"%s\",\"containers\":[%s],\"stats\":[%s]}' \"$(basename \"${RT:-none}\")\" \"$ROWS\" \"$STATS\"" + _sh_post_pipe(CONTAINERS_CALLBACK_PATH)
    if act == "list":
        return "bash", _SH_CONTAINERS + post + "echo \"OK:${RT:-no container runtime}\"\n"
    head = _SH_CONTAINERS + f"[ -n \"$RT\" ] || {{ echo 'Neither Docker nor Podman was found' >&2; exit 1; }}\nC='{cid}'; RC=0\n"
    if act == "logs":
        return "bash", head + "\"$RT\" logs --tail 100 \"$C\" 2>&1\n"
    do = _SH_UPDATE if act == "pull_update" else f"\"$RT\" {act} \"$C\" || exit 1\n"
    return "bash", head + do + "(\n" + post + ") >/dev/null 2>&1\nexit $RC\n"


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
        ag = agents_by_id.get(aid)
        if ag is None:  # deleted
            continue
        hn = str(ag.get("hostname") or aid)
        seen_hosts.add(aid)
        for c in (snap.get("containers") or []):
            row = dict(c)
            row["agent_id"] = aid
            row["hostname"] = hn
            row["updated_at"] = snap.get("updated_at") or ""
            rows.append(row)
    # Containers from the check-in, for endpoints that were not scanned.
    for aid, ag in (agents_by_id or {}).items():
        if aid in seen_hosts:
            continue
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        for c in (tel.get("containers") or []):
            if isinstance(c, str) and ":" in c:  # the agent sends "name:Up 3 days"
                name, _, up = c.partition(":")
                c = {"id": name, "name": name, "status": up, "state": "restarting" if up.lower().startswith("restarting") else ""}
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
                "restart_count": int(to_float(c.get("restart_count")) or 0),
                "restart_loop": (state == "restarting") or ("restarting" in status.lower()),
                "updated_at": str(ag.get("last_seen_at") or ""),
            }
            rows.append(row)
    loops = sum(1 for r in rows if r.get("restart_loop"))
    running = sum(1 for r in rows if r.get("state") == "running")
    return {"ok": True, "containers": rows, "total": len(rows), "running": running, "restart_loops": loops}
