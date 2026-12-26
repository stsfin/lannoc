"""TP-Link: Kasa plugs in the own network (TCP 9999), the TP-Link cloud, and whether an Archer C6U answers."""
from __future__ import annotations

import json
import socket
import struct
import urllib.parse
import urllib.request
from typing import Any

from lannoc_vendor_http import device_host, device_url, failed, nothing, open_device, refused


def _tplink_xor_encrypt(plain: str) -> bytes:
    key = 171
    out = bytearray()
    for ch in plain.encode("utf-8"):
        a = key ^ ch
        key = a
        out.append(a)
    return struct.pack(">I", len(out)) + bytes(out)


def _tplink_xor_decrypt(cipher: bytes) -> str:
    key = 171
    out = bytearray()
    for b in cipher:
        a = key ^ b
        key = b
        out.append(a)
    return out.decode("utf-8", errors="replace")


def _read_exactly(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        part = sock.recv(min(4096, n - len(buf)))
        if not part:
            break
        buf += part
    return buf


def probe_tplink_smarthome(host: str, port: int = 9999) -> dict[str, Any]:
    """Query local TP-Link Kasa SmartHome device via TCP :9999 XOR-JSON protocol."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Host/IP is required"}
    cmd = json.dumps({"system": {"get_sysinfo": {}}, "emeter": {"get_realtime": {}}})
    try:
        with socket.create_connection((device_host(host_s), int(port or 9999)), timeout=4.0) as sock:
            sock.sendall(_tplink_xor_encrypt(cmd))
            hdr = _read_exactly(sock, 4)
            length = struct.unpack(">I", hdr)[0] if len(hdr) == 4 else 0
            buf = _read_exactly(sock, length) if length <= 65536 else b""
        data = json.loads(_tplink_xor_decrypt(buf))
        sysinfo = (data.get("system") or {}).get("get_sysinfo") or {}
        if not sysinfo:
            return nothing()
        for k in ("latitude", "longitude", "latitude_i", "longitude_i"):  # where the owner lives: not to be kept or shown
            sysinfo.pop(k, None)
        power = (data.get("emeter") or {}).get("get_realtime")
        emeter = power if power and not power.get("err_code") else None  # a plug without a meter answers with an error
        watts = None
        kwh = None
        if emeter:
            from lannoc_smart_plug_meters import parse_kasa_emeter
            watts, kwh = parse_kasa_emeter(emeter)
        return {
            "ok": True,
            "protocol": "tplink-smarthome",
            "host": host_s,
            "alias": sysinfo.get("alias"),
            "model": sysinfo.get("model"),
            "mac": sysinfo.get("mac"),
            "relayState": sysinfo.get("relay_state"),
            "rssi": sysinfo.get("rssi"),
            "emeter": emeter,
            "powerWatts": watts,
            "totalKwh": kwh,
            "raw": data,
        }
    except Exception as exc:
        return failed(exc, host_s)


def probe_tplink_cloud(username: str, password: str) -> dict[str, Any]:
    """Authenticate to TP-Link Cloud (Kasa) and list cloud-bound devices."""
    if not username or not password:
        return {"ok": False, "error": "TP-Link Cloud username and password are required"}
    import uuid
    term_id = str(uuid.uuid4())
    login_body = {
        "method": "login",
        "params": {
            "appType": "Kasa_Android",
            "cloudUserName": username,
            "cloudPassword": password,
            "terminalUUID": term_id,
        },
    }
    try:
        req = urllib.request.Request(
            "https://wap.tplinkcloud.com",
            data=json.dumps(login_body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with open_device(req, 8, verify=True) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        if res.get("error_code") in (-20600, -20601):  # no such account, wrong password
            return refused()
        if res.get("error_code", -1) != 0:
            return {"ok": False, "error": res.get("msg") or f"TP-Link Cloud error {res.get('error_code')}"}
        token = (res.get("result") or {}).get("token")
        list_req = urllib.request.Request(
            f"https://wap.tplinkcloud.com?token={urllib.parse.quote(str(token))}",
            data=json.dumps({"method": "getDeviceList"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with open_device(list_req, 8, verify=True) as resp2:
            dev_res = json.loads(resp2.read().decode("utf-8"))
        devices = ((dev_res.get("result") or {}).get("deviceList") or [])
        return {"ok": True, "protocol": "tplink-cloud", "deviceCount": len(devices), "devices": devices}
    except Exception as exc:
        return failed(exc, "TP-Link Cloud")


def probe_tplink_archer_c6u(host: str, password: str = "", port: int = 0) -> dict[str, Any]:
    """Probe TP-Link Archer C6U / web UI endpoints (/cgi-bin/luci/;stok=... or public status)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Archer C6U host/IP is required"}
    try:
        base = device_url(host_s, port)
        # Check web login page / model info
        req = urllib.request.Request(f"{base}/cgi-bin/luci/;stok=/login?form=auth", method="GET")
        with open_device(req, 5) as resp:
            resp.read(2000)
        return {"ok": True, "protocol": "tplink-archer-c6u", "host": host_s, "reachable": True, "onlyReachable": True}
    except Exception as exc:
        return failed(exc, host_s)
