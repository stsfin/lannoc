"""Blocklist audit: is the public address or a mail host on a DNS blocklist, and did the provider (ASN) change."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json

_LOCK = threading.Lock()


DNSBL_ZONES = [
    "zen.spamhaus.org",
    "bl.spamcop.net",
    "b.barracudacentral.org",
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


# "There is no such name" is a blocklist's way to say "not listed". Any other failure says nothing.
_NOT_LISTED = {getattr(socket, n) for n in ("EAI_NONAME", "EAI_NODATA") if hasattr(socket, n)} | {11001, 11004}


def lookup_dnsbl(ip_str: str, zone: str) -> tuple[bool | None, str]:
    """(listed, answer): None when the list did not answer, or refused to (127.255.x: it blocks big public DNS servers)."""
    try:
        ans = socket.gethostbyname(".".join(reversed(ip_str.split("."))) + "." + zone)
    except OSError as exc:
        return (False if getattr(exc, "errno", None) in _NOT_LISTED else None), ""
    return (ans.startswith("127.") if not ans.startswith("127.255.") else None), ans


def _check_ip_dnsbls(ip_str: str) -> list[dict[str, Any]]:
    try:
        ip = str(ipaddress.IPv4Address(ip_str))
    except ValueError:
        return []
    rows = []
    for zone in DNSBL_ZONES:
        listed, ans = lookup_dnsbl(ip, zone)
        rows.append({"zone": zone, "listed": bool(listed), "checked": listed is not None, "result": ans})
    return rows


def _query_mxtoolbox_blacklist(target: str, api_key: str) -> dict[str, Any]:
    url = f"https://api.mxtoolbox.com/api/v1/Lookup/blacklist/{urllib.parse.quote(target)}"
    req = urllib.request.Request(url, headers={"Authorization": api_key, "Accept": "application/json", "User-Agent": "Z9-Control-Center"})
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
                if f"MXToolbox:{lz}" not in listed_zones:
                    listed_zones.append(f"MXToolbox:{lz}")
        if listed_zones:
            total_listed += 1
        results.append({
            "kind": kind,
            "target": target,
            "resolved_ip": resolved_ip,
            "listed": bool(listed_zones),
            "listed_zones": listed_zones,
            "dnsbl_checked": sum(1 for r in dnsbl_rows if r["checked"]),
            "unchecked_zones": [r["zone"] for r in dnsbl_rows if not r["checked"]],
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


# --- routes --------------------------------------------------------------------------------------------------------

def _route_last(req: Any) -> None:
    req.send(200, get_last_dnsbl_audit(req.data_dir))


def _route_config(req: Any) -> None:
    req.send_result(save_dnsbl_audit_config(req.data_dir, req.body()))


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(run_dnsbl_and_domain_audit(req.data_dir, extra_targets=body.get("targets") if isinstance(body.get("targets"), list) else None,
                                               public_ip=str(body.get("public_ip") or ""), asn_info=str(body.get("asn_info") or "")))


ROUTES = [
    ("GET", "/api/v59/dnsbl-audit",        _route_last, "audit"),
    ("POST", "/api/v59/dnsbl-audit/config", _route_config, "audit"),
    ("POST", "/api/v59/dnsbl-audit/run",    _route_run, "audit"),
]
