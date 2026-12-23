#!/usr/bin/env python3
"""
Extended operations helpers for Z9 Control Center (zero-dependency Python 3.12 stdlib):
- Docker/TrueNAS apps, golden baseline diff, VPN peers, DNS guard stats, NUT UPS,
  integration connectivity tester, remote power actions, Speedtest Tracker, Prometheus
  exposition, OpenAPI spec, SSDP discovery, and digest summaries.

Compatibility re-exports (split into dedicated single-feature modules):
- AuthManager -> modules/core/lannoc_auth.py
- ImageStore, ImageValidationError -> modules/map/lannoc_image_store.py
- validate_ipv4, run_ping_burst, run_diagnostics -> modules/map/lannoc_diagnostics.py
- WanLatencyMonitor -> modules/automation/lannoc_wan_latency.py
- Node/Windows/PrusaLink/TrueNAS metrics probes -> modules/integrations/lannoc_metrics_probes.py
- Google Drive OAuth2 backup -> modules/integrations/lannoc_gdrive_backup.py
- Alt router connectors (MikroTik/OPNsense/UniFi/Omada/Fritz!Box) -> modules/integrations/lannoc_alt_router.py
- Shared SSL/HTTP/float/redaction helpers -> modules/core/lannoc_common.py
"""

from __future__ import annotations

import base64
import datetime
import json
import math
import os
import re
import select
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_alt_router import (  # noqa: F401
    fetch_alt_router_sync,
)
from lannoc_auth import AuthManager  # noqa: F401
from lannoc_client_sync import device_said, refusal
from lannoc_common import (  # noqa: F401
    KeyedError,
    build_base_url as _build_base_url,
    http_get_text as _http_get_text,
    local_now_iso as _now_iso,
    make_ssl_ctx as _make_ssl_ctx,
    number_between,
    redact_secret as _redact_secret,
    to_float as _to_float,
)
from lannoc_diagnostics import (  # noqa: F401
    DIAG_PORTS,
    DIAG_PORT_SET,
    PING_RTT_RE,
    _inspect_tls_cert,
    _scan_tcp_port,
    run_diagnostics,
    run_ping_burst,
    validate_ipv4,
)
from lannoc_gdrive_backup import (  # noqa: F401
    _gdrive_get_access_token,
    cloud_backup_gdrive,
    exchange_gdrive_oauth_code,
    test_gdrive_connection,
)
from lannoc_image_store import (  # noqa: F401
    DATA_URL_RE,
    IMAGE_MIME_TYPES,
    IMAGE_NAME_RE,
    SVG_BLOCKED_SELF_TAGS,
    SVG_BLOCKED_TAG_PAIRS,
    SVG_DANGEROUS_URI_RE,
    SVG_DOCTYPE_RE,
    SVG_ON_ATTR_RE,
    ImageStore,
    ImageValidationError,
)
from lannoc_metrics_probes import (  # noqa: F401
    PROM_LINE_RE,
    OpsNodeNotFoundError,
    _parse_prom_labels,
    _probe_node_exporter,
    _probe_prusalink,
    _probe_truenas,
    _probe_windows_exporter,
    _probe_windows_powershell_ssh,
    _truenas_ws_call,
    _truenas_ws_pool_query,
    _ws_recv_text,
    _ws_send_text,
    apply_metrics_results,
    plan_metrics_targets,
    probe_metrics_targets,
)
from lannoc_wan_latency import WanLatencyMonitor  # noqa: F401
from ssh_password import run_with_password


def _fetch_truenas_apps(base_url: str, api_key: str) -> list[dict[str, Any]] | None:
    """Query TrueNAS SCALE installed Docker Applications via JSON-RPC `app.query` or REST `/api/v2.0/app`.
    Raises the reason of the first when neither answers."""
    apps_raw: Any = None
    why: Exception | None = None
    try:
        apps_raw = _truenas_ws_call(base_url, api_key, "app.query", [])
    except Exception as exc:
        why = exc
    if not isinstance(apps_raw, list):
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            raw = _http_get_text(f"{base_url}/api/v2.0/app", headers=headers, timeout_sec=3.0, insecure_ssl=True, secret_to_redact=api_key)
            apps_raw = json.loads(raw)
        except Exception as exc:
            raise why or exc from None
    if not isinstance(apps_raw, list):
        return None
    out: list[dict[str, Any]] = []
    for app_item in apps_raw:
        if not isinstance(app_item, dict):
            continue
        app_name = str(app_item.get("name") or app_item.get("id") or "app")
        app_state = str(app_item.get("state") or "UNKNOWN")
        app_ver = str(app_item.get("human_version") or app_item.get("version") or "")
        upgrade_avail = bool(app_item.get("upgrade_available")) if "upgrade_available" in app_item else None
        portals_raw = app_item.get("portals") if isinstance(app_item.get("portals"), dict) else {}
        host_only = urllib.parse.urlparse(base_url).hostname or ""
        urls: list[str] = [str(u).strip() for u in portals_raw.values() if isinstance(u, str) and u.strip().startswith(("http://", "https://"))]
        aw = app_item.get("active_workloads") if isinstance(app_item.get("active_workloads"), dict) else {}
        used_ports_raw = aw.get("used_ports") if isinstance(aw.get("used_ports"), list) else []
        app_ports = sorted({int(p.get("host_port")) for p in used_ports_raw if isinstance(p, dict) and p.get("host_port")})
        if not urls and host_only and app_ports:
            urls = [f"http://{host_only}:{p}" for p in app_ports]
        cdetails = aw.get("container_details") if isinstance(aw.get("container_details"), list) else []
        if cdetails:
            for c in cdetails:
                if not isinstance(c, dict):
                    continue
                out.append({
                    "id": str(c.get("id") or "")[:12],
                    "name": str(c.get("service_name") or c.get("name") or app_name),
                    "image": str(c.get("image") or app_ver),
                    "state": str(c.get("state") or app_state).lower(),
                    "status": str(c.get("state") or app_state),
                    "stack": app_name,
                    "ports": app_ports,
                    "urls": urls,
                    "upgradeAvailable": upgrade_avail,
                })
        else:
            out.append({
                "id": str(app_item.get("id") or app_name)[:12],
                "name": app_name,
                "image": app_ver,
                "state": app_state.lower(),
                "status": app_state,
                "stack": app_name,
                "ports": app_ports,
                "urls": urls,
                "upgradeAvailable": upgrade_avail,
            })
    return out


def _is_own_ip(ip: str) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind((ip, 0))  # the system allows this only for an address of its own
        return True
    except OSError:
        return False


def fetch_docker_containers(raw_ip: Any = "", truenas_cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Query Docker Engine containers via TCP :2375, TrueNAS SCALE `app.query`, or local `/var/run/docker.sock`."""
    ip_norm = ""
    if raw_ip and str(raw_ip).strip():
        ip_norm = validate_ipv4(raw_ip)

    raw_json = ""
    source = ""
    why: Exception | None = None
    if ip_norm:
        try:
            raw_json = _http_get_text(f"http://{ip_norm}:2375/containers/json?all=1", timeout_sec=2.0)
            source = f"tcp://{ip_norm}:2375"
        except Exception:
            raw_json = ""

    if not raw_json and truenas_cfg and isinstance(truenas_cfg, dict):
        tn_host_raw = str(truenas_cfg.get("truenasHost") or "").strip()
        tn_key = str(truenas_cfg.get("truenasApiKey") or "").strip()
        tn_url, tn_hostname = _build_base_url(tn_host_raw, "https")
        if tn_url and (not ip_norm or ip_norm == tn_hostname):
            # Never http:// on its own: the key would cross the network readable, and TrueNAS cancels a key it gets that way.
            try:
                tn_apps = _fetch_truenas_apps(tn_url, tn_key)
            except Exception as exc:
                tn_apps, why = None, exc
            if tn_apps is not None:
                return {"ok": True, "source": f"truenas://{tn_hostname} (app.query)", "containers": tn_apps}

    # This server's own containers: only when it is the device that was asked about, never as another device's.
    if not raw_json and (not ip_norm or _is_own_ip(ip_norm)) and hasattr(socket, "AF_UNIX") and os.path.exists("/var/run/docker.sock"):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(2.0)
            sock.connect("/var/run/docker.sock")
            sock.sendall(b"GET /containers/json?all=1 HTTP/1.0\r\nHost: localhost\r\n\r\n")
            chunks: list[bytes] = []
            while True:
                buf = sock.recv(65536)
                if not buf:
                    break
                chunks.append(buf)
            resp_raw = b"".join(chunks).decode("utf-8", errors="replace")
            if "\r\n\r\n" in resp_raw:
                raw_json = resp_raw.split("\r\n\r\n", 1)[1]
                source = "unix:///var/run/docker.sock"
        except Exception:
            raw_json = ""
        finally:
            sock.close()

    if not raw_json:
        if why is not None:
            return {"containers": [], "source": "", **refusal(KeyedError("v60WrFailed", f"TrueNAS did not answer: {why}", {"vendor": "TrueNAS", "detail": str(why)}))}
        return {"containers": [], "source": "", **refusal(KeyedError("dockerErrNone", "No Docker answered: neither its network interface (port 2375) nor, for this server itself, /var/run/docker.sock."))}

    parsed = json.loads(raw_json)
    out: list[dict[str, Any]] = []
    for c in (parsed if isinstance(parsed, list) else []):
        if not isinstance(c, dict):
            continue
        names = c.get("Names") or []
        cname = str(names[0]).lstrip("/") if names else str(c.get("Id") or "")[:12]
        labels = c.get("Labels") if isinstance(c.get("Labels"), dict) else {}
        stack = str(labels.get("com.docker.compose.project") or "").strip()
        ports_raw = c.get("Ports") if isinstance(c.get("Ports"), list) else []
        pub_ports = sorted({int(p.get("PublicPort")) for p in ports_raw if isinstance(p, dict) and p.get("PublicPort")})
        out.append({
            "id": str(c.get("Id") or "")[:12],
            "name": cname,
            "image": str(c.get("Image") or ""),
            "state": str(c.get("State") or ""),
            "status": str(c.get("Status") or ""),
            "stack": stack,
            "ports": pub_ports,
        })
    return {"ok": True, "source": source, "containers": out}


def save_golden_baseline(baseline_path: str, topo: dict[str, Any]) -> dict[str, Any]:
    """Persist a golden baseline snapshot of nodes and links for drift comparison."""
    snap = {
        "savedAt": _now_iso(),
        "nodes": [
            {
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("id") or ""),
                "ips": sorted(str(x) for x in (n.get("ips") or []) if x),
                "mac": str(n.get("mac") or "").upper(),
                "ports": sorted(int(p) for p in (n.get("ports") or []) if str(p).isdigit()),
                "room": str(n.get("room") or ""),
                "vlan": str(n.get("vlan") or ""),
            }
            for n in (topo.get("nodes") or [])
            if isinstance(n, dict) and n.get("id")
        ],
        "links": sorted(
            f"{l.get('from')}->{l.get('to')}:{l.get('type', 'ethernet')}"
            for l in (topo.get("links") or [])
            if isinstance(l, dict) and l.get("from") and l.get("to")
        ),
    }
    with open(baseline_path, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=2)
    return {"ok": True, "savedAt": snap["savedAt"], "nodeCount": len(snap["nodes"]), "linkCount": len(snap["links"])}


def diff_golden_baseline(baseline_path: str, topo: dict[str, Any]) -> dict[str, Any]:
    """Compare current topology against the pinned golden baseline."""
    if not os.path.exists(baseline_path):
        return {"ok": False, "hasBaseline": False, "error": "No Golden Baseline pinned yet."}
    with open(baseline_path, "r", encoding="utf-8") as fh:
        base = json.load(fh)
    base_nodes = {str(n["id"]): n for n in (base.get("nodes") or []) if n.get("id")}
    cur_nodes = {str(n.get("id")): n for n in (topo.get("nodes") or []) if isinstance(n, dict) and n.get("id")}

    added_nodes = [{"id": nid, "label": str(n.get("label") or nid)} for nid, n in cur_nodes.items() if nid not in base_nodes]
    missing_nodes = [{"id": nid, "label": str(n.get("label") or nid)} for nid, n in base_nodes.items() if nid not in cur_nodes]
    changed_nodes: list[dict[str, Any]] = []
    for nid, bn in base_nodes.items():
        cn = cur_nodes.get(nid)
        if not cn:
            continue
        diffs: list[str] = []
        c_ips = sorted(str(x) for x in (cn.get("ips") or []) if x)
        if c_ips != (bn.get("ips") or []):
            diffs.append(f"IP: {','.join(bn.get('ips') or []) or '—'} → {','.join(c_ips) or '—'}")
        c_mac = str(cn.get("mac") or "").upper()
        if c_mac != (bn.get("mac") or ""):
            diffs.append(f"MAC: {bn.get('mac') or '—'} → {c_mac or '—'}")
        c_ports = sorted(int(p) for p in (cn.get("ports") or []) if str(p).isdigit())
        if c_ports != (bn.get("ports") or []):
            diffs.append(f"Ports: {bn.get('ports') or []} → {c_ports}")
        if diffs:
            changed_nodes.append({"id": nid, "label": str(cn.get("label") or nid), "changes": diffs})

    base_links = set(base.get("links") or [])
    cur_links = {
        f"{l.get('from')}->{l.get('to')}:{l.get('type', 'ethernet')}"
        for l in (topo.get("links") or [])
        if isinstance(l, dict) and l.get("from") and l.get("to")
    }
    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": base.get("savedAt"),
        "addedNodes": added_nodes,
        "missingNodes": missing_nodes,
        "changedNodes": changed_nodes,
        "addedLinks": sorted(cur_links - base_links),
        "missingLinks": sorted(base_links - cur_links),
    }


from lannoc_vpn_peers import fetch_vpn_peers  # noqa: E402,F401  (one VPN peer lookup)


def _nut_ask(sock: socket.socket, line: str, end: bytes) -> list[str]:
    """The lines of a NUT server's answer to a LIST command. KeyedError for its ERR answer, as when it wants a password."""
    sock.sendall(line.encode("ascii") + b"\n")
    buf = b""
    while not (b"\n" + end in buf or (buf.startswith(b"ERR") and buf.endswith(b"\n"))):
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    text = buf.decode("utf-8", errors="replace")
    if text.startswith("ERR"):
        code = text.split("\n")[0][3:].strip()
        raise device_said("NUT", code)
    return [ln.strip() for ln in text.splitlines()]


def fetch_nut_ups(raw_host: str, port: int = 3493, ups_name: str = "ups") -> dict[str, Any]:
    """The state of a UPS from a Network UPS Tools (NUT) server. Without such a name there, the server's first UPS."""
    host = str(raw_host or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,252}", host):
        raise KeyedError("hwErrHost", "Enter the device's host name or IP address.")
    p = int(number_between("port", port or 3493, 1, 65535))
    wanted = re.sub(r"[^a-zA-Z0-9._-]", "", str(ups_name or ""))
    try:
        with socket.create_connection((host, p), timeout=2.5) as sock:
            sock.settimeout(2.5)
            names = [ln.split()[1] for ln in _nut_ask(sock, "LIST UPS", b"END LIST UPS") if re.match(r'^UPS\s+\S+', ln)]
            name = wanted if wanted in names else (names[0] if names and wanted in ("", "ups") else "")
            if not name:
                raise KeyedError("nutErrName", f"This server has no UPS called {wanted}. It has: {', '.join(names) or '-'}", {"name": wanted, "list": ", ".join(names) or "-"})
            lines = _nut_ask(sock, f"LIST VAR {name}", b"END LIST VAR")
            try:
                sock.sendall(b"LOGOUT\n")
            except OSError:
                pass
    except OSError as exc:
        raise KeyedError("v60WrFailed", f"{host}:{p} did not answer: {exc}", {"vendor": f"{host}:{p}", "detail": str(exc)}) from exc
    vals = {m.group(1): m.group(2) for ln in lines if (m := re.match(r'^VAR\s+\S+\s+(\S+)\s+"(.*)"$', ln))}
    if not vals:
        raise KeyedError("metricsErrNothing", "It answered, but gave no readings.")
    runtime = _to_float(vals.get("battery.runtime"))
    return {
        "ok": True,
        "host": host,
        "ups": name,
        "upsNames": names,
        "status": vals.get("ups.status", ""),
        "chargePct": _to_float(vals.get("battery.charge")),
        "runtimeSec": None if runtime is None else int(runtime),
        "loadPct": _to_float(vals.get("ups.load")),
        "realPowerW": _to_float(vals.get("ups.realpower")),
        "model": vals.get("ups.model") or vals.get("device.model", ""),
    }


def test_integration_connection(kind: str, host: str, api_key: str = "", port: int = 22, user: str = "") -> dict[str, Any]:
    """Test PrusaLink or TrueNAS SCALE API connectivity and return a concise summary."""
    k = str(kind or "").strip().lower()
    raw_h = str(host or "").strip()
    if not raw_h:
        return {"ok": False, "error": f"Enter a {k or 'host'} IP or URL first."}
    base = raw_h if (raw_h.startswith("http://") or raw_h.startswith("https://")) else (f"https://{raw_h}" if k == "truenas" else f"http://{raw_h}")
    base = base.rstrip("/")
    if k == "prusa":
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["X-Api-Key"] = str(api_key).strip()
            raw = _http_get_text(f"{base}/api/v1/status", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=str(api_key or ""))
            data = json.loads(raw)
            printer = data.get("printer") if isinstance(data, dict) and isinstance(data.get("printer"), dict) else (data if isinstance(data, dict) else {})
            st = str(printer.get("state") or "Connected")
            return {"ok": True, "message": f"PrusaLink connected ({st}) at {base}", "details": data}
        except Exception as exc:
            msg = str(exc or "")
            low = msg.lower()
            if any(tok in low for tok in ("unreachable", "timed out", "timeout", "refused", "errno 113", "errno 111", "errno 10060", "errno 10061", "urlopen error", "reset by peer")):
                return {"ok": False, "offline": True, "error": "PrusaLink 3D Printer is offline"}
            return {"ok": False, "error": f"PrusaLink ({base}): {msg}"}
    if k == "truenas":
        candidates = [base]  # never http:// on its own: TrueNAS cancels a key it gets that way
        errs: list[str] = []
        headers = {"Accept": "application/json"}
        key_clean = str(api_key or "").strip()
        if key_clean:
            headers["Authorization"] = f"Bearer {key_clean}"
        for cand in candidates:
            try:
                raw = _http_get_text(f"{cand}/api/v2.0/pool", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=key_clean)
                data = json.loads(raw)
                pools = data if isinstance(data, list) else []
                return {"ok": True, "message": f"TrueNAS REST connected ({len(pools)} pool(s)) at {cand}", "details": {"pools": len(pools)}}
            except Exception as rest_exc:
                try:
                    ws_pools = _truenas_ws_pool_query(cand, key_clean)
                    return {"ok": True, "message": f"TrueNAS JSON-RPC connected ({len(ws_pools)} pool(s)) at {cand}", "details": {"pools": len(ws_pools)}}
                except Exception as ws_exc:
                    errs.append(f"{cand} (REST: {rest_exc}; WS: {ws_exc})")
        return {"ok": False, "error": f"TrueNAS failed — {' | '.join(errs)}"}
    if k == "windows":
        p = int(port or 22)
        if user and api_key and p in (22, 2222):
            try:
                res = _probe_windows_powershell_ssh(raw_h, p, user, str(api_key))
            except Exception as exc:
                return {"ok": False, "error": f"Windows SSH ({user}@{raw_h}:{p}): {exc}"}
        else:
            res = _probe_windows_exporter(raw_h, p)
        if not res:
            return {"ok": False, "error": f"Windows Server not reachable at {raw_h}:{p} (enable OpenSSH Server :22 with login, or windows_exporter :9182)"}
        parts = []
        if res.get("cpuPct") is not None:
            parts.append(f"CPU {res['cpuPct']}%")
        if res.get("memPct") is not None:
            parts.append(f"RAM {res['memPct']}%")
        if res.get("diskPct") is not None:
            parts.append(f"C: {res['diskPct']}%")
        if res.get("tempC") is not None:
            parts.append(f"{res['tempC']}°C")
        return {"ok": True, "message": f"Windows Server connected ({', '.join(parts) or 'metrics ok'})", "details": res}
    return {"ok": False, "error": f"Unsupported integration kind: {k}"}


def remote_power_action(kind: str, host: str, action: str, user: str = "", secret: str = "", port: int = 22) -> dict[str, Any]:
    """Restarts or shuts down a Windows computer (over SSH) or a TrueNAS (its JSON-RPC interface; host may be its https:// address)."""
    k = str(kind or "").strip().lower()
    act = str(action or "").strip().lower()
    if act not in ("reboot", "shutdown"):
        raise ValueError("Action must be reboot or shutdown")
    if k == "windows":
        run_with_password(validate_ipv4(host), int(port or 22), user, secret, f"shutdown {'/r' if act == 'reboot' else '/s'} /t 5", 15.0)
    elif k == "truenas":
        base, name = _build_base_url(host, "https")
        if not base.startswith("https://"):  # the key would cross the network readable, and TrueNAS cancels a key it gets that way
            raise KeyedError("pwrErrTruenasHttp", "TrueNAS takes its API key only over https://. Change its address in Settings.")
        if not secret:
            raise KeyedError("errSetUpFirst", "TrueNAS is not set up. Save its address and sign-in details in Settings first.", {"service": "TrueNAS"})
        try:
            _truenas_ws_call(base, secret, f"system.{act}", ["Z9 Control Center"])  # the reason, which TrueNAS asks for and logs
        except Exception as exc:
            why = _redact_secret(str(exc), secret)
            raise KeyedError("v60WrFailed", f"TrueNAS did not answer: {why}", {"vendor": f"TrueNAS ({name})", "detail": why}) from None
    else:
        raise ValueError("Unsupported power kind")
    return {"ok": True, "kind": k, "action": act, "host": host}


def run_isp_speedtest(history_path: str, sample_only: bool = False) -> dict[str, Any]:
    """Run or read WAN speedtest history via the unified store (`lannoc_wan_speedtest`)."""
    import lannoc_wan_speedtest
    data_dir = Path(history_path).parent if history_path else Path(".")
    return lannoc_wan_speedtest.run_isp_compat(data_dir, sample_only=sample_only)


def _norm_st_mbps(val: Any, is_bits: bool = False) -> float | None:
    if val is None or isinstance(val, bool) or val == "":
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    if is_bits:
        return round(v / 1_000_000.0, 2)
    # Speedtest Tracker v1 `download`/`upload` is bytes/sec when large (> 10000), whereas legacy is already Mbps
    if v > 10000:
        return round((v * 8.0) / 1_000_000.0, 2)
    return round(v, 2)


def fetch_speedtest_tracker(
    host: str,
    port: int = 80,
    use_https: bool = False,
    token: str = "",
    history_path: str = "",
) -> dict[str, Any]:
    """Query Speedtest Tracker (v1 /api/v1/results or legacy /api/speedtest/latest) and optionally sync history."""
    clean_host = str(host or "").strip()
    if not clean_host:
        raise ValueError("Speedtest Tracker host / IP is required")
    scheme = "https" if use_https else "http"
    p = int(port or (443 if use_https else 80))
    base = f"{scheme}://{clean_host}:{p}"
    headers: dict[str, str] = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    rows: list[dict[str, Any]] = []
    last_err: Exception | None = None
    for ep in ("/api/v1/results?per_page=15", "/api/v1/results/latest", "/api/speedtest/latest"):
        try:
            raw = _http_get_text(f"{base}{ep}", headers=headers, timeout_sec=5.0, insecure_ssl=True, secret_to_redact=token)
            parsed = json.loads(raw)
            data = parsed.get("data") if isinstance(parsed, dict) and "data" in parsed else parsed
            if isinstance(data, dict):
                rows = [data]
            elif isinstance(data, list):
                rows = [r for r in data if isinstance(r, dict)]
            if rows:
                break
        except Exception as exc:
            last_err = exc
    if not rows:
        raise RuntimeError(str(last_err or "No Speedtest Tracker results returned"))

    norm_entries: list[dict[str, Any]] = []
    for r in rows[:30]:
        dl = _norm_st_mbps(r.get("download_bits"), is_bits=True) if r.get("download_bits") is not None else _norm_st_mbps(r.get("download"))
        ul = _norm_st_mbps(r.get("upload_bits"), is_bits=True) if r.get("upload_bits") is not None else _norm_st_mbps(r.get("upload"))
        ping_v = r.get("ping")
        try:
            lat_ms = round(float(ping_v), 1) if ping_v is not None else None
        except (TypeError, ValueError):
            lat_ms = None
        srv = ""
        if isinstance(r.get("server"), dict):
            srv = str(r["server"].get("name") or r["server"].get("location") or "")
        elif r.get("server_name"):
            srv = str(r.get("server_name"))
        ts = str(r.get("created_at") or r.get("updated_at") or _now_iso())
        if dl is not None:
            norm_entries.append({
                "ts": ts,
                "mbps": dl,
                "uploadMbps": ul,
                "latencyMs": lat_ms,
                "server": srv,
                "source": "speedtest-tracker",
            })

    if not norm_entries:
        raise RuntimeError("Speedtest Tracker returned no parseable download results")

    norm_entries.sort(key=lambda x: str(x.get("ts") or ""))
    if history_path:
        try:
            with open(history_path, "w", encoding="utf-8") as fh:
                json.dump(norm_entries[-30:], fh, indent=2)
        except Exception:
            pass

    latest = norm_entries[-1]
    return {
        "ok": True,
        "count": len(norm_entries),
        "latest": latest,
        "history": norm_entries[-30:],
    }


def format_prometheus_metrics(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> str:
    """The map and its measurements in the Prometheus text format. Every series has to be there once: Prometheus keeps
    only the first of two equal ones, so a pool carries the device it is on."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    rt = (topo.get("meta") or {}).get("router") or {}
    series: dict[str, tuple[str, list[str]]] = {}

    def add(name: str, about: str, value: Any, **labels: Any) -> None:
        number = _to_float(value)
        if number is None or not math.isfinite(number):
            return
        esc = lambda v: str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
        shown = ",".join(f'{k}="{esc(v)}"' for k, v in labels.items())
        text = str(int(number)) if number == int(number) else repr(number)
        series.setdefault(name, (about, []))[1].append(f"{name}{{{shown}}} {text}" if shown else f"{name} {text}")

    add("lanmap_nodes_total", "Devices on the map", len(nodes))
    add("lanmap_nodes_online", "Devices online", sum(1 for n in nodes if n.get("online") is True))
    add("lanmap_nodes_offline", "Devices offline", sum(1 for n in nodes if n.get("online") is False))
    add("lanmap_wan_rx_mbps", "Internet download now, Mbit/s", rt.get("wanDownMbps"))
    add("lanmap_wan_tx_mbps", "Internet upload now, Mbit/s", rt.get("wanUpMbps"))
    add("lanmap_wan_latency_ms", "Round trip to the internet, ms", (wan_lat or {}).get("internetMs"))
    for n in nodes:
        seen: set[str] = set()
        pools = (n.get("metrics") or {}).get("pools") if isinstance(n.get("metrics"), dict) else None
        for p in pools if isinstance(pools, list) else []:
            pool = str(p.get("name") or "pool") if isinstance(p, dict) else ""
            if not pool or pool in seen:
                continue
            seen.add(pool)
            where = {"nas": n.get("label") or n.get("id"), "node": n.get("id"), "pool": pool}
            add("lanmap_truenas_pool_free_bytes", "Free space of the pool, bytes", p.get("freeBytes"), **where)
            add("lanmap_truenas_pool_healthy", "1 when the pool is healthy", int(p.get("healthy") is not False and str(p.get("status") or "").upper() == "ONLINE"), **where)
    return "".join(f"# HELP {name} {about}\n# TYPE {name} gauge\n" + "\n".join(rows) + "\n" for name, (about, rows) in series.items())


def build_openapi_spec() -> dict[str, Any]:
    """Return a concise OpenAPI 3.0.3 JSON specification for LanMap External API v1."""
    return {
        "openapi": "3.0.3",
        "info": {"title": "LAN Network Map API", "version": "1.0.0", "description": "Self-hosted homelab topology, telemetry, WoL, and webhook automation API."},
        "paths": {
            "/api/v1/summary": {"get": {"summary": "Topology & WAN summary"}},
            "/api/v1/devices": {"get": {"summary": "List all devices"}},
            "/api/v1/devices/{id}": {"get": {"summary": "Get single device by ID"}},
            "/api/v1/devices/{id}/wol": {"post": {"summary": "Send Wake-on-LAN magic packet to device"}},
            "/api/v1/scan": {"post": {"summary": "Trigger immediate LAN quick-scan"}},
            "/api/v1/webhook/event": {"post": {"summary": "Push external event into LanMap timeline"}},
            "/metrics": {"get": {"summary": "Prometheus metrics exposition endpoint"}},
            "/api/docs": {"get": {"summary": "OpenAPI 3.0.3 JSON specification"}},
        },
    }


def discover_ssdp_services(timeout_sec: float = 1.5) -> list[dict[str, Any]]:
    """Send SSDP M-SEARCH multicast discovery to 239.255.255.250:1900."""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        "MAN: \"ssdp:discover\"\r\n"
        "MX: 1\r\n"
        "ST: ssdp:all\r\n\r\n"
    ).encode("ascii")
    found: dict[str, dict[str, Any]] = {}
    # On every network the server is in: without an address the system sends it to one of them only.
    try:
        own = {ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")}
    except OSError:
        own = set()
    socks: list[socket.socket] = []
    sent: Exception | None = None
    try:
        for ip in ["", *sorted(own)]:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            socks.append(s)
            try:
                if ip:
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                s.sendto(msg, ("239.255.255.250", 1900))
            except OSError as exc:
                sent = exc
                socks.remove(s)
                s.close()
        if not socks:
            raise KeyedError("v60WrFailed", f"SSDP did not answer: {sent}", {"vendor": "SSDP", "detail": str(sent)})
        deadline = time.monotonic() + max(0.5, min(4.0, timeout_sec))
        while (left := deadline - time.monotonic()) > 0:
            for s in select.select(socks, [], [], left)[0]:
                try:
                    pkt, addr = s.recvfrom(4096)
                except OSError:  # Windows says so when a device refused an earlier packet
                    continue
                txt = pkt.decode("utf-8", errors="replace")
                said = {k: (m.group(1).strip()[:120] if (m := re.search(rf"^{k}:\s*(.+)$", txt, re.IGNORECASE | re.MULTILINE)) else "") for k in ("SERVER", "ST", "LOCATION")}
                entry = found.setdefault(addr[0], {"ip": addr[0], "server": "", "st": "", "location": "", "services": []})
                for key, val in (("server", said["SERVER"][:80]), ("st", said["ST"][:80]), ("location", said["LOCATION"])):
                    entry[key] = entry[key] or val
                if said["ST"] and said["ST"] not in entry["services"] and len(entry["services"]) < 30:
                    entry["services"].append(said["ST"])
    finally:
        for s in socks:
            s.close()
    return list(found.values())


def digest_facts(topo: dict[str, Any], wan_lat: dict[str, Any] | None = None) -> dict[str, Any]:
    """The numbers and names of a digest. The page writes them in the user's language."""
    nodes = [n for n in (topo.get("nodes") or []) if isinstance(n, dict)]
    pools: list[str] = []
    certs: list[str] = []
    for n in nodes:
        name = n.get("label") or n.get("id")
        for p in ((n.get("metrics") or {}).get("pools") or []):
            if isinstance(p, dict) and str(p.get("status") or "ONLINE").upper() not in ("ONLINE", "HEALTHY"):
                pools.append(f"{name}: {p.get('name')} ({p.get('status')})")
        for s in (n.get("services") or []):
            days = (s.get("certDaysLeft") if s.get("certDaysLeft") is not None else s.get("tlsDaysLeft")) if isinstance(s, dict) else None
            if isinstance(days, int) and days <= 14:
                certs.append(f"{name}:{s.get('port')} ({days} d)")
    wan = wan_lat if isinstance(wan_lat, dict) and wan_lat.get("internetMs") is not None else {}
    return {"total": len(nodes), "online": sum(1 for n in nodes if n.get("online") is True),
            "offline": [str(n.get("label") or n.get("id")) for n in nodes if n.get("online") is False],
            "wanMs": wan.get("internetMs"), "lossPct": wan.get("lossPct") or 0, "pools": pools, "certs": certs}


def _first(items: list[str], most: int = 8) -> str:
    return ", ".join(items[:most]) + (f" +{len(items) - most}" if len(items) > most else "")


def build_digest_summary(facts: dict[str, Any]) -> str:
    """digest_facts() as one line for the webhook."""
    lines = [f"{facts['online']}/{facts['total']} online, {len(facts['offline'])} offline"]
    if facts["wanMs"] is not None:
        lines.append(f"WAN latency: {facts['wanMs']} ms (loss {facts['lossPct']}%)")
    for name, key in (("Offline", "offline"), ("Storage pools", "pools"), ("Expiring certificates", "certs")):
        if facts[key]:
            lines.append(f"{name}: {_first(facts[key])}")
    return " | ".join(lines)


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────
def _route_metrics(req: Any) -> None:
    txt = format_prometheus_metrics(req.topology(), req.service("wan_latency").snapshot())
    req.send_bytes(200, "text/plain; version=0.0.4; charset=utf-8", txt.encode("utf-8"))


def _route_integration_test(req: Any) -> None:
    """Tries the typed values; what was left out comes from the saved settings."""
    try:
        body = req.body(allow_empty=True)
        kind = str(body.get("kind") or "").strip().lower()
        secret = {"prusa": "prusaApiKey", "truenas": "truenasApiKey", "windows": "windowsPass"}.get(kind)
        if not secret:
            req.send(400, {"ok": False, "error": "Invalid integration kind"})
            return
        saved = req.service("raw_integrations")
        host = str(body.get("host") or saved.get(f"{kind}Host") or "").strip()
        key = str(body.get("apiKey") or saved.get(secret) or "").strip()
        if kind == "windows":
            port = int(body.get("port") or saved.get("windowsPort") or 22)
            user = str(body.get("user") or saved.get("windowsUser") or "").strip()
            first_host = re.split(r"[,;\s]+", host)[0] if host else ""
            req.send(200, test_integration_connection(kind, first_host, key, port=port, user=user))
        else:
            req.send(200, test_integration_connection(kind, host, key))
    except Exception as exc:
        req.send(200, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET", "/metrics", _route_metrics, None),
    ("POST", "/api/integrations/test", _route_integration_test, None),
]
