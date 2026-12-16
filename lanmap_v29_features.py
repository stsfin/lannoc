#!/usr/bin/env python3
"""
LAN NOC v2.9.0 Backend Features (zero-dependency Python 3.12 stdlib):
1. TrueNAS SCALE Storage Pool & ZFS Health (/api/v29/truenas-pools)
2. Home Assistant Live Power Sensors for Rack Designer (/api/v29/ha-power-sensors)
3. Custom Map Annotations & Wall-Jack Sticky Notes (/api/v29/annotations)
4. Port-Change & New-Service Diff Baseline Alerts (/api/v29/port-baseline)
5. Shareable Read-Only Dashboard Profiles (/api/v29/profiles)
6. Dynamic Ansible Inventory Export (.json & .ini) (/api/v29/ansible/inventory)
"""

from __future__ import annotations

import json
import re
import ssl
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 1. TrueNAS SCALE Storage Pool & ZFS Health
# ---------------------------------------------------------------------------

def fetch_truenas_pools(settings: dict[str, Any], ws_call_fn: Any = None, timeout: float = 5.0) -> dict[str, Any]:
    """Fetch ZFS storage pools from TrueNAS SCALE (WebSocket JSON-RPC 2.0 + REST fallback)."""
    integ = settings.get("integrations") if isinstance(settings.get("integrations"), dict) else {}
    host = str(integ.get("truenasHost") or settings.get("truenasHost") or "").strip()
    api_key = str(integ.get("truenasApiKey") or settings.get("truenasApiKey") or "").strip()
    if not host or not api_key:
        return {"ok": False, "configured": False, "pools": [], "error": "TrueNAS not configured"}

    raw_pools: Any = None
    err_msg = ""

    # Try WebSocket JSON-RPC (TrueNAS SCALE 25.04+) first if helper provided
    if callable(ws_call_fn):
        try:
            ws_base = host if host.startswith(("http://", "https://")) else f"https://{host}"
            raw_pools = ws_call_fn(ws_base.rstrip("/"), api_key, "pool.query", [])
        except Exception as exc:
            err_msg = str(exc)

    # Fallback: REST /api/v2.0/pool
    if not isinstance(raw_pools, list):
        base = host if host.startswith(("http://", "https://")) else f"https://{host}"
        base = base.rstrip("/")
        ctx = ssl._create_unverified_context()
        for scheme_base in (base, base.replace("https://", "http://") if base.startswith("https://") else base):
            try:
                req = urllib.request.Request(
                    f"{scheme_base}/api/v2.0/pool",
                    headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    parsed = json.loads(resp.read().decode("utf-8", errors="replace"))
                    if isinstance(parsed, list):
                        raw_pools = parsed
                        break
            except Exception as exc:
                err_msg = str(exc)

    if not isinstance(raw_pools, list):
        return {"ok": False, "configured": True, "host": host, "pools": [], "error": err_msg or "Unable to query TrueNAS pools"}

    pools: list[dict[str, Any]] = []
    for p in raw_pools:
        if not isinstance(p, dict):
            continue
        size = int(p.get("size") or 0)
        allocated = int(p.get("allocated") or 0)
        free = int(p.get("free") or max(0, size - allocated))
        used_pct = round((allocated / size) * 100.0, 1) if size > 0 else 0.0
        scan = p.get("scan") if isinstance(p.get("scan"), dict) else {}
        status = str(p.get("status") or "UNKNOWN").upper()
        healthy = bool(p.get("healthy", status == "ONLINE"))
        pools.append({
            "id": p.get("id"),
            "name": str(p.get("name") or "pool"),
            "status": status,
            "healthy": healthy,
            "sizeBytes": size,
            "usedBytes": allocated,
            "freeBytes": free,
            "usedPct": used_pct,
            "scrubState": str(scan.get("state") or ""),
            "scrubErrors": int(scan.get("errors") or 0),
        })

    return {
        "ok": True,
        "configured": True,
        "host": host,
        "pools": pools,
        "checkedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


# ---------------------------------------------------------------------------
# 2. Home Assistant Live Power Sensors (W / kW) for Rack Designer
# ---------------------------------------------------------------------------

def ha_url_and_token(settings: dict[str, Any]) -> tuple[str, str]:
    """Home Assistant base URL and token as Settings stores them (homeAssistant.host/port/https/token).
    The rack features read a `url` / `haUrl` key that is never written, so they always said "not configured"."""
    ha = settings.get("homeAssistant") if isinstance(settings.get("homeAssistant"), dict) else {}
    token = str(ha.get("token") or settings.get("haToken") or "").strip()
    url = str(ha.get("url") or settings.get("haUrl") or "").strip().rstrip("/")
    host = str(ha.get("host") or "").strip()
    if not url and host:
        if host.startswith(("http://", "https://")):
            url = host.rstrip("/")
        else:
            h = f"[{host}]" if ":" in host and not host.startswith("[") else host
            try:
                port = int(ha.get("port") or 8123)
            except (TypeError, ValueError):
                port = 8123
            url = f"{'https' if ha.get('https') else 'http'}://{h}:{port}"
    return url, token


def fetch_ha_power_sensors(settings: dict[str, Any], timeout: float = 4.5) -> dict[str, Any]:
    """Query Home Assistant /api/states for power-monitoring sensors (Watts / kW)."""
    url, token = ha_url_and_token(settings)
    if not url or not token:
        return {"ok": False, "configured": False, "sensors": [], "error": "Home Assistant not configured"}
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    try:
        req = urllib.request.Request(
            f"{url}/api/states",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            states = json.loads(resp.read().decode("utf-8", errors="replace"))
        sensors: list[dict[str, Any]] = []
        if isinstance(states, list):
            for st in states:
                if not isinstance(st, dict):
                    continue
                eid = str(st.get("entity_id") or "")
                if not eid.startswith("sensor."):
                    continue
                attrs = st.get("attributes") if isinstance(st.get("attributes"), dict) else {}
                unit = str(attrs.get("unit_of_measurement") or "").strip()
                dcls = str(attrs.get("device_class") or "").strip().lower()
                if unit not in ("W", "kW", "w", "kw") and dcls != "power":
                    continue
                try:
                    val = float(st.get("state"))
                except (TypeError, ValueError):
                    continue
                watts = val * 1000.0 if unit.lower() == "kw" else val
                if watts < 0 or watts > 50000:
                    continue
                sensors.append({
                    "entityId": eid,
                    "name": str(attrs.get("friendly_name") or eid)[:80],
                    "watts": round(watts, 1),
                })
        sensors.sort(key=lambda x: x["name"].lower())
        return {"ok": True, "configured": True, "sensors": sensors[:150]}
    except Exception as exc:
        return {"ok": False, "configured": True, "sensors": [], "error": str(exc)}


# ---------------------------------------------------------------------------
# 3. Custom Map Annotations & Wall-Jack Sticky Notes
# ---------------------------------------------------------------------------

_ann_lock = threading.Lock()


def _ann_file(data_dir: Path) -> Path:
    return data_dir / "annotations.json"


def load_annotations(data_dir: Path) -> list[dict[str, Any]]:
    with _ann_lock:
        fp = _ann_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list):
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return []


def save_annotations(data_dir: Path, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, it in enumerate(items if isinstance(items, list) else []):
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:240]
        if not text:
            continue
        try:
            x = int(round(float(it.get("x") or 100)))
            y = int(round(float(it.get("y") or 100)))
        except (TypeError, ValueError):
            x, y = 100, 100
        kind = str(it.get("kind") or "note").lower()
        if kind not in ("note", "jack", "warning"):
            kind = "note"
        clean.append({
            "id": str(it.get("id") or f"ann-{int(time.time() * 1000)}-{idx}")[:48],
            "x": x,
            "y": y,
            "text": text,
            "kind": kind,
            "color": str(it.get("color") or "#f59e0b")[:24],
        })
    with _ann_lock:
        _ann_file(data_dir).write_text(json.dumps(clean[:100], indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 4. Port-Change & New-Service Diff Baseline
# ---------------------------------------------------------------------------

_port_lock = threading.Lock()


def _port_baseline_file(data_dir: Path) -> Path:
    return data_dir / "port_baseline.json"


def _extract_node_ports(topology: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for n in (topology.get("nodes") or []):
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "")
        if not nid:
            continue
        ports: set[int] = set()
        for p in (n.get("ports") or []):
            try:
                pv = int(p.get("port") if isinstance(p, dict) else p)
                if 1 <= pv <= 65535:
                    ports.add(pv)
            except (TypeError, ValueError):
                pass
        for s in (n.get("services") or []):
            if isinstance(s, dict) and s.get("port"):
                try:
                    pv = int(s["port"])
                    if 1 <= pv <= 65535:
                        ports.add(pv)
                except (TypeError, ValueError):
                    pass
        if ports:
            out[nid] = {
                "label": str(n.get("label") or nid),
                "ip": str((n.get("ips") or [n.get("ip") or ""])[0] or ""),
                "ports": sorted(ports),
            }
    return out


def save_port_baseline(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    snap = {
        "savedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "devices": _extract_node_ports(topology),
    }
    with _port_lock:
        _port_baseline_file(data_dir).write_text(json.dumps(snap, indent=2), encoding="utf-8")
    return snap


def compute_port_diff(data_dir: Path, topology: dict[str, Any]) -> dict[str, Any]:
    current = _extract_node_ports(topology)
    with _port_lock:
        fp = _port_baseline_file(data_dir)
        baseline = None
        if fp.is_file():
            try:
                baseline = json.loads(fp.read_text(encoding="utf-8-sig"))
            except Exception:
                baseline = None

    if not isinstance(baseline, dict) or not isinstance(baseline.get("devices"), dict):
        return {
            "ok": True,
            "hasBaseline": False,
            "savedAt": "",
            "trackedDevices": len(current),
            "changes": [],
        }

    base_devs = baseline["devices"]
    changes: list[dict[str, Any]] = []
    for nid, cur in current.items():
        cur_set = set(cur["ports"])
        prev_set = set((base_devs.get(nid) or {}).get("ports") or [])
        added = sorted(cur_set - prev_set)
        removed = sorted(prev_set - cur_set)
        if added or removed:
            changes.append({
                "nodeId": nid,
                "label": cur["label"],
                "ip": cur["ip"],
                "addedPorts": added,
                "removedPorts": removed,
            })

    return {
        "ok": True,
        "hasBaseline": True,
        "savedAt": str(baseline.get("savedAt") or ""),
        "trackedDevices": len(current),
        "changes": changes,
    }


# ---------------------------------------------------------------------------
# 5. Shareable Read-Only Dashboard Profiles
# ---------------------------------------------------------------------------

_prof_lock = threading.Lock()
ALL_TABS = ("map", "table", "rack", "ipam", "zigbee", "services", "stats", "settings")


def _profiles_file(data_dir: Path) -> Path:
    return data_dir / "dashboard_profiles.json"


def _default_profiles() -> list[dict[str, Any]]:
    return [
        {
            "id": "family",
            "name": "Family / Guest Status",
            "tabs": ["map", "zigbee", "stats"],
            "readOnly": True,
            "defaultTab": "map",
        },
        {
            "id": "noc-wallboard",
            "name": "NOC Operations (Read-Only)",
            "tabs": ["map", "rack", "services", "stats"],
            "readOnly": True,
            "defaultTab": "stats",
        },
    ]


def load_profiles(data_dir: Path) -> list[dict[str, Any]]:
    with _prof_lock:
        fp = _profiles_file(data_dir)
        if fp.is_file():
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(raw, list) and raw:
                    return [x for x in raw if isinstance(x, dict)]
            except Exception:
                pass
        return _default_profiles()


def save_profiles(data_dir: Path, profiles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for idx, p in enumerate(profiles if isinstance(profiles, list) else []):
        if not isinstance(p, dict):
            continue
        pid = re.sub(r"[^a-z0-9_-]", "", str(p.get("id") or f"profile-{idx + 1}").lower())[:32] or f"profile-{idx + 1}"
        name = str(p.get("name") or pid).strip()[:64]
        tabs = [t for t in (p.get("tabs") or ["map"]) if t in ALL_TABS]
        if not tabs:
            tabs = ["map"]
        def_tab = str(p.get("defaultTab") or tabs[0])
        if def_tab not in tabs:
            def_tab = tabs[0]
        clean.append({
            "id": pid,
            "name": name,
            "tabs": tabs,
            "readOnly": bool(p.get("readOnly", True)),
            "defaultTab": def_tab,
        })
    if not clean:
        clean = _default_profiles()
    with _prof_lock:
        _profiles_file(data_dir).write_text(json.dumps(clean[:20], indent=2), encoding="utf-8")
    return clean


# ---------------------------------------------------------------------------
# 6. Dynamic Ansible Inventory Export (.json & .ini)
# ---------------------------------------------------------------------------

def _safe_group(s: str) -> str:
    g = re.sub(r"[^a-z0-9_]", "_", str(s or "").strip().lower())
    g = re.sub(r"_+", "_", g).strip("_")
    return g or "ungrouped"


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
        host_key = re.sub(r"[^a-zA-Z0-9._-]", "_", str(n.get("label") or n.get("id") or ip).strip())[:64] or ip
        if host_key in hostvars:
            host_key = f"{host_key}_{ip.split('.')[-1]}"
        hostvars[host_key] = {
            "ansible_host": ip,
            "lanmap_id": str(n.get("id") or ""),
            "lanmap_category": str(n.get("category") or ""),
            "lanmap_room": str(n.get("room") or ""),
            "lanmap_mac": str(n.get("mac") or ""),
            "lanmap_vendor": str(n.get("vendor") or ""),
            "lanmap_online": bool(n.get("online", True)),
        }
        ans = n.get("ansible") if isinstance(n.get("ansible"), dict) else {}
        if ans.get("user"):
            hostvars[host_key]["ansible_user"] = str(ans["user"]).strip()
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
        "# Generated by LAN NOC Dynamic Ansible Inventory",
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
                extras.append(f"ansible_user={hv['ansible_user']}")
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
