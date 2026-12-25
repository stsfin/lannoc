"""The processes of an endpoint: listing them, ending one, and starting or stopping a service."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from lannoc_common import ps_literal
from lannoc_rmm_command_queue import dispatch_signed_command
from lannoc_rmm_inventory import _sh_quote
from lannoc_rmm_store import _load_state, _STATE_LOCK, os_kind


_PROCS_PS = (
    "$cores = [Environment]::ProcessorCount\n"
    "$perf = @{}\n"
    "Get-CimInstance Win32_PerfFormattedData_PerfProc_Process -ErrorAction SilentlyContinue | Where-Object { $_.IDProcess -gt 0 } | "
    "ForEach-Object { $perf[[int]$_.IDProcess] = [double]$_.PercentProcessorTime }\n"
    "$procs = @(Get-Process | ForEach-Object { [pscustomobject]@{ pid=$_.Id; name=$_.ProcessName; cpu=[math]::Round(([double]$perf[[int]$_.Id] / $cores),1); "
    "mem_mb=[math]::Round($_.WorkingSet64/1MB,1) } } | Sort-Object cpu, mem_mb -Descending | Select-Object -First 50)\n"
    "$os = Get-CimInstance Win32_OperatingSystem\n"
    "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average\n"
    "$summary = @{ tasks=(Get-Process).Count; cores=$cores; cpu_pct=[math]::Round([double]$cpu,1); "
    "mem_total_mb=[math]::Round($os.TotalVisibleMemorySize/1KB,0); mem_used_mb=[math]::Round(($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1KB,0); "
    "uptime_sec=[int]((Get-Date)-$os.LastBootUpTime).TotalSeconds }\n"
    "$ErrorActionPreference='Stop'; if (-not $script:_lmCfg) { throw 'Agent config not found' }\n"
    "Invoke-RmmCallback @{ action='report_processes'; processes=$procs; summary=$summary }\n"
    "Write-Output \"Reported $($procs.Count) processes.\"\n"
)

# macOS in plain shell: a stock Mac has no working python3.
_PROCS_MAC = r"""export LC_ALL=C
CORES=$(sysctl -n hw.ncpu)
OUT=$(ps -Aro pid=,user=,%cpu=,%mem=,rss=,comm= | awk '{ p=$1; u=$2; c=$3; m=$4; r=$5; $1=$2=$3=$4=$5=""; n=$0; sub(/^ +/,"",n); sub(/.*\//,"",n); gsub(/[\001-\037]/,"",n); gsub(/[\\"]/,"\\\\&",n)
  t++; s+=c; if (t<=50) printf "%s{\"pid\":%d,\"user\":\"%s\",\"cpu\":%.1f,\"mem_pct\":%.1f,\"mem_mb\":%.1f,\"name\":\"%s\"}", (t>1 ? "," : ""), p, u, c, m, r/1024, substr(n,1,80) } END { printf "\n%d %.1f", t, s }') || exit 1
TOTALS=${OUT##*$'\n'}
BOOT=$(sysctl -n kern.boottime | sed 's/.*sec = \([0-9][0-9]*\),.*/\1/')
MEM=$(( $(sysctl -n hw.memsize) / 1048576 ))
FREE=$(vm_stat | awk '/page size of/ { for (i=1;i<=NF;i++) if ($i=="of") pg=$(i+1) } /^Pages (free|inactive|speculative)/ { gsub(/\./,"",$NF); f+=$NF } END { printf "%d", f*pg/1048576 }')
CPU=$(awk -v s="${TOTALS#* }" -v c="$CORES" 'BEGIN { v=s/c; printf "%.1f", (v>100 ? 100 : v) }')
_lannoc_cb "{\"action\":\"report_processes\",\"processes\":[${OUT%$'\n'*}],\"summary\":{\"cores\":$CORES,\"tasks\":${TOTALS% *},\"cpu_pct\":$CPU,\"load\":[$(sysctl -n vm.loadavg | awk '{ print $2","$3","$4 }')],\"uptime_sec\":$(( $(date +%s) - BOOT )),\"mem_total_mb\":$MEM,\"mem_used_mb\":$(( MEM - FREE ))}}" && echo "Reported processes."
"""

# Linux: what `top` shows (load, uptime, tasks, CPU, memory) plus the busiest processes. Reports through the SDK
# helper, which finds the config of the Rust and Python agents.
_PROCS_LINUX = r"""_lannoc_procs() {
python3 - <<'PYPR'
import json, os, time
rows = []
summ = {"cores": os.cpu_count() or 1}

def proc_ticks():
    out = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            raw = open("/proc/%s/stat" % d).read()
            name = raw[raw.index("(") + 1:raw.rindex(")")]
            f = raw[raw.rindex(")") + 2:].split()
            out[int(d)] = (name, int(f[11]) + int(f[12]), int(f[21]))
        except (OSError, ValueError, IndexError):
            pass
    return out

def cpu_line():
    return [int(x) for x in open("/proc/stat").readline().split()[1:]]

# Like top: CPU use over a short interval, not ps's lifetime average (busybox ps has no %cpu at all).
hz = os.sysconf("SC_CLK_TCK")
page_kb = os.sysconf("SC_PAGE_SIZE") // 1024
c0, p0, t0 = cpu_line(), proc_ticks(), time.time()
time.sleep(0.5)
c1, p1, dt = cpu_line(), proc_ticks(), max(0.05, time.time() - t0)
d = [y - x for x, y in zip(c0, c1)]
summ["cpu_pct"] = round(100.0 * (1 - (d[3] + (d[4] if len(d) > 4 else 0)) / max(1, sum(d))), 1)
mem_total_kb = 0
for l in open("/proc/meminfo"):
    if l.startswith("MemTotal:"):
        mem_total_kb = int(l.split()[1])
try:
    import pwd
except ImportError:
    pwd = None
users = {}
for pid, (name, ticks, _) in p1.items():
    prev = p0.get(pid)
    cpu = 100.0 * (ticks - prev[1]) / hz / dt if prev else 0.0
    rss_kb = 0
    uid = None
    try:
        for l in open("/proc/%d/status" % pid):
            if l.startswith("VmRSS:"):
                rss_kb = int(l.split()[1])
            elif l.startswith("Uid:"):
                uid = int(l.split()[1])
    except (OSError, ValueError):
        continue
    user = ""
    if uid is not None:
        if uid not in users:
            try:
                users[uid] = pwd.getpwuid(uid).pw_name if pwd else str(uid)
            except KeyError:
                users[uid] = str(uid)
        user = users[uid]
    rows.append({"pid": pid, "user": user[:32], "cpu": round(cpu, 1), "mem_mb": round(rss_kb / 1024.0, 1),
                 "mem_pct": round(100.0 * rss_kb / mem_total_kb, 1) if mem_total_kb else None, "name": name[:80]})
rows.sort(key=lambda r: (r["cpu"], r["mem_mb"]), reverse=True)
summ["tasks"] = len(rows)
try:
    summ["load"] = [round(x, 2) for x in os.getloadavg()]
except OSError:
    pass
try:
    summ["uptime_sec"] = int(float(open("/proc/uptime").read().split()[0]))
    mi = {}
    for l in open("/proc/meminfo"):
        p = l.split()
        if len(p) >= 2 and p[1].isdigit():
            mi[p[0].rstrip(":")] = int(p[1])
    avail = mi.get("MemAvailable", mi.get("MemFree", 0) + mi.get("Buffers", 0) + mi.get("Cached", 0))
    summ.update(mem_total_mb=mi.get("MemTotal", 0) // 1024, mem_used_mb=(mi.get("MemTotal", 0) - avail) // 1024,
                swap_total_mb=mi.get("SwapTotal", 0) // 1024, swap_used_mb=(mi.get("SwapTotal", 0) - mi.get("SwapFree", 0)) // 1024)
except Exception:
    pass
print(json.dumps({"action": "report_processes", "processes": rows[:50], "summary": summ}))
PYPR
}
P=$(_lannoc_procs) || exit 1
_lannoc_cb "$P" && echo "Reported processes."
"""


def collect_agent_processes(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
    script = {"windows": _PROCS_PS, "macos": _PROCS_MAC}.get(kind, _PROCS_LINUX)
    return dispatch_signed_command(data_dir, agent_id, script, shell="powershell" if kind == "windows" else "bash",
                                   script_name="Refresh Process List", timeout_sec=45, actor=actor, background=True)


def _end_process_script(kind: str, pid: int, name: str) -> str:
    """Ends a process, but only while the number still belongs to the one in the list (name; "" when it is not in it)."""
    if kind == "windows":
        same = (f"$p = Get-Process -Id {pid} -ErrorAction Stop\nif ($p.ProcessName.Substring(0, [Math]::Min(80, $p.ProcessName.Length)) -ne {ps_literal(name)}) {{ "
                f"[Console]::Error.WriteLine('PID {pid} is now another process: ' + $p.ProcessName); exit 1 }}\n") if name else ""
        return f"{same}Stop-Process -Id {pid} -Force -ErrorAction Stop; Write-Output 'Ended PID {pid}'"
    now = f"ps -p {pid} -o comm= | sed 's/.*\\///; s/  */ /g; s/ $//' | cut -c1-80" if kind == "macos" else f"cut -c1-80 /proc/{pid}/comm"
    same = (f"NOW=$({now} 2>/dev/null)\n"
            f"if [ -n \"$NOW\" ] && [ \"$NOW\" != {_sh_quote(name)} ]; then echo \"PID {pid} is now another process: $NOW\" >&2; exit 1; fi\n") if name else ""
    return f"{same}kill -9 {pid} && echo 'Ended PID {pid}'"


def run_agent_service_or_kill(
    data_dir: Path,
    agent_id: str,
    action: str,
    target: str,
    actor: str = "admin",
) -> dict[str, Any]:
    act = str(action or "").strip().lower()
    tgt = str(target or "").strip()
    if act in ("start", "stop", "restart"):
        import lannoc_rmm_services as _svc
        return _svc.queue_service_operation(data_dir, agent_id, act, service_name=tgt, actor=actor)
    if act != "kill_pid":
        return {"ok": False, "error": f"Unsupported action '{act}'"}
    if not (tgt.isascii() and tgt.isdigit()) or int(tgt) <= 1:
        return {"ok": False, "error_key": "v90ErrPid", "error": "This is not a process that can be ended."}
    with _STATE_LOCK:
        ag = _load_state(data_dir).get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "v84ErrAgentNotFound", "error": "Unknown or revoked agent"}
        kind = os_kind(ag.get("os"))
        name = next((str(p.get("name") or "") for p in ag.get("live_processes") or [] if str(p.get("pid")) == str(int(tgt))), "")
    win = kind == "windows"
    scr = _end_process_script(kind, int(tgt), name)
    return dispatch_signed_command(data_dir, agent_id, scr, shell="powershell" if win else "bash", script_name=f"[TaskMgr] {act} {int(tgt)}",
                                   timeout_sec=45, actor=actor, inject_sdk=False)
