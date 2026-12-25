"""The magic packet, and boot sequences that wake devices one after another."""
from __future__ import annotations

import re
import secrets
import socket
import time
from typing import Any

from lannoc_common import list_full, number_between
from lannoc_ping_matrix import _tcp_or_ping_check


def send_wol_magic_packet(mac: str, broadcast: str = "255.255.255.255", port: int = 9) -> dict[str, Any]:
    clean = re.sub(r"[^0-9a-fA-F]", "", str(mac or ""))
    if len(clean) != 12:
        raise ValueError("Valid MAC address (12 hex digits) is required")
    mac_bytes = bytes.fromhex(clean)
    packet = b"\xff" * 6 + mac_bytes * 16
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(packet, (broadcast or "255.255.255.255", int(port or 9)))
    finally:
        sock.close()
    fmt = ":".join(clean[i:i + 2].upper() for i in range(0, 12, 2))
    return {"ok": True, "mac": fmt, "broadcast": broadcast, "port": int(port or 9)}


def list_boot_sequences(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41BootSeq")
    return list(arr) if isinstance(arr, list) else []


def save_boot_sequence(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    steps = body.get("steps") if isinstance(body.get("steps"), list) else []
    if not name or not steps:
        raise ValueError("Sequence name and at least one step are required")
    if len(steps) > 15:
        raise list_full(15)
    for st in steps:
        mac = str(st.get("mac") or "").strip() if isinstance(st, dict) else ""
        if not isinstance(st, dict) or not (mac or str(st.get("waitIp") or "").strip()) or (mac and len(re.sub(r"[^0-9a-fA-F]", "", mac)) != 12):
            raise ValueError("Valid MAC address (12 hex digits) is required")
        for k, lim in (("waitPort", (1, 65535)), ("waitSec", (10, 300))):
            if st.get(k):
                number_between(k, st[k], *lim)
    seq = {
        "id": str(body.get("id") or ("boot_" + secrets.token_hex(5))),
        "name": name,
        "steps": steps,
    }
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != seq["id"]]
    if len(arr) >= 20:
        raise list_full(20)
    arr.insert(0, seq)
    saved["v41BootSeq"] = arr
    return seq


def delete_boot_sequence(saved: dict[str, Any], seq_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != str(seq_id)]
    saved["v41BootSeq"] = arr
    return arr


def run_boot_sequence(saved: dict[str, Any], seq_id: str) -> dict[str, Any]:
    seq = next((s for s in list_boot_sequences(saved) if str(s.get("id")) == str(seq_id)), None)
    if not seq:
        raise ValueError("Boot sequence not found")
    log = []
    for st in seq.get("steps") or []:
        lbl = str(st.get("label") or st.get("mac") or "Host")
        mac = str(st.get("mac") or "").strip()
        wait_ip = str(st.get("waitIp") or "").strip()
        wait_port = int(st.get("waitPort") or 22)
        if mac:
            send_wol_magic_packet(mac)
            log.append({"label": lbl, "action": "wol", "status": "sent", "detail": f"WoL → {mac}"})
        if wait_ip:
            # Wait until the host answers before the next step (it used to check once, 1.5 s after the packet).
            # Port 22 is the UI default; Windows hosts usually answer on 3389/445 instead.
            ports = [wait_port] + [p for p in (3389, 445, 443, 80) if p != wait_port]
            limit = max(10, min(300, int(st.get("waitSec") or 120)))
            t0 = time.monotonic()
            up_port = 0
            while time.monotonic() - t0 < limit and not up_port:
                up_port = next((p for p in ports if _tcp_or_ping_check(wait_ip, p, timeout=1.0)), 0)
                if not up_port:
                    time.sleep(3)
            secs = int(time.monotonic() - t0)
            if not up_port:
                log.append({"label": lbl, "action": "check", "status": "timeout", "detail": f"{wait_ip} did not come up within {limit}s"})
                return {"ok": False, "sequence": seq["name"], "log": log, "error": f"{lbl}: {wait_ip} did not come up within {limit}s, sequence stopped"}
            log.append({"label": lbl, "action": "check", "status": "ok", "detail": f"{wait_ip}:{up_port} up after {secs}s"})
    return {"ok": True, "sequence": seq["name"], "log": log}


def _route_wol_send(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, send_wol_magic_packet(str(body.get("mac") or ""), str(body.get("broadcast") or "255.255.255.255"), int(body.get("port") or 9)))


def _route_boot_seq_get(req: Any) -> None:
    req.send(200, {"ok": True, "sequences": list_boot_sequences(req.settings())})


def _route_boot_seq_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    seq, seqs = req.update_settings(lambda cur: (save_boot_sequence(cur, body), list_boot_sequences(cur)))
    req.send(200, {"ok": True, "sequence": seq, "sequences": seqs})


def _route_boot_seq_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "sequences": req.update_settings(lambda cur: delete_boot_sequence(cur, str(body.get("id") or "")))})


def _route_boot_seq_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_boot_sequence(req.settings(), str(body.get("id") or "")))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v41/boot-seq",           _route_boot_seq_get,          None),
    ("POST", "/api/v41/wol/send",           _route_wol_send,              None),
    ("POST", "/api/v41/boot-seq",           _route_boot_seq_post,         None),
    ("POST", "/api/v41/boot-seq/delete",    _route_boot_seq_delete,       None),
    ("POST", "/api/v41/boot-seq/run",       _route_boot_seq_run,          None),
]
