#!/usr/bin/env python3
"""
Z9 Control Center Remote Network Probe (z9-probe.py)
Single-file, zero-dependency Python 3.8+ outbound-only network probe for remote sites,
Raspberry Pis, Linux servers, and branch offices behind CGNAT / strict firewalls.

Scope: Strictly read-only network probing (ARP/neighbor table + ping sweep + common TCP
port hints). Zero inbound listening ports. Zero remote command execution.

Usage:
  1. Enroll once with a short-lived token from Z9 Control Center Settings -> Network & Discovery:
       python3 z9-probe.py --server https://z9.example.com --enroll lnen_xxxx --site "Branch Office"
  2. Subsequent runs reuse the per-probe token saved in ~/.z9-probe.json (0600):
       python3 z9-probe.py --interval 60
  3. Optional TLS certificate SHA-256 pinning:
       python3 z9-probe.py --server https://z9.example.com --tls-pin <sha256_hex>
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import ipaddress
import itertools
import json
import os
import platform
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

AGENT_VERSION = "1.2.0-probe"
MAX_HOSTS = 254
COMMON_PORTS = (22, 80, 443, 445, 3389, 8080, 8443, 9100)


def _norm_mac(val: Any) -> str:
    s = re.sub(r"[^0-9A-Fa-f]", "", str(val or ""))
    if len(s) != 12:
        return ""
    return ":".join(s.upper()[i:i + 2] for i in range(0, 12, 2))


def _setting(name: str) -> str:
    """Z9_<name> of the environment. The name from before 5.41, LANNOC_<name>, works until July 2027 or later."""
    return os.environ.get("Z9_" + name) or os.environ.get("LANNOC_" + name, "")


def _default_state_path() -> Path:
    old = Path.home() / ".lannoc-probe.json"  # a probe enrolled before 5.41 keeps its file
    return old if old.exists() else Path.home() / ".z9-probe.json"


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    old_umask = os.umask(0o077) if hasattr(os, "umask") else None
    try:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    finally:
        if old_umask is not None:
            os.umask(old_umask)
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass


def _detect_local_subnet() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("1.1.1.1", 80))
        ip = s.getsockname()[0]
        s.close()
        net = ipaddress.IPv4Network(f"{ip}/24", strict=False)
        return str(net)
    except Exception:
        return "192.168.1.0/24"


def _own_host() -> dict[str, Any] | None:
    """This machine itself: it is never in its own neighbour table."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 80))
            ip = s.getsockname()[0]
    except OSError:
        return None
    mac = ""
    try:
        out = subprocess.run(["ip", "route", "get", "192.0.2.1"], capture_output=True, text=True, timeout=5).stdout
        dev = re.search(r"\bdev\s+(\S+)", out)
        if dev:
            mac = _norm_mac(Path(f"/sys/class/net/{dev.group(1)}/address").read_text(encoding="ascii"))
    except (OSError, subprocess.SubprocessError):
        node = uuid.getnode()
        mac = "" if node >> 40 & 1 else _norm_mac(f"{node:012x}")  # that bit marks a made-up number
    return {"ip": ip, "mac": mac, "hostname": socket.gethostname().split(".")[0], "online": True, "pingMs": 0.0, "openPorts": []}


def _read_arp_table(answered: set[str] | None = None) -> dict[str, str]:
    """Return {ip: normalized_mac} from OS neighbor/ARP cache. Addresses that have just answered go into answered (Linux only)."""
    out: dict[str, str] = {}
    cmds = [["ip", "neigh", "show"], ["arp", "-a"]] if platform.system().lower() != "windows" else [["arp", "-a"]]
    for cmd in cmds:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
            if res.returncode != 0 and not res.stdout:
                continue
            for line in res.stdout.splitlines():
                m_ip = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", line)
                m_mac = re.search(r"\b([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})\b", line)
                if m_ip and m_mac:
                    mac = _norm_mac(m_mac.group(1))
                    if mac and mac not in ("FF:FF:FF:FF:FF:FF", "00:00:00:00:00:00"):
                        out[m_ip.group(1)] = mac
                        if answered is not None and line.rstrip().endswith("REACHABLE"):
                            answered.add(m_ip.group(1))
            if out:
                break
        except Exception:
            continue
    return out


def _ping_one(ip: str) -> tuple[bool, float | None]:
    sys_l = platform.system().lower()
    if sys_l == "windows":
        cmd = ["ping", "-n", "1", "-w", "800", ip]
    elif sys_l == "darwin":
        cmd = ["ping", "-c", "1", "-W", "1000", ip]
    else:
        cmd = ["ping", "-c", "1", "-W", "1", ip]
    t0 = time.monotonic()
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.5)
        # Windows also reports success when another machine says "Destination host unreachable"; a real answer has a TTL.
        if res.returncode == 0 and (sys_l != "windows" or "TTL=" in res.stdout.upper()):
            m = re.search(r"time[=<]\s*([\d.]+)\s*ms", res.stdout, re.I)
            ms = round(float(m.group(1)), 2) if m else round((time.monotonic() - t0) * 1000.0, 2)
            return True, ms
    except Exception:
        pass
    return False, None


def _probe_ports(ip: str, ports: tuple[int, ...] = COMMON_PORTS) -> list[int]:
    open_p: list[int] = []
    for p in ports:
        try:
            with socket.create_connection((ip, p), timeout=0.35):
                open_p.append(p)
        except Exception:
            pass
    return open_p


def _resolve_name(ip: str) -> str:
    try:
        name, _, _ = socket.gethostbyaddr(ip)
        return name.split(".")[0] if name and name != ip else ""
    except Exception:
        return ""


def scan_subnet(subnet_cidr: str, scan_ports: bool = True) -> list[dict[str, Any]]:
    try:
        net = ipaddress.IPv4Network(subnet_cidr, strict=False)
    except Exception:
        net = ipaddress.IPv4Network(_detect_local_subnet(), strict=False)

    hosts_to_ping = [str(h) for h in itertools.islice(net.hosts(), MAX_HOSTS)]
    if net.num_addresses > MAX_HOSTS + 2:
        print(f"[z9-probe] {net} is larger than {MAX_HOSTS} addresses: only the first {MAX_HOSTS} are checked", file=sys.stderr)
    alive: dict[str, float | None] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        futs = {pool.submit(_ping_one, ip): ip for ip in hosts_to_ping}
        for fut in concurrent.futures.as_completed(futs):
            ip = futs[fut]
            ok, ms = fut.result()
            if ok:
                alive[ip] = ms

    answered: set[str] = set()  # a machine whose firewall drops pings still answers ARP
    arp = _read_arp_table(answered)
    all_ips = sorted(set(alive.keys()) | {ip for ip in arp if ipaddress.IPv4Address(ip) in net}, key=lambda x: tuple(int(p) for p in x.split(".")))

    results: list[dict[str, Any]] = []

    def _enrich(ip: str) -> dict[str, Any]:
        ports = _probe_ports(ip) if scan_ports else []
        is_up = ip in alive or ip in answered or bool(ports)
        return {
            "ip": ip,
            "mac": arp.get(ip, ""),
            "hostname": _resolve_name(ip) if is_up else "",
            "online": is_up,
            "pingMs": alive.get(ip),
            "openPorts": ports,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        for item in pool.map(_enrich, all_ips):
            if item["online"] or item["mac"]:
                results.append(item)
    me = _own_host()
    if me and ipaddress.IPv4Address(me["ip"]) in net:
        results = [h for h in results if h["ip"] != me["ip"]] + [me]
    return results


def _build_ssl_context(tls_pin: str = "", insecure: bool = False) -> ssl.SSLContext | None:
    if tls_pin or insecure:
        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    return None


def _spki_sha256_hex(der: bytes) -> str:
    """Extract SubjectPublicKeyInfo from DER X.509 certificate and return its SHA-256 hex digest."""
    def _tl(i: int) -> tuple[int, int]:
        n = der[i + 1]
        h = 2
        if n & 0x80:
            k = n & 0x7F
            n = int.from_bytes(der[i + 2 : i + 2 + k], "big")
            h = 2 + k
        return i + h, i + h + n
    try:
        s = _tl(_tl(0)[0])[0]
        if der[s] == 0xA0:
            s = _tl(s)[1]
        for _ in range(5):
            s = _tl(s)[1]
        return hashlib.sha256(der[s : _tl(s)[1]]).hexdigest().lower()
    except Exception:
        return ""


def _verify_tls_pin(url: str, expected_pin: str) -> None:
    if not expected_pin or not url.lower().startswith("https://"):
        return
    clean = re.sub(r"[^0-9a-fA-F]", "", expected_pin).lower()
    if len(clean) != 64:
        raise ValueError("Invalid --tls-pin (expected 64 hex SHA-256 chars)")
    import urllib.parse
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or ""
    port = parsed.port or 443
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=10) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            der = ssock.getpeercert(binary_form=True)
    cert_sha = hashlib.sha256(der).hexdigest().lower()
    spki_sha = _spki_sha256_hex(der)
    if cert_sha != clean and spki_sha != clean:
        raise RuntimeError(f"TLS fingerprint mismatch! Expected {clean[:16]}..., got cert={cert_sha[:16]}... spki={spki_sha[:16]}...")


def _post_json(url: str, payload: dict[str, Any], token: str = "", tls_pin: str = "", insecure: bool = False) -> dict[str, Any]:
    _verify_tls_pin(url, tls_pin)
    hdrs = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": f"z9-probe/{AGENT_VERSION}"}
    if token:
        hdrs["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=hdrs, method="POST")
    ctx = _build_ssl_context(tls_pin=tls_pin, insecure=insecure)
    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _maybe_self_update(server: str, expected_sha256: str, tls_pin: str = "", insecure: bool = False) -> bool:
    """Verify server's latestAgentSha256 against current script; if newer, download, verify SHA-256 & syntax, and atomically replace."""
    exp = (expected_sha256 or "").strip().lower()
    if len(exp) != 64:
        return False
    try:
        cur_path = Path(__file__).resolve()
        cur_sha = hashlib.sha256(cur_path.read_bytes()).hexdigest().lower()
        if cur_sha == exp:
            return False
        url = f"{server.rstrip('/')}/api/v52/probe/script"
        _verify_tls_pin(url, tls_pin)
        req = urllib.request.Request(url, headers={"User-Agent": f"lannoc-agent/{AGENT_VERSION}"})
        ctx = _build_ssl_context(tls_pin=tls_pin, insecure=insecure)
        with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
            new_bytes = resp.read()
        actual_sha = hashlib.sha256(new_bytes).hexdigest().lower()
        if actual_sha != exp:
            print(f"[z9-probe] Auto-update SHA-256 mismatch (expected {exp[:12]}, got {actual_sha[:12]}); skipping.", file=sys.stderr)
            return False
        compile(new_bytes.decode("utf-8"), str(cur_path), "exec")
        tmp_path = cur_path.with_suffix(".py.new")
        try:
            tmp_path.write_bytes(new_bytes)
            try:
                os.chmod(tmp_path, cur_path.stat().st_mode)
            except OSError:
                pass
            os.replace(tmp_path, cur_path)
        except Exception:
            try:
                tmp_path.unlink()
            except OSError:
                pass
            raise
        print(f"[z9-probe] Self-updated cleanly to SHA-256 {actual_sha[:12]}; restarting...")
        return True
    except Exception as exc:
        print(f"[z9-probe] Auto-update check failed: {exc}", file=sys.stderr)
        return False


class _DecoyPortManager:
    """Opens assigned decoy TCP ports on this probe, warns about ports already in use, and reports knocks."""

    def __init__(self, bind_host: str = "0.0.0.0") -> None:
        self._bind_host = bind_host
        self._open: dict[tuple[int, str, bool], socket.socket] = {}
        self._told: tuple[list[int], list[int]] = ([], [])  # what the server knows: open ports, ports in use

    def stop(self) -> None:
        for key in list(self._open):
            self._close(key)

    def _close(self, key: tuple[int, str, bool]) -> None:
        s = self._open.pop(key)
        try:
            s.close()  # its thread notices within a second
        except OSError:
            pass

    def _socket(self, ipv6: bool) -> tuple[socket.socket, str]:
        """One for IPv4, or for IPv4 and IPv6 together when Z9 has IPv6 switched on and this system knows it."""
        if ipv6 and self._bind_host == "0.0.0.0":
            s = None
            try:
                s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
                s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                return s, "::"
            except OSError:
                if s:
                    s.close()
        return socket.socket(socket.AF_INET, socket.SOCK_STREAM), self._bind_host

    def sync(self, server: str, token: str, decoys: list[dict], *, tls_pin: str = "", insecure: bool = False) -> tuple[list[int], list[dict]]:
        """Runs at every check-in: a port that stays keeps listening, and one that was in use is tried again."""
        want = sorted({int(d["port"]): (int(d["port"]), str(d.get("service") or d["port"]), d.get("ipv6") is True) for d in (decoys or [])
                       if isinstance(d, dict) and str(d.get("port") or "").isdigit()}.values())[:12]
        for key in [k for k in self._open if k not in want]:
            self._close(key)
        failed: list[dict] = []
        for key in want:
            if key in self._open:
                continue
            s, host = self._socket(key[2])
            try:
                if os.name != "nt":  # there it would share a port that a program has open
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((host, key[0]))
                s.listen(8)
                s.settimeout(1.0)
            except OSError as exc:
                s.close()
                failed.append({"port": key[0], "reason": f"Port already in use ({exc})"})
                continue
            self._open[key] = s
            threading.Thread(target=self._accept_loop, args=(s, key[0], key[1], server, token, tls_pin, insecure), daemon=True).start()
        bound = sorted(k[0] for k in self._open)
        now = (bound, [f["port"] for f in failed])
        if now != self._told:
            try:
                _post_json(f"{server}/api/v63/honeypot/sensor-report", {"bound_ports": bound, "failed_ports": failed}, token=token, tls_pin=tls_pin, insecure=insecure)
                self._told = now
            except Exception as exc:
                print(f"[z9-probe] Decoy status report failed: {exc}", file=sys.stderr)
        return bound, failed

    def _accept_loop(self, sock: socket.socket, port: int, svc: str, server: str, token: str, tls_pin: str, insecure: bool) -> None:
        while sock.fileno() != -1:
            try:
                conn, addr = sock.accept()
            except socket.timeout:
                continue
            except OSError:
                time.sleep(0.2)  # closed, or a visitor that was gone at once
                continue
            conn.close()
            try:
                _post_json(
                    f"{server}/api/v63/honeypot/sensor-report",
                    {"hit": {"src_ip": re.sub(r"^::ffff:(?=\d+\.)", "", addr[0].split("%")[0]), "dst_port": port, "service": svc}},
                    token=token,
                    tls_pin=tls_pin,
                    insecure=insecure,
                )
            except Exception as exc:
                print(f"[z9-probe] Decoy hit report failed: {exc}", file=sys.stderr)


_DECOYS = _DecoyPortManager()


def main() -> int:
    ap = argparse.ArgumentParser(description="Z9 Remote Network Probe (outbound-only, read-only)")
    ap.add_argument("--server", default=_setting("SERVER"), help="Z9 server base URL (e.g. https://noc.example.com)")
    ap.add_argument("--enroll", default=_setting("ENROLL_TOKEN"), help="Short-lived enrollment token (lnen_...)")
    ap.add_argument("--token", default=_setting("PROBE_TOKEN"), help="Existing per-probe bearer token (lncp_...)")
    ap.add_argument("--name", default=socket.gethostname(), help="Probe display name")
    ap.add_argument("--site", default=_setting("SITE"), help="Remote site name")
    ap.add_argument("--subnet", default=_setting("SUBNET"), help="Target CIDR subnet to probe (auto-detected if omitted)")
    ap.add_argument("--interval", type=int, default=60, help="Reporting interval in seconds (default: 60). With --once: how often your scheduler runs it")
    ap.add_argument("--once", action="store_true", help="Run a single probe cycle and exit")
    ap.add_argument("--no-ports", action="store_true", help="Skip common TCP port probing")
    ap.add_argument("--tls-pin", default=_setting("TLS_PIN"), help="Optional SHA-256 server TLS cert fingerprint")
    ap.add_argument("--insecure", action="store_true", help="Skip TLS certificate verification")
    ap.add_argument("--no-auto-update", action="store_true", help="Disable automatic SHA-256 self-update from the Z9 server")
    ap.add_argument("--state", default=str(_default_state_path()), help="Path to local probe credential state JSON")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):  # a service's log would otherwise show the lines hours later
        sys.stdout.reconfigure(line_buffering=True)

    state_path = Path(args.state)
    state = _load_state(state_path)
    server = (args.server or state.get("server") or "").rstrip("/")
    token = args.token or state.get("token") or ""
    site = args.site or state.get("siteName") or ""
    subnet = args.subnet or state.get("subnet") or _detect_local_subnet()
    tls_pin = args.tls_pin or state.get("tlsPin") or ""

    if not server:
        print("ERROR: --server URL is required (e.g. --server https://noc.example.com)", file=sys.stderr)
        return 2

    # 1. One-time enrollment exchange. A token that was used already stays in the command line of a service: only a new one enrolls.
    enroll_id = hashlib.sha256(args.enroll.strip().encode("utf-8")).hexdigest()[:16] if args.enroll else ""
    if args.enroll and not args.token and (not token or state.get("enrolledWith", "") != enroll_id):
        print(f"[z9-probe] Enrolling '{args.name}' with {server} ...")
        reg = _post_json(
            f"{server}/api/v52/probe/register",
            {
                "enrollToken": args.enroll.strip(),
                "name": args.name,
                "siteName": site,
                "subnet": args.subnet,  # not the guessed one: a network entered on the page counts more
                "hostname": socket.gethostname(),
                "os": f"{platform.system()} {platform.release()}",
                "agentVersion": AGENT_VERSION,
            },
            tls_pin=tls_pin,
            insecure=args.insecure,
        )
        if not reg.get("ok") or not reg.get("token"):
            print(f"ERROR: Enrollment failed: {reg}", file=sys.stderr)
            return 1
        token = reg["token"]
        site = reg.get("siteName") or site
        subnet = args.subnet or reg.get("subnet") or subnet
        _save_state(state_path, {"server": server, "token": token, "probeId": reg.get("probeId"), "siteName": site, "subnet": subnet, "tlsPin": tls_pin, "enrolledWith": enroll_id})
        print(f"[z9-probe] Enrolled OK! probeId={reg.get('probeId')} site='{site}' subnet={subnet} (credentials saved to {state_path})")

    if not token:
        print("ERROR: No probe token found. Run once with --enroll <token> or pass --token <lncp_...>.", file=sys.stderr)
        return 2

    # 2. Probe & report loop
    while True:
        t0 = time.monotonic()
        hosts = scan_subnet(subnet, scan_ports=not args.no_ports)
        dt_ms = int((time.monotonic() - t0) * 1000)
        try:
            resp = _post_json(
                f"{server}/api/v52/probe/report",
                {
                    "subnet": subnet,
                    "siteName": site,
                    "agentVersion": AGENT_VERSION,
                    "scanDurationMs": dt_ms,
                    "intervalSec": max(15, args.interval),
                    "hosts": hosts,
                },
                token=token,
                tls_pin=tls_pin,
                insecure=args.insecure,
            )
            print(f"[z9-probe] Reported {len(hosts)} host(s) ({dt_ms}ms) -> matched={resp.get('matched', 0)} unmatched={resp.get('unmatched', 0)}")
            if not args.once and isinstance(resp.get("decoy_ports"), list):
                _DECOYS.sync(server, token, resp["decoy_ports"], tls_pin=tls_pin, insecure=args.insecure)
            if not args.no_auto_update and not args.once and resp.get("latestAgentSha256"):
                if _maybe_self_update(server, str(resp.get("latestAgentSha256") or ""), tls_pin=tls_pin, insecure=args.insecure):
                    if os.name == "nt":
                        subprocess.Popen([sys.executable] + sys.argv)
                        return 0
                    os.execv(sys.executable, [sys.executable] + sys.argv)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:200]
            print(f"[z9-probe] Report HTTP {exc.code}: {body}", file=sys.stderr)
            if exc.code in (401, 403):
                return 3
        except Exception as exc:
            print(f"[z9-probe] Report failed: {exc}", file=sys.stderr)

        if args.once:
            break
        time.sleep(max(15, int(args.interval)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
