"""Packet capture on an endpoint."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from lannoc_common import append_audit, now_iso, read_json, write_json


def list_pcap_captures(data_dir: Path) -> dict[str, Any]:
    raw = read_json(data_dir / "v62_pcap_captures.json", {"captures": []})
    caps = raw.get("captures") if isinstance(raw, dict) and isinstance(raw.get("captures"), list) else []
    return {"ok": True, "captures": caps[:50], "count": len(caps)}


def start_pcap_capture(
    data_dir: Path,
    agent_id: str,
    interface: str = "any",
    bpf_filter: str = "",
    duration_sec: int = 20,
    max_mb: int = 10,
    os_hint: str = "linux",
) -> dict[str, Any]:
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    dur = max(10, min(60, int(duration_sec or 20)))
    cap_mb = max(1, min(10, int(max_mb or 10)))
    iface = re.sub(r"[^a-zA-Z0-9._:-]", "", str(interface or "any"))[:32] or "any"
    bpf = re.sub(r"[;&|`$<>]", "", str(bpf_filter or "")).strip()[:120]
    cid = f"pcap_{uuid.uuid4().hex[:10]}"
    is_win = str(os_hint or "").lower().startswith("win")
    if is_win:
        cmd_preview = f"pktmon start --capture --pkt-size 0 --file-size {cap_mb} --file-name C:\\ProgramData\\LAN-NOC-Agent\\{cid}.etl; Start-Sleep {dur}; pktmon stop; pktmon etl2pcap C:\\ProgramData\\LAN-NOC-Agent\\{cid}.etl -o C:\\ProgramData\\LAN-NOC-Agent\\{cid}.pcapng"
    else:
        flt = f" '{bpf}'" if bpf else ""
        cmd_preview = f"timeout {dur} tcpdump -i {iface} -C {cap_mb} -W 1 -w /tmp/{cid}.pcap{flt}"

    rec = {
        "capture_id": cid,
        "agent_id": aid,
        "interface": iface,
        "bpf_filter": bpf,
        "duration_sec": dur,
        "max_mb": cap_mb,
        "os": "windows" if is_win else "linux",
        "command": cmd_preview,
        "status": "queued",
        "created_at": now_iso(),
    }
    raw = read_json(data_dir / "v62_pcap_captures.json", {"captures": []})
    caps = raw.get("captures") if isinstance(raw, dict) and isinstance(raw.get("captures"), list) else []
    caps.insert(0, rec)
    write_json(data_dir / "v62_pcap_captures.json", {"captures": caps[:50]})
    append_audit(data_dir, "pcap_start", agent_id=aid, detail=f"{cid} ({dur}s, {iface}, filter={bpf or 'none'})")
    return {"ok": True, "capture": rec}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_list(req: Any) -> None:
    req.send(200, list_pcap_captures(req.data_dir))


def _route_start(req: Any) -> None:
    body = req.body()
    req.send_result(start_pcap_capture(
        req.data_dir,
        str(body.get("agent_id") or ""),
        interface=str(body.get("interface") or "any"),
        bpf_filter=str(body.get("bpf_filter") or ""),
        duration_sec=int(body.get("duration_sec") or 20),
        max_mb=int(body.get("max_mb") or 10),
        os_hint=str(body.get("os") or "linux"),
    ))


ROUTES = [
    ("GET",  "/api/v62/pcap/list",  _route_list, "rmm"),
    ("POST", "/api/v62/pcap/start", _route_start, "rmm"),
]
