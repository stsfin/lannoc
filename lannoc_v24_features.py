"""LAN NOC v2.4.0 Extended Features (Python 3.12 stdlib only):
- Docker & Kubernetes Live Container / Pod Discovery
- Visual 19" & 10" Homelab Rack Elevation Designer (4U - 42U)
- Scheduled Wake-on-LAN & Power Groups
- iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix
- Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar
"""

from __future__ import annotations

import concurrent.futures
import datetime
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable


# ---------------------------------------------------------------------------
# 1. Docker & Kubernetes Live Container / Pod Discovery
# ---------------------------------------------------------------------------

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str, timeout: float = 4.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise OSError("Unix domain sockets not supported on this OS")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self._socket_path)
        self.sock = sock


def _fetch_single_docker(url: str, timeout: float = 4.0) -> tuple[list[dict[str, Any]], str]:
    """Fetch raw container list from a single Unix socket or HTTP/TCP Docker Engine URL."""
    u = url.strip()
    if u.startswith("unix://") or u.startswith("/"):
        sock_path = u[7:] if u.startswith("unix://") else u
        if not os.path.exists(sock_path):
            return [], f"Docker socket not found: {sock_path}"
        conn = _UnixHTTPConnection(sock_path, timeout=timeout)
        try:
            conn.request("GET", "/containers/json?all=1", headers={"Host": "docker"})
            resp = conn.getresponse()
            body = resp.read().decode("utf-8", errors="replace")
            if resp.status >= 400:
                return [], f"HTTP {resp.status}"
            raw = json.loads(body) if body.strip() else []
            return (raw if isinstance(raw, list) else []), ""
        except Exception as exc:
            return [], str(exc)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    else:
        norm = u.replace("tcp://", "http://")
        if not norm.startswith(("http://", "https://")):
            norm = f"http://{norm}"
        api_url = norm.rstrip("/") + "/containers/json?all=1"
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(api_url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx if api_url.startswith("https://") else None) as r:
                raw = json.loads(r.read().decode("utf-8", errors="replace"))
                return (raw if isinstance(raw, list) else []), ""
        except Exception as exc:
            return [], str(exc)


def fetch_docker_containers(docker_url: str = "", timeout: float = 4.0) -> dict[str, Any]:
    """Query one or more Docker Engine APIs via Unix socket (/var/run/docker.sock) or TCP/HTTP URLs."""
    raw_spec = (docker_url or os.environ.get("DOCKER_HOST") or "unix:///var/run/docker.sock").strip()
    endpoints = [p.strip() for p in re.split(r"[,\n;]+", raw_spec) if p.strip()]
    if not endpoints:
        endpoints = ["unix:///var/run/docker.sock"]

    containers: list[dict[str, Any]] = []
    errors: list[str] = []
    any_ok = False
    for ep in endpoints[:12]:
        raw_list, err = _fetch_single_docker(ep, timeout=timeout)
        if err:
            errors.append(f"{ep}: {err}")
            continue
        any_ok = True
        host_lbl = ep.replace("unix://", "").replace("http://", "").replace("https://", "").replace("tcp://", "").split("/")[0] or "local"
        for c in raw_list:
            if not isinstance(c, dict):
                continue
            names = [str(n).lstrip("/") for n in (c.get("Names") or []) if n]
            ports = []
            for p in (c.get("Ports") or []):
                pub = p.get("PublicPort")
                priv = p.get("PrivatePort")
                if pub:
                    ports.append(f"{pub}->{priv}/{p.get('Type', 'tcp')}")
                elif priv:
                    ports.append(f"{priv}/{p.get('Type', 'tcp')}")
            state = str(c.get("State") or "").lower()
            containers.append({
                "id": str(c.get("Id") or "")[:12],
                "name": names[0] if names else str(c.get("Id") or "")[:12],
                "image": str(c.get("Image") or ""),
                "state": state,
                "status": str(c.get("Status") or ""),
                "running": state == "running",
                "ports": ports[:8],
                "host": host_lbl,
                "kind": "docker",
            })

    if not any_ok:
        return {"ok": False, "source": "docker", "error": "; ".join(errors) or "Docker unavailable", "containers": []}
    return {
        "ok": True,
        "source": "docker",
        "total": len(containers),
        "running": sum(1 for c in containers if c["running"]),
        "containers": containers,
        "errors": errors,
    }


def fetch_k8s_pods(api_url: str = "", token: str = "", namespace: str = "", verify_ssl: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    """Query Kubernetes API (in-cluster ServiceAccount or explicit URL + Bearer token)."""
    base = (api_url or "").strip().rstrip("/")
    tok = (token or "").strip()
    if not base and os.environ.get("KUBERNETES_SERVICE_HOST"):
        kh = os.environ["KUBERNETES_SERVICE_HOST"]
        kp = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        base = f"https://{kh}:{kp}"
        sa_tok = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        if not tok and sa_tok.is_file():
            tok = sa_tok.read_text(encoding="utf-8").strip()
    if not base:
        return {"ok": False, "source": "kubernetes", "error": "Kubernetes API URL not configured", "pods": []}

    ns = (namespace or "").strip()
    path = f"/api/v1/namespaces/{urllib.parse.quote(ns)}/pods" if ns else "/api/v1/pods"
    url = f"{base}{path}"
    hdrs = {"Accept": "application/json"}
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    ctx = ssl.create_default_context()
    if not verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "source": "kubernetes", "error": str(exc), "pods": []}

    pods: list[dict[str, Any]] = []
    for item in (data.get("items") or []):
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        st = item.get("status") or {}
        c_statuses = st.get("containerStatuses") or []
        restarts = sum(int(cs.get("restartCount") or 0) for cs in c_statuses)
        ready = sum(1 for cs in c_statuses if cs.get("ready"))
        phase = str(st.get("phase") or "Unknown")
        pods.append({
            "name": str(meta.get("name") or ""),
            "namespace": str(meta.get("namespace") or "default"),
            "nodeName": str(spec.get("nodeName") or ""),
            "podIP": str(st.get("podIP") or ""),
            "hostIP": str(st.get("hostIP") or ""),
            "phase": phase,
            "running": phase.lower() == "running",
            "ready": f"{ready}/{len(c_statuses)}" if c_statuses else phase,
            "restarts": restarts,
            "kind": "k8s",
        })
    return {
        "ok": True,
        "source": "kubernetes",
        "total": len(pods),
        "running": sum(1 for p in pods if p["running"]),
        "pods": pods,
    }


def fetch_truenas_apps(host: str, api_key: str, timeout: float = 5.0) -> dict[str, Any]:
    """Query TrueNAS SCALE 25.04+ JSON-RPC 2.0 WebSocket (`app.query` on `/api/current`) with legacy REST fallback."""
    h = str(host or "").strip().rstrip("/")
    k = str(api_key or "").strip()
    if not h or not k:
        return {"ok": False, "source": "truenas", "error": "TrueNAS SCALE host or API key not configured", "apps": []}
    bases = [h] if h.startswith(("http://", "https://")) else [f"https://{h}", f"http://{h}"]
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    hdrs = {"Authorization": f"Bearer {k}", "Accept": "application/json"}

    raw_items: list[dict[str, Any]] | None = None
    last_err = ""

    # 1. TrueNAS SCALE 25.04+ JSON-RPC 2.0 over WebSocket (/api/current -> app.query)
    try:
        from lannoc_ops import _truenas_ws_call
    except Exception:
        _truenas_ws_call = None

    if _truenas_ws_call is not None:
        for base in bases:
            try:
                ws_res = _truenas_ws_call(base, k, "app.query", [])
                if isinstance(ws_res, list):
                    raw_items = ws_res
                    break
            except Exception as exc:
                last_err = str(exc)

    # 2. Legacy TrueNAS SCALE 24.x / 23.x REST API fallback
    if raw_items is None:
        for base in bases:
            for ep in ("/api/v2.0/app", "/api/v2.0/chart/release"):
                url = f"{base}{ep}"
                try:
                    req = urllib.request.Request(url, headers=hdrs)
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
                        data = json.loads(r.read().decode("utf-8", errors="replace"))
                        if isinstance(data, list):
                            raw_items = data
                            break
                except Exception as exc:
                    last_err = str(exc)
            if raw_items is not None:
                break

    if raw_items is None:
        return {"ok": False, "source": "truenas", "error": last_err or "Failed to query TrueNAS SCALE apps", "apps": []}

    apps: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("id") or "").strip()
        state = str(item.get("state") or item.get("status") or "UNKNOWN").upper()
        running = state in ("RUNNING", "ACTIVE", "DEPLOYING")
        version = str(item.get("human_version") or item.get("version") or (item.get("metadata") or {}).get("app_version") or "").strip()
        portals: list[str] = []
        raw_portals = item.get("portals") or {}
        if isinstance(raw_portals, dict):
            for _pk, pv in raw_portals.items():
                if isinstance(pv, str) and pv.startswith(("http://", "https://")):
                    portals.append(pv)
                elif isinstance(pv, list):
                    for u in pv:
                        if isinstance(u, str) and u.startswith(("http://", "https://")):
                            portals.append(u)
        ports: list[str] = []
        for wp in (item.get("active_workloads") or {}).get("used_ports") or []:
            if isinstance(wp, dict) and wp.get("host_ports"):
                for hp in wp["host_ports"]:
                    if isinstance(hp, dict) and hp.get("host_port"):
                        ports.append(f"{hp['host_port']}->{wp.get('container_port', '')}/{wp.get('protocol', 'tcp')}")
        apps.append({
            "name": name,
            "state": state,
            "running": running,
            "version": version,
            "portals": portals[:4],
            "ports": ports[:6],
            "host": h.replace("https://", "").replace("http://", "").split("/")[0],
            "kind": "truenas",
        })
    return {
        "ok": True,
        "source": "truenas",
        "host": h,
        "total": len(apps),
        "running": sum(1 for a in apps if a["running"]),
        "apps": apps,
    }


# ---------------------------------------------------------------------------
# 2. Visual 19" & 10" Homelab Rack Elevation Designer
# ---------------------------------------------------------------------------

def _rack_file(data_dir: Path) -> Path:
    return data_dir / "rack_cabinets.json"


def _default_cabinets() -> list[dict[str, Any]]:
    return [
        {
            "id": "rack-main",
            "name": "Main Homelab Rack",
            "width": "10in",   # "10in" (Homelab Mini-Rack) | "19in" (Standard)
            "totalU": 12,
            "kwhPrice": 0.15,
            "currency": "€",
            "slots": [],
        }
    ]


def load_rack_cabinets(data_dir: Path) -> list[dict[str, Any]]:
    fp = _rack_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, list) and raw:
                return raw
        except Exception:
            pass
    return _default_cabinets()


def save_rack_cabinets(data_dir: Path, cabinets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, cab in enumerate(cabinets if isinstance(cabinets, list) else []):
        if not isinstance(cab, dict):
            continue
        width = "10in" if str(cab.get("width") or "").strip().lower() in ("10", "10in", "10\"") else "19in"
        try:
            total_u = max(4, min(48, int(cab.get("totalU") or 12)))
        except (TypeError, ValueError):
            total_u = 12
        slots_clean: list[dict[str, Any]] = []
        for s in (cab.get("slots") or []):
            if not isinstance(s, dict):
                continue
            try:
                start_u = max(1, min(total_u, int(s.get("startU") or 1)))
                height_u = max(1, min(total_u - start_u + 1, int(s.get("heightU") or 1)))
            except (TypeError, ValueError):
                continue
            try:
                watts = max(0.0, float(s.get("watts") or 0))
            except (TypeError, ValueError):
                watts = 0.0
            slots_clean.append({
                "id": str(s.get("id") or f"slot-{start_u}"),
                "nodeId": str(s.get("nodeId") or ""),
                "label": str(s.get("label") or "Device")[:80],
                "startU": start_u,
                "heightU": height_u,
                "side": "rear" if str(s.get("side") or "").lower() == "rear" else "front",
                "watts": round(watts, 1),
                "color": str(s.get("color") or "#38bdf8")[:24],
                # Power feed (Rack designer): single PDU-A / PDU-B, or dual PSU on both.
                "dualPsu": bool(s.get("dualPsu")),
                "psuA": "pdu-b" if str(s.get("psuA") or "").lower() == "pdu-b" else "pdu-a",
                "psuB": (lambda v: v if v in ("pdu-a", "pdu-b") else "none")(str(s.get("psuB") or "").lower()),
            })
        try:
            kwh_price = max(0.0, min(10.0, float(cab.get("kwhPrice") if cab.get("kwhPrice") is not None else 0.15)))
        except (TypeError, ValueError):
            kwh_price = 0.15
        currency = str(cab.get("currency") or "€").strip()[:6] or "€"
        clean.append({
            "id": str(cab.get("id") or f"rack-{idx + 1}")[:48],
            "name": str(cab.get("name") or f"Rack {idx + 1}")[:80],
            "width": width,
            "totalU": total_u,
            "kwhPrice": round(kwh_price, 4),
            "currency": currency,
            "slots": slots_clean,
        })
        # power budget used by the Rack Power / PDU card (was dropped on save, so it was always 230 V / 16 A)
        for key, lo, hi in (("voltage", 90, 480), ("circuitAmps", 1, 125)):
            try:
                if cab.get(key) not in (None, ""):
                    clean[-1][key] = max(lo, min(hi, float(cab.get(key))))
            except (TypeError, ValueError):
                pass
    if not clean:
        clean = _default_cabinets()
    _rack_file(data_dir).write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 3. Scheduled Wake-on-LAN & Power Groups
# ---------------------------------------------------------------------------

def _wol_file(data_dir: Path) -> Path:
    return data_dir / "wol_schedules.json"


def load_wol_config(data_dir: Path) -> dict[str, Any]:
    fp = _wol_file(data_dir)
    if fp.is_file():
        try:
            raw = json.loads(fp.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                return {
                    "groups": raw.get("groups") if isinstance(raw.get("groups"), list) else [],
                    "schedules": raw.get("schedules") if isinstance(raw.get("schedules"), list) else [],
                }
        except Exception:
            pass
    return {"groups": [], "schedules": []}


def save_wol_config(data_dir: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    out = {
        "groups": cfg.get("groups") if isinstance(cfg.get("groups"), list) else [],
        "schedules": cfg.get("schedules") if isinstance(cfg.get("schedules"), list) else [],
    }
    _wol_file(data_dir).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def evaluate_due_wol_schedules(
    data_dir: Path,
    topo: dict[str, Any],
    send_wol_fn: Callable[[str, str], list[str]],
    subnet_str: str,
) -> list[dict[str, Any]]:
    cfg = load_wol_config(data_dir)
    schedules = cfg.get("schedules") or []
    if not schedules:
        return []
    now = datetime.datetime.now().astimezone()
    hhmm = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    weekday = now.weekday()  # 0=Mon .. 6=Sun
    groups_by_id = {str(g.get("id") or ""): g for g in (cfg.get("groups") or [])}
    nodes_by_id = {str(n.get("id") or ""): n for n in (topo.get("nodes") or [])}
    fired: list[dict[str, Any]] = []
    changed = False

    for sch in schedules:
        if not sch.get("enabled"):
            continue
        if str(sch.get("timeHHMM") or "") != hhmm:
            continue
        if str(sch.get("lastRunDate") or "") == today:
            continue
        days = sch.get("days")
        if isinstance(days, list) and days and weekday not in [int(d) for d in days]:
            continue
        macs: list[str] = []
        if sch.get("mac"):
            macs.append(str(sch["mac"]).strip())
        grp = groups_by_id.get(str(sch.get("groupId") or ""))
        if grp:
            for m in (grp.get("macs") or []):
                if m and str(m) not in macs:
                    macs.append(str(m))
            for nid in (grp.get("nodeIds") or []):
                nd = nodes_by_id.get(str(nid))
                if nd:
                    for m in (nd.get("macs") or ([nd.get("mac")] if nd.get("mac") else [])):
                        if m and str(m) not in macs:
                            macs.append(str(m))
        sent = 0
        for m in macs:
            try:
                send_wol_fn(m, subnet_str)
                sent += 1
            except Exception:
                pass
        sch["lastRunDate"] = today
        changed = True
        fired.append({"id": sch.get("id"), "name": sch.get("name"), "sent": sent, "at": now.isoformat(timespec="seconds")})

    if changed:
        save_wol_config(data_dir, cfg)
    return fired


# ---------------------------------------------------------------------------
# 4. iPerf3 LAN Throughput & Multi-Host Mesh Latency Matrix
# ---------------------------------------------------------------------------

def run_mesh_latency(targets: list[dict[str, Any]], ping_fn: Callable[[str], tuple[str, int | None]], samples: int = 3) -> list[dict[str, Any]]:
    """Run parallel multi-sample ping across up to 24 LAN targets and compute avg RTT, jitter & loss."""
    clean_targets = [t for t in targets if t.get("ip")][:24]

    def _probe(t: dict[str, Any]) -> dict[str, Any]:
        ip = str(t["ip"]).strip()
        rtts: list[int] = []
        for _ in range(max(1, min(5, samples))):
            _ip, rtt = ping_fn(ip)
            if rtt is not None:
                rtts.append(int(rtt))
        loss_pct = round(100.0 * (samples - len(rtts)) / max(1, samples), 1)
        avg_ms = round(sum(rtts) / len(rtts), 1) if rtts else None
        jitter_ms = round(max(rtts) - min(rtts), 1) if len(rtts) >= 2 else (0.0 if rtts else None)
        return {
            "id": str(t.get("id") or ip),
            "label": str(t.get("label") or ip),
            "ip": ip,
            "avgMs": avg_ms,
            "minMs": min(rtts) if rtts else None,
            "maxMs": max(rtts) if rtts else None,
            "jitterMs": jitter_ms,
            "lossPct": loss_pct,
            "online": bool(rtts),
        }

    results: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for res in pool.map(_probe, clean_targets):
            results.append(res)
    return results


def run_iperf3_test(target_ip: str, port: int = 5201, duration: int = 5, reverse: bool = False) -> dict[str, Any]:
    """Run iperf3 JSON client test if installed, otherwise report TCP reachability + install hint."""
    ip = str(target_ip or "").strip()
    if not ip:
        return {"ok": False, "error": "Target IP is required"}
    port = max(1, min(65535, int(port or 5201)))
    duration = max(1, min(15, int(duration or 5)))
    bin_path = shutil.which("iperf3")
    if bin_path:
        cmd = [bin_path, "-c", ip, "-p", str(port), "-t", str(duration), "-J"]
        if reverse:
            cmd.append("-R")
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=duration + 10, creationflags=no_win)
            data = json.loads(proc.stdout) if proc.stdout.strip() else {}
            if proc.returncode != 0 or data.get("error"):
                return {"ok": False, "tool": "iperf3", "target": ip, "port": port, "error": data.get("error") or proc.stderr.strip() or f"iperf3 exited {proc.returncode}"}
            end = data.get("end") or {}
            sent_bps = (end.get("sum_sent") or {}).get("bits_per_second") or 0
            recv_bps = (end.get("sum_received") or {}).get("bits_per_second") or 0
            return {
                "ok": True,
                "tool": "iperf3",
                "target": ip,
                "port": port,
                "duration": duration,
                "reverse": reverse,
                "uploadMbps": round(float(sent_bps) / 1_000_000, 2),
                "downloadMbps": round(float(recv_bps) / 1_000_000, 2),
                "retransmits": (end.get("sum_sent") or {}).get("retransmits"),
            }
        except Exception as exc:
            return {"ok": False, "tool": "iperf3", "target": ip, "port": port, "error": str(exc)}

    # Pure-Python TCP probe fallback when iperf3 binary is not installed
    t0 = time.monotonic()
    reachable = False
    rtt_ms = None
    try:
        with socket.create_connection((ip, port), timeout=2.0):
            reachable = True
            rtt_ms = round((time.monotonic() - t0) * 1000, 2)
    except OSError:
        pass
    return {
        "ok": False,
        "tool": "tcp-fallback",
        "target": ip,
        "port": port,
        "tcpReachable": reachable,
        "tcpRttMs": rtt_ms,
        "error": "iperf3 binary not installed on host (install iperf3 for full Mbps throughput tests)",
    }


# ---------------------------------------------------------------------------
# 5. Unified SSL/TLS, Domain, Warranty & Firmware EOL Expiry Calendar
# ---------------------------------------------------------------------------

def _parse_iso_date(val: str) -> datetime.date | None:
    s = str(val or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d-%m-%Y"):
        try:
            return datetime.datetime.strptime(s[:len(fmt) + 2].split("+")[0].split("Z")[0][:10], "%Y-%m-%d").date() if fmt == "%Y-%m-%d" else datetime.datetime.strptime(s[:19], fmt).date()
        except ValueError:
            continue
    return None


def build_expiry_calendar(data_dir: Path, topo: dict[str, Any]) -> list[dict[str, Any]]:
    """Aggregate SSL/TLS certs, domain renewals, hardware warranties & firmware EOL into one timeline."""
    today = datetime.date.today()
    events: list[dict[str, Any]] = []

    def _push(kind: str, title: str, target: str, exp_date: datetime.date, detail: str = "") -> None:
        days = (exp_date - today).days
        if days < 0:
            urgency = "expired"
        elif days <= 7:
            urgency = "critical"
        elif days <= 30:
            urgency = "warning"
        else:
            urgency = "ok"
        events.append({
            "kind": kind,
            "title": title,
            "target": target,
            "expiresOn": exp_date.isoformat(),
            "daysRemaining": days,
            "urgency": urgency,
            "detail": detail,
        })

    # 1. Domains & SSL certs (domains_certs.json)
    dc_file = data_dir / "domains_certs.json"
    if dc_file.is_file():
        try:
            dc_raw = json.loads(dc_file.read_text(encoding="utf-8-sig"))
            items = dc_raw if isinstance(dc_raw, list) else (dc_raw.get("items") or dc_raw.get("domains") or [])
            for item in items if isinstance(items, list) else []:
                dom = str(item.get("domain") or item.get("host") or item.get("name") or "")
                cert_d = _parse_iso_date(str(item.get("certExpiresAt") or item.get("sslExpiry") or item.get("notAfter") or ""))
                if cert_d:
                    _push("ssl", f"TLS Cert: {dom}", dom, cert_d, str(item.get("issuer") or ""))
                dom_d = _parse_iso_date(str(item.get("domainExpiresAt") or item.get("expiresAt") or ""))
                if dom_d:
                    _push("domain", f"Domain: {dom}", dom, dom_d, str(item.get("registrar") or ""))
        except Exception:
            pass

    # 2. Firmware EOL (firmware_eol.json)
    eol_file = data_dir / "firmware_eol.json"
    if eol_file.is_file():
        try:
            eol_raw = json.loads(eol_file.read_text(encoding="utf-8-sig"))
            items = eol_raw if isinstance(eol_raw, list) else (eol_raw.get("items") or [])
            for item in items if isinstance(items, list) else []:
                d = _parse_iso_date(str(item.get("eolDate") or ""))
                if d:
                    lbl = str(item.get("label") or item.get("nodeId") or "Device")
                    _push("eol", f"Firmware EOL: {lbl}", lbl, d, str(item.get("firmware") or ""))
        except Exception:
            pass

    # 3. Node warranty dates (topology.json nodes[*].warrantyExpiry)
    for node in (topo.get("nodes") or []):
        wd = _parse_iso_date(str(node.get("warrantyExpiry") or ""))
        if wd:
            lbl = str(node.get("label") or node.get("id") or "Device")
            _push("warranty", f"Warranty: {lbl}", lbl, wd, str(node.get("vendor") or ""))

    events.sort(key=lambda e: e["daysRemaining"])
    return events
