"""TrueNAS SCALE hosts in the RMM list (/api/v65/truenas-hosts*): multi-host store, live API telemetry (system/load, pools, apps, virtual machines, disks, alerts, snapshots, replication), site and notes."""
from __future__ import annotations

import html
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

from z9_common import http_get_text, now_iso, read_json, write_json, url_host
from z9_integration_settings import switched_on
from z9_truenas_apps import _host_ports, _portals
from z9_truenas_client import signed_in

_LOCK = threading.RLock()
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}  # host_id -> (ts, detail_dict)
_CACHE_TTL_SEC = 60.0
_SNAPSHOTS = 2000  # the most that are read


def _alert_text(raw: str) -> str:
    """TrueNAS writes its alerts in HTML: the same as lines of text, with a dot before each item of a list."""
    s = re.sub(r"(?i)<li\b[^>]*>", "\n• ", raw)
    s = re.sub(r"(?i)<br\b[^>]*>|</?(?:p|div|ul|ol)\b[^>]*>", "\n", s)
    s = html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", s))
    return "\n".join(line for line in (" ".join(x.split()) for x in s.split("\n")) if line and line != "•")


def _store_path(data_dir: Path) -> Path:
    return data_dir / "truenas_hosts.json"


def _load_store(data_dir: Path) -> dict[str, Any]:
    raw = read_json(_store_path(data_dir), {})
    if not isinstance(raw, dict):
        return {"hosts": [], "meta": {}}
    hosts = [h for h in (raw.get("hosts") or []) if isinstance(h, dict) and h.get("id")]
    meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    return {"hosts": hosts, "meta": meta}


def _save_store(data_dir: Path, store: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, store)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _normalize_base_url(host: str) -> str:
    h = str(host or "").strip().rstrip("/")
    if not h:
        return ""
    if not h.startswith(("http://", "https://")):
        h = f"https://{url_host(h)}"
    return h


def _display_host(url: str) -> str:
    p = urllib.parse.urlparse(url)
    return p.netloc or url.replace("https://", "").replace("http://", "").split("/")[0]


def _configured_hosts(data_dir: Path, saved_settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the primary TrueNAS from Settings (when configured) followed by any additional hosts in truenas_hosts.json."""
    st = _load_store(data_dir)
    meta = st.get("meta") or {}
    out: list[dict[str, Any]] = []

    integ = saved_settings.get("integrations") if isinstance(saved_settings.get("integrations"), dict) else {}
    p_host = str(integ.get("truenasHost") or saved_settings.get("truenasHost") or "").strip()
    p_key = str(integ.get("truenasApiKey") or saved_settings.get("truenasApiKey") or "").strip()
    p_off = bool(integ.get("switchesShown") and not switched_on(integ, "truenas"))
    if p_host and p_key and not p_off:
        pm = meta.get("tn_primary") if isinstance(meta.get("tn_primary"), dict) else {}
        base = _normalize_base_url(p_host)
        out.append({
            "id": "tn_primary",
            "name": str(pm.get("name") or _display_host(base) or "TrueNAS"),
            "host": base,
            "apiKey": p_key,
            "customerId": str(pm.get("customerId") or ""),
            "siteName": str(pm.get("siteName") or ""),
            "notes": str(pm.get("notes") or ""),
            "primary": True,
        })

    for h in st.get("hosts") or []:
        base = _normalize_base_url(str(h.get("host") or ""))
        if not base:
            continue
        out.append({
            "id": str(h["id"]),
            "name": str(h.get("name") or _display_host(base) or h["id"]),
            "host": base,
            "apiKey": str(h.get("apiKey") or ""),
            "customerId": str(h.get("customerId") or ""),
            "siteName": str(h.get("siteName") or ""),
            "notes": str(h.get("notes") or ""),
            "primary": False,
        })
    return out


def _ws_batch_query(base_url: str, api_key: str, methods: list[tuple[str, list[Any]]], timeout: float = 4.0) -> dict[str, Any]:
    """Execute multiple TrueNAS 25.04+ JSON-RPC 2.0 methods over one WebSocket connection (`/api/current`)."""
    results: dict[str, Any] = {}
    ws = signed_in(base_url, api_key, timeout)
    try:
        for n, (method, params) in enumerate(methods, 2):
            try:
                said = ws.ask(n, method, params, timeout)
            except Exception:
                continue
            if not said.get("error"):
                results[method] = said.get("result")
        return results
    finally:
        ws.close()


def _rest_batch_query(base_url: str, api_key: str, timeout: float = 3.5) -> dict[str, Any]:
    """Fallback for TrueNAS SCALE < 25.04 via REST `/api/v2.0/...`."""
    headers = {"Accept": "application/json", **({"Authorization": f"Bearer {api_key}"} if api_key else {})}
    endpoints = (
        ("system.info", "/api/v2.0/system/info"),
        ("pool.query", "/api/v2.0/pool"),
        ("app.query", "/api/v2.0/app"),
        ("vm.query", "/api/v2.0/vm"),
        ("disk.query", "/api/v2.0/disk"),
        ("boot.get_disks", "/api/v2.0/boot/get_disks"),
        ("boot.get_state", "/api/v2.0/boot/get_state"),
        ("alert.list", "/api/v2.0/alert/list"),
        ("zfs.snapshot.query", "/api/v2.0/zfs/snapshot?limit=2000"),
        ("replication.query", "/api/v2.0/replication"),
    )
    results: dict[str, Any] = {}
    first_err: Exception | None = None
    for method, ep in endpoints:
        try:
            raw = http_get_text(f"{base_url}{ep}", headers=headers, timeout_sec=timeout, insecure_ssl=True, secret_to_redact=api_key)
            results[method] = json.loads(raw)
        except Exception as exc:
            if first_err is None:
                first_err = exc
            if method == "app.query":
                try:
                    raw2 = http_get_text(f"{base_url}/api/v2.0/chart/release", headers=headers, timeout_sec=timeout, insecure_ssl=True, secret_to_redact=api_key)
                    results["app.query"] = json.loads(raw2)
                except Exception:
                    pass
    if not results and first_err is not None:
        raise first_err
    return results


_VM_WORDS = ("vmware", "virtualbox", "qemu", "kvm", "bochs", "bhyve", "xen", "parallels", "virtual machine", "openstack", "google compute", "amazon ec2", "hvm domu", "proxmox")


def _form_factor(si: dict[str, Any]) -> str:
    """"VM" or "HW" by the names of the hardware, as the agents tell it. "" when TrueNAS doesn't name it."""
    names = f"{si.get('system_manufacturer') or ''} {si.get('system_product') or ''}".strip().lower()
    return ("VM" if any(w in names for w in _VM_WORDS) else "HW") if names else ""


def _pool(p: dict[str, Any]) -> dict[str, Any]:
    size = int(p.get("size") or 0)
    allocated = int(p.get("allocated") or 0)
    scan = p.get("scan") if isinstance(p.get("scan"), dict) else {}
    status = str(p.get("status") or "UNKNOWN").upper()
    return {
        "name": str(p.get("name") or "pool"),
        "status": status,
        "healthy": bool(p.get("healthy", status == "ONLINE")),
        "sizeBytes": size,
        "usedBytes": allocated,
        "freeBytes": int(p.get("free") or max(0, size - allocated)),
        "usedPct": round((allocated / size) * 100.0, 1) if size > 0 else 0.0,
        "scrubState": str(scan.get("state") or ""),
        "scrubErrors": int(scan.get("errors") or 0),
    }


def _guests(raw: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The virtual machines and containers made in TrueNAS itself, not those of its apps. Each version has its own lists:
    vm.query all of them, virt.instance.query 25.04 and 25.10, container.query the ones after that. None: no answer."""
    answers = [(m, raw[m]) for m in ("vm.query", "virt.instance.query", "container.query") if isinstance(raw.get(m), list)]
    out: list[dict[str, Any]] = []
    for method, rows in answers:
        for g in rows:
            if not isinstance(g, dict):
                continue
            virt, status = method == "virt.instance.query", g.get("status")
            memory = g.get("memory")
            if method == "vm.query":
                cores = math.prod(n if isinstance(n := g.get(k), int) and n > 0 else 1 for k in ("vcpus", "cores", "threads"))
            else:
                cpu = str(g.get("cpu") or "")  # "2" is a number of cores, "0-3" and "1,5" are which ones
                cores = int(cpu) if cpu.isascii() and cpu.isdigit() and len(cpu) < 6 else None
            out.append({
                "name": str(g.get("name") or g.get("id") or ""),
                "kind": "vm" if method == "vm.query" or (virt and g.get("type") == "VM") else "container",
                "state": str((status.get("state") if isinstance(status, dict) else status) or "UNKNOWN").upper(),
                "cores": cores,
                "memoryBytes": (memory if virt else memory * 1048576) if isinstance(memory, int) and memory > 0 else None,
                "ips": [str(a["address"]) for a in g.get("aliases") or [] if isinstance(a, dict) and a.get("address") and a.get("type") == "INET"][:3] if virt else [],
            })
    return sorted(out, key=lambda g: (g["state"] != "RUNNING", g["name"].lower())) if answers else None


def _pool_of_disks(raw: dict[str, Any]) -> dict[str, str]:
    """Disk name -> pool. TrueNAS leaves the pool out of its list of disks; the pools say what they are made of."""
    boot = raw.get("boot.get_disks")
    found = {str(name): "boot-pool" for name in boot} if isinstance(boot, list) else {}

    def walk(vdevs: Any, pool: str, depth: int = 0) -> None:
        for v in vdevs if isinstance(vdevs, list) and depth < 5 else []:
            if isinstance(v, dict):
                if v.get("disk"):
                    found[str(v["disk"])] = pool
                walk(v.get("children"), pool, depth + 1)

    pools = raw.get("pool.query")
    for p in pools if isinstance(pools, list) else []:
        if isinstance(p, dict) and isinstance(p.get("topology"), dict):
            for vdevs in p["topology"].values():  # data, cache, log, spare, special, dedup
                walk(vdevs, str(p.get("name") or ""))
    return found


def _usage(raw: dict[str, Any], physmem: int) -> dict[str, Any]:
    """CPU, memory, ZFS cache and CPU temperature from the reports of the last minutes; None where TrueNAS gave none."""
    newest: dict[str, dict[str, float]] = {}
    for method in ("reporting.get_data", "reporting.netdata_get_data"):
        reports = raw.get(method)
        for rep in reports if isinstance(reports, list) else []:
            if not isinstance(rep, dict) or rep.get("name") in newest:
                continue
            legend = [str(x) for x in rep.get("legend") or []]
            rows = [r for r in rep.get("data") or [] if isinstance(r, list) and len(r) == len(legend) > 1 and isinstance(r[0], (int, float))]
            if rows:
                row = max(rows, key=lambda r: r[0])
                newest[str(rep.get("name"))] = {k: float(v) for k, v in zip(legend[1:], row[1:]) if isinstance(v, (int, float)) and math.isfinite(v)}

    def size(report: str, entry: str) -> int | None:
        n = (newest.get(report) or {}).get(entry)
        # Some versions count in MiB: a number no larger than the memory in MiB can't be bytes.
        return None if not n or n < 0 or not physmem else int(n * 1048576 if n <= physmem / 1048576 else n)

    cpu = (newest.get("cpu") or {}).get("cpu")
    temps = [v for v in (newest.get("cputemp") or {}).values() if 0 < v < 150]
    free = size("memory", "available")
    used = physmem - free if free is not None and free <= physmem else None
    return {
        "cpuPct": round(min(100.0, max(0.0, cpu)), 1) if cpu is not None else None,
        "cpuTempC": round(sum(temps) / len(temps)) if temps else None,
        "memUsedBytes": used,
        "memPct": round(used / physmem * 100.0, 1) if used is not None else None,
        "arcBytes": size("arcsize", "size"),
    }


def _normalize_detail(host_rec: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """Turn raw TrueNAS API payloads into a clean, bounded detail structure for the RMM card."""
    base = host_rec["host"]
    disp_host = _display_host(base)

    # 1. System info & load
    si = raw.get("system.info") if isinstance(raw.get("system.info"), dict) else {}
    loadavg = [round(float(x), 2) for x in (si.get("loadavg") or [])[:3] if isinstance(x, (int, float))]
    system = {
        "hostname": str(si.get("hostname") or host_rec["name"] or disp_host),
        "version": str(si.get("version") or ""),
        "uptimeSeconds": int(si.get("uptime_seconds") or 0),
        "cores": int(si.get("cores") or 0),
        "physmemBytes": int(si.get("physmem") or 0),
        "loadavg": loadavg,
        "product": str(si.get("system_product") or ""),
        "formFactor": _form_factor(si),
        "serial": str(si.get("system_serial") or ""),
        **_usage(raw, int(si.get("physmem") or 0)),
    }

    # 2. Storage pools
    found = raw.get("pool.query")
    pools = [_pool(p) for p in (found if isinstance(found, list) else []) if isinstance(p, dict)]
    boot = raw.get("boot.get_state")  # not among the pools of pool.query

    # 3. Apps
    apps: list[dict[str, Any]] = []
    for a in (raw.get("app.query") or []) if isinstance(raw.get("app.query"), list) else []:
        if not isinstance(a, dict):
            continue
        state = str(a.get("state") or a.get("status") or "UNKNOWN").upper()
        meta = a.get("metadata") if isinstance(a.get("metadata"), dict) else {}
        apps.append({
            "name": str(a.get("name") or a.get("id") or "").strip(),
            "state": state,
            "running": state in ("RUNNING", "ACTIVE", "DEPLOYING"),
            "version": str(a.get("human_version") or a.get("version") or meta.get("app_version") or "").strip(),
            "upgradeAvailable": bool(a.get("upgrade_available", False)),
            "portals": _portals(a)[:3],
            "ports": [f"{hp}->{cp}/{pr}" for hp, cp, pr in _host_ports(a)][:4],
        })

    # 4. Disks & health
    disks: list[dict[str, Any]] = []
    pool_of = _pool_of_disks(raw)
    for d in (raw.get("disk.query") or []) if isinstance(raw.get("disk.query"), list) else []:
        if not isinstance(d, dict):
            continue
        name = str(d.get("name") or d.get("devname") or "")
        disks.append({
            "name": name,
            "model": str(d.get("model") or ""),
            "serial": str(d.get("serial") or ""),
            "sizeBytes": int(d.get("size") or 0),
            "type": str(d.get("type") or ""),
            "pool": str(d.get("pool") or pool_of.get(name) or ""),
            "tempC": d.get("temperature") if isinstance(d.get("temperature"), (int, float)) else None,
        })

    # 5. Active alerts (non-dismissed)
    alerts: list[dict[str, Any]] = []
    for al in (raw.get("alert.list") or []) if isinstance(raw.get("alert.list"), list) else []:
        if not isinstance(al, dict) or al.get("dismissed"):
            continue
        dt_val = al.get("datetime")
        ts_str = ""
        if isinstance(dt_val, dict) and dt_val.get("$date"):
            try:
                ts_str = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(dt_val["$date"]) / 1000.0))
            except Exception:
                ts_str = ""
        elif isinstance(dt_val, str):
            ts_str = dt_val
        alerts.append({
            "level": str(al.get("level") or "INFO").upper(),
            "klass": str(al.get("klass") or ""),
            "text": _alert_text(str(al.get("formatted") or al.get("text") or ""))[:1000],
            "at": ts_str,
        })

    # 6. Snapshots summary
    # TrueNAS 25.10 and newer call it pool.snapshot; without an answer the number is unknown, not 0.
    answer = next((raw[m] for m in ("pool.snapshot.query", "zfs.snapshot.query") if isinstance(raw.get(m), list)), None)
    snaps_raw = [sn for sn in answer or [] if isinstance(sn, dict)]
    by_dataset: dict[str, int] = {}
    newest_snap = max(snaps_raw, key=lambda sn: (int(sn["createtxg"]) if str(sn.get("createtxg") or "").isdigit() else 0, str(sn.get("name") or "")), default={})
    for sn in snaps_raw:
        ds = str(sn.get("dataset") or str(sn.get("name") or "").split("@", 1)[0] or "")
        if ds:
            by_dataset[ds] = by_dataset.get(ds, 0) + 1
    top_datasets = sorted(by_dataset.items(), key=lambda kv: kv[1], reverse=True)[:10]
    snapshots = {
        "total": None if answer is None else len(snaps_raw),
        "more": len(snaps_raw) >= _SNAPSHOTS,
        "latest": str(newest_snap.get("name") or ""),
        "byDataset": [{"dataset": k, "count": v} for k, v in top_datasets],
    }

    # 7. Replication tasks
    replications: list[dict[str, Any]] = []
    for rp in (raw.get("replication.query") or []) if isinstance(raw.get("replication.query"), list) else []:
        if not isinstance(rp, dict):
            continue
        st_obj = rp.get("state") if isinstance(rp.get("state"), dict) else {}
        replications.append({
            "name": str(rp.get("name") or f"task-{rp.get('id', '')}"),
            "direction": str(rp.get("direction") or "").upper(),
            "enabled": bool(rp.get("enabled", True)),
            "state": str(st_obj.get("state") or rp.get("state") or "UNKNOWN").upper(),
            "lastSnapshot": str(st_obj.get("last_snapshot") or ""),
            "error": str(st_obj.get("error") or "")[:200],
        })

    degraded_pools = sum(1 for p in pools if not p["healthy"])
    crit_alerts = sum(1 for a in alerts if a["level"] in ("CRITICAL", "ERROR", "ALERT", "EMERGENCY", "WARNING"))
    return {
        "ok": True,
        "id": host_rec["id"],
        "name": host_rec["name"],
        "host": disp_host,
        "url": base,
        "primary": bool(host_rec.get("primary")),
        "hasApiKey": bool(host_rec.get("apiKey")),
        "customerId": host_rec.get("customerId", ""),
        "siteName": host_rec.get("siteName", ""),
        "notes": host_rec.get("notes", ""),
        "online": True,
        "error": "",
        "lastChecked": now_iso(),
        "system": system,
        "pools": pools,
        "bootPool": _pool({"name": "boot-pool", **boot}) if isinstance(boot, dict) and boot.get("size") else None,
        "apps": apps,
        "guests": _guests(raw),
        "disks": disks,
        "alerts": alerts,
        "snapshots": snapshots,
        "replications": replications,
        "summary": {
            "poolCount": len(pools),
            "degradedPools": degraded_pools,
            "appRunning": sum(1 for a in apps if a["running"]),
            "appTotal": len(apps),
            "diskCount": len(disks),
            "alertCount": len(alerts),
            "warnAlertCount": crit_alerts,
            "snapshotCount": snapshots["total"] or 0,
            "replicationCount": len(replications),
        },
    }


def fetch_truenas_host_detail(
    data_dir: Path,
    saved_settings: dict[str, Any],
    host_id: str,
    refresh: bool = False,
    ws_batch_fn: Any = None,
    rest_batch_fn: Any = None,
) -> dict[str, Any]:
    """Fetch full live telemetry for one TrueNAS host (cached for 60 s unless refresh=True)."""
    hosts = _configured_hosts(data_dir, saved_settings)
    rec = next((h for h in hosts if h["id"] == host_id), None)
    if not rec:
        return {"ok": False, "error_key": "epErrGone", "error": "TrueNAS host not found."}

    now = time.monotonic()
    with _LOCK:
        cached = _CACHE.get(host_id)
        if not refresh and cached and (now - cached[0]) < _CACHE_TTL_SEC:
            # Overlay latest saved metadata (name/site/customer/notes) onto cached telemetry
            return {
                **cached[1],
                "name": rec["name"],
                "customerId": rec["customerId"],
                "siteName": rec["siteName"],
                "notes": rec["notes"],
            }

    ws_fn = ws_batch_fn or _ws_batch_query
    rest_fn = rest_batch_fn or _rest_batch_query
    until = int(time.time())
    reports = [[{"name": n} for n in ("cpu", "memory", "arcsize", "cputemp")], {"start": until - 180, "end": until, "aggregate": True}]
    methods = [
        ("system.info", []),
        ("pool.query", []),
        ("app.query", []),
        ("vm.query", []),
        ("virt.instance.query", []),
        ("container.query", []),
        ("disk.query", []),
        ("boot.get_disks", []),
        ("boot.get_state", []),
        ("alert.list", []),
        ("pool.snapshot.query", [[], {"limit": _SNAPSHOTS, "select": ["name", "dataset", "createtxg"]}]),
        ("zfs.snapshot.query", [[], {"limit": _SNAPSHOTS, "select": ["name", "dataset", "createtxg"]}]),
        ("reporting.get_data", reports),
        ("reporting.netdata_get_data", reports),
        ("replication.query", []),
    ]
    raw: dict[str, Any] = {}
    err = ""
    try:
        raw = ws_fn(rec["host"], rec["apiKey"], methods)
    except Exception as ws_exc:
        try:
            raw = rest_fn(rec["host"], rec["apiKey"])
        except Exception as rest_exc:
            err = str(rest_exc or ws_exc)

    if not raw and err:
        detail = {
            "ok": True,
            "id": rec["id"],
            "name": rec["name"],
            "host": _display_host(rec["host"]),
            "url": rec["host"],
            "primary": bool(rec.get("primary")),
            "hasApiKey": bool(rec.get("apiKey")),
            "customerId": rec["customerId"],
            "siteName": rec["siteName"],
            "notes": rec["notes"],
            "online": False,
            "error": err[:240],
            "lastChecked": now_iso(),
            "system": {"hostname": rec["name"], "version": "", "uptimeSeconds": 0, "cores": 0, "physmemBytes": 0, "loadavg": [], "product": "", "serial": ""},
            "pools": [], "bootPool": None, "apps": [], "guests": None, "disks": [], "alerts": [],
            "snapshots": {"total": 0, "latest": "", "byDataset": []},
            "replications": [],
            "summary": {"poolCount": 0, "degradedPools": 0, "appRunning": 0, "appTotal": 0, "diskCount": 0, "alertCount": 0, "warnAlertCount": 0, "snapshotCount": 0, "replicationCount": 0},
        }
    else:
        detail = _normalize_detail(rec, raw)

    with _LOCK:
        _CACHE[host_id] = (time.monotonic(), detail)
    return detail


def list_truenas_hosts(
    data_dir: Path,
    saved_settings: dict[str, Any],
    refresh: bool = False,
    allowed_customers: set[str] | None = None,
    ws_batch_fn: Any = None,
    rest_batch_fn: Any = None,
) -> dict[str, Any]:
    """List all configured TrueNAS hosts with summary telemetry for the RMM table."""
    hosts = _configured_hosts(data_dir, saved_settings)
    items: list[dict[str, Any]] = []
    for h in hosts:
        if allowed_customers is not None and h.get("customerId") not in allowed_customers:
            continue
        d = fetch_truenas_host_detail(data_dir, saved_settings, h["id"], refresh=refresh, ws_batch_fn=ws_batch_fn, rest_batch_fn=rest_batch_fn)
        if not d.get("ok"):
            continue
        items.append({
            "id": d["id"],
            "name": d["name"],
            "hostname": d["system"]["hostname"],
            "host": d["host"],
            "url": d["url"],
            "primary": d["primary"],
            "hasApiKey": d["hasApiKey"],
            "customerId": d["customerId"],
            "siteName": d["siteName"],
            "notes": d["notes"],
            "online": d["online"],
            "error": d["error"],
            "lastChecked": d["lastChecked"],
            "version": d["system"]["version"],
            "loadavg": d["system"]["loadavg"],
            "physmemBytes": d["system"]["physmemBytes"],
            "cores": d["system"]["cores"],
            "formFactor": d["system"].get("formFactor", ""),
            "cpuPct": d["system"].get("cpuPct"),
            "memPct": d["system"].get("memPct"),
            **d["summary"],
        })
    return {"ok": True, "hosts": items, "count": len(items)}


def save_truenas_host(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    """Create or update a TrueNAS host (or update customer/site/notes on tn_primary)."""
    hid = str(payload.get("id") or "").strip()[:48]
    with _LOCK:
        st = _load_store(data_dir)
        if hid == "tn_primary":
            meta = st.setdefault("meta", {})
            cur = dict(meta.get("tn_primary") or {})
            if "name" in payload and str(payload.get("name") or "").strip():
                cur["name"] = str(payload["name"]).strip()[:80]
            if "customerId" in payload:
                cur["customerId"] = str(payload.get("customerId") or "").strip()[:64]
            if "siteName" in payload:
                cur["siteName"] = str(payload.get("siteName") or "").strip()[:80]
            if "notes" in payload:
                cur["notes"] = str(payload.get("notes") or "")[:4000]
            meta["tn_primary"] = cur
            _save_store(data_dir, st)
            return {"ok": True, "id": "tn_primary", **cur}

        hosts = st.setdefault("hosts", [])
        existing = next((h for h in hosts if h["id"] == hid), None) if hid else None
        raw_host = str(payload.get("host") if "host" in payload else (existing.get("host") if existing else "")).strip()
        base = _normalize_base_url(raw_host)
        if not base:
            return {"ok": False, "error_key": "tnErrHost", "error": "TrueNAS host address is required."}
        raw_key = str(payload.get("apiKey") or "").strip()
        if raw_key in ("", "__KEEP__") and existing:
            api_key = str(existing.get("apiKey") or "")
        else:
            api_key = raw_key
        if raw_key in ("", "__KEEP__") and existing and base != _normalize_base_url(str(existing.get("host") or "")):
            api_key = ""  # the saved key belongs to the old address: whoever changes that has to know the key
        if not api_key:
            return {"ok": False, "error_key": "tnErrKey", "error": "TrueNAS API key is required."}

        new_id = existing["id"] if existing else f"tn_{secrets.token_hex(5)}"
        rec = {
            "id": new_id,
            "name": str(payload.get("name") if "name" in payload else (existing.get("name") if existing else "")).strip()[:80] or _display_host(base),
            "host": base,
            "apiKey": api_key,
            "customerId": str(payload.get("customerId") if "customerId" in payload else (existing.get("customerId") if existing else "")).strip()[:64],
            "siteName": str(payload.get("siteName") if "siteName" in payload else (existing.get("siteName") if existing else "")).strip()[:80],
            "notes": str(payload.get("notes") if "notes" in payload else (existing.get("notes") if existing else ""))[:4000],
            "updatedAt": now_iso(),
        }
        hosts[:] = [h for h in hosts if h["id"] != new_id] + [rec]
        _save_store(data_dir, st)
        _CACHE.pop(new_id, None)
        return {"ok": True, "host": {k: v for k, v in rec.items() if k != "apiKey"}, "hasApiKey": True}


def delete_truenas_host(data_dir: Path, host_id: str) -> dict[str, Any]:
    hid = str(host_id or "").strip()
    if hid == "tn_primary":
        return {"ok": False, "error_key": "tnErrPrimaryDel", "error": "The primary TrueNAS host is configured under Settings → Servers, NAS & Homelab."}
    with _LOCK:
        st = _load_store(data_dir)
        hosts = st.get("hosts") or []
        nxt = [h for h in hosts if h.get("id") != hid]
        if len(nxt) == len(hosts):
            return {"ok": False, "error_key": "epErrGone", "error": "TrueNAS host not found."}
        st["hosts"] = nxt
        _save_store(data_dir, st)
        _CACHE.pop(hid, None)
    return {"ok": True, "deleted": hid}


# --- HTTP routes ---------------------------------------------------------------------------------------------------

def _customer_scope(req: Any) -> set[str] | None:
    from z9_rmm_agent import rmm_group_customer_scope
    sc = rmm_group_customer_scope(req.data_dir, req.group())
    return set(sc) if sc is not None else None


def _may_touch(req: Any, host_id: str = "") -> bool:
    """Answers 403 and returns False when the role is limited to some customers and the saved host is not one of theirs."""
    sc = _customer_scope(req)
    if sc is None or not host_id:
        return True
    host = next((h for h in _configured_hosts(req.data_dir, req.settings()) if h["id"] == host_id), None)
    if host is None or host["customerId"] in sc:
        return True
    req.send(403, {"ok": False, "error_key": "epErrScope", "error": "Your role may not manage this customer's TrueNAS host."})
    return False


def _route_list(req: Any) -> None:
    refresh = str(req.query("refresh") or "").strip().lower() in ("1", "true", "yes")
    req.send(200, list_truenas_hosts(req.data_dir, req.settings(), refresh=refresh, allowed_customers=_customer_scope(req)))


def _route_detail(req: Any) -> None:
    hid = str(req.query("id") or "").strip()
    refresh = str(req.query("refresh") or "").strip().lower() in ("1", "true", "yes")
    if not _may_touch(req, hid):
        return
    res = fetch_truenas_host_detail(req.data_dir, req.settings(), hid, refresh=refresh)
    req.send(200 if res.get("ok") else 404, res)


def _route_save(req: Any) -> None:
    from z9_rmm_agent import check_rmm_permission, rmm_permission_error
    ok, err = check_rmm_permission(req.data_dir, req.group(), "rmm_agent_admin")
    if not ok:
        req.send(403, rmm_permission_error(err))
        return
    body = req.body()
    if not _may_touch(req, str(body.get("id") or "").strip()):
        return
    sc = _customer_scope(req)
    if sc is not None and str(body.get("customerId") or "") not in sc:
        req.send(403, {"ok": False, "error_key": "epErrScope", "error": "Your role is limited to specific customers."})
        return
    req.send_result(save_truenas_host(req.data_dir, body))


def _route_delete(req: Any) -> None:
    from z9_rmm_agent import check_rmm_permission, rmm_permission_error
    ok, err = check_rmm_permission(req.data_dir, req.group(), "rmm_agent_admin")
    if not ok:
        req.send(403, rmm_permission_error(err))
        return
    hid = str(req.body().get("id") or "").strip()
    if _may_touch(req, hid):
        req.send_result(delete_truenas_host(req.data_dir, hid))


ROUTES = [
    ("GET",  "/api/v65/truenas-hosts",        _route_list,   "rmm"),
    ("GET",  "/api/v65/truenas-hosts/detail", _route_detail, "rmm"),
    ("POST", "/api/v65/truenas-hosts/save",   _route_save,   "rmm", "settings:write"),
    ("POST", "/api/v65/truenas-hosts/delete", _route_delete, "rmm", "settings:write"),
]
