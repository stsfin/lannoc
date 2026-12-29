#!/usr/bin/env python3
"""Z9 Control Center RMM agent, Python edition.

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

# Kept equal to the server's APP_VERSION (tests/test_z9_core.py checks it).
AGENT_VERSION = "5.42.0-py"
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


_HW_PLACEHOLDERS = {
    "to be filled by o.e.m.", "default string", "system manufacturer",
    "system product name", "system version", "not specified", "not applicable",
    "none", "n/a", "invalid", "00000000", "0", "o.e.m.",
}
_HW_CACHE = None


def _clean_hw(raw):
    s = str(raw or "").strip().strip("\x00").strip()
    return "" if (not s or s.lower() in _HW_PLACEHOLDERS) else s[:120]


def _classify_form_factor(manufacturer, model, chassis_types, has_battery):
    combo = ("%s %s" % (manufacturer, model)).lower()
    if any(k in combo for k in ("vmware", "virtualbox", "qemu", "kvm", "bochs", "xen", "parallels",
                                "virtual machine", "openstack", "google compute", "amazon ec2", "hvm domu", "proxmox")):
        return "VM"
    for ct in chassis_types:
        if ct in (8, 9, 10, 11, 12, 14, 18, 21, 30, 31, 32):
            return "Laptop"
        if ct in (17, 23, 28, 29):
            return "Server"
        if ct in (3, 4, 5, 6, 7, 13, 15, 16, 24, 34, 35, 36):
            return "Desktop"
    if any(k in combo for k in ("raspberry pi", "orange pi", "rock pi", "jetson")):
        return "Single-Board"
    if has_battery or any(k in combo for k in ("thinkpad", "latitude", "elitebook", "probook", "zbook",
                                                "zenbook", "ideapad", "yoga", "laptop", "notebook")):
        return "Laptop"
    if any(k in combo for k in ("poweredge", "proliant", "thinksystem", "thinkserver", "primergy", "rack", "server")):
        return "Server"
    if any(k in combo for k in ("optiplex", "thinkcentre", "prodesk", "elitedesk", "nuc")):
        return "Desktop"
    return ""


def _hardware_info():
    global _HW_CACHE
    if _HW_CACHE is not None:
        return _HW_CACHE
    serial = ""
    for p in ("/sys/firmware/devicetree/base/serial-number", "/sys/class/dmi/id/product_serial"):
        s = _clean_hw(_read(p))
        if s:
            serial = s[:80]
            break
    if not serial:
        for line in _read("/proc/cpuinfo").splitlines():
            if line.lower().startswith("serial"):
                serial = _clean_hw(line.split(":", 1)[1])[:80]
                break
    manufacturer = ""
    for p in ("/sys/class/dmi/id/sys_vendor", "/sys/class/dmi/id/board_vendor"):
        m = _clean_hw(_read(p))
        if m:
            manufacturer = m
            break
    model = ""
    for p in ("/sys/class/dmi/id/product_name", "/sys/class/dmi/id/board_name", "/proc/device-tree/model"):
        m = _clean_hw(_read(p))
        if m:
            model = m
            break
    if not manufacturer and "raspberry pi" in model.lower():
        manufacturer = "Raspberry Pi"
    chassis = []
    ct_raw = _read("/sys/class/dmi/id/chassis_type").strip()
    if ct_raw.isdigit():
        chassis.append(int(ct_raw))
    has_battery = False
    try:
        has_battery = any(n.startswith("BAT") for n in os.listdir("/sys/class/power_supply"))
    except OSError:
        pass
    form_factor = _classify_form_factor(manufacturer, model, chassis, has_battery)
    _HW_CACHE = {
        "serial_number": serial,
        "manufacturer": manufacturer,
        "model": model,
        "form_factor": form_factor,
    }
    return _HW_CACHE


def _package_managers():
    import shutil
    out = []
    if shutil.which("apt-get"):
        out.append("apt")
    if shutil.which("dnf"):
        out.append("dnf")
    elif shutil.which("yum"):
        out.append("yum")
    if shutil.which("zypper"):
        out.append("zypper")
    if shutil.which("apk"):
        out.append("apk")
    if shutil.which("pacman"):
        out.append("pacman")
    if shutil.which("flatpak"):
        out.append("flatpak")
    if shutil.which("snap"):
        out.append("snap")
    return out


def _serial():
    return _hardware_info()["serial_number"]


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
        r = subprocess.run(["needs-restarting", "-r"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        return (True, ["Package updates"]) if r.returncode == 1 else ((False, []) if r.returncode == 0 else (None, []))
    except (OSError, subprocess.SubprocessError):
        return (False, []) if os.path.isdir("/var/lib/dpkg") else (None, [])

# The endpoint's "Choose drives" setting, sent by the server with every heartbeat reply.
_DISK_CFG = {}


def _mount_key(m):
    m = str(m or "").strip()
    return m.rstrip("/") or "/"


def _measure(mount):
    try:
        st = os.statvfs(mount)
    except OSError:
        return None
    total = st.f_blocks * st.f_frsize
    if total <= 0:
        return None
    avail = st.f_bavail * st.f_frsize
    return {"mount": mount, "total_gb": round(total / 1073741824.0, 1),
            "used_pct": round((total - avail) * 100.0 / total, 1)}


def _disks():
    excl = {_mount_key(m) for m in (_DISK_CFG.get("exclude_mounts") or []) if str(m).strip()}
    out = [d for d in _auto_disks() if _mount_key(d["mount"]) not in excl]
    have = {_mount_key(d["mount"]) for d in out}
    for m in (_DISK_CFG.get("extra_mounts") or [])[:16]:
        k = _mount_key(m)
        if len(out) >= 16 or k in excl or k in have:
            continue
        d = _measure(k)
        if d:
            out.append(d)
            have.add(k)
    return out


def _auto_disks():
    out, seen = [], set()
    skip = {"tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "cgroup", "cgroup2", "devpts",
            "mqueue", "debugfs", "tracefs", "securityfs", "pstore", "bpf", "autofs", "configfs", "fusectl",
            "binfmt_misc", "hugetlbfs", "rpc_pipefs", "nsfs", "ramfs", "efivarfs", "iso9660", "udf"}
    for line in _read("/proc/mounts").splitlines():
        p = line.split()
        if len(p) < 3 or p[2] in skip or p[1] in seen:
            continue
        mount = p[1].replace("\\040", " ")
        d = _measure(mount)
        if not d:
            continue
        seen.add(p[1])
        out.append(d)
        if len(out) >= 16:
            break
    return out


def _users():
    signed = set()
    try:
        out = subprocess.check_output(["who"], stderr=subprocess.DEVNULL, timeout=5).decode("utf-8", "replace")
        for line in out.splitlines():
            n = line.split()[0] if line.split() else ""
            if n and n not in ("nobody", "daemon"):
                signed.add(n)
    except Exception:
        pass
    locked = set()
    for line in _read("/etc/shadow").splitlines():
        parts = line.split(":")
        if len(parts) >= 2 and (parts[1].startswith("!") or parts[1].startswith("*")):
            locked.add(parts[0])
    accounts, seen = [], set()
    for line in _read("/etc/passwd").splitlines():
        parts = line.split(":")
        if len(parts) < 7:
            continue
        name, shell = parts[0], parts[6]
        try:
            uid = int(parts[2])
        except ValueError:
            continue
        if name in ("nobody", "daemon") or name.endswith("$"):
            continue
        is_human = 1000 <= uid < 65000
        is_signed = name in signed
        if (is_human or is_signed) and name.lower() not in seen:
            seen.add(name.lower())
            nologin = shell.endswith(("/nologin", "/false", "/sync"))
            accounts.append({"name": name, "disabled": (not is_signed) and (nologin or name in locked), "signed_in": is_signed})
    for u in sorted(signed):
        if u.lower() not in seen:
            seen.add(u.lower())
            accounts.append({"name": u, "disabled": False, "signed_in": True})
    accounts.sort(key=lambda a: (not a["signed_in"], a["disabled"], a["name"].lower()))
    accounts = accounts[:24]
    return [a["name"] for a in accounts[:16]], accounts


_ioc_cache = (0.0, ([], []))


def _threat_iocs():
    """_collect_threat_iocs, at most every five minutes: it reads up to 25 files of 20 MB, and small devices run this."""
    global _ioc_cache
    if not _ioc_cache[0] or time.monotonic() - _ioc_cache[0] >= 300:
        _ioc_cache = (time.monotonic(), _collect_threat_iocs())
    return _ioc_cache[1]


def _collect_threat_iocs():
    """Lightweight Linux endpoint threat indicators: established public remote IPs and temp script/binary SHA-256 hashes."""
    conns, seen_c = [], set()
    for line in _read("/proc/net/tcp").splitlines()[1:]:
        cols = line.split()
        if len(cols) < 4 or cols[3] != "01":
            continue
        try:
            ip_hex, port_hex = cols[2].split(":", 1)
            raw = bytes.fromhex(ip_hex)[::-1]
            ip = ".".join(str(b) for b in raw)
            port = int(port_hex, 16)
            if raw[0] in (0, 10, 127) or (raw[0] == 172 and 16 <= raw[1] <= 31) or (raw[0] == 192 and raw[1] == 168) or raw[0] >= 224:
                continue
            if port > 0 and (ip, port) not in seen_c:
                seen_c.add((ip, port))
                conns.append({"ip": ip, "port": port})
                if len(conns) >= 64:
                    break
        except Exception:
            continue
    hashes = []
    for d in ("/tmp", "/var/tmp"):
        try:
            for name in os.listdir(d)[:100]:
                p = os.path.join(d, name)
                if not os.path.isfile(p) or os.path.islink(p):
                    continue
                if not name.lower().endswith((".sh", ".py", ".elf", ".bin", ".pl")):
                    continue
                st = os.stat(p)
                if st.st_size <= 0 or st.st_size > 20 * 1024 * 1024:
                    continue
                h = hashlib.sha256()
                with open(p, "rb") as fh:
                    for chunk in iter(lambda: fh.read(8192), b""):
                        h.update(chunk)
                hashes.append({"path": p[:180], "sha256": h.hexdigest()})
                if len(hashes) >= 25:
                    break
        except OSError:
            continue
    return conns, hashes


def _primary_ip():
    for family, target in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        try:
            s = socket.socket(family, socket.SOCK_DGRAM)
        except OSError:  # this computer has no IPv6
            continue
        try:
            s.connect((target, 9))  # no packet is sent; picks the outgoing interface
            return s.getsockname()[0]
        except OSError:
            continue
        finally:
            s.close()
    return ""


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
    user_names, user_accounts = _users()
    hw = _hardware_info()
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
        "logged_in_users": user_names,
        "user_accounts": user_accounts,
        "critical_events": [],
        "serial_number": hw["serial_number"],
        "manufacturer": hw["manufacturer"],
        "model": hw["model"],
        "form_factor": hw["form_factor"],
        "package_managers": _package_managers(),
        "ip": _primary_ip(),
    }
    rep["reboot_pending"], rep["reboot_reasons"] = _reboot_pending()
    conns, hashes = _threat_iocs()
    if conns:
        rep["open_connections"] = conns
    if hashes:
        rep["file_hashes"] = hashes
    rep["features"] = ["report-now"]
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
    compile(data.decode("utf-8"), me, "exec")
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(me), prefix=".lannoc-agent-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o755)
        os.replace(tmp, me)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return True


# The files go first: stopping the service or the agent also ends this script. [.] so that pkill does not find the script itself.
UNINSTALL_SH = (
    "sleep 2; "
    "systemctl disable lannoc-rmm.service 2>/dev/null; "
    "[ -x /etc/init.d/lannoc-rmm ] && /etc/init.d/lannoc-rmm disable; "
    "crontab -l 2>/dev/null | grep -q lannoc-agent.py && (crontab -l | grep -v lannoc-agent.py | crontab -); "
    "rm -f /etc/systemd/system/lannoc-rmm.service /etc/init.d/lannoc-rmm /usr/local/bin/lannoc-agent.py /usr/bin/lannoc-agent.py; "
    "rm -rf /etc/lannoc-rmm; "
    "systemctl daemon-reload 2>/dev/null; "
    "pkill -f 'lannoc-agent[.]py run'; "
    "systemctl stop lannoc-rmm.service 2>/dev/null"
)


# --------------------------------------------------------------------------- commands

def cmd_enroll(a):
    server = a.server.rstrip("/")
    c = Client(server, a.pin_sha256)
    rep, _ = collect_telemetry()
    body = {"enroll_token": a.token, "hostname": rep["hostname"], "os": rep["os"], "os_version": rep["os_version"],
            "arch": rep["arch"], "agent_version": AGENT_VERSION, "allow_remote_exec": bool(a.allow_remote_exec),
            "ip": rep["ip"], "serial": rep["serial_number"],
            "manufacturer": rep["manufacturer"], "model": rep["model"],
            "form_factor": rep["form_factor"]}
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
    if isinstance(resp.get("disk_config"), dict):
        _DISK_CFG.clear()
        _DISK_CFG.update(resp["disk_config"])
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
    for what in resp.get("report_now") or []:
        if what in ("inventory", "updates") and what not in _REPORTING:
            _REPORTING.add(what)
            threading.Thread(target=_run_builtin_report, args=(what,), daemon=True).start()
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

# Built-in scans, run when the server asks for a report ("report_now"), also in read-only mode: the
# server only names the scan; the code is this agent's own copy. They send their results to
# /api/v56/rmm-agent/script-callback with this agent's token.
# --- BEGIN BUILT-IN SCANS (generated by packaging/gen_agent_scripts.py; do not edit) ---
_BUILTIN_SCRIPTS = {
 "linux-inventory.sh": "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\nif [ \"$(uname -s 2>/dev/null)\" = Darwin ]; then\n_LM_CFG=\"/Library/Application Support/LAN-NOC/agent.json\"; [ -f \"$_LM_CFG\" ] || _LM_CFG=\"/etc/lannoc-rmm/config.json\"\n_LM_SRV=\"$(plutil -extract server raw -o - \"$_LM_CFG\" 2>/dev/null)\"\n_LM_TOK=\"$(plutil -extract agent_token raw -o - \"$_LM_CFG\" 2>/dev/null || plutil -extract token raw -o - \"$_LM_CFG\" 2>/dev/null)\"\n_LM_PIN=\"$(plutil -extract pin_sha256 raw -o - \"$_LM_CFG\" 2>/dev/null | tr -cd '0-9a-fA-F')\"\n_LM_CURLPIN=\"\"; [ \"${#_LM_PIN}\" = 64 ] && _LM_CURLPIN=\"-k --pinnedpubkey sha256//$(printf '%s' \"$_LM_PIN\" | xxd -r -p | base64)\"\n_lm_js() { printf '%s' \"$1\" | sed -e 's/\\\\/\\\\\\\\/g' -e 's/\"/\\\\\"/g' -e \"s/$(printf '\\t')/\\\\\\\\t/g\" | awk 'NR>1{printf \"\\\\n\"}{printf \"%s\",$0}' | tr -d '\\000-\\010\\013-\\037'; }\n_z9_cb() { _lm_b=\"${1:--}\"; [ \"$_lm_b\" = \"-\" ] && _lm_b=\"$(cat)\"; [ -n \"$_LM_SRV\" ] || return 0\nprintf '%s' \"$_lm_b\" | curl -fsS -m 20 $_LM_CURLPIN -K /dev/fd/3 -H 'Content-Type: application/json' --data-binary @- \"${_LM_SRV%/}${Z9_CB_PATH:-/api/v56/rmm-agent/script-callback}\" 3<<Z9_AUTH >/dev/null\nheader = \"Authorization: Bearer $_LM_TOK\"\nZ9_AUTH\n}\nrmm_alert() { _z9_cb \"{\\\"action\\\":\\\"alert\\\",\\\"title\\\":\\\"$(_lm_js \"$1\")\\\",\\\"message\\\":\\\"$(_lm_js \"${2:-}\")\\\",\\\"severity\\\":\\\"$(_lm_js \"${3:-warn}\")\\\"}\"; }\nrmm_log() { _z9_cb \"{\\\"action\\\":\\\"log\\\",\\\"message\\\":\\\"$(_lm_js \"$1\")\\\"}\"; }\nrmm_set_field() { _z9_cb \"{\\\"action\\\":\\\"set_field\\\",\\\"name\\\":\\\"$(_lm_js \"$1\")\\\",\\\"value\\\":\\\"$(_lm_js \"$2\")\\\"}\"; }\nrmm_create_ticket() { _z9_cb \"{\\\"action\\\":\\\"create_ticket\\\",\\\"subject\\\":\\\"$(_lm_js \"$1\")\\\",\\\"description\\\":\\\"$(_lm_js \"${2:-}\")\\\",\\\"priority\\\":\\\"$(_lm_js \"${3:-normal}\")\\\"}\"; }\nrmm_upload_artifact() { _z9_cb \"{\\\"action\\\":\\\"upload_artifact\\\",\\\"name\\\":\\\"$(_lm_js \"$1\")\\\",\\\"content\\\":\\\"$(_lm_js \"$2\")\\\"}\"; }\nelse\n_Z9_CB_PY='import hashlib, http.client, json, os, re, ssl, sys, urllib.parse\np = next((x for x in (\"/etc/lannoc-agent/config.json\", \"/etc/lannoc-rmm/config.json\", \"/Library/Application Support/LAN-NOC/agent.json\") if os.path.exists(x)), \"\")\nif not p: sys.exit(0)\nc = json.load(open(p))\ndata = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == \"-\" else sys.argv[1]\ndef pin_ok(d, q):\n    def tl(i):\n        n = d[i + 1]; h = 2\n        if n & 128: k = n & 127; n = int.from_bytes(d[i + 2:i + 2 + k], \"big\"); h = 2 + k\n        return i + h, i + h + n\n    if hashlib.sha256(d).hexdigest() == q: return True\n    try:\n        s = tl(tl(0)[0])[0]\n        if d[s] == 160: s = tl(s)[1]\n        for _ in range(5): s = tl(s)[1]\n        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest() == q\n    except Exception:\n        return False\nu = urllib.parse.urlparse(c[\"server\"].rstrip(\"/\") + (os.environ.get(\"Z9_CB_PATH\") or \"/api/v56/rmm-agent/script-callback\"))\npin = re.sub(\"[^0-9a-f]\", \"\", str(c.get(\"pin_sha256\") or \"\").lower())\nif u.scheme == \"https\":\n    ctx = ssl.create_default_context()\n    if len(pin) == 64: ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n    k = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)\nelse:\n    k = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)\nk.connect()\nif u.scheme == \"https\" and len(pin) == 64 and not pin_ok(k.sock.getpeercert(True), pin): sys.exit(\"TLS pin mismatch\")\nk.request(\"POST\", u.path, data.encode(), {\"Content-Type\": \"application/json\", \"Authorization\": \"Bearer \" + (c.get(\"agent_token\") or c.get(\"token\") or \"\")})\nr = k.getresponse(); r.read()\nif r.status >= 300: sys.exit(\"callback HTTP %d\" % r.status)\n'\n_z9_cb() { python3 -c \"$_Z9_CB_PY\" \"${1:--}\"; }\nrmm_alert() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"alert\",\"title\":sys.argv[1],\"message\":sys.argv[2],\"severity\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-warn}\")\"; }\nrmm_log() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"log\",\"message\":sys.argv[1]}))' \"$1\")\"; }\nrmm_set_field() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"set_field\",\"name\":sys.argv[1],\"value\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\nrmm_create_ticket() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"create_ticket\",\"subject\":sys.argv[1],\"description\":sys.argv[2],\"priority\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-normal}\")\"; }\nrmm_upload_artifact() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"upload_artifact\",\"name\":sys.argv[1],\"content\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\nfi\n# --- User Script ---\npython3 - <<'PYINV' | _z9_cb -\nimport glob, json, os, shutil, subprocess, sys\ndef run(cmd):\n    try: return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)\n    except Exception: return \"\"\nsw = []\nif shutil.which(\"dpkg-query\"):\n    manual = set(run([\"apt-mark\", \"showmanual\"]).split()) if shutil.which(\"apt-mark\") else set()\n    for ln in run([\"dpkg-query\", \"-W\", \"-f=${Package}\\t${Version}\\t${db:Status-Abbrev}\\t${Maintainer}\\t${source:Package}\\n\"]).splitlines():\n        p = ln.split(\"\\t\")\n        if len(p) < 3 or not p[2].startswith(\"ii\") or (manual and p[0] not in manual): continue\n        sw.append({\"name\": p[0], \"version\": p[1], \"publisher\": (p[3] if len(p) > 3 else \"\").split(\"<\")[0].strip(), \"source\": \"dpkg\", \"uid\": \"dpkg:\" + p[0], \"source_package\": p[4].strip() if len(p) > 4 else \"\"})\nelif shutil.which(\"rpm\"):\n    user = set(run([\"dnf\", \"repoquery\", \"--userinstalled\", \"--qf\", \"%{name}\"]).split()) if shutil.which(\"dnf\") else set()\n    for ln in run([\"rpm\", \"-qa\", \"--qf\", \"%{NAME}\\t%{VERSION}-%{RELEASE}\\t%{VENDOR}\\t%{INSTALLTIME:date}\\n\"]).splitlines():\n        p = ln.split(\"\\t\")\n        if len(p) < 2 or (user and p[0] not in user) or p[0].startswith(\"gpg-pubkey\"): continue\n        sw.append({\"name\": p[0], \"version\": p[1], \"publisher\": p[2] if len(p) > 2 and p[2] != \"(none)\" else \"\", \"installed\": p[3] if len(p) > 3 else \"\", \"source\": \"rpm\", \"uid\": \"rpm:\" + p[0]})\nelif shutil.which(\"apk\"):\n    world = set(open(\"/etc/apk/world\").read().split()) if os.path.exists(\"/etc/apk/world\") else set()\n    for ln in run([\"apk\", \"info\", \"-v\"]).splitlines():\n        m = ln.rsplit(\"-\", 2)\n        if len(m) == 3 and (not world or m[0] in world):\n            sw.append({\"name\": m[0], \"version\": m[1] + \"-\" + m[2], \"source\": \"apk\", \"uid\": \"apk:\" + m[0]})\nelif shutil.which(\"pacman\"):\n    for ln in run([\"pacman\", \"-Qe\"]).splitlines():\n        p = ln.split()\n        if len(p) >= 2:\n            sw.append({\"name\": p[0], \"version\": p[1], \"source\": \"pacman\", \"uid\": \"pacman:\" + p[0]})\nif shutil.which(\"flatpak\"):\n    for ln in run([\"flatpak\", \"list\", \"--app\", \"--columns=application,version\"]).splitlines():\n        p = ln.split(\"\\t\")\n        if p and p[0].strip():\n            app = p[0].strip()\n            sw.append({\"name\": app, \"version\": p[1].strip() if len(p) > 1 else \"\", \"source\": \"flatpak\", \"uid\": \"flatpak:\" + app})\nif shutil.which(\"snap\"):\n    for ln in run([\"snap\", \"list\"]).splitlines()[1:]:\n        p = ln.split()\n        if len(p) >= 2:\n            sw.append({\"name\": p[0], \"version\": p[1], \"source\": \"snap\", \"uid\": \"snap:\" + p[0]})\nsw.sort(key=lambda x: x[\"name\"].lower())\nenc = {\"status\": \"unencrypted\", \"method\": \"LUKS\"}\nif \"crypto_LUKS\" in run([\"lsblk\", \"-o\", \"FSTYPE\"]): enc[\"status\"] = \"encrypted\"\nbat_pct = None\nfor cap in glob.glob(\"/sys/class/power_supply/BAT*/capacity\"):\n    try: bat_pct = int(open(cap).read().strip()); break\n    except Exception: pass\nosb = \"\"\ntry:\n    for ln in open(\"/etc/os-release\"):\n        if ln.startswith(\"PRETTY_NAME=\"): osb = ln.split(\"=\", 1)[1].strip().strip(chr(34))\nexcept Exception: pass\nosb = (osb + \" \u00b7 kernel \" + os.uname().release).strip(\" \u00b7\")\ndisks = []\nif shutil.which(\"smartctl\"):\n    try:\n        sc = json.loads(run([\"smartctl\", \"--scan-open\", \"-j\"]) or \"{}\")\n        for dev in (sc.get(\"devices\") or [])[:12]:\n            dname = dev.get(\"name\") or \"\"\n            if not dname: continue\n            raw = run([\"smartctl\", \"-j\", \"-H\", \"-A\", \"-i\", dname])\n            if not raw: continue\n            info = json.loads(raw)\n            passed = (info.get(\"smart_status\") or {}).get(\"passed\")\n            health = \"Healthy\" if passed is True else (\"Failed\" if passed is False else \"Unknown\")\n            nvme = info.get(\"nvme_smart_health_information_log\") or {}\n            wear = nvme.get(\"percentage_used\")\n            temp = (info.get(\"temperature\") or {}).get(\"current\") or nvme.get(\"temperature\")\n            poh = (info.get(\"power_on_time\") or {}).get(\"hours\") or nvme.get(\"power_on_hours\")\n            errs = nvme.get(\"media_errors\")\n            if wear is None:\n                for a in ((info.get(\"ata_smart_attributes\") or {}).get(\"table\") or []):\n                    aid = a.get(\"id\")\n                    if aid in (177, 231, 233) and isinstance(a.get(\"value\"), int):\n                        wear = max(0, min(100, 100 - int(a[\"value\"])))\n                    elif aid == 5 and isinstance((a.get(\"raw\") or {}).get(\"value\"), int):\n                        errs = int(a[\"raw\"][\"value\"])\n            sz = (info.get(\"user_capacity\") or {}).get(\"bytes\")\n            rot = info.get(\"rotation_rate\")\n            media = \"HDD\" if (isinstance(rot, int) and rot > 0) else (\"SSD\" if (rot == 0 or \"nvme\" in dname) else \"\")\n            disks.append({\n                \"model\": str(info.get(\"model_name\") or dname)[:80],\n                \"serial\": str(info.get(\"serial_number\") or \"\")[:48],\n                \"health\": health, \"media\": media,\n                \"bus\": \"NVMe\" if \"nvme\" in dname else str((info.get(\"device\") or {}).get(\"protocol\") or \"\")[:16],\n                \"size_gb\": round(float(sz) / (1024**3), 1) if sz else None,\n                \"wear_pct\": wear, \"temp_c\": temp, \"power_on_hours\": poh, \"read_errors\": errs,\n            })\n    except Exception: pass\ndef admins():\n    # root, and everyone a sudo rule names, with the members of the groups in those rules.\n    import grp, pwd, re\n    users = pwd.getpwall()\n    found, groups, alias, text = set(u.pw_name for u in users if u.pw_uid == 0), set(), {}, \"\"\n    for f in [\"/etc/sudoers\"] + sorted(x for x in glob.glob(\"/etc/sudoers.d/*\") if \".\" not in os.path.basename(x) and not x.endswith(\"~\")):\n        try: text += open(f, errors=\"replace\").read() + \"\\n\"\n        except OSError: pass\n    if not text: groups = {\"sudo\", \"wheel\", \"admin\"}\n    for ln in text.replace(\"\\\\\\n\", \" \").splitlines():\n        ln = re.sub(r\"(^|\\s)#(?!\\d).*\", \"\", ln).strip()\n        m = re.match(r\"User_Alias\\s+(.*)\", ln)\n        if m:\n            for part in m.group(1).split(\":\"):\n                k, _, v = part.partition(\"=\")\n                alias[k.strip()] = [x.strip() for x in v.split(\",\")]\n        elif \"=\" in ln and not re.match(r\"(Defaults|\\w+_Alias)\\b\", ln):\n            who = re.match(r\"((?:\\\\.|[^\\s,\\\\])+(?:\\s*,\\s*(?:\\\\.|[^\\s,\\\\])+)*)\\s\", ln)\n            for w in (re.split(r\"\\s*,\\s*\", who.group(1)) if who else []):\n                for x in alias.get(w, [w]):\n                    x = re.sub(r\"\\\\(.)\", r\"\\1\", x)\n                    if x.startswith(\"%\"): groups.add(x[1:])\n                    elif x and not x.startswith(\"!\"): found.add(x)\n    for g in groups:\n        try: e = grp.getgrnam(g)\n        except KeyError:\n            if text: found.add(\"%\" + g)\n            continue\n        found.update(e.gr_mem)\n        found.update(u.pw_name for u in users if u.pw_gid == e.gr_gid)\n    return sorted(found)\ntry: adm = admins()\nexcept Exception: adm = None\nprint(json.dumps({\"action\": \"report_inventory\", \"local_admins\": adm, \"software\": sw[:1500], \"encryption\": enc, \"os_build\": osb, \"hardware_health\": {\"disks\": disks, \"battery_pct\": bat_pct, \"battery_health\": \"ok\" if bat_pct is not None else \"\"}}))\nsys.stderr.write(\"Collected %d packages, encryption=%s.\\n\" % (len(sw), enc[\"status\"]))\nPYINV\n",
 "linux-updates.sh": "# --- LAN NOC RMM Scripting SDK (Auto-Injected) ---\nif [ \"$(uname -s 2>/dev/null)\" = Darwin ]; then\n_LM_CFG=\"/Library/Application Support/LAN-NOC/agent.json\"; [ -f \"$_LM_CFG\" ] || _LM_CFG=\"/etc/lannoc-rmm/config.json\"\n_LM_SRV=\"$(plutil -extract server raw -o - \"$_LM_CFG\" 2>/dev/null)\"\n_LM_TOK=\"$(plutil -extract agent_token raw -o - \"$_LM_CFG\" 2>/dev/null || plutil -extract token raw -o - \"$_LM_CFG\" 2>/dev/null)\"\n_LM_PIN=\"$(plutil -extract pin_sha256 raw -o - \"$_LM_CFG\" 2>/dev/null | tr -cd '0-9a-fA-F')\"\n_LM_CURLPIN=\"\"; [ \"${#_LM_PIN}\" = 64 ] && _LM_CURLPIN=\"-k --pinnedpubkey sha256//$(printf '%s' \"$_LM_PIN\" | xxd -r -p | base64)\"\n_lm_js() { printf '%s' \"$1\" | sed -e 's/\\\\/\\\\\\\\/g' -e 's/\"/\\\\\"/g' -e \"s/$(printf '\\t')/\\\\\\\\t/g\" | awk 'NR>1{printf \"\\\\n\"}{printf \"%s\",$0}' | tr -d '\\000-\\010\\013-\\037'; }\n_z9_cb() { _lm_b=\"${1:--}\"; [ \"$_lm_b\" = \"-\" ] && _lm_b=\"$(cat)\"; [ -n \"$_LM_SRV\" ] || return 0\nprintf '%s' \"$_lm_b\" | curl -fsS -m 20 $_LM_CURLPIN -K /dev/fd/3 -H 'Content-Type: application/json' --data-binary @- \"${_LM_SRV%/}${Z9_CB_PATH:-/api/v56/rmm-agent/script-callback}\" 3<<Z9_AUTH >/dev/null\nheader = \"Authorization: Bearer $_LM_TOK\"\nZ9_AUTH\n}\nrmm_alert() { _z9_cb \"{\\\"action\\\":\\\"alert\\\",\\\"title\\\":\\\"$(_lm_js \"$1\")\\\",\\\"message\\\":\\\"$(_lm_js \"${2:-}\")\\\",\\\"severity\\\":\\\"$(_lm_js \"${3:-warn}\")\\\"}\"; }\nrmm_log() { _z9_cb \"{\\\"action\\\":\\\"log\\\",\\\"message\\\":\\\"$(_lm_js \"$1\")\\\"}\"; }\nrmm_set_field() { _z9_cb \"{\\\"action\\\":\\\"set_field\\\",\\\"name\\\":\\\"$(_lm_js \"$1\")\\\",\\\"value\\\":\\\"$(_lm_js \"$2\")\\\"}\"; }\nrmm_create_ticket() { _z9_cb \"{\\\"action\\\":\\\"create_ticket\\\",\\\"subject\\\":\\\"$(_lm_js \"$1\")\\\",\\\"description\\\":\\\"$(_lm_js \"${2:-}\")\\\",\\\"priority\\\":\\\"$(_lm_js \"${3:-normal}\")\\\"}\"; }\nrmm_upload_artifact() { _z9_cb \"{\\\"action\\\":\\\"upload_artifact\\\",\\\"name\\\":\\\"$(_lm_js \"$1\")\\\",\\\"content\\\":\\\"$(_lm_js \"$2\")\\\"}\"; }\nelse\n_Z9_CB_PY='import hashlib, http.client, json, os, re, ssl, sys, urllib.parse\np = next((x for x in (\"/etc/lannoc-agent/config.json\", \"/etc/lannoc-rmm/config.json\", \"/Library/Application Support/LAN-NOC/agent.json\") if os.path.exists(x)), \"\")\nif not p: sys.exit(0)\nc = json.load(open(p))\ndata = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == \"-\" else sys.argv[1]\ndef pin_ok(d, q):\n    def tl(i):\n        n = d[i + 1]; h = 2\n        if n & 128: k = n & 127; n = int.from_bytes(d[i + 2:i + 2 + k], \"big\"); h = 2 + k\n        return i + h, i + h + n\n    if hashlib.sha256(d).hexdigest() == q: return True\n    try:\n        s = tl(tl(0)[0])[0]\n        if d[s] == 160: s = tl(s)[1]\n        for _ in range(5): s = tl(s)[1]\n        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest() == q\n    except Exception:\n        return False\nu = urllib.parse.urlparse(c[\"server\"].rstrip(\"/\") + (os.environ.get(\"Z9_CB_PATH\") or \"/api/v56/rmm-agent/script-callback\"))\npin = re.sub(\"[^0-9a-f]\", \"\", str(c.get(\"pin_sha256\") or \"\").lower())\nif u.scheme == \"https\":\n    ctx = ssl.create_default_context()\n    if len(pin) == 64: ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n    k = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=20, context=ctx)\nelse:\n    k = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=20)\nk.connect()\nif u.scheme == \"https\" and len(pin) == 64 and not pin_ok(k.sock.getpeercert(True), pin): sys.exit(\"TLS pin mismatch\")\nk.request(\"POST\", u.path, data.encode(), {\"Content-Type\": \"application/json\", \"Authorization\": \"Bearer \" + (c.get(\"agent_token\") or c.get(\"token\") or \"\")})\nr = k.getresponse(); r.read()\nif r.status >= 300: sys.exit(\"callback HTTP %d\" % r.status)\n'\n_z9_cb() { python3 -c \"$_Z9_CB_PY\" \"${1:--}\"; }\nrmm_alert() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"alert\",\"title\":sys.argv[1],\"message\":sys.argv[2],\"severity\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-warn}\")\"; }\nrmm_log() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"log\",\"message\":sys.argv[1]}))' \"$1\")\"; }\nrmm_set_field() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"set_field\",\"name\":sys.argv[1],\"value\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\nrmm_create_ticket() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"create_ticket\",\"subject\":sys.argv[1],\"description\":sys.argv[2],\"priority\":sys.argv[3]}))' \"$1\" \"${2:-}\" \"${3:-normal}\")\"; }\nrmm_upload_artifact() { _z9_cb \"$(python3 -c 'import json,sys; print(json.dumps({\"action\":\"upload_artifact\",\"name\":sys.argv[1],\"content\":sys.argv[2]}))' \"$1\" \"$2\")\"; }\nfi\n# --- User Script ---\npython3 - <<'PYSCAN' | _z9_cb -\nimport json, re, shutil, subprocess, sys\nupdates = []\nif shutil.which(\"apt\"):\n    subprocess.run([\"apt-get\", \"update\", \"-qq\"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)\n    out = subprocess.check_output([\"apt\", \"list\", \"--upgradable\"], text=True, stderr=subprocess.DEVNULL, timeout=60)\n    for line in out.splitlines():\n        if \"/\" not in line or line.startswith(\"Listing\"):\n            continue\n        m = re.match(r\"^([^/\\s]+)/(\\S+)\\s+(\\S+)\\s+\\S+\\s+\\[upgradable from:\\s*([^\\]]+)\\]\", line)\n        if m:\n            pkg, repo, avail_v, cur_v = m.groups()\n            sev = \"security\" if \"security\" in repo.lower() else \"recommended\"\n            updates.append({\"id\": pkg, \"name\": pkg, \"current_version\": cur_v, \"available_version\": avail_v, \"severity\": sev, \"source\": \"apt\"})\nelif shutil.which(\"dnf\") or shutil.which(\"yum\"):\n    pm = \"dnf\" if shutil.which(\"dnf\") else \"yum\"\n    p = subprocess.run([pm, \"-q\", \"check-update\"], text=True, capture_output=True, timeout=90)\n    for line in (p.stdout or \"\").splitlines():\n        parts = line.split()\n        if len(parts) >= 3 and \".\" in parts[0] and not parts[0].startswith((\"Obsoleting\", \"Security\")):\n            pkg = parts[0].rsplit(\".\", 1)[0]\n            updates.append({\"id\": pkg, \"name\": pkg, \"current_version\": \"\", \"available_version\": parts[1], \"severity\": \"recommended\", \"source\": pm})\nelif shutil.which(\"apk\"):\n    subprocess.run([\"apk\", \"update\"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)\n    out = subprocess.check_output([\"apk\", \"list\", \"-u\"], text=True, stderr=subprocess.DEVNULL, timeout=60)\n    for line in out.splitlines():\n        parts = line.split()\n        if parts:\n            pkg = re.sub(r\"-[0-9].*$\", \"\", parts[0])\n            updates.append({\"id\": pkg, \"name\": parts[0], \"current_version\": \"\", \"available_version\": parts[0], \"severity\": \"recommended\", \"source\": \"apk\"})\nelif shutil.which(\"zypper\"):\n    out = subprocess.check_output([\"zypper\", \"--non-interactive\", \"list-updates\"], text=True, stderr=subprocess.DEVNULL, timeout=90)\n    for line in out.splitlines():\n        cols = [c.strip() for c in line.split(\"|\")]\n        if len(cols) >= 5 and cols[0] == \"v\":\n            updates.append({\"id\": cols[2], \"name\": cols[2], \"current_version\": cols[3], \"available_version\": cols[4], \"severity\": \"recommended\", \"source\": \"zypper\"})\nelif shutil.which(\"pacman\"):\n    cmd = [\"checkupdates\"] if shutil.which(\"checkupdates\") else [\"pacman\", \"-Qu\"]\n    p = subprocess.run(cmd, text=True, capture_output=True, timeout=60)\n    for line in (p.stdout or \"\").splitlines():\n        parts = line.split()\n        if len(parts) >= 4 and parts[2] == \"->\":\n            updates.append({\"id\": parts[0], \"name\": parts[0], \"current_version\": parts[1], \"available_version\": parts[3], \"severity\": \"recommended\", \"source\": \"pacman\"})\nif shutil.which(\"flatpak\"):\n    p = subprocess.run([\"flatpak\", \"remote-ls\", \"--updates\", \"--columns=application,version\"], text=True, capture_output=True, timeout=60)\n    for line in (p.stdout or \"\").splitlines():\n        cols = line.split(\"\\t\")\n        if cols and cols[0].strip():\n            app = cols[0].strip()\n            updates.append({\"id\": \"flatpak:\" + app, \"name\": app, \"current_version\": \"\", \"available_version\": cols[1].strip() if len(cols) > 1 else \"\", \"severity\": \"recommended\", \"source\": \"flatpak\"})\nif shutil.which(\"snap\"):\n    p = subprocess.run([\"snap\", \"refresh\", \"--list\"], text=True, capture_output=True, timeout=60)\n    for line in (p.stdout or \"\").splitlines()[1:]:\n        cols = line.split()\n        if len(cols) >= 2:\n            updates.append({\"id\": \"snap:\" + cols[0], \"name\": cols[0], \"current_version\": \"\", \"available_version\": cols[1], \"severity\": \"recommended\", \"source\": \"snap\"})\nprint(json.dumps({\"action\": \"report_updates\", \"updates\": updates[:250]}))\nsys.stderr.write(f\"Found {len(updates)} available update(s).\\n\")\nPYSCAN\n",
 "macos-inventory.sh": "CFG=\"/Library/Application Support/LAN-NOC/agent.json\"\n[ -f \"$CFG\" ] || CFG=\"/etc/lannoc-rmm/config.json\"\nSERVER=\"$(plutil -extract server raw -o - \"$CFG\" 2>/dev/null)\"\nTOKEN=\"$(plutil -extract agent_token raw -o - \"$CFG\" 2>/dev/null)\"\nPINHEX=\"$(plutil -extract pin_sha256 raw -o - \"$CFG\" 2>/dev/null | tr -cd '0-9a-fA-F')\"\nCURLPIN=\"\"\nif [ \"${#PINHEX}\" = 64 ]; then CURLPIN=\"-k --pinnedpubkey sha256//$(printf '%s' \"$PINHEX\" | xxd -r -p | base64)\"; fi\n# Sends the report on its input. curl reads the token from a file: every user of the Mac sees the arguments of a program.\nz9_report() {\n  curl -fsS -m 30 $CURLPIN -K /dev/fd/3 -H \"Content-Type: application/json\" --data-binary @- \"$SERVER/api/v56/rmm-agent/script-callback\" 3<<Z9_AUTH\nheader = \"Authorization: Bearer $TOKEN\"\nZ9_AUTH\n}\njesc() { printf '%s' \"$1\" | sed -e 's/\\\\/\\\\\\\\/g' -e 's/\"/\\\\\"/g' | tr -d '\\000-\\037'; }\nITEMS=\"\"; N=0\nadd() { [ -n \"$ITEMS\" ] && ITEMS=\"$ITEMS,\"; ITEMS=\"$ITEMS{\\\"name\\\":\\\"$(jesc \"$1\")\\\",\\\"version\\\":\\\"$(jesc \"$2\")\\\",\\\"publisher\\\":\\\"$(jesc \"$3\")\\\",\\\"source\\\":\\\"$4\\\",\\\"uid\\\":\\\"$(jesc \"$5\")\\\"}\"; N=$((N+1)); }\nfor app in /Applications/*.app /Applications/*/*.app; do\n  [ -d \"$app\" ] || continue\n  case \"$app\" in */Contents/*) continue ;; esac\n  PL=\"$app/Contents/Info.plist\"\n  NAME=\"$(plutil -extract CFBundleName raw -o - \"$PL\" 2>/dev/null)\"; [ -n \"$NAME\" ] || NAME=\"$(basename \"$app\" .app)\"\n  VER=\"$(plutil -extract CFBundleShortVersionString raw -o - \"$PL\" 2>/dev/null)\"\n  BID=\"$(plutil -extract CFBundleIdentifier raw -o - \"$PL\" 2>/dev/null)\"\n  PUB=\"\"; case \"$BID\" in com.apple.*) PUB=\"Apple\" ;; esac\n  add \"$NAME\" \"$VER\" \"$PUB\" app \"app:$app\"\ndone\nBREW=\"\"; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x \"$b\" ] && BREW=\"$b\" && break; done\nif [ -n \"$BREW\" ]; then\n  OWNER=\"$(stat -f %Su \"$(dirname \"$BREW\")\" 2>/dev/null)\"\n  if [ \"$(id -u)\" = 0 ] && [ -n \"$OWNER\" ] && [ \"$OWNER\" != root ]; then RUN=\"sudo -u $OWNER -H\"; else RUN=\"\"; fi\n  L=\"$($RUN \"$BREW\" list --formula --installed-on-request --versions 2>/dev/null)\" || L=\"$($RUN \"$BREW\" list --formula --versions 2>/dev/null)\"\n  while read -r P V _; do [ -n \"$P\" ] && add \"$P\" \"$V\" \"Homebrew\" brew \"brew:$P\"; done <<EOF_F\n$L\nEOF_F\n  L=\"$($RUN \"$BREW\" list --cask --versions 2>/dev/null)\"\n  while read -r P V _; do [ -n \"$P\" ] && add \"$P\" \"$V\" \"Homebrew cask\" cask \"cask:$P\"; done <<EOF_C\n$L\nEOF_C\nfi\nFV=\"$(fdesetup status 2>/dev/null | head -n 1)\"\ncase \"$FV\" in *\"is On\"*) ENC=encrypted ;; *\"is Off\"*) ENC=unencrypted ;; *) ENC=unknown ;; esac\nBAT=\"$(pmset -g batt 2>/dev/null | grep -Eo '[0-9]+%' | head -n 1 | tr -d '%')\"\n[ -n \"$BAT\" ] || BAT=null\n# yn <text> <pattern that means yes> <pattern that means no>: anything else is not known.\nyn() { if printf '%s' \"$1\" | grep -Eq \"$2\"; then echo true; elif printf '%s' \"$1\" | grep -Eq \"$3\"; then echo false; else echo null; fi; }\nSIP=\"$(yn \"$(csrutil status 2>/dev/null | head -n 1)\" 'status: enabled' 'status: disabled')\"\nGK=\"$(yn \"$(spctl --status 2>&1)\" 'assessments enabled' 'assessments disabled')\"\nFW=\"$(yn \"$(/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null)\" 'State = [12]|is enabled' 'State = 0|is disabled')\"\nMDMS=\"$(profiles status -type enrollment 2>/dev/null)\"\nMDM=\"$(yn \"$MDMS\" 'MDM enrollment: Yes' 'MDM enrollment: No')\"\nMDMV=\"$(printf '%s\\n' \"$MDMS\" | sed -n 's#^MDM server: *https*://\\([^/:]*\\).*#\\1#p' | head -n 1 | tr -cd 'A-Za-z0-9.-')\"\nOSB=\"$(sw_vers -productName 2>/dev/null) $(sw_vers -productVersion 2>/dev/null) ($(sw_vers -buildVersion 2>/dev/null))\"\nOSB=\"$(printf '%s' \"$OSB\" | tr -cd 'A-Za-z0-9 .()_-')\"\nADM=\"\"; for u in $(dscl . -read /Groups/admin GroupMembership 2>/dev/null | sed 's/^GroupMembership://'); do ADM=\"${ADM:+$ADM,}\\\"$(jesc \"$u\")\\\"\"; done\nif [ -n \"$ADM\" ]; then ADM=\"[$ADM]\"; else ADM=null; fi\nif [ -n \"$SERVER\" ] && [ -n \"$TOKEN\" ]; then\n  printf '{\"action\":\"report_inventory\",\"local_admins\":%s,\"software\":[%s],\"encryption\":{\"status\":\"%s\",\"method\":\"FileVault\"},\"os_build\":\"%s\",\"hardware_health\":{\"disks\":[],\"battery_pct\":%s,\"battery_health\":\"\"},\"posture\":{\"sip_enabled\":%s,\"gatekeeper_enabled\":%s,\"firewall_enabled\":%s,\"mdm_enrolled\":%s,\"mdm_vendor\":\"%s\"}}' \"$ADM\" \"$ITEMS\" \"$ENC\" \"$OSB\" \"$BAT\" \"$SIP\" \"$GK\" \"$FW\" \"$MDM\" \"$MDMV\" \\\n    | z9_report >/dev/null || { echo \"Could not report the inventory to LAN NOC\" >&2; exit 1; }\nfi\necho \"Collected $N apps, FileVault=$ENC, SIP=$SIP, Gatekeeper=$GK, firewall=$FW, MDM=$MDM.\"\n",
 "macos-updates.sh": "CFG=\"/Library/Application Support/LAN-NOC/agent.json\"\n[ -f \"$CFG\" ] || CFG=\"/etc/lannoc-rmm/config.json\"\nSERVER=\"$(plutil -extract server raw -o - \"$CFG\" 2>/dev/null)\"\nTOKEN=\"$(plutil -extract agent_token raw -o - \"$CFG\" 2>/dev/null)\"\nPINHEX=\"$(plutil -extract pin_sha256 raw -o - \"$CFG\" 2>/dev/null | tr -cd '0-9a-fA-F')\"\nCURLPIN=\"\"\nif [ \"${#PINHEX}\" = 64 ]; then CURLPIN=\"-k --pinnedpubkey sha256//$(printf '%s' \"$PINHEX\" | xxd -r -p | base64)\"; fi\n# Sends the report on its input. curl reads the token from a file: every user of the Mac sees the arguments of a program.\nz9_report() {\n  curl -fsS -m 30 $CURLPIN -K /dev/fd/3 -H \"Content-Type: application/json\" --data-binary @- \"$SERVER/api/v56/rmm-agent/script-callback\" 3<<Z9_AUTH\nheader = \"Authorization: Bearer $TOKEN\"\nZ9_AUTH\n}\njesc() { printf '%s' \"$1\" | sed -e 's/\\\\/\\\\\\\\/g' -e 's/\"/\\\\\"/g' | tr -d '\\000-\\037'; }\nITEMS=\"\"\nadd() { [ -n \"$ITEMS\" ] && ITEMS=\"$ITEMS,\"; ITEMS=\"$ITEMS{\\\"id\\\":\\\"$(jesc \"$1\")\\\",\\\"name\\\":\\\"$(jesc \"$2\")\\\",\\\"current_version\\\":\\\"$(jesc \"$3\")\\\",\\\"available_version\\\":\\\"$(jesc \"$4\")\\\",\\\"severity\\\":\\\"$5\\\",\\\"source\\\":\\\"$6\\\"}\"; }\nSU=\"$(softwareupdate -l 2>&1)\"\nLABEL=\"\"\nwhile IFS= read -r line; do\n  case \"$line\" in\n    *\"* Label: \"*) LABEL=\"${line#*Label: }\" ;;\n    *\"Title: \"*)\n      if [ -n \"$LABEL\" ]; then\n        TITLE=\"$(printf '%s' \"$line\" | sed -E 's/^[[:space:]]*Title: ([^,]*).*/\\1/')\"\n        VER=\"$(printf '%s' \"$line\" | sed -nE 's/.*Version: ([^,]*).*/\\1/p')\"\n        case \"$line\" in *\"Recommended: YES\"*) SEV=recommended ;; *) SEV=optional ;; esac\n        case \"$TITLE\" in *Security*|*XProtect*|*\"Background Task\"*) SEV=security ;; esac\n        add \"$LABEL\" \"$TITLE\" \"\" \"$VER\" \"$SEV\" \"softwareupdate\"\n        LABEL=\"\"\n      fi ;;\n  esac\ndone <<EOF_SU\n$SU\nEOF_SU\nBREW=\"\"; for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x \"$b\" ] && BREW=\"$b\" && break; done\nif [ -n \"$BREW\" ]; then\n  OWNER=\"$(stat -f %Su \"$(dirname \"$BREW\")\" 2>/dev/null)\"\n  if [ \"$(id -u)\" = 0 ] && [ -n \"$OWNER\" ] && [ \"$OWNER\" != root ]; then RUN=\"sudo -u $OWNER -H\"; else RUN=\"\"; fi\n  OUTDATED=\"$($RUN \"$BREW\" outdated --verbose 2>/dev/null)\"\n  while IFS= read -r line; do\n    # \"name (1.2.3) < 1.2.4\"  or  \"name (1.0, 1.1) != 2.0\"\n    PKG=\"${line%% *}\"; CUR=\"$(printf '%s' \"$line\" | sed -nE 's/^[^ ]+ \\(([^)]*)\\).*/\\1/p')\"; NEW=\"${line##* }\"\n    [ -n \"$PKG\" ] && add \"$PKG\" \"$PKG\" \"$CUR\" \"$NEW\" \"recommended\" \"brew\"\n  done <<EOF_BREW\n$OUTDATED\nEOF_BREW\nfi\nN=\"$(printf '%s' \"$ITEMS\" | grep -o '\"id\":' | wc -l | tr -d ' ')\"\nif [ -n \"$SERVER\" ] && [ -n \"$TOKEN\" ]; then\n  printf '{\"action\":\"report_updates\",\"updates\":[%s]}' \"$ITEMS\" | z9_report >/dev/null || echo \"Could not report updates to LAN NOC\"\nfi\necho \"Found $N available update(s).\"\n"
}
_BUILTIN_TIMEOUTS = {"linux-inventory": 180, "linux-updates": 180, "macos-inventory": 180, "macos-updates": 300}
# --- END BUILT-IN SCANS ---
_REPORTING = set()


def _run_builtin_report(what):
    key = "%s-%s" % ("macos" if sys.platform == "darwin" else "linux", what)
    try:
        code, out, err, _ms = run_script("bash", _BUILTIN_SCRIPTS[key + ".sh"], _BUILTIN_TIMEOUTS.get(key, 180))
        if code != 0:
            log("Built-in %s scan exited with %s: %s" % (what, code, (err or out).strip()[-300:]))
    except Exception as e:
        log("Built-in %s scan failed: %s" % (what, e))
    finally:
        _REPORTING.discard(what)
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
