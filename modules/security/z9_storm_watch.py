"""Packet storms: reads the broadcast and multicast counters of the switches on the map over SNMP, and shuts a port after somebody
approved it. The storms themselves are kept in z9_packet_storm.py."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import snmp_client
import z9_packet_storm as _storms
from z9_common import KeyedError, first_node_ip, now_iso, number_between, read_json, write_json
from z9_rmm_endpoint_tools import _audit, confirmed_actor
from z9_secret_box import decrypt_text, encrypt_text

_LOCK = threading.Lock()
_STATE: dict[str, Any] = {"at": "", "read": 0, "silent": []}  # of the last round

EVERY_SEC = 30.0
MAX_SWITCHES = 100
USUAL_LIMIT = 1000
_IF_DESCR, _IF_ADMIN = "1.3.6.1.2.1.2.2.1.2", "1.3.6.1.2.1.2.2.1.7"
_IFX = "1.3.6.1.2.1.31.1.1.1."  # ifXTable
_NAME = _IFX + "1"
_IF_TYPE = "1.3.6.1.2.1.2.2.1.3"
_SOCKETS = {6, 62, 69, 117}  # Ethernet. A VLAN or a group of ports counts the same packets again, and is not to be shut.
# What a port receives: only there does the storm come from. The same packets leave through every other port of the switch.
_COUNTERS = {"mcast": (_IFX + "8", _IFX + "2"), "bcast": (_IFX + "9", _IFX + "3")}  # 64 bits, or 32 on older switches


def _path(data_dir: Path) -> Path:
    return data_dir / "packet_storm_watch.json"


def _config(data_dir: Path) -> dict[str, Any]:
    d = read_json(_path(data_dir), {})
    d = d if isinstance(d, dict) else {}
    return {"enabled": d.get("enabled") is True, "limit_pps": int(d.get("limit_pps") or USUAL_LIMIT), "write_community": str(d.get("write_community") or "")}


def public_config(data_dir: Path) -> dict[str, Any]:
    cfg = _config(data_dir)
    return {"enabled": cfg["enabled"], "limit_pps": cfg["limit_pps"], "can_shut": bool(cfg["write_community"]), "last": dict(_STATE)}


def save_config(data_dir: Path, body: dict[str, Any], actor: str) -> dict[str, Any]:
    with _LOCK:
        cfg = _config(data_dir)
        if "enabled" in body:
            cfg["enabled"] = body["enabled"] is True
        if "limit_pps" in body:
            cfg["limit_pps"] = int(number_between("limit_pps", body["limit_pps"], 10, 10**9))
        if body.get("clear_write_community") is True:
            cfg["write_community"] = ""
        elif str(body.get("write_community") or "").strip():
            cfg["write_community"] = encrypt_text(data_dir, str(body["write_community"]).strip())
        write_json(_path(data_dir), cfg)
    _audit(data_dir, "packet_storm_watch", actor=actor, detail=f"enabled={cfg['enabled']} limit={cfg['limit_pps']} can_shut={bool(cfg['write_community'])}")
    return {"ok": True, "watch": public_config(data_dir)}


def switches(topology: dict[str, Any]) -> list[tuple[str, str]]:
    """(name, address) of the switches on the map"""
    out = []
    for n in (topology or {}).get("nodes") or []:
        if isinstance(n, dict) and n.get("category") == "switch":
            host = str((n.get("snmp") or {}).get("host") if isinstance(n.get("snmp"), dict) else "") or first_node_ip(n)
            if host:
                out.append((str(n.get("label") or host), host))
    return out[:MAX_SWITCHES]


def _ask(snmp: Any) -> dict[str, Any]:
    return {"community": snmp.community, "version": snmp.version, "port": snmp.port, "timeout": snmp.timeout_sec}


def read_counters(host: str, ask: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """{index of the port: {name, bcast, mcast}}. OSError when the switch does not answer."""
    def column(oid: str) -> dict[str, Any]:
        return {o.rsplit(".", 1)[-1]: v for o, v in snmp_client.snmp_bulk_walk(host, oid, **ask)}
    names = column(_NAME) or column(_IF_DESCR)
    types, counted = column(_IF_TYPE), {}
    for kind, (big, small) in _COUNTERS.items():
        counted[kind] = column(big) or column(small)
    return {i: {"name": str(name), **{k: c[i] for k, c in counted.items()}} for i, name in names.items()
            if types.get(i, 6) in _SOCKETS and all(isinstance(c.get(i), int) for c in counted.values())}


def _neighbours(host: str, ask: dict[str, Any]) -> dict[str, str]:
    """{port: the network device behind it}, of those that say so (LLDP, CDP)"""
    try:
        return {str(x.get("localPort")): str(x["remoteName"])[:120] for x in snmp_client.poll_lldp_cdp_neighbors(host, **ask)}
    except (OSError, ValueError):
        return {}


def watch_once(data_dir: Path, topology: dict[str, Any], snmp: Any, notify_fn: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    """One round over all switches: the storms that began."""
    limit, ask, found = _config(data_dir)["limit_pps"], _ask(snmp), switches(topology)
    began: list[dict[str, Any]] = []
    silent = []

    def read(host: str) -> dict[str, dict[str, Any]] | None:
        try:
            return read_counters(host, ask)
        except (OSError, ValueError, KeyedError):
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        for (label, host), ports in zip(found, pool.map(read, [h for _, h in found])):
            if not ports:
                silent.append(label)
                continue
            for index, p in ports.items():
                res = _storms.evaluate_packet_storm(data_dir, label, p["name"], p["bcast"], p["mcast"], threshold_pps=limit, about={"host": host, "if_index": index})
                if res["new_storm"]:
                    began.append({**res, "host": host})
    _STATE.update(at=now_iso(), read=len(found) - len(silent), silent=silent)
    behind = {host: _neighbours(host, ask) for host in {s["host"] for s in began}}
    for s in began:
        if name := behind[s["host"]].get(s["interface"]):
            _storms.update_event(data_dir, s["isolation_approval_id"], neighbour=name)
        if notify_fn is not None:
            notify_fn("packet_storm", f"storm:{s['device_id']}:{s['interface']}", f"Packet storm: {s['device_id']}",
                      f"Port {s['interface']} receives {round(s['bcast_pps'] + s['mcast_pps'])} broadcast and multicast packets per second.")
    return began


def set_port(data_dir: Path, storm_id: str, on: bool, snmp: Any, actor: str) -> dict[str, Any]:
    """Shuts the port of a storm or turns it on again, and asks the switch whether it did."""
    ev = _storms.find_event(data_dir, storm_id)
    community = decrypt_text(data_dir, _config(data_dir)["write_community"])
    if not community:
        raise KeyedError("stormErrNoWrite", "Enter the SNMP community that may write first.")
    host, index, name = str(ev.get("host") or ""), str(ev.get("if_index") or ""), str(ev.get("interface") or "")
    if not (host and index):
        raise KeyedError("stormErrNotRead", "Z9 did not read this port itself, so it cannot change it. Do it on the switch.")
    ask, oid, want = {**_ask(snmp), "community": community}, f"{_IF_ADMIN}.{index}", 1 if on else 2
    try:
        said = snmp_client.snmp_get(host, [f"{_NAME}.{index}", f"{_IF_DESCR}.{index}"], **ask)
        if name not in {str(v) for v in said.values()}:  # a switch may number its ports anew after a restart
            raise KeyedError("stormErrMoved", f"The ports of {host} are numbered differently now. Do it on the switch.", {"host": host})
        snmp_client.snmp_set_integer(host, oid, want, **ask)
        done = snmp_client.snmp_get(host, [oid], **ask).get(oid) == want
    except (OSError, RuntimeError):
        done = False
    if not done:
        raise KeyedError("stormErrWrite", f"{host} did not change the port. Check the SNMP community that may write, and that the switch allows changes over SNMP.", {"host": host})
    ev = _storms.update_event(data_dir, storm_id, isolation_status="port_on" if on else "port_off", approved_by=actor, approved_at=now_iso())
    _audit(data_dir, "packet_storm_port_on" if on else "packet_storm_port_off", actor=actor, detail=f"{ev['device_id']} {name}")
    return {"ok": True, "event": ev}


def start_storm_watch(data_dir: Path, stop_event: threading.Event, topology_getter: Callable[[], dict[str, Any]], snmp: Any, *,
                      enabled: Callable[[], bool], notify_fn: Callable[..., Any] | None = None, log: Callable[[str], None] | None = None) -> threading.Thread:
    def loop() -> None:
        while not stop_event.wait(EVERY_SEC):
            try:
                if enabled() and _config(data_dir)["enabled"]:
                    watch_once(data_dir, topology_getter(), snmp, notify_fn)
            except Exception as exc:
                if log:
                    log(f"Packet storm watch error: {exc}")
    t = threading.Thread(target=loop, daemon=True, name="packet-storm-watch")
    t.start()
    return t


def _snmp(req: Any) -> Any:
    return req.service("network_clients")["snmp"]["client"]


def _route_config(req: Any) -> None:
    req.send_result(save_config(req.data_dir, req.body(), req.actor()))


def _route_port(req: Any) -> None:
    body = req.body()
    if who := confirmed_actor(req, body):
        req.send_result(set_port(req.data_dir, str(body.get("storm_id") or ""), body.get("on") is True, _snmp(req), who))


ROUTES = [
    ("POST", "/api/v60/packet-storm/watch", _route_config, "audit"),
    ("POST", "/api/v60/packet-storm/port", _route_port, "audit"),
]
