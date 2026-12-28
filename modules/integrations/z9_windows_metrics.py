"""The load of a Windows computer: PowerShell over SSH, windows_exporter (port 9182) or LibreHardwareMonitor."""
from __future__ import annotations

import base64
import json
import re
import time
from ssh_password import run_with_password
from typing import Any

from z9_common import add_reason as _note, http_get_text as _http_get_text, to_float as _to_float, url_host
from z9_node_exporter import _parse_prom_labels, PROM_LINE_RE


def _probe_windows_powershell_ssh(host: str, port: int, user: str, password: str, timeout_sec: float = 20.0) -> dict[str, Any] | None:
    """Reads the load of a Windows computer with PowerShell over SSH."""
    if not host or not user or not password:
        return None
    # Not Get-Counter: the names of its counters are in the language of Windows.
    ps_cmd = (
        "$ProgressPreference='SilentlyContinue';"
        "$cpu=[math]::Round((Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter \"Name='_Total'\").PercentProcessorTime,1);"
        "$os=Get-CimInstance Win32_OperatingSystem;"
        "$mem=[math]::Round((($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/$os.TotalVisibleMemorySize)*100,1);"
        "$disks=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'|ForEach-Object{$sz=[double]$_.Size;$fr=[double]$_.FreeSpace;$up=if($sz -gt 0){[math]::Round((($sz-$fr)/$sz)*100,1)}else{0};@{drive=[string]$_.DeviceID;sizeGb=[math]::Round($sz/1GB,1);freeGb=[math]::Round($fr/1GB,1);usedPct=$up}});"
        "$dp=($disks|Where-Object{$_.drive -eq $env:SystemDrive}|Select-Object -First 1).usedPct;"
        "$svcs=@(Get-Service -Name 'sshd','LanmanServer','W32Time','vmms','docker' -ErrorAction SilentlyContinue|ForEach-Object{@{name=$_.Name;state=[string]$_.Status}});"
        "$tz=Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue|Select-Object -First 1;"
        "$tc=if($tz){[math]::Round(($tz.CurrentTemperature-2732)/10.0,1)}else{$null};"
        "@{osKind='windows';cpuPct=$cpu;memPct=$mem;diskPct=$dp;tempC=$tc;disks=$disks;services=$svcs}|ConvertTo-Json -Depth 4 -Compress"
    )
    encoded = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
    raw_out = run_with_password(host, port, user, password, f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded}", timeout_sec).strip()
    start_idx = raw_out.find("{")
    if start_idx < 0:
        raise RuntimeError(f"Unexpected PowerShell output: {raw_out[:120]}")
    parsed = json.loads(raw_out[start_idx:])
    out: dict[str, Any] = {"osKind": "windows"}
    for k in ("cpuPct", "memPct", "diskPct", "tempC"):
        if parsed.get(k) is not None:
            out[k] = float(parsed[k])
    if isinstance(parsed.get("disks"), list):
        out["disks"] = [d for d in parsed["disks"] if isinstance(d, dict)]
    elif isinstance(parsed.get("disks"), dict):
        out["disks"] = [parsed["disks"]]
    if isinstance(parsed.get("services"), list):
        out["services"] = [s for s in parsed["services"] if isinstance(s, dict)]
    elif isinstance(parsed.get("services"), dict):
        out["services"] = [parsed["services"]]
    return out or None


def _windows_cpu_times(text: str) -> tuple[float, float]:
    """(idle seconds, all seconds) of all cores since the start of Windows."""
    idle = total = 0.0
    for m in re.finditer(r'^windows_cpu_time_total\{([^}]*)\}\s+(\S+)', text, re.MULTILINE):
        val = _to_float(m.group(2)) or 0.0
        total += val
        idle += val if _parse_prom_labels(m.group(1)).get("mode") == "idle" else 0.0
    return idle, total


def _parse_windows_exporter(text: str) -> dict[str, Any]:
    vals: dict[str, float] = {}
    disks: dict[str, dict[str, float]] = {}
    temps: list[float] = []
    for line in text.splitlines():
        m = PROM_LINE_RE.match(line.strip())
        val = _to_float(m.group(3)) if m else None
        if not m or val is None:
            continue
        name = m.group(1)
        if name in ("windows_logical_disk_size_bytes", "windows_logical_disk_free_bytes"):
            drive = _parse_prom_labels(m.group(2)).get("volume", "").upper()
            if re.fullmatch(r"[A-Z]:", drive):
                disks.setdefault(drive, {})["size" if "_size_" in name else "free"] = val
        elif name == "windows_thermalzone_temperature_celsius":
            if -20.0 < val < 150.0:
                temps.append(val)
        elif not m.group(2):
            vals[name] = val
    # The names changed in version 0.30 of the exporter.
    total = vals.get("windows_memory_physical_total_bytes") or vals.get("windows_cs_physical_memory_bytes")
    free = next((vals[k] for k in ("windows_memory_available_bytes", "windows_memory_physical_free_bytes", "windows_os_physical_memory_free_bytes") if k in vals), None)
    out: dict[str, Any] = {}
    if total and free is not None:
        out["memPct"] = round(max(0.0, min(100.0, (total - free) / total * 100.0)), 1)
    rows = [{"drive": d, "sizeGb": round(v["size"] / 1024**3, 1), "freeGb": round(v["free"] / 1024**3, 1), "usedPct": round((v["size"] - v["free"]) / v["size"] * 100.0, 1)}
            for d, v in sorted(disks.items()) if v.get("size") and "free" in v]
    if rows:
        out["disks"] = rows
        out["diskPct"] = next((r["usedPct"] for r in rows if r["drive"] == "C:"), rows[0]["usedPct"])
    if temps:
        out["tempC"] = round(max(temps), 1)
    return out


def _probe_windows_exporter(host_or_url: str, port: int = 22, timeout_sec: float = 1.8, user: str = "", password: str = "",
                            why: list[Exception] | None = None) -> dict[str, Any] | None:
    """The load of a Windows computer: with PowerShell over SSH, from windows_exporter (:9182), or from LibreHardwareMonitor (:8085)."""
    raw_h = str(host_or_url or "").strip().rstrip("/")
    if not raw_h:
        return None
    p = max(1, min(65535, int(port or 22)))
    is_url = bool(re.match(r"^https?://", raw_h, re.IGNORECASE))
    if user and password and p in (22, 2222) and not is_url:
        try:
            res = _probe_windows_powershell_ssh(raw_h, p, user, password)
            if res:
                return res
        except Exception as exc:
            _note(why, exc)
    if p in (22, 2222):  # the SSH port: windows_exporter listens on its own
        p = 9182
    base = raw_h if is_url else f"http://{url_host(raw_h)}:{p}"

    try:
        text = _http_get_text(f"{base}/metrics", timeout_sec=timeout_sec)
        out = _parse_windows_exporter(text)
        idle, total = _windows_cpu_times(text)
        if total:  # counters since the start: two readings give the load between them
            time.sleep(1.0)
            idle2, total2 = _windows_cpu_times(_http_get_text(f"{base}/metrics", timeout_sec=timeout_sec))
            if total2 > total:
                out["cpuPct"] = round(max(0.0, min(100.0, (1.0 - (idle2 - idle) / (total2 - total)) * 100.0)), 1)
        if out:
            return {"osKind": "windows", **out}
    except Exception as exc:
        _note(why, exc)

    try:
        raw_j = _http_get_text(f"{base}/data.json", timeout_sec=timeout_sec)
        tree = json.loads(raw_j)
        out_ohm: dict[str, Any] = {}
        stack = [tree] if isinstance(tree, dict) else []
        while stack:
            cur = stack.pop()
            if not isinstance(cur, dict):
                continue
            txt = str(cur.get("Text") or "")
            val_s = str(cur.get("Value") or "")
            m_num = re.search(r"(-?\d+(?:[.,]\d+)?)", val_s)
            if m_num:
                num = float(m_num.group(1).replace(",", "."))
                if ("CPU Total" in txt or "Processor Time" in txt) and "cpuPct" not in out_ohm:
                    out_ohm["cpuPct"] = round(num, 1)
                elif ("CPU Package" in txt or "Core (Tctl" in txt) and ("°C" in val_s or "C" in val_s) and "tempC" not in out_ohm:
                    out_ohm["tempC"] = round(num, 1)
                elif txt == "Memory" and "%" in val_s and "memPct" not in out_ohm:
                    out_ohm["memPct"] = round(num, 1)
            for ch in (cur.get("Children") or []):
                if isinstance(ch, dict):
                    stack.append(ch)
        if out_ohm:
            return {"osKind": "windows", **out_ohm}
    except Exception:
        pass
    return None
