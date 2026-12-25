"""Port-exposure drift: high-risk TCP ports that are open now and were not when a device was first checked."""
from __future__ import annotations

import datetime
import ipaddress
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from lannoc_common import node_ips, now_iso as _now_iso, number_between, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import _audit

_LOCK = threading.Lock()


MAX_DEVICES = 256
HIGH_RISK_PORTS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5432, 5900, 8080]


def _exposure_path(data_dir: Path) -> Path:
    return data_dir / "port_exposure_audit.json"


def _parse_iso_epoch(ts: str) -> float:
    if not ts:
        return 0.0
    try:
        return datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def get_port_exposure_config(data_dir: Path) -> dict[str, Any]:
    prev = _read_json(_exposure_path(data_dir), {})
    if not isinstance(prev, dict):
        prev = {}
    try:
        sched_h = max(0, min(168, int(prev.get("schedule_hours") or 0)))
    except (TypeError, ValueError):
        sched_h = 0
    last_results = prev.get("last_results") if isinstance(prev.get("last_results"), list) else []
    return {
        "ok": True,
        "schedule_hours": sched_h,
        "alert_on_drift": bool(prev.get("alert_on_drift", True)),
        "last_run_at": str(prev.get("last_run_at") or ""),
        "drift_count": sum(1 for r in last_results if isinstance(r, dict) and r.get("drifted")),
        "results": last_results,
    }


def save_port_exposure_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        if not isinstance(prev, dict):
            prev = {}
        if "schedule_hours" in payload:
            try:
                prev["schedule_hours"] = max(0, min(168, int(payload.get("schedule_hours") or 0)))
            except (TypeError, ValueError):
                prev["schedule_hours"] = 0
        if "alert_on_drift" in payload:
            prev["alert_on_drift"] = payload.get("alert_on_drift") is True
        _write_json(_exposure_path(data_dir), prev)
    return get_port_exposure_config(data_dir)


RETRY_AFTER_ERROR_SEC = 900


def _maybe_send_drift_alert(
    results: list[dict[str, Any]],
    prev: dict[str, Any],
    *,
    notify_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """An alert when a port is open that the last alert did not name, and once a day for as long as one stays open. A device that
    is off now and then does not start it again."""
    told, told_at = prev.get("alerted_ports"), str(prev.get("alerted_at") or "")
    told = [str(x) for x in told] if isinstance(told, list) and 0 <= time.time() - _parse_iso_epoch(told_at) < 86400 else []
    hits = {f"{r['ip']}:{p}" for r in results for p in r.get("unexpected_ports") or []}
    news = hits - set(told)
    same = {"alerted": False, "alerted_ports": told, "alerted_at": told_at}
    if not prev.get("alert_on_drift", True) or not news:
        return same

    rows = sorted((r for r in results if r.get("drifted")), key=lambda r: not any(f"{r['ip']}:{p}" in news for p in r["unexpected_ports"]))
    lines = [f"{r['label']} ({r['ip']}): newly open ports {', '.join(str(p) for p in r['unexpected_ports'])}" for r in rows[:12]]
    if len(rows) > 12:
        lines.append(f"... and {len(rows) - 12} more")
    detail = "Unexpected open port(s) detected:\n" + "\n".join(lines)
    sent_any = False
    if notify_fn is not None:
        try:
            if notify_fn("port_exposure_drift", "port-exposure", "Port Exposure Drift", detail):
                sent_any = True
        except Exception as exc:
            if log:
                log(f"Port exposure alert notify failed: {exc}")
    if isinstance(settings, dict):
        from lannoc_alert_routing import get_alert_routing_config, is_waiting, send_routed_alert
        try:
            rcfg = get_alert_routing_config(settings, mask_secret=False)
            if rcfg.get("enabled") and str(rcfg.get("url") or "").strip():
                res = send_routed_alert(settings, "Port Exposure Drift Alert", detail, severity="critical")
                if res.get("ok") and not res.get("suppressed"):
                    sent_any = True
        except Exception as exc:
            sent_any = sent_any or is_waiting("Port Exposure Drift Alert", detail)  # it is sent by itself later
            if log:
                log(f"Port exposure routed alert failed: {type(exc).__name__}")  # the text of the error may hold the address
    return {"alerted": True, "alerted_ports": sorted(hits | set(told)), "alerted_at": _now_iso()} if sent_any else same


def run_port_exposure_audit(
    data_dir: Path,
    targets: list[dict[str, Any]],
    scanner_fn: Any = None,
    *,
    notify_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
    log: Callable[[str], None] | None = None,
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
    alert_meta = _maybe_send_drift_alert(results, prev, notify_fn=notify_fn, settings=settings, log=log)  # may take a while: not under the lock
    if alert_meta["alerted"]:
        with _LOCK:
            cur = _read_json(_exposure_path(data_dir), {})
            _write_json(_exposure_path(data_dir), {**cur, "alerted_ports": alert_meta["alerted_ports"], "alerted_at": alert_meta["alerted_at"]})
    return {
        "ok": True,
        "checked_at": prev["last_run_at"],
        "drift_count": drift_count,
        "no_answer": sum(1 for r in results if not r["answered"]),
        "alerted": alert_meta["alerted"],
        "results": results,
    }



def accept_port_exposure(data_dir: Path, ips: list[Any], actor: str) -> dict[str, Any]:
    """Takes the ports the last check found open as the new baseline of these addresses."""
    with _LOCK:
        prev = _read_json(_exposure_path(data_dir), {})
        found = {r["ip"]: r["open_ports"] for r in prev.get("last_results") or [] if r.get("answered", True)}
        done = [str(ip) for ip in ips if str(ip) in found]
        for ip in done:
            prev["baselines"][ip] = sorted({*(prev["baselines"].get(ip) or []), *found[ip]})
        for r in prev.get("last_results") or []:
            if r["ip"] in done:  # the page shows the last check when it is opened
                r.update(baseline_ports=prev["baselines"][r["ip"]], unexpected_ports=[], drifted=False)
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


def _targets_from_topology(topology: dict[str, Any]) -> list[dict[str, Any]]:
    named: dict[str, str] = {}
    for n in (topology or {}).get("nodes") or []:
        ip = next((x for x in node_ips(n) if _own_ipv4(x)), "")
        if ip:
            named.setdefault(ip, str(n.get("label") or ip))
    return [{"ip": ip, "label": label} for ip, label in named.items()]


def maybe_run_scheduled_port_exposure(
    data_dir: Path,
    topology_getter: Callable[[], dict[str, Any]],
    *,
    settings_getter: Callable[[], dict[str, Any]] | None = None,
    notify_fn: Callable[..., Any] | None = None,
    log: Callable[[str], None] | None = None,
    now_epoch: float | None = None,
    scanner_fn: Any = None,
) -> dict[str, Any] | None:
    cfg = get_port_exposure_config(data_dir)
    sched_h = int(cfg.get("schedule_hours") or 0)
    if sched_h <= 0:
        return None
    last_epoch = _parse_iso_epoch(str(cfg.get("last_run_at") or ""))
    now = time.time() if now_epoch is None else float(now_epoch)
    if last_epoch and 0 <= now - last_epoch < sched_h * 3600:
        return None
    targets = _targets_from_topology(topology_getter())
    if not targets:
        return None
    saved = settings_getter() if settings_getter is not None else None
    return run_port_exposure_audit(data_dir, targets, scanner_fn=scanner_fn, notify_fn=notify_fn, settings=saved, log=log)


def start_port_exposure_scheduler(
    data_dir: Path,
    stop_event: threading.Event,
    topology_getter: Callable[[], dict[str, Any]],
    *,
    enabled: Callable[[], bool] | None = None,
    settings_getter: Callable[[], dict[str, Any]] | None = None,
    notify_fn: Callable[..., Any] | None = None,
    log: Callable[[str], None] | None = None,
    poll_seconds: float = 60.0,
) -> threading.Thread:
    def _loop() -> None:
        not_before = 0.0
        while not stop_event.wait(poll_seconds):
            if time.monotonic() < not_before:
                continue
            try:
                if enabled is not None and not enabled():
                    continue
                maybe_run_scheduled_port_exposure(
                    data_dir,
                    topology_getter,
                    settings_getter=settings_getter,
                    notify_fn=notify_fn,
                    log=log,
                )
            except Exception as exc:
                not_before = time.monotonic() + RETRY_AFTER_ERROR_SEC  # nothing was saved, so it would be due again at once
                if log:
                    log(f"Scheduled port exposure audit error: {exc}")

    t = threading.Thread(target=_loop, daemon=True, name="port-exposure-scheduler")
    t.start()
    return t


def _route_config_get(req: Any) -> None:
    req.send(200, get_port_exposure_config(req.data_dir))


def _route_config_post(req: Any) -> None:
    req.send_result(save_port_exposure_config(req.data_dir, req.body()))


def _route_run(req: Any) -> None:
    body = req.body(allow_empty=True)
    if isinstance(body.get("accept_ips"), list):
        req.send_result(accept_port_exposure(req.data_dir, body["accept_ips"], req.actor()))
        return
    targets = body.get("targets") if isinstance(body.get("targets"), list) else []
    if not targets:
        targets = _targets_from_topology(req.topology())
    notify_fn = None
    try:
        alerts_svc = req.service("alerts")
        if alerts_svc is not None:
            notify_fn = alerts_svc.notify
    except Exception:
        pass
    req.send_result(run_port_exposure_audit(
        req.data_dir,
        targets,
        notify_fn=notify_fn,
        settings=req.settings(),
        log=req.service("log"),
    ))


ROUTES = [
    ("GET",  "/api/v60/port-exposure/config", _route_config_get,  "audit"),
    ("POST", "/api/v60/port-exposure/config", _route_config_post, "audit"),
    ("POST", "/api/v60/port-exposure/run",    _route_run,         "audit"),
]
