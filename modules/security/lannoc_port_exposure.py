"""Port-exposure drift: high-risk TCP ports that are open now and were not when a device was first checked."""
from __future__ import annotations

import ipaddress
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import _audit

_LOCK = threading.Lock()


MAX_DEVICES = 256
HIGH_RISK_PORTS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080]


def _exposure_path(data_dir: Path) -> Path:
    return data_dir / "port_exposure_audit.json"


def run_port_exposure_audit(
    data_dir: Path,
    targets: list[dict[str, Any]],
    scanner_fn: Any = None,
) -> dict[str, Any]:
    """Checks the ports of each target. The ports open at a device's first check are its baseline; more are drift."""
    results = []
    drift_count = 0

    def _try(ip: str, port: int) -> tuple[bool, bool]:
        """(open, the device answered)"""
        try:
            with socket.create_connection((ip, port), timeout=0.6):
                return True, True
        except ConnectionRefusedError:
            return False, True
        except OSError:
            return False, False

    checked: list[tuple[str, str, list[int], bool]] = []
    with ThreadPoolExecutor(max_workers=128) as pool:
        tried = []
        for tg in targets[:MAX_DEVICES]:
            ip = str(tg.get("ip") or "").strip() if isinstance(tg, dict) else ""
            if ip:
                ports = sorted({int(number_between("ports", p, 1, 65535)) for p in (tg.get("ports") or HIGH_RISK_PORTS)})
                tried.append((ip, str(tg.get("label") or ip), ports, None if scanner_fn else [pool.submit(_try, ip, p) for p in ports]))
        for ip, label, ports, asked in tried:
            if asked is None:
                checked.append((ip, label, sorted(set(scanner_fn(ip, ports))), True))
            else:
                got = [a.result() for a in asked]
                checked.append((ip, label, [p for p, (is_open, _) in zip(ports, got) if is_open], any(a for _, a in got)))

    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        baselines = dict(prev.get("baselines") or {})
        for ip, label, open_ports, answered in checked:
            # A device that is off has no baseline yet: an empty one would make every port drift once it is on.
            base_ports = baselines.setdefault(ip, open_ports) if answered else baselines.get(ip, [])
            unexpected = [p for p in open_ports if p not in base_ports]
            drift_count += bool(unexpected)
            results.append({"ip": ip, "label": label, "open_ports": open_ports, "baseline_ports": base_ports,
                            "unexpected_ports": unexpected, "drifted": bool(unexpected), "answered": answered})
        prev.update(baselines=baselines, last_run_at=_now_iso(), last_results=results)
        _write_json(_exposure_path(data_dir), prev)
    return {"ok": True, "checked_at": prev["last_run_at"], "drift_count": drift_count, "no_answer": sum(1 for r in results if not r["answered"]), "results": results}



def accept_port_exposure(data_dir: Path, ips: list[Any], actor: str) -> dict[str, Any]:
    """Takes the ports the last check found open as the new baseline of these addresses."""
    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        found = {r["ip"]: r["open_ports"] for r in prev.get("last_results") or [] if r.get("answered", True)}
        done = [str(ip) for ip in ips if str(ip) in found]
        for ip in done:
            prev["baselines"][ip] = sorted({*(prev["baselines"].get(ip) or []), *found[ip]})
        _write_json(_exposure_path(data_dir), prev)
    if done:
        _audit(data_dir, "port_exposure_baseline_accepted", actor=actor, detail=", ".join(done))
    return {"ok": True, "accepted": done}


def _own_ipv4(text: str) -> bool:
    """An address in the own network. What the map knows of the internet is not ours to scan."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return False
    return ip.version == 4 and ip.is_private


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    if isinstance(body.get("accept_ips"), list):
        req.send_result(accept_port_exposure(req.data_dir, body["accept_ips"], req.actor()))
        return
    targets = body.get("targets") if isinstance(body.get("targets"), list) else []
    if not targets:
        named: dict[str, str] = {}
        for n in req.topology().get("nodes") or []:
            ip = next((x for x in node_ips(n) if _own_ipv4(x)), "")
            if ip:
                named.setdefault(ip, str(n.get("label") or ip))
        targets = [{"ip": ip, "label": label} for ip, label in named.items()]
    req.send_result(run_port_exposure_audit(req.data_dir, targets))


ROUTES = [
    ("POST", "/api/v60/port-exposure/run", _route_run, "audit"),
]
