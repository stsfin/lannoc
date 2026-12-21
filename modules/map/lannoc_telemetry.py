"""Z9 Control Center Telemetry: IPAM calculator, stale IP finder, DNS zone export,
and compatibility re-exports for features split into dedicated modules:
- modules/map/lannoc_netflow_switch.py
- modules/map/lannoc_rack_env_power.py
- modules/automation/lannoc_isp_multiwan.py
- modules/integrations/lannoc_cloud_backup.py
- modules/map/lannoc_demo_replay.py
- modules/security/lannoc_pcap_ca.py
- modules/rmm/lannoc_app_patching.py
"""
from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import html
import html as html_lib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import now_iso, read_json, write_json


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

from lannoc_netflow_switch import (  # noqa: F401
    _PROTO_NAMES,
    _nf_lock,
    _nf_sockets,
    _nf_state,
    _nf_stop,
    _parse_netflow_v5,
    _port_actions_file,
    _record_flow,
    _subnet24,
    _udp_listener_loop,
    execute_switch_port_action,
    get_netflow_matrix,
    ingest_netflow_sample,
    list_switch_port_actions,
    start_netflow_collector,
    stop_netflow_collector,
)
from lannoc_rack_env_power import (  # noqa: F401
    _evaluate_sensor_status,
    _rack_env_file,
    analyze_rack_redundancy,
    delete_rack_env_sensor,
    get_rack_env_sensors,
    poll_rack_env_sensors,
    save_rack_env_sensor,
)
from lannoc_isp_multiwan import (  # noqa: F401
    DEFAULT_MULTI_WAN,
    _DEFAULT_ISP_SLA,
    _classify_hop,
    _isp_sla_file,
    _now_iso_wan,
    _tcp_probe_once,
    build_isp_evidence_pack_csv,
    build_isp_evidence_pack_html,
    capture_isp_evidence_probe,
    get_bufferbloat_history,
    get_isp_sla_config,
    get_last_wan_traceroute,
    get_multi_wan_config,
    grade_bufferbloat,
    probe_multi_wan,
    record_bufferbloat_sample,
    run_wan_traceroute,
    save_isp_sla_config,
    save_multi_wan_config,
)
from lannoc_cloud_backup import (  # noqa: F401
    _DEFAULT_CLOUD_BACKUP,
    _cloud_backup_file,
    _cloud_sched_started,
    _record_backup_run,
    _refresh_gdrive_token,
    build_backup_bundle_zip,
    get_cloud_backup_config,
    run_gdrive_backup,
    run_truenas_backup,
    save_cloud_backup_config,
    start_cloud_backup_scheduler,
)
from lannoc_demo_replay import (  # noqa: F401
    _make_demo_floorplan_svg,
    build_enterprise_demo_topology,
    generate_replay_clip_svg,
)
from lannoc_pcap_ca import (  # noqa: F401
    get_private_ca_status,
    init_private_ca,
    issue_internal_cert,
    list_pcap_captures,
    revoke_internal_cert,
    start_pcap_capture,
)
from lannoc_app_patching import (  # noqa: F401
    DEFAULT_THIRD_PARTY_APPS,
    _DOW,
    _app_patch_last_window,
    evaluate_due_app_patching,
    get_app_patching_policy,
    run_app_patching_dry_or_live,
    save_app_patching_policy,
)

# ---------------------------------------------------------------------------
# 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export
# ---------------------------------------------------------------------------

def calculate_subnet_cidr(cidr: str, split_prefix: int | None = None) -> dict[str, Any]:
    try:
        net = ipaddress.ip_network(str(cidr or "192.168.1.0/24").strip(), strict=False)
    except Exception as exc:
        return {"ok": False, "error": f"Invalid CIDR: {exc}"}
    # computed, not listed (listing hosts() was skipped above 65536 addresses, and was wrong for IPv6)
    if net.version == 4 and net.prefixlen < 31:
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address - 1)
        usable_count = net.num_addresses - 2
    elif net.version == 6 and net.prefixlen < 127:
        # IPv6 has no broadcast; the subnet-router anycast address (the first one) is not a host
        first_usable, last_usable = str(net.network_address + 1), str(net.broadcast_address)
        usable_count = net.num_addresses - 1
    else:
        first_usable, last_usable = str(net.network_address), str(net.broadcast_address)
        usable_count = net.num_addresses
    subnets: list[str] = []
    subnet_total = 0
    split_error = ""
    if split_prefix is not None:
        sp = int(split_prefix)
        if net.prefixlen < sp <= net.max_prefixlen:
            subnet_total = 2 ** (sp - net.prefixlen)
            for idx, sub in enumerate(net.subnets(new_prefix=sp)):
                if idx >= 256:
                    break
                subnets.append(str(sub))
        else:
            split_error = f"Split prefix must be longer than /{net.prefixlen} and at most /{net.max_prefixlen}"
    return {
        "ok": True,
        "cidr": str(net),
        "network": str(net.network_address),
        "broadcast": str(net.broadcast_address),
        "netmask": str(net.netmask),
        "prefixlen": net.prefixlen,
        "total_addresses": net.num_addresses,
        "usable_hosts": usable_count,
        "first_usable": first_usable,
        "last_usable": last_usable,
        "subnets": subnets,
        "subnet_total": subnet_total,  # the list stops at 256; this says how many there are
        "split_error": split_error,
    }


def find_stale_reserved_ips(topology: dict[str, Any] | None, stale_days: int = 60) -> dict[str, Any]:
    now_ts = time.time()
    cutoff = now_ts - max(1, int(stale_days)) * 86400
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    stale: list[dict[str, Any]] = []
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        if n.get("online", True):
            continue
        ls = n.get("lastSeenTs") or n.get("last_seen_ts") or 0
        if not ls and n.get("lastSeen"):
            # nodes only carry an ISO "lastSeen", so this check never found anything
            try:
                dt = datetime.datetime.fromisoformat(str(n["lastSeen"]).replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.astimezone()
                ls = dt.timestamp()
            except ValueError:
                ls = 0
        if isinstance(ls, (int, float)) and 0 < ls < cutoff:
            ip = str(n.get("ip") or ((n.get("ips") or [""])[0] if isinstance(n.get("ips"), list) else ""))
            stale.append({
                "id": str(n.get("id") or ""),
                "label": str(n.get("label") or ip or "Device"),
                "ip": ip,
                "mac": str(n.get("mac") or ""),
                "days_offline": int((now_ts - float(ls)) // 86400),
            })
    stale.sort(key=lambda x: -x["days_offline"])
    return {"ok": True, "stale_days": stale_days, "count": len(stale), "items": stale}


def export_dns_zone(topology: dict[str, Any] | None, fmt: str = "bind", domain: str = "lan.local", ns_host: str = "") -> tuple[str, str]:
    dom = re.sub(r"[^a-zA-Z0-9.-]", "", str(domain or "lan.local")).strip(".") or "lan.local"
    f = str(fmt or "bind").lower()
    nodes = (topology or {}).get("nodes") if isinstance(topology, dict) else []
    entries: list[tuple[str, str, str]] = []
    used_names: dict[str, str] = {}
    for n in (nodes if isinstance(nodes, list) else []):
        if not isinstance(n, dict):
            continue
        ips = [str(x).strip() for x in ([n.get("ip")] + list(n.get("ips") or [] if isinstance(n.get("ips"), list) else [])) if x]
        ips = list(dict.fromkeys(ips))
        if not ips:
            continue
        host = re.sub(r"-+", "-", re.sub(r"[^a-zA-Z0-9-]", "-", str(n.get("hostname") or n.get("label") or n.get("id") or "host"))).strip("-").lower()[:48] or "host"
        nid = str(n.get("id") or host)
        if used_names.get(host, nid) != nid:  # two devices called "Cam" became two "cam" records
            i = 2
            while f"{host}-{i}" in used_names:
                i += 1
            host = f"{host}-{i}"
        used_names[host] = nid
        mac = str(n.get("mac") or "").strip()
        for ip in ips:
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                continue
            entries.append((host, ip, mac))

    if f == "dnsmasq" or f == "pihole":
        lines = [f"# LAN NOC dnsmasq / Pi-hole export ({dom})"] + [f"address=/{h}.{dom}/{ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "adguard":
        lines = [f"# LAN NOC AdGuard Home rewrites ({dom})"] + [f"||{h}.{dom}^$dnsrewrite={ip}" for h, ip, _ in entries]
        return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
    if f == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["Hostname", "FQDN", "IP", "MAC"])
        for h, ip, mac in entries:
            w.writerow([h, f"{h}.{dom}", ip, mac])
        return buf.getvalue(), "text/csv; charset=utf-8"
    # Default: BIND zone file
    serial = time.strftime("%Y%m%d%H")  # changes on every export hour, so secondaries pick up new records
    ns = str(ns_host or "").strip().rstrip(".")
    lines = [
        f"$ORIGIN {dom}.",
        "$TTL 300",
        f"@ IN SOA ns1.{dom}. hostmaster.{dom}. ( {serial} 3600 600 604800 300 )",
        f"@ IN NS ns1.{dom}.",
    ]
    if ns:  # glue for the name server the zone points at (it was declared but never defined)
        try:
            lines.append(f"{'ns1':<28} IN {'AAAA' if ipaddress.ip_address(ns).version == 6 else 'A'} {ns}")
        except ValueError:
            pass
    lines += [f"{h:<28} IN {'AAAA' if ':' in ip else 'A'} {ip}" for h, ip, _ in entries]
    return "\n".join(lines) + "\n", "text/plain; charset=utf-8"
