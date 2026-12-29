"""Site agents (/api/v38/agent*): a script at another site reports the devices it sees there."""
from __future__ import annotations

import datetime
import ipaddress
import json
import re
import threading
import time
from typing import Any

from z9_common import no_permission, node_ips, to_float

_AGENTS_LOCK = threading.Lock()
_AGENTS_STATE: dict[str, dict[str, Any]] = {}


def generate_agent_script(server_url: str, site_name: str = "Branch-Office") -> str:
    srv = (server_url or "http://your-lannoc-host:8765").rstrip("/")
    site = site_name or "Branch-Office"
    srv_lit = json.dumps(srv)
    site_lit = json.dumps(site)
    # Both values come from the request, so they stand only in these two string literals, never in the text or the code.
    return f'''#!/usr/bin/env python3
"""
Z9 Control Center Lightweight Remote Site Agent (Zero Dependencies — Python 3.8+)
Run on any remote Raspberry Pi, branch Linux box, or cloud VM behind NAT:
  Z9_API_KEY="lm_..." python3 z9-site-agent.py
The server address and the site name below can be changed with Z9_URL and Z9_SITE. The server's certificate is
checked. For a self-signed one, give its file in Z9_CA, or turn the check off with Z9_INSECURE=1: then anyone
between this machine and the server can read the API key.
"""
import json, os, platform, re, socket, ssl, subprocess, time, urllib.request

def setting(name, default=""):
    """Z9_<name>, or the name from before 5.41, LANNOC_<name>, which works until July 2027 or later."""
    return os.environ.get("Z9_" + name, os.environ.get("LANNOC_" + name, default))

SERVER = setting("URL", {srv_lit}).rstrip("/")
API_KEY = setting("API_KEY")
SITE = setting("SITE", {site_lit})
INTERVAL = max(15, int(setting("INTERVAL", "60")))
CA_FILE = setting("CA")
INSECURE = setting("INSECURE") == "1"

def read_arp():
    hosts = []
    try:
        out = subprocess.check_output(["ip", "neigh"], text=True, timeout=5)
        for ln in out.splitlines():
            m = re.match(r"^(\\d+\\.\\d+\\.\\d+\\.\\d+)\\s+dev\\s+\\S+\\s+lladdr\\s+([0-9a-f:]+)\\s+(\\S+)", ln, re.I)
            if m and m.group(3).upper() not in ("FAILED", "INCOMPLETE"):
                hosts.append({{"ip": m.group(1), "mac": m.group(2).upper(), "online": True}})
    except Exception:
        pass
    return hosts

def own_host():
    """This machine itself: it is never in its own neighbour table."""
    try:
        out = subprocess.check_output(["ip", "route", "get", "192.0.2.1"], text=True, timeout=5)
        m = re.search(r"\\bdev\\s+(\\S+).*?\\bsrc\\s+(\\d+\\.\\d+\\.\\d+\\.\\d+)", out, re.S)
        with open("/sys/class/net/" + m.group(1) + "/address", encoding="ascii") as f:
            mac = f.read().strip().upper()
        return [{{"ip": m.group(2), "mac": mac, "hostname": socket.gethostname(), "online": True}}] if mac else []
    except Exception:
        return []

def host_metrics():
    load1 = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0.0
    return {{"hostname": socket.gethostname(), "os": platform.platform()[:60], "load1": round(load1, 2)}}

def push_once():
    payload = json.dumps({{
        "site": SITE,
        "agent": host_metrics(),
        "hosts": own_host() + read_arp(),
        "ts": time.time(),
    }}).encode("utf-8")
    req = urllib.request.Request(
        f"{{SERVER}}/api/v38/agent/report",
        data=payload,
        headers={{"Content-Type": "application/json", "X-Api-Key": API_KEY}},
        method="POST",
    )
    ctx = ssl.create_default_context(cafile=CA_FILE or None)
    if INSECURE:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=15, context=ctx if SERVER.startswith("https://") else None) as r:
        print(f"[z9-site-agent] pushed site={{SITE}} -> HTTP {{r.status}}")

if __name__ == "__main__":
    if not API_KEY:
        print("Set Z9_API_KEY (create a Static API Key in Z9 Control Center Settings -> Security)")
    while True:
        try:
            push_once()
        except Exception as exc:
            print("[z9-site-agent] error:", exc)
        time.sleep(INTERVAL)
'''


MAX_AGENT_HOSTS = 1024
AGENT_ONLINE_SEC = 300


def seen_by_agent(node: dict[str, Any]) -> bool:
    """Whether a remote site agent reported this device in the last minutes: this server cannot reach it itself, so its
    own scan must not mark it offline."""
    try:  # agentEvery: how often a network probe reports, when that is less often than usual
        return time.time() - float(node.get("agentSeen") or 0) < max(AGENT_ONLINE_SEC, 3 * float(node.get("agentEvery") or 0))
    except (TypeError, ValueError):
        return False


def _macs(value: Any) -> list[str]:
    return [m.upper().replace("-", ":") for m in re.split(r"[/,;\s]+", str(value or "")) if m]


def ingest_agent_report(body: dict[str, Any], topology: dict[str, Any], ip_addr: str = "") -> dict[str, Any]:
    site = str(body.get("site") or "").strip()[:48]
    id_site = site or "Remote Site"  # ids and keys stay as they were for existing maps
    agent = body.get("agent") if isinstance(body.get("agent"), dict) else {}
    hosts = body.get("hosts") if isinstance(body.get("hosts"), list) else []
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    key = f"{id_site}:{agent.get('hostname') or ip_addr}"
    with _AGENTS_LOCK:
        _AGENTS_STATE[key] = {
            "site": site,
            "hostname": str(agent.get("hostname") or "agent")[:64],
            "os": str(agent.get("os") or "")[:64],
            "load1": to_float(agent.get("load1")),
            "sourceIp": ip_addr,
            "hostCount": len(hosts),
            "lastSeen": now_iso,
            "lastTs": time.time(),
        }
    nodes = topology.setdefault("nodes", [])
    prefix = f"agent-{id_site.lower().replace(' ', '-')}-"
    by_id = {str(n.get("id")): n for n in nodes if isinstance(n, dict)}
    by_mac: dict[str, dict[str, Any]] = {}
    by_ip: dict[str, tuple[dict[str, Any], bool]] = {}
    for n in by_id.values():  # every address of a device, or a known one would be added a second time
        macs = _macs(" ".join(str(x) for x in (n.get("mac") or "", *(n.get("macs") or []))))
        for m in macs:
            by_mac.setdefault(m, n)
        for ip in node_ips(n):
            by_ip.setdefault(ip, (n, bool(macs)))
    added = 0
    updated = 0
    changed: list[dict[str, Any]] = []  # devices that went online or offline
    now = time.time()
    reported: set[str] = set()
    for h in hosts[:MAX_AGENT_HOSTS]:
        if not isinstance(h, dict):
            continue
        try:
            hip = str(ipaddress.ip_address(str(h.get("ip") or "").strip()))
        except ValueError:  # what is no address ends up in no id and no map
            continue
        hmac_s = str(h.get("mac") or "").strip().upper().replace("-", ":")
        name = str(h.get("hostname") or "").strip()[:64] or hip
        nid = f"{prefix}{hip.replace('.', '-')}"
        same_ip, has_mac = by_ip.get(hip) or (None, False)
        if hmac_s and has_mac:  # two sites may use the same private address: another MAC is another device
            same_ip = None
        existing = (by_mac.get(hmac_s) if hmac_s else None) or by_id.get(nid) or same_ip
        up = bool(h.get("online", True))
        if existing:
            reported.add(str(existing.get("id")))
            if isinstance(existing.get("online"), bool) and existing["online"] != up:
                changed.append(existing)
            existing["online"] = up
            existing["agentSeen"] = now if up else 0
            updated += 1
        else:
            reported.add(nid)
            nodes.append({
                "id": nid,
                "label": name,
                "name": name,
                "ip": hip,
                "ips": [hip],
                "mac": hmac_s,
                "room": site,
                "category": "compute",
                "online": up,
                "agentSeen": now if up else 0,
                "notes": f"Discovered by remote site agent ({id_site})",
                "x": 160 + (len(nodes) % 8) * 140,
                "y": 140 + (len(nodes) // 8) * 90,
            })
            by_id[nid] = nodes[-1]
            added += 1
    gone = 0
    for n in nodes:  # devices this site reported before and no longer does
        if isinstance(n, dict) and str(n.get("id") or "") == f"{prefix}{str(n.get('ip') or '').replace('.', '-')}" and str(n["id"]) not in reported and n.get("online"):
            n["online"] = False
            n["agentSeen"] = 0
            changed.append(n)
            gone += 1
    return {"ok": True, "site": site, "added": added, "offline": gone, "updated": updated, "reported": len(hosts), "changed": changed}


def list_remote_agents() -> list[dict[str, Any]]:
    now = time.time()
    with _AGENTS_LOCK:
        out = []
        for a in _AGENTS_STATE.values():
            item = dict(a)
            item["online"] = (now - float(a.get("lastTs") or 0)) < AGENT_ONLINE_SEC
            out.append(item)
        return sorted(out, key=lambda x: x.get("lastSeen") or "", reverse=True)


def _route_agent_download(req: Any) -> None:
    proto = str(req.headers.get("X-Forwarded-Proto") or "http").split(",")[0].strip()
    host_hdr = str(req.headers.get("Host") or "localhost:8765").strip()
    site_q = req.query("site", "Branch-Office").strip()
    script_bytes = generate_agent_script(f"{proto}://{host_hdr}", site_q).encode("utf-8")
    req.send_bytes(200, "text/x-python; charset=utf-8", script_bytes,
                   {"Content-Disposition": 'attachment; filename="z9-site-agent.py"'})


def _route_agents_list(req: Any) -> None:
    req.send(200, {"ok": True, "agents": list_remote_agents()})


def _route_agent_report(req: Any) -> None:
    """The hosts a remote site agent has found (API key, an emergency session, or a user who may change the map)."""
    caller = req.service("caller")(req.headers)
    if not caller["admin"] and not caller["user"]:
        req.send(401, {"ok": False, "error": "Valid X-Api-Key or session required"})
        return
    if not caller["admin"] and "map:write" not in caller["permissions"]:
        req.send(403, no_permission("map:write"))
        return
    body = req.body(allow_empty=False)
    peer = req.http.client_address
    with req.service("scan_lock"):
        topo = req.topology()
        res = ingest_agent_report(body, topo, ip_addr=peer[0] if peer else "")
        changed = res.pop("changed")
        if res.get("added") or changed:  # a browser keeps its own copy of the map until the version goes up
            meta = topo.setdefault("meta", {})
            meta["version"] = int(meta.get("version") or 1) + 1
        if res.get("added") or res.get("updated") or changed:
            req.service("save_topology")(topo)
    for node in changed:
        req.service("device_status_changed")(node, datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    req.send(200, res)


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v38/agent/download",      _route_agent_download,     None),
    ("GET",  "/api/v38/agents",              _route_agents_list,        None),
    ("POST", "/api/v38/agent/report", _route_agent_report, None),
]
