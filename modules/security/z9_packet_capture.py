"""Packet capture on an endpoint: tcpdump on Linux and macOS, pktmon on Windows, for up to a minute.

It runs as a signed command. The file stays on the endpoint, readable by administrators only. The inspector reads it through
a session of the file manager, without keeping it here."""
from __future__ import annotations

import re
import threading
import uuid
from pathlib import Path
from typing import Any

from z9_common import append_audit, now_iso, read_json, to_float, write_json
from z9_rmm_endpoint_tools import _agent_os_kind, _load_agents, _queue_agent_cmd, allowed, confirmed_actor, visible

_LOCK = threading.Lock()
_FILTER_RE = re.compile(r"(?!-)[A-Za-z0-9 .:/()_=!<>&|\[\]-]{0,120}")
_WIN_PART_RE = re.compile(r"(?:(tcp|udp|icmp)|(?:(tcp|udp) )?port (\d{1,5})|host ([0-9a-f.:]+))", re.I)


def _captures(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(data_dir / "v62_pcap_captures.json", {})
    caps = raw.get("captures") if isinstance(raw, dict) else None
    return [c for c in caps if isinstance(c, dict)] if isinstance(caps, list) else []


def _outcome(cmd: dict[str, Any]) -> dict[str, Any]:
    status, out = str(cmd.get("status") or "unknown"), {"size_bytes": None, "error": ""}
    if status == "timed_out":
        return {**out, "status": "failed", "error_key": "pcapErrTimeout", "error": "The endpoint did not report back in time."}
    if status == "completed":
        size = re.search(r"^Z9-CAPTURE (\d+)", str(cmd.get("stdout") or ""), re.M)
        status, out["size_bytes"] = "done" if size else "failed", int(size.group(1)) if size else None
    if status == "failed":
        out["error"] = str(cmd.get("stderr") or cmd.get("stdout") or "").strip()[-300:]
    return {**out, "status": status}


def list_pcap_captures(data_dir: Path) -> dict[str, Any]:
    """The captures with how far they are, taken from their commands. Entries of older versions were never sent: left out."""
    cmds = _load_agents(data_dir).get("commands") or {}
    out, ended = [], {}
    for cap in _captures(data_dir):
        if not cap.get("command_id"):
            continue
        cmd = cmds.get(cap["command_id"])
        # A busy endpoint drops old commands from its history: what became of this one is then in the capture itself.
        res = _outcome(cmd) if cmd else {"status": "unknown", "size_bytes": None, "error": "", **(cap.get("result") or {})}
        if cmd and res["status"] in ("done", "failed", "cancelled") and cap.get("result") != res:
            ended[cap["capture_id"]] = res
        out.append({**{k: v for k, v in cap.items() if k != "result"}, **res})
    if ended:
        with _LOCK:
            write_json(data_dir / "v62_pcap_captures.json", {"captures": [{**c, "result": ended.get(c.get("capture_id"), c.get("result"))} for c in _captures(data_dir)]})
    return {"ok": True, "captures": out, "count": len(out)}


def _unix_script(path: str, mac: bool, interface: str, bpf: str, seconds: int, max_bytes: int) -> str:
    # macOS has no "any" and no timeout program. tcpdump writes to a pipe, so head can stop it at the size limit.
    where = "" if mac and interface == "any" else f"-i {interface} "
    return f"""command -v tcpdump >/dev/null 2>&1 || {{ echo 'tcpdump is not installed' >&2; exit 1; }}
umask 077
limit() {{ if command -v timeout >/dev/null 2>&1; then timeout -s INT "$@"; else perl -e 'alarm shift; exec @ARGV' "$@"; fi; }}
limit {seconds} tcpdump -n -U -s 0 {where}-w - '{bpf}' 2>'{path}.log' | head -c {max_bytes} >'{path}'
size=$(wc -c <'{path}' | tr -d ' ')
if [ "$size" -eq 0 ]; then tail -n 3 '{path}.log' >&2; rm -f '{path}' '{path}.log'; exit 1; fi
rm -f '{path}.log'
echo "Z9-CAPTURE $size"
echo '{path}'"""


def _windows_filter(bpf: str) -> str | None:
    """pktmon knows no BPF: "tcp port 443", "udp", "host 192.0.2.1", joined with "and". None for anything else."""
    args: dict[str, str] = {}
    for part in filter(None, re.split(r"\s+and\s+", " ".join(bpf.split()), flags=re.I)):
        m = _WIN_PART_RE.fullmatch(part)
        if not m:
            return None
        for flag, value in (("-t", (m.group(1) or m.group(2) or "").upper()), ("-p", m.group(3)), ("-i", m.group(4))):
            if value and flag in args:
                return None
            if value:
                args[flag] = value
    return " ".join(f"{k} {v}" for k, v in args.items())


def _windows_script(path: str, flt: str, seconds: int, max_mb: int) -> str:
    # Without "--comp nics" every packet is in the file once for each layer of the network stack it passes.
    folder = path.rsplit("\\", 1)[0]
    return f"""$ErrorActionPreference = 'Stop'
if (-not (Get-Command pktmon -ErrorAction SilentlyContinue)) {{ throw 'pktmon is not on this Windows version' }}
New-Item -ItemType Directory -Force '{folder}' | Out-Null
icacls '{folder}' /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
pktmon filter remove | Out-Null
{f"pktmon filter add Z9 {flt} | Out-Null" if flt else ""}
$out = pktmon start --capture --comp nics --pkt-size 0 --file-size {max_mb} --file-name '{path}.etl' | Out-String
if ($LASTEXITCODE -ne 0) {{ throw "pktmon did not start: $out" }}
try {{ Start-Sleep -Seconds {seconds} }} finally {{ pktmon stop | Out-Null; pktmon filter remove | Out-Null }}
$out = pktmon etl2pcap '{path}.etl' --out '{path}' | Out-String
Remove-Item -Force '{path}.etl'
if (-not (Test-Path '{path}')) {{ throw "No capture file: $out" }}
Write-Output "Z9-CAPTURE $((Get-Item '{path}').Length)"
Write-Output '{path}'"""


def start_pcap_capture(data_dir: Path, agent_id: str, interface: str = "any", bpf_filter: str = "", duration_sec: Any = 20,
                       max_mb: Any = 10, actor: str = "admin") -> dict[str, Any]:
    agent = (_load_agents(data_dir).get("agents") or {}).get(agent_id)
    if not isinstance(agent, dict):
        return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
    bpf = str(bpf_filter or "").strip(" ")
    if not _FILTER_RE.fullmatch(bpf):
        return {"ok": False, "error_key": "pcapErrFilter", "error": "The filter has characters that a capture filter does not use."}
    seconds, mb = (int(max(lo, min(hi, to_float(v) or std))) for v, lo, hi, std in ((duration_sec, 10, 60, 20), (max_mb, 1, 10, 10)))
    iface = re.sub(r"[^a-zA-Z0-9._:]", "", str(interface or ""))[:32] or "any"
    os_kind, cid = _agent_os_kind(agent), f"pcap_{uuid.uuid4().hex[:10]}"
    if os_kind == "windows":
        flt = _windows_filter(bpf)
        if flt is None:
            return {"ok": False, "error_key": "pcapErrWinFilter", "error": "On Windows the filter can be: tcp, udp or icmp, port, host, joined with \"and\"."}
        path, shell = f"C:\\ProgramData\\LAN-NOC-Agent\\captures\\{cid}.pcapng", "powershell"
        script = _windows_script(path, flt, seconds, mb)
    else:
        path, shell = f"/tmp/{cid}.pcap", "bash"
        script = _unix_script(path, os_kind == "macos", iface, bpf, seconds, mb * 1024 * 1024)
    res = _queue_agent_cmd(data_dir, agent_id, f"Packet capture ({seconds} s)", shell, script, actor=actor)
    if not res.get("ok"):
        return res
    cap = {"capture_id": cid, "agent_id": agent_id, "hostname": str(agent.get("hostname") or agent_id), "command_id": res["command_id"], "path": path,
           "interface": iface, "bpf_filter": bpf, "duration_sec": seconds, "max_mb": mb, "os": os_kind, "created_at": now_iso()}
    with _LOCK:
        write_json(data_dir / "v62_pcap_captures.json", {"captures": [cap, *_captures(data_dir)][:50]})
    append_audit(data_dir, "pcap_start", actor=actor, agent_id=agent_id, detail=f"{cid} ({seconds} s, {iface}, filter={bpf or 'none'})")
    return {"ok": True, "capture": {**cap, "status": "queued"}}


def fetch_capture(data_dir: Path, capture_id: str, session_id: str) -> bytes | dict[str, Any]:
    """The file of a finished capture, read through this file manager session; else what went wrong. "pending": the
    endpoint has not connected yet, so ask again. The session is over afterwards."""
    import base64
    import z9_file_relay as relay
    from z9_pcap_inspect import MAX_BYTES, bad_file
    cap = next((c for c in _captures(data_dir) if c.get("capture_id") == capture_id), None)
    sess = relay._SESS.get(session_id)
    if not cap or not sess or sess["agent_id"] != cap.get("agent_id"):
        return {"ok": False, "error_key": "liveErrNotActive", "error": "The file manager session has ended."}
    data, pending = b"", False
    try:
        while True:
            res = relay.request(session_id, "read", {"path": cap["path"], "offset": len(data)}, timeout=20)
            pending = bool(res.get("pending"))
            if not res.get("ok"):
                return res
            part = base64.b64decode(str(res.get("data_b64") or ""))
            data += part
            if len(data) > MAX_BYTES or int(res.get("size") or 0) > MAX_BYTES:
                raise bad_file()
            if res.get("eof") or not part:
                return data
    finally:
        if not pending:
            relay.stop_session(session_id)


# --- routes --------------------------------------------------------------------------------------------------------

def _route_list(req: Any) -> None:
    caps = visible(req, list_pcap_captures(req.data_dir)["captures"])
    req.send(200, {"ok": True, "captures": caps, "count": len(caps)})


def _route_start(req: Any) -> None:
    body = req.body()
    aid = str(body.get("agent_id") or "").strip()
    if allowed(req, "rmm_scripting", [aid]) and (who := confirmed_actor(req, body)):
        req.send_result(start_pcap_capture(req.data_dir, aid, interface=str(body.get("interface") or "any"), bpf_filter=str(body.get("bpf_filter") or ""),
                                           duration_sec=body.get("duration_sec"), max_mb=body.get("max_mb"), actor=who))


def _route_inspect(req: Any) -> None:
    """HTTP, DNS and TLS handshakes in a .pcap or .pcapng file: one that was sent (base64), or the file of a capture on an
    endpoint (capture_id), read through a file manager session that the page has opened with a confirmation."""
    import base64
    from z9_pcap_inspect import bad_file, inspect_pcap_bytes
    body = req.body()
    if cid := str(body.get("capture_id") or ""):
        cap = next((c for c in _captures(req.data_dir) if c.get("capture_id") == cid), {})
        if not allowed(req, "rmm_scripting", [cap.get("agent_id")]):
            return
        got = fetch_capture(req.data_dir, cid, str(body.get("session_id") or ""))
        req.send(200, inspect_pcap_bytes(got) if isinstance(got, bytes) else got)
        return
    if not allowed(req, "rmm_scripting"):
        return
    try:
        raw = base64.b64decode(str(body.get("pcap_b64") or "").strip(), validate=True)
    except ValueError:
        raise bad_file() from None
    req.send(200, inspect_pcap_bytes(raw))


ROUTES = [
    ("GET",  "/api/v62/pcap/list",    _route_list,    "rmm"),
    ("POST", "/api/v62/pcap/start",   _route_start,   "rmm"),
    ("POST", "/api/v62/pcap/inspect", _route_inspect, "rmm", "settings:write"),
]
