#!/usr/bin/env python3
"""
Node telemetry & integration metrics probes for Z9 Control Center:
Prometheus Node Exporter (:9100), Windows Exporter (:9182) / PowerShell SSH,
PrusaLink, and TrueNAS REST / WebSocket pool & disk probes.
Extracted from modules/automation/lannoc_ops.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import json
import math
import os
import re
import socket
import ssl
import struct
import subprocess
import time
import urllib.parse
from typing import Any

from lannoc_common import (
    build_base_url as _build_base_url,
    http_get_text as _http_get_text,
    local_now_iso as _now_iso,
    redact_secret as _redact_secret,
    to_float as _to_float,
)

PROM_LINE_RE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[Nn]a[Nn]|[+-]?[Ii]nf)"
)


class OpsNodeNotFoundError(LookupError):
    """Raised when a targeted node ID is missing from topology."""


def _parse_prom_labels(raw_labels: str | None) -> dict[str, str]:
    labels: dict[str, str] = {}
    if not raw_labels:
        return labels
    for m in re.finditer(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"', raw_labels):
        labels[m.group(1)] = m.group(2)
    return labels


def _probe_node_exporter(ip: str, timeout_sec: float = 1.5) -> dict[str, Any] | None:
    try:
        text = _http_get_text(f"http://{ip}:9100/metrics", timeout_sec=timeout_sec)
    except Exception:
        return None

    cpu_load1: float | None = None
    mem_total: float | None = None
    mem_avail: float | None = None
    root_fs_candidates: list[tuple[float, float]] = []
    fs_sizes: dict[str, float] = {}
    fs_avails: dict[str, float] = {}
    temps: list[float] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = PROM_LINE_RE.match(stripped)
        if not m:
            continue
        name, raw_labels, raw_val = m.group(1), m.group(2), m.group(3)
        val = _to_float(raw_val)
        if val is None:
            continue

        if name == "node_load1":
            cpu_load1 = round(val, 2)
        elif name == "node_memory_MemTotal_bytes":
            mem_total = val
        elif name == "node_memory_MemAvailable_bytes":
            mem_avail = val
        elif name in ("node_filesystem_size_bytes", "node_filesystem_avail_bytes"):
            labels = _parse_prom_labels(raw_labels)
            if labels.get("mountpoint") == "/" and labels.get("fstype") != "rootfs":
                key = f"{labels.get('device', '')}|{labels.get('fstype', '')}"
                if name == "node_filesystem_size_bytes":
                    fs_sizes[key] = val
                else:
                    fs_avails[key] = val
        elif name in ("node_hwmon_temp_celsius", "node_thermal_zone_temp"):
            temp_c = val / 1000.0 if 1000.0 <= val <= 150000.0 else val
            if 0.0 < temp_c < 150.0:
                temps.append(round(temp_c, 1))

    for key, sz in fs_sizes.items():
        if key in fs_avails and sz > 0:
            root_fs_candidates.append((sz, fs_avails[key]))

    out: dict[str, Any] = {}
    if cpu_load1 is not None:
        out["cpuLoad1"] = cpu_load1
    if mem_total is not None and mem_avail is not None and mem_total > 0:
        mem_pct = max(0.0, min(100.0, ((mem_total - mem_avail) / mem_total) * 100.0))
        out["memPct"] = round(mem_pct, 1)
    if root_fs_candidates:
        fs_size, fs_avail = max(root_fs_candidates, key=lambda pair: pair[0])
        if fs_size > 0:
            disk_pct = max(0.0, min(100.0, ((fs_size - fs_avail) / fs_size) * 100.0))
            out["diskPct"] = round(disk_pct, 1)
    if temps:
        out["tempC"] = max(temps)
    return out or None


def _probe_windows_powershell_ssh(host: str, port: int, user: str, password: str, timeout_sec: float = 5.0) -> dict[str, Any] | None:
    """Run Get-Counter / Get-CimInstance over SSH (port 22) using sshpass + ssh."""
    if not host or not user or not password:
        return None
    ps_cmd = (
        "$cpu=[math]::Round((Get-Counter '\\Processor(_Total)\\% Processor Time').CounterSamples[0].CookedValue,2);"
        "$os=Get-CimInstance Win32_OperatingSystem;"
        "$mem=[math]::Round((($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/$os.TotalVisibleMemorySize)*100,1);"
        "$disks=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'|ForEach-Object{$sz=[double]$_.Size;$fr=[double]$_.FreeSpace;$up=if($sz -gt 0){[math]::Round((($sz-$fr)/$sz)*100,1)}else{0};@{drive=[string]$_.DeviceID;sizeGb=[math]::Round($sz/1GB,1);freeGb=[math]::Round($fr/1GB,1);usedPct=$up}});"
        "$dp=($disks|Where-Object{$_.drive -eq 'C:'}|Select-Object -First 1).usedPct;"
        "$svcs=@(Get-Service -Name 'sshd','LanmanServer','W32Time','vmms','docker' -ErrorAction SilentlyContinue|ForEach-Object{@{name=$_.Name;state=[string]$_.Status}});"
        "$tz=Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue|Select-Object -First 1;"
        "$tc=if($tz){[math]::Round(($tz.CurrentTemperature-2732)/10.0,1)}else{$null};"
        "@{osKind='windows';cpuLoad1=$cpu;memPct=$mem;diskPct=$dp;tempC=$tc;disks=$disks;services=$svcs}|ConvertTo-Json -Depth 4 -Compress"
    )
    encoded = base64.b64encode(ps_cmd.encode("utf-16le")).decode("ascii")
    env = dict(os.environ)
    env["SSHPASS"] = password
    safe_user = re.sub(r"[^A-Za-z0-9._@-]", "", str(user or "")).lstrip("-") or "Administrator"
    cmd = [
        "sshpass", "-e", "ssh",
        "-p", str(port),
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", f"ConnectTimeout={max(2, int(timeout_sec))}",
        "-o", "PubkeyAuthentication=no",
        "--",
        f"{safe_user}@{host}",
        f"powershell -NoProfile -NonInteractive -EncodedCommand {encoded}",
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout_sec + 3.0)
    if proc.returncode != 0:
        err_msg = _redact_secret((proc.stderr or proc.stdout or f"SSH exit {proc.returncode}").strip(), password)
        raise RuntimeError(err_msg)
    raw_out = (proc.stdout or "").strip()
    start_idx = raw_out.find("{")
    if start_idx < 0:
        raise RuntimeError(f"Unexpected PowerShell output: {raw_out[:120]}")
    parsed = json.loads(raw_out[start_idx:])
    out: dict[str, Any] = {"osKind": "windows"}
    for k in ("cpuLoad1", "memPct", "diskPct", "tempC"):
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


def _probe_windows_exporter(host_or_url: str, port: int = 22, timeout_sec: float = 1.8, user: str = "", password: str = "") -> dict[str, Any] | None:
    """Probe Windows Server via SSH PowerShell (`Get-Counter`), windows_exporter (:9182), or LibreHardwareMonitor (:8085)."""
    raw_h = str(host_or_url or "").strip().rstrip("/")
    if not raw_h:
        return None
    p = max(1, min(65535, int(port or 22)))
    if user and password and p in (22, 2222) and not re.match(r"^https?://", raw_h, re.IGNORECASE):
        try:
            res = _probe_windows_powershell_ssh(raw_h, p, user, password, timeout_sec=5.0)
            if res:
                return res
        except Exception:
            pass
    base = raw_h if re.match(r"^https?://", raw_h, re.IGNORECASE) else f"http://{raw_h}:{p}"

    try:
        text = _http_get_text(f"{base}/metrics", timeout_sec=timeout_sec)
        mem_total: float | None = None
        mem_free: float | None = None
        c_size: float | None = None
        c_free: float | None = None
        proc_q: float | None = None
        temps: list[float] = []

        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            m = PROM_LINE_RE.match(s)
            if not m:
                continue
            name, raw_labels, raw_val = m.group(1), m.group(2), m.group(3)
            val = _to_float(raw_val)
            if val is None:
                continue
            if name in ("windows_memory_physical_total_bytes", "windows_cs_physical_memory_bytes"):
                mem_total = val
            elif name in ("windows_memory_available_bytes", "windows_os_physical_memory_free_bytes"):
                mem_free = val
            elif name == "windows_logical_disk_size_bytes":
                lbl = _parse_prom_labels(raw_labels)
                if lbl.get("volume", "").upper().startswith("C"):
                    c_size = val
            elif name == "windows_logical_disk_free_bytes":
                lbl = _parse_prom_labels(raw_labels)
                if lbl.get("volume", "").upper().startswith("C"):
                    c_free = val
            elif name == "windows_system_processor_queue_length":
                proc_q = round(val, 2)
            elif name == "windows_thermalzone_temperature_celsius" and -20.0 < val < 150.0:
                temps.append(val)

        out: dict[str, Any] = {}
        if proc_q is not None:
            out["cpuLoad1"] = proc_q
        if mem_total and mem_total > 0 and mem_free is not None:
            out["memPct"] = round(max(0.0, min(100.0, ((mem_total - mem_free) / mem_total) * 100.0)), 1)
        if c_size and c_size > 0 and c_free is not None:
            out["diskPct"] = round(max(0.0, min(100.0, ((c_size - c_free) / c_size) * 100.0)), 1)
        if temps:
            out["tempC"] = round(max(temps), 1)
        if out:
            return out
    except Exception:
        pass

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
                if ("CPU Total" in txt or "Processor Time" in txt) and "cpuLoad1" not in out_ohm:
                    out_ohm["cpuLoad1"] = round(num, 2)
                elif ("CPU Package" in txt or "Core (Tctl" in txt) and ("°C" in val_s or "C" in val_s) and "tempC" not in out_ohm:
                    out_ohm["tempC"] = round(num, 1)
                elif txt == "Memory" and "%" in val_s and "memPct" not in out_ohm:
                    out_ohm["memPct"] = round(num, 1)
            for ch in (cur.get("Children") or []):
                if isinstance(ch, dict):
                    stack.append(ch)
        if out_ohm:
            return out_ohm
    except Exception:
        pass
    return None


def _probe_prusalink(base_url: str, api_key: str) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["X-Api-Key"] = api_key

    try:
        raw = _http_get_text(
            f"{base_url}/api/v1/status",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            printer = data.get("printer") if isinstance(data.get("printer"), dict) else data
            job = data.get("job") if isinstance(data.get("job"), dict) else {}
            state = str(printer.get("state") or "").strip()
            out: dict[str, Any] = {}
            if state:
                out["printerState"] = state
            progress = _to_float(job.get("progress"))
            if progress is not None:
                out["jobProgress"] = round(progress, 1)
            nozzle = _to_float(printer.get("temp_nozzle"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(printer.get("temp_bed"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception:
        pass

    try:
        raw = _http_get_text(
            f"{base_url}/api/printer",
            headers=headers,
            timeout_sec=2.0,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        if isinstance(data, dict):
            state_obj = data.get("state") if isinstance(data.get("state"), dict) else {}
            temp_obj = data.get("temperature") if isinstance(data.get("temperature"), dict) else {}
            tool0 = temp_obj.get("tool0") if isinstance(temp_obj.get("tool0"), dict) else {}
            bed_obj = temp_obj.get("bed") if isinstance(temp_obj.get("bed"), dict) else {}
            out = {}
            state = str(state_obj.get("text") or "").strip()
            if state:
                out["printerState"] = state
            nozzle = _to_float(tool0.get("actual"))
            if nozzle is not None:
                out["nozzleTemp"] = round(nozzle, 1)
            bed = _to_float(bed_obj.get("actual"))
            if bed is not None:
                out["bedTemp"] = round(bed, 1)
            if out:
                return out
    except Exception:
        pass

    return None


def _ws_send_text(sock: socket.socket, text: str) -> None:
    payload = text.encode("utf-8")
    mask = os.urandom(4)
    header = bytearray([0x81])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def _ws_recv_text(sock: socket.socket) -> str:
    def _read_exact(cnt: int) -> bytes:
        buf = bytearray()
        while len(buf) < cnt:
            chunk = sock.recv(cnt - len(buf))
            if not chunk:
                raise ConnectionError("WebSocket closed")
            buf.extend(chunk)
        return bytes(buf)

    while True:
        b1, b2 = _read_exact(2)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        if length == 126:
            length = struct.unpack("!H", _read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", _read_exact(8))[0]
        mask_key = _read_exact(4) if masked else b""
        data = _read_exact(length)
        if masked:
            data = bytes(b ^ mask_key[i % 4] for i, b in enumerate(data))
        if opcode == 0x8:
            raise ConnectionError("WebSocket close frame")
        if opcode == 0x9:
            pong = bytearray([0x8A, 0x80]) + os.urandom(4)
            sock.sendall(bytes(pong))
            continue
        if opcode in (0x1, 0x0):
            return data.decode("utf-8", errors="replace")


def _truenas_ws_call(base_url: str, api_key: str, method: str = "pool.query", params: list[Any] | None = None) -> Any:
    """Call a TrueNAS 25.04+ JSON-RPC 2.0 method over WebSocket (`/api/current`)."""
    parsed = urllib.parse.urlparse(base_url)
    use_tls = parsed.scheme == "https"
    host = parsed.hostname or ""
    port = parsed.port or (443 if use_tls else 80)
    raw_sock = socket.create_connection((host, port), timeout=3.0)
    sock: socket.socket = raw_sock
    try:
        if use_tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(raw_sock, server_hostname=host)
        sock.settimeout(3.0)
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET /api/current HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(req.encode("ascii"))
        resp_hdr = b""
        while b"\r\n\r\n" not in resp_hdr:
            chunk = sock.recv(4096)
            if not chunk:
                break
            resp_hdr += chunk
        status_line = resp_hdr.split(b"\r\n", 1)[0].decode("ascii", errors="replace")
        if "101" not in status_line:
            raise RuntimeError(f"WebSocket handshake failed ({status_line})")
        if api_key:
            _ws_send_text(sock, json.dumps({"jsonrpc": "2.0", "id": 1, "method": "auth.login_with_api_key", "params": [api_key]}))
            auth_resp = json.loads(_ws_recv_text(sock))
            if auth_resp.get("error"):
                raise RuntimeError(f"Auth error: {auth_resp['error'].get('message') or auth_resp['error']}")
            if auth_resp.get("result") is False:
                raise RuntimeError("TrueNAS API key rejected")
        _ws_send_text(sock, json.dumps({"jsonrpc": "2.0", "id": 2, "method": method, "params": params if params is not None else []}))
        pool_resp = json.loads(_ws_recv_text(sock))
        if pool_resp.get("error"):
            raise RuntimeError(f"{method} error: {pool_resp['error'].get('message') or pool_resp['error']}")
        return pool_resp.get("result")
    finally:
        try:
            sock.close()
        except Exception:
            pass


def _truenas_ws_pool_query(base_url: str, api_key: str) -> list[dict[str, Any]]:
    res = _truenas_ws_call(base_url, api_key, "pool.query", [])
    return res if isinstance(res, list) else []


def _probe_truenas(base_url: str, api_key: str) -> dict[str, Any] | None:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data: Any = None
    sys_info: dict[str, Any] = {}
    rep_temp: float | None = None
    try:
        raw = _http_get_text(
            f"{base_url}/api/v2.0/pool",
            headers=headers,
            timeout_sec=2.5,
            insecure_ssl=True,
            secret_to_redact=api_key,
        )
        data = json.loads(raw)
        try:
            si_raw = _http_get_text(
                f"{base_url}/api/v2.0/system/info",
                headers=headers,
                timeout_sec=2.0,
                insecure_ssl=True,
                secret_to_redact=api_key,
            )
            si = json.loads(si_raw)
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
    except Exception:
        data = None
    if not isinstance(data, list):
        try:
            data = _truenas_ws_pool_query(base_url, api_key)
        except Exception:
            return None
        try:
            si = _truenas_ws_call(base_url, api_key, "system.info", [])
            if isinstance(si, dict):
                sys_info = si
        except Exception:
            pass
        try:
            now_epoch = int(datetime.datetime.now().timestamp())
            rep = _truenas_ws_call(
                base_url,
                api_key,
                "reporting.netdata_get_data",
                [[{"name": "cputemp"}], {"start": now_epoch - 180, "end": now_epoch, "aggregate": True}],
            )
            if isinstance(rep, list) and rep:
                r0 = rep[0] if isinstance(rep[0], dict) else {}
                rows = r0.get("data") if isinstance(r0.get("data"), list) else []
                for row in reversed(rows):
                    if isinstance(row, list) and len(row) > 1:
                        vals = [float(v) for v in row[1:] if isinstance(v, (int, float)) and math.isfinite(float(v))]
                        if vals:
                            rep_temp = round(sum(vals) / len(vals), 1)
                            break
        except Exception:
            pass

    pools: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        sz = item.get("size")
        alloc = item.get("allocated")
        free = item.get("free")
        scan = item.get("scan") if isinstance(item.get("scan"), dict) else {}
        pools.append({
            "name": str(item.get("name") or ""),
            "status": str(item.get("status") or ""),
            "healthy": bool(item.get("healthy")),
            "sizeBytes": int(sz) if isinstance(sz, (int, float)) else None,
            "allocatedBytes": int(alloc) if isinstance(alloc, (int, float)) else None,
            "freeBytes": int(free) if isinstance(free, (int, float)) else None,
            "scanState": str(scan.get("state") or ""),
            "scanErrors": int(scan.get("errors") or 0) if scan.get("errors") is not None else 0,
        })
    out: dict[str, Any] = {"osKind": "truenas", "pools": pools}
    try:
        disks_raw = _truenas_ws_call(base_url, api_key, "disk.query", [])
        if isinstance(disks_raw, list):
            out["diskCount"] = len(disks_raw)
    except Exception:
        pass
    loadavg = sys_info.get("loadavg") if isinstance(sys_info.get("loadavg"), list) else []
    if loadavg and isinstance(loadavg[0], (int, float)):
        out["cpuLoad1"] = round(float(loadavg[0]), 2)
    if rep_temp is not None:
        out["tempC"] = rep_temp
    return out


def _pick_target_node_id(
    nodes: list[dict[str, Any]],
    host_name: str,
    fallback_ids: tuple[str, ...],
    fallback_suffixes: tuple[str, ...],
    fallback_prefixes: tuple[str, ...] = (),
) -> str | None:
    if not host_name:
        return None
    for node in nodes:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        ips = [str(ip).strip().lower() for ip in (node.get("ips") or []) if str(ip).strip()]
        if host_name in ips:
            return str(node["id"])
    for node in nodes:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        nid = str(node["id"])
        ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
        if nid in fallback_ids or any(nid.startswith(pfx) for pfx in fallback_prefixes):
            return nid
        if any(ip.endswith(sfx) for ip in ips for sfx in fallback_suffixes):
            return nid
    return None


def plan_metrics_targets(
    topo: dict[str, Any],
    integrations_cfg: dict[str, Any],
    node_id: str | None = None,
) -> list[dict[str, Any]]:
    """Select target nodes and probe types from topology snapshot."""
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    target_id = str(node_id).strip() if node_id is not None and str(node_id).strip() else None

    if target_id is not None:
        matched = [n for n in nodes if isinstance(n, dict) and n.get("id") == target_id]
        if not matched:
            raise OpsNodeNotFoundError(f"Node not found: {target_id}")
        candidates = matched
    else:
        candidates = [n for n in nodes if isinstance(n, dict)]

    prusa_url, prusa_host_name = _build_base_url(str(integrations_cfg.get("prusaHost") or ""), "http")
    truenas_url, truenas_host_name = _build_base_url(str(integrations_cfg.get("truenasHost") or ""), "https")
    win_host_raw = str(integrations_cfg.get("windowsHost") or "").strip()
    win_port = int(integrations_cfg.get("windowsPort") or 22)
    win_user = str(integrations_cfg.get("windowsUser") or "").strip()
    win_pass = str(integrations_cfg.get("windowsPass") or "").strip()
    win_hosts = {h.strip().lower() for h in re.split(r"[,;\s]+", win_host_raw) if h.strip()}

    prusa_nid = _pick_target_node_id(nodes, prusa_host_name, ("iot-183",), (".183",)) if prusa_url else None
    truenas_nid = (
        _pick_target_node_id(nodes, truenas_host_name, ("srv-nas",), (".2", ".3"), ("nas-",))
        if truenas_url
        else None
    )

    jobs: list[dict[str, Any]] = []
    for node in candidates:
        nid = str(node.get("id") or "")
        if not nid:
            continue
        ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
        ports: set[int] = set()
        for raw_p in node.get("ports") or []:
            try:
                ports.add(int(raw_p))
            except (TypeError, ValueError):
                continue

        do_exporter = bool(ips) and (9100 in ports) and (target_id is not None or node.get("online") is True)
        do_prusa = bool(prusa_url) and (nid == prusa_nid)
        do_truenas = bool(truenas_url) and (nid == truenas_nid)
        matched_win_ip = next((ip for ip in ips if ip.lower() in win_hosts), "")
        do_windows = bool(matched_win_ip) or (bool(ips) and (9182 in ports) and (target_id is not None or node.get("online") is True))

        if do_exporter or do_prusa or do_truenas or do_windows:
            jobs.append({
                "nodeId": nid,
                "ip": ips[0] if ips else "",
                "doExporter": do_exporter,
                "doPrusa": do_prusa,
                "prusaUrl": prusa_url,
                "doTruenas": do_truenas,
                "truenasUrl": truenas_url,
                "doWindows": do_windows,
                "windowsHost": matched_win_ip or (ips[0] if ips else ""),
                "windowsPort": win_port,
                "windowsUser": win_user,
                "windowsPass": win_pass,
            })
    return jobs


def probe_metrics_targets(
    jobs: list[dict[str, Any]],
    integrations_cfg: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    """Run Node Exporter, PrusaLink, and TrueNAS metric probes in parallel."""
    if not jobs:
        return {}

    prusa_key = str(integrations_cfg.get("prusaApiKey") or "")
    truenas_key = str(integrations_cfg.get("truenasApiKey") or "")
    now_iso = _now_iso()

    def _run_job(job: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        nid = job["nodeId"]
        merged: dict[str, Any] = {}
        if job.get("doExporter") and job.get("ip"):
            exp_res = _probe_node_exporter(job["ip"], timeout_sec=1.5)
            if exp_res:
                merged.update(exp_res)
        if job.get("doPrusa") and job.get("prusaUrl"):
            prusa_res = _probe_prusalink(job["prusaUrl"], prusa_key)
            if prusa_res:
                merged.update(prusa_res)
        if job.get("doTruenas") and job.get("truenasUrl"):
            tn_res = _probe_truenas(job["truenasUrl"], truenas_key)
            if tn_res:
                merged.update(tn_res)
        if job.get("doWindows") and job.get("windowsHost"):
            win_res = _probe_windows_exporter(
                job["windowsHost"],
                int(job.get("windowsPort") or 22),
                user=str(job.get("windowsUser") or ""),
                password=str(job.get("windowsPass") or ""),
            )
            if win_res:
                merged.update(win_res)
        if not merged:
            return nid, None
        merged["updatedAt"] = now_iso
        return nid, merged

    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        futures = [pool.submit(_run_job, job) for job in jobs]
        for fut in concurrent.futures.as_completed(futures):
            try:
                nid, metrics = fut.result()
                if metrics is not None:
                    results[nid] = metrics
            except Exception:
                pass
    return results


def apply_metrics_results(topo: dict[str, Any], results: dict[str, dict[str, Any]]) -> int:
    """Attach probed metrics onto topology nodes and return count of updated nodes."""
    if not results:
        return 0
    updated = 0
    for node in topo.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        if nid in results:
            node["metrics"] = results[nid]
            updated += 1
    return updated


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
# Sign-in and the admin check of the POST routes run in serve_map before the router.

def _route_node_metrics(req: Any) -> None:
    log = req.service("log")
    try:
        t0 = time.monotonic()
        body = req.http._read_json_body(allow_empty=True)
        if not isinstance(body, dict):
            req.send(400, {"ok": False, "error": "Invalid JSON body"})
            return
        node_id = str(body.get("nodeId") if body.get("nodeId") is not None else "").strip() or None
        cfg = req.service("raw_integrations")
        with req.service("scan_lock"):
            jobs = plan_metrics_targets(req.topology(), cfg, node_id=node_id)
        results = probe_metrics_targets(jobs, cfg)  # without the lock: this waits for the devices
        with req.service("scan_lock"):
            topo = req.topology()
            updated = apply_metrics_results(topo, results)
            if updated > 0:
                req.service("save_topology")(topo)
        duration_ms = int((time.monotonic() - t0) * 1000)
        log(f"Node metrics probe done in {duration_ms}ms: {updated}/{len(jobs)} updated")
        req.send(200, {"ok": True, "updated": updated, "durationMs": duration_ms, "topology": topo})
    except OpsNodeNotFoundError as exc:
        req.send(404, {"ok": False, "error": str(exc)})
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        log(f"Node metrics error: {exc}")
        req.send(500, {"ok": False, "error": str(exc)})


ROUTES = [
    ("POST", "/api/node-metrics", _route_node_metrics, None),
]
