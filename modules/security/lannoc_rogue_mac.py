"""Rogue Device / MAC Watchdog (unknown MACs & IP-MAC conflicts)."""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, load_json, write_json as _write_json, first_node_ip, node_ips


_LOCK = threading.Lock()  # a scan and somebody who marks a device at the same time must not undo each other
_CONFLICT_OVER_SEC = 3600  # a conflict that was gone for this long and comes back is a new one


def _pair(ip: Any, mac: Any, other: Any) -> str:
    return "|".join([str(ip), *sorted((str(mac), str(other)))])


def evaluate_rogue_devices(data_dir: Path, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    with _LOCK:
        return _evaluate(data_dir, nodes)


def _evaluate(data_dir: Path, nodes: list[dict[str, Any]]) -> dict[str, Any]:
    path = data_dir / "rogue_macs.json"
    state = load_json(path, {}, dict)
    damaged = not state and path.is_file()  # then nothing is known, but the devices on the map are not approved because of it
    known: dict[str, Any] = state.setdefault("known", {})
    alerts: list[dict[str, Any]] = state.setdefault("alerts", [])
    now, now_ts = _now_iso(), int(time.time())
    # {pair: when it was first gone, or 0 while it lasts}. Older files have only the alerts.
    if not isinstance(state.get("conflicts"), dict):
        state["conflicts"] = {_pair(a.get("ip"), a.get("mac"), a.get("previousMac")): 0 for a in alerts if a.get("type") == "mac_conflict"}
    conflicts: dict[str, int] = state["conflicts"]
    seen_pairs: set[str] = set()

    ip_to_mac: dict[str, str] = {}
    for mac, info in known.items():
        if info.get("ip") and info.get("acked"):
            ip_to_mac[info["ip"]] = mac

    # A conflict is two devices online at one address. An address that DHCP has given to another device is not.
    online_at = {(ip, str(n.get("mac") or "").strip().upper()) for n in nodes if n.get("online") is not False for ip in node_ips(n)}
    new_findings: list[dict[str, Any]] = []
    first_init = len(known) == 0 and not damaged

    for n in nodes:
        mac = str(n.get("mac") or "").strip().upper()
        ip = first_node_ip(n)
        name = str(n.get("label") or n.get("name") or ip or mac)
        if not mac or len(mac) < 11:
            continue
        if mac not in known:
            known[mac] = {
                "mac": mac,
                "ip": ip,
                "name": name,
                "firstSeen": now,
                "lastSeen": now,
                "acked": first_init,
                "quarantined": False,
            }
            if not first_init:
                finding = {
                    "id": f"new-{mac}-{int(time.time())}",
                    "type": "new_mac",
                    "mac": mac,
                    "ip": ip,
                    "name": name,
                    "ts": now,
                    "acked": False,
                }
                alerts.append(finding)
                new_findings.append(finding)
        else:
            known[mac]["lastSeen"] = now
            if ip:
                known[mac]["ip"] = ip
            if name:
                known[mac]["name"] = name

        if (ip, mac) in online_at and ip_to_mac.get(ip, mac) != mac and (ip, ip_to_mac[ip]) in online_at:
            old_mac = ip_to_mac[ip]
            pair = _pair(ip, mac, old_mac)
            gone = conflicts.get(pair)
            is_new = pair not in seen_pairs and (gone is None or (gone and now_ts - gone >= _CONFLICT_OVER_SEC))
            seen_pairs.add(pair)
            conflicts[pair] = 0
            still_open = any(a.get("type") == "mac_conflict" and not a.get("acked") and _pair(a.get("ip"), a.get("mac"), a.get("previousMac")) == pair
                             for a in alerts)
            if is_new and not still_open:
                finding = {
                    "id": f"conflict-{ip}-{int(time.time())}",
                    "type": "mac_conflict",
                    "mac": mac,
                    "previousMac": old_mac,
                    "ip": ip,
                    "name": name,
                    "ts": now,
                    "acked": False,
                }
                alerts.append(finding)
                new_findings.append(finding)

    for pair, gone in list(conflicts.items()):
        if pair not in seen_pairs and not gone:
            conflicts[pair] = now_ts
        elif gone and now_ts - gone >= _CONFLICT_OVER_SEC:
            del conflicts[pair]  # over: the next one is reported again

    if len(alerts) > 200:
        state["alerts"] = alerts[-200:]
    _write_json(path, state)
    unacked = [a for a in state["alerts"] if not a.get("acked")]
    quarantined = [v for v in known.values() if v.get("quarantined")]
    return {
        "ok": True,
        "knownCount": len(known),
        "unackedCount": len(unacked),
        "quarantinedCount": len(quarantined),
        "alerts": list(reversed(state["alerts"][-100:])),
        "known": list(known.values()),
        "newFindings": new_findings,
    }


def update_rogue_mac(data_dir: Path, mac: str, action: str) -> dict[str, Any]:
    with _LOCK:
        return _update(data_dir, mac, action)


def _update(data_dir: Path, mac: str, action: str) -> dict[str, Any]:
    path = data_dir / "rogue_macs.json"
    state = load_json(path, {"known": {}, "alerts": []}, dict)
    mac_u = str(mac or "").strip().upper()
    act = str(action or "").strip().lower()
    if act == "ack_all":
        for info in state.get("known", {}).values():
            info["acked"] = True
        for al in state.get("alerts", []):
            al["acked"] = True
    elif mac_u in state.get("known", {}):
        if act == "ack":
            state["known"][mac_u]["acked"] = True
            state["known"][mac_u]["quarantined"] = False
        elif act == "quarantine":
            state["known"][mac_u]["quarantined"] = True
            state["known"][mac_u]["acked"] = True
        elif act == "unquarantine":
            state["known"][mac_u]["quarantined"] = False
        for al in state.get("alerts", []):
            if al.get("mac") == mac_u:
                al["acked"] = True
    _write_json(path, state)
    return {"ok": True, "mac": mac_u, "action": act}


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def route_get(req: Any) -> None:
    topo = req.topology()
    req.send(200, evaluate_rogue_devices(req.data_dir, topo.get("nodes") or []))


def route_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, update_rogue_mac(req.data_dir, str(body.get("mac") or ""), str(body.get("action") or "ack")))


ROUTES = [
    ("GET", "/api/noc/rogue", route_get, "audit"),
    ("POST", "/api/noc/rogue", route_post, "audit"),
]
