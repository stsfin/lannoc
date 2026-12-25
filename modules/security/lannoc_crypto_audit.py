"""The encryption check (/api/v49/crypto-audit): old TLS versions, weak ciphers and weak SSH methods."""
from __future__ import annotations

import re
import socket
import ssl
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from lannoc_common import first_node_ip

WEAK_CIPHER_RE = re.compile(r"(RC4|DES|3DES|MD5|NULL|EXPORT|ANON|CBC)", re.I)
WEAK_SSH_RE = re.compile(r"(diffie-hellman-group1-sha1|diffie-hellman-group14-sha1|ssh-rsa\b|ssh-dss|arcfour|3des-cbc|aes128-cbc|hmac-md5|hmac-sha1\b)", re.I)


def _tls_handshake(host: str, port: int, timeout: float, old_only: bool = False) -> tuple[str, str, int]:
    """Version, cipher and key bits that the server agrees to. Python refuses TLS 1.0 and 1.1 by itself, and then a server
    that speaks nothing newer looks as if it were not there: allow everything, because this only looks."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        ctx.minimum_version = ssl.TLSVersion.TLSv1
        if old_only:
            ctx.maximum_version = ssl.TLSVersion.TLSv1_1
    ctx.set_ciphers("ALL:COMPLEMENTOFALL:@SECLEVEL=0" if old_only else "DEFAULT:ALL:@SECLEVEL=0")
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cipher = ssock.cipher() or ("", "", 0)
            return str(ssock.version() or ""), str(cipher[0] or ""), int(cipher[2] or 0)


def _weak_cipher(name: str) -> bool:
    # OpenSSL names a CBC cipher without saying so (AES128-SHA): what is left after the authenticated ones is CBC
    return bool(name) and (bool(WEAK_CIPHER_RE.search(name)) or not re.search(r"GCM|CCM|CHACHA20", name, re.I))


def _probe_tls_host(host: str, port: int = 443, timeout: float = 3.0) -> dict[str, Any]:
    try:
        ver, cipher_name, bits = _tls_handshake(host, port, timeout)
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "TLS", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}
    issues: list[str] = []
    old = ver if ver in ("SSLv3", "TLSv1", "TLSv1.1") else ""
    if not old:  # the best both sides know is fine; does the server still take the old ones too?
        try:
            old = _tls_handshake(host, port, timeout, old_only=True)[0]
        except Exception:
            pass
    if old:
        issues.append(f"Deprecated protocol {old}")
    if _weak_cipher(cipher_name):
        issues.append(f"Weak cipher {cipher_name}")
    return {
        "host": f"{host}:{port}",
        "proto": "TLS",
        "version": ver,
        "cipher": cipher_name,
        "bits": bits,
        "issues": issues,
        "grade": "A" if not issues else ("C" if len(issues) == 1 else "F"),
        "ok": not issues,
    }


def _read_ssh_kexinit(sock: socket.socket) -> tuple[str, bytes]:
    """The server's version line, and its first packet: the lists of methods it accepts."""
    buf = b""
    banner = ""
    while not banner:  # a server may send other lines before its version
        while b"\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk or len(buf) > 65536:
                raise OSError("No SSH version line")
            buf += chunk
        line, buf = buf.split(b"\n", 1)
        if line.startswith(b"SSH-"):
            banner = line.decode("utf-8", errors="replace").strip()[:80]
    try:
        sock.sendall(b"SSH-2.0-Z9_Audit\r\n")
        while len(buf) < 4 or len(buf) < 4 + int.from_bytes(buf[:4], "big"):
            chunk = sock.recv(8192)
            if not chunk or int.from_bytes(buf[:4].ljust(4, b"\0"), "big") > 65536:
                break
            buf += chunk
    except OSError:
        pass
    return banner, buf


def _probe_ssh_host(host: str, port: int = 22, timeout: float = 2.5) -> dict[str, Any]:
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            banner, packet = _read_ssh_kexinit(sock)
    except Exception as exc:
        return {"host": f"{host}:{port}", "proto": "SSH", "version": "", "cipher": "", "issues": [str(exc)[:80]], "grade": "-", "ok": False, "unreachable": True}
    issues: list[str] = []
    if banner.startswith("SSH-1.") and not banner.startswith("SSH-1.99"):
        issues.append("Legacy SSH-1 protocol")
    m_ver = re.search(r"OpenSSH_(\d+)\.(\d+)", banner)
    if m_ver and int(m_ver.group(1)) < 8:
        issues.append(f"Outdated OpenSSH {m_ver.group(1)}.{m_ver.group(2)}")
    weak_algs: list[str] = []
    read = len(packet) > 26 and packet[5] == 20  # 20 = SSH_MSG_KEXINIT
    if read:
        weak_algs = sorted(set(WEAK_SSH_RE.findall(packet[22:].decode("ascii", errors="ignore"))))[:6]
        if weak_algs:
            issues.append("Weak SSH algos: " + ", ".join(weak_algs))
    return {
        "host": f"{host}:{port}",
        "proto": "SSH",
        "version": banner,
        "cipher": ", ".join(weak_algs) if weak_algs else "Modern KEX" if read else "",
        "issues": issues,
        "grade": "A" if not issues else ("B" if len(issues) == 1 else "D"),
        "ok": not issues,
    }


def run_crypto_audit(saved: dict[str, Any], topology: dict[str, Any], custom_targets: list[str] | None = None) -> dict[str, Any]:
    from lannoc_certificate_watch import list_ssl_watch_targets
    tls_hosts: list[tuple[str, int]] = []
    ssh_hosts: list[tuple[str, int]] = []
    seen_tls: set[str] = set()
    seen_ssh: set[str] = set()

    for raw in list(custom_targets or []) + list_ssl_watch_targets(saved):
        s = str((raw.get("host") or raw.get("target")) if isinstance(raw, dict) else raw or "").strip()
        if not s:
            continue
        s = re.sub(r"^https?://", "", s).split("/")[0]
        host, port = (s.rsplit(":", 1)[0], int(s.rsplit(":", 1)[1])) if ":" in s and s.rsplit(":", 1)[1].isdigit() else (s, 443)
        if f"{host}:{port}" not in seen_tls:
            seen_tls.add(f"{host}:{port}")
            tls_hosts.append((host, port))

    for n in (topology or {}).get("nodes") or []:
        ip = first_node_ip(n)
        if not ip:
            continue
        ports = [*(n.get("ports") or n.get("openPorts") or []), *(n.get("services") or [])]
        port_nums = {int(p.get("port") if isinstance(p, dict) else p) for p in ports if str(p.get("port") if isinstance(p, dict) else p).isdigit()}
        if 443 in port_nums and f"{ip}:443" not in seen_tls and len(tls_hosts) < 12:
            seen_tls.add(f"{ip}:443")
            tls_hosts.append((ip, 443))
        if 22 in port_nums and f"{ip}:22" not in seen_ssh and len(ssh_hosts) < 12:
            seen_ssh.add(f"{ip}:22")
            ssh_hosts.append((ip, 22))

    findings: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [pool.submit(_probe_tls_host, h, p) for h, p in tls_hosts[:12]] + [pool.submit(_probe_ssh_host, h, p) for h, p in ssh_hosts[:12]]
        for r in (j.result() for j in jobs):
            if not r.get("unreachable") or (custom_targets and r.get("proto") == "TLS"):
                findings.append(r)

    checked = sum(1 for f in findings if not f.get("unreachable"))
    weak_cnt = sum(1 for f in findings if f.get("issues") and not f.get("unreachable"))
    overall = "" if not checked else "A+" if weak_cnt == 0 else ("B" if weak_cnt <= 2 else ("C" if weak_cnt <= 5 else "D"))
    return {
        "ok": True,
        "grade": overall,
        "checkedCount": checked,
        "weakCount": weak_cnt,
        "findings": findings,
        "scannedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def route_v49_crypto_audit(req: Any) -> None:
    req.send(200, run_crypto_audit(req.settings(), req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET", "/api/v49/crypto-audit", route_v49_crypto_audit, "audit"),
]
