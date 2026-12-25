"""A TrueNAS: its JSON-RPC interface over a WebSocket, and its pools, load and temperature."""
from __future__ import annotations

import base64
import datetime
import json
import math
import os
import socket
import ssl
import struct
import urllib.parse
from typing import Any

from lannoc_common import add_reason as _note, http_get_text as _http_get_text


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


def _probe_truenas(base_url: str, api_key: str, why: list[Exception] | None = None) -> dict[str, Any] | None:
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
        except Exception as exc:
            _note(why, exc)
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
