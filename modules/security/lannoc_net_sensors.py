"""BGP/ASN/DNSBL/mailhost audit, DHCP/ARP guard, SNMP trap receiver, NetFlow top-talkers, and VLAN/switch port audit.
Extracted from modules/rmm/lannoc_rmm_features.py.
"""
from __future__ import annotations

import base64
import difflib
import hashlib
import html as _html
import html as html_lib
import ipaddress
import json
import math
import re
import secrets
import socket
import sys as _sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _audit(data_dir: Path, action: str, actor: str = "admin", agent_id: str = "", detail: str = "") -> None:
    try:
        from lannoc_rmm_agent import _append_audit  # type: ignore
        _append_audit(data_dir, action, agent_id=agent_id, actor=actor, detail=detail)
    except Exception:
        try:
            p = data_dir / "rmm_audit.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _now_iso(), "action": action, "agent_id": agent_id, "actor": actor, "detail": detail}
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


def _load_agents(data_dir: Path) -> dict[str, Any]:
    return _read_json(data_dir / "rmm_agents.json", {"agents": {}})


def _save_agents(data_dir: Path, store: dict[str, Any]) -> None:
    _write_json(data_dir / "rmm_agents.json", store)


def _queue_agent_cmd(data_dir: Path, agent_id: str, title: str, shell: str, script: str, actor: str = "admin") -> dict[str, Any]:
    _fac = _sys.modules.get("lannoc_rmm_features")
    _ov = getattr(_fac, "_queue_agent_cmd", None) if _fac is not None else None
    if _ov is not None and _ov is not _queue_agent_cmd:
        return _ov(data_dir, agent_id, title, shell, script, actor=actor)
    try:
        from lannoc_rmm_agent import dispatch_signed_command  # type: ignore
        res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=script,
            shell=shell,
            script_name=title,
            timeout_sec=300,
            actor=actor,
            inject_sdk=False,
        )
        if res.get("ok") and not res.get("command_id"):
            res["command_id"] = res.get("cmd_id") or (res.get("command") or {}).get("cmd_id")
        return res
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _agent_os_kind(agent: dict[str, Any]) -> str:
    os_s = str(agent.get("os") or agent.get("platform") or "").lower()
    # Check macOS first: "darwin" contains "win".
    if "mac" in os_s or "darwin" in os_s:
        return "macos"
    if "win" in os_s:
        return "windows"
    return "linux"



# ---------------------------------------------------------------------------
# 19.8 BGP / ASN, DNSBL, Custom Domain Audit & MXToolbox API Blacklist Monitor
# ---------------------------------------------------------------------------

DNSBL_ZONES = [
    "zen.spamhaus.org",
    "bl.spamcop.net",
    "b.barracudacentral.org",
    "dnsbl.sorbs.net",
]


def _dnsbl_cfg_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_config.json"


def _dnsbl_state_path(data_dir: Path) -> Path:
    return data_dir / "dnsbl_audit_state.json"


def get_dnsbl_audit_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True})
    if not isinstance(cfg, dict):
        cfg = {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True}
    out = {
        "domains": list(cfg.get("domains") or []),
        "alert_on_listed": bool(cfg.get("alert_on_listed", True)),
        "mxtoolbox_configured": bool(str(cfg.get("mxtoolbox_api_key") or "").strip()),
    }
    if not redact:
        out["mxtoolbox_api_key"] = str(cfg.get("mxtoolbox_api_key") or "")
    return out


def save_dnsbl_audit_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        prev = _read_json(_dnsbl_cfg_path(data_dir), {"domains": [], "mxtoolbox_api_key": "", "alert_on_listed": True})
        if not isinstance(prev, dict):
            prev = {}
        raw_doms = payload.get("domains")
        if isinstance(raw_doms, str):
            raw_doms = [x.strip() for x in re.split(r"[\s,;]+", raw_doms) if x.strip()]
        if isinstance(raw_doms, list):
            clean_doms = []
            seen = set()
            for d in raw_doms:
                s = str(d or "").strip().lower().rstrip(".")
                if s and re.match(r"^[a-z0-9.-]+$", s) and s not in seen:
                    seen.add(s)
                    clean_doms.append(s)
            prev["domains"] = clean_doms[:50]
        if "mxtoolbox_api_key" in payload:
            key_s = str(payload.get("mxtoolbox_api_key") or "").strip()
            if key_s != "__KEEP__":
                prev["mxtoolbox_api_key"] = key_s
        if "alert_on_listed" in payload:
            prev["alert_on_listed"] = bool(payload.get("alert_on_listed"))
        _write_json(_dnsbl_cfg_path(data_dir), prev)
    return {"ok": True, "config": get_dnsbl_audit_config(data_dir, redact=True)}


def _check_ip_dnsbls(ip_str: str) -> list[dict[str, Any]]:
    hits = []
    try:
        ip_obj = ipaddress.IPv4Address(ip_str)
    except Exception:
        return hits
    rev = ".".join(reversed(str(ip_obj).split(".")))
    for zone in DNSBL_ZONES:
        q = f"{rev}.{zone}"
        try:
            ans = socket.gethostbyname(q)
            hits.append({"zone": zone, "listed": True, "result": ans})
        except Exception:
            hits.append({"zone": zone, "listed": False, "result": ""})
    return hits


def _query_mxtoolbox_blacklist(target: str, api_key: str) -> dict[str, Any]:
    url = f"https://api.mxtoolbox.com/api/v1/Lookup/blacklist/{urllib.parse.quote(target)}"
    req = urllib.request.Request(url, headers={"Authorization": api_key, "Accept": "application/json", "User-Agent": "LAN-NOC/5.9"})
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        failed = data.get("Failed") if isinstance(data.get("Failed"), list) else []
        passed = data.get("Passed") if isinstance(data.get("Passed"), list) else []
        timeouts = data.get("Timeouts") if isinstance(data.get("Timeouts"), list) else []
        return {
            "ok": True,
            "failed_count": len(failed),
            "passed_count": len(passed),
            "timeout_count": len(timeouts),
            "listed_on": [str(f.get("Name") or f.get("Info") or "Unknown") for f in failed[:20] if isinstance(f, dict)],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_dnsbl_and_domain_audit(
    data_dir: Path,
    extra_targets: list[str] | None = None,
    public_ip: str = "",
    asn_info: str = "",
) -> dict[str, Any]:
    cfg = get_dnsbl_audit_config(data_dir, redact=False)
    mxt_key = str(cfg.get("mxtoolbox_api_key") or "").strip()
    domains = list(cfg.get("domains") or [])
    for t in (extra_targets or []):
        ts = str(t or "").strip().lower()
        if ts and ts not in domains:
            domains.append(ts)

    wan_ip = str(public_ip or "").strip()
    wan_asn = str(asn_info or "").strip()
    if not wan_ip:
        try:
            from lannoc_visibility import check_public_net_intel  # type: ignore
            ni = check_public_net_intel()
            if isinstance(ni, dict):
                wan_ip = str(ni.get("ipv4") or ni.get("publicIp") or "").strip()
                wan_asn = str(ni.get("asn") or ni.get("org") or "").strip()
        except Exception:
            pass

    prev_state = _read_json(_dnsbl_state_path(data_dir), {})
    prev_asn = str(prev_state.get("last_asn") or "")
    asn_changed = bool(prev_asn and wan_asn and prev_asn != wan_asn)

    results: list[dict[str, Any]] = []
    targets_to_scan: list[tuple[str, str]] = []
    if wan_ip:
        targets_to_scan.append(("wan_ip", wan_ip))
    for d in domains:
        targets_to_scan.append(("domain", d))

    total_listed = 0
    for kind, target in targets_to_scan:
        resolved_ip = target
        if kind == "domain":
            try:
                resolved_ip = socket.gethostbyname(target)
            except Exception:
                resolved_ip = ""
        dnsbl_rows = _check_ip_dnsbls(resolved_ip) if resolved_ip else []
        listed_zones = [r["zone"] for r in dnsbl_rows if r.get("listed")]
        mxt_res = _query_mxtoolbox_blacklist(target, mxt_key) if mxt_key else None
        if mxt_res and mxt_res.get("ok") and mxt_res.get("listed_on"):
            for lz in mxt_res["listed_on"]:
                if lz not in listed_zones:
                    listed_zones.append(f"MXToolbox:{lz}")
        if listed_zones:
            total_listed += 1
        results.append({
            "kind": kind,
            "target": target,
            "resolved_ip": resolved_ip,
            "listed": bool(listed_zones),
            "listed_zones": listed_zones,
            "dnsbl_checked": len(dnsbl_rows),
            "mxtoolbox": mxt_res,
        })

    state_out = {
        "ok": True,
        "checked_at": _now_iso(),
        "wan_ip": wan_ip,
        "wan_asn": wan_asn,
        "prev_asn": prev_asn,
        "asn_changed": asn_changed,
        "mxtoolbox_configured": bool(mxt_key),
        "total_listed": total_listed,
        "results": results,
        "last_asn": wan_asn or prev_asn,
    }
    _write_json(_dnsbl_state_path(data_dir), state_out)
    return state_out


def get_last_dnsbl_audit(data_dir: Path) -> dict[str, Any]:
    st = _read_json(_dnsbl_state_path(data_dir), {})
    cfg = get_dnsbl_audit_config(data_dir, redact=True)
    if not isinstance(st, dict) or not st.get("checked_at"):
        return {"ok": True, "checked_at": "", "results": [], "total_listed": 0, "config": cfg}
    return {**st, "config": cfg}


# ---------------------------------------------------------------------------
# 19.9 DHCP Exhaustion & Rogue DHCP / ARP Spoofing Detector
# ---------------------------------------------------------------------------

def _dhcp_arp_path(data_dir: Path) -> Path:
    return data_dir / "dhcp_arp_guard.json"


def get_dhcp_arp_config(data_dir: Path) -> dict[str, Any]:
    cfg = _read_json(_dhcp_arp_path(data_dir), {
        "authorized_dhcp_servers": [],
        "gateway_mac_baseline": {},
        "pools": [],
        "exhaustion_threshold_pct": 85,
        "alerts": [],
    })
    return cfg if isinstance(cfg, dict) else {}


def save_dhcp_arp_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_dhcp_arp_config(data_dir)
        if "authorized_dhcp_servers" in payload and isinstance(payload["authorized_dhcp_servers"], list):
            cur["authorized_dhcp_servers"] = [str(x).strip() for x in payload["authorized_dhcp_servers"] if str(x).strip()]
        if "pools" in payload and isinstance(payload["pools"], list):
            clean_pools = []
            for p in payload["pools"][:64]:
                if not isinstance(p, dict):
                    continue
                cidr = str(p.get("cidr") or "").strip()
                if not cidr:
                    continue
                clean_pools.append({
                    "name": str(p.get("name") or cidr).strip(),
                    "cidr": cidr,
                    "pool_size": max(1, int(p.get("pool_size") or 254)),
                    "vlan": str(p.get("vlan") or "").strip(),
                })
            cur["pools"] = clean_pools
        if "exhaustion_threshold_pct" in payload:
            cur["exhaustion_threshold_pct"] = max(50, min(99, int(payload["exhaustion_threshold_pct"] or 85)))
        _write_json(_dhcp_arp_path(data_dir), cur)
    return {"ok": True, "config": cur}


def evaluate_dhcp_and_arp_guard(
    data_dir: Path,
    topology: dict[str, Any],
    observed_dhcp_servers: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate DHCP pool utilization (>threshold%), rogue DHCP servers, and gateway MAC changes (ARP spoofing)."""
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    with _LOCK:
        cfg = get_dhcp_arp_config(data_dir)
        thresh = int(cfg.get("exhaustion_threshold_pct") or 85)
        auth_dhcp = set(cfg.get("authorized_dhcp_servers") or [])
        gw_base = dict(cfg.get("gateway_mac_baseline") or {})
        pools = list(cfg.get("pools") or [])

        # Auto-infer /24 pools from topology IPs if none explicitly configured
        if not pools:
            nets: dict[str, int] = {}
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    net = str(ipaddress.ip_network(f"{ip_s}/24", strict=False))
                    nets[net] = nets.get(net, 0) + 1
                except Exception:
                    pass
            pools = [{"name": k, "cidr": k, "pool_size": 254, "vlan": ""} for k in sorted(nets.keys())]

        pool_reports = []
        alerts: list[dict[str, Any]] = []
        for pool in pools:
            try:
                net_obj = ipaddress.ip_network(pool["cidr"], strict=False)
            except Exception:
                continue
            used = 0
            for n in nodes:
                if not isinstance(n, dict):
                    continue
                ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
                try:
                    if ipaddress.ip_address(ip_s) in net_obj:
                        used += 1
                except Exception:
                    pass
            cap = max(1, int(pool.get("pool_size") or 254))
            pct = round((used / cap) * 100.0, 1)
            exhausted = pct >= thresh
            if exhausted:
                alerts.append({
                    "type": "dhcp_exhaustion",
                    "severity": "critical" if pct >= 95 else "warn",
                    "detail": f"DHCP pool {pool['name']} ({pool['cidr']}) is {pct}% full ({used}/{cap})",
                    "ts": _now_iso(),
                })
            pool_reports.append({**pool, "used": used, "utilization_pct": pct, "exhausted": exhausted})

        # Rogue DHCP check
        for srv_ip in (observed_dhcp_servers or []):
            s_ip = str(srv_ip or "").strip()
            if s_ip and auth_dhcp and s_ip not in auth_dhcp:
                alerts.append({
                    "type": "rogue_dhcp",
                    "severity": "critical",
                    "detail": f"Rogue DHCP server detected at {s_ip} (not in authorized list)",
                    "ts": _now_iso(),
                })

        # Gateway MAC change / ARP spoofing detection
        for n in nodes:
            if not isinstance(n, dict):
                continue
            cat = str(n.get("category") or n.get("type") or "").lower()
            is_gw = cat in ("router", "gateway", "firewall", "modem") or bool(n.get("isGateway"))
            if not is_gw:
                continue
            ip_s = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "").strip()
            mac_s = str(n.get("mac") or "").strip().upper()
            if not ip_s or not mac_s:
                continue
            prev_mac = gw_base.get(ip_s)
            if prev_mac and prev_mac != mac_s:
                alerts.append({
                    "type": "arp_spoof_gateway",
                    "severity": "critical",
                    "detail": f"Gateway {ip_s} MAC changed from {prev_mac} to {mac_s} (possible ARP spoofing!)",
                    "ts": _now_iso(),
                })
            elif not prev_mac:
                gw_base[ip_s] = mac_s

        cfg["gateway_mac_baseline"] = gw_base
        cfg["alerts"] = alerts[-100:]
        cfg["last_checked_at"] = _now_iso()
        _write_json(_dhcp_arp_path(data_dir), cfg)

    return {
        "ok": True,
        "checked_at": cfg["last_checked_at"],
        "threshold_pct": thresh,
        "pools": pool_reports,
        "gateway_mac_baseline": gw_base,
        "alerts": alerts,
        "alert_count": len(alerts),
    }


# ---------------------------------------------------------------------------
# 19.10 SNMP Trap Receiver & Live Trap-to-Flow Trigger
# ---------------------------------------------------------------------------

_TRAP_LOCK = threading.Lock()
_TRAP_SOCK: socket.socket | None = None
_TRAP_RUNNING = False
_TRAP_PORT = 1162


def _traps_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59.json"


def record_snmp_trap(
    data_dir: Path,
    source_ip: str,
    trap_oid: str,
    summary: str,
    severity: str = "warn",
    trigger_flows: bool = True,
    saved: dict[str, Any] | None = None,
    topology: dict[str, Any] | None = None,
    varbinds: list[tuple[str, Any]] | None = None,
) -> dict[str, Any]:
    ev = {
        "id": "trap_" + secrets.token_hex(5),
        "ts": _now_iso(),
        "source_ip": str(source_ip or ""),
        "oid": str(trap_oid or "1.3.6.1.6.3.1.1.5"),
        "summary": str(summary or "SNMP Trap received"),
        "severity": str(severity or "warn"),
        "varbinds": [[str(o), str(v)[:120]] for o, v in (varbinds or [])[:12]],
        "triggered_flows": [],
    }
    if trigger_flows and isinstance(saved, dict):
        try:
            from lannoc_automation import execute_flow  # type: ignore
            flows = saved.get("v41Flows") or saved.get("flows") or []
            for fl in flows if isinstance(flows, list) else []:
                if not isinstance(fl, dict) or not fl.get("enabled", True):
                    continue
                trig = next((n for n in (fl.get("nodes") or []) if isinstance(n, dict) and str(n.get("type") or "") == "trigger_snmp_trap"), None)
                if trig is None or not _trap_matches(trig.get("config") or trig.get("cfg") or {}, ev):
                    continue
                fid = str(fl.get("id") or "")
                now = time.time()
                if now - _TRAP_FLOW_LAST.get(fid, 0.0) < 60:  # a trap storm must not start the same flow 100 times
                    ev["triggered_flows"].append({"flow_id": fid, "ok": False, "skipped": "ran less than 60 s ago"})
                    continue
                _TRAP_FLOW_LAST[fid] = now
                ctx = {"trigger.reason": f"SNMP trap from {ev['source_ip']}: {ev['summary']}", "node.ip": ev["source_ip"],
                       "trap.oid": ev["oid"], "trap.summary": ev["summary"], "trap.severity": ev["severity"],
                       "prev.output": ev["summary"]}
                for n in (topology or {}).get("nodes") or []:
                    if isinstance(n, dict) and ev["source_ip"] in (n.get("ips") or []):
                        ctx["node.label"] = str(n.get("label") or "")
                        break
                r = execute_flow(saved, topology or {"nodes": []}, data_dir, fid, dry_run=False, initial_ctx=ctx)
                ev["triggered_flows"].append({"flow_id": fid, "ok": bool(r.get("ok", True))})
        except Exception as exc:
            ev["flow_error"] = str(exc)[:200]
    with _TRAP_LOCK:
        rows = _read_json(_traps_path(data_dir), [])
        if not isinstance(rows, list):
            rows = []
        rows.append(ev)
        _write_json(_traps_path(data_dir), rows[-250:])
    return {"ok": True, "trap": ev}


_TRAP_FLOW_LAST: dict[str, float] = {}
_SEV_RANK = {"info": 0, "warn": 1, "critical": 2}


def _trap_matches(cfg: dict[str, Any], ev: dict[str, Any]) -> bool:
    """trigger_snmp_trap filters: OID prefixes (comma separated), source IPs, minimum severity, text."""
    prefixes = [p.strip().lstrip(".") for p in str(cfg.get("oidPrefix") or "").split(",") if p.strip()]
    if prefixes and not any(ev["oid"] == p or ev["oid"].startswith(p + ".") for p in prefixes):
        return False
    sources = [x.strip() for x in str(cfg.get("source") or "").split(",") if x.strip()]
    if sources and ev["source_ip"] not in sources:
        return False
    if _SEV_RANK.get(ev["severity"], 1) < _SEV_RANK.get(str(cfg.get("minSeverity") or "info"), 0):
        return False
    contains = str(cfg.get("contains") or "").strip().lower()
    return not contains or contains in ev["summary"].lower()


def _trap_cfg_path(data_dir: Path) -> Path:
    return data_dir / "snmp_traps_v59_cfg.json"


def get_snmp_traps_status(data_dir: Path) -> dict[str, Any]:
    rows = _read_json(_traps_path(data_dir), [])
    if not isinstance(rows, list):
        rows = []
    return {
        "ok": True,
        "running": _TRAP_RUNNING,
        "port": _TRAP_PORT,
        "traps": list(reversed(rows[-100:])),
        "count": len(rows),
    }


def start_snmp_trap_listener(
    data_dir: Path,
    port: int = 1162,
    settings_loader: Callable[[], dict[str, Any]] | None = None,
    topo_loader: Callable[[], dict[str, Any]] | None = None,
    remember: bool = True,
) -> dict[str, Any]:
    global _TRAP_SOCK, _TRAP_RUNNING, _TRAP_PORT
    p = max(1, min(65535, int(port or 1162)))
    if remember:  # start again after a restart
        _write_json(_trap_cfg_path(data_dir), {"autoStart": True, "port": p})
    with _TRAP_LOCK:
        if _TRAP_RUNNING:
            return {"ok": True, "running": True, "port": _TRAP_PORT}
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", p))
            s.settimeout(1.0)
            _TRAP_SOCK = s
            _TRAP_PORT = p
            _TRAP_RUNNING = True
        except Exception as exc:
            return {"ok": False, "error": f"Failed to bind UDP :{p}: {exc}"}

    def _loop() -> None:
        global _TRAP_RUNNING
        while _TRAP_RUNNING and _TRAP_SOCK is not None:
            try:
                raw, addr = _TRAP_SOCK.recvfrom(65535)
                src = addr[0]
                from nokia_sros_mib import decode_snmp_trap, describe_trap, inform_response
                trap = decode_snmp_trap(raw)
                if trap is None:  # SNMPv3 or garbage: keep the readable text, as before
                    text_hint = re.sub(r"[^a-zA-Z0-9._:/ -]+", " ", raw.decode("latin-1", errors="ignore")).strip()[:160]
                    record_snmp_trap(data_dir, src, "", text_hint or f"Undecodable SNMP packet ({len(raw)} bytes)", severity="warn", trigger_flows=False)
                    continue
                if trap.get("pdu") == "inform":
                    resp = inform_response(raw)
                    if resp:
                        try:
                            _TRAP_SOCK.sendto(resp, addr)
                        except Exception:
                            pass
                summary, sev = describe_trap(trap)
                saved = topo = None
                try:
                    saved = settings_loader() if settings_loader else None
                    topo = topo_loader() if topo_loader else None
                except Exception:
                    pass
                record_snmp_trap(data_dir, trap.get("agentAddr") or src, trap.get("trapOid") or "", summary, severity=sev,
                                 trigger_flows=saved is not None, saved=saved, topology=topo, varbinds=trap.get("varbinds"))
            except socket.timeout:
                continue
            except Exception:
                break
        _TRAP_RUNNING = False

    threading.Thread(target=_loop, daemon=True, name=f"snmp-trap-{p}").start()
    return {"ok": True, "running": True, "port": p}


def autostart_snmp_trap_listener(data_dir: Path, settings_loader=None, topo_loader=None) -> dict[str, Any]:
    cfg = _read_json(_trap_cfg_path(data_dir), {})
    if isinstance(cfg, dict) and cfg.get("autoStart"):
        return start_snmp_trap_listener(data_dir, int(cfg.get("port") or 1162), settings_loader, topo_loader, remember=False)
    return {"ok": True, "running": False}


def stop_snmp_trap_listener(data_dir: Path | None = None) -> dict[str, Any]:
    global _TRAP_SOCK, _TRAP_RUNNING
    if data_dir is not None:
        _write_json(_trap_cfg_path(data_dir), {"autoStart": False, "port": _TRAP_PORT})
    with _TRAP_LOCK:
        _TRAP_RUNNING = False
        if _TRAP_SOCK is not None:
            try:
                _TRAP_SOCK.close()
            except Exception:
                pass
            _TRAP_SOCK = None
    return {"ok": True, "running": False}


# ---------------------------------------------------------------------------
# 19.11 NetFlow / sFlow / IPFIX Top-Talkers Collector
# ---------------------------------------------------------------------------

_FLOW_LOCK = threading.Lock()
_FLOW_SOCK: socket.socket | None = None
_FLOW_RUNNING = False
_FLOW_PORT = 2055
_FLOW_TALKERS: dict[str, dict[str, Any]] = {}


def ingest_netflow_records(data_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    """Ingest normalized NetFlow/sFlow/IPFIX flow records and aggregate top talkers."""
    if not isinstance(records, list):
        return {"ok": False, "error": "records must be a list"}
    now = _now_iso()
    with _FLOW_LOCK:
        for rec in records[:1000]:
            if not isinstance(rec, dict):
                continue
            src = str(rec.get("src_ip") or "").strip()
            dst = str(rec.get("dst_ip") or "").strip()
            if not src:
                continue
            b = max(0, int(rec.get("bytes") or 0))
            pkts = max(0, int(rec.get("packets") or 1))
            proto = str(rec.get("proto") or "TCP").upper()
            dport = int(rec.get("dst_port") or 0)
            key = f"{src}->{dst}:{dport}/{proto}"
            cur = _FLOW_TALKERS.get(key)
            if cur:
                cur["bytes"] += b
                cur["packets"] += pkts
                cur["last_seen"] = now
            else:
                _FLOW_TALKERS[key] = {
                    "src_ip": src,
                    "dst_ip": dst,
                    "dst_port": dport,
                    "proto": proto,
                    "bytes": b,
                    "packets": pkts,
                    "last_seen": now,
                }
        # Keep top 500 flows in memory
        if len(_FLOW_TALKERS) > 500:
            top_keys = sorted(_FLOW_TALKERS.keys(), key=lambda k: _FLOW_TALKERS[k]["bytes"], reverse=True)[:500]
            _FLOW_TALKERS.clear()
            # (already filtered below)
        _write_json(data_dir / "netflow_talkers.json", list(_FLOW_TALKERS.values()))
    return {"ok": True, "ingested": len(records), "tracked_flows": len(_FLOW_TALKERS)}


def get_netflow_top_talkers(data_dir: Path, limit: int = 25) -> dict[str, Any]:
    with _FLOW_LOCK:
        if not _FLOW_TALKERS:
            saved = _read_json(data_dir / "netflow_talkers.json", [])
            if isinstance(saved, list):
                for item in saved:
                    if isinstance(item, dict) and item.get("src_ip"):
                        k = f"{item['src_ip']}->{item.get('dst_ip','')}:{item.get('dst_port',0)}/{item.get('proto','TCP')}"
                        _FLOW_TALKERS[k] = item
        ranked = sorted(_FLOW_TALKERS.values(), key=lambda x: int(x.get("bytes") or 0), reverse=True)[:max(1, min(100, limit))]
    return {
        "ok": True,
        "running": _FLOW_RUNNING,
        "port": _FLOW_PORT,
        "talkers": ranked,
        "total_flows": len(_FLOW_TALKERS),
    }


def start_netflow_collector(data_dir: Path, port: int = 2055) -> dict[str, Any]:
    global _FLOW_SOCK, _FLOW_RUNNING, _FLOW_PORT
    p = max(1, min(65535, int(port or 2055)))
    with _FLOW_LOCK:
        if _FLOW_RUNNING:
            return {"ok": True, "running": True, "port": _FLOW_PORT}
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", p))
            s.settimeout(1.0)
            _FLOW_SOCK = s
            _FLOW_PORT = p
            _FLOW_RUNNING = True
        except Exception as exc:
            return {"ok": False, "error": f"Failed to bind UDP :{p}: {exc}"}

    def _loop() -> None:
        global _FLOW_RUNNING
        import struct
        while _FLOW_RUNNING and _FLOW_SOCK is not None:
            try:
                raw, addr = _FLOW_SOCK.recvfrom(65535)
                # Parse NetFlow v5 header (24 bytes) + 48-byte records
                if len(raw) >= 72:
                    ver, cnt = struct.unpack("!HH", raw[:4])
                    if ver == 5 and cnt > 0:
                        recs = []
                        for i in range(min(cnt, 30)):
                            off = 24 + i * 48
                            if off + 48 > len(raw):
                                break
                            src_ip = socket.inet_ntoa(raw[off:off + 4])
                            dst_ip = socket.inet_ntoa(raw[off + 4:off + 8])
                            d_pkts, d_oct = struct.unpack("!II", raw[off + 16:off + 24])
                            _sport, dport = struct.unpack("!HH", raw[off + 32:off + 36])
                            proto_num = raw[off + 38]
                            proto = {6: "TCP", 17: "UDP", 1: "ICMP"}.get(proto_num, str(proto_num))
                            recs.append({"src_ip": src_ip, "dst_ip": dst_ip, "dst_port": dport, "proto": proto, "bytes": d_oct, "packets": d_pkts})
                        if recs:
                            ingest_netflow_records(data_dir, recs)
            except socket.timeout:
                continue
            except Exception:
                break
        _FLOW_RUNNING = False

    threading.Thread(target=_loop, daemon=True, name=f"netflow-{p}").start()
    return {"ok": True, "running": True, "port": p}


def stop_netflow_collector() -> dict[str, Any]:
    global _FLOW_SOCK, _FLOW_RUNNING
    with _FLOW_LOCK:
        _FLOW_RUNNING = False
        if _FLOW_SOCK is not None:
            try:
                _FLOW_SOCK.close()
            except Exception:
                pass
            _FLOW_SOCK = None
    return {"ok": True, "running": False}


# ---------------------------------------------------------------------------
# 19.12 Automated VLAN / Subnet Audit & Unused Switch Port Finder
# ---------------------------------------------------------------------------

def run_vlan_and_unused_port_audit(topology: dict[str, Any], stale_days: int = 30) -> dict[str, Any]:
    """Cross-reference switches, ports, VLANs, and last-seen timestamps to find unused ports (>stale_days) & VLAN mismatches."""
    nodes = (topology.get("nodes") or []) if isinstance(topology, dict) else []
    links = (topology.get("links") or []) if isinstance(topology, dict) else []
    node_by_id = {str(n.get("id") or ""): n for n in nodes if isinstance(n, dict) and n.get("id")}
    now_ts = time.time()
    cutoff_sec = max(1, int(stale_days or 30)) * 86400

    unused_ports: list[dict[str, Any]] = []
    vlan_mismatches: list[dict[str, Any]] = []

    # 1. Inspect switch port tables (if present on switch nodes)
    for n in nodes:
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or n.get("type") or "").lower()
        if cat not in ("switch", "router", "firewall"):
            continue
        sw_label = str(n.get("label") or n.get("id"))
        ports = n.get("ports") or n.get("switchPorts") or []
        if isinstance(ports, list):
            for pt in ports:
                if not isinstance(pt, dict):
                    continue
                link_up = bool(pt.get("up") or pt.get("linkUp") or str(pt.get("status") or "").lower() in ("up", "active", "connected"))
                last_up_ts = pt.get("lastUpTs") or 0
                stale = (not link_up) and (not last_up_ts or (now_ts - float(last_up_ts)) >= cutoff_sec)
                if stale:
                    unused_ports.append({
                        "switch_id": n.get("id"),
                        "switch_label": sw_label,
                        "port": str(pt.get("name") or pt.get("port") or pt.get("id") or "?"),
                        "vlan": str(pt.get("vlan") or ""),
                        "reason": f"Link down >{stale_days}d (reclaimable)",
                    })

    # 2. Check link VLAN mismatches (two connected nodes with different non-empty VLAN tags on an access link)
    for lk in links:
        if not isinstance(lk, dict):
            continue
        if lk.get("isTrunk") or str(lk.get("mode") or "").lower() == "trunk":
            continue
        a = node_by_id.get(str(lk.get("source") or lk.get("from") or ""))
        b = node_by_id.get(str(lk.get("target") or lk.get("to") or ""))
        if not a or not b:
            continue
        va = str(a.get("vlan") or "").strip()
        vb = str(b.get("vlan") or "").strip()
        if va and vb and va != vb:
            vlan_mismatches.append({
                "source": str(a.get("label") or a.get("id")),
                "source_vlan": va,
                "target": str(b.get("label") or b.get("id")),
                "target_vlan": vb,
                "port": str(lk.get("port") or lk.get("sourcePort") or ""),
            })

    return {
        "ok": True,
        "stale_days": stale_days,
        "unused_ports": unused_ports,
        "unused_count": len(unused_ports),
        "vlan_mismatches": vlan_mismatches,
        "mismatch_count": len(vlan_mismatches),
    }


