#!/usr/bin/env python3
"""LAN NOC RMM agent, Python edition.

For Linux devices the native agent has no build for (MIPS, PowerPC, RISC-V, very old distros, routers
with Python). Standard library only, Python 3.6+. It speaks the same protocol as the native agent:

  enroll  POST /api/v56/rmm-agent/register        (single-use enrollment token)
  run     POST /api/v56/rmm-agent/telemetry       (Bearer agent token, every poll interval)
          POST /api/v56/rmm-agent/command-result  (results of signed commands)

Commands, updates and uninstall requests are only acted on when their HMAC-SHA256 signature (key from
enrollment), agent id, 60 s lifetime and single-use nonce all check out. Remote commands also need
--allow-remote-exec at enrollment. With --pin-sha256 the server certificate must match that SHA-256
fingerprint (for self-signed servers); without it the certificate is verified normally.
"""
import argparse
import hashlib
import hmac
import http.client
import json
import os
import platform
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

# Kept equal to the server's APP_VERSION (tests/test_lannoc_core.py checks it).
AGENT_VERSION = "5.11.0-py"
MAX_TTL_SEC = 60
DEFAULT_CONFIG = "/etc/lannoc-rmm/config.json"


def log(msg):
    sys.stderr.write("[lannoc-agent-py] %s\n" % msg)
    sys.stderr.flush()


# --------------------------------------------------------------------------- HTTP

def _pin_ok(d,p):
    # pin = SHA-256 of the whole certificate, or of its public key (SubjectPublicKeyInfo: survives LAN NOC renewing a self-signed certificate)
    def tl(i):
        n=d[i+1]; h=2
        if n&128: k=n&127; n=int.from_bytes(d[i+2:i+2+k],'big'); h=2+k
        return i+h, i+h+n
    if hashlib.sha256(d).hexdigest()==p: return True
    try:
        s=tl(tl(0)[0])[0]
        if d[s]==160: s=tl(s)[1]
        for _ in range(5): s=tl(s)[1]
        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest()==p
    except Exception:
        return False


class Client(object):
    def __init__(self, server, pin_sha256="", token=""):
        self.server = server.rstrip("/")
        self.pin = (pin_sha256 or "").replace(":", "").strip().lower()
        self.token = token

    def _conn(self, url, timeout):
        u = urllib.parse.urlsplit(url)
        if u.scheme == "https":
            if self.pin:
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT) if hasattr(ssl, "PROTOCOL_TLS_CLIENT") else ssl.SSLContext(ssl.PROTOCOL_SSLv23)
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            else:
                ctx = ssl.create_default_context()
            conn = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=timeout, context=ctx)
        else:
            conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        return conn, path

    def request(self, method, url, body=None, timeout=30):
        if not url.startswith(("http://", "https://")):
            url = self.server + "/" + url.lstrip("/")
        conn, path = self._conn(url, timeout)
        headers = {"User-Agent": "LAN-NOC-Python-Agent/" + AGENT_VERSION, "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            conn.connect()
            if self.pin and isinstance(conn, http.client.HTTPSConnection):
                der = conn.sock.getpeercert(binary_form=True) or b""
                if not _pin_ok(der, self.pin):
                    raise IOError("server certificate does not match the pinned SHA-256 fingerprint")
            conn.request(method, path, body=data, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            return resp.status, raw
        finally:
            conn.close()

    def post_json(self, path, body, timeout=30):
        status, raw = self.request("POST", path, body, timeout)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise IOError("HTTP %s: not a LAN NOC response" % status)


# --------------------------------------------------------------------------- telemetry

def _read(path, default=""):
    try:
        with open(path, "r") as f:
            return f.read()
    except (IOError, OSError):
        return default


def _cpu_times():
    parts = _read("/proc/stat").split("\n", 1)[0].split()[1:]
    vals = [int(p) for p in parts if p.isdigit()]
    if len(vals) < 4:
        return 0, 0
    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
    return idle, sum(vals)


def _os_version():
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return "%s %s" % (platform.system(), platform.release())


def _serial():
    for p in ("/sys/firmware/devicetree/base/serial-number", "/sys/class/dmi/id/product_serial"):
        s = _read(p).strip().strip("\x00")
        if s:
            return s[:80]
    for line in _read("/proc/cpuinfo").splitlines():
        if line.lower().startswith("serial"):
            return line.split(":", 1)[1].strip()[:80]
    return ""


def _reboot_pending():
    """(True/False/None, reasons): Debian/Ubuntu's /var/run/reboot-required, or `needs-restarting -r` (exit 1)."""
    if os.path.exists("/var/run/reboot-required"):
        try:
            with open("/var/run/reboot-required.pkgs", encoding="utf-8", errors="replace") as f:
                pk = [x.strip() for x in f if x.strip()][:5]
        except OSError:
            pk = []
        return True, pk or ["Package updates"]
    try:
        r = subprocess.run(["needs-restarting", "-r"], capture_output=True, timeout=30)
        return (True, ["Package updates"]) if r.returncode == 1 else ((False, []) if r.returncode == 0 else (None, []))
    except (OSError, subprocess.SubprocessError):
        return (False, []) if os.path.isdir("/var/lib/dpkg") else (None, [])

def _disks():
    out, seen = [], set()
    skip = {"tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "cgroup", "cgroup2", "devpts",
            "mqueue", "debugfs", "tracefs", "securityfs", "pstore", "bpf", "autofs", "configfs", "fusectl",
            "binfmt_misc", "hugetlbfs", "rpc_pipefs", "nsfs", "ramfs", "efivarfs", "iso9660", "udf"}
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) < 3 or p[2] in skip or p[1] in seen:
            continue
        mount = p[1].replace("\\040", " ")
        try:
            st = os.statvfs(mount)
        except OSError:
            continue
        total = st.f_blocks * st.f_frsize
        if total <= 0:
            continue
        avail = st.f_bavail * st.f_frsize
        seen.add(p[1])
        out.append({"mount": mount, "total_gb": round(total / 1073741824.0, 1),
                    "used_pct": round((total - avail) * 100.0 / total, 1)})
        if len(out) >= 16:
            break
    return out


def _users():
    try:
        out = subprocess.check_output(["who"], stderr=subprocess.DEVNULL, timeout=5).decode("utf-8", "replace")
    except Exception:
        return []
    names = []
    for line in out.splitlines():
        n = line.split()[0] if line.split() else ""
        if n and n not in names:
            names.append(n)
    return names[:12]


def _primary_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # no packet is sent; picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def collect_telemetry(prev_cpu=None):
    idle, total = _cpu_times()
    cpu_pct = 0.0
    if prev_cpu and total > prev_cpu[1]:
        cpu_pct = round(100.0 * (1 - (idle - prev_cpu[0]) / float(total - prev_cpu[1])), 1)
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        if v.strip().split():
            mem[k] = int(v.strip().split()[0])
    mt = mem.get("MemTotal", 0)
    ma = mem.get("MemAvailable", mem.get("MemFree", 0) + mem.get("Cached", 0) + mem.get("Buffers", 0))
    try:
        load1 = round(os.getloadavg()[0], 2)
    except OSError:
        load1 = 0.0
    try:
        uptime = int(float(_read("/proc/uptime", "0").split()[0]))
    except (ValueError, IndexError):
        uptime = 0
    rep = {
        "hostname": socket.gethostname(),
        "os": "linux" if sys.platform.startswith("linux") else sys.platform,
        "os_version": _os_version(),
        "arch": platform.machine().lower(),
        "agent_version": AGENT_VERSION,
        "cpu_pct": max(0.0, min(100.0, cpu_pct)),
        "mem_pct": round((mt - ma) * 100.0 / mt, 1) if mt else 0.0,
        "mem_used_mb": (mt - ma) // 1024,
        "mem_total_mb": mt // 1024,
        "load_1m": load1,
        "uptime_sec": uptime,
        "disks": _disks(),
        "services": [],
        "containers": [],
        "logged_in_users": _users(),
        "critical_events": [],
        "serial_number": _serial(),
        "ip": _primary_ip(),
    }
    rep["reboot_pending"], rep["reboot_reasons"] = _reboot_pending()
    return rep, (idle, total)


# --------------------------------------------------------------------------- signed directives

class ReplayGuard(object):
    def __init__(self):
        self.seen = {}

    def verify(self, key, agent_id, env, kind):
        now = int(time.time())
        self.seen = dict((n, e) for n, e in self.seen.items() if e >= now)
        p = env.get("payload") or {}
        if p.get("agent_id") != agent_id:
            raise ValueError("%s agent_id mismatch" % kind)
        if kind == "uninstall" and p.get("action") != "uninstall":
            raise ValueError("uninstall action mismatch")
        exp, iss = int(p.get("expires_at") or 0), int(p.get("issued_at") or 0)
        if exp < now or exp - iss > MAX_TTL_SEC + 5:
            raise ValueError("%s expired or TTL invalid" % kind)
        nonce = str(p.get("nonce") or "")
        if not nonce or nonce in self.seen:
            raise ValueError("duplicate %s nonce rejected" % kind)
        # Same canonical form as the server: sorted keys, no spaces, raw UTF-8.
        canon = json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        want = hmac.new(key.encode("utf-8"), canon, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, str(env.get("signature") or "")):
            raise ValueError("invalid %s signature" % kind)
        self.seen[nonce] = exp + 10
        return p


def run_script(shell, script, timeout):
    start = time.time()
    sh = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
    if shell not in ("bash", "sh", ""):
        return -1, "", "Shell '%s' is not available on this agent" % shell, 0
    try:
        p = subprocess.run([sh, "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=max(5, min(int(timeout or 300), 4 * 3600)))
        code, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        code, out, err = -1, e.stdout or b"", (e.stderr or b"") + b"\nTimed out"
    except OSError as e:
        code, out, err = -1, b"", ("Execution failed: %s" % e).encode()
    ms = int((time.time() - start) * 1000)
    return code, out.decode("utf-8", "replace")[-200000:], err.decode("utf-8", "replace")[-50000:], ms


def self_update(client, url, sha256):
    me = os.path.realpath(__file__)
    with open(me, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() == sha256.lower():
            return False
    status, data = client.request("GET", url, timeout=120)
    if status != 200:
        raise IOError("download failed: HTTP %s" % status)
    if hashlib.sha256(data).hexdigest() != sha256.lower():
        raise IOError("SHA-256 mismatch")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(me), prefix=".lannoc-agent-")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, 0o755)
    os.rename(tmp, me)
    return True


UNINSTALL_SH = (
    "sleep 2; "
    "systemctl disable --now lannoc-rmm.service 2>/dev/null; rm -f /etc/systemd/system/lannoc-rmm.service; "
    "systemctl daemon-reload 2>/dev/null; "
    "[ -x /etc/init.d/lannoc-rmm ] && { /etc/init.d/lannoc-rmm disable; /etc/init.d/lannoc-rmm stop; rm -f /etc/init.d/lannoc-rmm; }; "
    "(crontab -l 2>/dev/null | grep -v lannoc-agent.py) | crontab - 2>/dev/null; "
    "pkill -f lannoc-agent.py 2>/dev/null; "
    "rm -f /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py; rm -rf /etc/lannoc-rmm"
)


# --------------------------------------------------------------------------- commands

def cmd_enroll(a):
    server = a.server.rstrip("/")
    c = Client(server, a.pin_sha256)
    rep, _ = collect_telemetry()
    body = {"enroll_token": a.token, "hostname": rep["hostname"], "os": rep["os"], "os_version": rep["os_version"],
            "arch": rep["arch"], "agent_version": AGENT_VERSION, "allow_remote_exec": bool(a.allow_remote_exec),
            "ip": rep["ip"], "serial": rep["serial_number"]}
    resp = c.post_json("/api/v56/rmm-agent/register", body)
    if not resp.get("ok"):
        log("Enrollment failed: %s" % resp.get("error", "unknown error"))
        return 1
    cfg = {"server": server, "agent_id": resp["agent_id"], "agent_token": resp["agent_token"],
           "signing_key": resp["signing_key"], "pin_sha256": a.pin_sha256 or "",
           "allow_remote_exec": bool(a.allow_remote_exec), "poll_interval_sec": int(resp.get("poll_interval_sec") or 30)}
    d = os.path.dirname(a.config)
    if d and not os.path.isdir(d):
        os.makedirs(d, 0o700)
    old = os.umask(0o077)
    try:
        with open(a.config, "w") as f:
            json.dump(cfg, f, indent=2)
    finally:
        os.umask(old)
    print("Enrolled successfully as %s (remote_exec=%s)" % (cfg["agent_id"], cfg["allow_remote_exec"]))
    return 0


def cmd_run(a):
    with open(a.config) as f:
        cfg = json.load(f)
    c = Client(cfg["server"], cfg.get("pin_sha256", ""), cfg["agent_token"])
    guard = ReplayGuard()
    prev = _cpu_times()
    interval = max(10, int(cfg.get("poll_interval_sec") or 30))
    log("v%s running against %s as %s" % (AGENT_VERSION, cfg["server"], cfg["agent_id"]))
    threading.Thread(target=_wake_listener, args=(Client(cfg["server"], cfg.get("pin_sha256", ""), cfg["agent_token"]),), daemon=True).start()
    while True:
        try:
            rep, prev = collect_telemetry(prev)
            rep["local_remote_exec"] = bool(cfg.get("allow_remote_exec"))
            resp = c.post_json("/api/v56/rmm-agent/telemetry", rep)
            if resp.get("ok"):
                handle_directives(c, cfg, guard, resp, a.config)
            else:
                log("Server: %s" % resp.get("error", "rejected telemetry"))
        except Exception as e:  # keep running through network errors and server restarts
            log("Telemetry failed: %s" % e)
        if _WAKE.wait(interval):
            _WAKE.clear()


def handle_directives(c, cfg, guard, resp, config_path):
    key, aid = cfg["signing_key"], cfg["agent_id"]
    if resp.get("uninstall"):
        try:
            guard.verify(key, aid, resp["uninstall"], "uninstall")
            log("Verified signed uninstall request; removing agent.")
            subprocess.Popen(["/bin/sh", "-c", UNINSTALL_SH], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            sys.exit(0)
        except ValueError as e:
            log("Uninstall rejected: %s" % e)
    if resp.get("update") and _RUNNING:
        log("Update postponed: a command is still running.")
    elif resp.get("update"):
        try:
            p = guard.verify(key, aid, resp["update"], "update")
            if self_update(c, p["download_url"], p["sha256"]):
                log("Updated to v%s; restarting." % p.get("version"))
                os.execv(sys.executable, [sys.executable, os.path.realpath(__file__), "run", "--config", config_path])
            else:
                log("Already running the v%s build." % p.get("version"))
        except Exception as e:
            log("Update failed: %s" % e)
    if not cfg.get("allow_remote_exec"):
        return
    for env in resp.get("commands") or []:
        p = env.get("payload") or {}
        try:
            guard.verify(key, aid, env, "command")
        except ValueError as e:
            report_result(c, p.get("cmd_id", ""), -2, "", "Zero-Trust verification rejected: %s" % e, 0)
            continue
        # Run on a worker thread so telemetry keeps flowing (and the device stays online) during long jobs.
        _RUNNING.add(p.get("cmd_id", ""))
        threading.Thread(target=_run_and_report, args=(c, p), daemon=True).start()


_RUNNING = set()
_WAKE = threading.Event()


def _wake_listener(c):
    """Long-poll the server so queued work starts at once instead of at the next check-in."""
    while True:
        started = time.time()
        try:
            status, raw = c.request("POST", "/api/v56/rmm-agent/wake", {}, timeout=40)
        except Exception:
            time.sleep(15)
            continue
        if status == 404:  # server older than 5.10.8
            time.sleep(600)
            continue
        try:
            wake = status == 200 and bool(json.loads(raw.decode("utf-8") or "{}").get("wake"))
        except ValueError:
            wake = False
        if wake:
            _WAKE.set()
            time.sleep(2)
        elif time.time() - started < 2:
            time.sleep(5 if status == 200 else 15)


def _run_and_report(c, p):
    try:
        code, out, err, ms = run_script(p.get("shell", "bash"), p.get("script", ""), p.get("timeout_sec"))
        report_result(c, p.get("cmd_id", ""), code, out, err, ms)
    finally:
        _RUNNING.discard(p.get("cmd_id", ""))


def report_result(c, cmd_id, code, out, err, ms):
    for attempt in range(5):
        try:
            c.post_json("/api/v56/rmm-agent/command-result",
                        {"cmd_id": cmd_id, "exit_code": code, "stdout": out, "stderr": err, "duration_ms": ms})
            return
        except Exception as e:
            log("Could not report command result: %s" % e)
            time.sleep(5 * (attempt + 1))


def main():
    ap = argparse.ArgumentParser(description="LAN NOC RMM agent (Python edition)")
    ap.add_argument("--version", action="version", version="lannoc-agent-py " + AGENT_VERSION)
    sub = ap.add_subparsers(dest="cmd")
    e = sub.add_parser("enroll", help="Register with a LAN NOC server using a single-use enrollment token")
    e.add_argument("--server", required=True)
    e.add_argument("--token", required=True)
    e.add_argument("--config", default=DEFAULT_CONFIG)
    e.add_argument("--pin-sha256", default="")
    e.add_argument("--allow-remote-exec", action="store_true")
    r = sub.add_parser("run", help="Send telemetry and handle signed commands")
    r.add_argument("--config", default=DEFAULT_CONFIG)
    a = ap.parse_args()
    if a.cmd == "enroll":
        return cmd_enroll(a)
    if a.cmd == "run":
        return cmd_run(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
