"""TP-Link: Kasa plugs in the own network (TCP 9999), newer Kasa/Tapo plugs (KLAP HTTP), the TP-Link cloud, and whether an Archer C6U answers."""
from __future__ import annotations

import base64
import hashlib
import http.cookiejar
import json
import os
import socket
import struct
import urllib.parse
import urllib.request
from typing import Any

from lannoc_vendor_http import device_host, device_url, failed, nothing, open_device, refused


# ── Pure-Python AES-128-CBC (for TP-Link KLAP v2 without external crypto deps) ──

_SBOX = (
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
)
_INV_SBOX = tuple(_SBOX.index(i) for i in range(256))
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a: int) -> int:
    return (((a << 1) ^ 0x1B) & 0xFF) if (a & 0x80) else (a << 1)


def _gmul(a: int, b: int) -> int:
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        a = _xtime(a)
        b >>= 1
    return p


def _aes128_expand_key(key: bytes) -> list[list[int]]:
    w = list(key)
    for i in range(4, 44):
        t = w[(i - 1) * 4 : i * 4]
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // 4 - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        prev = w[(i - 4) * 4 : (i - 3) * 4]
        w.extend(prev[j] ^ t[j] for j in range(4))
    return [w[r * 16 : (r + 1) * 16] for r in range(11)]


def _aes128_encrypt_block(block: bytes, rks: list[list[int]]) -> bytes:
    s = [block[i] ^ rks[0][i] for i in range(16)]
    for rnd in range(1, 11):
        s = [_SBOX[b] for b in s]
        s = [s[0], s[5], s[10], s[15], s[4], s[9], s[14], s[3], s[8], s[13], s[2], s[7], s[12], s[1], s[6], s[11]]
        if rnd < 10:
            ns = [0] * 16
            for c in range(4):
                i = c * 4
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                t = a0 ^ a1 ^ a2 ^ a3
                ns[i] = a0 ^ t ^ _xtime(a0 ^ a1)
                ns[i + 1] = a1 ^ t ^ _xtime(a1 ^ a2)
                ns[i + 2] = a2 ^ t ^ _xtime(a2 ^ a3)
                ns[i + 3] = a3 ^ t ^ _xtime(a3 ^ a0)
            s = ns
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
    return bytes(s)


def _aes128_decrypt_block(block: bytes, rks: list[list[int]]) -> bytes:
    s = [block[i] ^ rks[10][i] for i in range(16)]
    for rnd in range(9, -1, -1):
        s = [s[0], s[13], s[10], s[7], s[4], s[1], s[14], s[11], s[8], s[5], s[2], s[15], s[12], s[9], s[6], s[3]]
        s = [_INV_SBOX[b] for b in s]
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
        if rnd > 0:
            ns = [0] * 16
            for c in range(4):
                i = c * 4
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                ns[i] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
                ns[i + 1] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
                ns[i + 2] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
                ns[i + 3] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)
            s = ns
    return bytes(s)


def _aes128_cbc_encrypt(key: bytes, iv: bytes, plaintext: bytes) -> bytes:
    rks = _aes128_expand_key(key)
    pad = 16 - (len(plaintext) % 16)
    data = plaintext + bytes([pad] * pad)
    out = bytearray()
    prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(data[i + j] ^ prev[j] for j in range(16))
        prev = _aes128_encrypt_block(blk, rks)
        out.extend(prev)
    return bytes(out)


def _aes128_cbc_decrypt(key: bytes, iv: bytes, ciphertext: bytes) -> bytes:
    if not ciphertext or len(ciphertext) % 16 != 0:
        raise ValueError("Invalid AES-CBC ciphertext length")
    rks = _aes128_expand_key(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(ciphertext), 16):
        cblk = ciphertext[i : i + 16]
        pblk = _aes128_decrypt_block(cblk, rks)
        out.extend(pblk[j] ^ prev[j] for j in range(16))
        prev = cblk
    pad = out[-1]
    if pad < 1 or pad > 16 or any(b != pad for b in out[-pad:]):
        raise ValueError("Invalid PKCS#7 padding")
    return bytes(out[:-pad])


def klap_auth_hash(username: str, password: str) -> bytes:
    """KLAP v2, as python-kasa does it: SHA-256 over the two SHA-1 sums."""
    u_hash = hashlib.sha1(username.encode("utf-8")).digest()
    p_hash = hashlib.sha1(password.encode("utf-8")).digest()
    return hashlib.sha256(u_hash + p_hash).digest()


def klap_derive_session(local_seed: bytes, remote_seed: bytes, auth_hash: bytes) -> tuple[bytes, bytes, int, bytes]:
    """Derive (aes_key, iv_prefix_12b, initial_seq, sig_prefix_28b) for TP-Link KLAP v2."""
    material = local_seed + remote_seed + auth_hash
    key = hashlib.sha256(b"lsk" + material).digest()[:16]
    iv_full = hashlib.sha256(b"iv" + material).digest()
    iv_prefix = iv_full[:12]
    seq = struct.unpack(">i", iv_full[-4:])[0]  # the last four bytes, not the four after the prefix
    sig = hashlib.sha256(b"ldk" + material).digest()[:28]
    return key, iv_prefix, seq, sig


def _klap_iv(iv_prefix: bytes, seq: int) -> bytes:
    return iv_prefix + struct.pack(">i", seq)


def klap_encrypt(key: bytes, iv_prefix: bytes, sig: bytes, seq: int, payload: bytes) -> bytes:
    ct = _aes128_cbc_encrypt(key, _klap_iv(iv_prefix, seq), payload)
    mac = hashlib.sha256(sig + struct.pack(">i", seq) + ct).digest()
    return mac + ct


def klap_decrypt(key: bytes, iv_prefix: bytes, sig: bytes, seq: int, blob: bytes) -> bytes:
    if len(blob) < 48:
        raise ValueError("KLAP response too short")
    mac, ct = blob[:32], blob[32:]
    expected = hashlib.sha256(sig + struct.pack(">i", seq) + ct).digest()
    if mac != expected:
        raise ValueError("KLAP response signature mismatch")
    return _aes128_cbc_decrypt(key, _klap_iv(iv_prefix, seq), ct)


def probe_tplink_klap(host: str, username: str, password: str, port: int = 80) -> dict[str, Any]:
    """Query newer TP-Link Kasa & Tapo smart plugs (P110/P115/KP125M) over local HTTP KLAP v2."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Host/IP is required"}
    if not username or not password:
        return {"ok": False, "error": "TP-Link KLAP username and password are required"}
    try:
        base = device_url(host_s, int(port or 80), "http")
        auth_hash = klap_auth_hash(username, password)
        local_seed = os.urandom(16)
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        req1 = urllib.request.Request(f"{base}/app/handshake1", data=local_seed, headers={"Content-Type": "application/octet-stream"}, method="POST")
        with opener.open(req1, timeout=5) as r1:
            body1 = r1.read()
        if len(body1) < 48:
            return nothing()
        remote_seed, server_hash = body1[:16], body1[16:48]
        if hashlib.sha256(local_seed + remote_seed + auth_hash).digest() != server_hash:
            return refused()

        client_hash = hashlib.sha256(remote_seed + local_seed + auth_hash).digest()
        req2 = urllib.request.Request(f"{base}/app/handshake2", data=client_hash, headers={"Content-Type": "application/octet-stream"}, method="POST")
        with opener.open(req2, timeout=5) as r2:
            r2.read()

        key, iv_prefix, seq, sig = klap_derive_session(local_seed, remote_seed, auth_hash)

        def _rpc(payload: dict[str, Any]) -> dict[str, Any]:
            nonlocal seq
            seq += 1
            enc = klap_encrypt(key, iv_prefix, sig, seq, json.dumps(payload).encode("utf-8"))
            req = urllib.request.Request(
                f"{base}/app/request?seq={seq}",
                data=enc,
                headers={"Content-Type": "application/octet-stream"},
                method="POST",
            )
            with opener.open(req, timeout=5) as resp:
                dec = klap_decrypt(key, iv_prefix, sig, seq, resp.read())
            return json.loads(dec.decode("utf-8", errors="replace"))

        info_res = _rpc({"method": "get_device_info"})
        info = info_res.get("result") if isinstance(info_res.get("result"), dict) else {}
        alias = str(info.get("nickname") or "")
        if alias:
            try:
                alias = base64.b64decode(alias).decode("utf-8", errors="replace")
            except Exception:
                pass
        model = str(info.get("model") or "")
        relay_state = 1 if info.get("device_on") else 0 if "device_on" in info else None

        energy_res = _rpc({"method": "get_energy_usage"})
        energy = energy_res.get("result") if isinstance(energy_res.get("result"), dict) else {}
        watts: float | None = None
        kwh: float | None = None
        if energy.get("current_power") is not None:
            watts = round(max(0.0, float(energy["current_power"]) / 1000.0), 2)
        if energy.get("month_energy") is not None:
            kwh = round(max(0.0, float(energy["month_energy"]) / 1000.0), 3)
        elif energy.get("today_energy") is not None:
            kwh = round(max(0.0, float(energy["today_energy"]) / 1000.0), 3)

        return {
            "ok": True,
            "protocol": "tplink-klap",
            "host": host_s,
            "alias": alias or host_s,
            "model": model,
            "mac": info.get("mac"),
            "relayState": relay_state,
            "rssi": info.get("rssi"),
            "powerWatts": watts,
            "totalKwh": kwh,
            "energy": energy,
        }
    except Exception as exc:
        return failed(exc, host_s)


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
