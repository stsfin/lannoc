"""Port-exposure drift: high-risk TCP ports that are open now and were not when a device was first checked."""
from __future__ import annotations

import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import _audit

_LOCK = threading.Lock()


HIGH_RISK_PORTS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080]


def _exposure_path(data_dir: Path) -> Path:
    return data_dir / "port_exposure_audit.json"


def run_port_exposure_audit(
    data_dir: Path,
    targets: list[dict[str, Any]],
    scanner_fn: Any = None,
) -> dict[str, Any]:
    """Scan targets for unexpected newly exposed TCP ports compared to approved baseline."""
    results = []
    drift_count = 0

    def _is_open(ip: str, port: int) -> bool:
        try:
            with socket.create_connection((ip, port), timeout=0.6):
                return True
        except OSError:
            return False

    def _default_probe(ip: str, ports: list[int]) -> list[int]:
        return [p for p, is_open in zip(ports, pool.map(lambda p: _is_open(ip, p), ports)) if is_open]

    probe = scanner_fn or _default_probe
    checked: list[tuple[str, str, list[int]]] = []
    with ThreadPoolExecutor(max_workers=32) as pool:
        for tg in targets[:32]:
            ip = str(tg.get("ip") or "").strip() if isinstance(tg, dict) else ""
            if ip:
                ports = [int(p) for p in (tg.get("ports") or HIGH_RISK_PORTS)]
                checked.append((ip, str(tg.get("label") or ip), sorted(set(probe(ip, ports)))))

    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        baselines = dict(prev.get("baselines") or {})
        for ip, label, open_ports in checked:
            base_ports = baselines.setdefault(ip, open_ports)
            unexpected = [p for p in open_ports if p not in base_ports]
            drift_count += bool(unexpected)
            results.append({"ip": ip, "label": label, "open_ports": open_ports, "baseline_ports": base_ports,
                            "unexpected_ports": unexpected, "drifted": bool(unexpected)})
        prev.update(baselines=baselines, last_run_at=_now_iso(), last_results=results)
        _write_json(_exposure_path(data_dir), prev)
    return {"ok": True, "checked_at": prev["last_run_at"], "drift_count": drift_count, "results": results}



def accept_port_exposure(data_dir: Path, ips: list[Any], actor: str) -> dict[str, Any]:
    """Takes the ports the last check found open as the new baseline of these addresses."""
    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        found = {r["ip"]: r["open_ports"] for r in prev.get("last_results") or []}
        done = [str(ip) for ip in ips if str(ip) in found]
        for ip in done:
            prev["baselines"][ip] = sorted({*prev["baselines"].get(ip, []), *found[ip]})
        _write_json(_exposure_path(data_dir), prev)
    if done:
        _audit(data_dir, "port_exposure_baseline_accepted", actor=actor, detail=", ".join(done))
    return {"ok": True, "accepted": done}


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    if isinstance(body.get("accept_ips"), list):
        req.send_result(accept_port_exposure(req.data_dir, body["accept_ips"], req.actor()))
        return
    targets = body.get("targets") if isinstance(body.get("targets"), list) else []
    if not targets:
        for n in (req.topology().get("nodes") or [])[:16]:
            ip = str(n.get("ip") or (n.get("ips")[0] if isinstance(n.get("ips"), list) and n["ips"] else "") or "")
            if ip:
                targets.append({"ip": ip, "label": n.get("label") or ip})
    req.send_result(run_port_exposure_audit(req.data_dir, targets))


ROUTES = [
    ("POST", "/api/v60/port-exposure/run", _route_run, "audit"),
]
