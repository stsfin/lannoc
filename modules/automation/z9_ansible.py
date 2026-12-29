#!/usr/bin/env python3
"""Ansible on this server: the inventory it gets from the map, playbooks, their runs, and quick actions on one device. Semaphore and AWX are in z9_ansible_bridge.py."""
from __future__ import annotations

import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from business_mode import get_session_user
import ssh_host_keys
from z9_common import KeyedError, no_permission, node_macs, number_between, replace_file, node_ipv6, url_host, validate_ip


_jobs_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}

STARTER_PLAYBOOKS: dict[str, str] = {
    "ping-all.yml": """---
- name: Ping all managed hosts
  hosts: all
  gather_facts: false
  tasks:
    - name: Verify Ansible connectivity
      ansible.builtin.ping:
""",
    "system-facts.yml": """---
- name: Gather OS, Kernel & Hardware Facts
  hosts: all
  gather_facts: true
  tasks:
    - name: Print host summary
      ansible.builtin.debug:
        msg: "{{ inventory_hostname }} — {{ ansible_distribution | default('Unknown') }} {{ ansible_distribution_version | default('') }} | Kernel {{ ansible_kernel | default('') }} | CPUs {{ ansible_processor_vcpus | default('?') }}"
""",
    "apt-upgrade.yml": """---
- name: Safe APT Update & Upgrade (Debian / Ubuntu / Raspberry Pi OS)
  hosts: all
  become: true
  tasks:
    - name: Update apt cache
      ansible.builtin.apt:
        update_cache: true
        cache_valid_time: 3600
    - name: Upgrade packages
      ansible.builtin.apt:
        upgrade: safe
""",
}


def _safe_group(s: str) -> str:
    g = re.sub(r"[^a-z0-9_]", "_", str(s or "").strip().lower())
    g = re.sub(r"_+", "_", g).strip("_")
    return g or "ungrouped"


def _login_name(user: Any) -> str:
    """A user name for SSH or Ansible: DOMAIN\\user and user@realm are fine, spaces and options are not."""
    s = str(user or "").strip()
    if s and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@$\\-]{0,63}", s):
        raise KeyedError("ansErrUser", "The user name has characters that are not allowed.")
    return s


_ADDRESS_RE = re.compile(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*")


def _may_stand_in_inventory(user: Any) -> str:
    """The user name of a device, or nothing: who may only edit the map must not get a command into a playbook run that way."""
    try:
        return _login_name(user)
    except KeyedError:
        return ""


def build_ansible_inventory(topology: dict[str, Any]) -> dict[str, Any]:
    """Generate an Ansible-compatible dynamic inventory JSON from topology nodes."""
    hostvars: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[str]] = {}

    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        ips = [str(x).strip() for x in (n.get("ips") or []) if str(x).strip()]
        if not ips and n.get("ip"):
            ips = [str(n["ip"]).strip()]
        ips = ips or node_ipv6(n)
        if not ips:
            continue
        ip = ips[0]
        if not _ADDRESS_RE.fullmatch(ip):
            continue
        host_key = re.sub(r"[^a-zA-Z0-9._-]", "_", str(n.get("label") or n.get("id") or ip).strip())[:64] or ip
        if host_key in hostvars:
            host_key = f"{host_key}_{re.split(r'[.:]', ip)[-1]}"
            if host_key in hostvars:  # same name and same last number in another subnet
                host_key = f"{host_key}_{re.sub(r'[^0-9A-Za-z]', '_', ip)}"
        hostvars[host_key] = {
            "ansible_host": ip,
            "z9_id": str(n.get("id") or ""),
            "z9_category": str(n.get("category") or ""),
            "z9_room": str(n.get("room") or ""),
            "z9_mac": (node_macs(n) or [""])[0],
            "z9_vendor": str(n.get("vendor") or ""),
        }
        if isinstance(n.get("online"), bool):  # unknown until a scan has looked
            hostvars[host_key]["z9_online"] = n["online"]
        ans = n.get("ansible") if isinstance(n.get("ansible"), dict) else {}
        if _may_stand_in_inventory(ans.get("user")):
            hostvars[host_key]["ansible_user"] = _may_stand_in_inventory(ans["user"])
        if ans.get("port"):
            try:
                hostvars[host_key]["ansible_port"] = int(ans["port"])
            except (TypeError, ValueError):
                pass
        if ans.get("connection") and str(ans["connection"]).strip() in ("ssh", "winrm", "local"):
            hostvars[host_key]["ansible_connection"] = str(ans["connection"]).strip()
        if n.get("vlan") is not None:
            hostvars[host_key]["z9_vlan"] = n.get("vlan")
        # Until July 2027 or later also under the names from before 5.41: playbooks use them.
        hostvars[host_key].update({"lanmap_" + k[3:]: v for k, v in hostvars[host_key].items() if k.startswith("z9_")})
        cat_grp = f"cat_{_safe_group(str(n.get('category') or 'other'))}"
        groups.setdefault(cat_grp, []).append(host_key)
        if n.get("room"):
            rm_grp = f"room_{_safe_group(str(n.get('room')))}"
            groups.setdefault(rm_grp, []).append(host_key)
        if n.get("vlan") is not None and str(n.get("vlan")).strip():
            vl_grp = f"vlan_{_safe_group(str(n.get('vlan')))}"
            groups.setdefault(vl_grp, []).append(host_key)
        raw_grps = ans.get("groups") or ""
        if isinstance(raw_grps, str):
            for cg in re.split(r"[,\s]+", raw_grps):
                cg_s = _safe_group(cg)
                if cg_s and cg_s != "ungrouped":
                    groups.setdefault(cg_s, []).append(host_key)

    inv: dict[str, Any] = {"_meta": {"hostvars": hostvars}}
    for gname, hosts in sorted(groups.items()):
        inv[gname] = {"hosts": sorted(set(hosts))}
    return inv


def build_ansible_ini(topology: dict[str, Any]) -> str:
    """Render topology as an Ansible hosts.ini inventory file."""
    inv = build_ansible_inventory(topology)
    hostvars = inv["_meta"]["hostvars"]
    lines = [
        "# Generated by Z9 Control Center Dynamic Ansible Inventory",
        f"# Timestamp: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        "",
    ]
    for gname, gdata in inv.items():
        if gname == "_meta":
            continue
        lines.append(f"[{gname}]")
        for h in gdata.get("hosts") or []:
            hv = hostvars.get(h) or {}
            extras = []
            if hv.get("ansible_user"):
                extras.append(f"ansible_user={shlex.quote(hv['ansible_user'])}")
            if hv.get("ansible_port") and int(hv["ansible_port"]) != 22:
                extras.append(f"ansible_port={hv['ansible_port']}")
            if hv.get("ansible_connection"):
                extras.append(f"ansible_connection={hv['ansible_connection']}")
            if hv.get("z9_mac"):
                extras += [f"z9_mac={hv['z9_mac']}", f"lanmap_mac={hv['z9_mac']}"]
            ext_str = (" " + " ".join(extras)) if extras else ""
            lines.append(f"{h} ansible_host={hv.get('ansible_host', h)}{ext_str}")
        lines.append("")
    return "\n".join(lines)


def _playbooks_dir(data_dir: Path) -> Path:
    d = data_dir / "playbooks"
    d.mkdir(parents=True, exist_ok=True)
    if not any(d.glob("*.yml")) and not any(d.glob("*.yaml")):
        for name, content in STARTER_PLAYBOOKS.items():
            (d / name).write_text(content, encoding="utf-8")
    return d


def list_playbooks(data_dir: Path) -> dict[str, Any]:
    d = _playbooks_dir(data_dir)
    items: list[dict[str, Any]] = []
    for fp in sorted(list(d.glob("*.yml")) + list(d.glob("*.yaml"))):
        try:
            content = fp.read_text(encoding="utf-8", errors="replace")
            items.append({
                "name": fp.name,
                "size": fp.stat().st_size,
                "content": content,
            })
        except OSError:
            continue
    return {
        "ok": True,
        "ansibleInstalled": bool(shutil.which("ansible-playbook")),
        "sshInstalled": bool(shutil.which("ssh")),
        "playbooks": items,
    }


def save_playbook(data_dir: Path, raw_name: str, content: str) -> dict[str, Any]:
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", str(raw_name or "").strip())
    if not name:
        raise ValueError("Playbook filename is required")
    if not name.endswith((".yml", ".yaml")):
        name += ".yml"
    d = _playbooks_dir(data_dir)
    fd, tmp = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=str(d))
    with os.fdopen(fd, "wb") as fh:
        fh.write(str(content or "").replace("\r\n", "\n").encode("utf-8"))
    replace_file(tmp, d / name)
    return {"ok": True, "name": name}


def _create_job(kind: str, target: str, label: str) -> dict[str, Any]:
    jid = f"job-{int(time.time() * 1000)}-{secrets.token_hex(3)}"
    job = {
        "id": jid,
        "kind": kind,
        "target": target,
        "label": label,
        "status": "running",
        "startedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "finishedAt": "",
        "exitCode": None,
        "output": "",
    }
    with _jobs_lock:
        _jobs[jid] = job
        # Keep the newest 40, and all that still run: a flow waits for its playbook here.
        for k in sorted(_jobs)[:-40]:
            if _jobs[k]["status"] != "running":
                _jobs.pop(k)
    return job


def list_jobs() -> list[dict[str, Any]]:
    with _jobs_lock:
        return sorted(_jobs.values(), key=lambda x: x["startedAt"], reverse=True)[:25]


def get_job(job_id: str) -> dict[str, Any] | None:
    with _jobs_lock:
        j = _jobs.get(job_id)
        return dict(j) if j else None


def _run_subprocess_into_job(job_id: str, cmd: list[str], env: dict[str, str] | None = None, cleanup_path: str = "", timeout: int = 180) -> None:
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            start_new_session=os.name == "posix",
        )
        chunks: list[str] = []
        assert proc.stdout is not None

        def _drain() -> None:
            assert proc is not None and proc.stdout is not None
            try:
                for line in proc.stdout:
                    chunks.append(line)
                    with _jobs_lock:
                        if job_id in _jobs:
                            _jobs[job_id]["output"] = "".join(chunks)[-32000:]
            except Exception:
                pass

        reader = threading.Thread(target=_drain, daemon=True)
        reader.start()
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "posix":  # with the processes it started: Ansible has one for each device
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
            except OSError:
                pass
            reader.join(timeout=2)
            raise RuntimeError(f"Job timed out after {timeout}s and was terminated")
        reader.join(timeout=2)
        with _jobs_lock:
            if job_id in _jobs:
                _jobs[job_id]["exitCode"] = rc
                _jobs[job_id]["status"] = "success" if rc == 0 else "failed"
                _jobs[job_id]["finishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    except Exception as exc:
        with _jobs_lock:
            if job_id in _jobs:
                _jobs[job_id]["output"] += f"\nERROR: {exc}\n"
                _jobs[job_id]["exitCode"] = 1
                _jobs[job_id]["status"] = "failed"
                _jobs[job_id]["finishedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    finally:
        if cleanup_path:
            try:
                os.unlink(cleanup_path)
            except OSError:
                pass


def wait_for_job(job_id: str) -> dict[str, Any]:
    """The job when it has ended; it always does, at its time limit at the latest."""
    while True:
        job = get_job(job_id)
        if job is None:  # pushed out of the list by newer ones
            raise RuntimeError("The result of the playbook is no longer in the job list")
        if job["status"] != "running":
            return job
        time.sleep(0.25)


def _ansible_env() -> dict[str, str]:
    """Ansible checks the devices like the rest of Z9: a new one is remembered, one with another key than before refused."""
    env = dict(os.environ)
    env["ANSIBLE_HOST_KEY_CHECKING"] = "True"
    env["ANSIBLE_SSH_COMMON_ARGS"] = " ".join(filter(None, (env.get("ANSIBLE_SSH_COMMON_ARGS"), shlex.join(ssh_host_keys.options()))))
    env["ANSIBLE_NOCOLOR"] = "1"
    return env


def run_playbook_async(data_dir: Path, topology: dict[str, Any], playbook_name: str, limit_target: str = "", check_mode: bool = False, timeout: int = 300) -> dict[str, Any]:
    pb_bin = shutil.which("ansible-playbook")
    if not pb_bin:
        return {
            "ok": False,
            "error_key": "ansErrNone",
            "error": "Ansible is not installed on this server. Install it, or connect Semaphore UI or AWX in Settings.",
        }
    d = _playbooks_dir(data_dir)
    safe_name = Path(playbook_name).name
    pb_path = d / safe_name
    if not pb_path.is_file():
        raise ValueError(f"Playbook not found: {safe_name}")

    inv_text = build_ansible_ini(topology)
    tf = tempfile.NamedTemporaryFile("w", suffix=".ini", delete=False, encoding="utf-8")
    tf.write(inv_text)
    tf.close()

    cmd = [pb_bin, "-i", tf.name, str(pb_path)]
    if limit_target.strip():
        cmd += ["-l", limit_target.strip()]
    if check_mode:
        cmd.append("--check")

    env = _ansible_env()
    eff_timeout = max(5, min(3600, int(timeout or 300)))
    job = _create_job("playbook", limit_target or "all", f"{safe_name}{' (--check)' if check_mode else ''}")
    threading.Thread(
        target=_run_subprocess_into_job,
        args=(job["id"], cmd, env, tf.name, eff_timeout),
        daemon=True,
    ).start()
    return {"ok": True, "job": job, "timeoutSec": eff_timeout}


def run_adhoc_action(ip: str, action: str, user: str = "", port: int = 22) -> dict[str, Any]:
    """Run quick ad-hoc action (ping, facts, uptime, apt-check, reboot) via ansible CLI or ssh fallback."""
    safe_ip = validate_ip(ip)
    act = str(action or "ping").strip().lower()
    if act not in ("ping", "facts", "uptime", "apt-check", "reboot"):
        raise ValueError("Unsupported ad-hoc action")
    safe_user = _login_name(user)
    safe_port = int(number_between("Port", port or 22, 1, 65535))

    ansible_bin = shutil.which("ansible")
    if ansible_bin:
        mod_args: list[str] = []
        if act == "ping":
            mod_args = ["-m", "ping"]
        elif act == "facts":
            mod_args = ["-m", "setup", "-a", "filter=ansible_distribution*,ansible_kernel,ansible_processor_vcpus,ansible_memtotal_mb"]
        elif act == "uptime":
            mod_args = ["-m", "command", "-a", "uptime"]
        elif act == "apt-check":
            mod_args = ["-m", "shell", "-a", "apt list --upgradable 2>/dev/null | head -n 25"]
        elif act == "reboot":
            mod_args = ["-b", "-m", "reboot", "-a", "reboot_timeout=60"]

        cmd = [ansible_bin, "all", "-i", f"{url_host(safe_ip)},", *mod_args, "-e", f"ansible_port={safe_port}"]
        if safe_user:
            cmd += ["-u", safe_user]
        env = _ansible_env()
        job = _create_job("adhoc", safe_ip, f"ansible {act} → {safe_ip}")
        threading.Thread(target=_run_subprocess_into_job, args=(job["id"], cmd, env, "", 90), daemon=True).start()
        return {"ok": True, "engine": "ansible", "job": job}

    # Zero-dependency SSH fallback (works inside Alpine container with openssh-client!)
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        return {"ok": False, "error_key": "ansErrNoTool", "error": "Neither Ansible nor SSH is installed on this server."}

    remote_cmd = {
        "ping": "echo PONG && hostname",
        "facts": "uname -a && (cat /etc/os-release 2>/dev/null | head -n 4) && nproc && free -h",
        "uptime": "uptime",
        "apt-check": "apt list --upgradable 2>/dev/null | head -n 25 || echo 'apt not available'",
        "reboot": "sudo reboot",
    }[act]
    target = f"{safe_user}@{safe_ip}" if safe_user else safe_ip
    cmd = [
        ssh_bin,
        "-o", "BatchMode=yes",
        *ssh_host_keys.options(),
        "-o", "ConnectTimeout=5",
        "-p", str(safe_port),
        target,
        remote_cmd,
    ]
    job = _create_job("adhoc", safe_ip, f"ssh {act} → {target}")
    threading.Thread(target=_run_subprocess_into_job, args=(job["id"], cmd, None, "", 45), daemon=True).start()
    return {"ok": True, "engine": "ssh", "job": job}


# ── Routes (/api/v30/ansible: playbooks, jobs, ad-hoc actions, per-device vars) ──
# serve_map's Business Mode gate asks for the "ansible:run" permission on every /api/v30/ansible path.

def _may_run(req: Any) -> bool:
    """Playbooks and what they print may hold passwords: only for who may run them. The gate above covers POSTs only."""
    if req.is_admin():
        return True
    saved = req.settings()
    cookie = getattr(req.http, "_cookie_token", None)
    users = (get_session_user(saved, tok) for tok in (str(req.headers.get("X-Z9-Token") or ""), cookie() if cookie else "") if tok)
    return any("ansible:run" in (u.get("permissions") or []) for u in users if u)


def _no_permission(req: Any, perm: str) -> None:
    req.send(403, no_permission(perm))


def _route_playbooks_get(req: Any) -> None:
    res = list_playbooks(req.data_dir)
    res["canRun"] = _may_run(req)
    if not res["canRun"]:
        for p in res["playbooks"]:
            p.pop("content", None)
    req.send(200, res)


def _route_playbooks_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, save_playbook(req.data_dir, str(body.get("name") or ""), str(body.get("content") or "")))


def _route_jobs(req: Any) -> None:
    if not _may_run(req):
        _no_permission(req, "ansible:run")
        return
    jid = req.query("id").strip()
    if jid:
        j = get_job(jid)
        if not j:
            req.send(404, {"ok": False, "error": "Job not found"})
            return
        req.send(200, {"ok": True, "job": j})
        return
    req.send(200, {"ok": True, "jobs": list_jobs()})


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_playbook_async(
        req.data_dir,
        req.topology(),
        str(body.get("playbook") or ""),
        str(body.get("limit") or ""),
        bool(body.get("check", False)),
        timeout=3600,  # updates take long, and stopping them halfway can break a system
    ))


def _route_adhoc(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_adhoc_action(
        str(body.get("ip") or ""),
        str(body.get("action") or "ping"),
        str(body.get("user") or ""),
        body.get("port") or 22,
    ))


def _route_node_vars(req: Any) -> None:
    body = req.body(allow_empty=False)
    nid = str(body.get("nodeId") or "").strip()
    if not nid:
        raise ValueError("nodeId is required")
    conn = str(body.get("connection") or "ssh").strip().lower()
    ans = {
        "user": _login_name(body.get("user")),
        "port": int(number_between("Port", body.get("port") or 22, 1, 65535)),
        "connection": conn if conn in ("ssh", "winrm", "local") else "ssh",
        "groups": str(body.get("groups") or "").strip()[:200],
    }
    with req.service("scan_lock"):
        topo = req.topology()
        target = next((n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id") == nid), None)
        if not target:
            raise ValueError("Device not found")
        target["ansible"] = ans
        req.service("save_topology")(topo)
    req.send(200, {"ok": True, "ansible": target["ansible"]})


def _route_inventory(req: Any) -> None:
    topo = req.topology()
    if str(req.query("format", "json")).strip().lower() == "ini":
        req.send_bytes(200, "text/plain; charset=utf-8", build_ansible_ini(topo).encode("utf-8"), {"Content-Disposition": 'attachment; filename="lannoc-inventory.ini"'})
        return
    req.send(200, build_ansible_inventory(topo))


ROUTES = [
    ("GET",  "/api/v30/ansible/playbooks",       _route_playbooks_get,   None),
    ("GET",  "/api/v30/ansible/jobs",            _route_jobs,            None),
    ("POST", "/api/v30/ansible/playbooks",       _route_playbooks_post,  None),
    ("POST", "/api/v30/ansible/run",             _route_run,             None),
    ("POST", "/api/v30/ansible/adhoc",           _route_adhoc,           None),
    ("POST", "/api/v30/ansible/node-vars",       _route_node_vars,       None),
    ("GET", "/api/v29/ansible/inventory", _route_inventory, None),
]
