"""Z9 Control Center core features: config backup schedules, GitHub update checker,
config migration bundle, UI profiles, and Ansible inventory builder.

Compatibility re-exports for features split into dedicated modules:
- modules/integrations/lannoc_device_poll.py
- modules/security/lannoc_syslog_traps.py
- modules/map/lannoc_network_tools.py
- modules/integrations/lannoc_containers.py
- modules/map/lannoc_rack_wol.py
- modules/security/lannoc_net_audit.py
- modules/map/lannoc_health_history.py
- modules/integrations/lannoc_dns_ha_truenas.py
- modules/automation/lannoc_incident_log.py
"""
from __future__ import annotations

import base64
import collections
import concurrent.futures
import datetime
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
import lannoc_config_backup as _cfgstore
from lannoc_noc_features import backup_device_config, diff_config_backups

from lannoc_device_poll import (  # noqa: F401
    _mask_secret,
    get_vendor_configs,
    get_vendor_live_state,
    poll_all_vendor_configs,
    save_vendor_configs,
)
from lannoc_syslog_traps import (  # noqa: F401
    _SYSLOG_LOCK,
    _SYSLOG_SEV_NAMES,
    _SYSLOG_STATE,
    _SYSLOG_STOP,
    _SYSLOG_THREADS,
    _append_syslog_event,
    _parse_snmp_trap_packet,
    _parse_syslog_packet,
    clear_syslog_traps,
    emit_test_syslog_trap,
    get_syslog_trap_state,
    start_syslog_trap_listeners,
    stop_syslog_trap_listeners,
)
from lannoc_network_tools import (  # noqa: F401
    _parse_iso_date,
    analyze_dhcp_and_dns,
    analyze_firmware_eol,
    build_expiry_calendar,
    run_iperf3_test,
    run_mesh_latency,
    trace_node_path,
)
from lannoc_containers import (  # noqa: F401
    _UnixHTTPConnection,
    _fetch_single_docker,
    fetch_docker_containers,
    fetch_k8s_pods,
    fetch_truenas_apps,
)
from lannoc_rack_wol import (  # noqa: F401
    _default_cabinets,
    _rack_file,
    _wol_file,
    evaluate_due_wol_schedules,
    load_rack_cabinets,
    load_wol_config,
    save_rack_cabinets,
    save_wol_config,
)
from lannoc_net_audit import (  # noqa: F401
    NetFlowCollector,
    RISKY_PORTS,
    _extract_node_ports,
    _parse_wg_dump,
    _port_baseline_file,
    _port_lock,
    compute_isp_sla,
    compute_port_diff,
    compute_vlan_and_nat_audit,
    discover_tailscale_peers,
    discover_wireguard_peers,
    get_vpn_overlay,
    save_port_baseline,
)
from lannoc_health_history import (  # noqa: F401
    _ann_file,
    _ann_lock,
    _dev_hist_path,
    _hist_lock,
    _load_dev_hist,
    _save_dev_hist,
    compute_health_score,
    get_device_history,
    load_annotations,
    record_topology_changes,
    save_annotations,
)
from lannoc_dns_ha_truenas import (  # noqa: F401
    _dns_cache,
    _dns_cache_lock,
    _fetch_adguard,
    _fetch_pihole,
    _http_json,
    fetch_dns_blocker_stats,
    fetch_ha_power_sensors,
    fetch_truenas_pools,
    ha_url_and_token,
)
from lannoc_incident_log import (  # noqa: F401
    _incidents_file,
    _incidents_lock,
    _load_incidents_raw,
    _parse_iso_ts,
    _save_incidents_raw,
    close_resolved_incidents,
    delete_incident,
    save_incident,
    sync_incidents_from_history,
)

# ---------------------------------------------------------------------------
# 5. Automated Scheduled Config Backups + Drift Alerts
# ---------------------------------------------------------------------------
def get_config_schedules(data_dir: Path, include_secrets: bool = False) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "config_schedules.json", [])
    if not isinstance(rows, list):
        return []
    if include_secrets:
        return rows
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        item = dict(r)
        if item.get("password"):
            item["passwordMasked"] = _mask_secret(item["password"])
            item["password"] = ""
        out.append(item)
    return out


def save_config_schedules(data_dir: Path, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    existing = {str(x.get("id")): x for x in get_config_schedules(data_dir, include_secrets=True) if isinstance(x, dict) and x.get("id")}
    cleaned: list[dict[str, Any]] = []
    for r in incoming or []:
        if not isinstance(r, dict):
            continue
        sid = str(r.get("id") or secrets.token_hex(4))
        prev = existing.get(sid, {})
        cleaned.append({
            "id": sid,
            "nodeId": str(r.get("nodeId") or ""),
            "ip": str(r.get("ip") or ""),
            "kind": str(r.get("kind") or "routeros_rest"),
            "username": str(r.get("username") or "admin"),
            "password": str(r.get("password") or "") or str(prev.get("password") or ""),
            "port": int(r.get("port") or 22),
            "intervalHours": max(1, min(720, int(r.get("intervalHours") or 24))),
            "alertOnDrift": bool(r.get("alertOnDrift", True)),
            "enabled": bool(r.get("enabled", True)),
            "lastRunTs": prev.get("lastRunTs", 0),
            "lastFile": prev.get("lastFile", ""),
            "lastHash": prev.get("lastHash", ""),
        })
    _write_json(data_dir / "config_schedules.json", cleaned)
    return get_config_schedules(data_dir, include_secrets=False)


def run_due_config_backups(data_dir: Path, alert_cb: Callable[[str, str, str, str, str], None] | None = None) -> dict[str, Any]:
    rows = get_config_schedules(data_dir, include_secrets=True)
    now = time.time()
    ran = 0
    drifts = 0
    changed_any = False
    for r in rows:
        if not r.get("enabled", True):
            continue
        interval_sec = int(r.get("intervalHours") or 24) * 3600
        if now - float(r.get("lastRunTs") or 0) < interval_sec:
            continue
        res = backup_device_config(
            data_dir,
            r.get("nodeId", ""),
            r.get("ip", ""),
            r.get("kind", "routeros_rest"),
            r.get("username", "admin"),
            r.get("password", ""),
            int(r.get("port") or 22),
        )
        r["lastRunTs"] = int(now)
        changed_any = True
        if res.get("ok"):
            ran += 1
            # Same folder rule as the backup itself (it used to keep dots here, so devices whose id
            # had a dot were never found and their drift alerts never fired).
            nid_clean = str(res.get("nodeId") or "")
            new_hash = _cfgstore.snapshot_hash(data_dir, nid_clean, res["file"])
            if new_hash:
                old_hash = r.get("lastHash", "")
                if old_hash and old_hash != new_hash:
                    drifts += 1
                    if r.get("alertOnDrift", True) and alert_cb:
                        alert_cb(
                            "baseline_drift",
                            r.get("nodeId", nid_clean),
                            f"Config Drift: {r.get('ip')}",
                            f"Running configuration changed on {r.get('ip')} ({res['file']})",
                            _now_iso(),
                        )
                r["lastHash"] = new_hash
                r["lastFile"] = res["file"]
    if changed_any:
        _write_json(data_dir / "config_schedules.json", rows)
    return {"ok": True, "ran": ran, "drifts": drifts}



# ---------------------------------------------------------------------------
# 5. In-App GitHub Release Update Checker
# ---------------------------------------------------------------------------
_update_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(tag or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def check_github_update(current_version: str, force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _update_cache["data"] and (now - _update_cache["ts"]) < 1800:
        res = dict(_update_cache["data"])
        res["currentVersion"] = current_version
        res["updateAvailable"] = _parse_semver(res.get("latestVersion", "")) > _parse_semver(current_version)
        return res

    url = "https://api.github.com/repos/stsfin/lannoc/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LAN-NOC/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            rel = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(rel.get("tag_name") or "").lstrip("v")
        assets = rel.get("assets") if isinstance(rel.get("assets"), list) else []
        win_url = ""
        for a in assets:
            if isinstance(a, dict) and str(a.get("name") or "").lower().endswith(".exe"):
                win_url = str(a.get("browser_download_url") or "")
                break
        data = {
            "ok": True,
            "currentVersion": current_version,
            "latestVersion": tag,
            "updateAvailable": _parse_semver(tag) > _parse_semver(current_version),
            "releaseName": str(rel.get("name") or f"v{tag}"),
            "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
            "publishedAt": str(rel.get("published_at") or ""),
            "notes": str(rel.get("body") or "")[:1500],
            "windowsInstallerUrl": win_url,
        }
        _update_cache["ts"] = now
        _update_cache["data"] = data
        return data
    except Exception as exc:
        return {
            "ok": False,
            "currentVersion": current_version,
            "latestVersion": current_version,
            "updateAvailable": False,
            "error": str(exc),
        }



# ---------------------------------------------------------------------------
# 3. One-Click Config Export / Import Migration Bundle
# ---------------------------------------------------------------------------
SECRET_KEY_TOKENS = ("pass", "password", "secret", "token", "apikey", "api_key", "key", "webhook", "hash", "salt", "community", "credential", "cookie", "dsn")


def _is_secret(name: Any) -> bool:
    return any(tok in str(name).lower() for tok in SECRET_KEY_TOKENS)


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            if _is_secret(k) and isinstance(v, str) and v:
                out[k] = ""
            else:
                out[k] = _strip_secrets(v)
        return out
    if isinstance(obj, list):
        return [_strip_secrets(x) for x in obj]
    return obj


def export_config_bundle(
    app_version: str,
    topo: dict[str, Any],
    settings: dict[str, Any],
    data_dir: Path,
    include_secrets: bool = False,
) -> dict[str, Any]:
    racks_p = Path(data_dir) / "racks.json"
    wol_p = Path(data_dir) / "wol-automation.json"
    racks = json.loads(racks_p.read_text(encoding="utf-8")) if racks_p.is_file() else None
    wol = json.loads(wol_p.read_text(encoding="utf-8")) if wol_p.is_file() else None
    safe_settings = dict(settings) if include_secrets else _strip_secrets(settings)
    return {
        "ok": True,
        "format": "lan-noc-bundle-v1",
        "version": app_version,
        "exportedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "includesSecrets": bool(include_secrets),
        "topology": topo,
        "settings": safe_settings,
        "racks": racks,
        "wolAutomation": wol,
    }


def _fill_secrets(new: Any, old: Any) -> Any:
    """new with the secrets that are empty in it taken from old: at any depth, and in lists from the entry with the same id
    or else the same address and name."""
    if isinstance(new, dict) and isinstance(old, dict):
        return {k: old[k] if v == "" and _is_secret(k) and old.get(k) else _fill_secrets(v, old.get(k)) for k, v in new.items()}
    if isinstance(new, list) and isinstance(old, list):
        entries = [x for x in old if isinstance(x, dict)]

        def match(item: dict[str, Any]) -> dict[str, Any] | None:
            if item.get("id"):
                return next((x for x in entries if x.get("id") == item["id"]), None)
            who = [item.get(k) for k in ("host", "ip", "url", "target", "name")]
            return next((x for x in entries if any(who) and [x.get(k) for k in ("host", "ip", "url", "target", "name")] == who), None)
        return [_fill_secrets(x, match(x)) if isinstance(x, dict) else x for x in new]
    return new


def merge_bundle_settings(current: dict[str, Any], imported: dict[str, Any]) -> None:
    """Puts the settings of a bundle into the current ones. A bundle exported without secrets has them empty: those that are
    saved here stay."""
    for k, v in imported.items():
        if v == "" and _is_secret(k) and current.get(k):
            continue
        if isinstance(v, dict) and isinstance(current.get(k), dict):
            merged = dict(current[k])
            merged.update({sk: sv for sk, sv in _fill_secrets(v, current[k]).items() if sv != "" or sk not in merged})
            current[k] = merged
        else:
            current[k] = _fill_secrets(v, current.get(k))


def validate_and_extract_bundle(bundle: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, Any]:
    if not isinstance(bundle, dict):
        raise ValueError("Invalid bundle payload")
    topo = bundle.get("topology") if isinstance(bundle.get("topology"), dict) and isinstance(bundle["topology"].get("nodes"), list) else None
    settings = bundle.get("settings") if isinstance(bundle.get("settings"), dict) else None
    racks = bundle.get("racks") if isinstance(bundle.get("racks"), (dict, list)) else None
    wol = bundle.get("wolAutomation") if isinstance(bundle.get("wolAutomation"), dict) else None
    if topo is None and settings is None:
        raise ValueError("Bundle must contain topology and/or settings")
    return topo, settings, racks, wol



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
            if host_key in hostvars:  # same name and same last number in another subnet
                host_key = f"{host_key}_{re.sub(r'[^0-9A-Za-z]', '_', ip)}"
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
