#!/usr/bin/env python3
"""
Z9 Control Center Ansible Automation Engine (zero-dependency Python 3.12 stdlib):
1. Per-device Ansible hostvars & custom groups merged into dynamic inventory
2. Playbook Manager & Runner (/data/playbooks/*.yml) with async job log streaming
3. One-Click Ad-Hoc Actions (ping, facts, uptime, apt-check, reboot) via ansible or ssh fallback
4. Semaphore UI & AWX / Ansible Tower API Bridge (list templates, trigger jobs, recent runs)
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shlex
import shutil
import signal
import ssl
import subprocess
import tempfile
import threading
import time
import ipaddress
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from business_mode import get_session_user
import ssh_host_keys
from lannoc_common import KeyedError, no_permission, node_macs, number_between, open_url, replace_file, secret_for, service_refused, url_without_secrets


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
        if not ips:
            continue
        ip = ips[0]
        if not _ADDRESS_RE.fullmatch(ip):
            continue
        host_key = re.sub(r"[^a-zA-Z0-9._-]", "_", str(n.get("label") or n.get("id") or ip).strip())[:64] or ip
        if host_key in hostvars:
            host_key = f"{host_key}_{ip.split('.')[-1]}"
            if host_key in hostvars:  # same name and same last number in another subnet
                host_key = f"{host_key}_{re.sub(r'[^0-9A-Za-z]', '_', ip)}"
        hostvars[host_key] = {
            "ansible_host": ip,
            "lanmap_id": str(n.get("id") or ""),
            "lanmap_category": str(n.get("category") or ""),
            "lanmap_room": str(n.get("room") or ""),
            "lanmap_mac": (node_macs(n) or [""])[0],
            "lanmap_vendor": str(n.get("vendor") or ""),
        }
        if isinstance(n.get("online"), bool):  # unknown until a scan has looked
            hostvars[host_key]["lanmap_online"] = n["online"]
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
            hostvars[host_key]["lanmap_vlan"] = n.get("vlan")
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
            if hv.get("lanmap_mac"):
                extras.append(f"lanmap_mac={hv['lanmap_mac']}")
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
    safe_ip = str(ip or "").strip()
    try:
        ipaddress.IPv4Address(safe_ip)
    except ValueError:
        raise KeyedError("ansErrIpv4", "This needs the device's IPv4 address.") from None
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

        cmd = [ansible_bin, "all", "-i", f"{safe_ip},", *mod_args, "-e", f"ansible_port={safe_port}"]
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


# ---------------------------------------------------------------------------
# 4. Semaphore UI & AWX / Ansible Tower API Bridge
# ---------------------------------------------------------------------------

def _bridge_http(url: str, token: str, method: str = "GET", payload: dict[str, Any] | None = None, timeout: float = 6.0) -> Any:
    hdrs = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    data = None
    if payload is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with open_url(req, timeout, insecure=True) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raise service_refused("AWX" if "/api/v2/" in url else "Semaphore", exc.code, exc.reason) from exc
    return json.loads(raw) if raw.strip() else {}


def fetch_bridge_status(settings: dict[str, Any]) -> dict[str, Any]:
    cfg = settings.get("ansibleBridge") if isinstance(settings.get("ansibleBridge"), dict) else {}
    provider = str(cfg.get("provider") or "none").strip().lower()
    url = str(cfg.get("url") or "").strip().rstrip("/")
    token = str(cfg.get("token") or "").strip()
    project_id = urllib.parse.quote(str(cfg.get("projectId") or "1").strip() or "1", safe="")

    if provider not in ("semaphore", "awx") or not url or not token:
        return {"ok": False, "configured": False, "provider": "none", "templates": [], "runs": []}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url

    try:
        templates: list[dict[str, Any]] = []
        runs: list[dict[str, Any]] = []
        if provider == "semaphore":
            raw_t = _bridge_http(f"{url}/api/project/{project_id}/templates", token)
            if isinstance(raw_t, list):
                for tm in raw_t[:200]:
                    templates.append({
                        "id": tm.get("id"),
                        "name": str(tm.get("name") or f"Template {tm.get('id')}"),
                        "playbook": str(tm.get("playbook") or ""),
                    })
            raw_r = _bridge_http(f"{url}/api/project/{project_id}/tasks/last", token)
            if isinstance(raw_r, list):
                for rn in raw_r[:15]:
                    runs.append({
                        "id": rn.get("id"),
                        "templateId": rn.get("template_id"),
                        "name": str(rn.get("tpl_alias") or f"Task #{rn.get('id')}"),
                        "status": str(rn.get("status") or ""),
                        "created": str(rn.get("created") or ""),
                    })
        else:  # awx
            raw_t = _bridge_http(f"{url}/api/v2/job_templates/?page_size=200", token)
            for tm in (raw_t.get("results") or []):
                templates.append({
                    "id": tm.get("id"),
                    "name": str(tm.get("name") or f"Template {tm.get('id')}"),
                    "playbook": str(tm.get("playbook") or ""),
                })
            raw_r = _bridge_http(f"{url}/api/v2/jobs/?order_by=-id&page_size=15", token)
            for rn in (raw_r.get("results") or []):
                runs.append({
                    "id": rn.get("id"),
                    "templateId": rn.get("job_template"),
                    "name": str(rn.get("name") or f"Job #{rn.get('id')}"),
                    "status": str(rn.get("status") or ""),
                    "created": str(rn.get("created") or ""),
                })
        return {"ok": True, "configured": True, "provider": provider, "url": url_without_secrets(url), "templates": templates, "runs": runs}
    except Exception as exc:
        why = exc.refusal() if isinstance(exc, KeyedError) else {"ok": False, "error": str(exc)}
        return {**why, "configured": True, "provider": provider, "url": url_without_secrets(url), "templates": [], "runs": []}


def trigger_bridge_template(settings: dict[str, Any], template_id: Any) -> dict[str, Any]:
    cfg = settings.get("ansibleBridge") if isinstance(settings.get("ansibleBridge"), dict) else {}
    provider = str(cfg.get("provider") or "none").strip().lower()
    url = str(cfg.get("url") or "").strip().rstrip("/")
    token = str(cfg.get("token") or "").strip()
    project_id = urllib.parse.quote(str(cfg.get("projectId") or "1").strip() or "1", safe="")
    if provider not in ("semaphore", "awx") or not url or not token:
        raise ValueError("Semaphore / AWX bridge is not configured")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    tid = int(template_id)
    if provider == "semaphore":
        res = _bridge_http(f"{url}/api/project/{project_id}/tasks", token, method="POST", payload={"template_id": tid})
        return {"ok": True, "provider": "semaphore", "task": res}
    res = _bridge_http(f"{url}/api/v2/job_templates/{tid}/launch/", token, method="POST", payload={})
    return {"ok": True, "provider": "awx", "job": res}


# ── Routes (/api/v30/ansible: playbooks, jobs, ad-hoc actions, per-device vars, Semaphore/AWX bridge) ──
# serve_map's Business Mode gate asks for the "ansible:run" permission on every /api/v30/ansible path.

def _may_run(req: Any) -> bool:
    """Playbooks and what they print may hold passwords: only for who may run them. The gate above covers POSTs only."""
    if req.is_admin():
        return True
    saved = req.settings()
    cookie = getattr(req.http, "_cookie_token", None)
    users = (get_session_user(saved, tok) for tok in (str(req.headers.get("X-LanMap-Token") or ""), cookie() if cookie else "") if tok)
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


def _bridge_public(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = saved.get("ansibleBridge") if isinstance(saved.get("ansibleBridge"), dict) else {}
    return {"provider": str(cfg.get("provider") or "none"), "url": str(cfg.get("url") or ""),
            "projectId": str(cfg.get("projectId") or "1"), "hasToken": bool(cfg.get("token"))}


def _route_bridge_get(req: Any) -> None:
    saved = req.settings()
    res = fetch_bridge_status(saved)
    if req.is_admin():
        res = {**res, "config": _bridge_public(saved)}
    req.send(200, res)


def _route_bridge_config(req: Any) -> None:
    if not req.is_admin():  # who may only run playbooks could otherwise send the saved token to a server of their own
        _no_permission(req, "settings:write")
        return
    body = req.body(allow_empty=False)
    prov = str(body.get("provider") or "none").strip().lower()
    if prov not in ("none", "semaphore", "awx"):
        raise ValueError("Invalid provider (expected none, semaphore, or awx)")

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        prev = cur.get("ansibleBridge") if isinstance(cur.get("ansibleBridge"), dict) else {}
        tok = "" if prov == "none" else secret_for(body.get("token"), prev.get("token"), body.get("url"), prev.get("url"))
        cur["ansibleBridge"] = {
            "provider": prov,
            "url": str(body.get("url") or "").strip()[:240],
            "projectId": str(body.get("projectId") or "1").strip()[:32],
            "token": tok,
        }
        return cur
    cur = req.update_settings(_mut)
    st = fetch_bridge_status(cur) if prov != "none" else {"ok": True, "configured": False, "provider": "none"}
    req.send(200, {"ok": True, "bridge": {**st, "config": _bridge_public(cur)}})


def _route_bridge_trigger(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, trigger_bridge_template(req.settings(), body.get("templateId")))


def _route_inventory(req: Any) -> None:
    topo = req.topology()
    if str(req.query("format", "json")).strip().lower() == "ini":
        req.send_bytes(200, "text/plain; charset=utf-8", build_ansible_ini(topo).encode("utf-8"), {"Content-Disposition": 'attachment; filename="lannoc-inventory.ini"'})
        return
    req.send(200, build_ansible_inventory(topo))


ROUTES = [
    ("GET",  "/api/v30/ansible/playbooks",       _route_playbooks_get,   None),
    ("GET",  "/api/v30/ansible/jobs",            _route_jobs,            None),
    ("GET",  "/api/v30/ansible/bridge",          _route_bridge_get,      None),
    ("POST", "/api/v30/ansible/playbooks",       _route_playbooks_post,  None),
    ("POST", "/api/v30/ansible/run",             _route_run,             None),
    ("POST", "/api/v30/ansible/adhoc",           _route_adhoc,           None),
    ("POST", "/api/v30/ansible/node-vars",       _route_node_vars,       None),
    ("POST", "/api/v30/ansible/bridge/config",   _route_bridge_config,   None),
    ("POST", "/api/v30/ansible/bridge/trigger",  _route_bridge_trigger,  None),
    ("GET", "/api/v29/ansible/inventory", _route_inventory, None),
]
