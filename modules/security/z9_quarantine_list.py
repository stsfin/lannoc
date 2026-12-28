"""Quarantine: a list of devices, which can also be blocked on a UniFi console (by MAC address) or a MikroTik router (by IPv4
address, and all of its IPv6 by MAC address)."""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import secrets
import socket
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from z9_common import KeyedError, clean_mac, list_full, node_ips, node_macs, now_iso, read_json, write_json, url_host, has_address, ipv6_literal
from z9_compliance_log import append_compliance_audit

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
        if has_address(n, ip_s):
            match = n
            break
        if mac_norm and mac_norm in {clean_mac(m) for m in node_macs(n)}:
            match = n
            break
    # MikroTik blocks IPv4 by address, so that one goes first when the map knows it.
    out_ip = next((a for a in [ip_s, *node_ips(match)] if a and ":" not in a), "") or ip_s
    out_mac = mac_s or (node_macs(match)[0].lower() if match and node_macs(match) else "")
    return {"ip": out_ip, "mac": out_mac, "nodeId": str((match or {}).get("id") or ""), "label": str((match or {}).get("label") or out_ip or out_mac)}


def _enforcers(saved: dict[str, Any], info: dict[str, Any]) -> list[dict[str, Any]]:
    """The saved UniFi consoles and MikroTik routers that can block this device. UniFi needs its MAC address. RouterOS needs its
    IPv4 address, and for IPv6 ("routeros6") its MAC address, since a device makes itself new IPv6 addresses all the time."""
    from z9_network_devices import devices
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for d in devices(saved or {}):
        ways = {"unifi": info["mac"]} if d["type"] == "unifi" else {}
        if d["type"] == "routeros" and info["ip"]:
            ways = {"routeros": "" if ":" in info["ip"] else info["ip"], "routeros6": info["mac"]}
        for kind, address in ways.items():
            if address and d["enabled"] and d["host"]:
                out.setdefault((kind, d["host"]), {**d, "kind": kind, "address": address})
    return list(out.values())


def _ros(d: dict[str, Any], method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    from z9_client_sync import ask_device_json
    https = d.get("https", True) is not False
    sign_in = base64.b64encode(f"{d.get('user') or 'admin'}:{d.get('password') or ''}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(f"{'https' if https else 'http'}://{url_host(d['host'])}:{int(d.get('port') or (443 if https else 80))}/rest/{path}",
                                 data=None if body is None else json.dumps(body).encode("utf-8"), method=method,
                                 headers={"Authorization": f"Basic {sign_in}", "Accept": "application/json", "Content-Type": "application/json"})
    return ask_device_json("RouterOS", req, 6, verify_ssl=bool(d.get("verifySsl")))


def _ros_rows(d: dict[str, Any], path: str) -> list[dict[str, Any]]:
    rows = _ros(d, "GET", path)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _on_ros_list(d: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in _ros_rows(d, f"ip/firewall/address-list?list={_ROS_LIST_NAME}") if r.get("list", _ROS_LIST_NAME) == _ROS_LIST_NAME and str(r.get("address") or "") in (d["address"], d["address"] + "/32")]


def _ros_rule_drops(d: dict[str, Any]) -> bool:
    """Whether the firewall has a rule that is on and drops what comes from the list. The list alone blocks nothing."""
    def drops(r: dict[str, Any], chain: str) -> bool:
        return (r.get("src-address-list") == _ROS_LIST_NAME and r.get("chain") == chain and r.get("action") in ("drop", "reject", "tarpit")
                and str(r.get("disabled") or "false").lower() != "true")
    return any(drops(r, "forward") for r in _ros_rows(d, "ip/firewall/filter")) or any(drops(r, "prerouting") for r in _ros_rows(d, "ip/firewall/raw"))


def _is_on(r: dict[str, Any]) -> bool:
    return not any(str(r.get(k) or "false").lower() == "true" for k in ("disabled", "invalid"))


def _own_ros6(d: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(the rules Z9 made for this device, all rules) of the first firewall table that IPv6 packets pass on the router."""
    rows = _ros_rows(d, "ipv6/firewall/raw")
    return [r for r in rows if str(r.get("comment") or "").startswith(_ROS_LIST_NAME) and r.get("chain") == "prerouting" and r.get("action") == "drop"
            and clean_mac(r.get("src-mac-address")) == clean_mac(d["address"])], rows


def _block_ros6(d: dict[str, Any], reason: str) -> None:
    own, rows = _own_ros6(d)
    if not any(_is_on(r) for r in own):
        for r in own:
            _ros(d, "DELETE", f"ipv6/firewall/raw/{urllib.parse.quote(str(r.get('.id') or ''), safe='*')}")
        first = next((r[".id"] for r in rows if r not in own and r.get(".id") and str(r.get("dynamic") or "false").lower() != "true"), "")
        _ros(d, "PUT", "ipv6/firewall/raw", {"chain": "prerouting", "action": "drop", "src-mac-address": clean_mac(d["address"]),
                                            "comment": f"{_ROS_LIST_NAME}: {reason}"[:120], **({"place-before": first} if first else {})})
        own, _rows = _own_ros6(d)
    if not any(_is_on(r) for r in own):
        raise KeyedError("v50QuarStill", "The device did not take the change over.")


def _block(d: dict[str, Any], reason: str) -> None:
    """Blocks the device there and checks it; KeyedError when it is not blocked."""
    if d["kind"] == "unifi":
        if not _unifi(d).block_client(d["address"], True):
            raise KeyedError("v50QuarStill", "The device did not take the change over.")
        return
    if d["kind"] == "routeros6":
        return _block_ros6(d, reason)
    if not _ros_rule_drops(d):
        raise KeyedError("v50QuarNoRule", f"The firewall has no active rule that drops the address list {_ROS_LIST_NAME}, so nothing would be blocked.", {"list": _ROS_LIST_NAME})
    if not _on_ros_list(d):
        _ros(d, "PUT", "ip/firewall/address-list", {"list": _ROS_LIST_NAME, "address": d["address"], "comment": f"Z9 quarantine: {reason}"[:120]})
    if not any(str(r.get("disabled") or "false").lower() != "true" for r in _on_ros_list(d)):
        raise KeyedError("v50QuarStill", "The device did not take the change over.")


def _unblock(d: dict[str, Any]) -> None:
    if d["kind"] == "unifi":
        still = _unifi(d).block_client(d["address"], False)
    elif d["kind"] == "routeros6":
        for r in _own_ros6(d)[0]:
            _ros(d, "DELETE", f"ipv6/firewall/raw/{urllib.parse.quote(str(r.get('.id') or ''), safe='*')}")
        still = bool(_own_ros6(d)[0])
    else:
        for r in _on_ros_list(d):
            _ros(d, "DELETE", f"ip/firewall/address-list/{urllib.parse.quote(str(r.get('.id') or ''), safe='*')}")
        still = bool(_on_ros_list(d))
    if still:
        raise KeyedError("v50QuarStill", "The device did not take the change over.")


def _unifi(d: dict[str, Any]) -> Any:
    from z9_unifi import UnifiConsole
    return UnifiConsole(d["host"], d["port"], d["https"], d["verifySsl"], d["user"] or "admin", d["password"], site=d.get("site") or "default")


def _on_each(enforcers: list[dict[str, Any]], do: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(where it worked, what went wrong and where)"""
    done, errors = [], []
    for d in enforcers:
        if d["kind"] == "routeros6" and do is not _unblock and any(e["host"] == d["host"] for e in errors):
            continue  # a device that still gets out over IPv4 must not be shown as blocked
        try:
            do(d)
            done.append({"kind": d["kind"], "host": d["host"], "address": d["address"]})
        except Exception as exc:
            said = exc.refusal() if isinstance(exc, KeyedError) else {"error": str(exc)}
            errors.append({"kind": d["kind"], "host": d["host"], **{k: said[k] for k in ("error", "error_key", "error_params") if said.get(k)}})
    return done, errors


def _refuse_own(info: dict[str, Any], saved: dict[str, Any], topology: dict[str, Any] | None) -> None:
    """Blocking the router or this server would cut everybody off, and there would be no way back from here."""
    from z9_network_devices import devices
    node = next((n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict) and info["nodeId"] and str(n.get("id")) == info["nodeId"]), None)
    own = any(h and (h == info["ip"] or has_address(node, h)) for h in (ipv6_literal(d.get("host")) or str(d.get("host") or "") for d in devices(saved or {})))
    if info["ip"] and not own:
        try:
            with socket.socket(socket.AF_INET6 if ":" in info["ip"] else socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.bind((info["ip"], 0))  # the system allows this only for an address of its own
            own = True
        except OSError:
            own = False
    if own:
        raise KeyedError("v50QuarOwnErr", "This is the address of Z9 itself or of one of your network devices. Blocking it could cut everybody off.")


def _find(rows: list[dict[str, Any]], info: dict[str, Any]) -> dict[str, Any] | None:
    return next((x for x in rows if (info["ip"] and x.get("ip") == info["ip"]) or (info["mac"] and x.get("mac") == info["mac"])), None)


def is_blocked(data_dir: Path, topology: dict[str, Any] | None, target: str) -> bool:
    """Whether Z9 has blocked this device somewhere."""
    return bool((_find(list_quarantined(data_dir), _resolve_target(topology, *_ip_or_mac(target))) or {}).get("enforcement"))


def preview_quarantine(saved: dict[str, Any], topology: dict[str, Any] | None, target: str) -> dict[str, Any]:
    """Where this device would be blocked. Changes nothing and asks no device."""
    info = _resolve_target(topology, *_ip_or_mac(target))
    _refuse_own(info, saved, topology)
    return {"ok": True, **info, "plan": [{"kind": d["kind"], "host": d["host"], "address": d["address"]} for d in _enforcers(saved, info)]}


def quarantine_host(saved: dict[str, Any], data_dir: Path, target: str, reason: str = "", release: bool = False, enforce: bool = False,
                    topology: dict[str, Any] | None = None, actor: str = "admin") -> dict[str, Any]:
    """Puts a device on the list, with enforce also blocks it; or takes it off the list and lets it in again.
    A device that could not be let in again stays on the list."""
    info = _resolve_target(topology, *_ip_or_mac(target))
    prev = _find(list_quarantined(data_dir), info) or {}
    where = {(e.get("kind"), e.get("host")): e.get("address") for e in prev.get("enforcement") or []}
    done, errors = [], []
    if release:
        # Where it was blocked, with the address it was blocked by: the device may have another one by now.
        wanted = [{**d, "address": where[(d["kind"], d["host"])]} for d in _enforcers(saved, {"ip": prev.get("ip") or "0.0.0.0", "mac": prev.get("mac") or "-"})
                  if (d["kind"], d["host"]) in where]
        done, errors = _on_each(wanted, _unblock)
    elif enforce:
        _refuse_own(info, saved, topology)
        done, errors = _on_each(_enforcers(saved, info), lambda d: _block(d, reason))
    now = {(e["kind"], e["host"]): e for e in prev.get("enforcement") or []}
    if release:
        now = {k: v for k, v in now.items() if any((e["kind"], e["host"]) == k for e in errors)}
    else:
        now.update({(e["kind"], e["host"]): e for e in done})  # listing a blocked device again does not make it free
    rec = {**prev, "id": prev.get("id") or "q_" + secrets.token_hex(4), "ip": info["ip"] or prev.get("ip", ""), "mac": info["mac"] or prev.get("mac", ""), "label": info["label"],
           "blocked": bool(now), "enforcement": list(now.values()), "errors": errors, "createdAt": prev.get("createdAt") or now_iso()}
    if not release:
        rec["reason"] = str(reason or "").strip()[:160]
    keep = not release or bool(errors)
    with _QUARANTINE_LOCK:
        arr = [x for x in list_quarantined(data_dir) if x.get("id") != rec["id"]]
        if keep:
            if len(arr) >= 200:
                raise list_full(200)
            arr.insert(0, rec)
        write_json(_quarantine_path(data_dir), arr)
    append_compliance_audit(data_dir, actor, "quarantine.release" if release else "quarantine.block" if done else "quarantine.list", info["ip"] or info["mac"],
                            details={"reason": rec.get("reason", ""), "done": done, "errors": errors})
    if release and errors:
        e = errors[0]
        raise KeyedError("v50QuarFree", f"The device is still blocked on {e['host']}, so it stays on the list: {e['error']}", {"host": e["host"], "detail": e["error"]})
    return {"ok": True, "action": "released" if release else "quarantined", "blocked": bool(now), "enforcement": done, "errors": errors,
            **({"record": rec} if keep else {}), "quarantined": arr}


def _route_quarantine_get(req: Any) -> None:
    rows = list_quarantined(req.data_dir)
    if not req.is_admin():  # the addresses of the routers and what they said
        rows = [{k: v for k, v in x.items() if k not in ("enforcement", "errors")} for x in rows]
    req.send(200, {"ok": True, "quarantined": rows})


def _target(body: dict[str, Any]) -> str:
    return str(body.get("target") or body.get("ip") or body.get("mac") or "")


def _route_quarantine_preview(req: Any) -> None:
    req.send(200, preview_quarantine(req.settings(), req.topology(), _target(req.body(allow_empty=False))))


def _route_quarantine_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    enforce, release, topo, stp = body.get("enforce") is True, body.get("release") is True, req.topology(), None
    if (enforce and not release) or (release and is_blocked(req.data_dir, topo, _target(body))):
        ok, stp = req.require_step_up(body, "Blocking a device, or letting it in again, needs a fresh confirmation.", "v87StepUpNeeded")
        if not ok:
            return
    req.send(200, quarantine_host(req.settings(), req.data_dir, _target(body), reason=str(body.get("reason") or ""), release=release,
                                  enforce=enforce, topology=topo, actor=req.actor(stp)))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET",  "/api/v50/quarantine",         _route_quarantine_get,        None),
    ("POST", "/api/v50/quarantine/preview", _route_quarantine_preview,    None, "settings:write"),
    ("POST", "/api/v50/quarantine",         _route_quarantine_post,       None),
]
