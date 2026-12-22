"""Port-exposure drift: high-risk TCP ports that are open now and were not when a device was first checked."""
from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json


HIGH_RISK_PORTS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080]


def _exposure_path(data_dir: Path) -> Path:
    return data_dir / "port_exposure_audit.json"


def run_port_exposure_audit(
    data_dir: Path,
    targets: list[dict[str, Any]],
    scanner_fn: Any = None,
) -> dict[str, Any]:
    """Scan targets for unexpected newly exposed TCP ports compared to approved baseline."""
    prev = _read_json(_exposure_path(data_dir), {"baselines": {}, "history": []})
    baselines = dict(prev.get("baselines") or {})
    results = []
    drift_count = 0

    def _default_probe(ip: str, ports: list[int]) -> list[int]:
        open_p = []
        for p in ports:
            try:
                with socket.create_connection((ip, int(p)), timeout=0.35):
                    open_p.append(int(p))
            except Exception:
                pass
        return open_p

    probe = scanner_fn or _default_probe
    for tg in targets[:32]:
        if not isinstance(tg, dict):
            continue
        ip = str(tg.get("ip") or "").strip()
        if not ip:
            continue
        ports_to_check = [int(p) for p in (tg.get("ports") or HIGH_RISK_PORTS)]
        open_ports = sorted(set(probe(ip, ports_to_check)))
        base_ports = baselines.get(ip)
        if base_ports is None:
            baselines[ip] = open_ports
            unexpected: list[int] = []
        else:
            unexpected = [p for p in open_ports if p not in set(base_ports)]
        if unexpected:
            drift_count += 1
        results.append({
            "ip": ip,
            "label": str(tg.get("label") or ip),
            "open_ports": open_ports,
            "baseline_ports": baselines[ip],
            "unexpected_ports": unexpected,
            "drifted": bool(unexpected),
        })

    prev["baselines"] = baselines
    prev["last_run_at"] = _now_iso()
    prev["last_results"] = results
    _write_json(_exposure_path(data_dir), prev)
    return {"ok": True, "checked_at": prev["last_run_at"], "drift_count": drift_count, "results": results}


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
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
