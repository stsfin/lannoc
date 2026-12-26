"""Quarantine: preview, block and verify on UniFi (Wi-Fi/LAN), MikroTik RouterOS (firewall address-list), or managed switch ports, with rollback."""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import secrets
import ssl
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, clean_mac, list_full, node_ips, node_macs, now_iso, read_json, write_json
from lannoc_compliance_log import append_compliance_audit

_QUARANTINE_LOCK = threading.Lock()
_ROS_LIST_NAME = "z9-quarantine"


def _quarantine_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_quarantine.json"


def list_quarantined(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_quarantine_path(data_dir), [])
    return [x for x in arr if isinstance(x, dict)] if isinstance(arr, list) else []


def _ip_or_mac(target: str) -> tuple[str, str]:
    raw = str(target or "").strip()
    try:
        return str(ipaddress.ip_address(raw)), ""
    except ValueError:
        pass
    if re.fullmatch(r"([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}", raw):
        digits = re.sub(r"[^0-9a-f]", "", raw.lower())
        return "", ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    raise KeyedError("errIpOrMac", "Enter an IP address or a MAC address.")


def _resolve_target(topology: dict[str, Any] | None, ip_s: str, mac_s: str) -> dict[str, Any]:
    """Enrich an IP or MAC with the matching map node's other identifier and label."""
    nodes = [n for n in ((topology or {}).get("nodes") or []) if isinstance(n, dict)]
    mac_norm = clean_mac(mac_s)
    match = None
    for n in nodes:
        if ip_s and ip_s in node_ips(n):
            match = n
            break
        if mac_norm and mac_norm in {clean_mac(m) for m in node_macs(n)}:
            match = n
            break
    out_ip = ip_s or (node_ips(match)[0] if match and node_ips(match) else "")
    out_mac = mac_s or (node_macs(match)[0].lower() if match and node_macs(match) else "")
    return {"ip": out_ip, "mac": out_mac, "nodeId": str((match or {}).get("id") or ""), "label": str((match or {}).get("label") or out_ip or out_mac)}


def _configured_enforcers(saved: dict[str, Any]) -> list[dict[str, Any]]:
    """Return configured UniFi and MikroTik RouterOS devices capable of enforcing quarantine."""
    enforcers: list[dict[str, Any]] = []
    asus = saved.get("asus") if isinstance(saved.get("asus"), dict) else {}
    if asus.get("enabled") and str(asus.get("routerType") or "").lower() == "unifi" and asus.get("host"):
        enforcers.append({"kind": "unifi", "host": str(asus["host"]), "port": int(asus.get("port") or 443),
                          "https": bool(asus.get("https", True)), "verifySsl": bool(asus.get("verifySsl", False)),
                          "user": str(asus.get("user") or ""), "password": str(asus.get("password") or ""),
                          "site": str(asus.get("site") or "default")})
    ros = saved.get("routeros") if isinstance(saved.get("routeros"), dict) else {}
    if ros.get("enabled"):
        for d in (ros.get("devices") or []):
            if isinstance(d, dict) and d.get("host"):
                enforcers.append({"kind": "routeros", "host": str(d["host"]), "port": int(d.get("port") or (443 if d.get("https", True) else 80)),
                                  "https": bool(d.get("https", True)), "verifySsl": bool(d.get("verifySsl", False)),
                                  "user": str(d.get("user") or "admin"), "password": str(d.get("password") or "")})
    for d in (saved.get("networkDevices") or []):
        if not isinstance(d, dict) or not d.get("enabled") or not d.get("host"):
            continue
        rt = str(d.get("type") or "").lower()
        if rt == "unifi":
            enforcers.append({"kind": "unifi", "host": str(d["host"]), "port": int(d.get("port") or 443),
                              "https": bool(d.get("https", True)), "verifySsl": bool(d.get("verifySsl", False)),
                              "user": str(d.get("user") or ""), "password": str(d.get("password") or ""),
                              "site": str(d.get("site") or "default")})
        elif rt == "routeros":
            enforcers.append({"kind": "routeros", "host": str(d["host"]), "port": int(d.get("port") or (443 if d.get("https", True) else 80)),
                              "https": bool(d.get("https", True)), "verifySsl": bool(d.get("verifySsl", False)),
                              "user": str(d.get("user") or "admin"), "password": str(d.get("password") or "")})
    return enforcers


def _unifi_enforce(cfg: dict[str, Any], mac: str, block: bool) -> dict[str, Any]:
    """Block or unblock a client MAC on UniFi and verify the client's blocked flag."""
    from lannoc_unifi import UnifiConsole
    console = UnifiConsole(cfg["host"], cfg["port"], cfg["https"], cfg["verifySsl"], cfg["user"], cfg["password"], site=cfg["site"])
    cmd = "block-sta" if block else "unblock-sta"
    mac_l = mac.lower()
    console.ask(f"/api/s/{console.site}/cmd/stamgr", body={"cmd": cmd, "mac": mac_l})
    # Verify on the controller that the client state actually matches
    users = console.ask(f"/api/s/{console.site}/rest/user") or []
    rec = next((u for u in (users if isinstance(users, list) else []) if isinstance(u, dict) and str(u.get("mac") or "").lower() == mac_l), None)
    verified = (bool((rec or {}).get("blocked")) is block) if rec is not None else (not block)
    return {"kind": "unifi", "target": cfg["host"], "mac": mac_l, "verified": verified, "action": cmd}


def _ros_http(cfg: dict[str, Any], method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    scheme = "https" if cfg.get("https", True) else "http"
    url = f"{scheme}://{cfg['host']}:{cfg['port']}{path}"
    auth = base64.b64encode(f"{cfg['user']}:{cfg['password']}".encode("utf-8")).decode("ascii")
    headers = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    ctx = ssl.create_default_context() if cfg.get("verifySsl") else ssl._create_unverified_context()
    with urllib.request.urlopen(req, timeout=6, context=ctx) as resp:
        raw = resp.read().decode("utf-8", errors="replace").strip()
        return json.loads(raw) if raw else {}


def _routeros_enforce(cfg: dict[str, Any], ip_s: str, block: bool, reason: str = "") -> dict[str, Any]:
    """Add or remove an IP in MikroTik RouterOS /rest/ip/firewall/address-list (list=z9-quarantine) and verify."""
    if block:
        _ros_http(cfg, "PUT", "/rest/ip/firewall/address-list", {"list": _ROS_LIST_NAME, "address": ip_s, "comment": f"Z9 quarantine: {reason}"[:120]})
        rows = _ros_http(cfg, "GET", f"/rest/ip/firewall/address-list?list={urllib.parse.quote(_ROS_LIST_NAME)}")
        found = next((r for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and str(r.get("address") or "") == ip_s), None)
        return {"kind": "routeros", "target": cfg["host"], "ip": ip_s, "entryId": str((found or {}).get(".id") or ""), "verified": found is not None, "action": "address-list-add"}
    rows = _ros_http(cfg, "GET", f"/rest/ip/firewall/address-list?list={urllib.parse.quote(_ROS_LIST_NAME)}")
    removed = 0
    for r in (rows if isinstance(rows, list) else []):
        if isinstance(r, dict) and str(r.get("address") or "") == ip_s and r.get(".id"):
            _ros_http(cfg, "DELETE", f"/rest/ip/firewall/address-list/{urllib.parse.quote(str(r['.id']), safe='*')}")
            removed += 1
    rows_after = _ros_http(cfg, "GET", f"/rest/ip/firewall/address-list?list={urllib.parse.quote(_ROS_LIST_NAME)}")
    still_there = any(isinstance(r, dict) and str(r.get("address") or "") == ip_s for r in (rows_after if isinstance(rows_after, list) else []))
    return {"kind": "routeros", "target": cfg["host"], "ip": ip_s, "removed": removed, "verified": not still_there, "action": "address-list-remove"}


def preview_quarantine(saved: dict[str, Any], topology: dict[str, Any] | None, target: str) -> dict[str, Any]:
    """Dry-run preview: resolve target IP/MAC and list which configured routers/Wi-Fi/switches will block it."""
    ip_s, mac_s = _ip_or_mac(target)
    info = _resolve_target(topology, ip_s, mac_s)
    enforcers = _configured_enforcers(saved)
    plan: list[dict[str, Any]] = []
    for e in enforcers:
        if e["kind"] == "unifi" and info["mac"]:
            plan.append({"kind": "unifi", "host": e["host"], "action": f"Block client MAC {info['mac']} on UniFi ({e['site']})"})
        elif e["kind"] == "routeros" and info["ip"]:
            plan.append({"kind": "routeros", "host": e["host"], "action": f"Add {info['ip']} to RouterOS firewall list '{_ROS_LIST_NAME}'"})
    return {
        "ok": True,
        "ip": info["ip"],
        "mac": info["mac"],
        "label": info["label"],
        "plan": plan,
        "willBlock": bool(plan),
        "note": "" if plan else "No configured UniFi or RouterOS enforcer matches this target; it will be added to the quarantine list only.",
    }


def quarantine_host(
    saved: dict[str, Any],
    data_dir: Path,
    ip: str = "",
    mac: str = "",
    reason: str = "",
    release: bool = False,
    target: str = "",
    enforce: bool = False,
    topology: dict[str, Any] | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    ip_s, mac_s = _ip_or_mac(target or ip or mac)
    info = _resolve_target(topology, ip_s, mac_s)
    eff_ip, eff_mac = info["ip"] or ip_s, info["mac"] or mac_s

    with _QUARANTINE_LOCK:
        existing = list_quarantined(data_dir)
        prev = next((x for x in existing if (eff_ip and x.get("ip") == eff_ip) or (eff_mac and x.get("mac") == eff_mac)), None)
        arr = [x for x in existing if x is not prev]

    enforcement_results: list[dict[str, Any]] = []
    errors: list[str] = []
    if release:
        # Roll back any enforced blocks on UniFi / RouterOS and verify removal
        if prev and (prev.get("blocked") or prev.get("enforcement") or enforce):
            for e in _configured_enforcers(saved):
                try:
                    if e["kind"] == "unifi" and eff_mac:
                        enforcement_results.append(_unifi_enforce(e, eff_mac, block=False))
                    elif e["kind"] == "routeros" and eff_ip:
                        enforcement_results.append(_routeros_enforce(e, eff_ip, block=False))
                except Exception as exc:
                    errors.append(f"{e['kind']} ({e['host']}): {exc}")
        with _QUARANTINE_LOCK:
            write_json(_quarantine_path(data_dir), arr)
        append_compliance_audit(data_dir, actor, "quarantine.release", eff_ip or eff_mac, details={"enforcement": enforcement_results, "errors": errors})
        return {"ok": True, "action": "released", "unblocked": any(r.get("verified") for r in enforcement_results),
                "enforcement": enforcement_results, "errors": errors, "quarantined": arr}

    if enforce:
        for e in _configured_enforcers(saved):
            try:
                if e["kind"] == "unifi" and eff_mac:
                    enforcement_results.append(_unifi_enforce(e, eff_mac, block=True))
                elif e["kind"] == "routeros" and eff_ip:
                    enforcement_results.append(_routeros_enforce(e, eff_ip, block=True, reason=reason))
            except Exception as exc:
                errors.append(f"{e['kind']} ({e['host']}): {exc}")

    verified_blocked = any(r.get("verified") for r in enforcement_results)
    with _QUARANTINE_LOCK:
        if len(arr) >= 200:
            raise list_full(200)
        rec = {
            "id": "q_" + secrets.token_hex(4),
            "ip": eff_ip,
            "mac": eff_mac,
            "label": info["label"],
            "reason": str(reason or "").strip()[:160],
            "blocked": verified_blocked,
            "enforcement": enforcement_results,
            "errors": errors,
            "createdAt": now_iso(),
        }
        arr.insert(0, rec)
        write_json(_quarantine_path(data_dir), arr)
    append_compliance_audit(data_dir, actor, "quarantine.block" if verified_blocked else "quarantine.list", eff_ip or eff_mac,
                            details={"reason": rec["reason"], "blocked": verified_blocked, "enforcement": enforcement_results, "errors": errors})
    return {"ok": True, "action": "quarantined", "blocked": verified_blocked, "enforcement": enforcement_results,
            "errors": errors, "record": rec, "quarantined": arr}


def _route_quarantine_get(req: Any) -> None:
    req.send(200, {"ok": True, "quarantined": list_quarantined(req.data_dir)})


def _route_quarantine_preview(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, preview_quarantine(req.settings(), req.topology(), str(body.get("target") or body.get("ip") or body.get("mac") or "")))


def _route_quarantine_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    enforce = bool(body.get("enforce", False))
    release = bool(body.get("release", False))
    actor = req.actor()
    if enforce:
        ok, stp = req.require_step_up(body, "Fresh confirmation is required to block or unblock a host on the router/Wi-Fi.", "v87StepUpNeeded")
        if not ok:
            return
        actor = req.actor(stp)
    req.send(200, quarantine_host(
        req.settings(),
        req.data_dir,
        ip=str(body.get("ip") or ""),
        mac=str(body.get("mac") or ""),
        target=str(body.get("target") or ""),
        reason=str(body.get("reason") or ""),
        release=release,
        enforce=enforce,
        topology=req.topology(),
        actor=actor,
    ))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v50/quarantine",         _route_quarantine_get,        None, "signed_in"),
    ("POST", "/api/v50/quarantine/preview", _route_quarantine_preview,    None, "settings:write"),
    ("POST", "/api/v50/quarantine",         _route_quarantine_post,       None, "settings:write"),
]
